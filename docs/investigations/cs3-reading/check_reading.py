"""Reproduce #45 installed-site and Japanese layout checks without exporting game text."""

import argparse
from collections import Counter
from hashlib import sha1
from pathlib import Path
import re
from struct import unpack_from
import sys

from shizuru.engines.phyre.sen3.sen3 import IMAGE_NAME, IMAGE_SHA256, SCRIPT
from shizuru.engines.phyre.sen3.sen3_active import BOOK_CONTROL

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cs3-battle-notebook"))
from check_notebook import records, verified


def check_sites(game, reference):
    image = verified(game / "bin/x64" / IMAGE_NAME, IMAGE_SHA256)
    pe, = unpack_from("<I", image, 60)
    count, = unpack_from("<H", image, pe + 6)
    size, = unpack_from("<H", image, pe + 20)
    start = pe + 24 + size
    section, = (s for s in range(start, start + 40 * count, 40) if image.startswith(b".text\0", s))
    base, length, raw = unpack_from("<III", image, section + 12)
    code = image[raw:raw + length]
    sites = {
        "book": 0x446BD8, "characterNoteTitle": 0x45B1D0,
        "characterNote1": 0x45B297, "characterNote2": 0x45BA72,
    }
    if reference:
        source = reference.read_bytes()
        blob = f"blob {len(source)}\0".encode() + source
        assert sha1(blob, usedforsecurity=False).hexdigest() == "6199e4f9dbd7e37c875610c2068a28949e9f9673"
        script = source.decode("utf-8")
        for key, target in sites.items():
            tokens = re.search(key + r"Sig = '([^']+)'", script)[1].split()
            pattern = b"".join(b"." if t == "??" else re.escape(bytes.fromhex(t)) for t in tokens)
            assert [base + m.start() for m in re.finditer(pattern, code, re.DOTALL)] == [target]
        print("Matched all four reference signatures once in executable code")

    calls = {
        0x446BD8: 0x0DE920, 0x446C2C: 0x42AA20, 0x446C3B: 0x443080,
        0x448BA0: 0x446AD0, 0x449317: 0x446AD0, 0x4763F9: 0x446AD0, 0x47640C: 0x446AD0,
        0x450F0B: 0x4583F0, 0x458BAD: 0x300E90, 0x301285: 0x301410,
        0x450E7F: 0x45ABF0, 0x45ADA5: 0x305970, 0x45B0E2: 0x308F90, 0x45B1D0: 0x301880,
        0x45B297: 0x301410, 0x45B6FF: 0x308F90, 0x45B759: 0x27B2C0,
        0x45B984: 0x301410, 0x45B993: 0x308F90, 0x45BA72: 0x301410,
        0x301825: 0x301B20, 0x3019C0: 0x301B20, 0x304FC0: 0x305970, 0x305DD8: 0x29E890,
    }
    for site, target in calls.items():
        opcode, displacement = unpack_from("<Bi", code, site - base)
        assert opcode == 0xE8 and site + 5 + displacement == target, hex(site)

    occupied = set()
    for observer, expected in (("active_voice", 6), ("notebook", 7), ("battle", 7), ("book", 10), ("profile", 19)):
        src = SCRIPT.with_name(f"sen3_{observer}.js").read_text(encoding="utf-8")
        guards = re.findall(r'(?:\[|guard\()0x([a-f0-9]+), "([0-9a-f ]+)"', src)
        assert len(guards) == expected, observer
        for location, signature in guards:
            rva, guard = int(location, 16), bytes.fromhex(signature)
            assert len(guard) >= 5 and code.startswith(guard, rva - base), location
            span = range(rva, rva + len(guard))
            assert occupied.isdisjoint(span), location
            occupied.update(span)
    print(f"Verified {len(calls)} direct calls and non-overlapping guard bytes for five observers")


