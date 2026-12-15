"""Qualify #53's additional direct voiced Rewrite+ proposals offline.

Use the repository root and docs/investigations/rewrite-alignment on PYTHONPATH.
The existing #53 index is opened read-only. Output contains only metadata.
"""

import argparse
from bisect import bisect_left
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re

from siglus_ssu import common
from siglus_ssu.CA import CharacterAnalizer

from audit import extensions, scripts
from storage import Lookup, _STRICT
from study import EVALUATION, baseline, connect, english, identity, provenance
from shizuru.engines.siglus.rewrite.english_format import Record


_SOURCE_LINE = re.compile(
    r"[ \t]*koe\([ \t]*([0-9]+)[ \t]*,[ \t]*(-?[0-9]+)[ \t]*\)[ \t]*"
    r"\u3010([^\u3011]+)\u3011[ \t]*(.+)r[ \t]*"
)


def active_lines(source):
    """Strip comments with the pinned compiler's lexer, retaining line numbers."""
    decoded, _, _ = common.decode_text_auto(source, stop_at_dos_eof=True)
    active = CharacterAnalizer().analize_file_1(decoded)
    return active.split("\n") if isinstance(active, str) else []


def authored_voice(lines, line, context):
    """Require the original active source voice, speaker, exact literal and R."""
    match = _SOURCE_LINE.fullmatch(lines[line - 1]) if 1 <= line <= len(lines) else None
    if not match or (int(match[1]), int(match[2])) != context.voice_args or match[3] != context.speaker:
        return False
    body = context.text
    quoted = '"' + body.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return match[4] in (body, quoted)


def voice_stream(scene):
    args = tuple(s.voice_args for s in scene.statements if s.voice_args)
    calls = sum(s.effects.count("global.koe") for s in scene.statements)
    return args if calls == len(args) else None


def complete_voice_line(scene, index, record):
    statements = scene.statements
    if index < 3 or index + 1 >= len(statements):
        return None
    prior, voice, name, body, wait = statements[index - 3:index + 2]
    if (not prior.wait or prior.line >= record.line or len(voice.voice_args) != 2
            or not name.speaker or not body.literal or body.records != (record,) or not wait.wait
            or any(s.line != record.line for s in (voice, name, body, wait))
            or (index + 2 < len(statements) and statements[index + 2].line == record.line)
            or not english._unbroken(statements[index - 3:index + 2])):
        return None
    return statements[index - 3:index + 2]


def shape(statement):
    return statement.shape, statement.speaker, statement.voice_args, len(statement.records)


def same_line_groups(statements):
    return tuple(a.line == b.line for a, b in zip(statements, statements[1:]))


def active_layout(source, statements):
    text_lines = {s.line for s in statements if s.records}
    return tuple(None if line in text_lines else raw.strip()
                 for line, raw in enumerate(source[statements[0].line - 1:statements[-1].line], statements[0].line)
                 if raw.strip())


def bracket(left, right, i, j, references):
    """Check the earlier strict text through the later strict wait on both sides."""
    if any(i == x or j == y or (x < i) != (y < j) for x, y, _ in references):
        return "reference-conflict", (), ()
    anchors = [(x, y) for x, y, method in references if method in _STRICT]
    at = bisect_left(anchors, i, key=lambda anchor: anchor[0])
    if at == 0 or at == len(anchors):
        return "no-strict-bracket", (), ()
    (a, b), (a_end, b_end) = anchors[at - 1:at + 1]
    jp, en = left.statements[a:a_end + 2], right.statements[b:b_end + 2]
    if not english._unbroken(jp) or not english._unbroken(en):
        return "bracket-flow", jp, en
    if (i - a, a_end - i) != (j - b, b_end - j):
        return "bracket-rank", jp, en
    if tuple(map(shape, jp)) != tuple(map(shape, en)) or same_line_groups(jp) != same_line_groups(en):
        return "bracket-structure", jp, en
    return "admitted", jp, en


