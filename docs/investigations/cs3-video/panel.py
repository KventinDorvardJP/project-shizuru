"""Offline ordinary CS3 dialogue tracker for a 30 Hz BGR frame stream."""

import cv2
import numpy as np


_CLOSE = np.ones((5, 13), np.uint8)
_OPEN = np.ones((9, 21), np.uint8)
_NEIGHBORS = np.ones((3, 3), np.uint8)


def _white(image):
    return cv2.inRange(image, (165, 165, 165), (255, 255, 255))


def _advance_icon(image):
    """Locate the green in-game advance prompt near the panel's lower right."""
    blue, green, red = cv2.split(image)
    green_core = cv2.inRange(cv2.subtract(green, blue), 26, 255)
    green_core &= cv2.inRange(cv2.subtract(green, red), 26, 255)
    green_core = cv2.morphologyEx(green_core, cv2.MORPH_CLOSE, _NEIGHBORS)
    count, _, stats, _ = cv2.connectedComponentsWithStats(green_core)
    for x, y, w, h, area in stats[1:count]:
        if not (5 <= w <= 22 and 5 <= h <= 22 and area >= 22):
            continue
        left, top = max(0, x - 2), max(0, y - 3)
        if cv2.countNonZero(_white(image[top:y + h + 2, left:x + w + 2])) >= 7:
            return int(left)
    return None


def _body(small):
    blue, green, red = cv2.split(small)
    # Teal palette from the existing panel-assisted OCR probe.
    teal = cv2.inRange(small, (45, 32, 0), (180, 160, 100))
    teal &= cv2.inRange(cv2.subtract(green, red), 23, 100)
    teal &= cv2.inRange(cv2.subtract(blue, green), 3, 65)
    teal = cv2.morphologyEx(teal, cv2.MORPH_CLOSE, _CLOSE)
    teal = cv2.morphologyEx(teal, cv2.MORPH_OPEN, _OPEN)
    contours, _ = cv2.findContours(teal, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if not (90 <= w <= 600 and 32 <= h <= 145 and w >= 1.7 * h):
            continue
        if cv2.contourArea(contour) < 0.50 * w * h:
            continue
        broad = np.flatnonzero(np.count_nonzero(teal[y:y + h, x:x + w], axis=1) >= 0.85 * w)
        if broad.size == 0:
            continue
        # The name tab occupies the narrower rows above the full panel.
        top = y + int(broad[0]) + 3
        bottom = y + h - 3
        icon_left = x + w - 44
        icon = _advance_icon(small[y + h - 27:y + h + 3, icon_left:x + w - 4])
        if icon is None or bottom <= top:
            continue
        left, right = x + 17, icon_left + icon
        white = _white(small[top:bottom, left:right])
        if cv2.countNonZero(white) < 25:
            continue
        tx, ty, tw, th = cv2.boundingRect(white)
        if th < 7 or tw < 5:
            continue
        crop_left = max(left, left + tx - 6)
        crop_top = max(top, top + ty - 6)
        crop_right = min(right, left + tx + tw + 6)
        crop_bottom = min(bottom, top + ty + th + 6)
        box = (crop_left, crop_top, crop_right - crop_left, crop_bottom - crop_top)
        candidates.append((box, white[ty:ty + th, tx:tx + tw]))

    # Multiple complete-looking panels are ambiguous for a single-page query.
    if len(candidates) == 1:
        return candidates[0]
    return None


def _same_text(old, new):
    old_h, old_w = old.shape
    new_h, new_w = new.shape
    if abs(old_h - new_h) > 3 or abs(old_w - new_w) > 3:
        return False
    height, width = max(old_h, new_h) + 4, max(old_w, new_w) + 4
    a = np.zeros((height, width), np.uint8)
    b = np.zeros_like(a)
    a[2:2 + old_h, 2:2 + old_w] = old
    b[2:2 + new_h, 2:2 + new_w] = new
    # Tolerate one detector pixel of edge movement from sampling/compression.
    unmatched = a & ~cv2.dilate(b, _NEIGHBORS) | b & ~cv2.dilate(a, _NEIGHBORS)
    if cv2.countNonZero(unmatched) < 9:
        return True
    local_count = cv2.boxFilter(unmatched // 255, cv2.CV_16U, (17, 17), normalize=False)
    return int(local_count.max()) < 9


class Tracker:
    """Return the current generation and an eligible body crop in input pixels.

    Feed each sampled frame in temporal order. Submit at most one recognition
    job per generation and compare its generation to the latest step on return.
    """

    def __init__(self):
        self.generation = 0
        self._reference = None
        self._age = 0

    def step(self, frame_bgr):
        height, width = frame_bgr.shape[:2]
        scale = width / 960
        small = cv2.resize(
            frame_bgr, (960, round(height / scale)), interpolation=cv2.INTER_AREA
        )
        current = _body(small)
        if current is None:
            if self._reference is not None:
                self.generation += 1
                self._reference = None
                self._age = 0
            return self.generation, None

        box, text = current
        if self._reference is None:
            same = False
        else:
            reference_box, reference_text = self._reference
            # A result from a substantially displaced crop would be stale even
            # if the same glyphs are still visible.
            same = (
                all(abs(a - b) <= 2 for a, b in zip(box, reference_box))
                and _same_text(reference_text, text)
            )
        if not same:
            self.generation += 1
            self._reference = current
            self._age = 0
        self._age += 1
        if self._age < 3:
            return self.generation, None
        x, y, w, h = box
        left, top = round(x * scale), round(y * scale)
        right, bottom = round((x + w) * scale), round((y + h) * scale)
        return self.generation, (left, top, right - left, bottom - top)
