"""Recheck #82 on an installation without attaching, writing assets or printing text."""

import argparse
from base64 import b64decode
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from struct import unpack_from
import zlib

from shizuru.engines.phyre.sen3 import sen3, sen3_vm_assets as vm


EMPTY = {5, 11, 17, 25, 30, 33}
# Original occupied English rectangles, top-down RGBA in ascending key order.
ENGLISH = "898e63e34873886be878a2576d57e5f396c78b8b6b99b887df060e14d4cb3abc"


def check_sites(image):
    raw = image.read_bytes()
    assert sha256(raw).hexdigest() == sen3.IMAGE_SHA256
    pe, = unpack_from("<I", raw, 60)
    count, = unpack_from("<H", raw, pe + 6)
    size, = unpack_from("<H", raw, pe + 20)
    first = pe + 24 + size
    section, = (s for s in range(first, first + 40 * count, 40) if raw.startswith(b".text\0", s))
    base, length, offset = unpack_from("<III", raw, section + 12)
    code = raw[offset:offset + length]
    observer = sen3.SCRIPT.with_name("sen3_vm.js").read_text(encoding="utf-8")
    guards = re.findall(r'\[0x([a-f0-9]+), "([a-f0-9 ]+)", \w+\]', observer)
    assert {int(site, 16) for site, _ in guards} == {0x2E2A60, 0x3750FA, 0x388D0D, 0x38939B, 0x2E31DD}
    for site, signature in guards:
        assert code.startswith(bytes.fromhex(signature), int(site, 16) - base), site
    print("Matched installed observer guards", len(guards))


def english_pixels(encoded):
    # The production encoder writes one IDAT with unfiltered 300 × 160 RGBA8 rows.
    png = b64decode(encoded, validate=True)
    assert unpack_from(">IIBBBBB", png, 16) == (300, 160, 8, 6, 0, 0, 0)
    assert png[37:41] == b"IDAT" and png[-8:-4] == b"IEND"
    pixels = zlib.decompress(png[41:-16])
    assert len(pixels) == 1201 * 160 and not any(pixels[::1201])
    return b"".join(pixels[i + 1:i + 1201] for i in range(0, len(pixels), 1201))


def check(game):
    image = game / "bin" / "x64" / sen3.IMAGE_NAME
    check_sites(image)
    assets = vm.open_vm_assets(image, lookup=True, english=True)
    assert not assets.warnings, assets.warnings
    data, _ = vm._member(game / vm._JP.filename, vm._JP)
    strips = vm._strips(data, vm._JP)
    assert assets.cards.keys() == strips.keys() == set(range(44)) - EMPTY
    assert all(assets.current(k) is None for k in (*EMPTY, -1, 44, 99, True, 1.0))
    totals = Counter()
    english = sha256()
    for key in sorted(strips):
        card = assets.current(key)
        english.update(english_pixels(card.english_png))
        pixels = strips[key]
        covered = set()
        for block in card.blocks:
            text, cells = block["text"], block["cells"]
            totals.update(blocks=1, rows=1 + text.count("\n"), targets=len(cells))
            assert [c["char_index"] for c in cells] == [i for i, c in enumerate(text) if c != "\n"]
            for cell in cells:
                left, top, right, bottom = (cell[k] for k in ("left", "top", "right", "bottom"))
                assert 0 <= left < right <= 300 and 0 <= top < bottom <= 160
                columns = []
                for y in range(top, bottom):
                    for x in range(left, right):
                        i = 4 * (y * 300 + x)
                        assert i not in covered
                        covered.add(i)
                        if pixels[i + 3] > 128 and max(pixels[i:i + 3]) < 115:
                            columns.append(x)
                assert columns and min(columns) <= (left + right) / 2 <= max(columns) + 1
                totals["ink"] += len(columns)
    assert totals == {"blocks": 69, "rows": 92, "targets": 770, "ink": 57426}
    assert english.hexdigest() == ENGLISH
    print("Transparent in both languages", sorted(EMPTY))
    print("Occupied pairs", len(strips), dict(totals))
    print("All emitted English strips matched the ordered original pixels.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    if not __debug__:
        parser.error("Enable Python assertions")
    check(parser.parse_args().game)
