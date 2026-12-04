import io
import json
import unittest
from unittest.mock import Mock, patch

from shizuru import overlay_backend


class OverlayBackendTests(unittest.TestCase):
    def test_session_stream_has_identity_and_separate_terminal_dialogue(self):
        protocol, terminal = io.StringIO(), io.StringIO()

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123) as diagnostics:
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                    "text": "試験", "pageId": 1})
                print("試験")
                diagnostics.clear("native-close")

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", terminal),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock())

        start, pending, closed, end = [json.loads(line) for line in protocol.getvalue().splitlines()]
        self.assertEqual(start["type"], "session-start")
        self.assertEqual(end["type"], "session-end")
        self.assertEqual(start["pid"], end["pid"])
        self.assertEqual({row["session_id"] for row in (start, pending, closed, end)}, {start["session_id"]})
        self.assertEqual(pending["page_id"], closed["page_id"])
        self.assertEqual(closed["reason"], "native-close")
        self.assertTrue(pending["received_ns"].isdigit())
        self.assertNotIn("text", pending)
        self.assertEqual(terminal.getvalue(), "試験\n")

    def test_eof_requests_managed_cleanup(self):
        protocol = io.StringIO()
        thread = Mock()

        def capture(frida, adapter, *, source, overlay, stop):
            self.assertFalse(stop.is_set())
            thread.call_args.kwargs["target"]()
            self.assertTrue(stop.is_set())

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stdin", Mock()),
            patch.object(overlay_backend.os, "read", return_value=b""),
            patch.object(overlay_backend, "Thread", thread),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock())
