"""Rewrite+ Electron backend fixtures with synthetic native events and real pipes."""

import io
import json
import mmap
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue
from threading import Event, Thread
from unittest.mock import Mock, patch

from shizuru import capture, overlay_backend
from shizuru.engines.siglus.rewrite import diagnostics, english_provider, rewrite
from shizuru.engines.siglus.rewrite.overlay import RewriteOverlay
from shizuru.engines.siglus.rewrite.subtitles import RewriteSubtitles
from shizuru.translation import ProviderUnavailable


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


def qualified(page=1, at=1020, **changes):
    key = dict(page=page, scene=3, pc=39, stringId=4, readFlag=7, line=31, stringOffset=14,
               units=3, sceneBytes=5000, prefixSha256="a" * 64, sceneSha256="b" * 64, storageGeneration=1)
    return dict(sample(page, at), identity=dict(key, **changes),
                identity_timing={"entry_ms": 0, "hash_ms": 9, "recheck_ms": 1})


def available(identity):
    return dict(state="available", text="Literal #0T", method="unique-voice", backend="sqlite",
                source={"storage_generation": identity["storageGeneration"]})


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stderr(io.StringIO()))
        self.clock = self.enterContext(patch.object(diagnostics, "time_ns", return_value=1_000_000_000))
        self.overlay = RewriteOverlay(logging=True, lookup=True)
        self.events = []
        self.translations = Queue()
        self.retired = Event()

    def emit(self, event, *, final=False):
        self.events.append(event)
        if event["type"].startswith("translation-"):
            self.translations.put(event)
        if event.get("state") == "invalidated":
            self.retired.set()

    def start(self, host, page=1, at=1020):
        self.clock.return_value = at * 1_000_000
        host.handle(native("rewrite-start", page, at))
        host.handle(native("dialogue", page, at, text="「字」"))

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

    def test_withheld_geometry_publishes_a_reason_for_the_debug_overlay_and_terminal(self):
        with self.overlay.session(12, None, emit=self.emit) as host:
            self.overlay.viewport(viewport(self.events[0]["session_id"]))
            self.start(host)
            host.handle(native("rewrite-clear", reason="existing-layout-text"))
            host.handle(sample())
            self.assertIsNone(host.page)
            cleared = self.events[-1]
            self.assertEqual(cleared["state"], "invalidated")
            self.assertEqual(cleared["reason"], "existing text in layout, advance to a fresh page")
            self.assertEqual(json.loads(cleared["terminal_diagnostic"])["reason"], cleared["reason"])

    def test_same_pid_reattaches_with_new_revision_and_rejects_stale_viewports(self):
        with self.overlay.session(12, None, emit=self.emit) as old:
            first = self.events[0]["session_id"]
            self.assertEqual(old.session_id, first)
            self.overlay.viewport(viewport(first))
            self.start(old)
            old.handle(sample())
        self.assertEqual(self.events[-2]["state"], "invalidated")
        self.clock.return_value = 1_000_000_000
        with self.overlay.session(12, None, emit=self.emit) as host:
            second = self.events[-1]["session_id"]
            self.assertEqual(host.session_id, second)
            self.assertEqual(old.session_id, first)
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
        def capture_session(frida, adapter, *, source, overlay, stop, ost):
            self.assertFalse(ost)
            self.assertIs(adapter, rewrite)
            self.assertEqual(source, diagnostics.positioning_source())
            self.assertNotIn("function createRewriteIdentity(", source)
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

        with (patch("shizuru.engines.siglus.rewrite.subtitles.RewriteSubtitles") as worker,
              patch.object(english_provider, "open_provider") as opened):
            self.transport(capture_session)
        worker.assert_not_called()
        opened.assert_not_called()
        events = list(map(json.loads, self.protocol.getvalue().splitlines()))
        self.assertEqual([e["message"] for e in events if e["type"] == "terminal-dialogue"], ["「字」\n\n", "𠮷\n語\n\n"])
        self.assertEqual([e["state"] for e in events if e["type"] == "active-page"],
                         ["pending", "sampled", "invalidated"])
        self.assertFalse(any("lookup_text" in e for e in events))
        self.assertEqual([e["type"] for e in events[-2:]], ["session-end", "overlay-capture-stopped"])

    def test_capture_failure_while_parent_still_holds_stdin(self):
        def failed(frida, adapter, *, source, overlay, stop, ost):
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
        def mapped(frida, adapter, *, source, overlay, stop, ost):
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
        start = json.loads(self.protocol.getvalue().splitlines()[0])
        self.writer.write(b"bad input\n" + json.dumps(viewport(start["session_id"])).encode() + b"\n")
        self.assertTrue(self.received.wait(2))

    def transport(self, run, *, logging=True, lookup=False, english=None, ost=False):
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
                overlay_backend.run_rewrite_overlay_backend(None, logging=logging, lookup=lookup, english=english, ost=ost)
            finally:
                self.writer.close()
                for thread in readers:
                    thread.join(2)
                    self.assertFalse(thread.is_alive())

    def subtitles(self, reader=available, emit=None):
        self.opened = self.enterContext(patch.object(
            english_provider, "open_provider", return_value=Mock(side_effect=reader)
        ))
        subtitles = RewriteSubtitles(emit or self.emit, "record-candidate")
        self.addCleanup(subtitles.close)
        return subtitles

    def attach(self, subtitles):
        image = Path(rewrite.IMAGE_NAME)
        host = self.enterContext(self.overlay.session(12, image, emit=self.emit, subtitles=subtitles))
        ready = self.translations.get(timeout=2)
        self.assertEqual((ready["type"], ready["state"]), ("translation-provider", "ready"))
        self.assertGreaterEqual(ready["open_ms"], 0)
        self.opened.assert_called_with(image, policy="record-candidate")
        session = ready["session_id"]
        self.overlay.viewport(viewport(session))
        return host, session

    def permit(self, session):
        return self.enterContext(mmap.mmap(-1, 4, tagname=rf"Local\ShizuruRewrite-{session}", access=mmap.ACCESS_READ))

    def test_only_revealed_span_requests_once_and_storage_loss_is_terminal_for_english_only(self):
        reader = Mock(side_effect=available)
        host, session = self.attach(self.subtitles(reader))
        permit = self.permit(session)
        self.start(host)
        host.handle(dict(sample(), identity=dict(page=1, reason="pending")))
        self.assertEqual(self.events[-1]["state"], "sampled")
        reader.assert_not_called()
        self.assertEqual(permit[:], bytes(4))
        self.clock.return_value = 1_200_000_000
        host.handle(qualified(at=1100))
        result = self.translations.get(timeout=2)
        reader.assert_called_once_with(dict(qualified()["identity"], text="「字」"))
        self.assertEqual((result["session_id"], result["page_id"], result["viewport_epoch"]), (session, 1, 2))
        self.assertEqual((result["provider"], result["output"], result["text"]),
                         ("rewrite-local", "official-en", "Literal #0T"))
        self.assertEqual(result["backend"], "sqlite")
        self.assertEqual(result["timing"]["hash_ms"], 9)
        self.assertGreaterEqual(result["timing"]["lookup_ms"], 0)
        self.assertEqual(int.from_bytes(permit[:], "little"), 1)
        host.handle(qualified(at=1180))
        self.assertTrue(self.translations.empty())
        host.handle(qualified(at=1190, storageGeneration=2))
        self.assertEqual(permit[:], bytes(4))
        lost = self.translations.get(timeout=2)
        self.assertEqual((lost["state"], lost["identity_status"]), ("unavailable", "storage-changed"))
        host.handle(qualified(at=1200))
        self.assertEqual(host.page.text, "「字」")
        self.assertEqual(self.events[-1]["state"], "renewed")
        self.assertFalse(any("identity" in e or "sceneSha256" in str(e) for e in self.events))
        self.assertEqual(permit[:], bytes(4))
        self.assertEqual(reader.call_count, 1)

    def test_slow_result_cannot_cross_replacement_focus_loss_or_return_to_same_page(self):
        entered, release = Event(), Event()
        seen = []

        def reader(key):
            seen.append(key["page"])
            if key["page"] == 1:
                entered.set()
                release.wait(3)
            return available(key)

        host, session = self.attach(self.subtitles(reader))
        self.addCleanup(release.set)
        permit = self.permit(session)
        self.start(host)
        host.handle(qualified())
        self.assertTrue(entered.wait(2))
        for n in (2, 3):
            self.start(host, n)
            host.handle(qualified(n))
        release.set()
        self.assertEqual(self.translations.get(timeout=2)["page_id"], 3)
        self.assertEqual(seen, [1, 3])
        self.assertEqual(int.from_bytes(permit[:], "little"), 3)
        self.overlay.viewport(viewport(session, epoch=3, State="background"))
        self.assertEqual(permit[:], bytes(4))
        self.overlay.viewport(viewport(session, epoch=4))
        host.handle(qualified(3))
        self.assertIsNone(host.page)
        self.assertTrue(self.translations.empty())

    def test_scale_transition_retires_pending_english_and_publishes_only_a_fresh_physical_map(self):
        entered, release = Event(), Event()

        def reader(key):
            if key["page"] == 1:
                entered.set()
                release.wait(3)
            return available(key)

        host, session = self.attach(self.subtitles(reader))
        self.addCleanup(release.set)
        permit = self.permit(session)
        self.start(host)
        host.handle(qualified())
        self.assertTrue(entered.wait(2))
        self.overlay.viewport(viewport(session, epoch=3, Width=1600, Height=900, X=-1700, Y=37, Dpi=96,
                                       rewriteClient=dict(width=1280, height=720, awareness=1, monitorDpi=120)))
        self.assertEqual(self.events[-1]["reason"], "viewport changed")
        self.assertEqual(permit[:], bytes(4))
        host.handle(qualified(at=1040))
        self.assertIsNone(host.page)

        self.start(host, 2, at=1040)
        host.handle(qualified(2, at=1040))
        mapped = self.events[-1]
        self.assertEqual(mapped["state"], "sampled")
        self.assertEqual(mapped["viewport_epoch"], 3)
        self.assertEqual(mapped["lookup_text"], "「字」")
        self.assertEqual(mapped["cells"], [dict(index=i, x=x, y=y, width=w, height=h)
                                          for i, (x, y, w, h) in enumerate(((300, 700, 38, 38),
                                                                          (338, 700, 37, 38),
                                                                          (338, 753, 37, 37)))])
        release.set()
        result = self.translations.get(timeout=2)
        self.assertEqual((result["page_id"], result["viewport_epoch"], result["text"]), (2, 3, "Literal #0T"))
        self.assertEqual(int.from_bytes(permit[:], "little"), 2)
        self.assertTrue(self.translations.empty())

    def test_slow_lookup_loses_to_a_changed_storage_witness_before_delivery(self):
        entered, release = Event(), Event()

        def reader(key):
            entered.set()
            release.wait(3)
            return available(key)

        host, session = self.attach(self.subtitles(reader))
        self.addCleanup(release.set)
        permit = self.permit(session)
        self.start(host)
        host.handle(qualified())
        self.assertTrue(entered.wait(2))
        self.clock.return_value = 1_100_000_000
        host.handle(dict(sample(at=1100), identity=dict(page=1, reason="storage-changed")))
        release.set()
        lost = self.translations.get(timeout=2)
        self.assertEqual((lost["state"], lost["identity_status"]), ("unavailable", "storage-changed"))
        self.assertEqual(permit[:], bytes(4))
        self.assertEqual(len(host.page.cells), 3)

    def test_no_map_renewal_expires_both_the_permit_and_the_occurrence(self):
        host, session = self.attach(self.subtitles())
        permit = self.permit(session)
        self.start(host)
        host.handle(qualified())
        self.assertEqual(self.translations.get(timeout=2)["state"], "available")
        self.assertTrue(self.retired.wait(2))
        self.assertEqual(permit[:], bytes(4))
        self.assertEqual(self.events[-1]["reason"], "expired")
        host.handle(qualified())
        self.assertIsNone(host.page)

    def test_malformed_or_missing_identity_preserves_the_japanese_map(self):
        reader = Mock(side_effect=available)
        host, session = self.attach(self.subtitles(reader))
        permit = self.permit(session)
        for page, packet in enumerate((sample(), qualified(2, units=4), qualified(3, storageGeneration=True),
                                       dict(sample(4), identity={"page": 3}), qualified(5, reason="caller")), 1):
            self.start(host, page)
            host.handle(packet)
            self.assertEqual(self.translations.get(timeout=2)["state"], "unavailable")
            self.assertEqual(permit[:], bytes(4))
            self.assertEqual(host.page.text, "「字」")
        reader.assert_not_called()

    def test_revokes_permit_before_waiting_on_in_flight_translation_pipe_write(self):
        entered, release, revoked = Event(), Event(), Event()

        def blocked_emit(event):
            if event["type"] == "translation-page":
                entered.set()
                release.wait(3)
            self.emit(event)

        subtitles = self.subtitles(emit=blocked_emit)
        host, session = self.attach(subtitles)
        permit = self.permit(session)
        self.start(host)
        host.handle(qualified())
        self.assertTrue(entered.wait(2))
        self.assertEqual(int.from_bytes(permit[:], "little"), 1)
        retire = subtitles.worker.retire

        def seen_retirement(*args):
            revoked.set()
            retire(*args)

        with patch.object(subtitles.worker, "retire", side_effect=seen_retirement):
            thread = Thread(target=host.handle, args=(native("rewrite-clear"),))
            thread.start()
            try:
                self.assertTrue(revoked.wait(2))
                self.assertEqual(permit[:], bytes(4))
                self.assertFalse(self.retired.is_set())
            finally:
                release.set()
                thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(self.retired.is_set())

    def test_new_attachment_cannot_reuse_a_live_word_or_the_old_slow_result(self):
        entered, release = Event(), Event()

        def reader(key):
            entered.set()
            release.wait(3)
            return available(key)

        subtitles = self.subtitles(reader)
        self.addCleanup(release.set)
        with self.overlay.session(12, Path(rewrite.IMAGE_NAME), emit=self.emit, subtitles=subtitles) as old:
            session = self.translations.get(timeout=2)["session_id"]
            old_permit = self.permit(session)
            self.overlay.viewport(viewport(session))
            self.start(old)
            old.handle(qualified())
            self.assertTrue(entered.wait(2))
        release.set()
        self.clock.return_value = 1_000_000_000
        host, new = self.attach(subtitles)
        self.assertNotEqual(session, new)
        self.start(host)
        host.handle(qualified())
        self.assertEqual(self.translations.get(timeout=2)["session_id"], new)
        self.assertEqual(old_permit[:], bytes(4))
        fresh_permit = self.permit(new)
        self.assertEqual(int.from_bytes(fresh_permit[:], "little"), 1)
        host.clear()
        self.assertEqual(fresh_permit[:], bytes(4))

    def test_missing_reader_or_shared_word_preserves_dictionary_and_capture(self):
        for broken_map in (False, True):
            with self.subTest(broken_map=broken_map):
                self.clock.return_value = 1_000_000_000
                subtitles = self.subtitles()
                self.opened.side_effect = ProviderUnavailable("Install requirements-rewrite.txt")
                if broken_map:
                    self.enterContext(patch.object(mmap, "mmap", side_effect=OSError))
                with self.overlay.session(12, None, emit=self.emit, subtitles=subtitles) as host:
                    setup = self.translations.get(timeout=2)
                    self.assertEqual(setup["state"], "unavailable")
                    self.assertIn("presenter" if broken_map else "requirements-rewrite.txt", setup["reason"])
                    self.overlay.viewport(viewport(setup["session_id"]))
                    self.start(host)
                    host.handle(qualified())
                    if not broken_map:
                        self.assertEqual(self.translations.get(timeout=2)["state"], "unavailable")
                    self.assertEqual(host.page.text, "「字」")
                    mapped = next(e for e in reversed(self.events) if e["type"] == "active-page")
                    self.assertEqual(mapped["lookup_text"], host.page.text)

    def test_subtitles_without_lookup_use_the_single_capture_and_private_transport(self):
        written = Event()

        def capture_session(frida, adapter, *, source, overlay, stop, ost):
            self.assertTrue(ost)
            capture.status("rewrite: OST fixture")
            self.assertIs(adapter, rewrite)
            self.assertEqual(source, diagnostics.positioning_source(english=True))
            self.assertEqual(source.count("function createRewriteIdentity("), 1)
            with overlay(12, Path(rewrite.IMAGE_NAME)) as host:
                self.send_viewport()
                self.start(host)
                host.handle(qualified())
                self.assertTrue(written.wait(2))
                host.handle(native("rewrite-clear"))

        publish = RewriteSubtitles._publish

        def observe(instance, event):
            publish(instance, event)
            if event["type"] == "translation-page":
                written.set()

        closed = Event()
        reader = Mock(side_effect=available)
        reader.close.side_effect = closed.set
        with (patch.object(english_provider, "open_provider", return_value=reader) as opened,
              patch.object(RewriteSubtitles, "_publish", observe)):
            self.transport(capture_session, english="strict", ost=True)
        self.assertIn("rewrite: OST fixture", self.log.getvalue())
        self.assertNotIn("OST fixture", self.protocol.getvalue())
        opened.assert_called_once_with(Path(rewrite.IMAGE_NAME), policy="strict")
        self.assertTrue(closed.wait(2))
        reader.close.assert_called_once_with()
        events = list(map(json.loads, self.protocol.getvalue().splitlines()))
        self.assertFalse(any("lookup_text" in event for event in events))
        self.assertEqual([event["state"] for event in events if event["type"] in ("translation-page", "active-page")],
                         ["pending", "sampled", "available", "invalidated"])
