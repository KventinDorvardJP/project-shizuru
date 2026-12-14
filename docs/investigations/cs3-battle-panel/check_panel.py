"""Check the installed battle descriptions, keyed English and modeled positions offline."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from struct import unpack_from
import sys
from time import perf_counter_ns

from shizuru.engines.phyre.sen3.sen3 import IMAGE_NAME, IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, BATTLE_HEIGHT, BATTLE_PITCH, BATTLE_MAX_ADVANCE
from shizuru.engines.phyre.sen3.sen3_battle import open_battle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cs3-battle-notebook"))
from check_notebook import records, verified


def check_calls(image):
    data = verified(image, IMAGE_SHA256)
    pe, = unpack_from("<I", data, 0x3c)
    sections, = unpack_from("<H", data, pe + 6)
    size, = unpack_from("<H", data, pe + 20)
    start = pe + 24 + size
    text, = (i for i in range(start, start + sections * 40, 40) if data.startswith(b".text\0", i))
    base, length, raw = unpack_from("<III", data, text + 12)

    def read(rva, n):
        assert base <= rva <= base + length - n
        return data[raw + rva - base:raw + rva - base + n]

    calls = {
        0x19baf2: 0x2037d0, 0x3c8488: 0x2037d0, 0x3c8422: 0x2008c0, 0x3c847c: 0x2063c0,
        0x2e3063: 0x2e1d90, 0x201f5c: 0x156410, 0x2064d6: 0x156410, 0x2064eb: 0x3325c0,
        0x20249d: 0x445b00, 0x20253f: 0x3058e0, 0x20261c: 0x301410, 0x301825: 0x301b20,
        0x301fbd: 0x304ef0, 0x3021da: 0x304ef0, 0x304fc0: 0x305970, 0x305a8f: 0x305aa0,
        0x305c5f: 0x29e890, 0x305dd8: 0x29e890, 0x29e9de: 0x29d830,
    }
    for site, target in calls.items():
        op, delta = unpack_from("<Bi", read(site, 5))
        assert op == 0xe8 and site + 5 + delta == target, hex(site)
    # The opener stores DL + 2. Both values take the same full-panel jump.
    assert read(0x19baf0, 2) == bytes.fromhex("33 d2")
    assert read(0x3c2c0f, 6) == bytes.fromhex("41 bf 01 00 00 00")
    assert read(0x3c8481, 4) == bytes.fromhex("41 0f b6 d7")
    assert read(0x20483e, 17) == bytes.fromhex("0f b6 84 24 48 01 00 00 83 c0 02 89 87 70 08 00 00")
    assert read(0x201e96, 8) == bytes.fromhex("8d 42 fe 83 f8 01 76 0a")
    assert read(0x2e1f47, 3) == bytes.fromhex("ff 50 08")
    assert read(0x48a7a9, 3) == bytes.fromhex("ff 50 68")
    assert read(0x202579, 8) == bytes.fromhex("4d 8b 8c 24 a8 00 00 00")
    assert read(0x202589, 3) == bytes.fromhex("4c 2b c8")
    print(f"{len(calls)} direct calls, two virtual slots and the description operand verified")


def installed(path, digest):
    """Work backwards from the final fields independently of the provider's status parser."""
    data = verified(path, digest)
    result = {}
    for index, (tag, row) in enumerate(records(data)):
        assert tag == b"status" and row.endswith(b"\0")
        prefix, name, body = row[:-1].rsplit(b"\0", 2)
        key = prefix.split(b"\0", 1)[0].decode("ascii")
        assert key and key not in result and name and body.decode("utf-8").strip()
        # Locate the whole payload, so a repeated suffix cannot select the wrong span.
        assert data.count(row) == 1
        end = data.index(row) + len(row) - 1
        result[key] = (index, prefix, body, end - len(body), end)
    assert len(result) == 333
    return result


