"""Audit the installed #67 v3-to-v4 delta locally. No game process, files written or text output."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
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


def names(path, digest):
    """Read both installed tables independently of the production English parser."""
    data = path.read_bytes()
    assert sha256(data).hexdigest() == digest
    count, kinds = unpack_from("<HI", data)
    remaining, seen, found = Counter(), Counter(), {}
    pos = 6
    for _ in range(kinds):
        end = data.index(0, pos)
        remaining[data[pos:end]] = unpack_from("<I", data, end + 1)[0]
        pos = end + 5
    for _ in range(count):
        end = data.index(0, pos)
        kind = data[pos:end]
        remaining[kind] -= 1
        start = end + 3
        pos = start + unpack_from("<H", data, end + 1)[0]
        key = unpack_from("<H", data, start)[0]
        seen[key] += 1
        if kind == b"item":
            at = data.index(0, start + 4, pos) + 128
            found[key] = data[at:data.index(0, at, pos)].decode("utf-8")
    assert pos == len(data) and not any(remaining.values())
    return {k: v for k, v in found.items() if seen[k] == 1 and v.strip()}


def expand(record, table, japanese):
    """Consume each complete operand before considering control bytes again."""
    assert record.startswith(b"\x22\xff\xff") and record.endswith(b"\x06\x02\0")
    keys, text, shape = [], [], ""
    pos = 3
    while pos < len(record) - 3:
        if record[pos] == 12:
            assert record[pos + 1] == 16 and record[pos + 4] == 7
            key = unpack_from("<H", record, pos + 2)[0]
            assert 0 <= key < 5000 and key not in keys
            keys.append(key)
            text.append(table[key])
            shape += "I"
            pos += 5
        elif record[pos] == 1:
            text.append("\n")
            shape += "|"
            pos += 1
        else:
            start = pos
            while record[pos] >= 32:
                pos += 1
            assert pos > start
            literal = record[start:pos].decode("utf-8")
            assert "#" not in literal and "\\" not in literal
            text.append(literal)
            shape += "L"
    assert pos == len(record) - 3 and 1 <= len(keys) <= 3
    if japanese:
        assert shape == "|".join("IL" for _ in keys)
    return keys, "".join(text)


def check_page(pair, tables, decoder, catalog, readers, pc, command, counts):
    jp, en = pair
    length, target, en_length, method, pages = command
    assert pages == [[0, length - 4, 0, en_length - 4, "single"]]
    left, right = jp.data[pc:pc + length], en.data[target:target + en_length]
    keys, _ = expand(left, tables[0], True)
    en_keys, expected = expand(right, tables[1], False)
    assert keys == en_keys
    name = jp.names[jp.containing(pc)]
    assert name == en.names[en.containing(target)] and jp.names.count(name) == en.names.count(name) == 1
    first, second = (s.function(s.names.index(name), decoder.bind(s.data)) for s in pair)
    key, = [k for k, talk in first.talks.items() if talk == (pc, left)]
    assert Comparison(first, second).counterpart(key) == ((target, right), method)

    evidence = dict(size=len(jp.data), sha256=sha256(jp.data).hexdigest(), pc=pc,
                    opcode=0x22, start=0, end=length - 4, boundary=2)
    identity = catalog.qualify({"scriptEvidence": evidence})["script_identity"]
    old, current = readers
    assert isinstance(old.lookup(identity), UnavailablePage)
    result = current.lookup(identity)
    assert isinstance(result, OfficialPage) and result.text == expected
    assert (result.method, result.command_method, result.page_method) == ("conservative", method, "single")
    source = result.source
    assert (source.pc, source.page_start, source.page_end) == (target, 0, en_length - 4)
    assert source.resource_sha256 == sha256(en.data).hexdigest()
    counts[method] += 1
    for field, wrong in (("resource_sha256", "0" * 64), ("page_start", 1), ("page_end", length - 5),
                         ("page_end", length - 3), ("page_boundary", 0)):
        assert isinstance(current.lookup({**identity, field: wrong}), UnavailablePage)
        counts["rejected"] += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("game", "v3", "v4", "decoder"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    before, after = load_index(args.v3), load_index(args.v4)
    assert before.keys() == after.keys() and len(before) == 460
    readers = tuple(OfficialEnglishReader(args.game, path) for path in (args.v3, args.v4))
    decoder = SenScriptsDecoder(args.decoder)
    catalog = ScriptResources(args.game / "data/scripts", IMAGE_SHA256)
    assert not catalog.incomplete
    folder = args.game / "data/text"
    tables = (names(folder / "dat/t_item.tbl", "307fb5e581a9efc5af25ce35388a7521f1e865a724bba7e6852e2f3b78f106bc"),
              names(folder / "dat_en/t_item_en.tbl", "63bf20518c698089c0fce9b70849c6d33bced3369547788b9fccaa8998fea357"))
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
                counts["filled commands"] += 1
            if scripts is None:
                scripts = tuple(map(Script, data))
                counts["changed pairs"] += 1
            if command[4]:
                check_page(scripts, tables, decoder, catalog, readers, int(pc), command, counts)
            else:
                counts["without page"] += 1
    assert counts == {"preserved pages": 72687, "new commands": 97, "filled commands": 152,
                      "changed pairs": 80, "without page": 1, "rejected": 1240,
                      "whole-function": 119, "verified-block": 33, "local-context": 96}
    print(dict(counts))


if __name__ == "__main__":
    main()
