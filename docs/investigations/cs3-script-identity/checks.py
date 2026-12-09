"""Synthetic regression checks for byte addressing, ambiguous commands and pagination."""

from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from scripts import Alignment, Script, Unsupported, correspondence, pages


def talk(*parts, speaker=1):
    return b"\x22" + struct.pack("<H", speaker) + b"\x03".join(p + b"\x02" for p in parts) + b"\0"


def voiced(key, text):
    return b"\x11" + struct.pack("<I", key) + text


def read_function(code):
    # One named code function begins at file offset 42.
    header = struct.pack("<8I", 32, 32, 34, 4, 38, 1, 42, 0xabcdef00)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "sample.dat"
        path.write_bytes(header + b"S\0" + struct.pack("<IH", 42, 40) + b"F\0" + code)
        return Script(path).function(0)


class Checks(unittest.TestCase):
    def test_relocated_branch_targets(self):
        def branch(text):
            cmd = talk(text)
            return read_function(cmd + b"\x03" + struct.pack("<I", 42 + len(cmd) + 5) + b"\x01")
        jp, en = branch(b"a"), branch(b"much longer")
        self.assertEqual(Alignment(jp, en).counterpart((0, 0))[1], "whole-function")
        with self.assertRaises(Unsupported):
            read_function(b"\x03" + struct.pack("<I", 1))

    def test_different_target_block(self):
        jp = read_function(talk(b"a") + b"\x01")
        en = read_function(talk(b"b", speaker=2) + b"\x01")
        self.assertEqual(Alignment(jp, en).counterpart((0, 0))[0], None)

    def test_identical_slots_with_and_without_voice(self):
        for key2, should_match in [(0, False), (17, False), (18, True)]:
            first = voiced(17, b"repeated") if key2 else b"repeated"
            second = voiced(key2, b"repeated") if key2 else b"repeated"
            func = read_function(talk(first) + talk(second) + b"\x01")
            target, _ = Alignment(func, func).counterpart((0, 0))
            self.assertEqual(target is not None, should_match)

    def test_missing_reordered_or_conflicting_voice(self):
        jp = read_function(talk(voiced(4, b"a")) + b"\x01")
        for text in [b"b", voiced(5, b"b")]:
            en = read_function(talk(text) + b"\x01")
            self.assertEqual(Alignment(jp, en).counterpart((0, 0))[1], "voice-sequence-conflict")
        a = pages(talk(voiced(4, b"a"), voiced(5, b"b")))
        b = pages(talk(voiced(5, b"c"), voiced(4, b"d")))
        self.assertEqual(correspondence(a, b, 0), (None, "record-only"))
        self.assertEqual(correspondence(a, a, 1), (1, "anchored"))

    def test_split_merge_equal_counts_and_unknown_controls(self):
        one, two = pages(talk(b"single")), pages(talk(b"first", b"second"))
        for left, right in [(one, two), (two, one), (two, two)]:
            self.assertEqual(correspondence(left, right, 0), (None, "record-only"))
        self.assertEqual(correspondence(one, one, 0), (0, "single"))
        with self.assertRaises(Unsupported):
            pages(talk(b"\x12unknown"))


if __name__ == "__main__":
    unittest.main()
