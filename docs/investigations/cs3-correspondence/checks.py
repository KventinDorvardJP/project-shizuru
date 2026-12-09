"""Synthetic correspondence and index checks. No installed game is required."""

from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import json
import struct
import unittest

from alignment import Comparison, SELECTOR_IF, binary_layout, page_match, shared_blocks, without_menu_label
from index import DECODER, VERSION, Index
from scripts import Function, Unsupported, digest, pages


HEADER = b"\x22\x01\x00"
RETURN = (b"\x01", ())
WAIT = (b"\x26", ())


def talk(*parts):
    return HEADER + b"\x03".join(p + b"\x02" for p in parts) + b"\0"


def voice(key, line):
    return b"\x11" + struct.pack("<I", key) + line


def marker(value):
    return (b"\x16" + struct.pack("<H", value), ())


def function(*operands):
    block, talks = [], {}
    for i, item in enumerate(operands):
        if isinstance(item, bytes):
            talks[0, i] = (100 + i, item)
            item = (item[:3], ())
        block.append(item)
    return Function([block + [RETURN]], [(RETURN, None)], talks)


class AlignmentChecks(unittest.TestCase):
    def test_repeated_headers_need_real_surrounding_bytecode(self):
        a, b = talk(b"A"), talk(b"B")
        jp, en = function(a, WAIT, b, WAIT), function(b, WAIT, a, WAIT)
        result = Comparison(jp, en)
        self.assertEqual(result.counterpart((0, 0)), (None, "indistinguishable-command"))
        self.assertEqual(result.positional((0, 0)), (100, b))

    def test_context_is_a_structural_inference_even_when_strings_are_swapped(self):
        a, b = talk(b"A"), talk(b"B")
        jp = function(marker(17), a, marker(21), b, marker(19))
        for en in (function(marker(17), a, marker(21), b, marker(19)),
                   function(marker(17), b, marker(21), a, marker(19))):
            self.assertEqual(Comparison(jp, en).counterpart((0, 1)), (en.talks[0, 1], "local-context"))

    def test_reordered_voice_anchors_block_new_context_matches(self):
        a, b = talk(voice(1, b"A")), talk(voice(2, b"B"))
        jp = function(marker(17), a, marker(21), b, marker(19))
        en = function(marker(17), b, marker(21), a, marker(19))
        comparison = Comparison(jp, en)
        self.assertEqual(comparison.counterpart((0, 1)), (None, "voice-sequence-conflict"))
        self.assertEqual(comparison.evidence["blocks_with_conflicting_anchors"], 1)
        self.assertEqual(comparison.evidence["heldout_voice_disagrees"], 2)

    def test_insertion_and_deletion_preserve_unique_two_sided_context(self):
        a, b, translated = talk(b"A"), talk(b"B"), talk(b"English A")
        jp = function(marker(12), marker(17), a, marker(21), marker(19), b)
        en = function(marker(89), marker(12), marker(17), translated, marker(21), marker(19))
        forward, reverse = Comparison(jp, en), Comparison(en, jp)
        self.assertEqual(forward.counterpart((0, 2)), ((103, translated), "edited-block-context"))
        self.assertEqual(reverse.counterpart((0, 3)), ((102, a), "edited-block-context"))
        self.assertEqual(forward.counterpart((0, 5)), (None, "target-block-differs"))

    def test_shared_branch_compares_predicates_and_paths(self):
        def branch(predicate, target):
            return (b"\x05" + bytes([predicate]) + struct.pack("<I", target), (2,))

        left, right = branch(2, 1), branch(2, 2)
        payload = [marker(3), (HEADER, ()), RETURN]
        jp = Function([[left], payload], [(left, 1), (RETURN, None)], {})
        en = Function([[right], [marker(9), RETURN], payload], [(right, 2), (RETURN, None), (RETURN, None)], {})
        self.assertEqual(shared_blocks(jp, en).get(1), 2)
        changed = branch(3, 2)
        en.blocks[0] = [changed]
        en.graph[0] = (changed, 2)
        self.assertEqual(shared_blocks(jp, en), {})

    def test_menu_normalization_preserves_nontext_operands(self):
        a = (b"\x29\x01\x07japanese\0\x11\x00\x00\x00", ())
        b = (b"\x29\x01\x07english\0\x11\x00\x00\x00", ())
        c = (b"\x29\x01\x07english\0\x12\x00\x00\x00", ())
        self.assertEqual(without_menu_label(a), without_menu_label(b))
        self.assertNotEqual(without_menu_label(a), without_menu_label(c))
        self.assertEqual(Comparison(function(a, talk(b"A")), function(b, talk(b"B"))).counterpart((0, 1))[1],
                         "normalized-menu-block")

    def test_exact_selector_diamond_allows_a_shifted_command(self):
        def select(first, second=7):
            return (b"\x23\x05" + struct.pack("<4HB", first, second, 0, 0, 0), ())

        branch = (SELECTOR_IF[0][:-4] + struct.pack("<I", 2), SELECTOR_IF[1])
        jump = (b"\x03" + struct.pack("<I", 3), (1,))
        jp = function(select(5), talk(b"JP"))
        entry = (320, talk(b"EN"))
        en = Function([[branch], [select(3), jump], [select(4)], [(HEADER, ()), RETURN]],
                      [(branch, 1), (jump, None), (None, 3), (RETURN, None)], {(3, 0): entry})
        self.assertEqual(Comparison(jp, en).counterpart((0, 1)), (entry, "projected-selector-graph"))
        en.blocks[2][0] = select(4, second=8)
        self.assertEqual(Comparison(jp, en).counterpart((0, 1)), (None, "control-flow-differs"))


