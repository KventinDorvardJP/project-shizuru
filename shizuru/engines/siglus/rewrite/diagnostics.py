"""Opt-in, per-attachment Rewrite+ native character diagnostics."""

import json
import struct
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from threading import Condition, Thread
from time import get_clock_info, perf_counter, time_ns

from shizuru.capture import status
from . import rewrite
from .bitmap import bitmap

PRESENTER = Path(__file__).resolve().parents[4] / "overlay/native/bin/Release/net10.0-windows/Presenter.exe"
MAX_AGE_MS = 300
# Windows CPython 3.12 wall time can be coarser than the script's Date.now().
CLOCK_TICK_MS = ceil(get_clock_info("time").resolution * 1000)


def positioning_source(*, english=False):
    script = rewrite.SCRIPT
    files = ["positioning.js", script.name]
    if english:
        files.insert(0, "identity.js")
    return "\n".join(script.with_name(name).read_text(encoding="utf-8") for name in files)


def checked_cells(cells, count, width, height):
    # Ordinary horizontal bodies have one cell per captured code point,
    # including spaces. Wrapping and indentation introduce no extra indices.
    if not isinstance(cells, list) or not 0 < count == len(cells) <= 128:
        return None
    result = []
    top, right, bottom = -1, 0, 0
    for expected, cell in enumerate(cells):
        if not isinstance(cell, dict):
            return None
        values = tuple(cell.get(key) for key in ("index", "x", "y", "width", "height"))
        index, x, y, w, h = values
        if (not all(type(n) is int for n in values) or index != expected or
                not (0 <= x < x + w <= width and 0 <= y < y + h <= height)):
            return None
        if (y == top and x < right) or (y != top and y < bottom):
            return None
        top, right, bottom = y, x + w, max(bottom, y + h)
        result.append((x, y, w, h))
    return tuple(result)


@dataclass
class Page:
    number: int
    at: int
    text: str = ""
    cells: tuple = ()
    expires: float = 0

    @property
    def count(self):
        return len(self.text)


