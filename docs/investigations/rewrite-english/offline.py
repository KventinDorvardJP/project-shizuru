"""Compare qualified Rewrite+ archives without printing or saving their text."""

import argparse
import json
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from unicodedata import category

from offline_format import FLOW_OPS, Package, Record, Scene, StudyError


JP_SHA256 = "39a1d29a48f9d27035e760d5a49c27013d072da9082441589f0a18670334979b"
EN_SHA256 = "b176d779587c21fd661127b8223387f5a31217bb6a1f005b71108e8c1ea203ec"


@dataclass(frozen=True)
class Occurrence:
    """Identity for a fully revealed JP body independently verified by the caller."""

    scene: int
    pc: int
    string_id: int
    read_flag: int
    line: int
    string_offset: int
    units: int
    scene_bytes: int
    scene_sha256: str
    prefix_sha256: str


@dataclass(frozen=True)
class Resolution:
    method: str | None
    reason: str | None = None
    english: Record | None = None
    english_text: str | None = field(default=None, repr=False)

    @property
    def english_units(self):
        return self.english.units if self.english else None


@dataclass(frozen=True)
class _PageContext:
    speaker: str | None = field(repr=False)
    voice_args: tuple[int, ...]
    preceding_call: bytes | None = field(default=None, repr=False)


class Pair:
    """Independent lookup within one qualified scene pair at a time."""

    def __init__(self, jp_path: Path, en_path: Path):
        self.jp = Package(jp_path, JP_SHA256)
        self.en = Package(en_path, EN_SHA256)
        self._cached = None

    def en_slot(self, slot: int) -> int | None:
        if not 0 <= slot < len(self.jp.names):
            return None
        return self.en.slots.get(self.jp.names[slot])

    def _scene_pair(self, slot, other_slot):
        if self._cached is None or self._cached[0] != slot:
            left, right = self.jp.scene(slot), self.en.scene(other_slot)
            self._cached = slot, left, right, _align(left, right)
        return self._cached[1:]

    def resolve(self, source: Occurrence) -> Resolution:
        other_slot = self.en_slot(source.scene)
        if other_slot is None:
            return Resolution(None, "scene has no unique English counterpart")
        if self.jp.prefix_sha256 != source.prefix_sha256:
            return Resolution(None, "Japanese package header fingerprint mismatch")
        try:
            left, right, (method, matches, _) = self._scene_pair(source.scene, other_slot)
        except StudyError:
            return Resolution(None, "scene pair could not be disassembled")
        if len(left.data) != source.scene_bytes or sha256(left.data).hexdigest() != source.scene_sha256:
            return Resolution(None, "Japanese decoded scene fingerprint mismatch")
        index = left.by_pc.get(source.pc)
        record = Record(
            source.scene, source.pc, source.string_id, source.read_flag,
            source.line, source.string_offset, source.units,
        )
        if index is None or record not in left.statements[index].records:
            return Resolution(None, "Japanese instruction or string identity mismatch")
        peer = matches.get(index)
        if peer is None:
            return Resolution(None, "no matching structure around the Japanese instruction")
        return _correspondence(left, right, index, peer, method)


def _unbroken(statements):
    return not any(
        statement.entry or FLOW_OPS.intersection(statement.effects)
        for statement in statements
    )


