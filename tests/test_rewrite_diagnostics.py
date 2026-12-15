"""Offline Rewrite+ presenter, occurrence and lifetime fixtures."""

import io
import json
import struct
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from queue import Queue
from threading import Event
from unittest.mock import MagicMock, patch

from shizuru import capture
from shizuru.engines.siglus.rewrite import diagnostics
from shizuru.engines.siglus.rewrite.bitmap import BORDER, INK, TAG, bitmap


def viewport(epoch=1, **changes):
    return dict({"epoch": epoch, "revision": 1, "pid": 12, "hwnd": "345", "State": "windowed",
                 "Width": 1280, "Height": 720}, **changes)


def cells():
    return [dict(index=i, x=x, y=y, width=30, height=30)
            for i, (x, y) in enumerate([(240, 560), (270, 560), (270, 602)])]


SCALED_CLIENT = dict(width=1280, height=720, awareness=0, monitorDpi=120)


def scaled_viewport(epoch=2, **changes):
    return viewport(epoch, **dict({"Width": 1600, "Height": 900, "Dpi": 96,
                                  "rewriteClient": SCALED_CLIENT, "X": -1700, "Y": 37}, **changes))


class OccurrenceTests(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stderr(io.StringIO()))
        self.now = 1000
        self.enterContext(patch.object(diagnostics, "time_ns", side_effect=lambda: self.now * 1_000_000))
        self.enterContext(patch.object(diagnostics, "perf_counter", side_effect=lambda: self.now / 1000))
        self.host = diagnostics.Diagnostics(12)
        self.host.viewport(viewport())
        self.now += 20

    def send(self, kind, page=1, **extra):
        self.host.handle(dict({"game": "rewrite", "type": kind, "page": page, "at": self.now}, **extra))

    def start(self, page=1, **extra):
        self.send("rewrite-start", page, **extra)
        self.send("dialogue", page, text="𠮷　語")

    def update(self, page=1, **changes):
        self.send("rewrite-map", page, **dict({"hwnd": 345, "width": 1280, "height": 720, "cells": cells()}, **changes))

    def test_repeat_is_a_new_page_and_an_empty_submission_also_retires(self):
        self.start()
        self.now += 2200  # The reveal has no overlay lease yet.
        self.update()
        self.assertEqual(len(self.host.page.cells), 3)
        self.start(2)
        self.update(1)
        self.send("rewrite-clear", 1)
        self.assertFalse(self.host.page.cells)
        self.update(2)
        self.assertTrue(self.host.page.cells)
        self.send("rewrite-start", 3)
        self.update(2)
        self.assertFalse(self.host.page.cells)
        self.update(3)  # No captured body for this occurrence.
        self.assertIsNone(self.host.page)

    def test_viewport_move_survives_but_focus_loss_and_delayed_starts_do_not(self):
        self.start()
        self.update()
        self.host.viewport(viewport(X=53))
        self.assertTrue(self.host.page.cells)
        self.host.viewport(viewport(2, State="background"))
        self.assertIsNone(self.host.page)
        self.start(2)
        self.now += 60
        self.host.viewport(viewport(3))
        self.host.viewport(viewport(2))
        self.now += 20
        self.update(1)
        self.update(2)
        self.start(3, at=self.now - 25)
        self.update(3)
        self.assertIsNone(self.host.page)
        self.start(4)
        self.update(4)
        self.assertTrue(self.host.page.cells)
        self.host.viewport(viewport(4, Width=1920, Height=1080))
        self.update(4, width=1920, height=1080)
        self.assertIsNone(self.host.page)

    def test_new_foreground_must_belong_to_this_session_and_be_supported(self):
        self.host.viewport(viewport(2, State="no-target"))
        for number, changes in enumerate(({"pid": 11}, {"revision": 2}, {"State": "minimized"},
                                          {"Width": 1600, "Height": 900}), 3):
            with self.subTest(changes=changes):
                self.host.viewport(viewport(number, **changes))
                self.now += 20
                self.start(number)
                self.update(number)
                self.assertIsNone(self.host.page)

    def test_scaled_cells_keep_fractional_edges_wraps_and_source_indices(self):
        self.host.viewport(scaled_viewport())
        self.now += 20
        self.start()
        logical = [dict(index=i, x=x, y=y, width=w, height=30)
                   for i, (x, y, w) in enumerate(((1219, 560, 30), (1249, 560, 31), (273, 602, 29)))]
        self.update(cells=logical)
        physical = self.host.page.cells
        self.assertEqual(physical, ((1524, 700, 38, 38), (1562, 700, 38, 38), (342, 753, 36, 37)))
        self.assertEqual(self.host.page.text, "𠮷　語")
        self.assertIn("physical 1600x900, logical 1280x720, DPI window 96, monitor 120, awareness 0",
                      self.log.getvalue())
        self.now += 80
        self.host.viewport(scaled_viewport(X=-1720, Y=42))
        self.update(cells=logical)
        self.assertIs(self.host.page.cells, physical)
        self.update(cells=[*logical[:2], dict(logical[2], x=274)])
        self.assertIsNone(self.host.page)
        self.update(cells=logical)
        self.assertIsNone(self.host.page)

    def test_scaled_sample_must_match_current_hwnd_and_entire_logical_client(self):
        self.host.viewport(scaled_viewport())
        self.now += 20
        for page, change in enumerate((dict(hwnd=346), dict(width=1600, height=900), dict(height=719)), 1):
            self.start(page)
            self.update(page)
            self.assertTrue(self.host.page.cells)
            self.update(page, **change)
            self.assertIsNone(self.host.page)
        self.assertIn("map client mismatch", self.log.getvalue())

    def test_withholds_unverified_scaled_and_mismatched_unscaled_viewports(self):
        cases = (
            (viewport(2, Width=1600, Height=900), "rebuild the native presenter"),
            (scaled_viewport(3, rewriteClient=None), "measured 1280x720 logical client"),
            (scaled_viewport(4, rewriteClient=dict(SCALED_CLIENT, width=1600, height=900)), "measured 1280x720"),
            (scaled_viewport(5, rewriteClient=dict(SCALED_CLIENT, height=719)), "measured 1280x720"),
            (scaled_viewport(6, rewriteClient=dict(SCALED_CLIENT, awareness=2)), "requires DPI virtualization"),
            (scaled_viewport(7, Dpi=120), "requires DPI virtualization"),
            (scaled_viewport(8, rewriteClient=dict(SCALED_CLIENT, monitorDpi=144)), "requires DPI virtualization"),
            (scaled_viewport(9, State="fullscreen-window"), "unsupported client size or window mode"),
            (scaled_viewport(10, State="rewrite-dpi-unavailable"), "rewrite-dpi-unavailable, could not measure"),
            (scaled_viewport(11, Width=1280, rewriteClient=dict(SCALED_CLIENT, height=900)), "unsupported client size"),
            (viewport(12, rewriteClient=dict(SCALED_CLIENT, width=1920, height=1080)), "must match for 1:1"),
            (scaled_viewport(13, State="geometry-unavailable"), "geometry-unavailable, keep the game client fully"),
            (scaled_viewport(14, State="unsupported-rewrite-client"), "unsupported-rewrite-client, use a full"),
            (scaled_viewport(15, State="rewrite-dpi-mismatch"), "rewrite-dpi-mismatch, DPI does not explain"),
        )
        for snapshot, reason in cases:
            with self.subTest(snapshot=snapshot):
                self.host.viewport(snapshot)
                self.assertIsNone(self.host.view)
                self.assertIn(reason, self.log.getvalue().splitlines()[-1])

    def test_unscaled_720_and_1080_keep_native_cells_with_measured_context(self):
        for page, size in enumerate(((1280, 720), (1920, 1080)), 1):
            width, height = size
            self.host.viewport(viewport(page + 1, Width=width, Height=height, Dpi=96,
                                       rewriteClient=dict(SCALED_CLIENT, width=width, height=height)))
            self.now += 20
            self.start(page)
            self.update(page, width=width, height=height)
            self.assertEqual(self.host.page.cells, tuple((c["x"], c["y"], c["width"], c["height"]) for c in cells()))

    def test_clear_before_or_after_start_is_terminal_and_session_end_discards_backlog(self):
        self.start()
        self.update()
        self.send("rewrite-clear")
        self.start()
        self.update()
        self.assertIsNone(self.host.page)
        self.send("rewrite-clear", 2)
        self.start(2)
        self.update(2)
        self.assertIsNone(self.host.page)
        self.start(3)
        self.update(3)
        self.host.clear()
        self.start(4)
        self.update(4)
        self.assertIsNone(self.host.page)

    def test_only_allowlisted_native_clear_details_are_logged(self):
        for page, (reason, expected) in enumerate((
            ("existing-layout-text", "existing text in layout, advance to a fresh page"),
            ("unsupported-game-viewport", "unsupported game viewport, use a full 1280x720 or 1920x1080 game client"),
            ("arbitrary", "native invalidation"), ({"unknown": 1}, "native invalidation"),
            (None, "native invalidation"),
        ), 1):
            with self.subTest(reason=reason):
                self.start(page)
                self.send("rewrite-clear", page, reason=reason)
                self.assertEqual(self.log.getvalue().splitlines()[-1], f"rewrite: p{page} skip ({expected})")
                self.update(page)
                self.assertIsNone(self.host.page)

    def test_delayed_refresh_cannot_extend_or_revive_expired_cells(self):
        self.start()
        self.update()
        self.now += 220
        self.update(at=self.now - 100)
        self.assertAlmostEqual(self.host.page.expires, (self.now + 200) / 1000)
        self.now += 100
        self.update(at=self.now - 200)
        self.assertAlmostEqual(self.host.page.expires, (self.now + 100) / 1000)
        self.now += 101
        self.update()
        self.assertIsNone(self.host.page)

    def test_mismatches_and_changed_geometry_retire_instead_of_repairing(self):
        for number, changes in enumerate([
            {"hwnd": 346}, {"height": 1080}, {"cells": cells()[:2]}, {"at": self.now - 300},
            {"at": self.now + 500}, {"cells": [None] * 3},
            *({"cells": cells()[:2] + [dict(cells()[2], **change)]} for change in (
                {"index": 1}, {"y": 568}, {"width": 0}, {"x": 300}, {"height": 150},
                {"index": 2.0}, {"x": True}, {"x": -1}, {"x": 1260}, {"x": 259, "y": 560},
            )),
        ], 1):
            with self.subTest(number=number):
                self.start(number)
                self.update(number)
                self.update(number, **changes)
                self.assertIsNone(self.host.page)
                self.update(number)
                self.assertIsNone(self.host.page)

    def test_unavailable_mapping_does_not_interrupt_capture(self):
        events = Queue()
        for payload in ({"type": "ready"}, {"type": "rewrite-unavailable", "game": "rewrite"},
                        {"type": "dialogue", "game": "rewrite", "page": 1, "text": "「日本語」"}):
            events.put(("message", {"type": "send", "payload": payload}))
        events.put(("detached", ("process-terminated", None)))
        with redirect_stdout(io.StringIO()) as out:
            capture.receive(events, "rewrite", self.host)
        self.assertEqual(out.getvalue(), "「日本語」\n\n")
        self.assertIn("native positioning unavailable", self.log.getvalue())


