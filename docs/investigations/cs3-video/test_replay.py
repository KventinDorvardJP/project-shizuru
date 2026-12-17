"""Synthetic #64 freshness, geometry and scoring checks. No recording required."""

from unittest import TestCase
from unittest.mock import patch

import numpy as np

from replay import align, buffered, ms, publish, run_job
from score import development_page, score


class ReplayTests(TestCase):
    def test_development_split_excludes_even_a_partial_reveal(self):
        a = dict(start=5639, full=5685, end=5883, text="a", cells=[])
        b = dict(start=5640, full=6000, end=6100, text="b", cells=[])
        self.assertTrue(development_page(a))
        self.assertFalse(development_page(b))
        run = dict(start=0, stop=6200, jobs=[], samples=[], drops=[], busy_ticks=0)
        counts, _ = score({"runs": [run]}, [a, b], {"a": []}, page_filter=development_page)
        self.assertEqual(counts["pages"], 1)
        self.assertNotIn("detector calls", counts)

    def test_buffer_preserves_order_including_short_clips(self):
        for depth in (0, 1, 3, 10):
            self.assertEqual(list(buffered(iter(range(7)), depth)), list(range(7)))

    def test_stale_even_when_text_repeats(self):
        for current, visible in [(1, False), (2, True)]:
            job = dict(generation=1, key="page", source={"pc": 1}, cells=[[0, 1, 1]])
            publish(job, current, visible, 100)
            self.assertTrue(job["stale"])
            for field in ("jp", "en", "positions"):
                self.assertNotIn(field, job)

    def test_crop_coordinates_and_independent_outputs(self):
        text = "町の通り"
        words = [[s, i*32, 6, 30, 30] for i, s in enumerate(text)]
        result = {"lines": [words], "angle": 0}
        cells = align(text, result, (400, 200, 160, 52))
        self.assertEqual(cells[2], [2, 479, 221])
        job = dict(generation=2, key="page", cells=cells)
        publish(job, 2, True, 100)
        self.assertEqual(job["positions"], 100)
        self.assertNotIn("en", job)

    def test_retry_uses_same_crop_and_rejects_conflict(self):
        crop = np.zeros((20, 100, 3), dtype=np.uint8)
        job = dict(box=(10, 20, 100, 20), submitted=ms())
        results = [dict(key="a", rows=[], cells=[]), dict(key="b", cells=[[0, 1, 1]])]
        with patch("replay.attempt", side_effect=results) as attempt:
            run_job(job, crop, (1, 2), None, 0, 0)
            for call in attempt.call_args_list:
                self.assertIs(call.args[0], crop)
        self.assertTrue(job["conflict"])
        self.assertIsNone(job["key"])

    def test_score_does_not_credit_early_late_or_repeated_wrong_outputs(self):
        p = dict(full=60, end=120, text="町", cells=[])
        job = dict(queue_ms=0, submitted=1100, done=1150, rows=["町"], key="a",
                   frame=66, jp=1200)
        refs = {"町": [("a", None)]}
        for change in [dict(jp=2000), dict(key="b")]:
            run = dict(start=0, stop=180, jobs=[job, job | change, job | dict(frame=50)],
                       samples=[], drops=[], busy_ticks=0)
            counts, times = score({"runs": [run]}, [p], refs)
            self.assertEqual(counts["partial or spurious outputs"], 1)
            self.assertEqual(counts["jp wrong or late"], 1)
            self.assertEqual(counts["jp correct page"], 0)
            self.assertNotIn("jp first checked", times)
