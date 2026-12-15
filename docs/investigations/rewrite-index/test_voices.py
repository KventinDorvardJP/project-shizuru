"""Synthetic qualification controls using the existing Rewrite+ binary fixture."""

from dataclasses import replace
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_rewrite_english import event, scene
from voices import active_lines, authored_voice, bracket, complete_voice_line, voice_stream


def voiced_scene(slot, texts, shift=0):
    original = scene(slot, texts, shift=shift)
    statements = []
    for statement in original.statements:
        if statement.line in (4, 5) and statement.literal:
            voice = 100 + statement.line
            statements.extend((
                event(statement.line, "global.koe", voice_args=(voice, 2)),
                event(statement.line, "CD_NAME", speaker="話者"),
            ))
        statements.append(statement)
    return replace(original, statements=tuple(statements))


class VoicesTest(unittest.TestCase):
    def setUp(self):
        self.left = voiced_scene(0, ["First", "A", "B", "Last"])
        self.right = voiced_scene(4, ["Start", "Localized A", "Localized B", "End"], shift=8)
        self.i = self.left.by_pc[23]
        self.j = self.right.by_pc[31]
        self.refs = [(self.left.by_pc[p], self.right.by_pc[p + 8], "anchored-structure") for p in (9, 51)]

    def decision(self, right=None, refs=None):
        return bracket(self.left, right or self.right, self.i, self.j,
                       self.refs if refs is None else refs)[0]

    def test_ordered_bracket_ignores_only_physical_line_gaps(self):
        shifted = replace(self.right, statements=tuple(replace(s, line=s.line * 3) for s in self.right.statements))
        self.assertEqual(self.decision(shifted), "admitted")
        regrouped = list(shifted.statements)
        regrouped[self.j + 1] = replace(regrouped[self.j + 1], line=regrouped[self.j].line + 1)
        self.assertEqual(self.decision(replace(shifted, statements=tuple(regrouped))), "bracket-structure")

    def test_flow_and_control_changes_in_the_bracket(self):
        for change, reason in (({"entry": True}, "bracket-flow"), ({"effects": ("CD_GOTO",)}, "bracket-flow"),
                               ({"shape": b"changed operand"}, "bracket-structure"),
                               ({"voice_args": (105, 3)}, "bracket-structure")):
            with self.subTest(change=change):
                statements = list(self.right.statements)
                statements[self.j + 2] = replace(statements[self.j + 2], **change)
                self.assertEqual(self.decision(replace(self.right, statements=tuple(statements))), reason)
        statements = self.right.statements[:self.j + 2] + (event(4, "extra"),) + self.right.statements[self.j + 2:]
        altered = replace(self.right, statements=statements)
        refs = [(self.refs[0][0], altered.by_pc[17], "unique-voice"),
                (self.refs[1][0], altered.by_pc[59], "unique-voice")]
        self.assertEqual(self.decision(altered, refs), "bracket-rank")

    def test_unverified_flanks_reuse_and_crossing_reject(self):
        first, last = self.refs
        self.assertEqual(self.decision(refs=[first, (*last[:2], "record-only")]), "no-strict-bracket")
        self.assertEqual(self.decision(refs=[first, (self.i + 1, self.j, "record-only"), last]), "reference-conflict")
        self.assertEqual(self.decision(refs=[(first[0], last[1], first[2]), last]), "reference-conflict")

    def test_direct_voice_span_requires_both_waits_and_no_helper(self):
        body = self.left.statements[self.i].records[0]
        self.assertIsNotNone(complete_voice_line(self.left, self.i, body))
        for location, mutation in ((self.i - 3, {"wait": False}), (self.i - 2, {"entry": True}),
                                   (self.i - 1, {"speaker": None}), (self.i + 1, {"wait": False})):
            with self.subTest(mutation=mutation):
                statements = list(self.left.statements)
                statements[location] = replace(statements[location], **mutation)
                self.assertIsNone(complete_voice_line(replace(self.left, statements=tuple(statements)), self.i, body))
        extra = event(9, "global.koe")
        self.assertIsNone(voice_stream(replace(self.left, statements=(*self.left.statements, extra))))

    def test_source_ignores_decoys_and_checks_voice_speaker_and_literal(self):
        context = SimpleNamespace(voice_args=(104, 2), speaker="話者", text='Visible // "quoted" \\ end')
        source = 'KOE(104,2)【話者】"Visible // \\"quoted\\" \\\\ end"R'
        program = f"/*\n{source}\n*/\n//{source}\n{source} // trailing comment\n"
        lines = active_lines(program.encode("utf-8-sig"))
        self.assertFalse(authored_voice(lines, 2, context))
        self.assertFalse(authored_voice(lines, 4, context))
        self.assertTrue(authored_voice(lines, 5, context))
        for original, changed in (("104,2", "104,3"), ("話者", "別人"), (" end", " different"), ('"R', '"P')):
            with self.subTest(changed=changed):
                other = active_lines(source.replace(original, changed).encode("utf-8-sig"))
                self.assertFalse(authored_voice(other, 1, context))

    def test_concealed_voiced_swap_retains_the_known_limit(self):
        common = SimpleNamespace(scene_string_xor_key=lambda sid: sid)
        with patch.dict(sys.modules, {"siglus_ssu.common": common}):
            swapped = voiced_scene(4, ["Start", "Localized B", "Localized A", "End"], shift=8)
            self.assertEqual(voice_stream(self.left), voice_stream(swapped))
            self.assertEqual(self.decision(swapped), "admitted")
            record, = swapped.statements[self.j].records
            actual = swapped.literal(record)
            self.assertEqual(actual, "Localized B")
            context = SimpleNamespace(voice_args=(104, 2), speaker="話者", text=actual)
            lines = active_lines(f'\n\n\nKOE(104,2)【話者】"{actual}"R'.encode("utf-8-sig"))
            self.assertTrue(authored_voice(lines, record.line, context))


if __name__ == "__main__":
    unittest.main()
