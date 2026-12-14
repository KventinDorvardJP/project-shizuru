"""Verify installed English correspondence for the #37 and #40 green pages.

Run from the checkout root with PYTHONPATH=. and this project's Python.
The output contains resource offsets and decisions only.
"""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_correspondence import Comparison
from shizuru.engines.phyre.sen3.sen3_identity import FAMILIES, FILENAME, PREFIX
from shizuru.engines.phyre.sen3.sen3_localization import OfficialEnglishReader, OfficialPage, load_index, resource_paths
from shizuru.engines.phyre.sen3.sen3_localization_pages import pages
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder
from shizuru.engines.phyre.sen3.sen3_script import Script
from shizuru.engines.phyre.sen3.sen3_specimen_replay import operands, read_specimen


ARCHIVE = "b9b6c97688e34a6fb841ff68dae63f2f"
SESSION_37 = "6fd140ab76f342fa8e7e796e8d4bf7f7"
SESSION_40 = "ecaf825c9b5b4d3793c1e30f76802449"
GREEN_PAGES = ((1, 153), (2, 154), (3, 155), (4, 156), (5, 157), (6, 158), (7, 159),
               (8, 335), (10, 337), (11, 338), (12, 339))


def events(path):
    with path.open(encoding="utf-8-sig") as stream:
        return [json.loads(line) for line in stream]


def read_log(path, session):
    log = events(path)
    attached, = (row for row in log if row["type"] == "capture-start")
    assert attached["session_id"] == session and attached["executable_sha256"] == IMAGE_SHA256
    backend = [json.loads(row["message"]) for row in log if row.get("source") == "backend"
               and row["message"].startswith("{")]
    captured = [row["message"].rstrip("\r\n") for row in log if row.get("source") == "capture"
                and row["message"].strip()]
    pending = [row for row in backend if row["type"] == "active-page" and row["state"] == "pending"]
    assert all(row["session_id"] == session for row in pending)
    assert [row["page_id"] for row in pending] == list(range(1, len(captured) + 1))
    return log, backend, captured


def check_abstention(log, backend, session, page_id):
    occurrence = [row for row in backend
                  if row.get("session_id") == session and row.get("page_id") == page_id]
    pending, = (row for row in occurrence if row["type"] == "active-page" and row["state"] == "pending")
    assert pending["script_identity_status"] == "execution-conflict"
    assert all("script_identity" not in row for row in occurrence)
    translation, = (row for row in log if row["type"] == "translation-page"
                    and row["session_id"] == session and row["page_id"] == page_id
                    and row["provider"] == "cs3-local" and row["output"] == "official-en")
    assert translation["state"] == "unavailable" and translation["reason"] == "identity-unavailable"
    assert translation["identity_status"] == "execution-conflict"
    return pending


def prepared_page(record, captured):
    source = record["prepared"]
    raw = bytes.fromhex(source["hex"])
    assert (record["preparation"]["site_rva"] == 0x3D96E1
            and source["start"] == record["display"]["source_offset"] == 0)
    assert record["capture_text"] == captured and raw == b"\x0b" + captured.replace("\n", "\x01").encode() + b"\x02"
    return raw


def archived_layout(invocation):
    rows = []
    for draw in invocation["draws"]:
        if draw["native_callers"]:
            result = operands(draw)
            if result["state"] != "recomputed":
                return None
            x, y = result["origin"]
            rows.append(dict(x=x, y=y, height=result["height"], advances=result["advances"]))
    return rows


def specimens(store, receipt, log_37, log_40):
    log, backend, captured = read_log(log_40, SESSION_40)
    sampled = {row["page_id"]: row for row in backend if row["type"] == "active-page"
               and row["state"] == "sampled" and row.get("presentation", {}).get("family") == "system-color"}
    assert set(sampled) == {live for live, _ in GREEN_PAGES}
    result = {}
    for live, archived in GREEN_PAGES:
        check_abstention(log, backend, SESSION_40, live)
        path, = store.glob(f"*-{ARCHIVE}-{archived:06}-*.json.gz")
        packet = read_specimen(path)
        native = packet["native"]
        assert packet["session"]["session_id"] == ARCHIVE and native["page_id"] == archived
        assert packet["session"]["executable_sha256"] == IMAGE_SHA256
        assert sampled[live]["dismissal_bound"] and sampled[live]["position_source"] == "native-qualified"
        assert any(inv["result"] == "terminal-body-draw"
                   and archived_layout(inv) == sampled[live]["native_lines"] for inv in native["invocations"])
        result[f"#40 p{live} (archive p{archived})"] = prepared_page(native, captured[live - 1])

    log, backend, captured = read_log(log_37, SESSION_37)
    pending = check_abstention(log, backend, SESSION_37, 1)
    candidate, = (row for row in events(receipt) if row["event"] == "candidate")
    assert candidate["session_id"] == SESSION_37 and candidate["host_page_id"] == candidate["pageId"] == 1
    native = candidate["record"]
    assert native["display"]["captured_ns"] == pending["captured_ns"]
    result["#37 p1"] = prepared_page(native, captured[0])
    return result


