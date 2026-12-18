"""Check the #66 installed v2-to-v3 delta. No game process, text output or file writes."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_correspondence import Comparison
from shizuru.engines.phyre.sen3.sen3_identity import ScriptResources
from shizuru.engines.phyre.sen3.sen3_localization import (
    OfficialEnglishReader, OfficialPage, UnavailablePage, load_index, resource_paths,
)
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder
from shizuru.engines.phyre.sen3.sen3_script import Script


def check_addition(scripts, decoder, reader, catalog, resource, pc, command, counts):
    jp, en = scripts
    length, target, en_length, method, spans = command
    left = jp.data[pc:pc + length]
    right = en.data[target:target + en_length]
    assert left[:3] == right[:3] == b"\x22\xff\xff" and spans
    name = jp.names[jp.containing(pc)]
    assert name == en.names[en.containing(target)] and jp.names.count(name) == en.names.count(name) == 1
    first, second = (s.function(s.names.index(name), decoder.bind(s.data)) for s in scripts)
    key, = [k for k, talk in first.talks.items() if talk == (pc, left)]
    assert Comparison(first, second).counterpart(key) == ((target, right), method)

    quest = left[3] == 12
    if quest:
        assert len(spans) == 1 and left.count(b"\x07") == 1 and left[-3:] == right[-3:] == b"\x06\x02\0"
        assert right[3:7] == b"\x0c#3C" and right[-6:-3] == b"#0C"
    else:
        assert left[3] == right[3] == 7 and len(spans) in (1, 2)
    for i, (a, b, c, d, page_method) in enumerate(spans):
        assert left[b + 2] == right[d + 2] == 2
        assert (a, c) == ((0, 0) if i == 0 else (spans[0][1] + 1, spans[0][3] + 1))
        assert page_method == ("single" if len(spans) == 1 else "anchored")
        if quest:
            expected = right[4:-3]
        else:
            # Skip the initial 07 or start just after the separator at the voice operand.
            j, e = a + 3 + (i == 0), c + 3 + (i == 0)
            assert left[j] == 17 and left[j:j + 5] == right[e:e + 5]
            expected = right[e + 5:d + 2].replace(b"\x01", b"\n")
        evidence = dict(size=len(jp.data), sha256=sha256(jp.data).hexdigest(), pc=pc,
                        opcode=0x22, start=a, end=b, boundary=2)
        identity = catalog.qualify({"scriptEvidence": evidence})["script_identity"]
        assert f"{identity['family']}/dat/{identity['filename']}" == resource
        result = reader.lookup(identity)
        assert isinstance(result, OfficialPage) and result.text == expected.decode("utf-8")
        assert (result.method, result.command_method, result.page_method) == ("conservative", method, page_method)
        source = result.source
        assert (source.pc, source.page_start, source.page_end) == (target, c, d)
        assert source.resource_sha256 == sha256(en.data).hexdigest()
        counts["quest" if quest else "voiced", page_method] += 1
        for field, wrong in (("resource_sha256", "0" * 64), ("resource_size", len(jp.data) + 1),
                             ("pc", pc + 1), ("opcode", 0x24), ("page_start", a + 1),
                             ("page_end", b - 1), ("page_boundary", 3)):
            assert isinstance(reader.lookup({**identity, field: wrong}), UnavailablePage)
            counts["rejected"] += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "v2", "v3", "decoder"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    before, after = load_index(args.v2), load_index(args.v3)
    assert before.keys() == after.keys() and len(before) == 460
    reader = OfficialEnglishReader(args.game, args.v3)
    decoder = SenScriptsDecoder(args.decoder)
    catalog = ScriptResources(args.game / "data/scripts", IMAGE_SHA256)
    assert not catalog.incomplete
    counts = Counter()
    for resource, row in after.items():
        old = before[resource]
        assert old[:4] == row[:4] and old[4].keys() <= row[4].keys()
        data = [p.read_bytes() for p in resource_paths(args.game, resource)]
        for content, size, digest in zip(data, row[:4:2], row[1:4:2], strict=True):
            assert len(content) == size and sha256(content).hexdigest() == digest
        scripts = None
        for pc, command in row[4].items():
            prior = old[4].get(pc)
            if prior is None:
                counts["new commands"] += 1
            else:
                assert prior[:4] == command[:4]
                counts["preserved pages"] += len(prior[4])
                if prior == command:
                    continue
                assert not prior[4]
            if scripts is None:
                scripts = tuple(map(Script, data))
                counts["changed pairs"] += 1
            check_addition(scripts, decoder, reader, catalog, resource, int(pc), command, counts)
    assert counts == {"preserved pages": 72552, "new commands": 57, "changed pairs": 69,
                      ("quest", "single"): 129, ("voiced", "single"): 2, ("voiced", "anchored"): 4,
                      "rejected": 945}
    print(dict(counts))


if __name__ == "__main__":
    main()
