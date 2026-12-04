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


def run_overlay_backend(frida, *, logging=False):
    stop = Event()
    protocol = sys.stdout

    def watch_parent():
        # The companion holds this pipe open and sends no data.
        try:
            os.read(sys.stdin.fileno(), 1)
        finally:
            stop.set()

    def emit(event):
        if stop.is_set():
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
            # Keep the dialogue on the terminal. The renderer needs only geometry and identity.
            text = event["text"]
            event = {key: value for key, value in event.items() if key != "text"}
            summary = {key: value for key, value in event.items() if key != "cells"}
            summary["cell_count"] = len(event["cells"])
            event["received_ns"] = str(perf_counter_ns())
            terminal = json.dumps(summary, ensure_ascii=False, allow_nan=False)
            if logging:
                event["terminal_diagnostic"] = terminal
                if event["state"] == "unavailable":
                    event["text"] = text
            emit(event)
            if not logging:
                status(terminal)

        diagnostic = ActivePageDiagnostics(emit=publish)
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
        run_capture(frida, sen3, source=positioning_source(), overlay=session, stop=stop)
