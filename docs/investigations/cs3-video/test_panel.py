import unittest

import cv2
import numpy as np

from panel import Tracker


def _frame(*, changed=False, marker=True, shift=(0, 0), panel=True):
    image = np.full((540, 960, 3), (21, 31, 42), np.uint8)
    cv2.rectangle(image, (70, 400), (550, 480), (118, 85, 22), -1)
    cv2.putText(image, "Synthetic HUD", (100, 447), cv2.FONT_HERSHEY_SIMPLEX, 1,
                (245, 245, 245), 2)
    if not panel:
        return image
    x, y = 190 + shift[0], 125 + shift[1]
    teal, ink = (113, 87, 17), (240, 240, 240)
    cv2.rectangle(image, (x, y + 15), (x + 238, y + 78), teal, -1)
    cv2.rectangle(image, (x + 13, y), (x + 94, y + 15), teal, -1)
    cv2.putText(image, "Name", (x + 20, y + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4,
                ink, 1)
    for tx in (x + 37, x + 57, x + 77):
        cv2.rectangle(image, (tx, y + 32), (tx + 11, y + 47), ink, 2)
    if changed:
        cv2.line(image, (x + 59, y + 39), (x + 66, y + 39), ink, 2)
    if marker:
        cv2.circle(image, (x + 214, y + 68), 8, (42, 139, 42), -1)
        cv2.putText(image, "A", (x + 210, y + 73), cv2.FONT_HERSHEY_SIMPLEX, 0.35,
                    ink, 1)
    return image


class TrackerTests(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        self.tracker = Tracker()

    def _settle(self, frame):
        first, box = self.tracker.step(frame)
        self.assertIsNone(box)
        self.assertEqual(self.tracker.step(frame), (first, None))
        current, box = self.tracker.step(frame)
        self.assertEqual(current, first)
        self.assertIsNotNone(box)
        return current, box

    def test_withholds_partial_page_then_crops_body_only(self):
        for _ in range(10):
            self.assertEqual(self.tracker.step(_frame(marker=False)), (0, None))
        frame = _frame()
        generation, (x, y, w, h) = self._settle(frame)
        self.assertLessEqual(x, 226)
        self.assertLessEqual(y, 156)
        self.assertGreater(x + w, 279)
        self.assertGreater(y + h, 173)
        self.assertGreater(y, 140)
        self.assertLess(x + w, 396)
        self.assertEqual(self.tracker.step(frame), (generation, (x, y, w, h)))

    def test_same_box_changed_stroke_invalidates_generation(self):
        original, box = self._settle(_frame())
        changed, changed_box = self._settle(_frame(changed=True))
        self.assertGreater(changed, original)
        self.assertEqual(changed_box, box)

    def test_icon_loss_and_disappearance_clear_existing_crops(self):
        frame = _frame()
        generation, _ = self._settle(frame)
        partial = _frame(marker=False)
        clear, box = self.tracker.step(partial)
        self.assertGreater(clear, generation)
        self.assertIsNone(box)
        self.assertEqual(self.tracker.step(partial), (clear, None))
        current, _ = self._settle(frame)
        self.assertGreater(current, clear)
        gone = _frame(panel=False)
        missing, box = self.tracker.step(gone)
        self.assertGreater(missing, current)
        self.assertIsNone(box)
        self.assertEqual(self.tracker.step(gone), (missing, None))

    def test_accumulated_motion_invalidates_generation(self):
        original, box = self._settle(_frame())
        current, moved = self.tracker.step(_frame(shift=(2, 0)))
        self.assertEqual(current, original)
        self.assertEqual(moved, (box[0] + 2, *box[1:]))
        current, moved = self._settle(_frame(shift=(4, 8)))
        self.assertGreater(current, original)
        self.assertEqual(moved, (box[0] + 4, box[1] + 8, *box[2:]))


if __name__ == "__main__":
    unittest.main()
