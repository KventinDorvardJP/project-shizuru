import struct
import sys
import unittest
from time import perf_counter, perf_counter_ns
from unittest.mock import Mock, patch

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
        self.job.hybrid_dialogue = True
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

    def test_retry_prefers_full_windows_and_does_not_chase_captured_command_letters(self):
        self.job.hybrid_dialogue = True
        self.job.attempt = 2
        self.job.text = "#M[A]北海道です"
        self.job.indices = list(range(len(self.job.text)))
        self.scanner.optional.request.return_value = {"box": [200, 300, 300, 120]}
        self.scanner.windows.request.side_effect = [
            {"lines": [row("北海道", 10, 20)]}, {"lines": [row("北海道です", 210, 320)]}]
        cells = self.scanner.recognize(self.job, self.frame, self.pixels)
        self.assertEqual([c.char_index for c in cells], [5, 6, 7, 8, 9])
        self.assertEqual((self.frame["provider"], self.frame["selected_stage"]), ("windows", 1))
        self.scanner.optional.request.assert_called_once()

    def test_retry_can_fill_a_grouped_windows_word_but_cannot_place_from_a_single_pp_row(self):
        self.job.text = "北海道"
        self.job.indices = [4, 5, 6]
        self.job.attempt = 3
        self.job.purpose = "lookup-retry"
        self.job.hybrid_dialogue = self.job.share_subtitle = True
        self.scanner.optional.request.side_effect = [{"box": None}, {"lines": [row("北海道", 210, 320)]}]
        self.scanner.windows.request.return_value = {"lines": [[*row("北海", 210, 320), ["道。", 250, 320, 40, 24]]]}
        cells = self.scanner.recognize(self.job, self.frame, self.pixels)
        self.assertEqual([c.char_index for c in cells], [4, 5, 6])
        self.assertEqual(self.frame["provider"], "pp-ocrv5-mobile")
        self.assertNotIn("subtitle_area", self.frame)

    def test_retry_preserves_windows_on_timeout_conflict_or_unrelated_rows(self):
        self.job.hybrid_dialogue = self.job.share_subtitle = True
        self.job.attempt = 2
        self.job.text = "北海道です\n一緒に歩こう"
        self.job.indices = list(range(len(self.job.text)))
        upper, lower = row("北海道です", 210, 320), row("一緒に歩こう", 210, 352)
        self.scanner.windows.request.return_value = {"lines": [upper]}
        for result in ({"error": "stage-timeout"}, {"error": "models-missing"}, {"lines": [lower]},
                       {"lines": [row("北海道です", 222, 320), lower]},
                       {"lines": [upper, row("一緒に歩こう", 710, 352)]},
                       {"lines": [upper, row("一緒に歩こう", 210, 600)]},
                       {"lines": [upper, lower, lower]}):
            with self.subTest(result=result):
                self.scanner.optional.request.side_effect = [{"box": None}, result]
                frame = {}
                cells = self.scanner.recognize(self.job, frame, self.pixels)
                self.assertEqual([c.char_index for c in cells], list(range(5)))
                self.assertEqual((frame["provider"], frame["selected_stage"]), ("windows", 0))
                self.assertNotIn("subtitle_area", frame)
                self.assertEqual(self.scanner.optional.request.call_args.args[3], self.job.started / 1e9 + 3.5)

    def test_retry_does_not_override_windows_placement_when_pp_fills_lookup_holes(self):
        self.job.hybrid_dialogue = self.job.share_subtitle = True
        self.job.attempt = 2
        self.scanner.optional.request.side_effect = [{"box": None}, {"lines": [row("北海道です", 200, 320)]}]
        self.scanner.windows.request.return_value = {"lines": [row("北海道", 200, 320)]}
        cells = self.scanner.recognize(self.job, self.frame, self.pixels)
        self.assertEqual(len(cells), 5)
        self.assertEqual((self.frame["provider"], self.frame["placement_provider"]), ("pp-ocrv5-mobile", "windows"))

    def complementary(self, *, purpose="fallback", prefix="XY", change=None):
        self.job.hybrid_dialogue = self.job.share_subtitle = True
        self.job.attempt = 2
        self.job.purpose = purpose
        self.job.text = "#F北海道の町へ\n青空を見上げる"
        self.job.indices = list(range(len(self.job.text)))
        windows = [row("南海道の町へ", 210, 320), row("青空を見上げる", 210, 352)]
        pp = [row("北海道の町へ", 210, 320), row(prefix + "青空を見上げる", 210 - 20 * len(prefix), 352)]
        if change:
            change(windows, pp)
        self.scanner.windows.request.return_value = {"lines": windows}
        self.scanner.optional.request.side_effect = [{"box": None}, {"lines": pp}]
        frame = {}
        cells = self.scanner.recognize(self.job, frame, self.pixels)
        return cells, frame

    def test_complementary_rows_replay_one_filtered_pp_stage_without_extra_calls(self):
        for purpose, prefix in (("fallback", "XY"), (SUBTITLE_PURPOSE, "123"), ("lookup-retry", "abc")):
            with self.subTest(purpose=purpose, prefix=prefix):
                self.scanner.optional.request.reset_mock()
                cells, frame = self.complementary(purpose=purpose, prefix=prefix)
                self.assertEqual([c.char_index for c in cells], [*range(2, 8), *range(9, 16)])
                self.assertEqual(frame["placement_provider"], "pp-ocrv5-mobile")
                self.assertEqual(self.scanner.optional.request.call_count, 2)  # detector + one recognition
                self.assertEqual(frame["hybrid_decisions"][-1]["corroborated_by_row"], [6, 7])
                self.assertEqual(frame["selected_stage"], 2)
                windows, raw, filtered = frame["stages"]
                self.assertEqual([s["alignment"]["matched_rows"] for s in (windows, raw, filtered)], [1, 1, 2])
                self.assertEqual(raw["lines"][1][0][0], prefix[0])
                self.assertEqual(filtered["lines"][1][0][0], "青")
                self.assertEqual(localize_stage(self.job.text, self.job.indices, filtered, 1280, 720)[0], cells)

    def test_complementary_rows_need_unique_complete_and_colocated_independent_evidence(self):
        def group_across_cut(_windows, pp):
            pp[1][:3] = [["XY青", 170, 352, 60, 24]]

        for name, change in (
            ("missing Windows confirmation", lambda w, p: w.pop(0)),
            ("missing PP confirmation", lambda w, p: p.pop(1)),
            ("duplicate Windows suffix", lambda w, p: w.append(row("南海道の町へ", 410, 320))),
            ("duplicate PP suffix", lambda w, p: p.append(row("XY青空を見上げる", 410, 352))),
            ("upper distractor", lambda w, p: w.__setitem__(0, row("南海道の町へ", 500, 320))),
            ("lower distractor", lambda w, p: p.__setitem__(1, row("XY青空を見上げる", 170, 460))),
            ("incomplete reveal", lambda w, p: p[1].pop()),
            ("grouped word", group_across_cut),
            ("Japanese prefix", lambda w, p: p[1][0].__setitem__(0, "東")),
        ):
            with self.subTest(name=name):
                cells, frame = self.complementary(change=change)
                self.assertEqual([c.char_index for c in cells], list(range(9, 16)))
                self.assertEqual(frame["provider"], "windows")
                self.assertNotIn("subtitle_area", frame)
                self.assertEqual(len(frame["stages"]), 2)

    def test_auto_retry_needs_windows_and_every_strong_row_from_one_stage(self):
        self.job.hybrid_dialogue = True
        self.job.attempt = 2
        self.job.purpose = SUBTITLE_PURPOSE
        self.job.text = "北海道です\n一緒に歩こう\n大きな星空"
        self.job.indices = list(range(len(self.job.text)))
        upper, middle = row("北海道です", 210, 320), row("一緒に歩こう", 210, 352)
        for windows, neural in (([], None), ([upper, upper], None), ([upper[:3]], None),
                                ([upper], [upper, middle]), ([upper], [upper, middle, row("大きな", 210, 384)])):
            with self.subTest(windows=windows, neural=neural):
                self.scanner.windows.request.return_value = {"lines": windows}
                self.scanner.optional.request.side_effect = [{"box": None}] + ([{"lines": neural}] if neural else [])
                frame = {}
                self.assertFalse(self.scanner.recognize(self.job, frame, self.pixels))
                self.assertNotIn("subtitle_area", frame)

    def test_nonretained_hybrid_dialogue_can_cancel_during_acquisition(self):
        self.job.hybrid_dialogue = True
        with patch("shizuru.engines.phyre.sen3.sen3_ocr.scan", return_value=({"error": "stage-cancelled"}, [], b"")) as scan:
            self.scanner(self.job)
            current = scan.call_args.kwargs["current"]
            self.assertTrue(current())
            self.current = False
            self.assertFalse(current())
            self.job.retain = True
            self.scanner(self.job)
            self.assertIsNone(scan.call_args.kwargs["current"])
        self.scanner.optional.request.assert_not_called()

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

    @unittest.skipUnless(sys.platform == "win32", "Windows subprocess supervision")
    def test_pending_worker_can_be_cancelled_before_deadline(self):
        worker = ImageWorker([sys._base_executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(worker.close)
        result = worker.request(b"job", b"frame", lambda: worker.process is None, perf_counter() + 3.5)
        self.assertEqual(result, {"error": "stage-cancelled"})
        self.assertIsNone(worker.process)
