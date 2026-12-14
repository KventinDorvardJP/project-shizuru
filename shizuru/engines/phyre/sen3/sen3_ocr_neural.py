"""Isolated optional CPU worker for the issue #15 PP-OCRv5 configuration."""

import ctypes
import hashlib
import json
import os
import struct
import sys
from ctypes import wintypes
from importlib.metadata import version
from pathlib import Path
from threading import Thread
from time import perf_counter, process_time


MODELS = {
    "det": "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae",
    "rec": "5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5",
}
MAX_RESPONSE = 64 * 1024


def watch_parent(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    if not (parent := kernel.OpenProcess(0x100000, False, pid)):
        raise OSError("cannot track OCR host")

    def wait():
        kernel.WaitForSingleObject(parent, 0xFFFFFFFF)
        os._exit(0)

    Thread(target=wait, daemon=True).start()


def load_engine(directory):
    paths = {}
    for task, digest in MODELS.items():
        path = directory / f"ch_PP-OCRv5_{task}_mobile.onnx"
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("model-integrity-failed")
        paths[task] = path
    if (version("rapidocr"), version("onnxruntime")) != ("3.8.4", "1.32.0"):
        raise ValueError("provider-version-mismatch")
    from rapidocr import OCRVersion, RapidOCR

    return RapidOCR(params={
        "Global.use_cls": False, "Global.log_level": "error", "Global.max_side_len": 960,
        "Global.return_word_box": True, "Global.return_single_char_box": True,
        "Det.limit_type": "max", "Det.ocr_version": OCRVersion.PPOCRV5, "Rec.ocr_version": OCRVersion.PPOCRV5,
        "Det.model_path": str(paths["det"]), "Rec.model_path": str(paths["rec"]),
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    })


def recognize(engine, image, cv2, np):
    bgr = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    started = perf_counter()
    result = engine(bgr)
    recognition_ms = (perf_counter() - started) * 1000

    def extent(text, quad):
        coords = np.asarray(quad)
        x, y = coords.min(axis=0).tolist()
        right, bottom = coords.max(axis=0).tolist()
        return [text, x, y, right - x, bottom - y]

    lines, quads = [], []
    if result.txts:
        lines = [[extent(text, quad) for text, _, quad in row] for row in result.word_results]
        quads = result.boxes.tolist()
    return {"lines": lines, "line_quads": quads, "angle": None, "recognition_ms": recognition_ms,
            "long_side_cap": 960}


def serve(directory):
    import cv2
    import numpy as np
    import psutil

    from .sen3_ocr_panel import panel_crop

    cv2.setNumThreads(1)
    process = psutil.Process()
    engine = error = None
    source, sink = sys.stdin.buffer, sys.stdout.buffer
    while header := source.read(12):
        command, width, height = struct.unpack("<III", header)
        if command not in (1, 2) or (width, height) not in ((1280, 720), (1920, 1080)):
            return 2
        pixels = source.read(width * height * 4)
        if len(pixels) != width * height * 4:
            return 2
        image = np.frombuffer(pixels, np.uint8).reshape(height, width, 4)
        cpu = process_time()
        if command == 1:
            result = {"box": panel_crop(image)}
        else:
            init_ms = None
            if engine is None and error is None:
                started = perf_counter()
                try:
                    engine = load_engine(directory)
                except FileNotFoundError:
                    error = "models-missing"
                except ValueError as failure:
                    error = str(failure) if str(failure) in {"model-integrity-failed", "provider-version-mismatch"} else "model-init-failed"
                except Exception:
                    error = "model-init-failed"
                init_ms = (perf_counter() - started) * 1000
            try:
                result = {"error": error} if error else recognize(engine, image, cv2, np)
            except Exception:
                # End this worker after reporting the failed inference. A later
                # attempt can start a fresh model without affecting Windows OCR.
                result = {"error": "neural-inference-failed"}
            if init_ms is not None:
                result["init_ms"] = init_ms
        result.update(cpu_ms=(process_time() - cpu) * 1000, rss_mib=process.memory_info().rss / 2**20)
        encoded = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(encoded) > MAX_RESPONSE:
            encoded = b'{"error":"provider-output-too-large"}'
        sink.write(encoded + b"\n")
        sink.flush()
        if result.get("error") == "neural-inference-failed":
            return 1
    return 0


if __name__ == "__main__":
    host = int(sys.argv[1])
    watch_parent(host)
    # Windows venvs can interpose a launcher. A timed-out request kills the
    # launcher, so the actual interpreter must also watch that process.
    if (parent := os.getppid()) != host:
        watch_parent(parent)
    raise SystemExit(serve(Path(sys.argv[2])))
