"""Inspect or replay a private CS3 specimen without attaching to the game."""

import argparse
import gzip
import json
import math
import struct
import sys
from pathlib import Path

from .sen3_specimens import MAX_PACKET, SCHEMA, VERSION


def read_specimen(path):
    with gzip.open(path, "rb") as stream:
        raw = stream.read(MAX_PACKET + 1)
    if len(raw) > MAX_PACKET:
        raise ValueError("specimen exceeds the uncompressed read limit")
    specimen = json.loads(raw)
    if not isinstance(specimen, dict) or (specimen.get("schema"), specimen.get("version")) != (SCHEMA, VERSION):
        raise ValueError("unsupported CS3 specimen schema or version")
    return specimen


def active_bytes(record, invocation):
    sample = invocation.get("active_source", {})
    if sample.get("state") != "matches-prepared":
        return bytes.fromhex(sample.get("hex", ""))
    prepared = record["prepared"]
    start = invocation["source_offset_in_preparation"] - prepared["start"]
    return bytes.fromhex(prepared["hex"])[start:start + sample["bytes"]]


def source_candidates(source, scratch, route):
    candidates = []
    if not scratch:
        return {"state": "empty-scratch", "literal_candidates": candidates}
    start = source.find(scratch)
    while start != -1:
        candidates.append([start, start + len(scratch)])
        start = source.find(scratch, start + 1)

    position = route.get("source_offset")
    caller = route.get("flush_return_rva")
    end = None
    if route.get("status") == "stack-observed" and type(position) is int and 0 <= position <= len(source):
        if caller == 0x304AA4:
            end = position
        elif position and ((caller == 0x301FC2 and source[position - 1] in (0, 2)) or
                           (caller == 0x3021DF and source[position - 1] in (1, 10)) or
                           (caller == 0x303C70 and source[position - 1] == 35)):
            end = position - 1
        elif caller == 0x302D75 and position >= 2 and source[position - 2:position] == b"\\n":
            end = position - 2

    anchored = [end - len(scratch), end] if end is not None else None
    return {"state": "anchored" if anchored in candidates else "unanchored", "literal_candidates": candidates,
            "anchored_span": anchored if anchored in candidates else None}


def operands(draw):
    if draw.get("native_callers") is not True:
        return {"state": "native-route-unobserved"}
    if draw.get("glyph_state") != "terminated":
        return {"state": draw.get("glyph_state", "glyphs-unobserved")}
    scratch = draw.get("scratch", {})
    if scratch.get("state") != "observed":
        return {"state": "scratch-incomplete"}
    try:
        text = bytes.fromhex(scratch["hex"]).decode("utf-8")
    except UnicodeError:
        return {"state": "invalid-utf8"}
    glyphs = draw["glyphs"]
    if len(glyphs) != len(text):
        return {"state": "count-mismatch", "scalars": len(text), "glyphs": len(glyphs)}
    metrics = draw["metrics"]
    key_matches = sum(glyph.get("key") == ord(char) for char, glyph in zip(text, glyphs, strict=True))
    result = {"glyphs": len(glyphs), "font_key_matches": key_matches}
    if not glyphs:
        return {**result, "state": "observed-empty"}
    try:
        def read_float(field):
            return struct.unpack("<f", struct.pack("<I", metrics[field]))[0]

        x, y, height, stretch = (read_float(field) for field in ("x_bits", "y_bits", "height_bits", "stretch_bits"))
        base, half, units = (metrics[field] for field in ("fixed", "half", "units"))
        transform = int(metrics["transform"], 16)
        if transform:
            return {**result, "state": "transform-unavailable"}
        if not all(map(math.isfinite, (x, y, height, stretch))) or min(height, stretch, base, units) <= 0:
            return {**result, "state": "invalid-metrics"}
        advances = []
        for glyph in glyphs:
            metric = bytes.fromhex(glyph["metric_hex"])
            width = int.from_bytes(metric[:2], "little", signed=True)
            minimum = (half if half >= 0 else base >> 1) if metric[10] & 1 else base
            advances.append(max(width, minimum) * height * stretch / units)
        if not all(math.isfinite(advance) and advance > 0 for advance in advances):
            return {**result, "state": "invalid-advances"}
        return {**result, "state": "recomputed", "origin": [x, y], "height": height, "advances": advances}
    except (KeyError, IndexError, TypeError, ValueError, struct.error):
        return {**result, "state": "operands-missing"}


def inspect(specimen, *, replay=False):
    record = specimen["native"]
    result = {key: record.get(key) for key in ("record_id", "page_id", "kind", "final", "setup", "first_failure",
              "first_binding", "first_failed_invocation", "first_terminal_invocation", "recovery_invocation",
              "first_renderer_anomaly", "mapper_failure",
              "retirement", "invocation_count", "invocations_evicted", "writer_truncated_invocations", "transport")}
    result.update(session_id=specimen["session"]["session_id"], preparation=record["preparation"],
                  display=record["display"], prepared_state=record["prepared"]["state"],
                  capture_scalars=None if record["capture_text"] is None else len(record["capture_text"]),
                  decisions=record["decisions"], host_positions=specimen["host_positions"], viewport=specimen["viewport"],
                  windows=record["windows"], writer=specimen["writer"])
    invocations = result["invocations"] = []
    for invocation in record.get("invocations", ()):
        item = {key: invocation.get(key) for key in ("entry", "exit", "caller_rva", "mode", "binding", "result",
                "dispatch_visits", "dispatch_skipped", "wrapper_visits", "draw_visits", "dropped", "stop_reason")}
        item["active_source_state"] = invocation.get("active_source", {}).get("state", "unreadable")
        if replay:
            source = active_bytes(record, invocation)
            item["draws"] = []
            for draw in invocation["draws"]:
                scratch = draw.get("scratch", {})
                if scratch.get("state") == "observed":
                    run = bytes.fromhex(scratch["hex"])
                    alignment = source_candidates(source, run, draw.get("route", {})) if source or not run else {
                        "state": "active-source-unobserved"}
                else:
                    alignment = {"state": scratch.get("state", "scratch-unobserved")}
                item["draws"].append({"seq": draw["seq"], "buffer": draw["buffer"], "route": draw.get("route"),
                                      "source": alignment, "metrics": operands(draw)})
        invocations.append(item)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true", help="recompute literal spans and native run metrics")
    mode.add_argument("--raw", action="store_true", help="print complete private contents, including gameplay text")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    failed = False
    for path in args.paths:
        try:
            specimen = read_specimen(path)
            result = specimen if args.raw else inspect(specimen, replay=args.replay)
            print(json.dumps({"file": path.name, "specimen": result}, ensure_ascii=False, allow_nan=False))
        except (OSError, ValueError, EOFError, KeyError, TypeError) as error:
            print(f"{path.name}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