def inspect_pair(reader, index, slot, pcs, sources):
    peer = reader.en.slots[reader.jp.names[slot]]
    left, right = reader.jp.scene(slot), reader.en.scene(peer)
    pair = dict(jp_slot=slot, en_slot=peer, jp_digest=left.digest, en_digest=right.digest,
                jp_bytes=len(left.data), en_bytes=len(right.data))
    candidates = []
    for pc in pcs:
        row = index.inspect(slot, pc)
        if row is None or row["scene_pair"] != pair or row["baseline"] is not None:
            raise ValueError("#53 pair or proposal provenance differs")
        relation = row["relation"]
        p, q = (Record(**items[0]) for items in (relation["jp"], relation["en"]))
        i, j = left.by_pc[p.pc], right.by_pc[q.pc]
        if (relation["kind"] != "one-to-one" or len(relation["jp"]) != 1 or len(relation["en"]) != 1
                or left.statements[i].records != (p,) or right.statements[j].records != (q,)):
            raise ValueError("#53 proposal does not identify exact compiled records")
        if not english._valid(identity(reader, left, p)):
            continue
        jp, en = english._page_context(left, i), english._page_context(right, j)
        if jp and jp == en and jp.preceding_call is None and jp.voice_args:
            candidates.append((p, q, i, j, jp, en, relation["method"]))
    if not candidates:
        return

    # The reference comes from the actual two #52 policies, independently of
    # the proposal and of the archived #53 reference table.
    old, structure = baseline(reader, slot, left, right, Counter())
    archived = {jp_pc: (en_pc, method) for jp_pc, en_pc, method in index.db.execute(
        "SELECT jp_pc, en_pc, method FROM baseline WHERE jp_slot = ?", (slot,)
    )}
    if archived != old:
        raise ValueError("actual #52 baseline differs from #53 baseline")
    references = [(left.by_pc[pc], right.by_pc[target], method) for pc, (target, method) in sorted(old.items())]
    claimed_english = set(structure.values())
    jp_voices = voice_stream(left)
    voice_order = jp_voices is not None and jp_voices == voice_stream(right)
    src_jp, src_en = (active_lines(sources[side][key]) for side, key in enumerate((slot, peer)))
    for p, q, i, j, jp, en, method in candidates:
        x, y = complete_voice_line(left, i, p), complete_voice_line(right, j, q)
        number = jp.voice_args[0]
        if not voice_order or left.voices[number] != 1 or right.voices[number] != 1:
            reason, a, b = "voice-order-or-uniqueness", (), ()
        elif not x or not y or tuple(map(shape, x)) != tuple(map(shape, y)):
            reason, a, b = "voice-line-structure", (), ()
        elif not authored_voice(src_jp, p.line, jp) or not authored_voice(src_en, q.line, en):
            reason, a, b = "active-source", (), ()
        elif i in structure or j in claimed_english:
            reason, a, b = "reference-conflict", (), ()
        else:
            reason, a, b = bracket(left, right, i, j, references)

        result = dict(jp_slot=slot, jp_pc=p.pc, jp_line=p.line, en_slot=peer, en_pc=q.pc,
                      en_line=q.line, proposal=method, reason=reason)
        if reason == "admitted":
            result.update(bracket_statements=len(a), bracket_farcall=any("global.farcall" in s.effects for s in a),
                          jp_flanks=[a[0].records[0].pc, a[-2].records[0].pc],
                          en_flanks=[b[0].records[0].pc, b[-2].records[0].pc],
                          same_active_layout=active_layout(src_jp, a) == active_layout(src_en, b),
                          same_physical_lines=all(s.line - a[0].line == t.line - b[0].line
                                                  for s, t in zip(a, b, strict=True)))
        yield result


def census(game):
    reader = english.open_official_english(game / english.IMAGE_NAME, EVALUATION)
    sources = scripts(reader.jp), scripts(reader.en)
    with closing(connect("full")) as db:
        index = Lookup(db, provenance("full"), reader)
        if not index.compatible:
            raise ValueError("expected a compatible #53 full index")
        rows = [row for slot, pcs in extensions(db).items()
                for row in inspect_pair(reader, index, slot, pcs, sources)]
    if not english._unchanged(reader.files):
        raise ValueError("Rewrite+ input resources changed during qualification")
    return rows


def locator_digest(rows):
    locations = sorted((r["jp_slot"], r["jp_pc"], r["en_slot"], r["en_pc"]) for r in rows)
    return sha256("".join(f"{a} {b} {c} {d}\n" for a, b, c, d in locations).encode("ascii")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--locators", action="store_true", help="print sanitized numeric evidence for each candidate")
    options = parser.parse_args()
    rows = census(options.game)
    admitted = [row for row in rows if row["reason"] == "admitted"]
    print(json.dumps(dict(candidates=len(rows), scenes=len({row["jp_slot"] for row in rows}),
                          outcomes=Counter(row["reason"] for row in rows),
                          methods=Counter(row["proposal"] for row in rows),
                          admitted_scenes=len({row["jp_slot"] for row in admitted}),
                          admitted_sha256=locator_digest(admitted),
                          admitted_bracket_farcall=sum(row["bracket_farcall"] for row in admitted),
                          same_active_layout=sum(row["same_active_layout"] for row in admitted),
                          same_physical_lines=sum(row["same_physical_lines"] for row in admitted)), sort_keys=True))
    if options.locators:
        for row in rows:
            print(json.dumps(row, sort_keys=True))


if __name__ == "__main__":
    main()
