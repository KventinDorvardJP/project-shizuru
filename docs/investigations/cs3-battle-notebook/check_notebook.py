"""Offline #44 guard and Japanese layout check. Print counts only, retain no text."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from struct import unpack_from
from time import perf_counter_ns

from shizuru.engines.phyre.sen3.sen3 import IMAGE_NAME, IMAGE_SHA256, SCRIPT
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, NOTEBOOK_HEIGHT, NOTEBOOK_MAX_ADVANCE, NOTEBOOK_PITCH


def verified(path, digest):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == digest, path.name
    return data


def check_sites(game):
    data = verified(game / "bin/x64" / IMAGE_NAME, IMAGE_SHA256)
    pe, = unpack_from("<I", data, 0x3c)
    sections, = unpack_from("<H", data, pe + 6)
    size, = unpack_from("<H", data, pe + 20)
    start = pe + 24 + size
    text, = (i for i in range(start, start + sections * 40, 40) if data.startswith(b".text\0", i))
    base, length, raw = unpack_from("<III", data, text + 12)
    code = data[raw:raw + length]

    def read(rva, count):
        assert base <= rva <= base + length - count
        return code[rva - base:rva - base + count]

    script = SCRIPT.with_name("sen3_notebook.js").read_text(encoding="utf-8")
    guards = {int(site, 16): bytes.fromhex(h) for site, h in re.findall(r'\[0x([a-f0-9]+), "([0-9a-f ]+)"', script)}
    assert set(guards) == {0x455689, 0x45568e, 0x2e31d5, 0x475ae3, 0x447dc6, 0x398100, 0x398470}
    for rva, guard in guards.items():
        assert read(rva, len(guard)) == guard, hex(rva)
    # Fingerprinted dispatch, current row, per-monster state, fallback and text renderer.
    calls = {
        0x2e2f84: 0x39af30, 0x39b8cd: 0x445e80, 0x39b8db: 0x475a90, 0x450e59: 0x454830,
        0x4548a3: 0x27b040, 0x4549a3: 0x3325c0, 0x4555dd: 0x27b2c0, 0x455689: 0x301880,
        0x3019c0: 0x301b20, 0x301fbd: 0x304ef0, 0x3021da: 0x304ef0, 0x304fc0: 0x305970,
        0x305a8f: 0x305aa0, 0x305dd8: 0x29e890, 0x29e9de: 0x29d830,
    }
    for site, target in calls.items():
        op, delta = unpack_from("<Bi", read(site, 5))
        assert op == 0xe8 and site + 5 + delta == target, hex(site)
    assert read(0x4554e7, 4) == bytes.fromhex("f6 46 21 08")
    assert read(0x455507, 8) == bytes.fromhex("4d 8b 8c 24 a8 00 00 00")
    assert read(0x29d8b6, 8) == bytes.fromhex("f3 0f 10 8d 80 01 00 00")
    assert unpack_from("<I", read(0x304e58, 4))[0] == 0x301ea5
    assert unpack_from("<I", read(0x304e58 + 10 * 4, 4))[0] == 0x302115
    print(f"{len(guards)} observer guards and {len(calls)} call destinations verified")


def records(data):
    count, types = unpack_from("<HI", data)
    offset = 6
    expected = Counter()  # The table also declares types with zero records.
    for _ in range(types):
        end = data.index(0, offset)
        expected[data[offset:end]], = unpack_from("<I", data, end + 1)
        offset = end + 5
    actual = Counter()
    for _ in range(count):
        end = data.index(0, offset)
        tag = data[offset:end]
        size, = unpack_from("<H", data, end + 1)
        offset = end + 3 + size
        assert offset <= len(data)
        actual[tag] += 1
        yield tag, data[end + 3:offset]
    assert offset == len(data) and actual == expected


def candidates(game):
    root = game / "data/text/dat"
    monsters = verified(root / "t_mons.tbl", "2caa35dd447e1aa82ef4871748fd12bc90134b2bd94aa2308f3461d39a4dac27")
    notebook = verified(root / "t_notemons.tbl", "4fc8057cfda7716d365d9db94c379e63841f637e6690cf99831a8ae37a5de6aa")
    # The status payload ends in the terminated name and description.
    # Join by the first terminated key. Runtime arrays can contain other rows.
    descriptions = {}
    for tag, row in records(monsters):
        key = row.split(b"\0", 1)[0]
        assert tag == b"status" and key and key not in descriptions and row.endswith(b"\0")
        descriptions[key] = row[:-1].rsplit(b"\0", 1)[-1].decode("utf-8")
    keys = {row.split(b"\0", 1)[0] for tag, row in records(notebook) if tag == b"QSMons"}
    assert len(descriptions) == 333 and len(keys) == 299 and keys <= descriptions.keys()
    return [descriptions[key] for key in sorted(keys)]


def check_layouts(game):
    data = verified(game / "data/fonts/font_48.itf", "7f9d03f9d93b385fbf4085d6d062b9786b0280a2819add4250277c7d5b4ae881")
    units, = unpack_from("<H", data, 2)
    count, = unpack_from("<I", data, 8)
    widths = {}
    for index in range(count):
        key, offset = unpack_from("<II", data, 0x40 + index * 8)
        if offset:
            advance, = unpack_from("<h", data, offset)
            percent = 56 if data[offset + 10] & 1 else 79
            widths[chr(key)] = max(advance, percent * units // 100) * 32 / units

    assert (NOTEBOOK_HEIGHT, NOTEBOOK_PITCH, NOTEBOOK_MAX_ADVANCE) == (32, 36, 26)
    events = []
    host = ActivePageDiagnostics(events.append, notebook=True)
    texts = candidates(game)
    rows = Counter()
    total = max_advance = 0
    for i, text in enumerate(texts, 1):
        # Model runs at the sampled origin. Production measures every invocation.
        lines = text.split("\n")
        rows[len(lines)] += 1
        runs = [dict(x=768, y=558 + n * 36, height=32, text=line, advances=[widths[c] for c in line])
                for n, line in enumerate(lines)]
        max_advance = max(max_advance, *(max(run["advances"]) for run in runs))
        binding = dict(type="notebook", game="sen3", occurrenceId=i)
        host.handle(dict(binding, state="pending", text=text, origin={"x": 768, "y": 558},
                         capturedNs=str(perf_counter_ns())))
        host.handle(dict(binding, state="sampled", runs=runs))
        host.handle(dict(binding, state="invalidated", reason="selection-changed"))
        assert [e["state"] for e in events] == ["pending", "sampled", "invalidated"]
        assert events[1]["lookup_text"] == text
        indices = [cell["char_index"] for cell in events[1]["cells"]]
        assert indices == [k for k, c in enumerate(text) if c != "\n"]
        total += len(indices)
        events.clear()
    assert max_advance == NOTEBOOK_MAX_ADVANCE
    print(f"{len(texts)} installed candidates, {len(set(texts))} distinct descriptions, {total} modeled cells")
    print(f"Rows per candidate {dict(sorted(rows.items()))}, maximum modeled advance {max_advance}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    if not __debug__:
        parser.error("Run with assertions enabled")
    root = parser.parse_args().game
    check_sites(root)
    check_layouts(root)
