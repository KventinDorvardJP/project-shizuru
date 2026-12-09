"""Synthetic checks for equal-count inference and execution resynchronization."""

import unittest

from checks import WAIT, function, marker, talk, voice
from execution_followup import Display, IndexedPage, SequenceReader, Step, equal_count, windows
from index import Pair
from scripts import Alignment, pages


SCOPE = ("talk/dat/example.dat", 2, "vm", "base")
FIRST, SECOND = (0, 3), (4, 7)


def event(generation, pc, span=FIRST, scope=SCOPE):
    return Display(scope, generation, pc, span)


class PageChecks(unittest.TestCase):
    def test_selects_one_exact_span_from_original_pair(self):
        jp = talk(b"JA", b"JB")
        en = talk(b"EA", b"EB")
        pair = Pair(jp, en, {"0": [len(jp), 0, len(en), "fixture", []]})
        view = IndexedPage(pair, 0)
        self.assertEqual(view.choose(FIRST), ("equal-count", (0, FIRST)))
        self.assertEqual(view.step.read(pair, view.choose(FIRST)[1]), "EA")
        self.assertEqual(view.choose((1, 3)), ("jp-page-boundary", None))
        self.assertEqual(view.choose(SECOND), ("equal-count", (0, SECOND)))

    def test_mismatched_counts_and_crossed_page_anchors(self):
        jp = pages(talk(voice(8, b"A"), voice(9, b"B")))
        split = pages(talk(voice(8, b"X"), voice(9, b"Y"), b"Z"))
        merge = pages(talk(voice(8, b"X") + voice(9, b"Y")))
        moved = pages(talk(b"X", voice(8, b"Y") + voice(9, b"Z")))
        crossed = pages(talk(voice(9, b"X"), voice(8, b"Y")))
        for en in (split, merge):
            self.assertEqual(equal_count(jp, en), "page-count-differs")
        for en in (moved, crossed):
            self.assertEqual(equal_count(jp, en), "page-voice-conflict")
        jp, en = (pages(talk(*lines)) for lines in ((b"ACME", b"CORP"), (b"CORP", b"ACME")))
        self.assertEqual(equal_count(jp, en), "exact-page-anchor-conflict")

    def test_same_counts_cannot_detect_unvoiced_redistribution(self):
        jp = pages(talk(b"A", b"B C"))
        en = pages(talk(b"a b", b"c"))
        self.assertEqual(equal_count(jp, en), "equal-count")


class SequenceChecks(unittest.TestCase):
    def setUp(self):
        self.run = (Step(10, 110, (FIRST, SECOND), (FIRST, SECOND), 11),
                    Step(20, 120, (FIRST, SECOND), (FIRST, SECOND), 11),
                    Step(30, 130, (FIRST,), (FIRST,), 7),
                    Step(40, 140, (FIRST,), (FIRST,), 7))
        self.reader = SequenceReader({SCOPE[:2]: {10: self.run}})

    def begin(self):
        self.assertEqual(self.reader.observe(event(1, 10))[0], "synchronized")
        self.assertEqual(self.reader.observe(event(1, 10, SECOND))[0], "in-window")

    def test_command_and_page_progression_use_different_generation_rules(self):
        self.begin()
        for gen, step, span in ((2, self.run[1], FIRST), (2, self.run[1], SECOND), (3, self.run[2], FIRST)):
            self.assertEqual(self.reader.observe(event(gen, step.pc, span)), ("sequence-inferred", step.mapping(span)))
            self.assertEqual(self.reader.observe(event(gen, step.pc, span)), ("duplicate", None))
        self.assertEqual(self.reader.observe(event(4, 40)), ("window-complete", None))

    def test_missing_pages_preparations_and_unexpected_pcs_break_the_window(self):
        for bad in (event(3, 20), event(2, 20, SECOND), event(2, 35), event(2, 30)):
            self.reader.reset()
            self.begin()
            self.assertEqual(self.reader.observe(bad), ("desynchronized", None))
            self.assertEqual(self.reader.observe(event(4, 30)), ("independent", None))
        self.reader.reset()
        self.reader.observe(event(1, 10))
        self.assertEqual(self.reader.observe(event(2, 20)), ("desynchronized", None))

    def test_resource_function_and_vm_changes_break_continuity(self):
        for scope in (("other.dat", *SCOPE[1:]), (SCOPE[0], 7, *SCOPE[2:]), (*SCOPE[:2], "other VM", "base"),
                      (*SCOPE[:3], "new base")):
            self.reader.reset()
            self.begin()
            self.assertEqual(self.reader.observe(event(2, 20, scope=scope)), ("desynchronized", None))
            self.assertEqual(self.reader.observe(event(3, 10)), ("synchronized", None))

    def test_reexecuting_the_same_pc_requires_a_fresh_preparation(self):
        self.begin()
        self.assertEqual(self.reader.observe(event(2, 10)), ("synchronized", None))
        self.assertEqual(self.reader.observe(event(1, 20)), ("stale", None))
        self.assertEqual(self.reader.observe(event(3, 20)), ("independent", None))
        self.assertEqual(self.reader.observe(event(4, 10)), ("synchronized", None))

    def test_interrupted_conversation_and_mid_window_start(self):
        self.begin()
        self.reader.reset()
        self.assertEqual(self.reader.observe(event(2, 20)), ("independent", None))
        self.assertEqual(self.reader.observe(event(3, 10, SECOND)), ("independent", None))
        self.assertEqual(self.reader.observe(event(4, 30)), ("independent", None))

    def test_shared_anchor_can_start_a_new_window(self):
        continuation = (self.run[-1], Step(50, 150, (FIRST,), (FIRST,), 7),
                        Step(60, 160, (FIRST,), (FIRST,), 7))
        self.reader = SequenceReader({SCOPE[:2]: {10: self.run, 40: continuation}})
        self.begin()
        self.reader.observe(event(2, 20))
        self.reader.observe(event(2, 20, SECOND))
        self.reader.observe(event(3, 30))
        self.assertEqual(self.reader.observe(event(4, 40)), ("synchronized", None))
        self.assertEqual(self.reader.observe(event(5, 50)), ("sequence-inferred", (150, FIRST)))