def font_widths(game):
    data = verified(game / "data/fonts/font_48.itf", "7f9d03f9d93b385fbf4085d6d062b9786b0280a2819add4250277c7d5b4ae881")
    units, = unpack_from("<H", data, 2)
    count, = unpack_from("<I", data, 8)
    widths = {}
    for i in range(count):
        key, offset = unpack_from("<II", data, 0x40 + i * 8)
        if offset:
            advance, = unpack_from("<h", data, offset)
            percent = 56 if data[offset + 10] & 1 else 79
            widths[chr(key)] = max(advance, percent * units // 100) * 36 / units
    return widths


def check_pairs(game):
    image = game / "bin/x64" / IMAGE_NAME
    check_calls(image)
    jp = installed(game / "data/text/dat/t_mons.tbl", "2caa35dd447e1aa82ef4871748fd12bc90134b2bd94aa2308f3461d39a4dac27")
    en_name = "data/text/dat_en/t_mons.tbl"
    digest = "2d954165fb135eb4661fe3969e738e3d5bda24ebcc22eec9bb857557fe6615c3"
    en = installed(game / en_name, digest)
    assert jp.keys() == en.keys()
    lookup = open_battle(image)
    font = font_widths(game)
    pairs = defaultdict(list)
    widths = Counter()
    breaks = withheld = 0
    events = []
    host = ActivePageDiagnostics(events.append, battle=True, battle_lookup=True)
    assert (BATTLE_HEIGHT, BATTLE_PITCH) == (36, 40)
    for i, (key, (_, prefix, body, _, _)) in enumerate(jp.items(), 1):
        index, metadata, english, start, end = en[key]
        assert prefix == metadata
        pairs[body].append(english)
        breaks += body.count(b"\n") != english.count(b"\n")
        text = body.decode("utf-8")
        # Synthetic display at the measured origin. No unlock or live coverage claim.
        binding = dict(type="battle", game="sen3", occurrenceId=i)
        host.handle(dict(binding, state="pending", text=text, identity={"key": key},
                         origin={"x": 100, "y": 728}, capturedNs=str(perf_counter_ns())))
        runs = [dict(x=100, y=728 + n * 40, height=36, text=row, advances=[font[c] for c in row])
                for n, row in enumerate(text.split("\n"))]
        host.handle(dict(binding, state="sampled", runs=runs))
        host.handle(dict(binding, state="invalidated", reason="selection-changed"))
        identity = events[0]["identity"]
        assert identity == {"key": key, "japanese_text": text}
        if len({r["text"] for r in runs}) != len(runs):
            # The shared measured assembler rejects duplicate rows. English is independent.
            assert [e["state"] for e in events] == ["pending", "unavailable", "invalidated"]
            assert events[1]["reason"] == "invalid-rows"
            withheld += 1
        else:
            assert [e["state"] for e in events] == ["pending", "sampled", "invalidated"]
            assert events[1]["lookup_text"] == text
            cells = events[1]["cells"]
            assert [c["char_index"] for c in cells] == [k for k, c in enumerate(text) if c != "\n"]
            widths.update(c["right"] - c["left"] for c in cells)
        output = lookup(identity)
        assert output["state"] == "available" and output["text"].encode("utf-8") == english
        source = output["source"]
        assert source["filename"] == en_name and source["resource_sha256"] == digest
        assert (source["record_index"], source["text_start"], source["text_end"]) == (index, start, end)
        assert lookup(dict(identity, japanese_text=text + "x"))["state"] == "unavailable"
        events.clear()
    assert lookup({"key": "", "japanese_text": "x"})["state"] == "unavailable"
    assert withheld == 1 and max(widths) == BATTLE_MAX_ADVANCE
    assert max(font[c] for _, _, body, _, _ in jp.values() for c in body.decode() if c != "\n") == BATTLE_MAX_ADVANCE
    different = [v for v in pairs.values() if len(set(v)) > 1]
    print(f"{len(jp)} exact English bodies and byte spans, {len(jp)} altered inputs withheld")
    print(f"{len(pairs)} distinct Japanese bodies, {sum(len(v) > 1 for v in pairs.values())} repeated, "
          f"{len(different)} with different English across {sum(map(len, different))} records")
    print(f"{breaks} pairs with different row counts, {widths.total()} modeled cells, "
          f"{withheld} repeated-row record withheld, max advance {max(widths)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    if not __debug__:
        parser.error("Run with assertions enabled")
    check_pairs(parser.parse_args().game)
