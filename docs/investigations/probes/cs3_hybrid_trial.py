"""Run the production hybrid recognizers on verified private specimen frames."""

import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter, perf_counter_ns

from shizuru.engines.phyre.sen3.sen3_ocr import Job, WORKER
from shizuru.engines.phyre.sen3.sen3_ocr_hybrid import HybridScanner, localize_stage
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen, renderer_cells, verify_image


def run(scanner, files, emit, challenges):
    previous = None
    for path in files:
        specimen = read_specimen(path)
        native = specimen["native"]
        pixels = verify_image(path, specimen)
        if pixels is None:
            continue
        ocr = specimen["ocr_frame"]
        attempt = next(attempt for attempt in ocr["attempts"] if attempt["attempt"] == ocr["image"]["attempt"])
        width, height = attempt["frame"]["client_crop"][2:]
        indices = attempt["lookup_indices"]
        target = "".join(native["capture_text"][i] for i in indices)
        bound = attempt["binding_at_request"]
        job = Job(native["page_id"], 1, {"Width": width, "Height": height}, perf_counter_ns(),
                  1, "fallback", False, bound, target, indices)
        frame = {}
        started = perf_counter()
        cells = scanner.recognize(job, frame, pixels)
        elapsed = (perf_counter() - started) * 1000
        reference = renderer_cells(native)
        compared = [cell for cell in cells if cell.char_index in reference]
        inside = 0
        for cell in compared:
            left, top, right, bottom = reference[cell.char_index]
            inside += left <= (cell.left + cell.right) / 2 < right and top <= (cell.top + cell.bottom) / 2 < bottom
        wrong = 0
        stage = frame["selected_stage"]
        challenge = {}
        if stage is not None and previous and previous[0] != target:
            wrong = len(localize_stage(*previous, frame["stages"][stage], width, height)[0])
        if native["record_id"] in challenges and previous and previous[0] != target:
            wrong_frame = {}
            wrong_job = replace(job, text=previous[0], indices=previous[1], started=perf_counter_ns())
            wrong_cells = scanner.recognize(wrong_job, wrong_frame, pixels)
            challenge = {"wrong_previous_full_pipeline": len(wrong_cells),
                         "wrong_previous_decisions": wrong_frame["hybrid_decisions"]}
        previous = (target, indices)
        emit({"file": path.name, "page": native["page_id"], "kind": native["kind"], "bound": bound,
              "image_sha256": ocr["image"]["sha256"], "provider": frame.get("provider"),
              "selected_stage": stage, "cells": len(cells), "compared": len(compared), "inside": inside,
              "wrong_previous_on_selected_stage": wrong, "wall_ms": elapsed, "decisions": frame["hybrid_decisions"],
              **challenge})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", nargs="+", required=True)
    parser.add_argument("--challenge-records", type=int, nargs="+", default=[],
                        help="also run the pipeline against the preceding scored image's target for these record IDs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    scanner = HybridScanner(WORKER, lambda _job: True)
    try:
        with args.output.open("x", encoding="utf-8") as output:
            for session in args.sessions:
                rows = []
                def emit(row):
                    rows.append(row)
                    print(json.dumps(row), file=output, flush=True)
                run(scanner, sorted(Path(".local/cs3-specimens").glob(f"*-{session}-*.json.gz")), emit,
                    set(args.challenge_records))
                failures = [row for row in rows if row["bound"] and row["kind"] == "failure"]
                print(session, "frames", len(rows), "providers", dict(Counter(row["provider"] for row in rows)),
                      "bound failures", sum(row["cells"] > 0 for row in failures), "/", len(failures),
                      "centers", sum(row["inside"] for row in rows), "/", sum(row["compared"] for row in rows),
                      "median stage pipeline ms", round(median(row["wall_ms"] for row in rows), 1))
    finally:
        scanner.close()


if __name__ == "__main__":
    main()
