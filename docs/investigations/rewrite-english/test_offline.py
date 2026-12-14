import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import offline
from offline_format import Record, Scene, Statement


def entry(line, effect, **kwargs):
    return Statement(line, effect.encode(), (effect,), **kwargs)


def text(line, pc, *, slot=0, string_id=0):
    record = Record(slot, pc, string_id, pc, line, 4 * string_id, 4)
    return Statement(line, b"text", ("global.msg_block", "CD_TEXT"), (record,), literal=True)


def wait(line):
    return entry(line, "global.r", wait=True)


def scene(statements, *, data=b"scene", code=b"code", strings=None):
    if strings is None:
        strings = ["body", "speaker"]
    return Scene(data, code, ((), (), ()), strings, tuple(statements))


class OfflineTest(unittest.TestCase):
    def test_resolve_by_pc_and_identity_even_for_equal_japanese_literals(self):
        jp = scene(
            [wait(0), text(1, 100), wait(1), text(2, 200, string_id=1), wait(2)],
            strings=["same", "same"],
        )
        en = scene(
            [wait(0), text(1, 100, slot=1), wait(1), text(2, 200, slot=1, string_id=1), wait(2)],
            strings=["this", "that"],
        )
        jp_pack = SimpleNamespace(names=("synthetic",), prefix_sha256="test", scene=lambda slot: jp)
        en_pack = SimpleNamespace(slots={"synthetic": 1}, scene=lambda slot: en)
        with patch("offline.Package", side_effect=[jp_pack, en_pack]):
            pair = offline.Pair(Path("jp"), Path("en"))
        source = offline.Occurrence(
            0, 200, 1, 200, 2, 4, 4, len(jp.data), sha256(jp.data).hexdigest(), "test"
        )
        second = pair.resolve(source)
        first = pair.resolve(replace(source, pc=100, read_flag=100, line=1, string_id=0, string_offset=0))
        self.assertEqual(second.english_text, "that")
        self.assertEqual(first.english_text, "this")
        self.assertEqual(second.english.scene, 1)
        self.assertEqual(second.method, "exact-structure")
        self.assertIsNone(pair.resolve(replace(source, pc=100)).english)
        self.assertIsNone(pair.resolve(replace(source, prefix_sha256="bad")).english)
        self.assertIsNone(pair.resolve(replace(source, scene_sha256="bad")).english)

    def test_reject_branch_targets_and_split_waits_in_an_anchor_interval(self):
        jp = scene([entry(10, "unique-left"), wait(11), text(12, 3), wait(12), entry(13, "unique-right")])
        eligible = scene(
            [entry(20, "unique-left"), wait(21), text(22, 80), wait(22), entry(23, "unique-right")],
            code=b"shifted code",
        )
        method, matches, _ = offline._align(jp, eligible)
        self.assertEqual(method, "anchored-structure")
        self.assertEqual(matches, {2: 2})
        self.assertEqual(offline._correspondence(jp, eligible, 2, 2, method).method, method)

        branched = scene([*eligible.statements[:2], replace(eligible.statements[2], entry=True), *eligible.statements[3:]], code=b"branch")
        self.assertFalse(offline._align(jp, branched)[1])
        split = scene([*eligible.statements[:4], text(23, 90), wait(23), entry(24, "unique-right")], code=b"split")
        _, matches, stats = offline._align(jp, split)
        self.assertFalse(matches)
        self.assertEqual(stats["more_english_text_ops"], 1)

    def test_abstain_for_second_text_of_one_wait(self):
        jp = scene([wait(0), text(1, 100), wait(1)])
        en = scene([wait(0), text(1, 99), text(1, 100), wait(1)])
        decision = offline._correspondence(jp, en, 1, 2, "anchored-structure")
        self.assertIsNone(decision.english)
        self.assertIsNone(decision.english_text)

    def test_voice_linked_record_after_opaque_call_withholds_english_text(self):
        script = [
            wait(0), entry(1, "global.farcall"),
            entry(2, "global.koe", voice_args=(13, 20)),
            entry(2, "CD_NAME", speaker=1),
            text(2, 100), wait(2),
        ]
        jp = scene(script)
        en = scene([*script[:4], text(2, 200, slot=1), wait(2)])
        candidate = offline._correspondence(jp, en, 4, 4, "anchored-structure")
        self.assertEqual(candidate.english.pc, 200)
        self.assertIsNone(candidate.method)
        self.assertIsNone(candidate.english_text)

        conflict = scene(en.statements, strings=["body", "different"])
        self.assertIsNone(offline._correspondence(jp, conflict, 4, 4, "anchored-structure").english)
        ambiguous = scene([*en.statements, entry(3, "global.koe", voice_args=(13, 20))])
        self.assertIsNone(offline._correspondence(jp, ambiguous, 4, 4, "anchored-structure").english)
        appended = scene([*en.statements[:2], text(1, 90), *en.statements[2:]])
        self.assertIsNone(offline._correspondence(jp, appended, 4, 5, "anchored-structure").english)


if __name__ == "__main__":
    unittest.main()
