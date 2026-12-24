import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue
from threading import Event, Timer
from time import monotonic
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call, patch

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


class MusicCaptureTests(unittest.TestCase):
    def setUp(self):
        self.adapter = SimpleNamespace(GAME_ID="example", IMAGE_NAME="game.exe", IMAGE_SHA256="build")
        self.device = Mock()
        self.frida = SimpleNamespace(get_local_device=lambda: self.device, ProcessNotFoundError=ProcessLookupError,
                                     InvalidOperationError=RuntimeError)
        self.image = Path(__file__).with_name(self.adapter.IMAGE_NAME)
        self.device.enumerate_processes.return_value = [process(42, self.adapter.IMAGE_NAME, str(self.image))]
        self.enterContext(patch.object(capture, "verify_image"))
        self.enterContext(patch.object(capture, "sleep"))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.err = self.enterContext(redirect_stderr(io.StringIO()))

    def test_disabled_and_unsupported_games_skip_the_observer(self):
        session = self.device.attach.return_value
        script = session.create_script.return_value

        def end():
            script.on.call_args.args[1]({"type": "error", "description": "end"}, None)

        script.load.side_effect = end
        with patch("shizuru.music.MusicObserver") as observer, patch.object(capture, "time_ns") as clock:
            provider = self.adapter.observe_music = Mock()
            with self.assertRaisesRegex(capture.CaptureError, "initialization failure"):
                capture.run_capture(self.frida, self.adapter, source="script")
            del self.adapter.observe_music
            with self.assertRaisesRegex(capture.CaptureError, "initialization failure"):
                capture.run_capture(self.frida, self.adapter, source="script", ost=True)
            clock.assert_not_called()
            observer.assert_not_called()
            provider.assert_not_called()

    def test_recycled_pid_starts_a_new_generation_even_after_detach_before_ready(self):
        from shizuru.music import Observation

        first, second = Mock(), Mock()
        self.device.attach.side_effect = [first, second]
        contexts, cancelled = [], []

        def provider(context, cancel):
            contexts.append(context)
            cancelled.append(cancel)
            now = monotonic()
            yield Observation(contexts[0].generation, 1, now, now + 10, "candidate", "old", "cue")
            if len(contexts) == 1:
                first.on.call_args.args[1]("process-terminated", None)
                yield Observation(context.generation, 2, now, now + 10, "candidate", "late", "cue")
            else:
                yield Observation(context.generation, 1, now, now + 10, "candidate", "new", "cue")
                send = second.create_script.return_value.on.call_args.args[1]
                send({"type": "send", "payload": {"type": "ready"}}, None)
                send({"type": "error", "description": "end"}, None)
                cancel.wait(2)

        self.adapter.observe_music = provider
        updates = []
        sessions = Mock(side_effect=[Mock(ocr=None, session_id="one"), Mock(ocr=None, session_id="two")])

        def publish(session):
            return lambda event: updates.append((session, event.source if event else None))

        with patch.object(capture, "time_ns", side_effect=[11, 12]), \
                self.assertRaisesRegex(capture.CaptureError, "script failure: end"):
            capture.run_capture(self.frida, self.adapter, source="script", diagnostics_factory=sessions,
                                ost=True, music_updates=publish)
        old, new = contexts
        self.assertTrue(old.cards and new.cards)
        self.assertEqual(updates, [("one", "old"), ("one", None), ("two", "new"), ("two", None)])
        self.assertNotEqual(old.generation, new.generation)
        self.assertEqual((old.started_ns, new.started_ns), (11, 12))
        for context in contexts:
            self.assertEqual((context.game, context.build, context.pid, context.image),
                             ("example", "build", 42, self.image))
        self.assertTrue(all(cancel.is_set() for cancel in cancelled))
        status = self.err.getvalue()
        self.assertEqual(status.count("example: ready."), 1)
        self.assertEqual(status.count("candidate [cue] old"), 1)
        self.assertEqual(status.count("candidate [cue] new"), 1)
        self.assertEqual(status.count("OST unknown"), 2)
        self.assertNotIn("late", status)
        self.assertEqual(self.out.getvalue(), "")

    def test_delayed_failure_clears_without_interrupting_ready_or_dialogue(self):
        from shizuru.music import Observation

        ready = Event()
        script = self.device.attach.return_value.create_script.return_value

        def send(payload):
            script.on.call_args.args[1]({"type": "send", "payload": payload}, None)

        def provider(context, cancel):
            now = monotonic()
            yield Observation(context.generation, 1, now, now + 10, "candidate", "test", "cue")
            if ready.wait(2):
                raise PermissionError("private detail")

        report = capture.status

        def status(line):
            report(line)
            if "example: ready" in line:
                ready.set()
            if "OST unknown" in line:
                send({"type": "dialogue", "game": "example", "text": "文"})
                script.on.call_args.args[1]({"type": "error", "description": "end"}, None)

        script.load.side_effect = lambda: send({"type": "ready"})
        self.adapter.observe_music = provider
        stop = Event()
        timeout = Timer(3, stop.set)
        self.addCleanup(timeout.cancel)
        timeout.start()
        with patch.object(capture, "status", status), self.assertRaisesRegex(capture.CaptureError, "script failure: end"):
            capture.run_capture(self.frida, self.adapter, source="script", ost=True, stop=stop)
        self.assertEqual(self.out.getvalue(), "文\n\n")
        self.assertEqual(self.err.getvalue().count("OST unavailable (PermissionError)"), 1)
        self.assertEqual(self.err.getvalue().count("OST unknown"), 1)
        self.assertNotIn("private detail", self.err.getvalue())

    def test_music_cancels_before_the_independent_specimen_drain(self):
        self.frida.Cancellable = MagicMock
        script = self.device.attach.return_value.create_script.return_value
        recorder = Mock()
        stop, started, release = Event(), Event(), Event()
        self.addCleanup(release.set)
        tokens = []

        def opening(context, cancel):
            tokens.append(cancel)
            started.set()
            release.wait(3)
            return iter(())

        def load():
            for payload in ({"type": "ready"}, {"type": "cs3-specimen", "packet": "checkpoint"}):
                script.on.call_args.args[1]({"type": "send", "payload": payload}, None)

        def submit(packet):
            self.assertTrue(started.wait(2))
            stop.set()

        def drain(reason):
            self.assertTrue(tokens[0].is_set())
            release.set()
            return {"packets": ["final"], "dropped": 3, "coalesced": 2}

        self.adapter.observe_music = opening
        recorder.submit.side_effect = submit
        script.load.side_effect = load
        script.exports_sync.stop_specimens.side_effect = drain
        capture.run_capture(self.frida, self.adapter, source="script", ost=True, stop=stop,
                            diagnostics_factory=lambda: Mock(ocr=None), specimen_factory=lambda *args: recorder)
        script.post.assert_called_once_with({"type": "cs3-specimen-ack"})
        self.assertEqual(recorder.submit.call_args_list, [call("checkpoint"), call("final")])
        recorder.close.assert_called_once_with({"dropped": 3, "coalesced": 2})
