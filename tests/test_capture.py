import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3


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

    def test_detached_backlog_routes_positioning_only_to_the_specimen_drain(self):
        events, detached = Queue(), Event()
        detached.set()
        dialogue = {"type": "dialogue", "game": sen3.GAME_ID, "pageId": 1, "text": "文"}
        result = {"type": "page-runs", "pageId": 1, "error": "unavailable"}
        checkpoint = {"type": "cs3-specimen", "packet": {}}
        for payload in (dialogue, result, checkpoint):
            events.put(("message", {"type": "send", "payload": payload}))
        events.put(("detached", ("process-terminated", None)))
        live, private, specimen = Mock(), Mock(), Mock()
        with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()):
            capture.receive(events, sen3.GAME_ID, live, detached,
                            specimen_message=specimen, specimen_diagnostics=private)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual([call.args[0] for call in private.call_args_list], [dialogue, result])
        specimen.assert_called_once_with(checkpoint)
        live.handle.assert_not_called()

    def test_interrupt_unloads_and_detaches_each_session(self):
        device = Mock()
        frida = SimpleNamespace(ProcessNotFoundError=ProcessLookupError,
                                InvalidOperationError=RuntimeError)
        game = process(2)
        device.enumerate_processes.return_value = [game]
        session = device.attach.return_value
        script = session.create_script.return_value
        diagnostics = [Mock(), Mock()]
        with patch.object(capture, "image_path", return_value=Path(__file__)), \
                patch.object(capture, "verify_image"), \
                patch.object(capture, "receive", side_effect=KeyboardInterrupt) as receive, \
                redirect_stderr(io.StringIO()):
            for diagnostic in diagnostics:
                with self.assertRaises(KeyboardInterrupt):
                    capture.capture_session(frida, device, game, sen3, "source", diagnostic)
        self.assertEqual(script.unload.call_count, 2)
        self.assertEqual(session.detach.call_count, 2)
        self.assertIsNot(receive.call_args_list[0].args[0], receive.call_args_list[1].args[0])
        for diagnostic in diagnostics:
            diagnostic.clear.assert_called_once_with()

    def test_run_capture_recovers_with_new_diagnostics_after_target_exit(self):
        device = Mock()
        frida = SimpleNamespace(get_local_device=lambda: device,
                                ProcessNotFoundError=ProcessLookupError,
                                InvalidOperationError=RuntimeError)
        first, second = process(2), process(3)
        device.enumerate_processes.side_effect = [[first], [first], [], [second], [second]]
        previous, current = Mock(), Mock()
        device.attach.side_effect = [previous, current]
        previous.create_script.return_value.load.side_effect = (
            lambda: previous.on.call_args.args[1]("process-terminated", None)
        )
        current.create_script.return_value.load.side_effect = KeyboardInterrupt
        diagnostics = [Mock(), Mock()]
        factory = Mock(side_effect=diagnostics)
        with patch.object(capture, "image_path", return_value=Path(__file__)), \
                patch.object(capture, "verify_image"), patch.object(capture, "sleep"), \
                redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(KeyboardInterrupt):
                capture.run_capture(frida, sen3, source="source", diagnostics_factory=factory)
        self.assertIn("Game exited.", err.getvalue())
        self.assertIn("Waiting for", err.getvalue())
        self.assertIn("PID 3", err.getvalue())
        self.assertEqual(factory.call_count, 2)
        for session, diagnostic in zip((previous, current), diagnostics):
            session.create_script.return_value.unload.assert_called_once_with()
            session.detach.assert_called_once_with()
            diagnostic.handle.assert_not_called()
            self.assertTrue(diagnostic.clear.called)
