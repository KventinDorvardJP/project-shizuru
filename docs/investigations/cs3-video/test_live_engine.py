"""#65 synthetic observations, real console tracker and single-worker scheduling."""

from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import cv2

from live_engine import LiveEngine
from test_console_panel import _frame


def panel(**kwargs):
    return cv2.resize(_frame(210, **kwargs)[0], (1920, 1080), interpolation=cv2.INTER_NEAREST)


class LiveEngineTests(TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("live_engine.ms", return_value=1000))
        self.enterContext(patch("replay.ms", self.clock))
        page = SimpleNamespace(key="a", text="試験\n文字")
        search = SimpleNamespace(counts={}, pages=[page])
        self.enterContext(patch("live_engine.Search", return_value=search))
        self.close = Mock()
        self.enterContext(patch("live_engine.provider", return_value=((Mock(), Mock()), self.close)))
        self.attempt = self.enterContext(patch("replay.attempt", return_value=dict(
            key="a", rows=["ocr"], cells=[[0, 1, 1]], source={"pc": 1})))
        self.engine = self.enterContext(LiveEngine(None, None))
        self.engine.start(1000)
        self.frame = panel()

    def tick(self, n, frame=None, lag=2):
        arrival = n * 33
        self.clock.return_value = 1000 + arrival + lag
        return self.engine.step(n, arrival, self.frame if frame is None else frame)

    def submit(self):
        for n in range(3):
            self.assertIsNone(self.tick(n))
        return self.engine.pending

    def test_release_only_on_fresh_check_then_clear_on_change(self):
        job = self.submit().result(timeout=5)
        self.assertNotIn("jp", job)
        self.assertIsNone(self.tick(3, lag=34))
        self.assertIs(self.tick(4), job)
        self.assertEqual((job["frame"], job["pts"], job["checked_frame"]), (2, 66, 4))
        self.assertEqual((job["jp"], job["en"], job["positions"]), (134, 134, 134))
        self.assertEqual(job["text"], "試験\n文字")
        self.assertIs(self.tick(5), job)
        with self.assertRaises(ValueError):
            self.tick(5)
        self.assertIsNone(self.tick(6, panel(changed=True)))
        self.assertEqual(job["retired"], 200)
        run, = self.engine.finish(7)["runs"]
        self.assertEqual(run["drops"], [3])
        self.assertEqual(run["jobs"], [job])
        self.assertEqual(run["samples"][2], [2, 66, 2, 0, 1, True])

    def test_expire_during_scan_rejects_even_identical_reappearance(self):
        release = Event()
        self.addCleanup(release.set)

        def blocked(*args):
            self.assertTrue(release.wait(5))
            return self.attempt.return_value

        self.attempt.side_effect = blocked
        old = self.submit()
        self.engine.expire()
        for n in (3, 4, 5):
            self.assertIsNone(self.tick(n))
        release.set()
        first = old.result(timeout=5)
        self.assertIsNone(self.tick(6))
        self.assertTrue(first["stale"])
        self.assertNotIn("jp", first)
        second = self.engine.pending.result(timeout=5)
        self.assertGreater(second["generation"], first["generation"])
        self.assertIs(self.tick(7), second)
        self.clock.return_value += 100
        self.engine.expire()
        self.assertEqual(second["retired"], 333)
        self.assertEqual(self.engine.finish(8)["runs"][0]["busy_ticks"], 1)

    def test_late_detector_cannot_release_nor_can_shutdown(self):
        job = self.submit().result(timeout=5)
        self.clock.side_effect = [1100, 1140, 1150]
        self.assertIsNone(self.tick(3))
        run, = self.engine.finish(4)["runs"]
        self.assertEqual(run["drops"], [3])
        self.assertTrue(job["stale"])
        self.assertNotIn("checked", job)

    def test_warm_failure_closes_provider(self):
        close = Mock()
        scans = (Mock(), Mock(side_effect=RuntimeError("warm")))
        with patch("live_engine.provider", return_value=(scans, close)):
            with self.assertRaisesRegex(RuntimeError, "warm"), LiveEngine(None, None):
                self.fail("should not start")
        close.assert_called_once_with()
