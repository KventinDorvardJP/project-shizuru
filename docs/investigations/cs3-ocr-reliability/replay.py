"""Run the #68 recognition comparison on private #60 stills. No game, capture or text output."""

import argparse
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from shizuru.engines.phyre.sen3.sen3_ocr import Job, SUBTITLE_PURPOSE, WORKER
from shizuru.engines.phyre.sen3.sen3_ocr_alignment import source_rows
from shizuru.engines.phyre.sen3.sen3_ocr_hybrid import HybridScanner
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen, renderer_cells, verify_image


# Fixed strata from the #63 hook/host replay, before evaluating recognition.
SESSION_A = "a5f71301bcb74cfda0f6db919a238e94"
SESSION_B = "9e524a19d77641319a7299df7606bc1d"
UNMAPPED = {11, 16, 20, 25, 40, 70, 106, 108, 112, 122, 125, 127, 133, 138, 155,
            165, 166, 169, 261, 296, 322, 323, 324, 329, 340, 345, 350, 355, 370, 371}
UNBOUND = {165, 166, 322, 323, 324, 370}


def cases(directory):
    seen = set()
    for session in (SESSION_A, SESSION_B):
        for path in sorted(directory.glob(f"*-{session}-*.json.gz")):
            packet = read_specimen(path)
            record, frame = packet["native"], packet["ocr_frame"]
            if record["preparation"]["site_rva"] != 0x3e0408 or not record["page_id"]:
                continue
            pixels = verify_image(path, packet)
            if pixels is None:
                continue
            page = record["page_id"]
            attempt = next(a for a in frame["attempts"] if a["attempt"] == frame["image"]["attempt"])
            assert packet["session"]["session_id"] == attempt["session_id"] == session
            assert attempt["page_id"] == page and (session, page) not in seen
            seen.add((session, page))
            if attempt["disposition"] != "published":
                continue
            assert attempt["binding_at_request"] and attempt["frame"]["client_crop"] == [0, 0, 1920, 1080]
            assert session != SESSION_A or page not in UNBOUND
            group = "unresolved" if session == SESSION_A and page in UNMAPPED else "forced"
            indices = attempt["lookup_indices"]
            text = "".join(record["capture_text"][i] for i in indices)
            yield group, page, text, indices, pixels, renderer_cells(record)


def measure(scanner, retry, page, text, indices, pixels, reference, placement):
    # Both modes replay attempt two. With the dialogue extension off the
    # scanner uses the original first-subset policy and two-second PP cap.
    job = Job(page, 2, {"Width": 1920, "Height": 1080}, perf_counter_ns(), 2,
              SUBTITLE_PURPOSE if placement else "fallback", False, True, text, indices,
              share_subtitle=not placement, hybrid_dialogue=retry)
    frame = {}
    cells = scanner.recognize(job, frame, pixels)
    elapsed = (perf_counter_ns() - job.started) / 1e6
    stages = frame["hybrid_decisions"]
    counts = Counter(frames=1, bands=int(bool(frame.get("subtitle_area"))),
                     timeouts=sum(s["reason"] == "stage-timeout" for s in stages),
                     pp_calls=sum(s["provider"] == "pp-ocrv5-mobile" for s in stages))
    if not placement:
        checked = set()
        for cell in cells:
            box = reference.get(cell.char_index)
            if box is None:
                counts["unverified"] += 1
                continue
            x, y = (cell.left + cell.right) / 2, (cell.top + cell.bottom) / 2
            if box[0] <= x < box[2] and box[1] <= y < box[3]:
                checked.add(cell.char_index)
            else:
                counts["outside"] += 1
        rows = [{index for _, index in row if index in reference} for row in source_rows(text, indices)]
        counts.update(proposed=len(cells), verified=len(checked), reference=sum(map(len, rows)),
                      hit_rows=sum(bool(row & checked) for row in rows), reference_rows=sum(map(bool, rows)),
                      complete_rows=sum(bool(row) and row <= checked for row in rows))
    return counts, elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--placement", action="store_true", help="Compare the standalone Auto retry instead of Shift")
    args = parser.parse_args()
    scanners = [HybridScanner(WORKER, lambda job: True) for _ in range(2)]
    groups = Counter()
    totals, timings = {}, [[], []]
    try:
        for i, (group, *data) in enumerate(cases(args.snapshot)):
            groups[group] += 1
            for mode in (i % 2, 1 - i % 2):
                result, ms = measure(scanners[mode], bool(mode), *data, args.placement)
                totals.setdefault((group, mode), Counter()).update(result)
                timings[mode].append(ms)
    finally:
        for scanner in scanners:
            scanner.close()
    if groups != {"unresolved": 23, "forced": 82}:
        raise ValueError(f"Expected the frozen #60 popup sample, found {groups}")
    for mode, name in enumerate(("first subset", "dialogue retry")):
        for group in groups:
            print(name, group, dict(totals[group, mode]))
        times = sorted(timings[mode])
        print(name, "recognition ms, median / p95", round(median(times), 1), round(times[ceil(.95 * len(times)) - 1], 1))


if __name__ == "__main__":
    main()
