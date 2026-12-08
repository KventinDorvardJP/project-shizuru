"""Bounded, asynchronous Windows OCR for the CS3 overlay attachment."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter_ns

from .sen3_ocr_alignment import localize


WORKER = Path(__file__).resolve().parents[1] / ".local" / "cs3-ocr.exe"
MS = 1_000_000
AUTOMATIC_ATTEMPTS = 2


@dataclass
class Job:
    page: int
    revision: int
    view: dict
    started: int
    attempt: int
    purpose: str
    retain: bool
    bound: bool
    text: str
    indices: list
    retired_ns: int | None = None


def contains_center(box, other):
    x = (other.left + other.right) / 2
    y = (other.top + other.bottom) / 2
    return box.left <= x < box.right and box.top <= y < box.bottom


def scan(job, *, capture_only=False):
    view = job.view
    width, height = view["Width"], view["Height"]
    args = (view["hwnd"], view["pid"], width, height, view["Dpi"], view["state"],
            "capture-only" if capture_only else "pixels" if job.retain else "geometry")
    try:
        process = subprocess.run([WORKER, *map(str, args)], capture_output=True, timeout=2.5,
                                 creationflags=subprocess.CREATE_NO_WINDOW, check=False)
        if process.returncode:
            return {"error": "capture-failed", "worker_error": process.stderr[:100].decode("ascii", "replace").strip()}, [], b""
        head, _, pixels = process.stdout.partition(b"\n")
        if len(head) > 256 * 1024 or len(pixels) != (width * height * 4 if capture_only or job.retain else 0):
            return {"error": "invalid-worker-output"}, [], b""
        frame = json.loads(head)
        stamp, dequeued = (int(frame[key]) for key in ("compositor_ns", "dequeued_ns"))
        # WGC can stamp a frame with its compositor presentation slot, a few
        # milliseconds ahead of dequeue. #10 measured this on its paint fixture.
        if not (job.started <= stamp <= dequeued + 50 * MS and job.started <= dequeued <= perf_counter_ns()):
            return {"error": "invalid-compositor-time"}, [], b""
        if capture_only and frame.get("capture_only") is not True:
            return {"error": "capture-helper-needs-rebuild"}, [], b""
        if capture_only or "error" in frame:
            return frame, [], pixels
        started = perf_counter_ns()
        cells, alignment = localize(job.text, job.indices, frame, width, height)
        frame["alignment"] = {**alignment, "ms": (perf_counter_ns() - started) / MS}
        return frame, cells, pixels
    except FileNotFoundError:
        return {"error": "worker-not-built"}, [], b""
    except subprocess.TimeoutExpired:
        return {"error": "worker-timeout"}, [], b""
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {"error": "invalid-worker-output"}, [], b""


class OcrFallback:
    def __init__(self, active, pid, viewport, lookup, controls, *, worker=scan, hybrid=False):
        self.active = active
        self.pid = pid
        self.viewport = viewport
        self.lookup = lookup
        self.controls = controls
        self.closing = False
        if hybrid:
            from .sen3_ocr_hybrid import HybridScanner
            worker = HybridScanner(WORKER, self.stage_current)
        self.worker = worker
        self.hybrid = hybrid
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cs3-ocr")
        self.job = self.future = None
        self.disabled = None
        self.reset(None)

    def reset(self, capture_ns):
        self.capture_ns = int(capture_ns) if capture_ns else None
        self.bound_ns = None
        self.native = "pending"
        self.selected = {}
        self.complete_geometry = False
        self.retained = False
        self.attempts = 0
        self.retry_at = 0
        view = self.viewport.latest(self.pid)
        self.used_gesture = view["ocr_gesture"] if view else 0

    def retire(self, retired_ns):
        if self.job is not None and self.job.page == self.active.page_id:
            self.job.retired_ns = retired_ns
        self.reset(None)

    def should_preserve_position(self):
        return bool(self.selected or (self.job and self.job.page == self.active.page_id))

    def current_view(self):
        view = self.viewport.latest(self.pid)
        captured = self.capture_ns
        if not (view and view["full_client"] and view["hwnd"] and captured
                and captured > int(view["epoch_ns"])):
            return None
        layout = (view["state"], view["Width"], view["Height"])
        if layout in (("windowed", 1280, 720), ("windowed", 1920, 1080), ("fullscreen-window", 1920, 1080)):
            return view
        return None

    def stage_current(self, job):
        if self.closing or job.retired_ns is not None or job.page != self.active.page_id:
            return False
        view = self.current_view()
        return bool(view and (view["epoch"], view["hwnd"]) == (job.view["epoch"], job.view["hwnd"]) and
                    (self.native != "qualified" or job.purpose == "native-control"))

    def poll(self, *, closing=False):
        if self.future and self.future.done():
            self.complete(*self.future.result(), closing=closing)
            self.future = self.job = None
        if closing or self.future or self.disabled or not self.capture_ns:
            return
        view = self.current_view()
        if not view:
            return
        now = perf_counter_ns()
        recorder = self.active.specimens
        purpose = "fallback"
        if self.native == "qualified":
            if self.attempts or not recorder or self.controls <= 0:
                return
            purpose = "native-control"
        requested = self.lookup and view["shift"] and self.bound_ns
        gesture = view["ocr_gesture"]
        if purpose == "fallback" and not (requested or
                (recorder and (self.native == "failed" or self.bound_ns and now >= self.capture_ns + 1800 * MS))):
            return
        if purpose == "fallback":
            if self.complete_geometry:
                return
            if self.attempts >= AUTOMATIC_ATTEMPTS:
                if not requested or gesture <= self.used_gesture:
                    return
                purpose = "lookup-retry"
        settling = 120 if requested or purpose == "native-control" else 400
        if now < max(self.capture_ns + settling * MS, self.retry_at):
            return
        if purpose == "native-control":
            self.controls -= 1
        if requested:
            self.used_gesture = gesture
        self.attempts += 1
        self.active.position_revision += 1
        text, indices = self.active.projection
        self.job = Job(self.active.page_id, self.active.position_revision, view, now, self.attempts, purpose,
                       recorder is not None and not self.retained, self.bound_ns is not None, text, indices)
        self.future = self.pool.submit(self.worker, self.job)

    def complete(self, frame, cells, pixels, *, closing):
        job = self.job
        view = self.current_view()
        current = (not closing and job.retired_ns is None and job.page == self.active.page_id and view and
                   view["epoch"] == job.view["epoch"] and view["hwnd"] == job.view["hwnd"])
        if job.retired_ns is not None and int(frame.get("compositor_ns", 0)) >= job.retired_ns:
            frame, cells, pixels = {"error": "frame-after-retirement"}, [], b""
        epoch_end = self.viewport.first_change(job.view)
        if "compositor_ns" in frame and epoch_end is not None and int(frame["compositor_ns"]) >= epoch_end:
            frame, cells, pixels = {"error": "frame-after-viewport-change"}, [], b""
        reason = frame.get("error", frame.get("alignment", {}).get("state", "no-reliable-match"))
        if not current:
            disposition = "stale"
        elif self.native == "qualified" or job.purpose == "native-control":
            disposition = "native-preferred"
        elif not job.bound or not self.bound_ns:
            disposition = "unbound"
        else:
            disposition = self.apply_localization(job, frame, cells)

        if current:
            self.retained |= bool(pixels)
            # One retry for reveal, occlusion, or an initially unbound evidence frame.
            self.retry_at = perf_counter_ns() + 400 * MS
        if reason in {"worker-not-built", "capture-helper-needs-rebuild"} or (
                reason == "japanese-ocr-unavailable" and not self.hybrid):
            self.disabled = reason
        summary = {"type": "position-ocr", "page_id": job.page, "session_id": self.active.session_id,
                   "viewport_epoch": job.view["epoch"], "position_revision": job.revision, "attempt": job.attempt,
                   "purpose": job.purpose, "disposition": disposition, "reason": reason,
                   "cell_count": len(cells), "total_ms": (perf_counter_ns() - job.started) / MS,
                   **{key: frame[key] for key in ("compositor_ns", "recognition_ms", "readback_ms", "worker_error",
                                                  "capture_ms", "hybrid_decisions", "provider", "geometry") if key in frame}}
        self.active.emit(summary)
        if self.active.specimens:
            self.active.specimens.ocr(job.page, {**summary, "frame": frame, "cells": list(map(asdict, cells)),
                                                "viewport": {key: job.view[key] for key in (
                                                    "state", "epoch", "epoch_ns", "Width", "Height", "Dpi", "X", "Y")},
                                                "requested_qpc_ns": str(job.started), "binding_at_request": job.bound,
                                                "lookup_indices": job.indices}, pixels)

    def apply_localization(self, job, frame, cells):
        localized = {cell.char_index: cell for cell in cells}
        conflict = any(not (contains_center(self.selected[index], localized[index]) and
                            contains_center(localized[index], self.selected[index]))
                       for index in localized.keys() & self.selected.keys())
        if not conflict and not localized.keys() > self.selected.keys():
            return "no-improvement"
        # Positive evidence that cells moved supersedes the old snapshot. Only
        # the cells independently localized in this later frame remain eligible.
        self.selected = localized
        self.complete_geometry = len(cells) >= frame.get("alignment", {}).get("projected_tokens", len(job.text))
        self.active.publish("sampled", cells, position_revision=job.revision, position_source="ocr",
                            dismissal_bound=True, viewport_epoch=job.view["epoch"],
                            lookup_text=job.text, lookup_indices=job.indices,
                            **{key: frame[key] for key in ("provider", "geometry") if key in frame})
        return "geometry-replaced" if conflict else "published"

    def close(self):
        self.closing = True
        self.pool.shutdown(cancel_futures=True)
        if self.hybrid:
            self.worker.close()
        if self.future is not None and not self.future.cancelled():
            self.poll(closing=True)
