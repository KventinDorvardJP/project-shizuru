"""Causal ordinary Sen3 panel detector for 30 Hz PS5 video replay."""

import cv2
import numpy as np

from panel import _same_text


_CLOSE = np.ones((5, 13), np.uint8)
_OPEN = np.ones((9, 21), np.uint8)
_INSET = np.ones((5, 5), np.uint8)
_ICON_RADIUS = 6


def _cross_template(offset_x, offset_y):
    y, x = np.mgrid[-3:4, -3:4].astype(np.float32)
    x -= offset_x
    y -= offset_y
    distance = np.minimum(np.abs(x + y), np.abs(x - y))
    return np.exp(-distance ** 2 / 0.65)


_CROSSES = tuple(_cross_template(x, y) for x, y in ((0, 0), (0.5, 0), (0, 0.5)))


def _advance_icon(small, panel):
    x, y, w, h = panel
    left, top = x + w - 62, y + h - 20
    roi = small[top:y + h + 1, left:x + w - 10]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype(np.float32)
    best = None
    for template in _CROSSES:
        scores = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, (xx, yy) = cv2.minMaxLoc(scores)
        if score < 0.71 or (best and score <= best[0]):
            continue
        mark = gray[yy:yy + 7, xx:xx + 7]
        if int(mark.max()) - int(mark.min()) >= 55:
            best = (score, left + xx + 3, top + yy + 3)
    if best is not None:
        return best[1:]
    return None


def _body(small):
    blue, green, red = cv2.split(small)
    teal = cv2.inRange(small, (38, 26, 0), (180, 160, 107))
    teal &= cv2.inRange(cv2.subtract(green, red), 20, 106)
    teal &= cv2.inRange(cv2.subtract(blue, green), 3, 65)
    teal = cv2.morphologyEx(teal, cv2.MORPH_CLOSE, _CLOSE)
    teal = cv2.morphologyEx(teal, cv2.MORPH_OPEN, _OPEN)
    contours, _ = cv2.findContours(teal, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in contours:
        panel = x, y, w, h = cv2.boundingRect(contour)
        if not (75 <= w <= 660 and 30 <= h <= 155 and w >= 1.7 * h):
            continue
        if cv2.contourArea(contour) < 0.50 * w * h:
            continue
        broad = np.flatnonzero(np.count_nonzero(teal[y:y + h, x:x + w], axis=1) >= 0.82 * w)
        if broad.size == 0:
            continue
        icon = _advance_icon(small, panel)
        if icon is None:
            continue
        icon_x, icon_y = icon
        # The speaker tab precedes the broad rows. Bright portrait pixels
        # outside the teal contour cannot become body strokes.
        left, top = x + 17, y + int(broad[0]) + 3
        # In the prompt rows a right portrait can shorten the visible panel,
        # even if the contour reaches farther right above the portrait.
        near_icon = teal[max(y, icon_y - 5):icon_y, x:x + w]
        lower_span = np.flatnonzero(np.any(near_icon, axis=0))
        if lower_span.size == 0:
            continue
        right, bottom = x + int(lower_span[-1]) - 7, y + h - 2
        if top >= bottom or left >= right:
            continue
        white = cv2.inRange(small[top:bottom, left:right], (151, 151, 151), (255, 255, 255))
        support = np.zeros_like(white)
        cv2.drawContours(support, [contour], 0, 255, cv2.FILLED, offset=(-left, -top))
        white &= cv2.erode(support, _INSET)
        icon_top = max(top, icon_y - _ICON_RADIUS)
        icon_left = max(left, icon_x - _ICON_RADIUS)
        if icon_y + _ICON_RADIUS >= top:
            white[icon_top - top:icon_y + _ICON_RADIUS + 1 - top, icon_left - left:] = 0
        if cv2.countNonZero(white) < 20:
            continue
        tx, ty, tw, th = cv2.boundingRect(white)
        if th < 3 or tw < 4:
            continue
        text_right, text_bottom = left + tx + tw, top + ty + th
        crop_left, crop_top = max(left, left + tx - 5), max(top, top + ty - 5)
        crop_right, crop_bottom = min(right, text_right + 5), min(bottom, text_bottom + 5)
        # Prefer retaining all body strokes when choosing which side of the
        # icon limits rectangle padding.
        if text_right <= icon_left:
            crop_right = min(crop_right, icon_left)
        else:
            crop_bottom = min(crop_bottom, max(text_bottom, icon_top))
        box = (crop_left, crop_top, crop_right - crop_left, crop_bottom - crop_top)
        candidates.append((box, white[ty:ty + th, tx:tx + tw]))

    if len(candidates) == 1:
        return candidates[0]
    return None


class Tracker:
    """Supply a generation and optional body rectangle in source pixels."""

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
