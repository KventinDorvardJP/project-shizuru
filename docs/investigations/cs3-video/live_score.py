"""Score one private #65 run against independent visual labels after capture."""

import argparse
from collections import Counter, defaultdict
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median

from score import counterpart, references


FIELDS = ("jp", "en", "positions")
OUTCOMES = ("correct", "wrong", "withheld", "unverifiable")


def frame_labels(truth, frame_count):
    """Map frames to visible occurrences, including partial reveals."""
    labels = [None] * frame_count
    previous_end = 0
    for page in sorted(truth, key=lambda p: p["start"]):
        start, full, end = (page[k] for k in ("start", "full", "end"))
        if not previous_end <= start <= full < end <= frame_count:
            raise ValueError("invalid or overlapping page boundaries")
        labels[start:end] = [page] * (end - start)
        previous_end = end
    return labels


def phase(page, frame):
    if page is None:
        return "non_dialogue"
    if page["full"] == 0:
        return "initial_page"
    return "reveal" if frame < page["full"] else "complete"


def freshness(job, when, page, arrivals):
    """Verify the checked frame and use actual arrival times as deadlines."""
    checked_frame = job["checked_frame"]
    end = page["end"]
    if checked_frame >= end or (end < len(arrivals) and when >= arrivals[end]):
        return "late"
    if checked_frame < page["full"] or when < arrivals[page["full"]]:
        return "premature"
    return "current"


def target_cells(page, job, counts):
    centers = {i: (x, y) for i, x, y in job["cells"]} if job else {}
    counts["letter_number_indices_mapped"] += sum(i in centers for i, char in
                                                  enumerate(page["text"]) if char.isalnum())
    for i, left, top, right, bottom in page["cells"]:
        if i not in centers:
            counts["sampled_cells_absent"] += 1
        else:
            x, y = centers[i]
            outcome = "hit" if left <= x < right and top <= y < bottom else "outside"
            counts[f"sampled_cells_{outcome}"] += 1


def score_page(page, arrivals, detection, jobs, ref, counts, times):
    full, end = page["full"], page["end"]
    start_ms = arrivals[full]
    end_ms = arrivals[end] if end < len(arrivals) else None
    counts["pages"] += 1
    counts["right_censored_pages"] += end_ms is None
    if end_ms is not None:
        times["full_visibility_to_observed_end"].append(end_ms - start_ms)
    counts["unique_jp_reference_pages"] += len(ref) == 1
    key, target = ref[0] if len(ref) == 1 else (None, None)
    counts["en_reference_pages"] += target is not None
    counts["inferred_en_reference_pages"] += target is not None and target[-1] == "inferred"

    counts["detected_pages"] += bool(detection)
    counts["missed_detection_pages"] += not detection
    if detection:
        counts["repeat_eligible_generations"] += len(detection) - 1
        times["full_to_first_detection"].append(min(detection.values()) - start_ms)
    counts["submitted_pages"] += bool(jobs)
    counts["missed_submission_pages"] += not jobs
    if jobs:
        counts["repeat_jobs"] += len(jobs) - 1
        times["full_to_first_submission"].append(min(j["submitted"] for j in jobs) - start_ms)
    elif end_ms is not None:
        times["full_visibility_without_submission"].append(end_ms - start_ms)
    checks = [j["checked"] for j in jobs if "checked" in j and not j.get("stale")
              and freshness(j, j["checked"], page, arrivals) == "current"]
    if checks:
        times["full_to_first_current_check_including_abstentions"].append(min(checks) - start_ms)

    mapped = None
    for field in FIELDS:
        releases = [j for j in jobs if field in j]
        counts[f"{field}_repeat_releases"] += max(0, len(releases) - 1)
        current = [j for j in releases if not j.get("stale") and
                   freshness(j, j[field], page, arrivals) == "current"]
        if not current:
            outcome = "withheld"
        elif key is None or (field == "en" and target is None):
            outcome = "unverifiable"
        elif any(j["key"] != key or ("text" in j and j["text"] != page["text"]) or
                 (field == "en" and counterpart(j) != target) for j in current):
            outcome = "wrong"
        else:
            outcome = "mapped" if field == "positions" else "correct"
            first = min(current, key=lambda j: j[field])
            times[f"full_to_first_{outcome}_{field}"].append(first[field] - start_ms)
            if field == "en":
                counts[f"en_correct_{first['method']}_pages"] += 1
                if end_ms is not None:
                    times["remaining_after_first_correct_en"].append(end_ms - first[field])
            if field == "positions":
                mapped = first
        counts[f"{field}_{outcome}_pages"] += 1
        if field == "jp" and outcome == "withheld" and end_ms is not None:
            times["full_visibility_without_current_jp"].append(end_ms - start_ms)

    counts["letter_number_indices"] += sum(c.isalnum() for c in page["text"])
    counts["sampled_cells"] += len(page["cells"])
    target_cells(page, mapped, counts)


