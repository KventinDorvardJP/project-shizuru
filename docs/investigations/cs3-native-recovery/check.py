"""Reconcile #41 source decisions, recorded invocations and installed page candidates."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cs3-renderer-research"))

from prefix_compositions import assess, body_rows, compare_pass, ranking, source_plan
from system_window_evidence import size_plan
from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_active import composition_capture_prefix
from shizuru.engines.phyre.sen3.sen3_localization import OfficialEnglishReader, OfficialPage, load_index, resource_paths
from shizuru.engines.phyre.sen3.sen3_localization_pages import PREFIX, selected_page
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen


def archive(store):
    script = Path(__file__).with_name("gates.cjs")
    result = subprocess.check_output(["node", script, store], text=True)
    gates = {}
    for line in result.splitlines():
        session, page, old, new = json.loads(line)
        assert (session, page) not in gates
        gates[session, page] = old, new

    records, rejected, residual = set(), set(), set()
    history, publication, admission, selected, cells = (Counter() for _ in range(5))
    forms, cases = defaultdict(set), []
    for path in sorted(store.glob("*.json.gz")):
        packet = read_specimen(path)
        r, session = packet["native"], packet["session"]
        assert session["executable_sha256"] == IMAGE_SHA256
        key = session["session_id"], r["record_id"]
        assert key not in records
        records.add(key)
        occurrence = key[0], r["page_id"]
        old, new = gates.pop(occurrence)
        raw = bytes.fromhex(r["prepared"]["hex"])
        admission[bool(old), bool(new)] += 1
        history[bool(old), ranking.historical_result(r)] += 1
        events = packet["host_positions"]
        assert all((e["session_id"], e["page_id"]) == occurrence for e in events)
        sources = {e["position_source"] for e in events if e["type"] == "active-page"
                   and e.get("state") == "sampled" and e.get("dismissal_bound") and e["cell_count"] > 0}
        publication[bool(old), "native" if "native-qualified" in sources else "OCR" if "ocr" in sources else "none"] += 1
        if not old:
            rejected.add(raw)
        if not new:
            residual.add(raw)
            print("still excluded", occurrence[0][:8], occurrence[1], ranking.residual(r))
        if old == new:
            continue
        plan = size_plan(r) or source_plan(r)[0]
        assert plan and not plan.separator and "".join(plan.tags) == new["prefix"]
        forms[plan.voice].add(new["prefix"].encode("ascii"))
        outcome = assess(r, plan)
        assert outcome in ("joint", "rows only")
        selected[outcome, "literal" if old else "rejected"] += 1
        # Reconstruct each invocation independently, counting one comparable layout per occurrence.
        passes = (compare_pass(r, inv, plan) for inv in r["invocations"])
        layouts = {layout for _, layout in passes if layout}
        layout, = layouts
        cells[outcome] += len(layout)
        cases.append((raw, [e["script_identity"] for e in events if e.get("script_identity")]))
        print("popup", occurrence[0][:8], occurrence[1], plan.voice, new["prefix"], outcome,
              "body byte / capture start / cells", plan.offsets[-1], len(plan.retained), len(layout))
    assert not gates
    print("session/record keys", len(records), "sessions", len({s for s, _ in records}))
    print("before/after admission", dict(admission), "distinct excluded slices", len(rejected), len(residual))
    print("historical decision by baseline admission", dict(history))
    print("historical publication by baseline admission", dict(publication))
    print("changed plans", dict(selected), "comparable body cells", dict(cells))
    return forms, cases


def match(raw, forms):
    """Count matching indexed slices only. A slot cannot establish live dispatch or binding."""
    if not raw or raw[-1] != 2 or len(raw) > 4096:
        return None
    voice = raw.startswith(b"\x11")
    if voice and (len(raw) < 6 or not any(raw[1:3]) or raw[3:5] != b"\0\0"):
        return None
    start = 5 if voice else 0
    for form in forms[voice]:
        if not raw.startswith(form, start):
            continue
        tail = raw[start + len(form):-1]
        if re.match(rb"[A-Za-z0-9_]", tail) or (form == b"#4S" and tail.startswith((b"[", b"]"))):
            continue
        if body_rows(tail):
            return voice, form.decode("ascii")
    return None


def installed(game, index, forms, cases):
    reader = OfficialEnglishReader(game, index)
    counts, results, candidates = Counter(), Counter(), defaultdict(list)
    projections = []
    slots = 0
    for name, (size, digest, en_size, en_digest, commands) in load_index(index).items():
        jp_path, en_path = resource_paths(game, name)
        jp, en = jp_path.read_bytes(), en_path.read_bytes()
        assert len(jp) == size and sha256(jp).hexdigest() == digest
        assert len(en) == en_size and sha256(en).hexdigest() == en_digest
        for pc, (length, en_pc, en_length, method, spans) in commands.items():
            pc = int(pc)
            operand = pc + PREFIX[jp[pc]]
            slots += len(spans)
            for start, end, en_start, en_end, page_method in spans:
                raw = jp[operand:operand + end]
                if start or jp[pc] != 0x24 or not (form := match(raw, forms)):
                    continue
                voice, prefix = form
                retained = composition_capture_prefix({"entry": "exact-start", "prefix": prefix},
                                                      "exact-start" if voice else None)
                assert retained is not None
                projections.append((raw.hex(), voice, prefix, retained))
                selected_page(jp, pc, length, start, end, project=False)
                identity = dict(family=name.split("/")[0], filename=jp_path.name, pc=pc, opcode=jp[pc],
                                executable_sha256=IMAGE_SHA256, resource_size=size, resource_sha256=digest,
                                page_start=start, page_end=end, page_boundary=2)
                candidates[raw].append(identity)
                result = reader.lookup(identity)
                assert isinstance(result, OfficialPage)
                source = result.source
                assert (source.filename, source.pc, source.page_start, source.page_end, source.resource_sha256) == (
                    en_path.relative_to(game).as_posix(), en_pc, en_start, en_end, en_digest)
                assert (result.command_method, result.page_method) == (method, page_method)
                assert result.text == selected_page(en, en_pc, en_length, en_start, en_end).text
                counts[form] += 1
                results[result.method] += 1
    for raw, identities in cases:
        assert raw in candidates and all(i in candidates[raw] for i in identities)
    script = Path(__file__).with_name("gates.cjs")
    verified = subprocess.check_output(["node", script, "--installed"], input=json.dumps(projections), text=True)
    assert int(verified) == len(projections) == sum(counts.values())
    print("indexed JP slots", slots, "shapes (voice, prefix)", dict(counts))
    print("candidate slots", sum(counts.values()), "distinct slices", len(candidates), "reader", dict(results))
    print("selected archive slices", len({raw for raw, _ in cases}),
          "occurrences with recorded identity", sum(bool(ids) for _, ids in cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("store", "game", "index"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    installed(args.game, args.index, *archive(args.store))
