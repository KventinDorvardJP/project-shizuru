"""Reproduce the #58 installed-file census. Read only, no game attachment or text output."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from struct import unpack_from


DIGESTS = {
    "bin/x64/ed8_3_PC_JP.exe": "d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53",
    "data/fonts/font_48.itf": "7f9d03f9d93b385fbf4085d6d062b9786b0280a2819add4250277c7d5b4ae881",
    "data/text/dat/t_quest.tbl": "4925f4378f459ffd480b06cac08b126ef35796cf05f1e6bad088d03990c092b2",
    "data/text/dat_en/t_quest.tbl": "3258d26ddbc0a28ae99728c015b88826d3074023a60719bacd262cafb7d56e48",
}
COUNTS = {
    b"QSChapter": 6, b"QSPartResultAP": 5, b"QSTitle": 114, b"QSText": 317,
    b"QSRank": 16, b"SchoolGrade": 5, b"QSTrophyCheck": 1,
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verified(root, name):
    data = (root / name).read_bytes()
    require(sha256(data).hexdigest() == DIGESTS[name], f"unqualified file {name}")
    return data


def check_calls(image):
    # Direct calls only. Virtual dispatch and actual visibility need separate evidence.
    pe, = unpack_from("<I", image, 0x3C)
    count, = unpack_from("<H", image, pe + 6)
    size, = unpack_from("<H", image, pe + 20)
    first = pe + 24 + size
    code, = (i for i in range(first, first + 40 * count, 40) if image.startswith(b".text\0", i))
    base, length, raw = unpack_from("<III", image, code + 12)
    calls = {
        0x475E95: 0x3B3AE0, 0x475EC7: 0x3B3B10, 0x475FDB: 0x3B3430, 0x476001: 0x27A7F0,
        0x476030: 0x42AA20, 0x450E33: 0x464F00, 0x465617: 0x301410, 0x46636A: 0x300E90,
        0x2E30A8: 0x3B5320, 0x3B535B: 0x3B6650, 0x4414E9: 0x301410, 0x441983: 0x300E90,
        0x3B7A71: 0x27A850, 0x3B7A8A: 0x27A7F0, 0x3B7AAE: 0x3B30F0,
        0x3B5BC0: 0x300E90, 0x3B5FBC: 0x300E90,
    }
    for site, target in calls.items():
        require(base <= site <= base + length - 5, "call outside code")
        op, delta = unpack_from("<Bi", image, raw + site - base)
        require(op == 0xE8 and site + 5 + delta == target, f"unexpected call at {site:x}")
    print("Direct call targets verified", len(calls))


def census(data, english):
    rows, kinds = unpack_from("<HI", data)
    p = 6
    header = {}
    for _ in range(kinds):
        end = data.index(0, p)
        header[data[p:end]], = unpack_from("<I", data, end + 1)
        p = end + 5
    require(kinds == len(COUNTS) and header == COUNTS, "unexpected directory")
    titles, bodies, short, counts = {}, {}, set(), Counter()
    for _ in range(rows):
        end = data.index(0, p)
        tag = data[p:end]
        counts[tag] += 1
        size, = unpack_from("<H", data, end + 1)
        start = end + 3
        p = start + size
        require(start < p <= len(data), "record outside file")
        if tag == b"QSTitle":
            key, flags = unpack_from("<HB", data, start)
            # Derive the true end from the two localized fields and fixed trailer.
            first = start + 3
            last = data.index(0, first, p)
            tail = data.index(0, last + 1, p) + 1
            delta = tail + 13 - p
            require(delta == (4 if english and flags == 1 else 0), "unexpected title size")
            if delta:
                short.add(key)
            p = tail + 13
            require(p <= len(data), "truncated title metadata")
            title = data[first:last].decode()
            data[last + 1:tail - 1].decode()
            require(title and key not in titles, "empty or duplicate title record")
            titles[key] = (title, flags, data[tail:p])
        elif tag == b"QSText":
            identity = unpack_from("<HB", data, start)
            require(identity not in bodies and data.index(0, start + 3, p) == p - 2
                    and data[p - 1] == 0, "unexpected body record")
            bodies[identity] = data[start + 3:p - 2].decode().split("\n")
    require(counts == COUNTS and p == len(data), "record counts or trailing bytes")
    require(short == (set(range(200, 242)) if english else set()), "short record keys")
    groups = defaultdict(list)
    for key, (title, _, _) in titles.items():
        groups[title].append(key)
    print("EN" if english else "JP", rows, "records,", len(short), "short lengths, repeated title keys",
          sorted(sorted(group) for group in groups.values() if len(group) > 1))
    return titles, bodies


def geometry(font, titles, bodies):
    advances = {}
    count, = unpack_from("<I", font, 8)
    for i in range(count):
        scalar, offset = unpack_from("<II", font, 64 + 8 * i)
        if offset:
            width, = unpack_from("<h", font, offset)
            advances[chr(scalar)] = max(width, 26 if font[offset + 10] & 1 else 37)
    slots = defaultdict(set)
    for key, slot in bodies:
        slots[key].add(slot)
    require(slots.keys() == set(range(1, 73)), "body key set")
    lengths, wide = [], []
    blanks = lines = cells = badges = fractional = 0
    for key, group in sorted(slots.items()):
        require(group == {31, *range(len(group) - 1)}, "unexpected slots")
        lengths.append(sum(len(bodies[key, slot]) for slot in group))
        title, flags, _ = titles[key]
        if flags & 6:
            badges += 1
            fractional += bool(sum(advances[c] for c in title) * 36 % 48)
        for i, row in enumerate(bodies[key, 31]):
            lines += 1
            if not row.strip():
                blanks += 1
                continue
            cells += len(row)
            width = sum(advances[c] for c in row) * 29 / 48
            # Screenshot paper edge is an estimate for risk review, never a clip predicate.
            if len(row.encode()) > 96 or 1175 + width > 1779:
                wide.append((key, i, len(row.encode()), round(width, 2)))
    print("All-slot model, max rows / over nine / windows",
          max(lengths), sum(n > 9 for n in lengths), sum(max(1, n - 8) for n in lengths))
    print("Badged titles / fractional widths", badges, fractional)
    print("Request lines / blank / cells", lines, blanks, cells)
    print("Review (key, line, bytes, modeled width)", wide)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="Steam installation directory containing bin and data")
    root = parser.parse_args().game
    check_calls(verified(root, "bin/x64/ed8_3_PC_JP.exe"))
    jp, bodies = census(verified(root, "data/text/dat/t_quest.tbl"), False)
    en, other = census(verified(root, "data/text/dat_en/t_quest.tbl"), True)
    require(jp.keys() == en.keys() == set(range(1, 73)) | set(range(200, 242)), "title key set")
    require(all(jp[k][1:] == en[k][1:] for k in jp), "title metadata")
    require(bodies.keys() == other.keys(), "body key and slot pairs")
    print("Paired title keys / body identities", len(jp), len(bodies))
    geometry(verified(root, "data/fonts/font_48.itf"), jp, bodies)


if __name__ == "__main__":
    main()
