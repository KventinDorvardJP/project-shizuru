import json
import unittest

from lookup import Lookup, score, validate


def transcription(*rows):
    return {"lines": [{"text": text, "after": after} for text, after in rows]}


class ValidationTests(unittest.TestCase):
    def test_preserves_original_data_and_unicode(self):
        original = "\u3000は\u3099 \U0001f469\u200d\U0001f680！ "
        data = transcription((original, "end"))
        self.assertIs(validate(data), data)
        self.assertEqual(Lookup(data).paragraphs, (original,))

    def test_rejects_invalid_fields_and_types(self):
        for data in (
            None,
            [],
            {},
            {"lines": [], "extra": 1},
            {"lines": []},
            {"lines": ()},
            {"lines": [None]},
            {"lines": [{"text": "行"}]},
            {"lines": [{"text": "行", "after": "end", "extra": 1}]},
            transcription((False, "end")),
            transcription(("行", [])),
            transcription(("行", "soft")),
            transcription(("行", "end"), ("次", "end")),
            transcription(("行", "unknown"), ("次", "end")),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                validate(data)

    def test_rejects_invisible_and_multiline_rows(self):
        for text in ("", " \u3000", "\u200d", "甲\r乙", "甲\n乙", "甲\x85乙", "甲\u2028乙",
                     "甲\u2029乙", "甲\t乙", "甲\x00乙", "甲\ud800乙"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                validate(transcription((text, "end")))


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.data = transcription(
            ("青い望", "soft"), ("遠", "soft"), ("鏡🔭", "break"),
            ("次の行", "uncertain"), ("最後", "end"),
        )
        self.lookup = Lookup(self.data)

    def test_suffix_crosses_soft_rows_only(self):
        self.assertEqual(self.lookup.paragraphs, ("青い望遠鏡🔭", "次の行", "最後"))
        self.assertEqual(self.lookup.suffix(0, 2), "望遠鏡🔭")
        self.assertEqual(self.lookup.suffix(1, 0), "遠鏡🔭")
        self.assertEqual(self.lookup.suffix(2, 1), "🔭")
        self.assertEqual(self.lookup.suffix(3, 0), "次の行")

    def test_all_positions_round_trip_and_point_to_the_same_code_point(self):
        for row, line in enumerate(self.data["lines"]):
            for column, char in enumerate(line["text"]):
                paragraph, offset = self.lookup.offset(row, column)
                self.assertEqual(self.lookup.position(paragraph, offset), (row, column))
                self.assertEqual(self.lookup.paragraphs[paragraph][offset], char)
        self.assertEqual(self.lookup.offset(2, 1), (0, 5))
        self.assertEqual(self.lookup.offset(3, 0), (1, 0))

    def test_invalid_positions_are_never_wrapped_or_clamped(self):
        for method in (self.lookup.offset, self.lookup.position, self.lookup.suffix):
            for pair in ((-1, 0), (10, 0), (0, -1), (0, 99), (True, 0), (0, 1.0)):
                with self.subTest(method=method.__name__, pair=pair), self.assertRaises(IndexError):
                    method(*pair)
        with self.assertRaises(IndexError):
            self.lookup.offset(0, 3)
        with self.assertRaises(IndexError):
            self.lookup.position(0, 6)

    def test_input_mutation_does_not_change_lookup_snapshot(self):
        self.data["lines"][0]["text"] = "置換"
        self.assertEqual(self.lookup.suffix(0, 2), "望遠鏡🔭")
        self.assertEqual(self.lookup.position(0, 2), (0, 2))


class ScoreTests(unittest.TestCase):
    def test_counts_joins_only_when_both_labels_are_known(self):
        expected = transcription(("ab", "soft"), ("cd", "break"), ("e", "uncertain"), ("fg", "end"))
        actual = transcription(("ab", "break"), ("cd", "soft"), ("e", "soft"), ("fg", "end"))
        result = score(expected, actual)
        self.assertEqual(result["raw"], self.edits(10, 10))
        self.assertEqual(result["content"], self.edits(7, 7))
        self.assertEqual(result["reconstructed"], self.edits(9, 8, deletions=2, insertions=1))
        self.assertEqual(result["rows"], {"reference": 4, "observed": 4, "exact_at_index": 4})
        self.assertEqual(result["joins"], {
            "compared": 2, "erroneous": 1, "missed": 1, "aligned_uncertain": 1,
            "reference_uncertain": 1, "observed_uncertain": 0,
            "reference_unaligned": 0, "observed_unaligned": 0,
        })
        reverse = score(actual, expected)["joins"]
        self.assertEqual(reverse["aligned_uncertain"], 1)
        self.assertEqual(reverse["observed_uncertain"], 1)

    def test_separates_reflow_from_content_edits(self):
        expected = transcription(("rain", "soft"), ("bow", "end"))
        actual = transcription(("rainbow", "end"))
        result = score(expected, actual)
        self.assertEqual(result["raw"], self.edits(8, 7, deletions=1))
        self.assertEqual(result["reconstructed"], self.edits(7, 7))
        self.assertEqual(result["content"], self.edits(7, 7))
        self.assertEqual(result["joins"]["reference_unaligned"], 1)
        self.assertEqual(result["joins"]["compared"], 0)

    def test_counts_unicode_edits_and_returns_counts_only(self):
        expected = transcription(("ABCD〜EFG🔭", "end"))
        actual = transcription(("AXCD〜EG🔭！", "end"))
        result = score(expected, actual)
        for area in ("raw", "content", "reconstructed"):
            self.assertEqual(result[area], self.edits(9, 9, substitutions=1, deletions=1, insertions=1))
        payload = json.dumps(result, ensure_ascii=False)
        self.assertEqual(json.loads(payload), result)
        self.assertNotIn("🔭", payload)
        self.assertNotIn("AXCD", payload)

    def test_retains_whitespace_and_uses_the_prior_edit_tie_order(self):
        expected = transcription((" ab", "end"))
        actual = transcription((" ba", "end"))
        self.assertEqual(score(expected, actual)["content"], self.edits(3, 3, substitutions=2))
        actual = transcription(("ab", "end"))
        self.assertEqual(score(expected, actual)["content"], self.edits(3, 2, deletions=1))

    def test_compares_shifted_boundary_without_equating_rows_across_a_deletion(self):
        expected = transcription(("a", "break"), ("b", "soft"), ("c", "soft"), ("d", "end"))
        actual = transcription(("a", "soft"), ("c", "break"), ("d", "end"))
        result = score(expected, actual)
        self.assertEqual(result["rows"], {"reference": 4, "observed": 3, "exact_at_index": 1})
        self.assertEqual(result["joins"], {
            "compared": 1, "erroneous": 0, "missed": 1, "aligned_uncertain": 0,
            "reference_uncertain": 0, "observed_uncertain": 0,
            "reference_unaligned": 2, "observed_unaligned": 1,
        })

    def test_abstains_at_ambiguous_repeated_or_changed_rows(self):
        expected = transcription(("a", "soft"), ("a", "break"), ("b", "soft"), ("c", "end"))
        actual = transcription(("a", "soft"), ("b", "soft"), ("c", "end"))
        joins = score(expected, actual)["joins"]
        self.assertEqual(joins["compared"], 1)
        self.assertEqual(joins["erroneous"], 0)
        self.assertEqual(joins["reference_unaligned"], 2)

        expected = transcription(("a", "break"), ("b", "end"))
        actual = transcription(("A", "soft"), ("b", "end"))
        joins = score(expected, actual)["joins"]
        self.assertEqual(joins["compared"], 0)
        self.assertEqual(joins["erroneous"], 0)
        self.assertEqual(joins["reference_unaligned"], 1)

    @staticmethod
    def edits(reference_length, observed_length, substitutions=0, deletions=0, insertions=0):
        return dict(reference_length=reference_length, observed_length=observed_length,
                    substitutions=substitutions, deletions=deletions, insertions=insertions)
