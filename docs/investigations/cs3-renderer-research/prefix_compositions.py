"""Compare recorded CS3 prefix transitions and complete body operands, one invocation at a time."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import re

from body_correspondence import compare_prefix, installed_page
from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_active import lookup_projection
from shizuru.engines.phyre.sen3.sen3_localization import RESOURCE_LIMIT, image_stamp, load_index, read_snapshot, resource_paths
from shizuru.engines.phyre.sen3.sen3_localization_pages import PREFIX, selected_page
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder
from shizuru.engines.phyre.sen3.sen3_positioning import page_lines
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen

ranking = import_module("rank-mechanisms")
# This is a tokenizer for the research cohort. Recognizing a tag makes no renderer claim.
TAG = re.compile(rb"#(?:[EeMBH](?:_[0-9A-Z]|\[[0-9A-Z]{1,99}\])|[0-9]*[KFTPCU])(?![a-zA-Z0-9_])")
OMITTED = re.compile(r"#(?:E\[[0-9]+\]|[EMB]_[0-9]+|[0-9]*[KU])")
RESIDUAL = ("other expression compositions", "other controls or entry")


@dataclass(frozen=True)
class Prefix:
    separator: bool
    voice: bool
    tags: tuple
    offsets: tuple
    retained: str
    body: str

    def mechanism(self):
        if any(re.search(r"\[[0-9A-Z]{2,}\]", tag) for tag in self.tags):
            return "long bracket payload"
        if any(tag.endswith("U") for tag in self.tags):
            return "U state selector"
        if any(tag.endswith("C") for tag in self.tags):
            return "C with initially empty body"
        if any(tag.endswith(("P", "T")) for tag in self.tags):
            return "P/T state writes"
        if any(tag.endswith("F") for tag in self.tags):
            return "shared K/F skip"
        return "presentation, " + ("retained" if self.retained else "omitted")


def body_rows(tail):
    if b"#" in tail or b"\\" in tail or any(byte < 32 and byte != 1 for byte in tail):
        return None
    try:
        body = tail.replace(b"\x01", b"\n").decode("utf-8")
        if all(row.strip() for row in page_lines(body)):
            return body
    except ValueError:
        pass
    return None


def source_plan(record):
    prepared, display = record["prepared"], record["display"]
    span, prep = prepared["span"], record["preparation"]
    raw = bytes.fromhex(prepared["hex"])
    separator = span["separator"] is not None
    if (prepared["state"] != "observed" or not 0 < len(raw) <= 4096
            or prepared["end"] - prepared["start"] != len(raw) or span["end"] != prepared["end"]
            or raw[-1] != 2 or span["boundary"] != 2 or raw.startswith(b"\x03") != separator
            or (separator and span["separator"] != prepared["start"])
            or span["start"] != prepared["start"] + separator or display["source_offset"] != span["start"]
            or int(prepared["address"], 16) != int(prep["source"], 16) + prepared["start"]
            or int(display["cursor"], 16) != int(prepared["address"], 16) + separator
            or not prep["source_copied"]["seq"] <= prep["decoded"]["seq"] < display["seq"]):
        return None, "entry mismatch"
    offsets = [0, 1] if separator else [0]
    start = offsets[-1]
    voice = raw[start] == 0x11
    if voice:
        if len(raw) < start + 6 or not any(raw[start + 1:start + 3]) or raw[start + 3:start + 5] != b"\0\0":
            return None, "voice operand"
        offsets.append(start + 5)
    if span["sourceControl"] != ("leading-voice" if voice else None):
        return None, "binary or inline controls"
    tags = []
    while match := TAG.match(raw, offsets[-1]):
        tags.append(match[0].decode("ascii"))
        offsets.append(match.end())
    body = body_rows(raw[offsets[-1]:-1])
    if not tags or body is None:
        return None, "unaccounted or unsupported body"
    # Production cleanup can expose one leading #M_A after removing numeric tokens.
    retained = "".join(tag for tag in tags if not OMITTED.fullmatch(tag)).removeprefix("#M_A")
    if retained + body != record["capture_text"]:
        return None, "capture projection mismatch"
    return Prefix(separator, voice, tuple(tags), tuple(offsets), retained, body), None


def compare_pass(record, invocation, plan):
    if not record.get("retirement"):
        return "retirement unobserved", ()
    status, cells = compare_prefix(record, invocation, plan.offsets, projected_body=plan.body)
    if not cells:
        return status, ()
    base = int(record["prepared"]["address"], 16)
    frame = int(invocation["parser_base"], 16)
    owner = int(invocation["command_owner"], 16)
    if (not owner or int(invocation["stack"], 16) - 0x488 != frame
            or int(invocation["source"], 16) + invocation["input_offset"] != base):
        return "frame-or-owner", ()
    for endpoint in (invocation["binding"], invocation["exit_owner"]):
        if (int(endpoint["source"], 16) + endpoint["input_offset"] != base
                or endpoint["flags"] & 5 != 1
                or int(endpoint["vtable"], 16) != int(record["image"]["base"], 16) + 0x814DE8):
            return "textbox", ()
    draws = [d for d in invocation["draws"] if d["native_callers"]]
    for wrapper, draw in zip(invocation["wrappers"], draws, strict=True):
        if (int(wrapper["registers"]["r9"], 16) != frame + 0x190
                or int(wrapper["registers"]["rbp"], 16) != int(draw["route"]["saved_frame"], 16)
                or draw["length"] * 2 != len(draw["scratch"]["hex"])
                or any(not 0 <= g["id"] < min(draw["metrics"]["count"], draw["metrics"]["key_count"])
                       or g["metric_offset"] <= 0 or len(g["metric_hex"]) != 22 for g in draw["glyphs"])):
            return "wrapper-or-glyph-operands", ()
    # A less detailed pass can corroborate or contradict the layout. Never borrow its missing steps.
    missing_operands = False
    for event in invocation["dispatch"][:len(plan.offsets)]:
        locals_hex = event.get("parser_locals_hex")
        scratch = event.get("scratch_prefix_hex")
        if locals_hex is not None and bytes.fromhex(locals_hex)[0x50:0x58] != owner.to_bytes(8, "little"):
            return "prefix-owner-or-scratch", ()
        if scratch is not None and not scratch.startswith("00"):
            return "prefix-owner-or-scratch", ()
        missing_operands |= locals_hex is None or scratch is None
    if missing_operands and status == "prefix-and-rows":
        status = "missing prefix operands"
    text, indices = lookup_projection(record["capture_text"], [[0, len(plan.retained)]] if plan.retained else [])
    if (text != plan.body or [indices[c.char_index] for c in cells] !=
            [i for i in range(len(plan.retained), len(record["capture_text"])) if record["capture_text"][i] != "\n"]):
        return "cell projection mismatch", ()
    return status, cells


def assess(record, plan, selected=False):
    results, layouts = Counter(), set()
    for invocation in record["invocations"]:
        status, cells = compare_pass(record, invocation, plan)
        results[status] += 1
        if cells:
            layouts.add(cells)
        if selected:
            print("  pass", invocation["entry"]["seq"], status,
                  "offsets", [e["offset"] for e in invocation["dispatch"][:len(plan.offsets)]],
                  "wrappers/visits", invocation["wrapper_visits"], invocation["draw_visits"], "cells", len(cells))
    if len(layouts) > 1:
        return "conflict"
    if results["prefix-and-rows"]:
        return "joint"
    return "rows only" if layouts else "unresolved"


def count_installed_forms(game, index, forms):
    """Count authored page slots in #20's indexed subset, with no renderer or capture inference."""
    prefixes = defaultdict(set)
    for (separator, voice, tags), receipts in forms.items():
        if all(len(tag) <= 5 for tag in tags) and any(status == "joint" for _, status in receipts):
            prefixes[separator, voice].add("".join(tags).encode("ascii"))
    counts, pages = Counter(), 0
    for resource, (size, digest, _, _, records) in load_index(index).items():
        data, _ = read_snapshot(resource_paths(game, resource)[0], RESOURCE_LIMIT, "installed-jp")
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError("installed resource fingerprint mismatch")
        for pc, (length, _, _, _, mappings) in records.items():
            pc = int(pc)
            operand = pc + PREFIX[data[pc]]
            for start, end, *_ in mappings:
                pages += 1
                selected_page(data, pc, length, start, end, project=False)
                raw = data[operand + start:operand + end]
                separator, voice = start != 0, raw.startswith(b"\x11")
                if len(raw) + separator > 4096 or (voice and
                        (len(raw) < 6 or not any(raw[1:3]) or raw[3:5] != b"\0\0")):
                    continue
                pos = 5 if voice else 0
                first = pos
                while match := TAG.match(raw, pos):
                    pos = match.end()
                if raw[first:pos] in prefixes[separator, voice] and body_rows(raw[pos:-1]) is not None:
                    counts[separator, voice] += 1
    print("installed indexed JP page slots", pages, "matching short joint forms (separator, voice)", dict(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("--game", type=Path, help="verify installed source for every available qualified identity")
    parser.add_argument("--decoder", type=Path, default=Path(".local/cs3-decoder/cs3_decoder.dll"))
    parser.add_argument("--index", type=Path, help="count the short joint forms in indexed installed Japanese pages")
    parser.add_argument("--details", action="store_true")
    parser.add_argument("--forms", action="store_true", help="group occurrence results by entry, voice and ordered tags")
    parser.add_argument("--case", action="append", default=[], help="session prefix:displayed page")
    args = parser.parse_args()
    if args.index and not args.game:
        parser.error("--index requires --game")
    if args.game:
        image_stamp(args.game)
        decoder = SenScriptsDecoder(args.decoder)
    seen, displayed, targets = set(), set(), set()
    census, sources, groups = Counter(), Counter(), defaultdict(Counter)
    forms = defaultdict(list)
    for path, short, rid, pid, decoded in ranking.admission(sorted(args.store.glob("*.json.gz"))):
        packet = read_specimen(path)
        record, session = packet["native"], packet["session"]
        key, receipt = (session["session_id"], rid), f"{short}:{pid}"
        if (key in seen or receipt in displayed or not decoded["captureMatches"]
                or session["executable_sha256"] != IMAGE_SHA256 or short != key[0][:8]
                or rid != record["record_id"] or pid != record["page_id"]):
            raise ValueError("archive identity, uniqueness or capture mismatch")
        seen.add(key)
        displayed.add(receipt)
        admitted = bool(decoded["ordinary"] or decoded["preparedEntry"])
        census["admitted" if admitted else "rejected"] += 1
        # At #31 all 76 formerly rejected admissions had a sole K plan. The residual
        # consists of the other zero-visit rejections after the ranked families are removed.
        old_group = ranking.residual(record)
        if ranking.historical_result(record) != "rejected" or old_group not in RESIDUAL or ranking.plan(record):
            continue
        targets.add(receipt)
        selected = receipt in args.case
        plan, reason = source_plan(record)
        group = plan.mechanism() if plan else reason
        if selected:
            print(receipt, group)
        result = assess(record, plan, selected) if plan else "outside plan"
        if plan:
            forms[plan.separator, plan.voice, plan.tags].append((receipt, result))
        elif selected:
            for i in record["invocations"]:
                routes = [hex(d["route"]["flush_return_rva"]) for d in i["draws"]
                          if d.get("native_callers") and (d.get("route") or {}).get("status") == "stack-observed"]
                print("  pass", i["entry"]["seq"], i["result"], "flush returns", routes,
                      "current endpoints", [(i.get(k) or {}).get("current") for k in ("binding", "exit_owner")])
        typed = any(i["result"] == "terminal-body-draw" and
                    all((i.get(k) or {}).get("typed") and i[k].get("current") for k in ("binding", "exit_owner"))
                    for i in record["invocations"])
        events = packet["host_positions"]
        if any((e["session_id"], e["page_id"]) != (key[0], pid) for e in events):
            raise ValueError("host occurrence mismatch")
        ocr = any(e["type"] == "active-page" and e.get("position_source") == "ocr"
                  and e["state"] == "sampled" and e["cell_count"] > 0 for e in events)
        source = None
        if args.game:
            identities = [e["script_identity"] for e in events if e.get("script_identity_status") == "qualified"]
            if any(identity != identities[0] for identity in identities):
                raise ValueError("competing installed identities")
            source = installed_page(args.game, decoder, identities[0] if identities else None, record["prepared"])
        sources[old_group, admitted, "retained hash" if "#" in record["capture_text"] else "no hash", typed] += 1
        stats = groups[group]
        stats[result] += 1
        stats["OCR"] += ocr
        stats["joint + OCR"] += result == "joint" and ocr
        stats["installed match"] += bool(source and source != "no qualified identity")
        if args.details or selected:
            print(receipt, group, result, "admitted", admitted, "typed", typed, "OCR", ocr,
                  "source", source, "form", (plan.separator, plan.voice, plan.tags) if plan else reason,
                  "body offset / retained scalars", (plan.offsets[-1], len(plan.retained)) if plan else None)
    if not seen or set(args.case) - targets:
        raise ValueError("missing archive or requested case outside the target cohort")
    print("production source", dict(census))
    print("target (historical group, admitted today, capture, typed terminal)", dict(sources))
    for group, counts in sorted(groups.items()):
        print(group, dict(counts))
    if args.forms:
        for (separator, voice, tags), cases in sorted(forms.items()):
            joint = [receipt for receipt, outcome in cases if outcome == "joint"]
            print("form", "separator" if separator else "exact-start", "voiced" if voice else "unvoiced",
                  "".join(tags), "joint/retained", len(joint), len(cases), "receipt", (joint or ["-"])[0])
    if args.index:
        count_installed_forms(args.game, args.index, forms)


if __name__ == "__main__":
    main()
