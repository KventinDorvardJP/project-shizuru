import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from shizuru import capture, sen3_sample


def run(text, y, **changes):
    return {"text": text, "x": 569, "y": y, "height": 42,
            "advances": [32.375] * len(text), **changes}


class Sen3SampleTests(unittest.TestCase):
    def test_maps_unique_lines_by_code_point_across_an_authored_break(self):
        first, second = run("𠮷字", 75), run("次の行", 121)
        cells = sen3_sample.map_page("𠮷字\n次の行", [second, first])
        self.assertEqual([cell.char_index for cell in cells], [0, 1, 3, 4, 5])
        self.assertEqual((cells[1].left, cells[2].left, cells[2].top), (601.375, 569, 121))

    def test_rejects_missing_conflicting_and_unsupported_runs(self):
        first, second = run("日本", 75), run("次", 121)
        for runs in (
            [first], [first, first, second], [first, run("別", 121)],
            [first, run("次", 75)], [first, run("次", 121, x=570)],
            [run("日本", 75, advances=[32.375, 32]), second],
            [run("日本", 75, advances=[32.375]), second],
        ):
            with self.subTest(runs=runs), self.assertRaises(ValueError):
                sen3_sample.map_page("日本\n次", runs)
        for page in ("同じ\n同じ", "行\n\n次", "無" * 33, "制\u200b御"):
            with self.subTest(page=page), self.assertRaises(ValueError):
                sen3_sample.page_lines(page)

    def test_one_shot_host_cleans_up_after_mapping_failure(self):
        frida = Mock(InvalidOperationError=RuntimeError)
        device = frida.get_local_device.return_value
        session = device.attach.return_value
        script = session.create_script.return_value
        script.on.side_effect = lambda _, receive: receive(
            {"payload": {"type": "native-runs", "error": None, "visits": 128, "runs": []}}, None,
        )
        target = Mock(pid=123)
        path = Path("test.exe")
        with patch.object(capture, "select_target", return_value=target), \
                patch.object(capture, "image_path", return_value=path), \
                patch.object(capture, "verify_image") as verify:
            with self.assertRaisesRegex(capture.CaptureError, "128 native visits"):
                sen3_sample.sample_page(frida, "日本")
        verify.assert_called_once()
        script.unload.assert_called_once()
        session.detach.assert_called_once()
