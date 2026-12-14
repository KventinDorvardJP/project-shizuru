"""Print sanitized facts from one fresh #37 JSONL receipt."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parent / "cs3-renderer-research")]
from system_window_evidence import MSG_SLOT, clean_body, leading_steps, measured_rows, slot_delta
from shizuru.engines.phyre.sen3.sen3_active import lookup_projection


def typed(owner, record, command, *, active=True):
    prepared, prep = record["prepared"], record["preparation"]
    if not owner or owner.get("vtable_rva") != 0x7F7E90 or owner.get("manager") != prep["manager"]:
        return False
    if (int(owner["object"], 16) != int(prep["manager"], 16) + MSG_SLOT
            or owner["command"] != command):
        return False
    if not active:
        return True
    return (owner.get("current") is True and owner["flags"] & 5 == 1
            and owner["source"] == prep["source"] and int(owner["input_offset"]) == prepared["start"]
            and owner["effective"] == prepared["address"]
            and int(owner["source"], 16) + int(owner["input_offset"]) == int(owner["effective"], 16))


def compare_pass(record, inv, *, end_seq=None):
    start = clean_body(record)
    exact = start == 1 and record["prepared"]["span"]["separator"] is None
    cells = measured_rows(record, inv, start, end_seq=end_seq) if exact else ()
    command = inv["command_owner"]
    object_id = inv["entry_owner"]["object"]
    manager = record["preparation"]["manager"]
    owners = (inv["entry_owner"], inv.get("binding"), inv["exit_owner"])
    steps = inv["dispatch"]
    binding = (all(typed(o, record, command) for o in owners)
               and inv["input_offset"] == record["prepared"]["start"]
               and inv["source"] == record["preparation"]["source"]
               and slot_delta(inv) == MSG_SLOT and len(steps) == 2
               and all(s.get("saved_owner") == object_id and s["saved_manager"] == manager
                       and typed(s.get("owner"), record, command) for s in steps))
    prefix = exact and leading_steps(record, inv, start)
    draws = inv["draws"]

    def draw_locals(draw):
        data = bytes.fromhex(draw.get("parser_locals_hex", ""))
        return (len(data) == 128 and int.from_bytes(data[0x50:0x58], "little") == int(command, 16)
                and int.from_bytes(data[0x60:0x68], "little") == int(manager, 16)
                and draw.get("command_flag") == 0)

    text = record["capture_text"]
    lookup, indices = lookup_projection(text)
    projection = bool(cells) and lookup == text and [c.char_index for c in cells] == [
        i for i in indices if text[i] != "\n"]
    display = record["display"]
    displayed = (display["saved_owner"] == object_id and display["manager"] == manager
                 and record["preparation"]["entered"]["seq"] < display["seq"] < inv["entry"]["seq"])
    body = (bool(cells) and len(draws) == len(inv["wrappers"]) and all(draw_locals(d) for d in draws)
            and all(0 <= c.left < c.right <= 1920 and 0 <= c.top < c.bottom <= 1080 for c in cells))
    return dict(seq=inv["entry"]["seq"], result=inv["result"], display=displayed, binding=binding,
                prefix=prefix, body=body, projection=projection, cells=len(cells), wrappers=len(inv["wrappers"]),
                draws=len(draws), joint=bool(displayed and binding and prefix and body and projection)), cells


def close_observed(record, retired, bound, pre_event):
    if not retired or not bound or not pre_event:
        return False
    pre = pre_event["pre"]
    if (pre != retired.get("pre") or not bound["seq"] < pre["seq"] < pre_event["seq"] < retired["seq"]
            or not typed(bound["owner"], record, bound["owner"]["command"])
            or not typed(pre["owner"], record, bound["owner"]["command"], active=False)
            or not typed(retired["owner"], record, bound["owner"]["command"], active=False)):
        return False
    old, operand, after = (int(x) for x in (pre["old"], pre["operand"], retired["after"]))
    if (after != operand or old & 0xffffffff != pre["owner"]["flags"]
            or after & 0xffffffff != retired["owner"]["flags"]):
        return False
    if pre["kind"] == "close":
        return (retired["reason"] == "post-close" and pre["width"] == 4
                and typed(pre["owner"], record, bound["owner"]["command"]) and old & 5 == 1
                and operand == ((old & 0xffffffe5) | 4) and not retired["owner"]["current"])
    # The reset method may have already cleared the source or active bits. A store
    # can be witnessed without proving retirement of a previously current source.
    return (pre["kind"] == "reset" and retired["reason"] == "post-reset" and pre["width"] == 8
            and operand == 0 and typed(pre["owner"], record, bound["owner"]["command"])
            and old != after and not retired["owner"]["current"])


def compare(events):
    first, = (e for e in events if e["event"] == "candidate")
    key = tuple(first[k] for k in ("session_id", "pageId", "generation"))
    if (events[0] is not first or first["record"]["preparation"]["generation"] != key[2]
            or any(tuple(e[k] for k in ("session_id", "pageId", "generation")) != key
                                      for e in events)
            or any(a["seq"] >= b["seq"] for a, b in zip(events, events[1:]))):
        raise ValueError("mixed occurrence or out-of-order receipt")
    record = first["record"]
    print("session/page/generation", *key)
    retired = next((e for e in events if e["event"] == "retired"), None)
    bound = next((e for e in events if e["event"] == "bound"), None)
    write = next((e for e in events if e["event"] == "pre-write"), None)
    boundaries = [e["seq"] for e in (retired, write and write["pre"]) if e]
    exemplar = None
    for e in events:
        if e["event"] != "pass":
            continue
        cutoff = min([e["seq"], *boundaries])
        details, cells = compare_pass(record, e["inv"], end_seq=cutoff)
        if details["joint"] and exemplar is None:
            exemplar = cells
        print(json.dumps({**details, "same_as_joint_layout": cells == exemplar if exemplar else None}))
    views = [e.get("viewport") or {} for e in events]
    print("single full-client 1080p epoch", len({v.get("epoch") for v in views}) == 1 and all(
        v.get("full_client") and (v.get("state"), v.get("Width"), v.get("Height")) ==
        ("fullscreen-window", 1920, 1080) and int(v["epoch_ns"]) <= int(e["qpc_ns"]) for v, e in zip(views, events)))
    print("host page matched", all(e["host_page_id"] == key[1] for e in events if e["event"] != "retired"))
    print("retirement", retired["reason"] if retired else "unobserved",
          "same-owner native transition", close_observed(record, retired, bound, write))
    if retired:
        print("observed relevant passes", retired["passes"], "terminal", retired["terminals"], "in flight", retired["inflight"])


def overlay_summary(events):
    session, = (e for e in events if e["type"] == "capture-start")
    summary, = (e for e in events if e["type"] == "session-summary")
    ready = False
    outcomes, opcodes, retired = {}, {}, Counter()
    for e in events:
        if e["type"] != "console" or e["source"] != "backend":
            continue
        message = e["message"].strip()
        ready |= message.startswith("sen3: ready.")
        if not message.startswith("{"):
            continue
        item = json.loads(message)
        if item.get("session_id") != session["session_id"]:
            continue
        page = item["page_id"]
        if item["type"] == "script-identity" and item["state"] == "qualified":
            opcodes[page] = hex(item["script_identity"]["opcode"])
        if item["type"] == "active-page":
            if item["state"] in ("pending", "unavailable", "sampled"):
                outcomes[page] = (item["state"], item.get("dismissal_bound"))
            elif item["state"] == "invalidated":
                retired[item.get("reason")] += 1
    if len(outcomes) != summary["observed"]:
        raise ValueError("page receipts disagree with the shutdown total")
    print("session", session["session_id"], "ready", ready, "exit", summary["exit_code"])
    print("displayed", sorted(outcomes), "outcomes", dict(Counter(outcomes.values())))
    print("qualified Talk opcodes", dict(Counter(opcodes.values())), "invalidations", dict(retired))
    print("unavailable", [(p, opcodes.get(p)) for p, outcome in outcomes.items() if outcome[0] == "unavailable"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--receipt", type=Path, help="one current system-window candidate JSONL")
    mode.add_argument("--log", type=Path, help="one current full overlay log")
    args = parser.parse_args()
    path = args.receipt or args.log
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    (compare if args.receipt else overlay_summary)(events)
