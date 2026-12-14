"""Measurement controls. Synthetic IDs specify the authored order independently."""

from collections import Counter
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from align import align
from study import EVALUATION, baseline, compare, english
from tests.test_rewrite_english import scene


class StudyTest(unittest.TestCase):
    def setUp(self):
        common = SimpleNamespace(scene_string_xor_key=lambda sid: sid)
        self.enterContext(patch.dict(sys.modules, {"siglus_ssu.common": common}))
        jp = SimpleNamespace(names=("paired",), prefix_sha256="a" * 64)
        en = SimpleNamespace(slots={"paired": 4})
        self.reader = english._Reader(jp, en, {}, EVALUATION)

    def test_oversize_span_is_record_evidence_only(self):
        left, right = scene(0, ["x" * 129]), scene(4, ["one"])
        counts, stats = Counter(), Counter()
        old, anchors = baseline(self.reader, 0, left, right, counts)
        compare(self.reader, left, right, align(left, right), old, anchors, stats)
        self.assertEqual(counts, {"invalid-identity": 1})
        self.assertEqual(stats["new/one-to-one"], 1)
        self.assertEqual(stats["new-invalid-identity"], 1)
        self.assertEqual(stats["new-single-literal-context/unnamed"], 0)

    def test_concealed_swap_can_fool_both_methods(self):
        # Known construction: source records A,B were moved to B,A, leaving
        # identical instruction patterns. No semantic comparison is involved.
        left, right = scene(0, ["source A", "source B"]), scene(4, ["copy B", "copy A"])
        truth = {9: 23, 23: 9}
        old, _ = baseline(self.reader, 0, left, right, Counter())
        proposed = {g.jp[0]: g.en[0] for g in align(left, right)}
        self.assertEqual(proposed, {pc: target for pc, (target, _) in old.items()})
        self.assertEqual(sum(proposed[pc] != peer for pc, peer in truth.items()), 2)
