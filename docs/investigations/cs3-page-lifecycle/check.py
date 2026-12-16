"""Check the frozen #61 observations offline. Output contains no dialogue or addresses."""

import argparse
import hashlib
from pathlib import Path

from shizuru.engines.phyre.sen3 import sen3, sen3_specimen_replay
from shizuru.engines.phyre.sen3.sen3_active import lookup_projection
from shizuru.engines.phyre.sen3.sen3_localization import OfficialEnglishReader, OfficialPage
from shizuru.engines.phyre.sen3.sen3_ocr import subtitle_area
from shizuru.engines.phyre.sen3.sen3_ocr_hybrid import localize_stage


SESSION = "a5f71301bcb74cfda0f6db919a238e94"
RECORDS = {
    165: 165, 166: 166, 322: 324, 323: 325, 324: 326,
    112: 112, 113: 113, 328: 330, 329: 331, 331: 333, 332: 334, 333: 335, 370: 372, 371: 373,
}
# JP start/end, EN start/end within the corresponding operands. The earlier
# inputs use the last page's execution evidence solely for this offline check.
SPANS = {
    165: (0, 88, 0, 58), 166: (89, 187, 59, 136),
    322: (0, 114, 0, 119), 323: (115, 192, 120, 172), 324: (193, 318, 173, 285),
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def packet(directory, page):
    record = RECORDS[page]
    paths = list(directory.glob(f"cs3-*-{SESSION}-{record:06d}-*.json.gz"))
    require(len(paths) == 1, f"expected one frozen packet for p{page}")
    data = sen3_specimen_replay.read_specimen(paths[0])
    session, native = data["session"], data["native"]
    require(session["session_id"] == SESSION and session["executable_sha256"] == sen3.IMAGE_SHA256
            and native["record_id"] == record and native["page_id"] == page and native["final"]
            and native["preparation"]["site_rva"] == 0x3e0408, f"p{page} provenance")
    if page in (166, 324):
        require(sen3_specimen_replay.verify_image(paths[0], data), f"p{page} first frame")
    return data


def stamp(native):
    return int(native["display"]["captured_ns"])


def check_failure(group, reader):
    pages = [p["native"] for p in group]
    first, last = pages[0], pages[-1]
    number = first["page_id"]
    require(all(n["preparation"] == first["preparation"] and not n["first_binding"] for n in pages)
            and len(pages) == first["preparation"]["decoded_pages"], "preparation or binding")
    outer, inner = first["invocations"]
    require(inner["nested_under"] == outer["entry"]["seq"] == first["display"]["invocation_seq"]
            and inner["thread_id"] == outer["thread_id"] and inner["command_owner"] == outer["command_owner"]
            and all(v["mode"] == 3 and v["caller_rva"] == 0x30182a and v["input_offset"] == 0
                    and v["source"] == first["preparation"]["source"]
                    and v["active_source"]["state"] == "matches-prepared" and not v["draws"]
                    and not v["dispatch_skipped"] and v["stop_reason"] == "page-replaced"
                    for v in (outer, inner)), "nested parser")
    end, sep = inner["dispatch"][-2:]
    require((end["lead"], sep["lead"]) == (2, 3) and end["offset"] + 1 == sep["offset"]
            and sep["offset"] == first["prepared"]["end"]
            and bytes.fromhex(sep["parser_locals_hex"])[0x58] == 0, "crossing or stop byte")
    print(f"p{number} separator to next capture {(stamp(pages[1]) - int(sep['qpc_ns'])) / 1000:.1f} us")

    identity_event, = [e for e in group[-1]["host_positions"] if e.get("script_identity")]
    identity = identity_event["script_identity"]
    pc, name, en_pc = {165: (0xb204, "t0100.dat", 0x9afe), 322: (0x16d01, "t0010.dat", 0x15e52)}[number]
    require((identity["family"], identity["filename"], identity["pc"], identity["opcode"])
            == ("scena", name, pc, 0x24), "executed command")
    installed = (reader.game / "data" / "scripts" / "scena" / "dat" / name).read_bytes()
    operand = b"".join(bytes.fromhex(n["prepared"]["hex"]) for n in pages) + b"\0"
    require(hashlib.sha256(installed).hexdigest() == identity["resource_sha256"] and installed[pc] == 0x24
            and installed[pc + 7:pc + 7 + len(operand)] == operand, "installed operand")
    for index, (data, n) in enumerate(zip(group, pages)):
        page, span = n["page_id"], n["prepared"]["span"]
        if index:
            require(span["separator"] == pages[index - 1]["prepared"]["span"]["end"] == span["start"] - 1
                    and not n["invocation_count"], f"p{page} continuation")
        decision, = n["decisions"]
        require(decision["visits"] == (640 if page == 166 else 0)
                and n["display"]["source_offset"] == span["start"]
                and not any(e["state"] == "sampled" for e in data["host_positions"]), f"p{page} outcome")
        expected = "native-close" if n is last else "page-replaced"
        require(data["host_positions"][-1].get("reason") == expected, f"p{page} host retirement")
        candidate = dict(identity, page_start=span["start"], page_end=span["end"], page_boundary=span["boundary"])
        require([e["script_identity"] for e in data["host_positions"] if e.get("script_identity")]
                == ([candidate] if n is last else []), f"p{page} identity")
        result = reader.lookup(candidate)
        require(isinstance(result, OfficialPage) and result.source.pc == en_pc and result.method == "inferred"
                and (span["start"], span["end"], result.source.page_start, result.source.page_end) == SPANS[page],
                f"p{page} English")
        provenance = "qualified" if n is last else "modeled"
        print(f"p{page} +{(stamp(n) - stamp(first)) / 1e6:.4f} ms, {decision['visits']} visits, "
              f"{provenance} JP [{span['start']},{span['end']}) -> "
              f"EN [{result.source.page_start},{result.source.page_end}) {result.method}")

    attempts = group[-1]["ocr_frame"]["attempts"]
    require(len(attempts) == 2, "fallback count")
    for attempt in attempts:
        stages = attempt["frame"]["stages"]
        require(not attempt["binding_at_request"] and attempt["purpose"] == "fallback"
                and attempt["disposition"] == "unbound" and len(stages) == 2, "fallback provenance")
        for stage in stages:
            require(stage["provider"] == "windows", "unexpected OCR provider")
            results = []
            for n in pages:
                text, indices = lookup_projection(n["capture_text"])
                cells, report = localize_stage(text, indices, stage, *attempt["frame"]["client_crop"][2:])
                results.append((len(cells), bool(subtitle_area(text, indices, cells, report))))
            require(results == ([(22, True), (0, False)] if number == 165 else
                                [(13, False), (0, False), (0, False)]), "stored recognition replay")
        print(f"p{last['page_id']} frame +{(int(attempt['compositor_ns']) - stamp(last)) / 1e9:.4f} s, "
              f"both stages (cells, candidate band) {results}")
    print(f"Final identity received +{(int(identity_event['received_qpc_ns']) - stamp(last)) / 1e9:.4f} s")


def check_control(group):
    pages = [p["native"] for p in group]
    first = pages[0]
    for n in pages:
        binding = n["first_binding"]
        span = n["prepared"]["span"]
        require(n["preparation"] == first["preparation"] and binding["typed"] and binding["current"]
                and binding["object"] == first["first_binding"]["object"]
                and binding["source"] == n["preparation"]["source"]
                and binding["input_offset"] == (span["separator"] or 0), "control owner or input")
        print(f"p{n['page_id']} +{(stamp(n) - stamp(first)) / 1e6:.4f} ms, typed input {binding['input_offset']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("game", type=Path)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    with (args.game / "bin/x64/ed8_3_PC_JP.exe").open("rb") as exe:
        require(hashlib.file_digest(exe, "sha256").hexdigest() == sen3.IMAGE_SHA256, "installed build")
    reader = OfficialEnglishReader(args.game, args.index)
    for ids in ((165, 166), (322, 323, 324)):
        check_failure([packet(args.snapshot, i) for i in ids], reader)
    for ids in ((112, 113), (328, 329), (331, 332, 333), (370, 371)):
        check_control([packet(args.snapshot, i) for i in ids])


if __name__ == "__main__":
    main()
