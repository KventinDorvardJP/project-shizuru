"""Offline issue #15 adapters. Each accepts a contiguous, physical BGRA crop."""

import json
import math
import struct
import subprocess
from time import perf_counter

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


class Windows:
    def __init__(self, exe):
        self.worker = subprocess.Popen([str(exe), "--stream"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        if self.worker.stdout.readline().strip() != b"ready":
            raise RuntimeError("Windows OCR worker failed to initialize")

    def __call__(self, image):
        height, width = image.shape[:2]
        self.worker.stdin.write(struct.pack("<II", width, height))
        self.worker.stdin.write(memoryview(image).cast("B"))
        self.worker.stdin.flush()
        frame = json.loads(self.worker.stdout.readline())
        return {"words": frame}, frame["recognition_ms"]

    def close(self):
        self.worker.stdin.close()
        self.worker.stdout.close()
        if self.worker.wait(timeout=10):
            raise RuntimeError("Windows OCR worker failed")


class Tesseract:
    def __init__(self, model_dir):
        import tesserocr as tess

        self.tess = tess
        self.api = tess.PyTessBaseAPI(path=str(model_dir), lang="jpn", oem=tess.OEM.LSTM_ONLY,
                                      psm=tess.PSM.SPARSE_TEXT)

    def __call__(self, image):
        gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        h, w = gray.shape
        self.api.SetImageBytes(gray.tobytes(), w, h, 1, w)
        self.api.SetSourceResolution(96)
        started = perf_counter()
        self.api.Recognize()
        recognition_ms = 1000 * (perf_counter() - started)
        level = self.tess.RIL
        it = self.api.GetIterator()
        lines = []
        if it and not it.Empty(level.SYMBOL):
            while True:
                if not lines or it.IsAtBeginningOf(level.TEXTLINE):
                    lines.append([])
                text = it.GetUTF8Text(level.SYMBOL)
                bounds = it.BoundingBox(level.SYMBOL)
                if text and bounds:
                    x, y, right, bottom = bounds
                    lines[-1].append([text, x, y, right-x, bottom-y])
                if not it.Next(level.SYMBOL):
                    break
        self.api.Clear()
        return {"symbols": {"lines": lines, "angle": None}}, recognition_ms

    def close(self):
        self.api.End()


def ink_row(image, text, quad, estimates):
    """Use CTC centers as seeds. Cut only at measured background columns."""
    if not (3 <= len(text) == len(estimates) <= 160) or any(s[0] != c for s, c in zip(estimates, text)):
        return []
    quad = np.asarray(quad)
    if abs(quad[0, 1] - quad[1, 1]) > 0.10 * max(1, quad[1, 0] - quad[0, 0]):
        return []
    height, width = image.shape[:2]
    x, y = np.maximum(0, np.floor(quad.min(axis=0)).astype(int))
    end_x, end_y = np.minimum([width, height], np.ceil(quad.max(axis=0)).astype(int))
    if end_x <= x or end_y <= y:
        return []
    ink = cv2.inRange(image[y:end_y, x:end_x], (170, 170, 170), (255, 255, 255))
    occupied = np.any(ink, axis=0)
    centers = [word[1] + word[3]/2 - x for word in estimates]
    cuts = [0]
    for left, right in zip(centers, centers[1:]):
        pitch = right - left
        if pitch <= 0:
            return []
        mid = (left + right)/2
        lo, hi = max(cuts[-1]+1, math.ceil(mid-.24*pitch)), min(len(occupied), math.floor(mid+.24*pitch)+1)
        gaps = np.flatnonzero(~occupied[lo:hi]) + lo
        if not len(gaps):
            return []
        cuts.append(int(gaps[np.argmin(abs(gaps-mid))]))
    cuts.append(len(occupied))
    words = []
    for char, center, left, right in zip(text, centers, cuts[:-1], cuts[1:], strict=True):
        ys, xs = np.nonzero(ink[:, left:right])
        if not len(xs):
            return []
        lo, hi = left + int(xs.min()), left + int(xs.max()) + 1
        if abs((lo+hi)/2-center) > .4 * (right-left):
            return []
        top, bottom = int(ys.min()), int(ys.max())+1
        words.append([char, int(x)+lo, int(y)+top, hi-lo, bottom-top])
    return words


class PaddleMobile:
    def __init__(self, model_dir, capped=False):
        from rapidocr import OCRVersion, RapidOCR

        self.capped = capped
        self.engine = RapidOCR(params={
            "Global.use_cls": False, "Global.log_level": "error",
            "Global.return_word_box": True, "Global.return_single_char_box": True,
            "Det.ocr_version": OCRVersion.PPOCRV5, "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Det.model_path": str(model_dir / "ch_PP-OCRv5_det_mobile.onnx"),
            "Rec.model_path": str(model_dir / "ch_PP-OCRv5_rec_mobile.onnx"),
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            **({"Global.max_side_len": 960, "Det.limit_type": "max"} if capped else {}),
        })

    @staticmethod
    def extent(text, quad):
        coords = np.asarray(quad)
        x, y = coords.min(axis=0).tolist()
        right, bottom = coords.max(axis=0).tolist()
        return [text, x, y, right-x, bottom-y]

    def __call__(self, image):
        bgr = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
        started = perf_counter()
        result = self.engine(bgr)
        recognition_ms = 1000 * (perf_counter() - started)
        lines, estimates, ink = [], [], []
        if result.txts:
            for text, quad in zip(result.txts, result.boxes, strict=True):
                lines.append([self.extent(text, quad)])
            for words in result.word_results:
                estimates.append([self.extent(text, quad) for text, _, quad in words])
            if self.capped and len(estimates) == len(lines):
                for text, quad, row in zip(result.txts, result.boxes, estimates, strict=True):
                    if measured := ink_row(bgr, text, quad, row):
                        ink.append(measured)
        # Both geometries use the original crop coordinate system. CTC columns
        # and average widths estimate positions; they do not segment glyph ink.
        frames = {"line": {"lines": lines, "angle": None},
                  "ctc-estimate": {"lines": estimates, "angle": None}}
        if self.capped:
            frames["ink"] = {"lines": ink, "angle": None}
        return frames, recognition_ms