class Diagnostics:
    """One capture session and one presenter. Never reuse a retired occurrence."""

    def __init__(self, pid, *, revision=1, publish=None):
        self.pid = pid
        self.revision = revision
        self.publish = publish
        self.changed = Condition()
        self.closed = False
        self.epoch = 0
        self.view = None
        self.last_page = 0
        self.page = None

    def _retire(self, reason):
        page, self.page = self.page, None
        if page is not None:
            self.changed.notify_all()
            if self.publish:
                self.publish("invalidated", page, self.epoch, reason=reason)
            else:
                action = "clear" if page.cells else "skip"
                status(f"rewrite: p{page.number} {action} ({reason})")

    def clear(self, reason="session ended"):
        with self.changed:
            if self.closed:
                return
            self.closed = True
            self._retire(reason)
            self.changed.notify_all()
            if reason != "session ended":
                status(f"rewrite: {reason}. Console capture continues.")

    def viewport(self, snapshot):
        # A move within the same monitor preserves the epoch. Tracker moves
        # the window, conceals on epoch changes and rechecks epoch at Present.
        if snapshot["pid"] != self.pid:
            return
        epoch = snapshot["epoch"]
        hwnd, width, height = int(snapshot["hwnd"]), snapshot["Width"], snapshot["Height"]
        usable = (snapshot["State"] in ("windowed", "fullscreen-window") and hwnd > 0 and
                  (width, height) in ((1280, 720), (1920, 1080)))
        with self.changed:
            if self.closed or epoch <= self.epoch:
                return
            # The dedicated bitmap presenter always uses revision 1. Electron
            # reuses its presenter, with a new target revision per attachment.
            if self.revision is None:
                self.revision = snapshot["revision"]
            if snapshot["revision"] != self.revision:
                return
            self._retire("viewport changed")
            self.epoch = epoch
            self.view = (hwnd, width, height) if usable else None
            # Require entry strictly after receipt, even if a focus loss and
            # regain raced an old start in the independent Frida queue.
            self.since = time_ns() // 1_000_000 + CLOCK_TICK_MS
            state = f"{width}x{height}" if usable else f"unavailable ({snapshot['State']} {width}x{height})"
            mode = "overlay" if self.publish else "indices"
            status(f"rewrite: {mode} viewport {state}, epoch {epoch}")

    def _expire(self):
        if self.page and self.page.cells and perf_counter() >= self.page.expires:
            self._retire("expired")

    def monitor_expiry(self):
        """Enforce the same deadline when Electron replaces the bitmap worker."""
        with self.changed:
            while not self.closed:
                self._expire()
                page = self.page
                self.changed.wait(page.expires - perf_counter() if page and page.cells else None)

    def handle(self, event):
        if event.get("game") != rewrite.GAME_ID:
            return
        kind = event.get("type")
        if kind == "rewrite-unavailable":
            self.clear("native positioning unavailable")
            return
        if kind not in ("rewrite-start", "dialogue", "rewrite-map", "rewrite-clear"):
            return
        number, at = event.get("page"), event.get("at")
        with self.changed:
            if self.closed or type(number) is not int or number <= 0 or number < self.last_page:
                return
            self._expire()
            now = time_ns() // 1_000_000
            fresh = type(at) is int and -CLOCK_TICK_MS <= now - at < MAX_AGE_MS
            if number > self.last_page:
                self._retire("replacement")
                self.last_page = number
                if kind == "rewrite-start":
                    if self.view is None or not fresh or at <= self.since:
                        status(f"rewrite: p{number} skip (no fresh foreground viewport)")
                        return
                    self.page = Page(number, at)
                    if self.publish:
                        self.publish("pending", self.page, self.epoch)
                return

            page = self.page
            if not page or kind == "rewrite-start":
                return
            if kind == "rewrite-clear":
                self._retire("native invalidation")
            elif kind == "dialogue":
                text = event.get("text")
                if page.count or not isinstance(text, str) or not text:
                    self._retire("invalid dialogue")
                else:
                    page.text = text
            elif kind == "rewrite-map":
                view = tuple(event.get(k) for k in ("hwnd", "width", "height"))
                if not fresh or at < page.at or view != self.view or any(type(v) is not int for v in view):
                    self._retire("stale or mismatched map")
                    return
                cells = checked_cells(event.get("cells"), page.count, view[1], view[2])
                if not cells or (page.cells and cells != page.cells):
                    self._retire("invalid or changed cells")
                    return
                if page.cells and at == page.at:
                    return
                # Refresh only the lease. Time in transit counts against it.
                page.at = at
                page.expires = perf_counter() + (MAX_AGE_MS - max(0, now - at)) / 1000
                first = not page.cells
                if first:
                    page.cells = cells
                if first or self.publish:
                    self.changed.notify_all()
                if self.publish:
                    evidence = {}
                    if "identity" in event:
                        evidence = dict(native_identity=event["identity"], identity_timing=event.get("identity_timing"))
                    self.publish("sampled" if first else "renewed", page, self.epoch, **evidence)

    def read(self, stream):
        try:
            for line in stream:
                self.viewport(json.loads(line))
        except (OSError, ValueError, TypeError, KeyError):
            pass
        finally:
            self.clear("presenter unavailable")

    def present(self, stream):
        def command(code, argument=0, width=0, height=0, pixels=None):
            stream.write(struct.pack("<4i", code, argument, width, height))
            if pixels is not None:
                stream.write(pixels)
            stream.flush()

        # A single writer owns the pipe. Neither bitmap work nor a blocked
        # presenter can hold up capture, viewport processing or shutdown.
        try:
            with stream:
                command(1, self.pid, 1)
                shown = None
                while True:
                    with self.changed:
                        self._expire()
                        page = self.page if self.page and self.page.cells else None
                        if shown is page:
                            if self.closed:
                                return
                            self.changed.wait(page.expires - perf_counter() if page else None)
                            continue
                        if page:
                            epoch = self.epoch
                            _, w, h = self.view
                    if shown:
                        command(0)
                        shown = None
                        continue
                    try:
                        pixels = bitmap(w, h, page.cells)
                    except ValueError as error:
                        with self.changed:
                            if page is self.page:
                                self._retire(str(error))
                        continue
                    with self.changed:
                        self._expire()
                        if page is not self.page:
                            continue
                    command(2, epoch, w, h, pixels)
                    shown = page
                    status(f"rewrite: p{page.number} mapped {page.count} cells, {w}x{h}, epoch {epoch}, "
                           f"0={page.cells[0][:2]} {page.count - 1}={page.cells[-1][:2]}")
        except OSError:
            self.clear("presenter unavailable")


@contextmanager
def overlay(pid, image):
    try:
        child = subprocess.Popen([PRESENTER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as error:
        status(f"rewrite: cannot start {PRESENTER.name} ({error}). Build the native presenter. Console capture continues.")
        yield None
        return
    with child:
        diagnostic = Diagnostics(pid)
        reader = Thread(target=diagnostic.read, args=(child.stdout,))
        writer = Thread(target=diagnostic.present, args=(child.stdin,))
        reader.start()
        writer.start()
        try:
            yield diagnostic
        finally:
            diagnostic.clear()
            # Normal EOF closes the presenter. Break both pipes if it stalled.
            try:
                child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            writer.join()
            reader.join()