def byte_hits(game, index, samples):
    hits = defaultdict(list)
    scanned = Counter()
    verified_indexed = set()
    for family in FAMILIES:
        for path in sorted((game / "data" / "scripts" / family / "dat").iterdir()):
            if not FILENAME.fullmatch(path.name):
                continue
            resource = f"{family}/dat/{path.name}"
            data = path.read_bytes()
            if resource in index:
                assert (len(data), sha256(data).hexdigest()) == tuple(index[resource][:2]), resource
                verified_indexed.add(resource)
            scanned[family] += 1
            for name, raw in samples.items():
                offset = data.find(raw)
                while offset != -1:
                    hits[name].append((resource, offset))
                    offset = data.find(raw, offset + 1)
    assert set(index) == verified_indexed
    print(f"Scanned installed Japanese resources {dict(scanned)}; verified {len(verified_indexed)} indexed JP files")
    return hits


def inspect_hit(game, index, decoder, reader, raw, resource, offset):
    jp_path, en_path = resource_paths(game, resource)
    jp_size, jp_hash, en_size, en_hash, commands = index[resource]
    jp, en = (Script(path.read_bytes()) for path in (jp_path, en_path))
    assert (len(jp.data), sha256(jp.data).hexdigest()) == (jp_size, jp_hash)
    assert (len(en.data), sha256(en.data).hexdigest()) == (en_size, en_hash)
    assert jp.name == en.name

    pc = offset - PREFIX[0x22]
    assert jp.data[pc:offset] == b"\x22\xff\xff"
    function_index = jp.containing(pc)
    function_name = jp.names[function_index]
    assert jp.names.count(function_name) == en.names.count(function_name) == 1
    left, right = (script.function(i, decoder.bind(script.data)) for script, i in
                   ((jp, function_index), (en, en.names.index(function_name))))
    (talk_key, jp_command), = ((key, command) for key, (start, command) in left.talks.items() if start == pc)
    jp_page, = pages(jp_command)
    assert (jp_page.start, jp_page.end) == (0, len(raw))
    assert jp_command[PREFIX[0x22]:-1] == raw

    (en_pc, en_command), command_method = Comparison(left, right).counterpart(talk_key)
    en_page, = pages(en_command)
    assert en_command[PREFIX[en_command[0]] + en_page.end - 1] == 2
    assert en_page.start == 0
    assert commands[str(pc)] == [len(jp_command), en_pc, len(en_command), command_method,
                                 [[jp_page.start, jp_page.end, en_page.start, en_page.end, "single"]]]

    identity = dict(family=resource.split("/")[0], filename=jp_path.name, executable_sha256=IMAGE_SHA256,
                    resource_size=jp_size, resource_sha256=jp_hash, pc=pc, opcode=0x22,
                    page_start=jp_page.start, page_end=jp_page.end, page_boundary=2)
    translated = reader.lookup(identity)
    assert isinstance(translated, OfficialPage)
    assert (translated.method, translated.command_method, translated.page_method) == ("conservative", command_method,
                                                                                     "single")
    source = translated.source
    assert (source.filename, source.executable_sha256, source.resource_size, source.resource_sha256) == (
        en_path.relative_to(game).as_posix(), IMAGE_SHA256, en_size, en_hash)
    assert (source.pc, source.opcode, source.page_start, source.page_end, source.page_boundary) == (
        en_pc, en_command[0], en_page.start, en_page.end, 2)
    assert translated.text == en_page.text
    print(f"  {resource} JP 0x22 @{pc:#x} [{jp_page.start},{jp_page.end})"
          f" -> {source.filename} EN {source.opcode:#x} @{source.pc:#x} [{source.page_start},{source.page_end})"
          f" {translated.method}/{command_method}/{translated.page_method}")
    return translated.text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "index", "decoder", "specimens", "receipt37", "log37", "log40"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with Python assertions enabled.")
    samples = specimens(args.specimens, args.receipt37, args.log37, args.log40)
    index = load_index(args.index)
    reader = OfficialEnglishReader(args.game, args.index)
    decoder = SenScriptsDecoder(args.decoder)
    hits = byte_hits(args.game, index, samples)

    for name, raw in samples.items():
        candidates = hits[name]
        expected = 2 if name == "#40 p3 (archive p155)" else 1
        assert len(candidates) == expected, (name, candidates)
        print(f"{name} live execution-conflict, English identity-unavailable, offline candidate count {len(candidates)}")
        translations = {inspect_hit(args.game, index, decoder, reader, raw, resource, offset)
                        for resource, offset in candidates}
        assert len(translations) == expected
        if expected > 1:
            print("  Identical Japanese page bytes yield distinct English projections across candidate identities.")


if __name__ == "__main__":
    main()
