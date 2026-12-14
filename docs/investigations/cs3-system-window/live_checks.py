"""Reconcile the two private #37 continuation files. Preserve the original strict verdict."""

import argparse
import json
from pathlib import Path

from compare import clean_body, close_observed, compare_pass, typed
from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_active import map_measured_projection
from shizuru.engines.phyre.sen3.sen3_specimen_replay import operands

SESSION = "6fd140ab76f342fa8e7e796e8d4bf7f7"


def read_events(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def check_terminal(record, event):
    inv = event["inv"]
    result, cells = compare_pass(record, inv, end_seq=event["seq"])
    assert result["binding"] and result["prefix"] and result["projection"]
    assert not result["display"] and not result["body"] and not result["joint"]
    assert len(inv["wrappers"]) == 2 and len(inv["draws"]) == 4
    assert all(0 <= c.left < c.right <= 1920 and 0 <= c.top < c.bottom <= 1080 for c in cells)

    # #36 measured_rows (inside compare_pass) checks every wrapper and guarded
    # draw in order. Account separately for the rejected visit inside each pair.
    runs = []
    visits = iter(inv["draws"])
    for wrapper in inv["wrappers"]:
        other, draw = next(visits), next(visits)
        assert wrapper["seq"] < other["seq"] < draw["seq"]
        assert other["native_callers"] is False and draw["native_callers"] is True
        assert other["buffer"] == draw["buffer"] == "body"
        assert other["registers"] == draw["registers"] and other["length"] == draw["length"]
        assert not draw.get("unreadable") and not draw["metrics"].get("unreadable")
        assert all(not glyph.get("unreadable") for glyph in draw["glyphs"])
        snapshot = bytes.fromhex(draw["parser_locals_hex"])
        assert draw["command_flag"] == 0
        assert int.from_bytes(snapshot[0x50:0x58], "little") == int(inv["command_owner"], 16)
        assert int.from_bytes(snapshot[0x60:0x68], "little") == int(record["preparation"]["manager"], 16)
        metrics = operands(draw)
        text = bytes.fromhex(draw["scratch"]["hex"]).decode()
        runs.append(dict(text=text, x=metrics["origin"][0], y=metrics["origin"][1],
                         height=metrics["height"], advances=metrics["advances"]))
        print("wrapper / excluded visit / guarded draw", wrapper["seq"], other["seq"], draw["seq"],
              "glyphs", metrics["glyphs"], "source cursor offset", draw["route"]["source_offset"])

    projected, lookup = map_measured_projection(record["capture_text"], runs, "", [])
    assert cells == projected and lookup == {"lookup_text": record["capture_text"]}
    assert [c.char_index for c in cells] == [i for i in range(25) if i != 10]
    return cells


def check_receipt(events, log):
    if not __debug__:
        raise RuntimeError("Run this evidence check with Python assertions enabled.")
    start, = (e for e in log if e["type"] == "capture-start")
    assert start["session_id"] == SESSION and start["executable_sha256"] == IMAGE_SHA256
    backend = [json.loads(e["message"]) for e in log if e["type"] == "console"
               and e["source"] == "backend" and e["message"].startswith("{")]
    pending, = (e for e in backend if e["type"] == "active-page" and e["state"] == "pending" and e["page_id"] == 1)
    assert [e["event"] for e in events] == ["candidate", "bound", "pass", "pass", "pass", "pass", "pre-write", "retired"]
    assert all(e["session_id"] == SESSION and e["host_page_id"] == e["pageId"] == e["generation"] == 1 for e in events)
    assert all(a["seq"] < b["seq"] and int(a["qpc_ns"]) < int(b["qpc_ns"]) for a, b in zip(events, events[1:]))
    for event in events:
        view = event["viewport"]
        assert view["pid"] == start["pid"] and view["epoch"] == 2 and view["full_client"]
        assert (view["state"], view["Width"], view["Height"]) == ("fullscreen-window", 1920, 1080)
        assert int(view["epoch_ns"]) <= int(view["observed_ns"]) <= int(event["qpc_ns"])

    candidate, bound, early, second, first_draw, repeat, write, retired = events
    record = candidate["record"]
    prep, display = record["preparation"], record["display"]
    assert pending["session_id"] == SESSION and pending["captured_ns"] == display["captured_ns"]
    assert prep["generation"] == 1 and prep["entered"]["seq"] < display["seq"] < candidate["seq"]
    assert display["saved_owner"] == "null" and display["manager"] == prep["manager"]
    assert clean_body(record) == 1 and record["prepared"]["start"] == 0
    raw = bytes.fromhex(record["prepared"]["hex"])
    assert len(raw) == 75 and raw == b"\x0b" + record["capture_text"].replace("\n", "\x01").encode() + b"\x02"

    first = early["inv"]
    assert bound["pass"] == first["entry"]["seq"] and bound["step"] == first["dispatch"][0]["seq"]
    assert bound["owner"] == first["binding"] and bound["step"] < bound["seq"] < first["exit"]["seq"]
    assert first["result"] == second["inv"]["result"] == "observed-no-draw"
    command = bound["owner"]["command"]
    previous = candidate["seq"]
    for event in (early, second, first_draw, repeat):
        inv = event["inv"]
        assert previous < inv["entry"]["seq"] < inv["exit"]["seq"] < event["seq"]
        previous = event["seq"]
        assert inv["mode"] == 3 and inv["caller_rva"] == 0x3019c5 and inv["command_owner"] == command
        assert inv["active_source"]["hex"] == record["prepared"]["hex"] and inv["input_offset"] == 0
        assert inv["source"] == inv["effective_source"] == prep["source"]
        assert [step["offset"] for step in inv["dispatch"]] == [0, 1]
        for step in inv["dispatch"]:
            assert step["saved_owner"] == bound["owner"]["object"] and step["saved_manager"] == prep["manager"]
            assert step["command_flag"] == 0 and step["scratch_prefix_hex"] == "00"
            assert step["owner"] == inv["entry_owner"]
        assert inv["entry_owner"] == inv["exit_owner"] == inv["binding"]
        assert typed(inv["entry_owner"], record, command) and inv["entry_owner"]["external_source"] == prep["source"]
    assert check_terminal(record, first_draw) == check_terminal(record, repeat)
    assert previous < write["pre"]["seq"] and retired["reason"] == "post-close"
    assert close_observed(record, retired, bound, write)
    pre = write["pre"]["owner"]
    assert pre["flags"] & 5 == 1 and retired["owner"]["flags"] & 5 == 5
    assert {k for k in pre if pre[k] != retired["owner"][k]} == {"current", "flags"}
    assert retired["owner"]["effective"] == display["cursor"] and retired["inflight"] == 0
    print("Same occurrence, two identical 24-cell layouts and same-owner close verified. Strict joint remains false.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    check_receipt(read_events(args.receipt), read_events(args.log))
