"""Compare MsgWindow slot identity and body operands. Neither comparison grants a native binding."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re

from prefix_compositions import Prefix, assess, body_rows, ranking, source_plan
from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_positioning import map_page
from shizuru.engines.phyre.sen3.sen3_specimen_replay import active_bytes, operands, read_specimen, source_candidates

SYSTEM_PREPARE = 0x3D96E1
MSG_SLOT = 0x42870


def clean_body(record):
    raw = bytes.fromhex(record["prepared"]["hex"])
    span = record["prepared"]["span"]
    sep = int(span["separator"] is not None)
    start = record["prepared"]["start"]
    address = int(record["prepared"]["address"], 16)
    body = record["capture_text"]
    if (record["preparation"]["site_rva"] != SYSTEM_PREPARE or len(raw) > 4096
            or record["prepared"]["state"] != "observed"
            or record["prepared"]["end"] != start + len(raw)
            or address != int(record["preparation"]["source"], 16) + start
            or (sep and span["separator"] != start) or span["start"] != start + sep
            or span["boundary"] != 2 or span["end"] != start + len(raw)
            or record["display"]["source_offset"] != span["start"]
            or int(record["display"]["cursor"], 16) != address + sep
            or raw[:sep + 1] != b"\x03" * sep + b"\x0b" or raw[-1:] != b"\x02"
            or body_rows(raw[sep + 1:-1]) != body):
        return None
    return sep + 1


def slot_delta(inv):
    """The recorder checks the caller chain before saving the object. RBP-0x20 holds the manager."""
    first, last = (inv.get(k) or {} for k in ("binding", "exit_owner"))
    if not first.get("object") or last.get("object") != first["object"]:
        return None
    deltas = set()
    for d in inv["draws"]:
        if d.get("native_callers"):
            snapshot = bytes.fromhex(d.get("parser_locals_hex", ""))
            if len(snapshot) != 128:
                return None
            manager = int.from_bytes(snapshot[0x60:0x68], "little")
            if not manager:
                return None
            deltas.add(int(first["object"], 16) - manager)
    return deltas.pop() if len(deltas) == 1 else None


def measured_rows(record, inv, start, *, end_seq=None):
    """Compare layout up to retirement, or an explicit observed checkpoint for a live pass."""
    raw = bytes.fromhex(record["prepared"]["hex"])
    base = int(record["prepared"]["address"], 16)
    frame = int(inv["parser_base"], 16)
    if end_seq is None:
        end_seq = record["retirement"]["seq"]
    if (inv["result"] != "terminal-body-draw" or inv["mode"] != 3 or inv["caller_rva"] != 0x3019C5
            or inv.get("nested_under") is not None or not inv["exit"]
            or not record["display"]["seq"] < inv["entry"]["seq"] < inv["exit"]["seq"] < end_seq
            or int(inv["effective_source"], 16) != base or active_bytes(record, inv) != raw
            or int(inv["source"], 16) + inv["input_offset"] != base or int(inv["stack"], 16) - 0x488 != frame
            or inv["errors"] or inv["dropped"] or inv["draw_visits"] != len(inv["draws"])
            or inv["wrapper_visits"] != len(inv["wrappers"])):
        return ()
    draws = [d for d in inv["draws"] if d["native_callers"]]
    if not draws or len(inv["wrappers"]) != len(draws):
        return ()
    runs = []
    previous = inv["entry"]["seq"]
    for index, (wrapper, d) in enumerate(zip(inv["wrappers"], draws, strict=True)):
        route = d["route"]
        scratch = bytes.fromhex(d["scratch"]["hex"])
        end = start + len(scratch)
        last = index + 1 == len(draws)
        stack = int(d["registers"]["r11"], 16)
        m = operands(d)
        if (not previous < wrapper["seq"] < d["seq"] < inv["exit"]["seq"]
                or wrapper["return_rva"] != 0x304FC5 or route.get("wrapper_return_rva") != 0x304FC5
                or route.get("shared_return_rva") != 0x305A94 or route.get("status") != "stack-observed"
                or int(route["saved_frame"], 16) != stack + 0x828
                or int(wrapper["registers"]["rsp"], 16) != stack + 0x720
                or int(wrapper["registers"]["rbp"], 16) != stack + 0x828
                or int(wrapper["registers"]["r9"], 16) != frame + 0x190
                or int(d["registers"]["rdi"], 16) != frame + 0x190
                or d["buffer"] != "body" or route["flush_return_rva"] != (0x301FC2 if last else 0x3021DF)
                or int(route["saved_cursor"], 16) != base + end + 1 or d["length"] != len(scratch)
                or raw[end:end + 1] != (b"\x02" if last else b"\x01")
                or source_candidates(raw, scratch, route)["anchored_span"] != [start, end]
                or m["state"] != "recomputed" or m["font_key_matches"] != m["glyphs"]
                or any(not 0 <= g["id"] < min(d["metrics"]["count"], d["metrics"]["key_count"])
                       or g["metric_offset"] <= 0 or len(g["metric_hex"]) != 22 for g in d["glyphs"])):
            return ()
        runs.append(dict(text=scratch.decode(), x=m["origin"][0], y=m["origin"][1],
                         height=m["height"], advances=m["advances"]))
        previous = d["seq"]
        start = end + 1
    if start != len(raw):
        return ()
    try:
        return map_page(record["capture_text"], runs, measured_advances=True)
    except ValueError:
        return ()


def leading_steps(record, inv, start):
    raw = bytes.fromhex(record["prepared"]["hex"])
    events = inv["dispatch"][:start + 1]
    address = int(record["prepared"]["address"], 16)
    command = int(inv["command_owner"], 16).to_bytes(8, "little")
    if (len(events) != start + 1 or not inv["wrappers"]
            or inv["entry_command_flag"] != 0 or inv.get("exit_command_flag") != 0):
        return False
    previous = inv["entry"]["seq"]
    for offset, e in enumerate(events):
        if (not previous < e["seq"] < inv["wrappers"][0]["seq"] or e["offset"] != offset
                or e["lead"] != raw[offset] or int(e["cursor"], 16) != address + offset
                or e.get("command_flag") != 0 or not e.get("scratch_prefix_hex", "").startswith("00")
                or bytes.fromhex(e.get("parser_locals_hex", ""))[0x50:0x58] != command):
            return False
        previous = e["seq"]
    return True


def size_plan(record):
    # A prefix-only comparison under the existing #34 proof. Check what capture actually retains.
    raw = bytes.fromhex(record["prepared"]["hex"])
    voice = raw.startswith(b"\x11") and any(raw[1:3]) and raw[3:5] == b"\0\0"
    prepared = record["prepared"]
    if (prepared["span"]["separator"] is not None or record["display"]["cursor"] != prepared["address"]
            or prepared["span"]["sourceControl"] != ("leading-voice" if voice else None)):
        return None
    forms = {(False, ("#4K", "#4S")): "#4S", (True, ("#4S", "#0T")): "#0T",
             (False, ("#4S", "#T")): "#T", (True, ("#4S",)): ""}
    for (voiced, tags), retained in forms.items():
        if voiced != voice:
            continue
        offsets = [0, 5] if voice else [0]
        for tag in tags:
            if not raw.startswith(tag.encode(), offsets[-1]):
                break
            offsets.append(offsets[-1] + len(tag))
        else:
            tail = raw[offsets[-1]:-1]
            body = body_rows(tail)
            if raw[-1] == 2 and body and retained + body == record["capture_text"]:
                return Prefix(False, voice, tags, tuple(offsets), retained, body)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("--passes", action="store_true")
    args = parser.parse_args()
    seen = set()
    groups, census, history, counts = defaultdict(list), Counter(), Counter(), Counter()
    for path, short, rid, pid, decision in ranking.admission(sorted(args.store.glob("*.json.gz"))):
        packet = read_specimen(path)
        record = packet["native"]
        sid = packet["session"]["session_id"]
        key = sid, rid
        if (key in seen or sid[:8] != short or rid != record["record_id"] or pid != record["page_id"]
                or packet["session"]["executable_sha256"] != IMAGE_SHA256 or not decision["captureMatches"]):
            raise ValueError("capture or identity mismatch")
        seen.add(key)
        admitted = bool(decision["ordinary"] or decision["preparedEntry"])
        census[admitted] += 1
        history[ranking.historical_result(record), admitted] += 1
        if admitted and record["preparation"]["site_rva"] != SYSTEM_PREPARE:
            if decision["ordinary"] and not decision["preparedEntry"] and "#" in record["capture_text"]:
                plan, reason = source_plan(record)
                result = assess(record, plan, args.passes) if plan else reason
                groups[sid, f"admitted literal rows / {result}"].append(rid)
            continue
        family = ranking.residual(record)
        if record["preparation"]["site_rva"] == SYSTEM_PREPARE:
            start = clean_body(record)
            layouts, joint = set(), 0
            for inv in record["invocations"]:
                if inv["result"] != "terminal-body-draw":
                    continue
                delta = slot_delta(inv)
                cells = measured_rows(record, inv, start) if start else ()
                steps = bool(cells and leading_steps(record, inv, start))
                if cells:
                    layouts.add(cells)
                joint += steps
                counts["system terminal slot", hex(delta) if delta is not None else None] += 1
                if args.passes:
                    print(sid, pid, inv["entry"]["seq"], "slot", delta, "row cells", len(cells), "prefix and rows", steps)
            if start:
                family = "clean binary color"
                counts["clean records", len(layouts), bool(joint)] += 1
            elif admitted:
                family = "admitted system surface"
            else:
                family = "binary with trailing control" if family == "binary color" else "inline color system surface"
        elif family == "size/wait/ruby":
            size = size_plan(record)
            if size:
                family = "leading size " + assess(record, size)
            elif re.search(rb"#\d+R", bytes.fromhex(record["prepared"]["hex"])):
                family = "ruby"
            else:
                family = "wait and partial reveal"
        else:
            plan, reason = source_plan(record)
            family = f"{plan.mechanism()} / {assess(record, plan)}" if plan else reason
        groups[sid, family].append(rid)
    print("source gate", dict(census), "historical decision x current admission", dict(history))
    for (sid, family), ids in sorted(groups.items()):
        print(sid, family, sorted(ids))
    print(dict(counts))


if __name__ == "__main__":
    main()
