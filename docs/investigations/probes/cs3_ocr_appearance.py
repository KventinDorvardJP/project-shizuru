"""Retrospective color check on full-frame CTC candidates. Prints aggregates only."""

import argparse
from contextlib import nullcontext
import json
import math
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from cs3_ocr_benchmark import score
from cs3_ocr_benchmark_summary import timings
from cs3_ocr_compare import inventory
from cs3_ocr_compare_summary import evidence
from shizuru.engines.phyre.sen3.sen3_specimen_replay import verify_image


def neutral_support(image, cell):
    h, w = image.shape[:2]
    x = max(0, math.floor(cell["left"] * w / 1920))
    y = max(0, math.floor(cell["top"] * h / 1080))
    right = min(w, math.ceil(cell["right"] * w / 1920))
    bottom = min(h, math.ceil(cell["bottom"] * h / 1080))
    patch = image[y:bottom, x:right, :3]
    if not patch.size:
        return False
    blue, green, red = cv2.split(patch)
    hi = cv2.max(blue, cv2.max(green, red))
    lo = cv2.min(blue, cv2.min(green, red))
    bright = hi >= 210
    neutral = np.count_nonzero(bright & (lo >= 200) & ((hi - lo) <= 20))
    return bool(neutral >= 4 and 3 * neutral >= 2 * np.count_nonzero(bright))


def replay(args, out):
    with args.results.open(encoding="utf-8") as stream:
        config = json.loads(next(stream))
        if config["provider"] != "paddle-960":
            raise ValueError("expected a capped PP-OCRv5 run")
        if out:
            print(json.dumps(config), file=out)
        records = {r["file"]: r for line in stream if (r := json.loads(line))["repeat"] == 0
                   and r["schema"] == "ctc-estimate" and r["variant"] == "full"}
    filtered, elapsed = [], []
    for path, specimen, _, _, _, previous in inventory(args.specimen_dir, config["sessions"]):
        row = records.pop(path.name)
        if row["input_sha256"] != specimen["ocr_frame"]["image"]["sha256"]:
            raise ValueError(f"recognition and image disagree: {path.name}")
        w, h = row["client"]
        pixels = np.frombuffer(verify_image(path, specimen), np.uint8).reshape(h, w, 4)
        started = perf_counter()
        cells = [c for c in row["cells"] if neutral_support(pixels, c)]
        elapsed.append(1000 * (perf_counter() - started))
        ids = {c["char_index"] for c in cells}
        count = None
        if previous:
            neg = score(row["frame"], *previous, row["box"], w, h, {})
            count = sum(neutral_support(pixels, c) for c in neg["cells"])
        result = {**row, "cells": cells, "negative_cells": count, "schema": "ctc-neutral",
                  "state": "appearance-abstention" if row["cells"] and not cells else row["state"],
                  "alignment_ms": row["alignment_ms"] + elapsed[-1],
                  "native_offsets": [v for v in row["native_offsets"] if v["index"] in ids]}
        filtered.append(result)
        if out:
            print(json.dumps(result, allow_nan=False), file=out)
    if records:
        raise ValueError("results with no matching specimen")
    return {**evidence(filtered, args.ordinary), "filter_ms": timings(elapsed)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--specimen-dir", type=Path, default=Path(".local/cs3-specimens"))
    parser.add_argument("--ordinary", action="store_true")
    parser.add_argument("--output", type=Path, help="optional private, derived first-repeat JSONL")
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") if args.output else nullcontext(None) as out:
        print(json.dumps(replay(args, out), indent=2))