class PageChecks(unittest.TestCase):
    def test_authored_wrap_does_not_change_single_page(self):
        self.assertEqual(page_match(pages(talk(b"A\x01B")), pages(talk(b"a b")), 0), (0, "single"))

    def test_redistribution_equal_counts_and_split_merge_withhold_pages(self):
        jp = pages(talk(b"A", b"B C"))
        for en in (pages(talk(b"A B", b"C")), pages(talk(b"A B C")), pages(talk(b"A", b"B", b"C"))):
            self.assertEqual(page_match(jp, en, 0), (None, "record-only"))

    def test_voice_metadata_does_not_certify_the_text_boundary(self):
        jp = pages(talk(voice(4, b"A"), voice(5, b"B C")))
        reordered = pages(talk(voice(5, b"a"), voice(4, b"b c")))
        redistributed = pages(talk(voice(4, b"A B"), voice(5, b"C")))
        self.assertEqual(page_match(jp, reordered, 0), (None, "record-only"))
        self.assertEqual(page_match(jp, redistributed, 0), (0, "anchored"))

    def test_walker_skips_control_arguments_and_keeps_unknown_out_of_lookup(self):
        raw = talk(b"A\x12\x02\x03\x00\x00B")
        self.assertEqual(binary_layout(raw), ((8,), {0x12}))
        with self.assertRaises(Unsupported):
            pages(raw)


class IndexChecks(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.jp = self.root / "talk/dat/sample.dat"
        self.en = self.root / "talk/dat_en/sample.dat"
        for path in (self.jp, self.en):
            path.parent.mkdir(parents=True)
        self.jp_raw, self.en_raw = talk(b"uno", b"dos"), talk(b"one", b"future content")
        self.jp.write_bytes(self.jp_raw)
        self.en.write_bytes(self.en_raw)
        self.path = self.root / "index.json.gz"
        self.rel = "talk/dat/sample.dat"
        self.jp_sha = digest(self.jp_raw)
        self.payload = {"version": VERSION, "decoder": DECODER, "image": "test-image", "resources": {
            self.rel: [self.jp_sha, digest(self.en_raw), {"0": [len(self.jp_raw), 0, len(self.en_raw),
                "fixture", [[0, 4, 0, 4, "fixture"]]]}]}}

    def open(self, image="test-image"):
        with gzip.open(self.path, "wt", encoding="utf8") as stream:
            json.dump(self.payload, stream)
        return Index(self.path, self.root, image)

    def test_only_one_mapped_span_can_resolve(self):
        pair = self.open().verify_pair(self.rel, self.jp_sha)
        self.assertEqual(pair.page(0, 0, 4), ("one", "fixture", "fixture"))
        for pc, start, end in ((0, 5, 9), (0, 1, 4), (0, 0, 3), (1, 0, 4)):
            with self.assertRaises(Unsupported):
                pair.page(pc, start, end)

    def test_mismatched_build_version_runtime_and_both_disk_files(self):
        with self.assertRaisesRegex(Unsupported, "executable-fingerprint"):
            self.open("other-image")
        index = self.open()
        with self.assertRaisesRegex(Unsupported, "runtime-resource-fingerprint"):
            index.verify_pair(self.rel, "other-resource")
        for path, raw in [(self.jp, self.jp_raw), (self.en, self.en_raw)]:
            path.write_bytes(raw + b"\xff")
            with self.assertRaisesRegex(Unsupported, "installed-resource-fingerprint"):
                index.verify_pair(self.rel, self.jp_sha)
            path.write_bytes(raw)
        self.en.unlink()
        with self.assertRaisesRegex(Unsupported, "installed-resource-unavailable"):
            index.verify_pair(self.rel, self.jp_sha)
        self.payload["version"] += 1
        with self.assertRaisesRegex(Unsupported, "index-version"):
            self.open()
        self.payload["version"] = VERSION
        self.payload["decoder"] = "other-decoder"
        with self.assertRaisesRegex(Unsupported, "index-version"):
            self.open()

    def test_rejects_wrong_span_even_with_matching_file_digests(self):
        self.payload["resources"][self.rel][2]["0"][4][0][3] = 5
        with self.assertRaisesRegex(Unsupported, "en-page-span"):
            self.open().verify_pair(self.rel, self.jp_sha).page(0, 0, 4)


if __name__ == "__main__":
    unittest.main()
