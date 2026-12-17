"""Synthetic display-handoff checks. No windows, game inputs or cameras."""

from collections import deque
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock, patch

import numpy as np

if sys.platform == "win32":
    from live_trial import capture, tile


@skipUnless(sys.platform == "win32", "Windows projector diagnostic")
class TrialTests(TestCase):
    def test_surface_loss_blocks_frames_until_consumer_retires(self):
        source, stop = MagicMock(), Event()
        epoch = 1000
        latest = deque(maxlen=1)
        log = dict(arrivals=[], repeated=[], missed=[], pauses=[])
        frame = np.zeros((1080, 1920, 3), np.uint8)

        def polls():
            yield 1010, frame
            yield None
            yield 1080, frame
            yield 1100, frame
            self.assertEqual(list(latest), [None])
            latest.pop()
            yield 1120, frame
            stop.set()
            yield 1140, frame

        source.grab.side_effect = polls()
        with (TemporaryDirectory() as folder, patch("live_trial.perf_counter", return_value=1),
              patch("live_trial.ms", return_value=1020), patch("live_trial.sleep"),
              patch("live_trial.paced", return_value=(1, 0))):
            self.assertEqual(capture(source, epoch, Path(folder), stop, latest, log, 2), "stop")
            self.assertEqual((Path(folder)/"masks.bin").stat().st_size, 5*64800)
        self.assertEqual(log["arrivals"], [10, 80, 100, 120, 140])
        self.assertEqual(log["pauses"], [[1, 20, 80]])
        self.assertEqual(latest.pop()[:2], (4, 140))
        source.__exit__.assert_called_once()

    def test_persistent_loss_ends_without_sampling(self):
        source = MagicMock()
        source.grab.return_value = None
        log = dict(arrivals=[], pauses=[])
        with (TemporaryDirectory() as folder, patch("live_trial.perf_counter", return_value=1),
              patch("live_trial.ms", side_effect=[1010, 1011, 6100]), patch("live_trial.sleep"),
              patch("live_trial.paced", return_value=(1, 0))):
            reason = capture(source, 1000, Path(folder), Event(), deque(maxlen=1), log, 30)
            self.assertEqual(reason, "surface lost")
            self.assertFalse(log["arrivals"])
            self.assertEqual((Path(folder)/"masks.bin").stat().st_size, 0)
        source.__exit__.assert_called_once()

    def test_panel_draws_only_returned_targets_on_a_copy(self):
        image = np.zeros((140, 240, 3), np.uint8)
        result = tile(image, dict(box=(20, 30, 120, 86), cells=[[4, 50, 50]]))
        self.assertTrue(result[:70].any())
        self.assertFalse(result[70:].any())
        self.assertFalse(image.any())
