"""Aggregate issue #15 comparisons without emitting any captured text or pixels."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path

from cs3_ocr_benchmark_summary import timings


def coverage(rows):
    offsets = [v for row in rows for v in row["native_offsets"]]
    negatives = [r["negative_cells"] for r in rows if r["negative_cells"] is not None]
    return {
        "pictures": len(rows), "with_cells": sum(bool(r["cells"]) for r in rows),
        "tokens": sum(len(r["cells"]) for r in rows), "authored": sum(r["target_tokens"] for r in rows),
        "exact_rows": sum(r["exact_rows"] for r in rows), "rows": sum(r["target_rows"] for r in rows),
        "anchored": len(offsets), "inside": sum(v["inside"] for v in offsets),
        "offset_native_px": timings(math.hypot(v["dx"], v["dy"]) for v in offsets),
        "previous_target_positive": sum(bool(n) for n in negatives), "previous_target_tests": len(negatives),
    }


def evidence(rows, ordinary):
    groups = {"all": rows, "control": [r for r in rows if r["kind"] == "control"],
              "bound_failure": [r for r in rows if r["kind"] == "failure" and r["bound"]],
              "unbound": [r for r in rows if not r["bound"]]}
    if ordinary:
        groups.update(complete=[r for r in rows if r["record"] not in (1, 4, 6, 11)],
                      partial=[r for r in rows if r["record"] in (1, 6, 11)],
                      wrong=[r for r in rows if r["record"] == 4])
    return {k: coverage(v) for k, v in groups.items()}


def summarize(paths, ordinary):
    configs = []
    runs = defaultdict(list)
    for path in paths:
        with path.open(encoding="utf-8") as src:
            config = json.loads(next(src))
            configs.append(config)
            for line in src:
                row = json.loads(line)
                runs[config["provider"], row["schema"], row["variant"]].append(row)

    summary = {"configs": configs, "variants": {}, "if_empty": {}}
    first = {}
    for key, rows in runs.items():
        name = "/".join(key)
        originals = {r["file"]: r for r in rows if r["repeat"] == 0}
        if len(originals) != sum(r["repeat"] == 0 for r in rows):
            raise ValueError(f"duplicate first results: {name}")
        first[name] = originals
        values = list(originals.values())
        summary["variants"][name] = {
            **evidence(values, ordinary),
            "unlocated": sum(r["box"] is None for r in values),
            "states": Counter(r["state"] for r in values),
            "timings": {k: timings(r[k] for r in rows) for k in
                        ("recognition_ms", "locate_ms", "adapter_ms", "alignment_ms", "cpu_ms", "rss_mib")},
            "peak_mib": max(r["process_peak_mib"] for r in rows),
            "different_repeats": sum((r["frame"]["lines"], r["frame"]["angle"], r["cells"]) !=
                                     (originals[r["file"]]["frame"]["lines"],
                                      originals[r["file"]]["frame"]["angle"], originals[r["file"]]["cells"])
                                     for r in rows if r["repeat"]),
            "same_as_recorded": sum(r["matches_stored_windows"] is True for r in values),
        }
    # Simulate serial work on the same pixels. A second pass is requested only
    # on abstention. Never merge cells from competing sources or future frames.
    base = first.get("windows/words/panel", {})
    full = first.get("windows/words/full", {})
    policies = [(name,) for name in ("windows/words/full", "paddle/ctc-estimate/full", "paddle-960/ctc-estimate/full",
                                     "paddle-960/ink/full", "paddle-960/ctc-estimate/panel", "tesseract/symbols/panel")]
    policies.append(("windows/words/full", "paddle-960/ctc-estimate/full"))
    policies.append(("windows/words/full", "paddle-960/ctc-neutral/full"))
    for stages in policies:
        if not base or any(base.keys() != first.get(name, {}).keys() for name in (*stages, "windows/words/full")):
            continue
        chosen, latency = [], []
        calls = Counter()
        for filename, row in base.items():
            work = row["adapter_ms"] + row["alignment_ms"]
            # A wrong target can cause a different first-pass decision.
            negative = row["negative_cells"]
            if negative == 0:
                for name in stages:
                    negative = first[name][filename]["negative_cells"]
                    if negative:
                        break
            for name in stages:
                if row["cells"]:
                    break
                row = first[name][filename]
                calls[name] += 1
                work += row["adapter_ms"] + row["alignment_ms"]
            chosen.append({**row, "negative_cells": negative})
            latency.append(work)
        result = evidence(chosen, ordinary)
        result.update(calls=calls, modeled_ms=timings(latency), gains=0, losses=0, gained_indices=0, lost_indices=0)
        for row in chosen:
            before = {c["char_index"] for c in full[row["file"]]["cells"]}
            after = {c["char_index"] for c in row["cells"]}
            result["gains"] += bool(after) and not before
            result["losses"] += bool(before) and not after
            result["gained_indices"] += len(after - before)
            result["lost_indices"] += len(before - after)
        summary["if_empty"][" then ".join(stages)] = result
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--ordinary", action="store_true", help="apply Sol's reveal labels to his 12-image cohort")
    args = parser.parse_args()
    print(json.dumps(summarize(args.paths, args.ordinary), indent=2))