def _align(left: Scene, right: Scene):
    jp, en = left.statements, right.statements
    if left.code == right.code and left.flow == right.flow and [s.shape for s in jp] == [s.shape for s in en]:
        return "exact-structure", {i: i for i, s in enumerate(jp) if s.records}, Counter()
    jp_counts = Counter(s.shape for s in jp)
    en_counts = Counter(s.shape for s in en)
    non_anchor_effects = FLOW_OPS.union({"CD_TEXT", "CD_NAME", "CD_COMMAND"})
    en_anchors = {
        s.shape: index for index, s in enumerate(en)
        if en_counts[s.shape] == jp_counts[s.shape] == 1
        and s.effects and not s.entry and not non_anchor_effects.intersection(s.effects)
    }
    jp_anchors = [
        (index, en_anchors[s.shape]) for index, s in enumerate(jp)
        if s.shape in en_anchors and not s.entry
    ]
    en_order = {index: slot for slot, index in enumerate(sorted(en_anchors.values()))}
    matches = {}
    intervals = Counter(anchors=len(jp_anchors))
    for (i, j), (i_end, j_end) in zip(jp_anchors, jp_anchors[1:]):
        if en_order[j_end] != en_order[j] + 1:
            intervals["reordered"] += 1
            continue
        a, b = jp[i:i_end + 1], en[j:j_end + 1]
        if not (_unbroken(a) and _unbroken(b)):
            intervals["branch"] += 1
            continue
        a_count = sum(len(s.records) for s in a)
        b_count = sum(len(s.records) for s in b)
        if a_count != b_count:
            # This measures authored text operations. A changed count alone
            # cannot distinguish a split from an insertion or a merge from a deletion.
            intervals["more_english_text_ops" if b_count > a_count else "fewer_english_text_ops"] += 1
            continue
        if len(a) != len(b) or any(
            s.shape != t.shape or s.line - a[0].line != t.line - b[0].line
            for s, t in zip(a, b)
        ):
            intervals["changed_structure"] += 1
            continue
        intervals["unchanged"] += 1
        matches.update((i + k, j + k) for k, s in enumerate(a) if s.records)
    return "anchored-structure", matches, intervals


def _page_context(scene: Scene, index: int):
    """Check a closed, single-literal script segment around the requested record."""
    statements = scene.statements
    current = statements[index]
    if (
        not current.literal or len(current.records) != 1 or index + 1 >= len(statements)
        or not statements[index + 1].wait or statements[index + 1].line != current.line
    ):
        return None
    record = current.records[0]
    if record.line != current.line or not record.units or record.string_id is None:
        return None
    text = scene.strings[record.string_id]
    if not text or any(category(char).startswith("C") or char in ("\u2028", "\u2029") for char in text):
        return None
    speaker, voice_args = None, ()
    previous = index - 1
    while previous >= 0:
        statement = statements[previous]
        if statement.wait:
            if _unbroken(statements[previous + 1:index + 2]):
                return _PageContext(speaker, voice_args)
            break
        if (
            statement.effects == ("global.farcall",)
            and index - previous == 3
            and previous > 0 and statements[previous - 1].wait
            and statement.line != current.line
            and statements[index - 2].voice_args and statements[index - 1].speaker is not None
            and statements[index - 2].line == statements[index - 1].line == current.line
            and (index + 2 == len(statements) or statements[index + 2].line != current.line)
            and _unbroken(statements[previous:index + 2])
        ):
            return _PageContext(speaker, voice_args, statement.shape)
        if statement.speaker is not None and speaker is None:
            speaker = scene.strings[statement.speaker]
        elif statement.voice_args and not voice_args:
            voice_args = statement.voice_args
        else:
            break
        previous -= 1
    return None


def _correspondence(left, right, index, peer, method):
    jp_context, en_context = _page_context(left, index), _page_context(right, peer)
    if jp_context is None or en_context is None:
        return Resolution(None, "unsupported or unproved single-literal wait boundary")
    if jp_context != en_context:
        return Resolution(None, "speaker or voice evidence conflicts")
    voice = jp_context.voice_args[0] if jp_context.voice_args else None
    unique_voice = voice is not None and left.voices[voice] == right.voices[voice] == 1
    record = right.statements[peer].records[0]
    if jp_context.preceding_call is not None:
        if unique_voice:
            return Resolution(None, "voice-linked record with unproved page boundary", record)
        return Resolution(None, "unsupported or unproved single-literal wait boundary")
    if method == "anchored-structure" and unique_voice:
        method = "unique-voice"
    return Resolution(method, english=record, english_text=right.strings[record.string_id])


