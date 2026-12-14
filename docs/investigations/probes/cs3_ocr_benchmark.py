"""Run an offline OCR adapter on verified CS3 specimen pixels. Output is private."""

import argparse
import hashlib
import json
import random
import subprocess
from dataclasses import asdict, replace
from pathlib import Path
from time import perf_counter

from shizuru.engines.phyre.sen3.sen3_ocr_alignment import key, localize, source_rows
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen, renderer_cells, verify_image


def crops(width, height, body):
    boxes = {
        "full": (0, 0, width, height),
        "without-footer": (0, 0, width, height * 95 // 100),
        "upper": (0, 0, width, height * 55 // 100),
        "lower": (0, height * 45 // 100, width, height - height * 45 // 100),
    }
    if body is not None:
        boxes["body-oracle"] = tuple(body)
    return boxes


def extract(pixels, client_width, client_height, box):
    x, y, width, height = box
    if min(x, y) < 0 or min(width, height) <= 0 or x + width > client_width or y + height > client_height:
        raise ValueError(f"crop outside client: {box}")
    if box == (0, 0, client_width, client_height):
        return pixels
    return b"".join(pixels[(row * client_width + x) * 4:(row * client_width + x + width) * 4]
                    for row in range(y, y + height))


def recognize(adapter, pixels, width, height):
    started = perf_counter()
    completed = subprocess.run([*adapter, str(width), str(height)], input=pixels,
                               capture_output=True, check=True, timeout=30)
    return json.loads(completed.stdout), 1000 * (perf_counter() - started)


def score(frame, text, indices, box, client_width, client_height, reference):
    # The production mapper rotates about the supplied image center. It scales
    # to native units, so undo that scaling before adding the crop origin.
    x, y, width, height = box
    started = perf_counter()
    cells, alignment = localize(text, indices, frame, width, height)
    mapped = [replace(cell, left=(x + cell.left * width / 1920) * 1920 / client_width,
                      right=(x + cell.right * width / 1920) * 1920 / client_width,
                      top=(y + cell.top * height / 1080) * 1080 / client_height,
                      bottom=(y + cell.bottom * height / 1080) * 1080 / client_height)
              for cell in cells]
    alignment_ms = 1000 * (perf_counter() - started)

    # Text-only diagnostic. Exact target rows must appear contiguously within
    # a single provider row. This checks raw text independently of angle/boxes.
    target_rows = ["".join(token for token, _ in row) for row in source_rows(text, indices)]
    provider_rows = ["".join(key(char) for word in sorted(row, key=lambda w: w[1]) for char in word[0])
                     for row in frame["lines"]]
    offsets = []
    for cell in mapped:
        if cell.char_index in reference:
            left, top, right, bottom = reference[cell.char_index]
            cx, cy = (cell.left + cell.right) / 2, (cell.top + cell.bottom) / 2
            offsets.append({"index": cell.char_index, "dx": cx - (left + right) / 2,
                            "dy": cy - (top + bottom) / 2, "inside": left <= cx < right and top <= cy < bottom})
    return {"state": alignment["state"], "alignment": alignment, "alignment_ms": alignment_ms,
            "target_rows": len(target_rows), "target_tokens": sum(map(len, target_rows)),
            "exact_rows": sum(any(target in recognized for recognized in provider_rows) for target in target_rows),
            "cells": list(map(asdict, mapped)), "native_offsets": offsets}


def benchmark(args):
    rois = json.loads(args.body_rois.read_text(encoding="utf-8-sig")) if args.body_rois else {}
    paths = sorted(args.specimen_dir.glob(f"*-{args.session}-*.json.gz"))
    if not paths:
        raise ValueError("no specimens for the supplied session")
    rng = random.Random(14)
    warm = False
    for path in paths:
        specimen = read_specimen(path)
        native = specimen["native"]
        pixels = verify_image(path, specimen)
        item = {"record": native["record_id"], "page": native["page_id"], "kind": native["kind"],
                "file": path.name, "image": specimen.get("ocr_frame", {}).get("image", {})}
        if pixels is None:
            yield {"type": "missing-image", **item}
            continue
        attempt = next(value for value in specimen["ocr_frame"]["attempts"] if value["attempt"] == item["image"]["attempt"])
        frame = attempt["frame"]
        _, _, width, height = frame["client_crop"]
        if len(pixels) != width * height * 4:
            raise ValueError(f"client dimensions disagree with verified pixels: {path.name}")
        indices = attempt["lookup_indices"]
        text = "".join(native["capture_text"][i] for i in indices)
        reference = renderer_cells(native)
        boxes = crops(width, height, rois.get(str(native["record_id"])))
        if not warm:
            recognize(args.engine, pixels, width, height)
            warm = True
        results = {label: [] for label in boxes}
        for _ in range(args.repeats):
            variants = list(boxes.items())
            rng.shuffle(variants)
            for label, box in variants:
                started = perf_counter()
                data = extract(pixels, width, height, box)
                crop_ms = 1000 * (perf_counter() - started)
                recognized, elapsed = recognize(args.engine, data, *box[2:])
                results[label].append({"recognition": recognized, "crop_ms": crop_ms, "adapter_ms": elapsed,
                                       **score(recognized, text, indices, box, width, height, reference)})
        evidence = {"bound_at_request": attempt["binding_at_request"], "client": [width, height],
                    "capture_to_frame_ms": (int(frame["compositor_ns"]) - int(native["display"]["captured_ns"])) / 1e6,
                    "recorded_angle": frame.get("angle"), "recorded_state": attempt["reason"],
                    "recorded_lines": frame.get("lines"), "recorded_cells": attempt["cells"],
                    "target": text, "indices": indices, "native_reference": reference}
        for label, box in boxes.items():
            data = extract(pixels, width, height, box)
            yield {"type": "crop", **item, **evidence, "variant": label, "box": box,
                   "input_sha256": hashlib.sha256(data).hexdigest(), "runs": results[label]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--specimen-dir", type=Path, default=Path(".local/cs3-specimens"))
    parser.add_argument("--session", required=True)
    parser.add_argument("--engine", nargs="+", required=True,
                        help="adapter command before WIDTH HEIGHT; packed BGRA8 on stdin and one JSON result on stdout")
    parser.add_argument("--body-rois", type=Path, help="optional JSON object mapping record IDs to [x,y,width,height]")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    with args.output.open("x", encoding="utf-8") as stream:
        print(json.dumps({"type": "run", "version": 1, "session": args.session, "adapter": args.engine,
                          "repeats": args.repeats}), file=stream)
        for item in benchmark(args):
            print(json.dumps(item, ensure_ascii=False, allow_nan=False), file=stream, flush=True)


if __name__ == "__main__":
    main()
