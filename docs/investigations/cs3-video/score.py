"""Score private #64 runs after replay. Only aggregates go to stdout."""

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re
from statistics import median

from shizuru.engines.phyre.sen3 import sen3_localization as local
from shizuru.engines.phyre.sen3.sen3_localization_pages import equal_count, read_pages

from retrieval import distance


# Only the presentation prefixes observed in this annotation set. No OCR or
# fuzzy scoring to establish a reference. Unknown forms stay in the string.
PREFIX = re.compile(r"^(?:#(?:[EMB](?:_[0-9A-Z]|\[[0-9A-Z]\])|[0-9]*[kKPUT]|OT))+")


def development_page(page):
    """A reveal alone counts as exposure. Used only after PS5 replay."""
    return any(page["start"] < stop * 60 and start * 60 < page["end"]
               for start, stop in ((84, 94), (149, 152), (159, 161)))


def references(game, baseline, annotations):
    """Look up complete manual transcriptions in the earlier #17 command census."""
    wanted = {item["text"] for item in annotations}
    found = defaultdict(list)
    with gzip.open(baseline, "rt", encoding="utf8") as stream:
        data = json.load(stream)
    if data["version"] != 1 or data["image"] != local.IMAGE_SHA256 or not data["decoder"].startswith("ED83:"):
        raise ValueError("expected #17 metadata for the qualified image")
    for rel, (jp_hash, en_hash, commands) in data["resources"].items():
        jp_path, en_path = local.resource_paths(game, rel)
        jp = jp_path.read_bytes()
        if sha256(jp).hexdigest() != jp_hash:
            raise ValueError("Japanese digest mismatch")
        en = None
        for pc, (size, en_pc, en_size, _, mappings) in commands.items():
            pages = read_pages(jp[int(pc):int(pc)+size])
            for slot, page in enumerate(pages or ()):
                body = PREFIX.sub("", page.text)
                if body not in wanted:
                    continue
                key = f"{rel}:{pc}:{page.start}-{page.end}"
                if en is None:
                    en = en_path.read_bytes()
                    if sha256(en).hexdigest() != en_hash:
                        raise ValueError("English digest mismatch")
                targets = read_pages(en[en_pc:en_pc+en_size])
                span = next((m[2:4] for m in mappings if m[:2] == [page.start, page.end]), None)
                method = "conservative"
                if not span and equal_count(pages, targets) == "equal-count":
                    span = [targets[slot].start, targets[slot].end]
                    method = "inferred"
                target = next((p for p in targets or () if [p.start, p.end] == span), None)
                reference = None
                if target:
                    reference = (en_path.relative_to(game).as_posix(), en_hash, en_pc, *span,
                                 sha256(target.text.encode()).hexdigest(), method)
                found[body].append((key, reference))
    return found


def counterpart(job):
    s = job["source"]
    return (s["filename"], s["resource_sha256"], s["pc"], s["page_start"], s["page_end"],
            job["en_hash"], job["method"])


