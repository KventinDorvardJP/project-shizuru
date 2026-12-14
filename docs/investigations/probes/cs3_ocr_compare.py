"""Persistent local OCR comparison on verified private CS3 specimen images."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from random import Random
from time import perf_counter

import cv2
import numpy as np
import psutil

from cs3_ocr_benchmark import crops, extract, score
from cs3_ocr_providers import PaddleMobile, Tesseract, Windows, panel_crop
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen, renderer_cells, verify_image


def inventory(directory, sessions):
    for session in sessions:
        paths = sorted(directory.glob(f"*-{session}-*.json.gz"))
        if not paths:
            raise ValueError(f"missing session {session}")
        previous = None
        for path in paths:
            specimen = read_specimen(path)
            if specimen.get("ocr_frame", {}).get("image", {}).get("state") != "stored":
                continue
            native = specimen["native"]
            ocr = specimen["ocr_frame"]
            attempt = next(a for a in ocr["attempts"] if a["attempt"] == ocr["image"]["attempt"])
            indices = attempt["lookup_indices"]
            target = "".join(native["capture_text"][i] for i in indices)
            yield path, specimen, attempt, target, indices, previous if previous and previous[0] != target else None
            previous = target, indices


def sample_usage(processes):
    cpu = rss = peak = 0
    for process in processes:
        times = process.cpu_times()
        memory = process.memory_info()
        cpu += times.user + times.system
        rss += memory.rss
        peak += memory.peak_wset
    return cpu, rss / 2**20, peak / 2**20


def run(args, emit):
    paired = {}
    if args.paired:
        with args.paired.open(encoding="utf-8") as src:
            for line in src:
                row = json.loads(line)
                if row["type"] == "crop":
                    paired[row["file"], row["variant"]] = (row["box"], row["input_sha256"])
    rois = json.loads(args.body_rois.read_text(encoding="utf-8-sig")) if args.body_rois else {}
    records = list(inventory(args.specimen_dir, args.sessions))
    if not records:
        raise ValueError("no stored images")
    cv2.setNumThreads(1)
    os.environ["OMP_THREAD_LIMIT"] = "2"
    processes = [psutil.Process()]
    started = perf_counter()
    if args.provider == "windows":
        provider = Windows(args.windows_exe)
        processes.append(psutil.Process(provider.worker.pid))
    elif args.provider == "tesseract":
        provider = Tesseract(args.model_dir)
    else:
        provider = PaddleMobile(args.model_dir, capped=args.provider == "paddle-960")
    init_ms = 1000 * (perf_counter() - started)
    try:
        path, specimen, attempt, *_ = records[0]
        w, h = attempt["frame"]["client_crop"][2:]
        first = np.frombuffer(verify_image(path, specimen), np.uint8).reshape(h, w, 4)
        started = perf_counter()
        provider(first)
        emit({"type": "config", "provider": args.provider, "init_ms": init_ms,
              "first_full_ms": 1000*(perf_counter()-started), "sessions": args.sessions,
              "rss_after_warmup_mib": sample_usage(processes)[1]})
        del first
        rng = Random(15)
        # Full-client evaluation precedes any location-assisted run.
        phases = [[v for v in args.variants if v == "full"], [v for v in args.variants if v != "full"]]
        for variants in filter(None, phases):
            for path, specimen, attempt, target, indices, negative in records:
                native = specimen["native"]
                w, h = attempt["frame"]["client_crop"][2:]
                pixels = verify_image(path, specimen)
                client = np.frombuffer(pixels, np.uint8).reshape(h, w, 4)
                ref = renderer_cells(native)
                fixed = crops(w, h, rois.get(str(native["record_id"])))
                for repeat in range(args.repeats):
                    order = list(variants)
                    rng.shuffle(order)
                    for variant in order:
                        cpu0, _, _ = sample_usage(processes)
                        started = perf_counter()
                        box = panel_crop(client) if variant == "panel" else fixed[variant]
                        locate_ms = 1000 * (perf_counter() - started)
                        data = extract(pixels, w, h, box) if box else None
                        if box:
                            x, y, cw, ch = box
                            image = np.frombuffer(data, np.uint8).reshape(ch, cw, 4)
                            frames, recognition_ms = provider(image)
                        else:
                            schemas = {"windows": ["words"], "paddle": ["line", "ctc-estimate"],
                                       "paddle-960": ["line", "ctc-estimate", "ink"],
                                       "tesseract": ["symbols"]}[args.provider]
                            frames = {s: {"lines": [], "angle": None} for s in schemas}
                            recognition_ms = 0
                        adapter_ms = 1000 * (perf_counter() - started)
                        cpu1, rss, peak = sample_usage(processes)
                        digest = hashlib.sha256(data).hexdigest() if data is not None else None
                        if args.paired and variant != "panel" and paired[path.name, variant] != (list(box), digest):
                            raise ValueError(f"baseline crop mismatch: {path.name} {variant}")
                        for schema, frame in frames.items():
                            region = box or (0, 0, w, h)
                            scored = score(frame, target, indices, region, w, h, ref)
                            neg = score(frame, *negative, region, w, h, {}) if negative else None
                            recorded = attempt["frame"]
                            emit({"type": "score", "session": specimen["session"]["session_id"],
                                  "file": path.name, "record": native["record_id"], "client": [w, h],
                                  "kind": native["kind"], "bound": attempt["binding_at_request"],
                                  "image_sha256": specimen["ocr_frame"]["image"]["sha256"],
                                  "variant": variant, "schema": schema, "repeat": repeat, "box": box,
                                  "input_sha256": digest, "reference_count": len(ref), "frame": frame,
                                  "matches_stored_windows": (recorded.get("angle"), recorded.get("lines"))
                                  == (frame["angle"], frame["lines"]) if variant == "full" and schema == "words" else None,
                                  "negative_cells": len(neg["cells"]) if neg is not None else None,
                                  "locate_ms": locate_ms, "recognition_ms": recognition_ms,
                                  "adapter_ms": adapter_ms, "cpu_ms": 1000*(cpu1-cpu0),
                                  "rss_mib": rss, "process_peak_mib": peak, **scored})
    finally:
        if hasattr(provider, "close"):
            provider.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", nargs="+", required=True)
    parser.add_argument("--provider", choices=("paddle", "paddle-960", "windows", "tesseract"), required=True)
    parser.add_argument("--variants", nargs="+", default=["full", "panel"],
                        choices=("full", "without-footer", "upper", "lower", "body-oracle", "panel"))
    parser.add_argument("--body-rois", type=Path)
    parser.add_argument("--paired", type=Path, help="verify every fixed crop against Sol's private JSONL")
    parser.add_argument("--specimen-dir", type=Path, default=Path(".local/cs3-specimens"))
    parser.add_argument("--model-dir", type=Path, default=Path(".local"))
    parser.add_argument("--windows-exe", type=Path, default=Path(".local/i15-bench-words.exe"))
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats <= 0 or ("body-oracle" in args.variants and (not args.body_rois or len(args.sessions) != 1)):
        parser.error("use positive repeats and supply session-specific oracle crops for a single session")
    with args.output.open("x", encoding="utf-8") as out:
        run(args, lambda row: print(json.dumps(row, allow_nan=False, ensure_ascii=False), file=out, flush=True))


if __name__ == "__main__":
    main()