def record_retirements(releases, page, arrivals, counts, times):
    """Include intermediate clears and the final clear for each visible page."""
    end = page["end"]
    if end == len(arrivals):
        counts["right_censored_retirement_pages"] += 1
        counts["right_censored_early_retirements"] += sum(
            "retired" in job and job["retired"] < arrivals[-1] for job in releases)
        return
    end_ms = arrivals[end]
    counts["pages_with_observed_end_and_release"] += 1
    for job in releases:
        if "retired" not in job:
            counts["retirement_missing"] += 1
            continue
        lag = job["retired"] - end_ms
        counts["retirement_early"] += lag < 0
        counts["retirement_late"] += lag > 0
        times["retirement_minus_observed_end"].append(lag)
    # Every release must clear. An earlier missing retirement cannot be assumed
    # cleared just because a later release has a retirement timestamp.
    if any("retired" not in job for job in releases):
        counts["final_clear_missing_pages"] += 1
        return
    lag = max(j["retired"] for j in releases) - end_ms
    counts["final_clear_early_pages"] += lag < 0
    counts["final_clear_late_pages"] += lag > 0
    times["final_clear_minus_observed_end"].append(lag)


def score(data, truth, refs):
    arrivals = data["arrivals"]
    if (any(not isfinite(t) for t in arrivals) or
            any(a > b for a, b in zip(arrivals, arrivals[1:]))):
        raise ValueError("frame arrival times must be finite and monotone")
    labels = frame_labels(truth, len(arrivals))
    run, = data["runs"]
    counts = Counter(captured_frames=len(arrivals), sampled_frames=len(run["samples"]),
                     lag_dropped_frames=len(run["drops"]), busy_ticks=run["busy_ticks"],
                     jobs=len(run["jobs"]), missed_poll_slots=sum(n for _, n in data.get("missed", ())),
                     repeated_subsamples=len(data.get("repeated", ())),
                     skipped_detector_inputs=len(data.get("skipped", ())),
                     visibility_pauses=len(data.get("pauses", ())),
                     observation_gaps=len(data.get("gaps", ())))
    counts.update({f"{field}_{outcome}_pages": 0 for field in ("jp", "en") for outcome in OUTCOMES})
    counts.update({f"positions_{outcome}_pages": 0 for outcome in
                   ("mapped", "wrong", "withheld", "unverifiable")})
    counts.update(dict.fromkeys(("pages", "right_censored_pages", "en_correct_inferred_pages",
                                 "en_correct_conservative_pages", "inferred_en_releases",
                                 "sampled_cells_hit", "sampled_cells_outside", "sampled_cells_absent",
                                 "final_clear_early_pages", "final_clear_late_pages",
                                 "final_clear_missing_pages", "right_censored_retirement_pages"), 0))
    for field in FIELDS:
        counts.update({f"{status}_{field}_releases": 0 for status in ("stale", "late", "premature")})
    times = defaultdict(list)
    counts["unsampled_frames"] = len(arrivals) - counts["sampled_frames"]
    times["frame_arrival_interval"].extend(b - a for a, b in zip(arrivals, arrivals[1:]))
    eligible = defaultdict(dict)
    page_jobs = defaultdict(list)
    page_releases = defaultdict(list)
    panel = {i: t for _, i, t in data.get("display", ()) if i is not None}
    previous_frame = -1
    for frame, _, wait, detector, generation, ready in run["samples"]:
        if not previous_frame < frame < len(arrivals):
            raise ValueError("sample frames must increase within the arrival log")
        previous_frame = frame
        page = labels[frame]
        context = phase(page, frame)
        counts[f"sampled_{context}_frames"] += 1
        times["arrival_to_detector_start"].append(wait)
        times["detector"].append(detector)
        if ready:
            counts[f"eligible_{context}_frames"] += 1
            if context == "complete":
                eligible[page["full"]].setdefault(generation, arrivals[frame] + wait + detector)

    for job in run["jobs"]:
        frame = job["frame"]
        if not 0 <= frame < len(arrivals):
            raise ValueError("job frame outside arrival log")
        page = labels[frame]
        context = phase(page, frame)
        counts[f"{context}_jobs"] += 1
        if context == "complete":
            page_jobs[page["full"]].append(job)
        stale = bool(job.get("stale"))
        counts["stale_jobs"] += stale
        counts["stale_jobs_with_match"] += stale and bool(job.get("key"))
        counts["conflicting_jobs"] += bool(job.get("conflict"))
        times["crop_arrival_to_submission"].append(job["submitted"] - arrivals[frame])
        times["queue"].append(job["queue_ms"])
        times["worker"].append(job["done"] - job["submitted"] - job["queue_ms"])
        if "checked" in job:
            if not frame <= job["checked_frame"] < len(arrivals):
                raise ValueError("job checked frame outside causal arrival range")
            times["completion_to_check"].append(job["checked"] - job["done"])
            times["crop_arrival_to_check"].append(job["checked"] - arrivals[frame])

        for field in FIELDS:
            if field not in job:
                continue
            counts[f"{context}_{field}_releases"] += 1
            counts[f"stale_{field}_releases"] += stale
            if field == "en" and job["method"] == "inferred":
                counts["inferred_en_releases"] += 1
            if page is not None and "checked_frame" in job:
                status = freshness(job, job[field], page, arrivals)
                if status != "current":
                    counts[f"{status}_{field}_releases"] += 1
        if "jp" in job and page is not None:
            page_releases[page["full"]].append(job)
            if job.get("generation") in panel:
                times["check_to_panel_update"].append(panel[job["generation"]] - job["jp"])

    counts["initial_complete_pages_excluded"] = sum(p["full"] == 0 for p in truth)
    for page in sorted(truth, key=lambda p: p["full"]):
        full = page["full"]
        if full == 0:
            continue  # Onset and first-complete latency cannot be established.
        score_page(page, arrivals, eligible[full], page_jobs[full], refs.get(page["text"], ()),
                   counts, times)
        if page_releases[full]:
            record_retirements(page_releases[full], page, arrivals, counts, times)
    return counts, times


