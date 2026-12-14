import struct
import sys
import unittest
from time import perf_counter, perf_counter_ns
from unittest.mock import Mock

from shizuru.engines.phyre.sen3.sen3_ocr import Job, SUBTITLE_PURPOSE, WORKER
from shizuru.engines.phyre.sen3.sen3_ocr_alignment import localize
from shizuru.engines.phyre.sen3.sen3_ocr_hybrid import HybridScanner, ImageWorker, localize_stage


def row(text, x, y, step=20, height=24):
    return [[char, x + offset * step, y, step, height] for offset, char in enumerate(text)]


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.job = Job(1, 1, {"Width": 1280, "Height": 720}, perf_counter_ns(), 1,
                       "fallback", False, True, "北海道です", [0, 1, 2, 3, 4])
        self.current = True
        self.scanner = HybridScanner(WORKER, lambda _: self.current)
        self.scanner.windows.request = Mock()
        self.scanner.optional.request = Mock()
        self.addCleanup(self.scanner.close)
        self.pixels = bytes(1280 * 720 * 4)
        self.frame = {"compositor_ns": "123"}

    def test_crop_first_uses_physical_origin_and_stops_on_partial(self):
        self.scanner.optional.request.return_value = {"box": [200, 300, 300, 120]}
        self.scanner.windows.request.return_value = {"angle": None, "lines": [row("北海道", 10, 20)]}
        cells = self.scanner.recognize(self.job, self.frame, self.pixels)
        self.assertEqual([cell.char_index for cell in cells], [0, 1, 2])
        self.assertEqual((cells[0].left, cells[0].top), (315, 480))
        self.assertEqual(self.frame["alignment"]["projected_tokens"], 5)
        self.assertEqual(self.frame["compositor_ns"], "123")
        self.assertEqual(self.frame["selected_stage"], 0)
        self.scanner.optional.request.assert_called_once()
        self.scanner.windows.request.assert_called_once()

    def test_missing_optional_worker_keeps_full_windows(self):
        self.scanner.optional.request.return_value = {"error": "provider-not-installed"}
        self.scanner.windows.request.return_value = {"angle": None, "lines": [row("北海道", 10, 20)]}
        self.assertTrue(self.scanner.recognize(self.job, self.frame, self.pixels))
        self.assertEqual(self.frame["provider"], "windows")
        self.assertEqual(self.frame["stages"][0]["crop"], (0, 0, 1280, 720))

    def test_failed_windows_paths_reuse_original_frame_for_neural(self):
        self.scanner.optional.request.side_effect = [{"box": [200, 300, 300, 120]},
                                                     {"angle": None, "lines": [row("北海道", 10, 20)]}]
        self.scanner.windows.request.side_effect = [{"angle": None, "lines": []}, {"error": "stage-timeout"}]
        self.assertTrue(self.scanner.recognize(self.job, self.frame, self.pixels))
        self.assertEqual(self.frame["provider"], "pp-ocrv5-mobile")
        self.assertEqual(self.frame["geometry"], "ctc-estimate")
        self.assertEqual(self.frame["selected_stage"], 2)
        for call in self.scanner.optional.request.call_args_list:
            self.assertIs(call.args[1], self.pixels)
        self.assertIs(self.scanner.windows.request.call_args.args[1], self.pixels)

    def test_subtitle_retry_accepts_a_panel_only_when_its_windows_text_corroborates_the_page(self):
        self.job.purpose = SUBTITLE_PURPOSE
        self.job.text = "北海道です\n一緒に歩こう"
        self.job.indices = list(range(len(self.job.text)))
        self.scanner.optional.request.return_value = {"box": [350, 490, 460, 200]}
        self.scanner.windows.request.return_value = {
            "angle": None, "lines": [row("北海道です", 10, 30), row("一緒に歩こう", 10, 65)]}
        self.assertTrue(self.scanner.recognize(self.job, self.frame, self.pixels))
        self.assertEqual(self.frame["placement_stage"], "panel")
        self.scanner.windows.request.assert_called_once()
        self.scanner.optional.request.assert_called_once()
        self.assertEqual(struct.unpack("<III", self.scanner.optional.request.call_args.args[0])[0], 1)

        self.scanner.optional.request.reset_mock()
        self.scanner.windows.request.reset_mock()
        self.scanner.windows.request.side_effect = [
            {"angle": None, "lines": [row("北海道です", 10, 30)]}, {"angle": None, "lines": []}]
        self.assertFalse(self.scanner.recognize(self.job, self.frame, self.pixels))
        self.assertEqual(self.scanner.windows.request.call_count, 2)
        self.scanner.optional.request.assert_called_once()

    def test_unbound_or_stale_job_does_not_run_neural(self):
        self.job.bound = False
        self.scanner.optional.request.return_value = {"box": None}
        self.scanner.windows.request.return_value = {"angle": None, "lines": []}
        self.assertFalse(self.scanner.recognize(self.job, self.frame, self.pixels))
        self.scanner.optional.request.assert_called_once()
        self.current = False
        self.scanner.windows.request.reset_mock()
        self.assertFalse(self.scanner.recognize(self.job, self.frame, self.pixels))
        self.scanner.windows.request.assert_not_called()

    def test_stage_transition_abstains_after_takeover(self):
        self.scanner.optional.request.return_value = {"box": [200, 300, 300, 120]}
        def takeover(*_args):
            self.current = False
            return {"angle": None, "lines": []}
        self.scanner.windows.request.side_effect = takeover
        self.assertFalse(self.scanner.recognize(self.job, self.frame, self.pixels))
        self.scanner.windows.request.assert_called_once()
        self.scanner.optional.request.assert_called_once()

    def test_short_label_above_unmatched_body_is_not_a_target(self):
        stage = {"geometry": "ctc-estimate", "crop": (0, 0, 1280, 720), "angle": None,
                 "lines": [row("北海道", 100, 100), row("お待たせしました", 105, 125)]}
        cells, decision = localize_stage("北海道", [0, 1, 2], stage, 1280, 720)
        self.assertEqual((cells, decision["state"]), ([], "speaker-row-ambiguous"))
        cells, _ = localize_stage("北海道", [0, 1, 2], {**stage, "lines": stage["lines"][:1]}, 1280, 720)
        self.assertEqual(len(cells), 3)
        body = "お待たせしました"
        cells, _ = localize_stage(body, list(range(len(body))), stage, 1280, 720)
        self.assertEqual(len(cells), len(body))
        cropped_words = {**stage, "geometry": "word", "crop": (150, 300, 440, 170)}
        self.assertEqual(localize_stage("北海道", [0, 1, 2], cropped_words, 1280, 720)[0], [])
        full_words = {**stage, "geometry": "word"}
        self.assertEqual(localize_stage("北海道", [0, 1, 2], full_words, 1280, 720)[0], [])
        self.assertEqual(len(localize("北海道", [0, 1, 2], full_words, 1280, 720)[0]), 3)

    @unittest.skipUnless(sys.platform == "win32", "Windows subprocess supervision")
    def test_stalled_worker_is_terminated(self):
        # Use the base interpreter so this fixture does not create a venv redirector.
        worker = ImageWorker([sys._base_executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertEqual(worker.request(struct.pack("<II", 1, 1), b"1234", lambda: True,
                                            perf_counter() + .1)["error"], "stage-timeout")
            self.assertIsNone(worker.process)
        finally:
            worker.close()
