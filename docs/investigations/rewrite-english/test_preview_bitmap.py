import sys
import unittest
from unittest.mock import patch

import preview_bitmap


@unittest.skipUnless(sys.platform == "win32", "The preview uses Win32 GDI")
class PreviewBitmapTests(unittest.TestCase):
    def test_frames_use_top_down_premultiplied_bgra(self):
        text = "Morning, Alice & Bob. “Shall we walk down to the station?” " * 5
        for width, height in ((1280, 720), (1920, 1080)):
            with self.subTest(width=width, height=height):
                frame = preview_bitmap.bitmap(width, height, 42, "UNIQUE VOICE", text)
                self.assertEqual(len(frame), width * height * 4)
                alpha = frame[3::4]
                self.assertEqual(alpha[:width], bytes(width))
                self.assertEqual(alpha[width * (height // 2):], bytes(width * (height - height // 2)))
                self.assertGreater(alpha.index(255), width * (height // 30))
                self.assertGreater(alpha.count(255), 100)
                for channel in (0, 1, 2):
                    self.assertTrue(all(value <= opacity for value, opacity in zip(frame[channel::4], alpha)))

    def test_draw_receives_literal_punctuation_exact_label_and_page(self):
        dimensions = (1280, 720, 31)
        labels = ("EXACT STRUCTURE", "UNIQUE VOICE", "INFERRED",
                  "RECORD ONLY — PAGE UNVERIFIED", "UNAVAILABLE")
        body = "Alice & Bob said, ‘Yes—let’s go!’ 📚"
        with patch.object(preview_bitmap, "_draw_lines", wraps=preview_bitmap._draw_lines) as draw:
            for label in labels:
                with self.subTest(label=label):
                    draw.reset_mock()
                    preview_bitmap.bitmap(*dimensions, label, body)
                    header_call, body_call = draw.call_args_list
                    self.assertEqual(header_call.args[2], [f"EXPERIMENTAL  ·  p31  ·  {label}"])
                    self.assertEqual(body_call.args[2], [body])

    def test_wrap_preserves_text_and_authored_blank_row(self):
        first = "Alice & Bob said, ‘Yes—let’s go!’ "
        second = "More dialogue: " + "📚" * 15
        gdi = preview_bitmap._gdi()
        with preview_bitmap._device_context(gdi) as dc, preview_bitmap._font(gdi, dc, 25, 400):
            width = 160
            lines = preview_bitmap._wrap(gdi, dc, first + "\r\n\r\n" + second, width, 40)
            divider = lines.index("")
            self.assertEqual("".join(lines[:divider]), first)
            self.assertEqual("".join(lines[divider + 1:]), second)
            self.assertTrue(all(preview_bitmap._extent(gdi, dc, line, width)[1].cx <= width
                                for line in lines if line))

    def test_long_text_warns_when_it_cannot_all_be_shown(self):
        with patch.object(preview_bitmap, "_draw_lines", wraps=preview_bitmap._draw_lines) as draw:
            preview_bitmap.bitmap(1280, 720, 9, "INFERRED", "A very long synthetic candidate. " * 300)
        self.assertEqual(draw.call_args_list[-1].args[2][-1],
                         "Preview clipped — additional lines omitted.")

    def test_unavailable_result_can_have_no_body(self):
        with patch.object(preview_bitmap, "_draw_lines", wraps=preview_bitmap._draw_lines) as draw:
            preview_bitmap.bitmap(1280, 720, 4, "UNAVAILABLE", "")
        self.assertEqual(draw.call_count, 1)
        self.assertEqual(draw.call_args.args[2], ["EXPERIMENTAL  ·  p4  ·  UNAVAILABLE"])


if __name__ == "__main__":
    unittest.main()