def _scene_counts(scene):
    records = [record for s in scene.statements for record in s.records]
    literal_ids = [s.records[0].string_id for s in scene.statements if s.literal]
    literals = {scene.strings[string_id] for string_id in literal_ids}
    return Counter(
        text_ops=len(records),
        name_ops=sum(s.effects.count("CD_NAME") for s in scene.statements),
        voice_ops=sum(s.effects.count("global.koe") for s in scene.statements),
        distinct_voice_ids_per_scene=len(scene.voices),
        recognized_voice_ops=sum(scene.voices.values()),
        recognized_two_int_voice_ops=sum(len(s.voice_args) == 2 for s in scene.statements),
        branch_ops=sum(sum(s.effects.count(op) for op in ("CD_GOTO_TRUE", "CD_GOTO_FALSE")) for s in scene.statements),
        string_entries=len(scene.strings),
        direct_literal_ops=len(literal_ids),
        repeated_literal_occurrences=len(literal_ids) - len(literals),
        reused_literal_id_occurrences=len(literal_ids) - len(set(literal_ids)),
        text_ops_before_supported_wait=sum(
            len(s.records) for s, after in zip(scene.statements, scene.statements[1:]) if after.wait
        ),
        texts_before_authored_newline=sum(
            len(s.records)
            for s, after in zip(scene.statements, scene.statements[1:])
            if {"global.nl", "global.nli"}.intersection(after.effects)
        ),
    )


def compare(pair: Pair, slots=None):
    jp, en = pair.jp, pair.en
    scene_pairs = [(slot, pair.en_slot(slot)) for slot in range(len(jp.names))]
    paired = [(slot, peer) for slot, peer in scene_pairs if peer is not None]
    scene_summary, jp_counts, en_counts = Counter(), Counter(), Counter()
    intervals, resolution = Counter(), Counter()
    incomplete = []
    for slot, peer in paired:
        if slots is not None and slot not in slots:
            continue
        try:
            left, right, (method, matches, evidence) = pair._scene_pair(slot, peer)
        except StudyError:
            incomplete.append((slot, peer))
            continue
        before, after = _scene_counts(left), _scene_counts(right)
        jp_voices = [s.voice_args for s in left.statements if s.voice_args]
        en_voices = [s.voice_args for s in right.statements if s.voice_args]
        scene_summary.update({
            "disassembled": 1,
            "equal_bytecode": left.code == right.code,
            "equal_text_op_counts": before["text_ops"] == after["text_ops"],
            "same_string_table_size": before["string_entries"] == after["string_entries"],
            "same_branch_counts": before["branch_ops"] == after["branch_ops"],
            "same_voice_op_counts": before["voice_ops"] == after["voice_ops"],
            "same_ordered_literal_voice_arguments": jp_voices == en_voices,
            "same_name_op_counts": before["name_ops"] == after["name_ops"],
            "exact_control_structure": method == "exact-structure",
            "with_text_ops": max(before["text_ops"], after["text_ops"]) > 0,
            "supported_structure_candidates": len(matches),
        })
        jp_counts.update(before)
        en_counts.update(after)
        intervals.update(evidence)
        for index, match in matches.items():
            result = _correspondence(left, right, index, match, method)
            resolution[result.method or result.reason] += 1
    return {
        "jp": {"size": jp.size, "sha256": jp.sha256, "scenes": len(jp.names), **jp_counts},
        "en": {"size": en.size, "sha256": en.sha256, "scenes": len(en.names), **en_counts},
        "scene_pairs_by_exact_name": len(paired),
        "scene_pairs_at_same_slot": sum(slot == peer for slot, peer in paired),
        "scene_pairs_compared": dict(scene_summary),
        "incomplete_scene_pairs": incomplete,
        "intervals": dict(intervals),
        "page_candidates": dict(resolution),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jp", type=Path)
    parser.add_argument("en", type=Path)
    parser.add_argument("--scene", type=int, action="append", help="Restrict comparison to these Japanese scene slots.")
    args = parser.parse_args()
    try:
        result = compare(Pair(args.jp, args.en), args.scene)
    except (StudyError, OSError) as exc:
        parser.exit(1, f"Comparison unavailable ({type(exc).__name__}).\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
