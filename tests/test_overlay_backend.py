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
                diagnostics.handle({"type": "page-runs", "pageId": 1,
                                    "error": "unsupported control", "visits": 0,
                                    "dismissalBound": False})
                diagnostics.clear("native-close")
            with overlay(456) as diagnostics:
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": "文", "pageId": 1})
                for page_id, binding in [(1, True), (2, None)]:
                    if page_id == 2:
                        diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": "文", "pageId": 2})
                    diagnostics.handle({"type": "page-runs", "pageId": page_id, "visits": 128,
                                        "dismissalBound": binding,
                                        "runs": [{"text": "文", "x": 0, "y": 0, "height": 20, "advances": [20]}]})

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", terminal),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock())

        rows = [json.loads(line) for line in protocol.getvalue().splitlines()]
        start, pending, unavailable, closed, end = rows[:5]
        self.assertEqual(start["type"], "session-start")
        self.assertEqual(end["type"], "session-end")
        self.assertEqual(start["pid"], end["pid"])
        self.assertEqual({row["session_id"] for row in (start, pending, closed, end)}, {start["session_id"]})
        self.assertEqual(pending["page_id"], closed["page_id"])
        self.assertEqual(closed["reason"], "native-close")
        self.assertTrue(pending["received_ns"].isdigit())
        self.assertNotIn("text", pending)
        self.assertEqual(unavailable["detail"], "unsupported control")
        self.assertEqual(unavailable["visits"], 0)
        self.assertIs(unavailable["dismissal_bound"], False)
        self.assertNotIn("detail", closed)
        self.assertNotIn("visits", closed)
        next_session = rows[5:]
        self.assertNotEqual(next_session[0]["session_id"], start["session_id"])
        self.assertNotIn("detail", next_session[1])
        self.assertIs(next_session[2]["dismissal_bound"], True)
        self.assertNotIn("dismissal_bound", next_session[5])
        self.assertEqual(next_session[5]["state"], "sampled")
        lines = terminal.getvalue().splitlines()
        self.assertEqual([line for line in lines if not line.startswith("{")], ["試験"])
        summaries = [json.loads(line) for line in lines if line.startswith("{")]
        for summary, event in zip(summaries, (row for row in rows if row["type"] == "active-page"), strict=True):
            expected = {key: value for key, value in event.items() if key not in {"cells", "received_ns"}}
            self.assertEqual(summary, {**expected, "cell_count": len(event["cells"])})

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
