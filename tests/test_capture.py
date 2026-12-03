import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shizuru import capture, sen3


def process(pid, name=sen3.IMAGE_NAME, path=""):
    return SimpleNamespace(pid=pid, name=name, parameters={"path": path})


class CaptureTests(unittest.TestCase):
    def test_target_selection(self):
        unrelated = process(1, "ed8_3_PC.exe")
        game = process(2, sen3.IMAGE_NAME.upper())
        self.assertIsNone(capture.select_target([unrelated], sen3))
        self.assertIs(capture.select_target([unrelated, game], sen3), game)
        with self.assertRaisesRegex(capture.CaptureError, r"PIDs 2, 3"):
            capture.select_target([game, process(3)], sen3)
        with self.assertRaisesRegex(capture.CaptureError, "Cannot verify"):
            capture.image_path(game, sen3)

    def test_unsupported_fingerprint_is_rejected_before_attach(self):
        device = Mock()
        with patch.object(capture, "image_path", return_value=Path(__file__)):
            with self.assertRaisesRegex(capture.CaptureError, "Unsupported"):
                capture.capture_session(Mock(), device, process(2), sen3, "source")
        device.attach.assert_not_called()

    def test_terminal_output_and_target_exit(self):
        events = Queue()
        for payload in [
            {"type": "dialogue", "game": "sen3", "text": "before ready"},
            {"type": "ready"},
            {"type": "decode-error", "detail": "unknown control"},
            {"type": "dialogue", "game": "sen3", "text": "日本語。\n𠮷！"},
            {"type": "dialogue", "game": "sen3", "text": "日本語。\n𠮷！"},
        ]:
            events.put(("message", {"type": "send", "payload": payload}))
        events.put(("detached", ("process-terminated", None)))
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            capture.receive(events, sen3.GAME_ID)
        self.assertEqual(out.getvalue(), "日本語。\n𠮷！\n\n日本語。\n𠮷！\n\n")
        self.assertIn("ready", err.getvalue())
        self.assertIn("unknown control", err.getvalue())
        self.assertIn("Game exited", err.getvalue())

    def test_initialization_and_runtime_errors_are_distinct(self):
        for ready, stage in [(False, "initialization"), (True, "script")]:
            with self.subTest(stage=stage), redirect_stderr(io.StringIO()):
                events = Queue()
                if ready:
                    events.put(("message", {"type": "send", "payload": {"type": "ready"}}))
                events.put(("message", {"type": "error", "description": "failed"}))
                with self.assertRaisesRegex(capture.CaptureError, f"{stage} failure: failed"):
                    capture.receive(events, sen3.GAME_ID)

    def test_interrupt_unloads_and_detaches_each_session(self):
        device = Mock()
        frida = SimpleNamespace(ProcessNotFoundError=ProcessLookupError,
                                InvalidOperationError=RuntimeError)
        game = process(2)
        device.enumerate_processes.return_value = [game]
        session = device.attach.return_value
        script = session.create_script.return_value
        with patch.object(capture, "image_path", return_value=Path(__file__)), \
                patch.object(capture, "verify_image"), \
                patch.object(capture, "receive", side_effect=KeyboardInterrupt) as receive, \
                redirect_stderr(io.StringIO()):
            for _ in range(2):
                with self.assertRaises(KeyboardInterrupt):
                    capture.capture_session(frida, device, game, sen3, "source")
        self.assertEqual(script.unload.call_count, 2)
        self.assertEqual(session.detach.call_count, 2)
        self.assertIsNot(receive.call_args_list[0].args[0], receive.call_args_list[1].args[0])
