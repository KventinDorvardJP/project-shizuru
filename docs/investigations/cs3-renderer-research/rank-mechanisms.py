"""Compare retained occurrences at the current source gate and test bounded prefix hypotheses."""

import argparse
from collections import Counter, defaultdict
from itertools import batched
import json
from pathlib import Path
import re
import subprocess

from body_correspondence import compare_prefix, prefix_offsets
from shizuru.engines.phyre.sen3.sen3_positioning import page_lines
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen


def admission(paths):
    # Use the production decoder via #27's reader. Batch for Windows command-line limits.
    reader = Path(__file__).with_name("replay-source.cjs")
    for batch in batched(paths, 32):
        result = subprocess.run(["node", reader, *batch], text=True, capture_output=True, check=True)
        for path, line in zip(batch, result.stdout.splitlines(), strict=True):
            session, record_id, page_id, payload = line.split(" ", 3)
            yield path, session, int(record_id), int(page_id), json.loads(payload)


def historical_result(record):
    decisions = [d for d in record["decisions"] if d["mapper"] == "native-qualified"]
    if not decisions:
        return "no decision"
    last = decisions[-1]
    if last["error"] is None:
        return "sampled"
    if last["error"] == "no complete corresponding body draw within sampling limits":
        return "exhausted"
    if last["visits"] == 0 and last["error"] in {
        "page uses controls outside the ordinary geometry path",
        "renderer correspondence for #M_A pages is unverified",
        "renderer correspondence for capture-only controls is unverified",
    }:
        return "rejected"
    raise ValueError("unclassified historical decision")


def plan(record):
    """Only byte-exact, single-prefix families with an ordinary body; offsets from effective entry."""
    prepared = record["prepared"]
    span = prepared["span"]
    raw = bytes.fromhex(prepared["hex"])
    separator = int(span["separator"] is not None)
    display = record["display"]
    if (span["boundary"] != 2 or raw[-1:] != b"\x02" or raw.startswith(b"\x03") != bool(separator)
            or (separator and span["separator"] != prepared["start"])
            or span["start"] != prepared["start"] + separator or span["end"] != prepared["end"]
            or len(raw) != prepared["end"] - prepared["start"]
            or display["source_offset"] != span["start"]
            or int(display["cursor"], 16) != int(prepared["address"], 16) + separator):
        return None
    offsets = [0, 1] if separator else [0]
    voice = raw[separator] == 0x11
    if voice:
        if not any(raw[separator + 1:separator + 3]) or raw[separator + 3:separator + 5] != b"\0\0":
            return None
        offsets.append(separator + 5)
    if span["sourceControl"] != ("leading-voice" if voice else None):
        return None
    start = offsets[-1]
    captured = record["capture_text"]
    body = captured
    token = re.match(rb"#([1-9])P(?![A-Za-z0-9_])", raw[start:])
    if token and not separator:
        if not captured.startswith(token[0].decode("ascii")):
            return None
        body = captured[3:]
        family = "plain P1/2" if not voice and token[1] in (b"1", b"2") else "other sole P"
        offsets.append(start + 3)
    elif separator:
        triple = re.match(rb"(#E(?:_\d|\[\d\]))(#M_\d)(#B_0)(?![A-Za-z0-9_])", raw[start:])
        if not triple:
            return None
        offsets.extend(start + triple.end(i) for i in (1, 2, 3))
        family = "separator presentation"
    else:
        offsets = prefix_offsets(record)
        if offsets is None or offsets == [0]:
            return None
        family = "accepted K"
    if "#" in body or raw[offsets[-1]:] != body.encode().replace(b"\n", b"\x01") + b"\x02":
        return None
    try:
        if not all(row.strip() for row in page_lines(body)):
            return None
    except ValueError:
        return None
    return family, offsets, body


def residual(record):
    prepared = record["prepared"]
    raw = bytes.fromhex(prepared["hex"])
    start = int(prepared["span"]["separator"] is not None)
    if raw[start] == 0x0b:
        return "binary color"
    if any(tag in raw for tag in (b"#4S", b"#18W", b"#1000W")) or re.search(rb"#\d+R", raw):
        return "size/wait/ruby"
    if raw[start] == 0x11:
        start += 5
    if raw[start:].startswith((b"#E", b"#e")):
        return "other expression compositions"
    return "other controls or entry"