def pages(root):
    groups = 0
    excluded = Counter()
    for number in range(12):
        data = (root / f"book{number:02d}.dat").read_bytes()
        _, _, offsets, _, names, n, end, magic = unpack_from("<8I", data)
        assert magic == 0xABCDEF00
        index = {}
        for start, label in zip(unpack_from(f"<{n}I", data, offsets), unpack_from(f"<{n}H", data, names)):
            key = data[label:data.index(0, label, end)].decode("ascii")
            assert key not in index and end <= start < len(data)
            index[key] = start

        def page_rows(record):
            images, = unpack_from("<H", data, record)
            assert images <= 8
            body = record + 2 + 0x26 * images
            return data[body:data.index(0, body)].decode("utf-8").split("\\n")

        for key, start in index.items():
            if not key.endswith("_99"):
                continue
            groups += 1
            last, first = unpack_from("<HH", data, start)
            assert first == 1 and last < 99
            for page in range(first, last + 1):
                yield page_rows(index[key[:-2] + f"{page:02d}"])
            for page in range(last + 1, 99):
                record = index.get(key[:-2] + f"{page:02d}")
                if record is None:
                    continue
                rows = page_rows(record)
                if rows == [""]:
                    excluded["empty"] += 1
                elif rows == ["\x01"]:
                    excluded["delimiter"] += 1
                else:
                    assert all(not row.strip() for row in rows)
                    excluded["whitespace"] += 1
    assert groups == 99 and excluded.total() == 24
    print("Book groups", groups, "outside reader range", dict(excluded))


def check_text(game):
    root = game / "data"
    font = verified(root / "fonts/font_48.itf", "7f9d03f9d93b385fbf4085d6d062b9786b0280a2819add4250277c7d5b4ae881")
    units, = unpack_from("<H", font, 2)
    count, = unpack_from("<I", font, 8)
    assert units == 48
    metrics = {}
    for i in range(count):
        cp, offset = unpack_from("<II", font, 64 + 8 * i)
        if offset:
            metrics[chr(cp)] = unpack_from("<h", font, offset)[0], font[offset + 10] & 1

    def maximum(text, height=36, half=18):
        return max(max(advance, half if narrow else 37) * height / units
                   for advance, narrow in (metrics[c] for c in text))

    stats = Counter()
    for rows in pages(root / "scripts/book/dat"):
        stats["pages"] += 1
        assert 1 <= len(rows) <= 15
        for i, row in enumerate(rows):
            assert len(row.encode()) < 512
            if row.startswith("#-"):
                assert i == len(rows) - 1
                stats["titles"] += 1
            text = BOOK_CONTROL.sub("", row)
            assert not any(c in text for c in "#\\\n")
            if text.strip():
                assert maximum(text, half=26) <= 29.25
                stats["nonblank rows"] += 1
                stats["scalars"] += len(text)
    assert stats["pages"] == 667 and stats["titles"] == 73
    print("Book layout candidates", dict(stats))

    chars = verified(root / "text/dat/t_notechar.tbl", "b616a8d772012d42af873bf94e82c64ca622167feb58f4f591dbcacacef22ba0")
    ids = Counter()
    slots = Counter()
    for tag, row in records(chars):
        if tag != b"QSChar":
            continue
        key, mask = unpack_from("<H2xH", row)
        ids[key] += 1
        fields = row[8:].decode().split("\0")
        assert len(fields) == 15 and fields[-1] == ""
        assert maximum(fields[2], 40) <= 37 * 40 / 48
        assert all(t.startswith("#147c") for t in fields[3:5])
        n = {512: 2, 1024: 3, 2048: 4}[mask]
        slots[n] += 1
        for field in range(3, 6 + 2 * n):
            lines = fields[field].removeprefix("#147c").split("\n")
            assert len(lines) in ((1,) if field < 5 else (1, 2) if field % 2 == 0 else (3,))
            assert all(line.strip() and "#" not in line and maximum(line) <= 29.25 for line in lines)
    assert len(ids) == 64 and ids.total() == 67
    print("Profile records", ids.total(), "distinct IDs", len(ids), "entry capacities", dict(slots))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--reference", type=Path, help="Pinned Japanese CS3 Agent script")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    check_sites(args.game, args.reference)
    check_text(args.game)
