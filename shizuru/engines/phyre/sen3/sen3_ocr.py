"""Bounded, asynchronous Windows OCR for the CS3 overlay attachment."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter_ns

from .sen3_ocr_alignment import japanese, localize, source_rows


WORKER = Path(__file__).resolve().parents[4] / ".local" / "cs3-ocr.exe"
MS = 1_000_000
AUTOMATIC_ATTEMPTS = 2
SUBTITLE_PURPOSE = "subtitle-area"
NATIVE_OPPORTUNITY_MS = 2000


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
    share_subtitle: bool = False
    row_bounds: dict | None = None
    hybrid_dialogue: bool = False

    def restrict_cells(self, cells, alignment):
        if self.row_bounds is None or not cells:
            return cells, alignment
        kept = []
        for cell in cells:
            bounds = self.row_bounds.get(cell.char_index)
            if (bounds and bounds[0] <= (cell.left + cell.right) / 2 < bounds[2]
                    and bounds[1] <= (cell.top + cell.bottom) / 2 < bounds[3]):
                kept.append(cell)
        return kept, alignment if kept else {**alignment, "state": "outside-description"}


def contains_center(box, other):
    x = (other.left + other.right) / 2
    y = (other.top + other.bottom) / 2
    return box.left <= x < box.right and box.top <= y < box.bottom


def subtitle_area(text, indices, cells, alignment):
    """Protect a padded band around OCR that corroborates the current dialogue."""
    if not cells or alignment.get("conflicting_rows") or alignment.get("alignment_budget_exhausted"):
        return None
    matched = {cell.char_index for cell in cells}
    rows = source_rows(text, indices)
    if not rows or len(matched) < max(3, (sum(map(len, rows)) + 1) // 2):
        return None
    anchored = [sum(japanese(token) and index in matched for token, index in row) for row in rows]
    missing = [i for i, row in enumerate(rows) if not any(index in matched for _, index in row)]
    if any(len(rows[i]) > 4 or not any(anchored[j] >= 5 for j in (i - 1, i + 1) if 0 <= j < len(rows))
           for i in missing):
        return None
    # A short authored line adjacent to a strong body anchor needs clearance even
    # when its OCR box could be a speaker label. No short match supplies an anchor.
    row_height = max(cell.bottom - cell.top for cell in cells)
    border = max(64, 2 * row_height)
    above = border + (1.5 * row_height if 0 in missing else 0)
    below = border + (1.5 * row_height if len(rows) - 1 in missing else 0)
    return {"left": 0, "top": max(0, min(cell.top for cell in cells) - above),
            "right": 1920, "bottom": min(1080, max(cell.bottom for cell in cells) + below)}


def acquire(args, current):
    if current is None:
        return subprocess.run(args, capture_output=True, timeout=2.5,
                              creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    if not current():
        return None
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as process:
        deadline = perf_counter_ns() + 2500 * MS
        try:
            while current():
                if perf_counter_ns() >= deadline:
                    raise subprocess.TimeoutExpired(args, 2.5)
                try:
                    stdout, stderr = process.communicate(timeout=.025)
                    return subprocess.CompletedProcess(args, process.returncode, stdout, stderr)
                except subprocess.TimeoutExpired:
                    continue
            return None
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()


def scan(job, *, capture_only=False, current=None):
    view = job.view
    width, height = view["Width"], view["Height"]
    args = (view["hwnd"], view["pid"], width, height, view["Dpi"], view["state"],
            "capture-only" if capture_only else "pixels" if job.retain else "geometry")
    try:
        process = acquire([WORKER, *map(str, args)], current)
        if process is None:
            return {"error": "stage-cancelled"}, [], b""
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
        placement = job.purpose == SUBTITLE_PURPOSE
        if placement or job.share_subtitle:
            # Reuse the Windows alignment and speaker-label check for placement.
            from .sen3_ocr_hybrid import localize_stage
            try:
                protected, evidence = localize_stage(job.text, job.indices,
                                                     {**frame, "crop": (0, 0, width, height)}, width, height)
                frame["subtitle_area"] = subtitle_area(job.text, job.indices, protected, evidence)
            except (KeyError, TypeError, ValueError, OverflowError):
                if placement:
                    raise
        if placement:
            cells, alignment = protected, evidence
        else:
            cells, alignment = localize(job.text, job.indices, frame, width, height)
        frame["alignment"] = {**alignment, "ms": (perf_counter_ns() - started) / MS}
        return frame, cells, pixels
    except FileNotFoundError:
        return {"error": "worker-not-built"}, [], b""
    except subprocess.TimeoutExpired:
        return {"error": "worker-timeout"}, [], b""
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {"error": "invalid-worker-output"}, [], b""


class _OcrSurface:
    def __init__(self, active, pid, viewport, lookup, controls, hybrid, dictionary_ocr, subtitle_placement):
        self.active = active
        self.pid = pid
        self.viewport = viewport
        self.lookup = lookup
        self.controls = controls
        self.dictionary_ocr = dictionary_ocr
        self.subtitle_placement = subtitle_placement
        self.subtitle_disabled = None
        self.hybrid = hybrid
        self.job = None
        self.disabled = None
        self.reset(None)

    def reset(self, capture_ns, *, row_bounds=None):
        self.capture_ns = int(capture_ns) if capture_ns else None
        self.row_bounds = row_bounds
        self.bound_ns = None
        self.native = "pending"
        self.selected = {}
        self.complete_geometry = False
        self.retained = False
        self.attempts = 0
        self.retry_at = 0
        self.subtitle_attempts = 0
        self.subtitle_retry_at = 0
        self.subtitle_ready = False
        self.subtitle_revision = 0
        view = self.viewport.latest(self.pid)
        self.used_gesture = view["ocr_gesture"] if view else 0

    def interrupt(self, retired_ns):
        if self.job is not None and self.job.retired_ns is None:
            self.job.retired_ns = retired_ns

    def retire(self, retired_ns):
        self.interrupt(retired_ns)
        self.reset(None)

    def should_preserve_position(self):
        return bool(self.selected or (self.job and self.job.purpose != SUBTITLE_PURPOSE and
                                      self.job.page == self.active.page_id))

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

    def job_current(self, job):
        if job.retired_ns is not None or job.page != self.active.page_id:
            return False
        view = self.current_view()
        return bool(view and (view["epoch"], view["hwnd"]) == (job.view["epoch"], job.view["hwnd"]) and
                    (not job.bound or self.bound_ns is not None) and
                    (self.native != "qualified" or job.purpose == "native-control") and
                    (job.purpose != SUBTITLE_PURPOSE or (self.subtitle_requested(view) and
                                                         not self.lookup_requested(view))))

    def hybrid_dialogue(self):
        # Other surfaces supply row bounds. System notices have independent
        # projection and subtitle rules, including the trailing-color case.
        return (self.hybrid and self.row_bounds is None and self.active.system_reading is None and
                not self.active.system_plan and self.active.notice_plan is None)

    def dictionary_job(self, view, now):
        recorder = self.active.specimens
        purpose = "fallback"
        if self.native == "qualified":
            if self.attempts or not recorder or self.controls <= 0:
                return
            purpose = "native-control"
        requested = self.lookup_requested(view)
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
        return Job(self.active.page_id, self.active.position_revision, view, now, self.attempts, purpose,
                   recorder is not None and not self.retained, self.bound_ns is not None, text, indices,
                   share_subtitle=self.subtitle_placement and self.bound_ns is not None and self.native != "qualified",
                   row_bounds=self.row_bounds,
                   hybrid_dialogue=bool(requested and purpose != "native-control" and self.hybrid_dialogue()))

    def lookup_requested(self, view):
        return self.dictionary_ocr and not self.disabled and self.lookup and view["shift"] and self.bound_ns

    def subtitle_job(self, view, now):
        # A reading-only system page can fail geometry before the text
        # finishes revealing. Reserve its existing retry for a later frame.
        system_retry = self.subtitle_attempts and self.active.system_reading in (
            "separator-color", "separator-1C", "inline-color", "trailing-color")
        settle = NATIVE_OPPORTUNITY_MS if self.native == "pending" or system_retry else 450
        if (not self.subtitle_requested(view) or self.subtitle_disabled or self.subtitle_ready or
                self.native == "qualified" or not self.bound_ns or self.lookup_requested(view) or
                self.subtitle_attempts >= AUTOMATIC_ATTEMPTS or
                now < max(self.capture_ns + settle * MS, self.bound_ns + 100 * MS, self.subtitle_retry_at)):
            return None
        self.subtitle_attempts += 1
        text, indices = self.active.projection
        return Job(self.active.page_id, 0, view, now, self.subtitle_attempts, SUBTITLE_PURPOSE,
                   False, True, text, indices, hybrid_dialogue=self.hybrid_dialogue())

    def subtitle_requested(self, view):
        return (view.get("subtitle_session") == self.active.session_id and
                view.get("subtitle_page") == self.active.page_id)

    def neural_dictionary_area(self, job, view, frame, cells):
        if (not self.hybrid or self.subtitle_ready or not self.subtitle_requested(view) or
                not self.lookup_requested(job.view) or job.revision != self.active.position_revision or
                frame.get("error") or frame.get("geometry") != "ctc-estimate"):
            return None
        if job.hybrid_dialogue and job.attempt > 1 and frame.get("placement_provider") == "pp-ocrv5-mobile":
            # The scanner checked the complete proposal against Windows
            # observations on this frame before returning the band.
            return frame.get("subtitle_area")
        # The trailing-color notice can reuse only a published full PP row.
        # Punctuation may have no token, so verify all projected indices.
        alignment = frame.get("alignment", {})
        if (self.active.system_reading != "trailing-color" or alignment.get("state") != "localized" or
                alignment.get("matched_rows") != 1 or alignment.get("speaker_cells_withheld") or
                "\n" in job.text or alignment.get("projected_tokens") != len(cells)):
            return None
        expected = [index for row in source_rows(job.text, job.indices) for _, index in row]
        if [cell.char_index for cell in cells] != expected:
            return None
        return subtitle_area(job.text, job.indices, cells, alignment)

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
        if job.purpose == SUBTITLE_PURPOSE:
            self.complete_subtitle(job, frame, cells, current=current and self.subtitle_requested(view))
            return
        if job.row_bounds is not None and cells:
            cells, frame["alignment"] = job.restrict_cells(cells, frame.get("alignment", {}))
        reason = frame.get("error", frame.get("alignment", {}).get("state", "no-reliable-match"))
        if not current:
            disposition = "stale"
        elif self.native == "qualified" or job.purpose == "native-control":
            disposition = "native-preferred"
        elif not job.bound or not self.bound_ns:
            disposition = "unbound"
        else:
            disposition = self.apply_localization(job, frame, cells)
            if job.share_subtitle and frame.get("placement_provider", frame.get("provider")) == "pp-ocrv5-mobile":
                if disposition == "published" and (area := self.neural_dictionary_area(job, view, frame, cells)):
                    self.publish_subtitle(job, frame, area, "localized", source="dictionary-pp-ocrv5-mobile")
            elif job.share_subtitle and (area := frame.get("subtitle_area")):
                self.publish_subtitle(job, frame, area, "localized", source="dictionary-windows")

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

    def complete_subtitle(self, job, frame, cells, *, current):
        error = frame.get("error")
        if error in {"worker-not-built", "japanese-ocr-unavailable"}:
            self.subtitle_disabled = error
        if not current or self.native == "qualified" or not self.bound_ns:
            return
        if error == "stage-cancelled":
            self.subtitle_attempts -= 1
            return
        if frame.get("provider") == "pp-ocrv5-mobile":
            if (not job.hybrid_dialogue or job.attempt <= 1 or error or
                    frame.get("placement_provider") != "pp-ocrv5-mobile"):
                return
            area = frame.get("subtitle_area")
            source = "pp-ocrv5-mobile"
        else:
            area = frame.get("subtitle_area") if "subtitle_area" in frame else subtitle_area(
                job.text, job.indices, cells, frame.get("alignment", {}))
            source = "windows-ocr"
        self.subtitle_retry_at = perf_counter_ns() + 500 * MS
        self.publish_subtitle(job, frame, area, error or ("localized" if area else "no-reliable-area"), source=source)

    def publish_subtitle(self, job, frame, area, reason, *, source="windows-ocr"):
        self.subtitle_ready = area is not None
        self.subtitle_revision += 1
        self.active.emit({"type": SUBTITLE_PURPOSE, "session_id": self.active.session_id, "page_id": job.page,
                          "viewport_epoch": job.view["epoch"], "attempt": job.attempt,
                          "area_revision": self.subtitle_revision, "area": area, "source": source, "reason": reason,
                          "stage": frame.get("placement_stage", "full-client"),
                          "started_after_ms": (job.started - self.capture_ns) / MS,
                          **{key: frame[key] for key in ("capture_ms", "hybrid_decisions") if key in frame},
                          "total_ms": (perf_counter_ns() - job.started) / MS})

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


class OcrFallback(_OcrSurface):
    """Serialize all surfaces on the same capture worker and optional OCR models."""

    def __init__(self, active, pid, viewport, lookup, controls, *, worker=scan, hybrid=False,
                 dictionary_ocr=True, subtitle_placement=False):
        super().__init__(active, pid, viewport, lookup, controls, hybrid, dictionary_ocr, subtitle_placement)
        for description in (active.notebook, active.battle):
            if description is not None:
                description.ocr = self.lookup_surface(description)
        self.subtitle_worker = (lambda job: scan(job, current=lambda: self.stage_current(job))) if worker is scan else worker
        self.closing = False
        self.scanner = None
        if hybrid or subtitle_placement:
            from .sen3_ocr_hybrid import HybridScanner
            self.scanner = HybridScanner(WORKER, self.stage_current)
        self.worker = self.scanner if hybrid else worker
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cs3-ocr")
        self.future = None
        self.running = None

    def lookup_surface(self, source):
        return _OcrSurface(source, self.pid, self.viewport, self.lookup, 0, self.hybrid,
                           self.dictionary_ocr, subtitle_placement=False)

    def current_surfaces(self):
        # A selected VM strip uses audited cells only. Both surfaces cover
        # any older dialogue or menu and must not schedule dictionary OCR.
        if self.active.vm is not None and self.active.vm.occurrence is not None:
            return ()
        if self.active.quest is not None and self.active.quest.occurrence is not None:
            return ()
        for description in (self.active.notebook, self.active.battle):
            if description is not None and description.page_id is not None and description.ocr.current_view():
                return (description.ocr,)
        for display in (self.active.book, self.active.profile):
            blocks = display.blocks if display is not None else ()
            if blocks and blocks[0].ocr.current_view():
                return tuple(block.ocr for block in blocks)
        return (self,)

    def interrupt_obsolete(self, stamp):
        if self.running is not None and self.running not in self.current_surfaces():
            self.running.interrupt(stamp)

    def stage_current(self, job):
        return (not self.closing and self.running in self.current_surfaces() and
                self.running.job is job and self.running.job_current(job))

    def poll(self, *, closing=False):
        if self.future and self.future.done():
            self.running.complete(*self.future.result(), closing=closing)
            self.running.job = self.future = self.running = None
        if closing or self.future:
            return
        now = perf_counter_ns()
        # Give each visible block its first scan before retrying any of them.
        for surface in sorted(self.current_surfaces(), key=lambda item: item.attempts):
            view = surface.current_view() if surface.capture_ns else None
            if not view:
                continue
            job = surface.dictionary_job(view, now) if surface.dictionary_ocr and not surface.disabled else None
            if job is None and surface.subtitle_placement:
                job = surface.subtitle_job(view, now)
            if job is None:
                continue
            self.running = surface
            surface.job = job
            worker = self.worker
            if job.purpose == SUBTITLE_PURPOSE:
                worker = self.subtitle_worker
                if job.attempt > 1 and self.scanner and self.scanner.panel_installed:
                    worker = self.scanner
            self.future = self.pool.submit(worker, job)
            return

    def close(self):
        self.closing = True
        self.pool.shutdown(cancel_futures=True)
        if self.scanner is not None:
            self.scanner.close()
        if self.future is not None and not self.future.cancelled():
            self.poll(closing=True)