def compare_passes(record, offsets, body, show_passes):
    outcomes = Counter()
    layouts = set()
    for invocation in record["invocations"]:
        outcome, cells = compare_prefix(record, invocation, offsets, projected_body=body)
        if outcome == "prefix-and-rows":
            dispatch = invocation["dispatch"][:len(offsets)]
            owner = int(invocation["command_owner"], 16).to_bytes(8, "little")
            if (int(invocation["stack"], 16) - 0x488 != int(invocation["parser_base"], 16)
                    or int(invocation["source"], 16) + invocation["input_offset"] != int(invocation["effective_source"], 16)
                    or any(bytes.fromhex(e.get("parser_locals_hex", ""))[0x50:0x58] != owner for e in dispatch)):
                outcome, cells = "frame-or-command-owner-unverified", ()
        outcomes[outcome] += 1
        if cells:
            layouts.add(cells)
        if show_passes:
            observed = [e["offset"] for e in invocation["dispatch"][:len(offsets)]]
            print("  pass", invocation["entry"]["seq"], outcome, "prefix", observed, "expected", offsets,
                  "wrappers/draw visits", invocation["wrapper_visits"], invocation["draw_visits"],
                  "body cells", len(cells))
    if len(layouts) > 1:
        return "conflicting layouts", outcomes
    if outcomes["prefix-and-rows"]:
        return "prefix and rows", outcomes
    if outcomes["prefix-unobserved"]:
        return "rows only", outcomes
    return "unresolved", outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path, help="reconciled rolling v1/v2 metadata directory")
    parser.add_argument("--details", action="store_true", help="include per-occurrence IDs and counts")
    parser.add_argument("--case", action="append", default=[], help="show passes for session-prefix:page")
    args = parser.parse_args()
    paths = sorted(args.store.glob("*.json.gz"))
    if not paths:
        parser.error("no specimen files")
    keys = set()
    matrix = Counter()
    groups = defaultdict(Counter)
    receipts = Counter()
    for path, prefix, rid, pid, decoded in admission(paths):
        packet = read_specimen(path)
        record = packet["native"]
        session = packet["session"]["session_id"]
        key = session, record["record_id"]
        if key in keys or (prefix, rid, pid) != (session[:8], key[1], record["page_id"]):
            raise ValueError("duplicate or mismatched occurrence")
        keys.add(key)
        if not decoded["captureMatches"]:
            raise ValueError("capture differs")
        admitted = bool(decoded["ordinary"] or decoded["preparedEntry"])
        rows = record["capture_text"].split("\n")
        if admitted and (decoded.get("detail") or len(rows) > 128 or "" in rows or len(set(rows)) != len(rows)):
            raise ValueError("additional source/row gate requires inspection")
        history = historical_result(record)
        candidate = plan(record)
        family = candidate[0] if candidate else residual(record)
        if history == "sampled":
            family = "recorded success"
        elif admitted and family not in ("accepted K", "plain P1/2", "other sole P"):
            family = "other admitted"
        matrix[history, admitted] += 1
        status, passes = "unassessed", {}
        selected = f"{prefix}:{pid}" in args.case
        if selected:
            print(prefix, pid, family)
        if candidate:
            status, passes = compare_passes(record, *candidate[1:], selected)
        stats = groups[family]
        stats[status] += 1
        if "#" in record["capture_text"]:
            stats["retained hash"] += 1
        terminal = [i for i in record["invocations"] if i["result"] == "terminal-body-draw"]
        if not terminal:
            stats["no retained terminal draw"] += 1
        elif any(all((i.get(k) or {}).get("current") and (i.get(k) or {}).get("typed")
                     for k in ("binding", "exit_owner")) for i in terminal):
            stats["typed current at both terminal endpoints"] += 1
        receipts[family, history, admitted] += 1
        ocr = any(event["type"] == "active-page" and event.get("position_source") == "ocr"
                  and event["state"] == "sampled" and event["cell_count"] > 0
                  for event in packet["host_positions"])
        if ocr:
            stats["OCR receipt"] += 1
        if status == "prefix and rows" and ocr:
            stats["both"] += 1
        if args.details or selected:
            form = ""
            if candidate:
                source = bytes.fromhex(record["prepared"]["hex"])
                start = int(source.startswith(b"\x03"))
                voiced = source[start] == 0x11
                tags = source[start + 5 * voiced:candidate[1][-1]].decode("ascii")
                form = ("voice " if voiced else "") + tags
            print(prefix, pid, history, admitted, family, form, status, dict(passes))
    print("last native decision / current source admission", dict(matrix))
    for family, stats in sorted(groups.items()):
        print(family, dict(stats), [(h, a, n) for (f, h, a), n in receipts.items() if f == family])


if __name__ == "__main__":
    main()