class PresenterTests(unittest.TestCase):
    def test_pixels_are_client_relative_and_tags_preserve_transparent_interiors(self):
        for scale in (2, 3):
            width, height = 640 * scale, 360 * scale
            x, y, size = 120 * scale, 280 * scale, 15 * scale
            pixels = bitmap(width, height, [(x, y, size, size)])
            self.assertEqual(len(pixels), width * height * 4)

            def pixel(dx, dy):
                offset = ((y + dy) * width + x + dx) * 4
                return pixels[offset:offset + 4]

            self.assertEqual(pixel(0, 0), BORDER)
            self.assertEqual(pixel(size - 1, size - 1), BORDER)
            self.assertEqual(pixel(size // 2, size // 2), bytes(4))
            self.assertEqual(pixel(size // 2, -1), TAG)
            self.assertEqual(pixel(size // 2, -2), INK)
            self.assertEqual(pixel(-1, 0), bytes(4))

    def setUp(self):
        self.log = self.enterContext(redirect_stderr(io.StringIO()))
        self.clock = self.enterContext(patch.object(diagnostics, "time_ns", return_value=1_000_000_000))
        self.popen = self.enterContext(patch.object(subprocess, "Popen"))
        self.child = self.popen.return_value
        self.commands = Queue()
        self.snapshot = viewport()
        self.eof = Event()
        output = io.BytesIO()
        pipe = self.child.stdin = MagicMock()
        pipe.__exit__.side_effect = lambda *_: self.eof.set()
        pipe.write.side_effect = output.write

        def flush():
            data = output.getvalue()
            self.commands.put((struct.unpack("<4i", data[:16]), len(data) - 16))
            output.seek(0)
            output.truncate()

        def snapshots():
            yield json.dumps(self.snapshot).encode()
            self.eof.wait(3)

        pipe.flush.side_effect = flush
        self.child.stdout = snapshots()

    def publish(self, host):
        self.assertEqual(self.commands.get(timeout=2), ((1, 12, 1, 0), 0))
        with host.changed:
            self.assertTrue(host.changed.wait_for(lambda: host.view is not None, timeout=1))
        self.clock.return_value = 1_100_000_000
        for event in (dict(type="rewrite-start"), dict(type="dialogue", text="あいう"),
                      dict(type="rewrite-map", hwnd=345, width=1280, height=720, cells=cells())):
            host.handle(dict(event, game="rewrite", page=1, at=1100))

    def test_expiry_while_quiet_and_clean_eof(self):
        with diagnostics.overlay(12, None) as host:
            self.publish(host)
            self.assertEqual(self.commands.get(timeout=2), ((2, 1, 1280, 720), 1280 * 720 * 4))
            self.assertEqual(self.commands.get(timeout=2), ((0, 0, 0, 0), 0))
            self.assertIsNone(host.page)
        self.assertTrue(self.eof.is_set())
        self.child.kill.assert_not_called()
        self.assertIn("expired", self.log.getvalue())

    def test_standalone_presents_scaled_bitmap_in_physical_pixels(self):
        self.snapshot = scaled_viewport(1)
        with patch.object(diagnostics, "bitmap", wraps=bitmap) as draw, diagnostics.overlay(12, None) as host:
            self.publish(host)
            self.assertEqual(self.popen.call_args.args[0], [diagnostics.PRESENTER, "--rewrite"])
            self.assertEqual(self.commands.get(timeout=2), ((2, 1, 1600, 900), 1600 * 900 * 4))
            draw.assert_called_once_with(1600, 900, ((300, 700, 38, 38), (338, 700, 37, 38), (338, 753, 37, 37)))

    def test_clear_during_render_never_writes_the_stale_frame(self):
        def interrupted(*_):
            host.handle(dict(type="rewrite-clear", game="rewrite", page=1, at=1100))
            cleared.set()
            return b"stale"

        cleared = Event()
        with patch.object(diagnostics, "bitmap", interrupted), diagnostics.overlay(12, None) as host:
            self.publish(host)
            self.assertTrue(cleared.wait(2))
        self.assertTrue(self.commands.empty())

    def test_missing_presenter_and_stalled_shutdown(self):
        self.popen.side_effect = FileNotFoundError()
        with diagnostics.overlay(12, None) as host:
            self.assertIsNone(host)
        self.assertIn("Console capture continues", self.log.getvalue())
        self.popen.side_effect = None
        self.child.wait.side_effect = [subprocess.TimeoutExpired("Presenter", 1), None]
        with self.assertRaises(KeyboardInterrupt), diagnostics.overlay(12, None):
            raise KeyboardInterrupt
        self.child.kill.assert_called_once_with()
        self.assertTrue(self.eof.is_set())
