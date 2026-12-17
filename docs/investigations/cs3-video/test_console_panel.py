import unittest

import cv2
import numpy as np

from console_panel import Tracker


def _frame(marker=None, portrait=None, changed=False, panel=True, shift=(0, 0)):
    image = np.full((540, 960, 3), (27, 33, 39), np.uint8)
    teal, ink = (108, 84, 25), (241, 241, 241)
    cv2.rectangle(image, (70, 400), (520, 432), teal, -1)
    cv2.putText(image, "Synthetic HUD", (84, 426), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                ink, 2)
    if not panel:
        return image, None

    x, y = 205 + shift[0], 125 + shift[1]
    cv2.rectangle(image, (x, y + 15), (x + 300, y + 81), teal, -1)
    label = x + (82 if portrait == "left" else 13)
    cv2.rectangle(image, (label, y), (label + 75, y + 15), teal, -1)
    cv2.putText(image, "Name", (label + 7, y + 12), cv2.FONT_HERSHEY_SIMPLEX,
                0.4, (138, 221, 235), 1)
    tx = label + 22
    for offset in (0, 93, 167):
        for row in (y + 30, y + 55):
            cv2.rectangle(image, (tx + offset, row), (tx + offset + 12, row + 11), ink, 2)
    punctuation = tx + 185
    cv2.circle(image, (punctuation, y + 40), 2, ink, -1)
    if changed:
        cv2.line(image, (tx + 3, y + 35), (tx + 10, y + 35), ink, 2)

    if portrait == "left":
        cv2.ellipse(image, (x + 17, y + 35), (62, 48), 0, 0, 360, (235, 227, 217), -1)
    elif portrait == "right":
        cv2.ellipse(image, (x + 296, y + 35), (57, 49), 0, 0, 360, (235, 227, 217), -1)
    if marker is not None:
        cx, cy = x + (228 if portrait == "right" else 274), y + 72
        level = marker // 2
        cv2.circle(image, (cx, cy), 6, (level, level, level), -1)
        cv2.line(image, (cx - 3, cy - 3), (cx + 3, cy + 3), (marker,) * 3, 1)
        cv2.line(image, (cx + 3, cy - 3), (cx - 3, cy + 3), (marker,) * 3, 1)
    return image, (tx, punctuation)


class TrackerTests(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        self.tracker = Tracker()

    def _settle(self, frame):
        current, box = self.tracker.step(frame)
        self.assertIsNone(box)
        self.assertEqual(self.tracker.step(frame), (current, None))
        generation, box = self.tracker.step(frame)
        self.assertEqual(generation, current)
        self.assertIsNotNone(box)
        return generation, box

    def test_requires_prompt_and_ignores_hud(self):
        for _ in range(7):
            self.assertEqual(self.tracker.step(_frame()[0]), (0, None))
            self.assertEqual(self.tracker.step(_frame(panel=False)[0]), (0, None))

    def test_dim_and_bright_prompt_keep_generation(self):
        frame, _ = _frame(marker=130)
        generation, box = self._settle(frame)
        frame, _ = _frame(marker=236)
        self.assertEqual(self.tracker.step(frame), (generation, box))

    def test_portraits_are_excluded_and_punctuation_is_included(self):
        for portrait in ("left", "right"):
            with self.subTest(portrait=portrait):
                self.tracker = Tracker()
                frame, (first, punctuation) = _frame(marker=232, portrait=portrait)
                _, (x, y, w, h) = self._settle(frame)
                self.assertGreaterEqual(x, first - 9)
                self.assertLess(x, first)
                self.assertGreaterEqual(x + w, punctuation + 3)
                self.assertGreater(y, 140)
                self.assertGreaterEqual(y + h, 193)

    def test_retires_same_box_change_motion_and_clear(self):
        original, box = self._settle(_frame(marker=210)[0])
        revised, revised_box = self._settle(_frame(marker=210, changed=True)[0])
        self.assertGreater(revised, original)
        self.assertEqual(revised_box, box)
        moved, moved_box = self._settle(_frame(marker=210, changed=True, shift=(3, 7))[0])
        self.assertGreater(moved, revised)
        self.assertEqual(moved_box, (box[0] + 3, box[1] + 7, *box[2:]))
        gone = _frame(panel=False)[0]
        cleared, box = self.tracker.step(gone)
        self.assertGreater(cleared, moved)
        self.assertIsNone(box)
        self.assertEqual(self.tracker.step(gone), (cleared, None))


if __name__ == "__main__":
    unittest.main()