def score(data, truth, refs, *, page_filter=None):
    counts = Counter()
    times = defaultdict(list)
    if len({p["full"] for p in truth}) != len(truth):
        raise ValueError("duplicate annotations")
    # Whole-run totals cannot be attributed to a page subset. In particular,
    # a development page must never turn into a false positive when filtering.
    for run in data["runs"] if page_filter is None else ():
        counts["detector calls"] += len(run["samples"])
        counts["late ticks"] += len(run["drops"])
        counts["busy ticks"] += run["busy_ticks"]
        for frame, _, late, detector, _, eligible in run["samples"]:
            times["release lag"].append(late)
            times["detector"].append(detector)
            if not any(p["full"] <= frame < p["end"] for p in truth):
                counts["ticks outside full pages"] += 1
                counts["eligible outside full pages"] += bool(eligible)
        for job in run["jobs"]:
            counts["jobs"] += 1
            counts["stale"] += bool(job.get("stale"))
            counts["stale with match"] += bool(job.get("stale") and job.get("key"))
            counts["conflicts"] += bool(job.get("conflict"))
            times["queue"].append(job["queue_ms"])
            times["worker"].append(job["done"]-job["submitted"]-job["queue_ms"])
            if "checked" in job:
                times["completion to check"].append(job["checked"]-job["done"])
            attempts = [job["windows"], job["pp"]] if "pp" in job else [job]
            counts["retries"] += len(attempts)-1
            for stage in ("scan_ms", "match_ms", "english_ms", "align_ms"):
                for attempt in attempts:
                    if stage in attempt:
                        times[stage].append(attempt[stage])
            if not any(p["full"] <= job["frame"] < p["end"] for p in truth):
                counts["partial or spurious jobs"] += 1
                counts["partial or spurious outputs"] += "jp" in job

    for run in data["runs"]:
        for p in truth:
            if page_filter is not None and not page_filter(p):
                continue
            full, end, body = p["full"], p["end"], p["text"]
            if not run["start"] <= full < run["stop"]:
                continue
            counts["pages"] += 1
            counts["letters/numbers"] += sum(c.isalnum() for c in body)
            counts["manual centers"] += len(p["cells"])
            start_ms = round(full * 1000/60)
            end_ms = round(end * 1000/60)
            ref = refs[body]
            if len(ref) != 1:
                counts["no unique reference"] += 1
            else:
                counts["unique references"] += 1
                if ref[0][1]:
                    counts["reference "+ref[0][1][-1]] += 1
            jobs = [j for j in run["jobs"] if full <= j["frame"] < end]
            if not jobs:
                counts["missed detections"] += 1
            else:
                counts["repeat jobs"] += len(jobs)-1
                times["first submit"].append(jobs[0]["submitted"]-start_ms)
                raw = "\n".join(jobs[0]["rows"])
                counts["raw exact"] += raw == body
                counts["raw edits"] += distance(raw, body)
                counts["raw denominator"] += len(body)
            for field in ("jp", "en", "positions"):
                outputs = [j for j in jobs if field in j]
                if not outputs:
                    counts[field+" withheld"] += 1
                    continue
                counts[field+" repeats"] += len(outputs)-1
                if len(ref) != 1 or (field == "en" and not ref[0][1]):
                    counts[field+" unverifiable"] += 1
                    continue
                key, target = ref[0]
                if any(j["key"] != key or not start_ms <= j[field] < end_ms or
                       (field == "en" and counterpart(j) != target) for j in outputs):
                    counts[field+" wrong or late"] += 1
                    continue
                job = outputs[0]
                counts[field+" correct page"] += 1
                times[field+" first checked"].append(job[field]-start_ms)
                if field == "en":
                    counts["returned "+job["method"]] += 1
                    times["remaining visible"].append(end_ms-job[field])
                if field == "positions":
                    centers = {i: (x, y) for i, x, y in job["cells"]}
                    counts["localized indices"] += len(centers)
                    for i, x0, y0, x1, y1 in p["cells"]:
                        if i in centers:
                            x, y = centers[i]
                            counts["compared centers"] += 1
                            counts["outside"] += not (x0 <= x < x1 and y0 <= y < y1)
                if field == "jp":
                    for j in outputs:
                        if "retired" in j and j["retired"] < end_ms-34:
                            counts["early retirements"] += 1
                    if end < run["stop"] and "retired" in outputs[-1]:
                        times["last retirement minus end"].append(outputs[-1]["retired"]-end_ms)
    return counts, times


def report(counts, times):
    print(dict(counts))
    for name, values in times.items():
        print(name, len(values), *(round(v, 3) for v in
              (median(values), sorted(values)[ceil(.95*len(values))-1], max(values))))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("game", type=Path)
    p.add_argument("baseline", type=Path)
    p.add_argument("truth", type=Path)
    p.add_argument("runs", type=Path, nargs="+")
    p.add_argument("--console-split", action="store_true",
                   help="also report page totals outside and inside PS5 detector development")
    args = p.parse_args()
    truth = json.loads(args.truth.read_text("utf8"))
    refs = references(args.game, args.baseline, truth)
    for path in args.runs:
        data = json.loads(path.read_text("utf8"))
        print(data["provider"], "buffer", data.get("buffer", 0), "delay", data["delay_ms"])
        report(*score(data, truth, refs))
        if args.console_split:
            print("Outside development")
            report(*score(data, truth, refs, page_filter=lambda p: not development_page(p)))
            print("Development overlap")
            report(*score(data, truth, refs, page_filter=development_page))


if __name__ == "__main__":
    main()
