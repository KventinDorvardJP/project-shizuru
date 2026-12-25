"""Synthetic tests for the installed VM preview reader. No game files required."""

from base64 import b64decode
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

from shizuru.engines.phyre.sen3 import sen3_localization, sen3_vm_assets as vm


def digest(data):
    return sha256(data).hexdigest()


def table(keys=(*range(44), 99)):
    def record(key):
        fields = [str(key), "a", "b", "c", "　南\n　東", "見出し\n　北", "西"]
        data = b"".join(bytes(n) + text.encode() + b"\0"
                        for n, text in zip((6, 14, 2, 2, 4, 4, 8), fields, strict=True))
        return b"MG08Card\0" + struct.pack("<HH", len(data), key) + data[2:]

    return (struct.pack("<HI", len(keys), 1) + b"MG08Card\0" + struct.pack("<I", len(keys))
            + b"".join(record(k) for k in keys))


def marked_strip(*marks):
    pixels = bytearray(b"\xff" * 300 * 160 * 4)
    for x, y in marks:
        start = 4 * (300 * y + x)
        pixels[start:start + 4 * 10] = b"\0\0\0\xff" * 10
    return bytes(pixels)


class VmAssetTests(unittest.TestCase):
    def test_bounded_lz4_prefix_literals_and_overlapping_matches(self):
        self.assertEqual(vm._lz4_prefix(b"\x50abcde", 3), b"abc")
        self.assertEqual(vm._lz4_prefix(b"\x40abcd\x04\0", 8), b"abcdabcd")
        self.assertEqual(vm._lz4_prefix(b"\x2fab\x02\0\xff\x20", 250), b"ab" * 125)
        self.assertEqual(vm._lz4_prefix(b"\xf0\x01" + b"x" * 16, 16), b"x" * 16)
        for invalid in (b"", b"\xf0\xff", b"\x20a", b"\x10a", b"\x10a\0\0", b"\x10a\x02\0", b"\x1fa\x01\0\xff"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                vm._lz4_prefix(invalid, 8)

    def test_table_keeps_raw_seven_fields_and_rejects_missing_duplicate_and_malformed_rows(self):
        raw = table()
        with patch.multiple(vm, _TABLE_SIZE=len(raw), _TABLE_SHA256=digest(raw)):
            fields = vm._fields(raw)
            self.assertEqual(fields[3], dict(name="3", range="a", flight="b", skill="c",
                                             body="　南\n　東", ability="見出し\n　北", magic="西"))
            with self.assertRaises(ValueError):
                vm._fields(raw[:-1] + b"x")
        for bad in (raw[:-1], raw + b"x", table(range(44)), table((*range(44), 0)),
                    raw.replace("西".encode(), b"\xff", 1)):
            with (patch.multiple(vm, _TABLE_SIZE=len(bad), _TABLE_SHA256=digest(bad)),
                  self.assertRaises(ValueError)):
                vm._fields(bad)

    def test_bottom_up_orientation_slot_order_blanks_and_decoded_digest(self):
        # Mark opposite corners of every occupied slot. Include transparent
        # nonzero RGB in the blank slots to distinguish alpha from colour.
        raw = bytearray(2535 + 4096 * 1520 * 4)
        expected = {}
        ordered = sha256()
        for key in range(44):
            strip = bytearray(300 * 160 * 4)
            alpha = 0 if key in {5, 11, 17, 25, 30, 33} else 255
            for col, row in ((0, 0), (299, 159)):
                pos = (row * 300 + col) * 4
                x, y = 300 * (key % 6) + col, 2576 + 160 * (key // 6) + row
                at = 2535 + 4 * ((4095 - y) * 4096 + x)
                raw[at:at + 4] = strip[pos:pos + 4] = bytes((key, row, 2, alpha))
            ordered.update(strip)
            if alpha:
                expected[key] = strip
        source = replace(vm._EN, strips_sha256=ordered.hexdigest())
        with patch.object(vm, "_lz4_prefix", return_value=raw) as decode:
            self.assertEqual(vm._strips(b"token", source), expected)
            decode.assert_called_once_with(b"token", len(raw))
            with self.assertRaises(ValueError):
                vm._strips(b"token", vm._EN)
            raw[:] = bytes(len(raw))
            with self.assertRaises(ValueError):
                vm._strips(b"token", replace(source, strips_sha256=digest(bytes(44 * 300 * 160 * 4))))

    def test_png_preserves_every_rgba_pixel_and_transparency(self):
        pixels = bytes(range(256)) * 750
        png = b64decode(vm._png(pixels), validate=True)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        chunks = {}
        pos = 8
        while pos < len(png):
            size, tag = struct.unpack_from(">I4s", png, pos)
            end = pos + 8 + size
            payload = png[pos + 8:end]
            self.assertEqual(zlib.crc32(tag + payload), struct.unpack_from(">I", png, end)[0])
            chunks[tag] = payload
            pos = end + 4
        self.assertEqual(list(chunks), [b"IHDR", b"IDAT", b"IEND"])
        self.assertEqual(struct.unpack(">IIBBBBB", chunks[b"IHDR"]), (300, 160, 8, 6, 0, 0, 0))
        self.assertEqual(zlib.decompress(chunks[b"IDAT"]),
                         b"".join(b"\0" + pixels[i:i+1200] for i in range(0, len(pixels), 1200)))
        with self.assertRaises(ValueError):
            vm._png(pixels[:-1])

    def test_cost_heading_and_clear_margins_are_not_targets(self):
        fields = {"body": "（見本）東\n　西", "ability": "標題\n　北\n　南"}
        strip = marked_strip((47, 38), (47, 60), (66, 60), (47, 90), (47, 110), (47, 132))
        body, ability = vm.printed_blocks(36, fields, strip)
        self.assertEqual((body["text"], ability["text"]), ("東西", "北\n南"))
        self.assertEqual([c["char_index"] for c in ability["cells"]], [0, 2])
        self.assertLess(body["cells"][0]["right"], body["cells"][1]["left"])
        for block in (body, ability):
            for cell in block["cells"]:
                self.assertFalse(any(cell["top"] <= y < cell["bottom"] for y in (38, 90)))
        with self.assertRaisesRegex(ValueError, "unverified-layout"):
            vm._layout({36: fields}, {36: strip})
        for blank in (bytes(len(strip)), bytes([255]) * len(strip)):
            with self.assertRaises(ValueError):
                vm.printed_blocks(36, fields, blank)

    def test_magic_particle_and_printed_wrapping_retain_scalar_indices(self):
        fields = {"magic": "abcdefghij𠮷k\nlmno"}
        strip = marked_strip(*[(34 + 16*i, 40) for i in range(11)], *[(34 + 16*i, 60) for i in range(5)])
        block, = vm.printed_blocks(24, fields, strip)
        self.assertEqual(block["text"], "abcdefghi𠮷k\nlmjno")
        self.assertEqual([c["char_index"] for c in block["cells"]], [*range(11), *range(12, 17)])


class VmInstallationTests(unittest.TestCase):
    def setUp(self):
        self.game = Path(self.enterContext(TemporaryDirectory()))
        self.image = self.game / "bin" / "x64" / vm.IMAGE_NAME
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b"game")
        self.enterContext(patch.object(sen3_localization, "IMAGE_SHA256", digest(b"game")))
        self.table = self.game / vm._TABLE
        self.table.parent.mkdir(parents=True)
        raw = table()
        self.table.write_bytes(raw)
        self.enterContext(patch.multiple(vm, _TABLE_SIZE=len(raw), _TABLE_SHA256=digest(raw)))
        for language in ("_JP", "_EN"):
            source = getattr(vm, language)
            path = self.game / source.filename
            path.parent.mkdir(parents=True)
            path.write_bytes(b"headpayload")
            self.enterContext(patch.object(vm, language, replace(
                source, size=11, header_size=4, header_sha256=digest(b"head"), offset=4,
                compressed_size=7, compressed_sha256=digest(b"payload"))))
        self.jp, self.en = self.game / vm._JP.filename, self.game / vm._EN.filename
        self.strips = self.enterContext(patch.object(vm, "_strips", return_value={0: marked_strip((50, 40))}))
        self.layout = self.enterContext(patch.object(vm, "_layout", return_value={0: [{"text": "東"}]}))

    def open(self, lookup=True, english=True):
        return vm.open_vm_assets(self.image, lookup=lookup, english=english)

    def test_english_off_and_invalid_keys(self):
        self.assertFalse(self.open(False, False).cards)
        self.strips.assert_not_called()
        self.en.unlink()
        assets = self.open(english=False)
        self.assertFalse(assets.warnings)
        self.assertIsNone(assets.current(0).english_png)
        self.assertTrue(assets.current(0).blocks)
        self.strips.assert_called_once_with(b"payload", vm._JP)
        for key in (True, False, 0.0, "0", None, [], -1, 5, 11, 17, 25, 30, 33, 44, 99):
            self.assertIsNone(assets.current(key))
        self.assertFalse(self.open(lookup=False).cards)

    def test_english_independent_of_japanese_geometry(self):
        only = self.open(lookup=False)
        self.assertTrue(only.current(0).english_png)
        self.assertEqual(only.current(0).blocks, [])
        self.layout.assert_not_called()
        self.strips.assert_called_once_with(b"payload", vm._EN)
        self.layout.side_effect = ValueError("sensitive")
        failed = self.open()
        self.assertEqual(failed.warnings, ("vm-unverified-japanese-layout",))
        self.assertEqual(failed.current(0), only.current(0))
        self.en.unlink()
        self.assertIsNone(only.current(0))

    def test_changed_or_missing_english_only_withholds_english(self):
        before = self.open()
        self.en.write_bytes(b"headchanged")
        self.assertIsNone(before.current(0).english_png)
        self.assertTrue(before.current(0).blocks)
        after = self.open()
        self.assertEqual(after.warnings, ("vm-english-unavailable",))
        self.assertEqual(after.current(0), before.current(0))
        self.en.unlink()
        self.assertEqual(self.open().current(0), after.current(0))

    def test_source_changes_and_unverified_build_fail_closed(self):
        self.assertFalse(vm.open_vm_assets(self.game, lookup=True, english=True).cards)
        for path, changed in ((self.jp, b"Headpayload"), (self.jp, b"headPayload"), (self.jp, b"head"),
                              (self.table, b"unverified"), (self.image, b"other")):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                before = self.open()
                self.assertIsNotNone(before.current(0))
                path.write_bytes(changed)
                self.assertIsNone(before.current(0))
                self.assertFalse(self.open().cards)
                self.assertFalse(self.open(lookup=False).cards)
                path.write_bytes(original)
        self.jp.unlink()
        self.assertFalse(self.open().cards)
