"""Pinned offline receipts and counterexamples for issue 36. All mutations are in memory."""

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re
import struct

from prefix_compositions import body_rows
from shizuru.engines.phyre.sen3.sen3_localization import RESOURCE_LIMIT, image_stamp, load_index, read_snapshot, resource_paths
from shizuru.engines.phyre.sen3.sen3_localization_pages import PREFIX, selected_page
from shizuru.engines.phyre.sen3.sen3_positioning import map_ruby_page
from shizuru.engines.phyre.sen3.sen3_specimen_replay import operands, read_specimen
from system_window_evidence import MSG_SLOT, clean_body, leading_steps, measured_rows, slot_delta

EXACT_PREFIX = re.compile(rb"(#4K#4S|#4S#T|#0T#2C|#0T|#T)(?![A-Za-z0-9_])")
VOICED_SIZE = re.compile(rb"#4S#0T(?![A-Za-z0-9_])")


def image_tables(game):
    image_stamp(game)
    data = (game / "bin/x64/ed8_3_PC_JP.exe").read_bytes()
    pe, = struct.unpack_from("<I", data, 60)
    sections, = struct.unpack_from("<H", data, pe + 6)
    size, = struct.unpack_from("<H", data, pe + 20)
    base, = struct.unpack_from("<Q", data, pe + 48)
    table = pe + 24 + size
    ranges = [struct.unpack_from("<III", data, table + i * 40 + 12) for i in range(sections)]

    def offset(address):
        return next(raw + address - rva for rva, length, raw in ranges if 0 <= address - rva < length)

    def pointer(address):
        return struct.unpack_from("<Q", data, offset(address))[0] - base

    for vtable in (0x7F7E90, 0x814DE8):
        locator = pointer(vtable - 8)
        type_rva, = struct.unpack_from("<I", data, offset(locator) + 12)
        name = data[offset(type_rva) + 16:].split(b"\0", 1)[0].decode("ascii")
        print(hex(vtable), name, "draw/update/close/reset/body",
              [hex(pointer(vtable + slot)) for slot in (8, 16, 24, 32, 104)])


def corpus(game, index):
    counts = Counter()
    pages = 0
    for resource, (size, digest, _, _, records) in load_index(index).items():
        data, _ = read_snapshot(resource_paths(game, resource)[0], RESOURCE_LIMIT, "installed-jp")
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError("installed JP mismatch")
        for pc, (length, _, _, _, spans) in records.items():
            pc = int(pc)
            operand = pc + PREFIX[data[pc]]
            for start, end, *_ in spans:
                pages += 1
                raw = data[operand + start:operand + end]
                if raw[-1:] != b"\x02" or len(raw) + bool(start) > 4096:
                    continue
                if data[pc:pc + 3] == b"\x22\xff\xff" and raw.startswith(b"\x0b"):
                    tail, form = raw[1:-1], "system 0b"
                elif not start and (match := EXACT_PREFIX.match(raw)):
                    tail, form = raw[match.end():-1], match[0].decode()
                elif (not start and raw.startswith(b"\x11") and any(raw[1:3]) and raw[3:5] == b"\0\0"
                      and (match := VOICED_SIZE.match(raw, 5))):
                    tail, form = raw[match.end():-1], "voice #4S#0T"
                else:
                    continue
                if body_rows(tail) is not None:
                    selected_page(data, pc, length, start, end, project=False)
                    counts[form, bool(start)] += 1
    print("indexed JP slots", pages, "source shapes (form, separator)", dict(counts))


def receipts(store):
    def record(pid):
        path, = store.glob(f"*-b9b6c97688e34a6fb841ff68dae63f2f-{pid:06}-*.json.gz")
        return read_specimen(path)["native"]

    for pid, seq, start, count in ((153, 104665, 1, 39), (161, 112098, 2, 28)):
        r = record(pid)
        i, = (i for i in r["invocations"] if i["entry"]["seq"] == seq)
        assert clean_body(r) == start and slot_delta(i) == MSG_SLOT
        assert len(measured_rows(r, i, start)) == count and not leading_steps(r, i, start)
        assert not i["binding"]["typed"] and not i["exit_owner"]["current"]
        # A correct slot and matching image cannot fill the absent actual type/flags.
        assert "vtable" not in i["binding"] and "flags" not in i["exit_owner"]
        changed = deepcopy(i)
        changed["exit_owner"]["object"] = "0x0"
        assert slot_delta(changed) is None
        changed = deepcopy(i)
        changed["wrappers"].pop()
        assert not measured_rows(r, changed, start)
        changed = deepcopy(i)
        draw = next(d for d in changed["draws"] if d["native_callers"])
        draw["route"]["saved_cursor"] = "0x0"
        assert not measured_rows(r, changed, start)
        changed = deepcopy(i)
        draw = next(d for d in changed["draws"] if d["native_callers"])
        draw["glyphs"][0]["key"] = -1
        assert not measured_rows(r, changed, start)
        assert not measured_rows(r, dict(i, result="partial-reveal"), start)
    assert all(clean_body(record(p)) is None for p in (22, 163, 336, 340))
    normal = next(i for i in record(22)["invocations"] if i["result"] == "terminal-body-draw")
    assert slot_delta(normal) == 0x430D8 and normal["binding"]["typed"]
    ruby = record(382)
    invocation, = (i for i in ruby["invocations"] if i["entry"]["seq"] == 258476)
    roles = ("body-before-ruby", "ruby", "body-after-ruby", "body-final")
    routes = (0x3039A5, 0x303C70, 0x3021DF, 0x301FC2)
    raw = bytes.fromhex(ruby["prepared"]["hex"])
    draws = [d for d in invocation["draws"] if d["native_callers"]]
    runs = []
    for role, draw, route, (a, b), idx in zip(roles, draws, routes, ((2, 17), (20, 26), (27, 54), (55, 88)),
                                             (0, None, 5, 15), strict=True):
        assert draw["route"]["flush_return_rva"] == route
        assert draw["buffer"] == ("auxiliary" if role == "ruby" else "body")
        scratch = bytes.fromhex(draw["scratch"]["hex"])
        assert raw[a:b] == scratch
        m = operands(draw)
        assert m["state"] == "recomputed" and m["font_key_matches"] == m["glyphs"]
        runs.append(dict(role=role, text=scratch.decode(), x=m["origin"][0], y=m["origin"][1],
                         height=m["height"], advances=m["advances"], charIndex=idx))
    cells, seam = map_ruby_page(ruby["capture_text"], runs)
    assert len(cells) == 25 and seam["raw_right"] - seam["right"] == 0.75
    print("system geometry, slot, missing lifetime, excluded surfaces and ruby seam checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("game", type=Path)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    image_tables(args.game)
    corpus(args.game, args.index)
    receipts(args.store)
