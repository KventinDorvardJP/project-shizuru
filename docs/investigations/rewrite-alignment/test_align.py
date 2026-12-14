"""Synthetic script correspondence tests using the reader's Scene model."""

from collections import Counter
from dataclasses import replace
import unittest

from align import align
from shizuru.engines.siglus.rewrite.english_format import Record, Scene, Statement


BODY = Statement(0, b"body", ("global.msg_block", "CD_TEXT"), literal=True)
WAIT = Statement(0, b"wait", ("global.r",), wait=True)
PAGE = (BODY, WAIT)


def voice(number, option=0):
    return Statement(0, f"voice {number} {option}".encode(), ("global.msg_block", "global.koe"),
                     voice_args=(number, option))


def name(speaker):
    return Statement(0, b"name", ("global.msg_block", "CD_NAME"), speaker=speaker)


def command(effect, *, argument=""):
    return Statement(0, f"{effect} {argument}".encode(), (effect,))


def voiced(number, *body):
    return voice(number), name("Speaker"), *(body or (BODY,)), WAIT


def scene(slot, *lines, code=None, flow=()):
    statements = []
    for number, line in enumerate(lines, 1):
        for item in line:
            records = ()
            if "CD_TEXT" in item.effects:
                pc = 10 * (len(statements) + 1)
                # Reuse the same literal locator throughout each scene.
                records = (Record(slot, pc, 0, number, number, 0, 1),)
            statements.append(replace(item, line=number, records=records))
    return Scene(bytes((slot,)), code if code is not None else bytes((slot,)), flow, tuple(statements))


def pcs(program, line):
    return tuple(r.pc for s in program.statements if s.line == line for r in s.records)