def continuity(data, truth):
    """Separate first availability from how long checked results remained current."""
    arrivals = data["arrivals"]
    run, = data["runs"]
    for page in truth:
        full, end = page["full"], page["end"]
        left = arrivals[full]
        right = arrivals[end] if end < len(arrivals) else arrivals[-1]
        outputs = [j for j in run["jobs"] if full <= j["frame"] < end and "jp" in j]
        durations = [max(0, min(j["retired"], right) - j["jp"]) for j in outputs if "retired" in j]
        yield dict(full=full, initial=full == 0, truncated=end == len(arrivals),
                   observed_ms=round(right-left, 3), checked_releases=len(outputs),
                   generations=[j["generation"] for j in outputs],
                   available_ms=round(sum(durations), 3) if len(durations) == len(outputs) else None,
                   longest_ms=round(max(durations, default=0), 3))


def summarize(counts, times):
    return {
        "counts": dict(sorted(counts.items())),
        "timings_ms": {
            name: dict(n=len(values), median=round(median(values), 3),
                       p95=round(sorted(values)[ceil(.95 * len(values)) - 1], 3),
                       max=round(max(values), 3))
            for name, values in sorted(times.items()) if values
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("truth", type=Path)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    truth = json.loads(args.truth.read_text(encoding="utf-8"))
    data = json.loads(args.run.read_text(encoding="utf-8"))
    result = summarize(*score(data, truth, references(args.game, args.baseline, truth)))
    result["availability"] = list(continuity(data, truth))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
