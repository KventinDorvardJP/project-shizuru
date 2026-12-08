"""Private stdio transport for the opt-in overlay companion."""

import json
import os
import sys
from contextlib import contextmanager, redirect_stdout
from threading import Event, Thread
from time import perf_counter_ns

from . import sen3
from .capture import run_capture, status
from .sen3_active import ActivePageDiagnostics, positioning_source


def run_overlay_backend(frida, *, logging=False, lookup=False, shadow=False, specimens=None, ocr=False, hybrid_ocr=False):
    stop = Event()
    protocol = sys.stdout
    collector_options = {}
    viewport = None
    if specimens is not None or ocr:
        from .sen3_specimens import ViewportHistory
        viewport = ViewportHistory()
    if specimens is not None:
        from .sen3_specimens import SpecimenWriter
        collector_options["specimen_factory"] = lambda *args: SpecimenWriter(specimens, *args, viewport=viewport, ocr=ocr)

    def watch_parent():
        try:
            if viewport is None:
                # Without the recorder, the companion holds the pipe open and sends no data.
                os.read(sys.stdin.fileno(), 1)
                return
            for line in iter(lambda: sys.stdin.buffer.readline(2048), b""):
                try:
                    event = json.loads(line)
                    if isinstance(event, dict):
                        viewport.add(event)
                except ValueError:
                    continue
        finally:
            stop.set()

    def emit(event, *, final=False):
        if stop.is_set() and not final:
            return
        try:
            print(json.dumps(event, allow_nan=False), file=protocol, flush=True)
        except BrokenPipeError:
            stop.set()

    class DialogueOutput:
        def write(self, text):
            emit({"type": "terminal-dialogue", "message": text})
            return len(text)

        def flush(self):
            pass  # Each protocol record is flushed by emit.

    @contextmanager
    def session(pid):
        def publish(event):
            if event["type"] == "position-ocr":
                emit(event)
                return
            if event["type"] == "position-shadow":
                # Keep the occurrence and decision available in ordinary logs.
                # Native cells and lookup text stay in the direct diagnostic.
                summary = {key: value for key, value in event.items()
                           if key not in {"cells", "lookup_text", "lookup_indices"}}
                summary["cell_count"] = len(event.get("cells", ()))
                emit(summary)
                return
            # Supply dialogue to lookup independently of terminal logging.
            text = event["text"]
            projection = {key: event[key] for key in ("lookup_text", "lookup_indices") if key in event}
            event = {key: value for key, value in event.items() if key not in {"text", "lookup_text", "lookup_indices"}}
            summary = {key: value for key, value in event.items() if key != "cells"}
            summary["cell_count"] = len(event["cells"])
            event["received_ns"] = str(perf_counter_ns())
            if lookup and event["state"] == "sampled" and event.get("dismissal_bound") is True:
                event["lookup_text"] = text
                event.update(projection)
            if event["type"] == "position-native":
                emit(summary)
                return
            terminal = json.dumps(summary, ensure_ascii=False, allow_nan=False)
            if logging:
                event["terminal_diagnostic"] = terminal
                if event["state"] == "unavailable":
                    event["text"] = text
            emit(event)
            if not logging:
                status(terminal)

        diagnostic = ActivePageDiagnostics(emit=publish, shadow=shadow)
        if ocr:
            from .sen3_ocr import OcrFallback
            diagnostic.ocr = OcrFallback(diagnostic, pid, viewport, lookup, specimens.controls if specimens else 0,
                                         hybrid=hybrid_ocr)
        identity = {"session_id": diagnostic.session_id, "pid": pid}
        if logging:
            identity.update(game=sen3.GAME_ID, executable=sen3.IMAGE_NAME, executable_sha256=sen3.IMAGE_SHA256)
        emit({"type": "session-start", **identity})
        try:
            yield diagnostic
        finally:
            emit({"type": "session-end", **identity})

    Thread(target=watch_parent, daemon=True).start()
    with redirect_stdout(DialogueOutput() if logging else sys.stderr):
        run_capture(frida, sen3, source=positioning_source(shadow=shadow, specimens=specimens is not None, ocr=ocr),
                    overlay=session, stop=stop, **collector_options)
    if lookup and stop.is_set():
        # On Windows a Frida descendant can keep the redirected handles open
        # after this process has detached and exited normally.
        sys.stderr.flush()
        emit({"type": "lookup-capture-stopped"}, final=True)
