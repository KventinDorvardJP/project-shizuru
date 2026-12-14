"""Rewrite+ Electron backend fixtures with synthetic native events and real pipes."""

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from queue import Queue
from threading import Event, Thread
from unittest.mock import patch

from shizuru import capture, overlay_backend
from shizuru.engines.siglus.rewrite import diagnostics, rewrite
from shizuru.engines.siglus.rewrite.overlay import RewriteOverlay


def viewport(session, **changes):
    return dict({"session_id": session, "pid": 12, "revision": 1, "epoch": 2,
                 "hwnd": "345", "State": "windowed", "Width": 1280, "Height": 720,
                 "full_client": True}, **changes)


def native(kind, page=1, at=1020, **fields):
    return dict(game="rewrite", type=kind, page=page, at=at, **fields)


def sample(page=1, at=1020):
    # Wrapped, indented line. No synthetic space or newline in lookup text.
    cells = [dict(index=i, x=x, y=y, width=30, height=30)
             for i, (x, y) in enumerate(((240, 560), (270, 560), (270, 602)))]
    return native("rewrite-map", page, at, hwnd=345, width=1280, height=720, cells=cells)


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stderr(io.StringIO()))
        self.clock = self.enterContext(patch.object(diagnostics, "time_ns", return_value=1_000_000_000))
        self.overlay = RewriteOverlay(logging=True, lookup=True)
        self.events = []
        self.retired = Event()

    def emit(self, event, *, final=False):
        self.events.append(event)
        if event.get("state") == "invalidated":
            self.retired.set()

    def start(self, host, page=1):
        self.clock.return_value = 1_020_000_000
        host.handle(native("rewrite-start", page))
        host.handle(native("dialogue", page, text="「字」"))

    def test_reveal_then_stable_renewal_and_explicit_retirement(self):
        with self.overlay.session(12, None, emit=self.emit) as host:
            session = self.events[0]["session_id"]
            self.overlay.viewport(viewport(session))
            self.start(host)
            self.assertEqual(self.events[-1]["state"], "pending")
            self.assertNotIn("lookup_text", self.events[-1])
            self.assertNotIn("cells", self.events[-1])
            self.clock.return_value = 3_100_000_000
            host.handle(sample(at=3020))
            host.handle(sample(at=3020))  # Duplicate time cannot renew.
            host.handle(sample(at=3100))
            host.handle(native("rewrite-clear"))
            host.handle(sample(at=3100))
        start, pending, mapped, renewed, cleared, end = self.events
        self.assertEqual([e["state"] for e in self.events[1:-1]], ["pending", "sampled", "renewed", "invalidated"])
        self.assertEqual({(e["session_id"], e["page_id"], e["viewport_epoch"]) for e in self.events[1:-1]},
                         {(session, 1, 2)})
        self.assertEqual(start["executable_sha256"], rewrite.IMAGE_SHA256)
        self.assertEqual(end, dict(start, type="session-end"))
        self.assertEqual(mapped["cells"], sample()["cells"])
        self.assertEqual((mapped["at"], mapped["lookup_text"], mapped["position_source"],
                          mapped["position_revision"], mapped["dismissal_bound"]), (3020, "「字」", "native", 1, True))
        self.assertEqual(renewed, dict(type="active-page", state="renewed", page_id=1, session_id=session,
                                       at=3100, viewport_epoch=2, position_revision=1))
        for event in (pending, mapped, cleared):
            summary = json.loads(event["terminal_diagnostic"])
            self.assertNotIn("cells", summary)
            self.assertNotIn("lookup_text", summary)

    def test_quiet_expiry_charges_transit_and_rejects_late_maps(self):
        with self.overlay.session(12, None, emit=self.emit) as host:
            self.overlay.viewport(viewport(self.events[0]["session_id"]))
            self.start(host)
            self.clock.return_value = 1_240_000_000
            host.handle(sample())
            self.assertTrue(self.retired.wait(2))
            self.assertEqual(self.events[-1]["reason"], "expired")
            host.handle(sample(at=1240))
            self.assertIsNone(host.page)
        self.assertEqual([e["state"] for e in self.events[1:-1]], ["pending", "sampled", "invalidated"])

    def test_same_pid_reattaches_with_new_revision_and_rejects_stale_viewports(self):
        with self.overlay.session(12, None, emit=self.emit) as old:
            first = self.events[0]["session_id"]
            self.overlay.viewport(viewport(first))
            self.start(old)
            old.handle(sample())
        self.assertEqual(self.events[-2]["state"], "invalidated")
        self.clock.return_value = 1_000_000_000
        with self.overlay.session(12, None, emit=self.emit) as host:
            second = self.events[-1]["session_id"]
            self.assertNotEqual(first, second)
            for changes in ({"session_id": first}, {"pid": 15}, {"revision": True},
                            {"epoch": 0}, {"hwnd": None}, {"Width": 1280.0}):
                self.overlay.viewport(viewport(second, **changes))
            self.assertIsNone(host.view)
            self.overlay.viewport(viewport(second, revision=3))
            self.start(host)
            host.handle(sample())
            self.overlay.viewport(viewport(second, revision=1, epoch=4, State="background"))
            self.overlay.viewport(viewport(first, revision=3, epoch=4, State="background"))
            self.assertEqual(self.events[-1]["state"], "sampled")
            self.overlay.viewport(viewport(second, revision=3, epoch=4, State="background"))
            self.assertEqual(self.events[-1]["reason"], "viewport changed")
            self.overlay.viewport(viewport(second, revision=3, epoch=5))
            old.handle(sample())
            host.handle(sample())
            self.assertIsNone(host.page)

    def test_transport_preserves_dialogue_without_lookup_and_acknowledges_eof(self):
        def capture_session(frida, adapter, *, source, overlay, stop):
            self.assertIs(adapter, rewrite)
            self.assertEqual(source, diagnostics.positioning_source())
            with overlay(12, None) as host:
                self.send_viewport()
                self.clock.return_value = 1_020_000_000
                queue = Queue()
                for payload in ({"type": "ready"}, native("rewrite-start"), native("dialogue", text="「字」"),
                                sample(), native("rewrite-unavailable"), native("dialogue", 2, text="𠮷\n語")):
                    queue.put(("message", {"type": "send", "payload": payload}))
                queue.put(("detached", ("process-terminated", None)))
                capture.receive(queue, "rewrite", host)
                self.writer.close()
                self.assertTrue(stop.wait(2))

        self.transport(capture_session)
        events = list(map(json.loads, self.protocol.getvalue().splitlines()))
        self.assertEqual([e["message"] for e in events if e["type"] == "terminal-dialogue"], ["「字」\n\n", "𠮷\n語\n\n"])
        self.assertEqual([e["state"] for e in events if e["type"] == "active-page"],
                         ["pending", "sampled", "invalidated"])
        self.assertFalse(any("lookup_text" in e for e in events))
        self.assertEqual([e["type"] for e in events[-2:]], ["session-end", "overlay-capture-stopped"])

    def test_capture_failure_while_parent_still_holds_stdin(self):
        def failed(frida, adapter, *, source, overlay, stop):
            with overlay(12, None) as host:
                self.send_viewport()
                self.start(host)
                host.handle(sample())
                raise capture.CaptureError("fixture failure")

        with self.assertRaisesRegex(capture.CaptureError, "fixture failure"):
            self.transport(failed)
        events = list(map(json.loads, self.protocol.getvalue().splitlines()))
        self.assertEqual(events[-2]["reason"], "session ended")
        self.assertEqual(events[-1]["type"], "session-end")

    def test_without_logging_only_the_current_map_supplies_lookup_text(self):
        def mapped(frida, adapter, *, source, overlay, stop):
            with overlay(12, None) as host:
                self.send_viewport()
                self.start(host)
                print("「字」")
                host.handle(sample())
                self.start(host, 2)
                host.handle(sample(1))
                host.handle(sample(2))
                changed = sample(2)
                changed["cells"][2]["x"] += 1
                host.handle(changed)
                host.handle(sample(2))

        self.transport(mapped, logging=False, lookup=True)
        events = list(map(json.loads, self.protocol.getvalue().splitlines()))
        self.assertEqual([e["state"] for e in events[1:-1]], ["pending", "sampled", "invalidated"] * 2)
        self.assertEqual([(e["page_id"], e["lookup_text"]) for e in events if "lookup_text" in e],
                         [(1, "「字」"), (2, "「字」")])
        self.assertFalse(any("terminal_diagnostic" in e for e in events))
        self.assertIn("「字」", self.log.getvalue())
        self.assertIn("invalid or changed cells", self.log.getvalue())

    def send_viewport(self):
        start = json.loads(self.protocol.getvalue())
        self.writer.write(b"bad input\n" + json.dumps(viewport(start["session_id"])).encode() + b"\n")
        self.assertTrue(self.received.wait(2))

    def transport(self, run, *, logging=True, lookup=False):
        # A daemon blocked on sys.stdin.buffer can deadlock interpreter exit
        # after a capture failure. Supply only the descriptor of a real pipe.
        read_fd, write_fd = os.pipe()
        self.protocol = io.StringIO()
        self.received = Event()
        readers = []

        def track(**kwargs):
            readers.append(Thread(**kwargs))
            return readers[-1]

        with (open(read_fd, "rb", buffering=0) as reader, open(write_fd, "wb", buffering=0) as self.writer,
              patch.object(sys, "stdin", reader), redirect_stdout(self.protocol),
              patch.object(overlay_backend, "Thread", side_effect=track),
              patch.object(overlay_backend, "run_capture", side_effect=run),
              patch.object(diagnostics, "status", side_effect=lambda _: self.received.set())):
            try:
                overlay_backend.run_rewrite_overlay_backend(None, logging=logging, lookup=lookup)
            finally:
                self.writer.close()
                for thread in readers:
                    thread.join(2)
                    self.assertFalse(thread.is_alive())
