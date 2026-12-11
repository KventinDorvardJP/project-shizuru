"""Offline controls and one-field counterexamples for the #34 correspondence comparison."""

from copy import deepcopy
from pathlib import Path
import sys

from body_correspondence import SESSION
from prefix_compositions import assess, compare_pass, read_specimen, source_plan


def main(store):
    def record(page):
        path, = store.glob(f"*-{SESSION}-{page:06}-*.json.gz")
        packet = read_specimen(path)
        assert packet["session"]["session_id"] == SESSION and packet["native"]["page_id"] == page
        return packet["native"]

    def check(label, actual, expected):
        if actual != expected:
            raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")
        print("passed", label)

    for page, expected in [(46, "joint"), (92, "joint"), (150, "joint"), (331, "joint"),
                           (28, "rows only"), (229, "rows only"), (95, "unresolved"),
                           (371, "unresolved"), (178, "conflict")]:
        n = record(page)
        plan, _ = source_plan(n)
        check(f"p{page} retained invocations", assess(n, plan), expected)
    for page in (151, 336):
        check(f"p{page} outside the leading-prefix plan", source_plan(record(page))[0], None)

    n = record(46)
    plan, _ = source_plan(n)
    check("p46 display, voice, tags and first body byte", plan.offsets, (0, 1, 6, 10, 14, 19, 24))
    check("p46 retained prefix", plan.retained, "#B[7]#H[2]")
    original, = (i for i in n["invocations"] if i["entry"]["seq"] == 30670)
    status, cells = compare_pass(n, original, plan)
    check("p46 selected pass", status, "prefix-and-rows")
    check("p46 captured cell indices", [c.char_index + len(plan.retained) for c in cells],
          [*range(10, 21), *range(22, 34)])
    for label, path, value, expected in (
        ("missing first-body transition", ("dispatch",), original["dispatch"][:6], "prefix-unobserved"),
        ("wrong intermediate cursor", ("dispatch", 3, "offset"), 9, "dispatch-mismatch"),
        ("disabled dispatch", ("dispatch", 2, "command_flag"), 1, "command-state"),
        ("different saved command owner", ("dispatch", 1, "parser_locals_hex"), "00" * 128, "prefix-owner-or-scratch"),
        ("nonempty prefix scratch", ("dispatch", 2, "scratch_prefix_hex"), "01", "prefix-owner-or-scratch"),
        ("missing wrapper", ("wrappers",), original["wrappers"][:1], "incomplete-observation"),
        ("wrong exit owner", ("exit_owner", "object"), "0x0", "entry-or-binding"),
        ("stale effective source", ("effective_source",), "0x0", "entry-or-binding"),
        ("missing exit", ("exit",), None, "entry-or-binding"),
    ):
        modified = deepcopy(original)
        target = modified
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        check(label, compare_pass(n, modified, plan)[0], expected)
    for page, capture_change in [(46, lambda text: text[5:]), (92, lambda text: "#M_A" + text)]:
        n = record(page)
        n["capture_text"] = capture_change(n["capture_text"])
        check(f"p{page} omitted/retained mismatch", source_plan(n)[1], "capture projection mismatch")
    n = record(46)
    n["prepared"]["span"]["separator"] -= 1
    check("separator outside the current span", source_plan(n)[1], "entry mismatch")
    n = record(46)
    raw = bytearray.fromhex(n["prepared"]["hex"])
    raw[4] = 1
    n["prepared"]["hex"] = raw.hex()
    check("voice high word", source_plan(n)[1], "voice operand")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
