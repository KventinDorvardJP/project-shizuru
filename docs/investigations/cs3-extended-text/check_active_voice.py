"""Compare the production reader to independently framed installed records.

This is an offline correspondence check. It prints counts, never dialogue.
"""

import argparse
from collections import defaultdict
from pathlib import Path
from struct import unpack_from

from shizuru.sen3 import IMAGE_NAME
from shizuru.sen3_active_voice import open_active_voice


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
    lookup = open_active_voice(game / "bin/x64" / IMAGE_NAME)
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
    check(parser.parse_args().game)