class AlignmentTest(unittest.TestCase):
    def relations(self, jp, en):
        actual = align(jp, en)
        self.assertEqual(actual, align(jp, en))
        self.assertEqual(Counter(pc for item in actual for pc in item.jp), Counter(jp.by_pc.keys()))
        english = [pc for item in actual for pc in item.en]
        self.assertEqual(len(english), len(set(english)))
        self.assertTrue(set(english) <= en.by_pc.keys())
        for item in actual:
            self.assertEqual(item.jp, tuple(sorted(item.jp)))
            self.assertEqual(item.en, tuple(sorted(item.en)))
            self.assertEqual(bool(item.en), item.kind in {
                "one-to-one", "split", "merge", "many-to-many",
            })
        return {pc: item for item in actual for pc in item.jp}

    def test_exact_program_still_requires_matching_flow(self):
        lines = (PAGE, (command("CD_GOTO"),), (replace(BODY, entry=True), WAIT), PAGE)
        jp = scene(1, *lines, code=b"identical code", flow=((20,),))
        en = scene(2, *lines, code=jp.code, flow=jp.flow)
        actual = self.relations(jp, en)
        self.assertEqual(actual[pcs(jp, 1)[0]].method, "exact-program")
        self.assertEqual(actual[pcs(jp, 3)[0]].kind, "unsupported")
        self.assertEqual(actual[pcs(jp, 4)[0]].en, pcs(en, 4))
        changed = self.relations(jp, replace(en, flow=((40,),)))
        self.assertTrue(all(not item.en for item in changed.values()))

    def test_narration_in_interval_uses_pc_independently_of_shared_literal(self):
        before = (command("global.farcall", argument="setup"),)
        jp = scene(1, voiced(1), before, PAGE, PAGE, voiced(2))
        en = scene(2, PAGE, voiced(1), before, PAGE, PAGE, voiced(2))
        actual = self.relations(jp, en)
        self.assertEqual(actual[pcs(jp, 3)[0]].en, pcs(en, 4))
        self.assertEqual(actual[pcs(jp, 4)[0]].en, pcs(en, 5))
        self.assertEqual(actual[pcs(jp, 3)[0]].method, "ordered-interval")

    def test_local_controls_recover_unchanged_part_of_edited_interval(self):
        stage = (command("global.farcall", argument="stage"),)
        position = (command("global.farcall", argument="position"),)
        tail = (voiced(2), stage, PAGE, position, voiced(3))
        jp = scene(1, voiced(1), stage, PAGE, position, PAGE, PAGE, *tail)
        en = scene(2, voiced(1), stage, PAGE, position, PAGE, *tail)
        actual = self.relations(jp, en)
        self.assertEqual(actual[pcs(jp, 3)[0]].en, pcs(en, 3))
        self.assertEqual(actual[pcs(jp, 3)[0]].method, "local-control-interval")
        self.assertEqual(actual[pcs(jp, 5)[0]].kind, "ambiguous")
        self.assertEqual(actual[pcs(jp, 6)[0]].kind, "ambiguous")
        self.assertEqual(actual[pcs(jp, 7)[0]].en, pcs(en, 6))

    def test_narration_deletion_does_not_shift_following_voice(self):
        jp = scene(1, voiced(7), PAGE, PAGE, PAGE, voiced(8))
        en = scene(2, voiced(7), PAGE, PAGE, voiced(8))
        actual = self.relations(jp, en)
        self.assertEqual(actual[pcs(jp, 1)[0]].en, pcs(en, 1))
        for line in (2, 3, 4):
            self.assertEqual(actual[pcs(jp, line)[0]].method, "changed-interval")
        self.assertEqual(actual[pcs(jp, 5)[0]].en, pcs(en, 4))

    def test_isolated_named_group_merges_or_splits_at_one_explicit_wait(self):
        pause = command("global.pp")
        jp = scene(1, voiced(1), (name("Speaker"), BODY, pause, BODY, WAIT), voiced(2))
        en = scene(2, voiced(1), (name("Speaker"), BODY, WAIT), voiced(2))
        for a, b, kind in ((jp, en, "merge"), (en, jp, "split")):
            actual = self.relations(a, b)
            linked = actual[pcs(a, 2)[0]]
            self.assertEqual((linked.jp, linked.en), (pcs(a, 2), pcs(b, 2)))
            self.assertEqual((linked.kind, linked.method), (kind, "bounded-wait-group"))

    def test_unique_voice_links_group_even_after_another_wait_form(self):
        key_wait = command("global.koe_wait_key")
        jp = scene(1, (BODY, key_wait), voiced(5))
        en = scene(2, (BODY, key_wait), voiced(5, BODY, BODY))
        actual = self.relations(jp, en)
        self.assertEqual(actual[pcs(jp, 1)[0]].kind, "unsupported")
        linked = actual[pcs(jp, 2)[0]]
        self.assertEqual((linked.kind, linked.method), ("split", "voice-wait-group"))
        self.assertEqual(linked.en, pcs(en, 2))

    def test_identical_multi_literal_structure_stays_collective(self):
        group = (BODY, BODY, WAIT)
        jp = scene(1, voiced(1), group, voiced(2))
        en = scene(2, voiced(1), group, voiced(2))
        actual = self.relations(jp, en)
        linked = actual[pcs(jp, 2)[0]]
        self.assertEqual((linked.kind, linked.jp, linked.en), ("many-to-many", pcs(jp, 2), pcs(en, 2)))

    def test_equal_text_counts_do_not_override_different_waits(self):
        jp = scene(1, voiced(1), (BODY, WAIT, BODY, WAIT), voiced(2))
        en = scene(2, voiced(1), (BODY, BODY, WAIT), voiced(2))
        actual = self.relations(jp, en)
        self.assertTrue(all(actual[pc].kind == "unsupported" for pc in pcs(jp, 2)))

    def test_changed_ruby_and_unresolved_locators_are_unsupported(self):
        ruby = command("global.ruby")
        jp = scene(1, voiced(4, BODY, ruby, BODY), voiced(5), (replace(BODY, literal=False), WAIT))
        en = scene(2, voiced(4), voiced(5), PAGE)
        actual = self.relations(jp, en)
        self.assertTrue(all(actual[pc].kind == "unsupported" for pc in (*pcs(jp, 1), *pcs(jp, 3))))
        self.assertEqual(actual[pcs(jp, 2)[0]].en, pcs(en, 2))

    def test_moved_anchor_block_does_not_map_its_interior_or_voice_groups(self):
        jp = scene(1, voiced(1), voiced(2), PAGE, voiced(3), voiced(4), voiced(5))
        en = scene(2, voiced(1), voiced(4), voiced(2), PAGE, voiced(3), voiced(5))
        actual = self.relations(jp, en)
        for line in range(2, 6):
            self.assertEqual(actual[pcs(jp, line)[0]].method, "anchor-order-conflict")
        self.assertEqual(actual[pcs(jp, 1)[0]].en, pcs(en, 1))
        self.assertEqual(actual[pcs(jp, 6)[0]].en, pcs(en, 6))

    def test_branch_or_entry_in_either_edition_breaks_interval(self):
        jp = scene(1, voiced(1), PAGE, voiced(2))
        for boundary in (command("CD_GOTO_FALSE"), replace(WAIT, entry=True)):
            en = scene(2, voiced(1), (BODY, boundary), voiced(2))
            actual = self.relations(jp, en)
            self.assertEqual(actual[pcs(jp, 2)[0]].method, "flow-boundary")

    def test_repeated_voice_and_plain_ordinal_do_not_supply_anchors(self):
        jp = scene(1, voiced(1), PAGE, voiced(1))
        en = scene(2, voiced(1), PAGE, voiced(1))
        self.assertTrue(all(item.kind == "ambiguous" for item in self.relations(jp, en).values()))

    def test_voice_operand_and_speaker_conflicts_remain_unresolved(self):
        jp = scene(1, voiced(1), voiced(2))
        en = scene(2, (voice(1, 7), name("Speaker"), *PAGE), (voice(2), name("Other"), *PAGE))
        self.assertTrue(all(item.kind == "ambiguous" for item in self.relations(jp, en).values()))

    def test_no_text_in_bracket_can_mark_unmatched(self):
        jp = scene(1, voiced(1), PAGE, voiced(2))
        en = scene(2, voiced(1), voiced(2))
        actual = self.relations(jp, en)
        self.assertEqual(actual[pcs(jp, 2)[0]].kind, "unmatched")


if __name__ == "__main__":
    unittest.main()