class WindowChecks(unittest.TestCase):
    def test_english_insertions_and_deletions_prevent_a_window(self):
        a, b, c = (talk(line) for line in (b"A", b"B", b"C"))
        jp = function(a, WAIT, b, WAIT, c)
        rows = self.anchors(jp, jp)
        for en in (function(a, WAIT, c), function(a, WAIT, b, WAIT, b, c),
                   function(a, WAIT, marker(1), b, WAIT, c)):
            self.assertEqual(list(windows(Alignment(jp, en), rows)), [])

    def test_branch_call_return_and_thread_opcodes_are_barriers(self):
        a, b, c = (talk(line) for line in (b"A", b"B", b"C"))
        for op in (0x01, 0x02, 0x03, 0x05, 0x06, 0x1e, 0x1f, 0x28):
            jp = function(a, (bytes([op]), ()), b, WAIT, c)
            self.assertEqual(list(windows(Alignment(jp, jp), self.anchors(jp, jp))), [])

    def test_conflicting_anchors_or_pagination_reject_the_window(self):
        a, b, c = (talk(line) for line in (b"A", b"B", b"C"))
        jp = function(a, WAIT, b, WAIT, c)
        for en in (function(a, WAIT, talk(b"B", b"new"), WAIT, c),
                   function(a, WAIT, talk(voice(8, b"B")), WAIT, c)):
            self.assertEqual(list(windows(Alignment(jp, en), self.anchors(jp, en))), [])
        rows = self.anchors(jp, jp)
        rows["100"][1] = 104
        self.assertEqual(list(windows(Alignment(jp, jp), rows)), [])

    def test_silent_drift_has_identical_japanese_execution_evidence(self):
        a, b, c, d = (talk(line) for line in (b"A", b"B", b"C", b"D"))
        jp = function(a, WAIT, b, WAIT, c, WAIT, d)
        for en in (jp, function(a, WAIT, c, WAIT, b, WAIT, d)):
            runs = list(windows(Alignment(jp, en), self.anchors(jp, en)))
            self.assertEqual(len(runs), 1)
            run = runs[0]
            reader = SequenceReader({SCOPE[:2]: {100: run}})
            reader.observe(event(1, 100, run[0].jp_spans[0]))
            self.assertEqual(reader.observe(event(2, 102, run[1].jp_spans[0])),
                             ("sequence-inferred", run[1].mapping(run[1].jp_spans[0])))
            self.assertEqual(run[1].en_pc, 102)

    @staticmethod
    def anchors(jp, en):
        answer = {}
        for j, e in ((min(jp.talks), min(en.talks)), (max(jp.talks), max(en.talks))):
            pc, raw = jp.talks[j]
            en_pc, en_raw = en.talks[e]
            answer[str(pc)] = [len(raw), en_pc, len(en_raw)]
        return answer


if __name__ == "__main__":
    unittest.main()
