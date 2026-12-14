"""Check the four #42 archive shapes against installed commands and two local indexes.

Run with the repository on PYTHONPATH. Never print game text or store a script corpus.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cs3-system-english"))

from check_pairs import ARCHIVE, byte_hits
from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_correspondence import Comparison
from shizuru.engines.phyre.sen3.sen3_identity import ScriptResources
from shizuru.engines.phyre.sen3.sen3_localization import OfficialEnglishReader, OfficialPage, UnavailablePage, load_index, resource_paths
from shizuru.engines.phyre.sen3.sen3_localization_pages import SYSTEM_FRAME, equal_count, page_match, pages, selected_page
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder
from shizuru.engines.phyre.sen3.sen3_script import Script
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen


def archives(store):
    records = {}
    for page in (160, 161, 162, 163, 336, 340):
        path, = store.glob(f"*-{ARCHIVE}-{page:06}-*.json.gz")
        packet = read_specimen(path)
        assert packet["session"]["executable_sha256"] == IMAGE_SHA256
        assert packet["session"]["session_id"] == ARCHIVE
        record = records[page] = packet["native"]
        assert record["page_id"] == page and record["preparation"]["site_rva"] == 0x3D96E1
        prepared = record["prepared"]
        span = prepared["span"]
        assert span["start"] == record["display"]["source_offset"]
        assert span["boundary"] == 2 and span["end"] == prepared["end"]
        if page in (161, 163):
            previous = records[page - 1]
            assert previous["preparation"] == record["preparation"]
            assert previous["retirement"]["reason"] == "page-replaced"
            assert previous["prepared"]["end"] == prepared["start"] == span["separator"] == span["start"] - 1
        else:
            assert prepared["start"] == span["start"] == 0 and span["separator"] is None
    return records


def check_candidate(game, decoder, catalog, old, new, number, record, raw, resource, offset):
    jp, en = (Script(p.read_bytes()) for p in resource_paths(game, resource))
    pc = offset - record["prepared"]["start"] - 3
    assert jp.data[pc:pc + 3] == b"\x22\xff\xff"
    name = jp.names[jp.containing(pc)]
    assert jp.names.count(name) == en.names.count(name) == 1
    left, right = (s.function(s.names.index(name), decoder.bind(s.data)) for s in (jp, en))
    (key, command), = ((k, raw) for k, (start, raw) in left.talks.items() if start == pc)
    assert command[3 + record["prepared"]["start"]:3 + record["prepared"]["end"]] == raw
    (en_pc, counterpart), method = Comparison(left, right).counterpart(key)
    jp_pages, en_pages = pages(command), pages(counterpart)
    span = record["prepared"]["span"]
    i, = (n for n, p in enumerate(jp_pages) if (p.start, p.end) == (span["start"], span["end"]))
    page = jp_pages[i]
    assert page.text == record["capture_text"]
    target, policy = page_match(jp_pages, en_pages, i)
    if target is None:
        policy = equal_count(jp_pages, en_pages)
        assert policy == "equal-count"
        target = i
    expected = en_pages[target]
    assert (policy, len(jp_pages), len(en_pages)) == (
        ("equal-count", 2, 2) if number <= 163 else ("single", 1, 1))
    evidence = dict(size=len(jp.data), sha256=sha256(jp.data).hexdigest(), pc=pc,
                    opcode=0x22, start=page.start, end=page.end, boundary=2)
    identity = catalog.qualify({"scriptEvidence": evidence})["script_identity"]
    assert f"{identity['family']}/dat/{identity['filename']}" == resource
    before, result = old.lookup(identity), new.lookup(identity)
    if number <= 163:
        assert before == result
    else:
        assert isinstance(before, UnavailablePage) and before.reason in ("page-unmapped", "command-unmapped")
    assert isinstance(result, OfficialPage)
    assert (result.command_method, result.page_method, result.text) == (method, policy, expected.text)
    source = result.source
    assert (source.pc, source.opcode, source.page_start, source.page_end, source.page_boundary) == (
        en_pc, counterpart[0], expected.start, expected.end, 2)
    assert source.filename == resource_paths(game, resource)[1].relative_to(game).as_posix()
    assert (source.resource_size, source.resource_sha256) == (len(en.data), sha256(en.data).hexdigest())
    for field, value in (("page_start", max(1, page.start - 1)), ("page_end", page.end - 1),
                         ("page_boundary", 3), ("opcode", 0x24), ("pc", pc + 1),
                         ("resource_size", len(jp.data) - 1), ("resource_sha256", "0" * 64)):
        assert isinstance(new.lookup({**identity, field: value}), UnavailablePage)
    print(f"p{number} {resource} {pc:#x} [{page.start},{page.end}) -> {en_pc:#x} "
          f"[{expected.start},{expected.end}) {result.method}/{method}/{policy}")


def compare_indexes(game, reader, old, new):
    assert old.keys() == new.keys()
    counts = Counter()
    for name, row in old.items():
        assert row[:4] == new[name][:4]
        updated = new[name][4]
        for pc, command in row[4].items():
            assert updated[pc][:4] == command[:4], (name, pc)
            if command[4]:
                assert updated[pc][4] == command[4], (name, pc)
            counts["preserved pages"] += len(command[4])
        counts["new commands"] += len(updated) - len(row[4])
        counts["total pages"] += sum(len(command[4]) for command in updated.values())
        additions = [pc for pc in updated if pc not in row[4] or updated[pc][4] != row[4][pc][4]]
        if not additions:
            continue
        jp, en = (path.read_bytes() for path in resource_paths(game, name))
        family, _, filename = name.split("/")
        for pc in additions:
            length, en_pc, en_length, method, spans = updated[pc]
            offset = int(pc)
            left, right = jp[offset:offset + length], en[en_pc:en_pc + en_length]
            assert SYSTEM_FRAME.fullmatch(left) and SYSTEM_FRAME.fullmatch(right)
            assert left[3] == right[3] and spans == [[0, length - 4, 0, en_length - 4, "single"]]
            result = reader.lookup(dict(executable_sha256=IMAGE_SHA256, resource_size=row[0],
                                        resource_sha256=row[1], family=family, filename=filename,
                                        pc=offset, opcode=0x22, page_start=0,
                                        page_end=length - 4, page_boundary=2))
            assert isinstance(result, OfficialPage) and result.text == pages(right)[0].text
            assert result.command_method == method and result.page_method == "single"
            assert (result.source.pc, result.source.resource_sha256) == (en_pc, row[3])
            counts[f"new {left[3]:02x}"] += 1
    assert counts == {"preserved pages": 72491, "new commands": 25, "total pages": 72552,
                      "new 0b": 60, "new 0c": 1}
    print(dict(counts))


def check_display(game, index):
    script = Path(__file__).with_name("display_summary.cjs")
    with subprocess.Popen(["node", script], stdin=subprocess.PIPE, encoding="ascii") as node:
        with node.stdin as stream:
            for resource, (_, _, size, digest, commands) in index.items():
                data = resource_paths(game, resource)[1].read_bytes()
                assert len(data) == size and sha256(data).hexdigest() == digest
                for _, pc, length, _, spans in commands.values():
                    for _, _, start, end, _ in spans:
                        text = selected_page(data, pc, length, start, end).text
                        stream.write(json.dumps(text, ensure_ascii=True) + "\n")
        if node.wait():
            raise RuntimeError("Display audit failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "original", "updated", "decoder", "store"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--display", action="store_true", help="Project all mapped EN pages in Node")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    records = archives(args.store)
    samples = {n: bytes.fromhex(r["prepared"]["hex"]) for n, r in records.items()}
    old, new = (OfficialEnglishReader(args.game, path) for path in (args.original, args.updated))
    index = load_index(args.updated)
    compare_indexes(args.game, new, load_index(args.original), index)
    decoder = SenScriptsDecoder(args.decoder)
    catalog = ScriptResources(args.game / "data" / "scripts", IMAGE_SHA256)
    hits = byte_hits(args.game, index, samples)
    for n, raw in samples.items():
        assert len(hits[n]) == (13 if n == 340 else 1)
        for resource, offset in hits[n]:
            check_candidate(args.game, decoder, catalog, old, new, n, records[n], raw, resource, offset)
    if args.display:
        check_display(args.game, index)


if __name__ == "__main__":
    main()
