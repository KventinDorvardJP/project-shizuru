"""Synthetic Friend resource and physical client controls. No game files needed."""

from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import unittest

from siglus_ssu import g00

from memory_source import CLIENT, MAX_BYTES, find_card, read_source


W, H = 64, 48
PIXELS = b"".join(bytes((x, y, 192, 255)) for y in range(H) for x in range(W))
SOURCE = W, H, PIXELS


def resource(inner_width=W):
    block = bytearray(g00._build_type2_official_cut_block(PIXELS, W, H))
    pack_into("<i", block, 28, inner_width)
    payload = g00.lzss_pack(pack("<III", 1, 12, len(block)) + block)
    return pack("<BHHI6i", 2, W, H, 1, 0, 0, W - 1, H - 1, 0, 0) + payload


def frame(*origins):
    width, height = CLIENT
    result = bytearray(width * height * 4)
    for x, y in origins:
        for row in range(H):
            start = ((y + row) * width + x) * 4
            result[start:start + W * 4] = PIXELS[row * W * 4:(row + 1) * W * 4]
    result[3::4] = bytes(width * height)  # Client alpha is not evidence.
    return result


class FriendResource(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "mn_mmb_info_text_f0010.g00"

    def test_untrimmed_bgra(self):
        self.path.write_bytes(resource())
        self.assertEqual(read_source(self.path), SOURCE)

    def test_reject_list_item_and_wrong_envelope(self):
        with self.assertRaises(ValueError):
            read_source(self.path.with_name("mn_mmb_item_f0010.g00"))
        blob = resource()
        oversized = bytearray(blob)
        pack_into("<I", oversized, 37, MAX_BYTES + 1)
        for bad in (blob[:40], blob[:-1], blob[:5] + pack("<I", 2) + blob[9:],
                    oversized, resource(inner_width=65535)):
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                read_source(self.path)


class DisplayAssociation(unittest.TestCase):
    def test_only_digit_rectangle_excluded(self):
        pixels = frame((0, 0))
        for y in range(20, 36):
            for x in range(20, 54):
                pixels[(y * CLIENT[0] + x) * 4] ^= 1
        self.assertEqual(find_card(pixels, SOURCE), (0, 0))
        for x, y in ((19, 20), (54, 20), (20, 19), (20, 36), (W - 1, H - 1)):
            with self.subTest(x=x, y=y):
                changed = pixels.copy()
                changed[(y * CLIENT[0] + x) * 4] ^= 1
                self.assertIsNone(find_card(changed, SOURCE))

    def test_ignore_partial_source_alpha_and_reject_no_opaque_evidence(self):
        origin = CLIENT[0] - W, CLIENT[1] - H
        pixels = frame(origin)
        source = W, H, b"\0\0\0\0\0\0\0\xfe" + PIXELS[8:]
        self.assertEqual(find_card(pixels, source), origin)
        self.assertIsNone(find_card(pixels, (W, H, bytes(len(PIXELS)))))

    def test_absent_duplicate_and_row_wrapped_card(self):
        self.assertIsNone(find_card(frame(), SOURCE))
        self.assertIsNone(find_card(frame((1, 2), (643, 122)), SOURCE))
        self.assertIsNone(find_card(frame((CLIENT[0] - W + 1, 2)), SOURCE))

    def test_reject_malformed_buffers(self):
        with self.assertRaises(ValueError):
            find_card(b"", SOURCE)
        with self.assertRaises(ValueError):
            find_card(frame(), (W, H, PIXELS[:-4]))


if __name__ == "__main__":
    unittest.main()
