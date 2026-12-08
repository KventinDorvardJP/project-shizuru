"""Summarize a private CS3 OCR benchmark JSONL without printing dialogue or OCR text."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def timings(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return {"n": len(ordered), "median": median(ordered), "p95": ordered[math.ceil(.95 * len(ordered)) - 1]}


def centers(rows):
    reference_count = sum(len(row["native_reference"]) for row in rows)
    offsets = [offset for row in rows for offset in row["runs"][0]["native_offsets"]]
    distances = [math.hypot(value["dx"], value["dy"]) for value in offsets]
    return {"available_reference_cells": reference_count, "compared": len(offsets),
            "inside": sum(value["inside"] for value in offsets), "distance_native_px": timings(distances)}


def coverage(rows):
    first = [row["runs"][0] for row in rows]
    return {"pictures": len(first), "localizable_pictures": sum(bool(run["cells"]) for run in first),
            "selectable_tokens": sum(len(run["cells"]) for run in first),
            "target_tokens": sum(run["target_tokens"] for run in first),
            "raw_exact_rows": sum(run["exact_rows"] for run in first),
            "target_rows": sum(run["target_rows"] for run in first),
            "alignment_states": Counter(run["state"] for run in first)}


def summarize(rows):
    first = [row["runs"][0] for row in rows]
    runs = [run for row in rows for run in row["runs"]]
    control = [row for row in rows if row["kind"] == "control"]
    bound_failure = [row for row in rows if row["kind"] == "failure" and row["bound_at_request"]]
    return {"cohort": coverage(rows), "bound_failures": coverage(bound_failure), "controls": centers(control),
            "all_comparable": centers(rows), "median_and_p95_ms": {
                key: timings(run[key] for run in runs) for key in ("crop_ms", "adapter_ms", "alignment_ms")
            } | {"recognition_ms": timings(run["recognition"]["recognition_ms"]
                                           for run in runs if "recognition_ms" in run["recognition"])},
            "disagreeing_repeats": sum(
                (run["recognition"]["angle"], run["recognition"]["lines"], run["cells"])
                != (initial["recognition"]["angle"], initial["recognition"]["lines"], initial["cells"])
                for row, initial in zip(rows, first, strict=True) for run in row["runs"][1:])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path)
    args = parser.parse_args()
    variants = defaultdict(list)
    missing_images = 0
    for line in args.jsonl.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["type"] == "crop":
            variants[row["variant"]].append(row)
        elif row["type"] == "missing-image":
            missing_images += 1
    if not variants:
        parser.error("no benchmark crop results")
    print(json.dumps({"missing_images": missing_images,
                      "variants": {name: summarize(rows) for name, rows in variants.items()}}, indent=2))


if __name__ == "__main__":
    main()
