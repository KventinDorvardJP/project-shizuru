"""Offline exact-entry, ordinary-body comparison for the retained CS3 evidence."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_identity import FILENAME
from shizuru.engines.phyre.sen3.sen3_localization import image_stamp
from shizuru.engines.phyre.sen3.sen3_localization_pages import PREFIX, selected_page
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder
from shizuru.engines.phyre.sen3.sen3_positioning import map_page, page_lines
from shizuru.engines.phyre.sen3.sen3_script import Script
from shizuru.engines.phyre.sen3.sen3_specimen_replay import active_bytes, operands, read_specimen, source_candidates


def compare(record, invocation, body_start=3, *, projected_body=None):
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
    start = body_start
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
        text = record["capture_text"] if projected_body is None else projected_body
        cells = map_page(text, runs, measured_advances=True)
    except ValueError:
        return "layout-mismatch", ()
    return "reconstructed", cells


# Fixed comparison set, keyed by the displayed occurrence in the Chapter 2 log.
SESSION = "b9b6c97688e34a6fb841ff68dae63f2f"
PAGES = (22, 26, 42, 90, 93, 97, 151, 153, 198, 200, 201, 205, 227, 229,
         343, 346, 351, 369, 370)


def prefix_offsets(record):
    """Only the exact-start K compositions under study, plus a plain control."""
    prepared = record["prepared"]
    span = prepared["span"]
    display = record["display"]
    if (prepared["state"] != "observed" or not span or not display or span["separator"] is not None
            or span["boundary"] != 2 or span["start"] != prepared["start"] or span["end"] != prepared["end"]
            or display["source_offset"] != prepared["start"] or display["cursor"] != prepared["address"]):
        return None
    raw = bytes.fromhex(prepared["hex"])
    body = record["capture_text"]
    if not body or not 0 < len(raw) == span["end"] - span["start"] <= 4096:
        return None
    try:
        rows = page_lines(body)
    except ValueError:
        return None
    if "#" in body or any(not row.strip() for row in rows):
        return None
    offsets = [0]
    voiced = raw.startswith(b"\x11")
    if voiced:
        if span["sourceControl"] != "leading-voice" or not any(raw[1:3]) or raw[3:5] != b"\0\0":
            return None
        offsets.append(5)
    elif span["sourceControl"] is not None:
        return None
    pos = offsets[-1]
    # The voiced observation supports only the bare uppercase form.
    tag = re.match(rb"#K(?![A-Za-z0-9_])" if voiced else rb"#[1-4]?K(?![A-Za-z0-9_])", raw[pos:])
    if tag:
        offsets.append(pos + tag.end())
    elif voiced:
        return None
    if raw[offsets[-1]:] != body.encode().replace(b"\n", b"\x01") + b"\x02":
        return None
    return offsets


def compare_prefix(record, invocation, offsets, *, projected_body=None):
    outcome, cells = compare(record, invocation, offsets[-1], projected_body=projected_body)
    if not cells:
        return outcome, ()
    base = int(record["prepared"]["address"], 16)
    frame = int(invocation["parser_base"], 16)
    entered = invocation["entry"]["seq"]
    exited = invocation["exit"]["seq"]
    if (record.get("binding_change") or invocation["nested_under"] is not None
            or not record["display"]["seq"] < entered < exited < record["retirement"]["seq"]):
        return "occurrence-or-nesting", ()
    native = [d for d in invocation["draws"] if d["native_callers"]]
    for wrapper, draw in zip(invocation["wrappers"], native, strict=True):
        route = draw["route"]
        stack = int(draw["registers"]["r11"], 16)
        locals_bytes = bytes.fromhex(draw["parser_locals_hex"])
        if (not entered < wrapper["seq"] or wrapper["return_rva"] != 0x304FC5
                or int(wrapper["registers"]["rsp"], 16) != stack + 0x720
                or route["shared_return_rva"] != 0x305A94
                or int(route["saved_frame"], 16) != stack + 0x828
                or int(route["saved_cursor"], 16) != base + route["source_offset"]
                or int(draw["registers"]["rdi"], 16) != frame + 0x190
                or int.from_bytes(locals_bytes[0x50:0x58], "little") != int(invocation["command_owner"], 16)):
            return "stack-or-command-owner", ()
    raw = bytes.fromhex(record["prepared"]["hex"])
    events = invocation["dispatch"][:len(offsets)]
    # The recorder keeps the first dispatch even in its lower-detail windows.
    previous = entered
    for event, offset in zip(events, offsets):
        if (event["offset"] != offset or event["cursor"] != hex(base + offset)
                or event["lead"] != raw[offset] or event["command_flag"] != 0
                or not previous < event["seq"] < invocation["wrappers"][0]["seq"]):
            return "dispatch-mismatch", ()
        previous = event["seq"]
    if len(events) != len(offsets):
        return "prefix-unobserved", cells
    return "prefix-and-rows", cells


def receipts(log):
    result = {}
    ocr_pages = set()
    with log.open(encoding="utf8") as stream:
        for line in stream:
            event = json.loads(line)
            if event.get("type") == "console" and event.get("source") == "backend":
                try:
                    event = json.loads(event["message"])
                except ValueError:
                    continue
            if not isinstance(event, dict) or event.get("session_id") != SESSION or event.get("page_id") not in PAGES:
                continue
            page_id = event["page_id"]
            if event.get("script_identity_status") == "qualified":
                identity = event["script_identity"]
                if result.setdefault(page_id, identity) != identity:
                    raise ValueError("conflicting qualified identity")
            if (event["type"] == "active-page" and event.get("position_source") == "ocr"
                    and event.get("state") == "sampled" and event["cell_count"] > 0):
                ocr_pages.add(page_id)
    return result, ocr_pages


def installed_page(game, decoder, identity, prepared):
    if identity is None:
        return "no qualified identity"
    if identity["family"] not in ("scena", "talk") or not FILENAME.fullmatch(identity["filename"]):
        raise ValueError("unsupported script resource")
    data = (game / "data/scripts" / identity["family"] / "dat" / identity["filename"]).read_bytes()
    pc = identity["pc"]
    if (sha256(data).hexdigest() != identity["resource_sha256"] or len(data) != identity["resource_size"]
            or identity["executable_sha256"] != IMAGE_SHA256 or data[pc] != identity["opcode"]):
        raise ValueError("installed source identity mismatch")
    script = Script(data)
    function = script.function(script.containing(pc), decoder.bind(data))
    command, = (raw for address, raw in function.talks.values() if address == pc)
    page = selected_page(command, 0, len(command), identity["page_start"], identity["page_end"])
    span = prepared["span"]
    if (page.start != span["start"] or page.end != span["end"]
            or span["boundary"] != identity["page_boundary"]):
        raise ValueError("recorded page span mismatch")
    operand = command[PREFIX[data[pc]]:]
    if (operand[page.end - 1] != span["boundary"]
            or operand[prepared["start"]:prepared["end"]] != bytes.fromhex(prepared["hex"])):
        raise ValueError("installed and prepared bytes differ")
    return f'{identity["filename"]}@{pc:x}[{page.start},{page.end})'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="private Chapter 2 snapshot directory")
    parser.add_argument("game", type=Path)
    parser.add_argument("--decoder", type=Path, default=Path(".local/cs3-decoder/cs3_decoder.dll"))
    args = parser.parse_args()
    log, = args.archive.glob("*_full.log")
    identities, ocr_pages = receipts(log)
    decoder = SenScriptsDecoder(args.decoder)
    image_stamp(args.game)
    for pid in PAGES:
        path, = (args.archive / "specimens").glob(f"*-{pid:06}-*.json.gz")
        packet = read_specimen(path)
        record = packet["native"]
        if (packet["session"]["session_id"] != SESSION or record["page_id"] != pid
                or packet["session"]["executable_sha256"] != IMAGE_SHA256):
            raise ValueError("specimen receipt mismatch")
        source = installed_page(args.game, decoder, identities.get(pid), record["prepared"])
        offsets = prefix_offsets(record)
        outcomes = Counter()
        layouts = set()
        for invocation in record["invocations"]:
            if offsets is None:
                outcomes[invocation["result"]] += 1
                continue
            try:
                outcome, cells = compare_prefix(record, invocation, offsets)
            except (KeyError, TypeError, ValueError) as error:
                # Bounded packets can omit a register, a local or the retirement receipt.
                outcome, cells = f"unusable-operand ({type(error).__name__})", ()
            outcomes[outcome] += 1
            if cells:
                layouts.add(cells)
        visits = [d["visits"] for d in record["decisions"] if d["mapper"] == "native-qualified"]
        print(pid, source, offsets, dict(outcomes), "layouts", len(layouts),
              "cells", sorted({len(cells) for cells in layouts}), "recorded native visits", visits,
              "OCR sampled", pid in ocr_pages, record["retirement"]["reason"])


if __name__ == "__main__":
    main()
