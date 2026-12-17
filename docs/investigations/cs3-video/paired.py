"""Processing-only comparison on first replay crops. Ground truth is for scoring only."""

import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
from statistics import median

import cv2

from replay import attempt, frames, ms, provider
from retrieval import Search, distance
from score import counterpart, references


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("video", "game", "index", "baseline", "truth", "run"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    cv2.setNumThreads(1)
    truth = json.loads(args.truth.read_text("utf8"))
    refs = references(args.game, args.baseline, truth)
    search = Search(args.game, args.index)
    run, = json.loads(args.run.read_text("utf8"))["runs"]
    jobs = {}
    for page in truth:
        job = next((j for j in run["jobs"] if page["full"] <= j["frame"] < page["end"]), None)
        if job:
            jobs[job["frame"]] = page, job["box"]
    if not jobs:
        p.error("no eligible page crops")
    scans, close = provider("cascade", Path(".local"))
    counts = [Counter(), Counter()]
    timings = [[], []]
    try:
        _, _, warm = next(frames(args.video, 0, 1))
        for scan in scans:
            scan(cv2.cvtColor(warm, cv2.COLOR_BGR2BGRA))
        for n, _, frame in frames(args.video, min(jobs), max(jobs)+1):
            if n not in jobs:
                continue
            page, box = jobs[n]
            x, y, w, h = box
            crop = frame[y:y+h, x:x+w]
            for scan, totals, times in zip(scans, counts, timings, strict=True):
                result = attempt(crop, scan, search, ms(), box)
                times.append(result["scan_ms"])
                raw = "\n".join(result["rows"])
                body = page["text"]
                totals["pages"] += 1
                totals["exact"] += raw == body
                totals["characters"] += len(body)
                totals["edits"] += distance(raw, body)
                ref = refs[body]
                if result["key"] is None:
                    totals["withheld"] += 1
                elif len(ref) != 1:
                    totals["unverified"] += 1
                elif result["key"] != ref[0][0]:
                    totals["wrong"] += 1
                else:
                    totals["JP"] += 1
                    totals["EN verified"] += bool(result.get("source") and counterpart(result) == ref[0][1])
                    totals["pages with cells"] += bool(result.get("cells"))
    finally:
        close()
    for label, totals, times in zip(("Windows", "PP"), counts, timings, strict=True):
        print(label, dict(totals), "scan ms median/p95", median(times), sorted(times)[ceil(.95*len(times))-1])


if __name__ == "__main__":
    main()
