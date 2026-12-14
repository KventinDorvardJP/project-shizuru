"""Check installed observer sites, pass exits and independently framed records.

This is an offline correspondence check. It prints counts, never dialogue.
"""

import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re
from struct import unpack_from

from shizuru.engines.phyre.sen3.sen3 import IMAGE_NAME, IMAGE_SHA256, SCRIPT
from shizuru.engines.phyre.sen3.sen3_active_voice import open_active_voice


def check_sites(image):
    data = image.read_bytes()
    assert sha256(data).hexdigest() == IMAGE_SHA256
    pe, = unpack_from("<I", data, 0x3C)
    count, = unpack_from("<H", data, pe + 6)
    optional, = unpack_from("<H", data, pe + 20)
    sections = pe + 24 + optional
    text, = (pos for pos in range(sections, sections + 40 * count, 40) if data.startswith(b".text\0", pos))
    start, length, offset = unpack_from("<III", data, text + 12)

    def read(rva, size):
        assert start <= rva and rva + size <= start + length
        pos = offset + rva - start
        return data[pos:pos + size]

    def destination(rva, opcode):
        instruction = read(rva, len(opcode) + 4)
        assert instruction.startswith(opcode)
        return rva + len(instruction) + unpack_from("<i", instruction, len(opcode))[0]

    # Normal skip clears EAX. The error route must bypass that two-byte
    # instruction and enter the first byte of the observed common epilogue.
    skip = destination(0x2E2AA8, b"\x0f\x85")
    error = destination(0x2E2D22, b"\xe9")
    assert skip == 0x2E31CA and read(skip, 2) == b"\x33\xc0"
    assert read(0x2E2D20, 2) == b"\x8b\xc7" and error == skip + 2
    script = SCRIPT.with_name("sen3_active_voice.js").read_text(encoding="utf-8")
    guards = re.findall(r'\[0x([0-9a-f]+), "([0-9a-f ]+)"', script)
    sites = {int(rva, 16): bytes.fromhex(raw) for rva, raw in guards}
    assert len(guards) == 6 and sites.keys() == {0x136206, 0x136EAB, error, 0x489270, 0x48A2C0, 0x1374A0}
    assert sites[error] == b"\x4c\x8d\x5c\x24\x50"
    for rva, guard in sites.items():
        assert read(rva, len(guard)) == guard, hex(rva)
    print(f"6 installed guards matched, skip {skip:#x}, common exit {error:#x}")


def records(data):
    tag = b"ActiveVoiceTableData\0"
    count, types = unpack_from("<HI", data)
    assert (count, types) == (592, 1) and data.startswith(tag, 6)
    pos = 6 + len(tag)
    assert unpack_from("<I", data, pos) == (count,)
    pos += 4
    for index in range(count):
        assert data.startswith(tag, pos)
        pos += len(tag)
        size, = unpack_from("<H", data, pos)
        pos += 2
        group, key, line = unpack_from("<3H", data, pos)
        voice_at = data.index(0, pos + 6) + 1
        voice, = unpack_from("<H", data, voice_at)
        start = voice_at + 4
        end = data.index(0, start)
        assert end + 21 == pos + size
        fields = dict(record_index=index, group_id=group, record_id=key, line_no=line, voice_id=voice)
        yield fields, (start, end), (data[pos:start], data[end + 1:pos + size])
        pos += size
    assert pos == len(data)


def check(game):
    image = game / "bin/x64" / IMAGE_NAME
    check_sites(image)
    lookup = open_active_voice(image)
    jp, en = ((game / "data/text" / lang / "t_active.tbl").read_bytes() for lang in ("dat", "dat_en"))
    matched = markers = rejected = 0
    alternatives = defaultdict(set)
    for left, right in zip(records(jp), records(en), strict=True):
        fields, span, metadata = left
        en_fields, en_span, en_metadata = right
        assert fields == en_fields and metadata == en_metadata
        japanese = jp[slice(*span)].decode("utf-8")
        request = dict(fields, japanese_text=japanese)
        answer = lookup(request)
        if not fields["voice_id"]:
            assert answer["state"] == "unavailable"
            markers += 1
            continue
        assert answer["state"] == "available" and answer["method"] == "conservative"
        source = answer["source"]
        assert all(source[name] == value for name, value in fields.items())
        assert source["filename"] == "data/text/dat_en/t_active.tbl"
        assert (source["resource_size"], source["resource_sha256"]) == (len(en), sha256(en).hexdigest())
        assert source["executable_sha256"] == IMAGE_SHA256
        assert (source["text_start"], source["text_end"]) == en_span
        english = en[slice(*en_span)]
        assert answer["text"].encode("utf-8") == english
        alternatives[japanese].add(english)
        matched += 1
        for key, value in request.items():
            changed = value + ("?" if isinstance(value, str) else 1)
            assert lookup({**request, key: changed})["state"] == "unavailable"
            rejected += 1
    differing = sum(len(options) > 1 for options in alternatives.values())
    assert (matched, markers, rejected, differing) == (586, 6, 3516, 3)
    print(f"{matched} selected spans, {markers} markers withheld, {rejected} changed identities rejected")
    print(f"{differing} Japanese strings have more than one official English counterpart")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    if not __debug__:
        parser.error("Run with assertions enabled")
    check(parser.parse_args().game)
