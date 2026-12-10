"""Compare exact-start #4K and qualified #3K pages in one private specimen store."""

import argparse
from collections import Counter
from pathlib import Path

from shizuru.sen3_positioning import map_page
from shizuru.sen3_specimen_replay import active_bytes, operands, read_specimen, source_candidates


def prefix(record):
    prepared = record["prepared"]
    span = prepared.get("span") or {}
    text = record.get("capture_text")
    if (prepared["state"] != "observed" or span.get("separator") is not None
            or span.get("start") != prepared["start"] or span.get("end") != prepared["end"]
            or (record.get("display") or {}).get("source_offset") != prepared["start"]
            or span.get("boundary") != 2 or span.get("sourceControl") is not None
            or not text or "#" in text):
        return None
    source = bytes.fromhex(prepared["hex"])
    tag = source[:3]
    if tag in (b"#3K", b"#4K") and source == tag + text.encode().replace(b"\n", b"\x01") + b"\x02":
        return tag.decode()
    return None


def compare(record, invocation):
    """Test one recorded invocation. Keep incomplete passes independent."""
    if invocation["result"] != "terminal-body-draw":
        return invocation["result"], ()
    prepared = record["prepared"]
    address = prepared["address"]
    owners = [invocation.get(name) or {} for name in ("binding", "exit_owner")]
    if (not invocation.get("exit") or invocation["mode"] != 3 or invocation["caller_rva"] != 0x3019C5
            or invocation["effective_source"] != address or invocation["active_source"]["state"] != "matches-prepared"
            or any(not o.get("typed") or not o.get("current") or o.get("effective") != address
                   or o.get("object") != record.get("bound_object") for o in owners)):
        return "entry-or-binding", ()
    source = active_bytes(record, invocation)
    if source != bytes.fromhex(prepared["hex"]):
        return "source-mismatch", ()
    wrappers = invocation["wrappers"]
    draws = invocation["draws"]
    if (invocation["errors"] or invocation["dropped"] or invocation["wrapper_visits"] != len(wrappers)
            or invocation["draw_visits"] != len(draws) or any(type(d.get("native_callers")) is not bool for d in draws)):
        return "incomplete-observation", ()
    native = [d for d in draws if d["native_callers"]]
    if not native or len(wrappers) != len(native):
        return "unaccounted-route", ()
    if (invocation.get("entry_command_flag") != 0 or invocation.get("exit_command_flag") != 0
            or any(event.get("command_flag") != 0 for event in invocation["dispatch"])):
        return "command-state", ()

    runs = []
    start = 3
    for index, (wrapper, draw) in enumerate(zip(wrappers, native, strict=True)):
        last = index == len(native) - 1
        end_seq = invocation["exit"]["seq"] if last else wrappers[index + 1]["seq"]
        route = draw.get("route") or {}
        if (not wrapper["seq"] < draw["seq"] < end_seq or wrapper["return_rva"] != route.get("wrapper_return_rva")
                or draw["buffer"] != "body" or route.get("flush_return_rva") != (0x301FC2 if last else 0x3021DF)
                or draw.get("command_flag") != 0):
            return "route-or-command-state", ()
        metrics = operands(draw)
        if metrics["state"] != "recomputed" or metrics["font_key_matches"] != metrics["glyphs"]:
            return "glyph-operands", ()
        scratch = bytes.fromhex(draw["scratch"]["hex"])
        end = start + len(scratch)
        span = source_candidates(source, scratch, route)["anchored_span"]
        if span != [start, end] or source[end:end + 1] != (b"\x02" if last else b"\x01"):
            return "row-span", ()
        x, y = metrics["origin"]
        runs.append(dict(text=scratch.decode(), x=x, y=y, height=metrics["height"], advances=metrics["advances"]))
        start = end + 1
    if start != len(source):
        return "incomplete-source", ()
    try:
        cells = map_page(record["capture_text"], runs, measured_advances=True)
    except ValueError:
        return "layout-mismatch", ()
    return "reconstructed", cells


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    paths = sorted(args.directory.glob("*.json.gz"))
    if not paths:
        parser.error("no specimen metadata found in the input directory")
    seen = set()
    for path in paths:
        packet = read_specimen(path)
        record = packet["native"]
        tag = prefix(record)
        if not tag:
            continue
        key = packet["session"]["session_id"], record["record_id"]
        if key in seen:
            raise ValueError("multiple versions of one record in input directory")
        seen.add(key)
        outcomes = Counter()
        layouts = set()
        for invocation in record["invocations"]:
            outcome, cells = compare(record, invocation)
            outcomes[outcome] += 1
            if cells:
                layouts.add(cells)
        print(key[0][:8], key[1], record["page_id"], tag, dict(outcomes),
              "distinct layouts", len(layouts), "cell counts", sorted({len(cells) for cells in layouts}))


if __name__ == "__main__":
    main()
