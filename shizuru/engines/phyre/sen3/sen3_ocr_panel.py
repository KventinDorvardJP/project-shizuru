"""Teal dialogue panel detector validated in issue #15."""

import math

import cv2
import numpy as np


def panel_crop(bgra):
    """Find white lettering next to a dark teal panel, anywhere in the client."""
    height, width = bgra.shape[:2]
    scale = width / 960
    small = cv2.resize(bgra[:, :, :3], (960, round(height / scale)), interpolation=cv2.INTER_AREA)
    blue, green, red = cv2.split(small)
    panel = cv2.inRange(small, (45, 32, 0), (180, 160, 100))
    panel &= cv2.inRange(cv2.subtract(green, red), 23, 100)
    panel &= cv2.inRange(cv2.subtract(blue, green), 3, 65)
    # A stroke may cover the panel color. Require a neighborhood of panel
    # pixels before looking for bright strokes, then join adjacent characters.
    panel = cv2.morphologyEx(panel, cv2.MORPH_CLOSE, np.ones((9, 11), np.uint8))
    panel = cv2.morphologyEx(panel, cv2.MORPH_OPEN, np.ones((7, 13), np.uint8))
    white = cv2.inRange(small, (165, 165, 165), (255, 255, 255)) & panel
    rows = cv2.morphologyEx(white, cv2.MORPH_CLOSE, np.ones((5, 15), np.uint8))
    contours, _ = cv2.findContours(rows, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mask = np.zeros_like(panel)
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if 24 <= w and 6 <= h <= 23 and w >= 2 * h:
            mask[y:y+h, x:x+w] = 255
    groups = cv2.dilate(mask, np.ones((17, 23), np.uint8))
    contours, _ = cv2.findContours(groups, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        weight = cv2.countNonZero(white[y:y+h, x:x+w] & mask[y:y+h, x:x+w])
        if weight >= 30:
            candidates.append((weight, x, y, w, h))
    if not candidates:
        return None
    _, x, y, w, h = max(candidates)
    left, top = max(0, math.floor((x-4)*scale)), max(0, math.floor((y-2)*scale))
    right, bottom = min(width, math.ceil((x+w+4)*scale)), min(height, math.ceil((y+h+2)*scale))
    return (left, top, right-left, bottom-top)
