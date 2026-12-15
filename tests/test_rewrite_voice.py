"""Synthetic compiled scenes for bounded Rewrite+ voiced evaluation."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path
from struct import pack_into
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from shizuru.engines.siglus.rewrite import english, english_index, english_provider
from shizuru.engines.siglus.rewrite.english_voice import additions
from tests.test_rewrite_english import HELPER, NAME, VOICE, event, identity, scene, wait
from tests.test_rewrite_provider import package


def voiced_scene(slot, text, *, shift=0, gap=0):
    """The source gap changes after the voiced page. The two flanks still align."""
    original = scene(slot, ["a", text, "b"], shift=shift)
    start, prior, first, advance, body, end, last, _, _ = original.statements
    # Move the last authored line in both the compiled read flags and the trace.
    data = bytearray(original.data)
    pack_into("<I", data, len(data) - 4, 8 + gap)
    last = replace(last, line=8 + gap, records=(replace(last.records[0], line=8 + gap),))
    return replace(original, data=bytes(data), statements=(
        start, prior, first, advance,
        replace(VOICE, line=4), replace(NAME, line=4), body, end,
        replace(HELPER, line=6 + gap), wait(7 + gap), last, wait(8 + gap), event(9 + gap, "end"),
    ))


def edit(source, i, **fields):
    statements = list(source.statements)
    statements[i] = replace(statements[i], **fields)
    return replace(source, statements=tuple(statements))


def insert(source, i, *extra):
    return replace(source, statements=source.statements[:i] + extra + source.statements[i:])


class VoiceTests(unittest.TestCase):
    def setUp(self):
        common = SimpleNamespace(scene_string_xor_key=lambda sid: sid)
        self.enterContext(patch.dict(sys.modules, {"siglus_ssu.common": common}))
        self.jp = voiced_scene(0, "声")
        self.en = voiced_scene(4, "Quite different.", shift=4, gap=2)
        self.strict = {9: 13, 37: 41}

    def propose(self, jp, en, strict=None):
        if strict is None:
            strict = self.strict
        matches = {jp.by_pc[pc]: en.by_pc[target] for pc, target in strict.items()}
        return additions(jp, en, matches, strict)

    def test_actual_reference_flanks_allow_spacing_and_a_matching_helper_outside_the_page(self):
        alignment = english._align(self.jp, self.en)
        self.assertEqual(alignment[1], {2: 2, 10: 10})
        jp = SimpleNamespace(names=("pair",), prefix_sha256="a" * 64)
        en = SimpleNamespace(slots={"pair": 4})
        for policy in ("strict", "record-candidate"):
            reference = english._Reader(jp, en, {}, policy)
            reference.cached = 0, self.jp, self.en, alignment
            for pc, body in ((9, "a"), (23, "声"), (37, "b")):
                result = reference(identity(self.jp, pc, body))
                if pc == 23:
                    self.assertEqual(result, english._unavailable("no-matching-structure"))
                else:
                    self.assertEqual(result["source"]["english"]["pc"], self.strict[pc])
        found = additions(self.jp, self.en, alignment[1], self.strict)
        self.assertEqual(found, {23: self.en.statements[6].records[0]})
        self.assertEqual(self.en.literal(found[23]), "Quite different.")

    def test_only_indexed_evaluation_adds_the_single_original_literal(self):
        jp = package({0: self.jp}, names=("pair",), prefix_sha256="a" * 64)
        en = package({4: self.en}, slots={"pair": 4})

        def reader(image, policy):
            return english._Reader(jp, en, {}, policy)

        with TemporaryDirectory() as tmp, patch.object(english, "open_official_english", reader):
            root = Path(tmp)
            image, index = root / english.IMAGE_NAME, root / "local.sqlite"
            english_index.build(image, index)

            def resolve(policy, path):
                with closing(english_provider.open_provider(
                        image, policy, index_path=path, corrections_path=root / "reviews.json")) as lookup:
                    return lookup(identity(self.jp, 23, "声"))

            for policy, path, backend in (("strict", index, "sqlite"),
                                          ("record-candidate", root / "missing.sqlite", "fallback")):
                result = resolve(policy, path)
                self.assertEqual((result["backend"], result["reason"]), (backend, "no-matching-structure"))
            result = resolve("record-candidate", index)
            self.assertEqual((result["backend"], result["method"], result["text"]),
                             ("sqlite", "voiced-candidate", "Quite different."))
            self.assertEqual(result["source"]["english"]["pc"], 27)
            self.assertEqual(result["source"]["script_boundary"], "single-literal")
            self.assertFalse(result["source"]["runtime_page_verified"])

    def test_missing_flanks_and_structurally_claimed_records_are_withheld(self):
        for strict in ({}, {9: 13}, {37: 41}, {9: 41, 37: 13}):
            self.assertFalse(self.propose(self.jp, self.en, strict))
        for claim in ({6: 2}, {2: 6}, {6: 6}):
            self.assertFalse(additions(self.jp, self.en, {2: 2, 10: 10, **claim}, self.strict))

    def test_distant_strict_claim_crosses_an_otherwise_matching_interval(self):
        def extra(source):
            body = source.statements[2]
            return replace(body, records=(replace(body.records[0], pc=99),))

        jp = insert(self.jp, 0, extra(self.jp))
        en = insert(self.en, 12, extra(self.en))
        self.assertTrue(self.propose(jp, en))
        self.assertFalse(self.propose(jp, en, {**self.strict, 99: 99}))

    def test_order_and_every_argument_are_checked_in_the_complete_scene(self):
        a = replace(VOICE, voice_args=(22, 1))
        b = replace(VOICE, voice_args=(23, 1))
        repeated = replace(VOICE, voice_args=(13, 99))
        unknown = event(15, "global.koe")
        for jp, en in (
            ((a, b), (b, a)), ((a,), ()), ((repeated,), (repeated,)), ((unknown,), (unknown,)),
            ((a,), (replace(a, voice_args=(22, 2)),)),
        ):
            self.assertFalse(self.propose(insert(self.jp, 12, *jp), insert(self.en, 12, *en)))
        self.assertFalse(self.propose(self.jp, edit(self.en, 4, voice_args=(13, 99))))
        self.assertFalse(self.propose(self.jp, edit(self.en, 5, speaker="other")))

    def test_matching_but_unsupported_pages_still_fail(self):
        for change in (
            lambda s: insert(s, 4, HELPER),
            lambda s: edit(s, 4, line=3),
            lambda s: edit(s, 4, voice_args=(13,)),
            lambda s: edit(s, 5, speaker=""),
            lambda s: edit(s, 6, literal=False),
            lambda s: edit(s, 7, wait=False),
            lambda s: insert(s, 7, s.statements[6]),
            lambda s: insert(s, 8, event(4, "global.pp")),
        ):
            self.assertFalse(self.propose(change(self.jp), change(self.en)))
        self.assertFalse(self.propose(self.jp, voiced_scene(4, "bad\ncontrol", shift=4, gap=2)))

    def test_full_interval_includes_flow_grouping_and_the_later_strict_wait(self):
        for i, fields in ((2, {"entry": True}), (8, {"effects": ("CD_GOTO",)}), (11, {"entry": True})):
            self.assertFalse(self.propose(edit(self.jp, i, **fields), edit(self.en, i, **fields)))
        for changed in (edit(self.en, 8, shape=b"different helper args"), edit(self.en, 8, line=9),
                        edit(self.en, 11, wait=False), insert(self.en, 8, event(7, "inserted"))):
            self.assertFalse(self.propose(self.jp, changed))
