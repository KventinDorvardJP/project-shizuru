"""Offline console and Frida lifecycle tests. No game or Frida session is needed."""

import hashlib
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from shizuru import __main__ as cli, capture
from shizuru.engines.phyre.sen3 import sen3
from shizuru.engines.siglus.rewrite import diagnostics, rewrite


class ConsoleTests(unittest.TestCase):
    def invoke(self, *options):
        frida = SimpleNamespace(__version__="17.30.1")
        with patch.dict(sys.modules, frida=frida), \
                patch.multiple(sys, argv=["shizuru", *options], platform="win32", version_info=(3, 12),
                               stdout=Mock(), stderr=Mock()), patch.object(cli, "run_capture") as run:
            self.assertEqual(cli.main(), 0)
            sys.stdout.reconfigure.assert_called_once_with(encoding="utf-8", newline="\n")
        return frida, run

    def test_console_selection(self):
        for options, adapter in [((), sen3), (("--game", "sen3"), sen3), (("--game", "rewrite"), rewrite)]:
            with self.subTest(options=options):
                frida, run = self.invoke(*options)
                run.assert_called_once_with(frida, adapter)

    def test_ost_opt_in_preserves_console_and_overlay_modes(self):
        frida, run = self.invoke("--ost")
        run.assert_called_once_with(frida, sen3, ost=True)
        frida, run = self.invoke("--native-positioning", "--ost")
        self.assertIs(run.call_args.kwargs["ost"], True)
        with patch("shizuru.overlay_backend.run_overlay_backend") as overlay:
            self.invoke("--overlay-backend", "--ost")
            self.assertIs(overlay.call_args.kwargs["ost"], True)
            self.assertIs(overlay.call_args.kwargs["ost_cards"], False)
            self.invoke("--overlay-backend", "--ost", "--overlay-ost-cards")
            self.assertIs(overlay.call_args.kwargs["ost_cards"], True)
        frida, run = self.invoke("--game", "rewrite", "--ost")
        run.assert_called_once_with(frida, rewrite, ost=True)
        frida, run = self.invoke("--game", "rewrite", "--indices", "--ost")
        run.assert_called_once_with(frida, rewrite, source=diagnostics.positioning_source(),
                                    overlay=diagnostics.overlay, ost=True)
        with patch("shizuru.overlay_backend.run_rewrite_overlay_backend") as overlay:
            frida, run = self.invoke("--game", "rewrite", "--overlay-backend", "--ost")
            run.assert_not_called()
            overlay.assert_called_once_with(frida, logging=False, lookup=False, english=None, ost=True, ost_cards=False)
            frida, run = self.invoke("--game", "rewrite", "--overlay-backend", "--ost", "--overlay-ost-cards",
                                     "--overlay-lookup", "--overlay-log", "--overlay-rewrite-english", "record-candidate")
            run.assert_not_called()
            overlay.assert_called_with(frida, logging=True, lookup=True, english="record-candidate",
                                       ost=True, ost_cards=True)

    def test_ost_cards_require_the_opted_in_overlay(self):
        for options in (("--ost",), ("--overlay-backend",), ("--game", "rewrite", "--overlay-backend"),
                        ("--game", "rewrite", "--ost"), ("--game", "rewrite", "--indices", "--ost")):
            with (self.subTest(options=options), patch.object(sys, "argv", ["shizuru", *options, "--overlay-ost-cards"]),
                  redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exit_code):
                cli.main()
            self.assertEqual(exit_code.exception.code, 2)
            self.assertIn("--overlay-ost-cards", err.getvalue())

    def test_rewrite_indices_is_explicit(self):
        frida, run = self.invoke("--game", "rewrite", "--indices")
        mapping = rewrite.SCRIPT.with_name("positioning.js").read_text(encoding="utf-8")
        console = rewrite.SCRIPT.read_text(encoding="utf-8")
        run.assert_called_once_with(frida, rewrite, source=mapping + "\n" + console, overlay=diagnostics.overlay)
        with patch.object(sys, "argv", ["shizuru", "--indices"]), redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as exit_code:
                cli.main()
            self.assertEqual(exit_code.exception.code, 2)
            self.assertIn("--indices requires --game rewrite", err.getvalue())

    def test_existing_cs3_modes(self):
        with patch("shizuru.overlay_backend.run_overlay_backend") as overlay:
            frida, run = self.invoke("--overlay-backend", "--overlay-lookup", "--overlay-log")
            run.assert_not_called()
            self.assertEqual(overlay.call_args.args, (frida,))
            self.assertTrue(overlay.call_args.kwargs["lookup"])
            self.assertTrue(overlay.call_args.kwargs["logging"])
        frida, run = self.invoke("--native-positioning", "--shadow-native")
        self.assertEqual(run.call_args.args, (frida, sen3))
        self.assertIn("SHIZURU_NATIVE_SHADOW", run.call_args.kwargs["source"])

    def test_rewrite_overlay_with_and_without_lookup(self):
        for lookup in (False, True):
            options = ["--overlay-log", "--overlay-lookup"] if lookup else []
            with (self.subTest(lookup=lookup),
                  patch("shizuru.overlay_backend.run_rewrite_overlay_backend") as overlay):
                frida, run = self.invoke("--game", "rewrite", "--overlay-backend", *options)
                run.assert_not_called()
                overlay.assert_called_once_with(frida, logging=lookup, lookup=lookup, english=None, ost_cards=False)
        for options in (("--indices", "--overlay-backend"), ("--overlay-log",), ("--overlay-lookup",)):
            with (self.subTest(options=options), patch.object(sys, "argv", ["shizuru", "--game", "rewrite", *options]),
                  redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exit_code):
                cli.main()
            self.assertEqual(exit_code.exception.code, 2)
            self.assertIn("--overlay-backend", err.getvalue())

    def test_rewrite_english_policy_is_opt_in_and_independent_of_lookup(self):
        for policy in ("strict", "record-candidate"):
            for lookup in (False, True):
                options = ["--overlay-lookup"] if lookup else []
                with (self.subTest(policy=policy, lookup=lookup),
                      patch("shizuru.overlay_backend.run_rewrite_overlay_backend") as overlay):
                    frida, run = self.invoke("--game", "rewrite", "--overlay-backend", *options,
                                             "--overlay-rewrite-english", policy)
                    run.assert_not_called()
                    overlay.assert_called_once_with(frida, logging=False, lookup=lookup, english=policy, ost_cards=False)
        for options in (("--overlay-backend", "--overlay-rewrite-english", "strict"),
                        ("--game", "rewrite", "--overlay-rewrite-english", "strict"),
                        ("--game", "rewrite", "--indices", "--overlay-rewrite-english", "strict"),
                        ("--game", "rewrite", "--overlay-backend", "--overlay-rewrite-english", "maybe")):
            with (self.subTest(options=options), patch.object(sys, "argv", ["shizuru", *options]),
                  redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exit_code):
                cli.main()
            self.assertEqual(exit_code.exception.code, 2)
            self.assertIn("--overlay-rewrite-english", err.getvalue())

    def test_rewrite_rejects_cs3_options_before_starting_capture(self):
        for option in ("--native-positioning", "--shadow-native", "--specimens", "--overlay-ocr", "--overlay-hybrid-ocr",
                       "--overlay-official-index=", "--overlay-auto-subtitles",
                       "--overlay-mouse-lookup=00000000-0000-0000-0000-000000000000"):
            with self.subTest(option=option), patch.object(sys, "argv", ["shizuru", "--game", "rewrite", option]), \
                    redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as exit_code:
                    cli.main()
                self.assertEqual(exit_code.exception.code, 2)
                self.assertIn("requires --game sen3", err.getvalue())


def process(pid, path):
    return SimpleNamespace(pid=pid, name=path.name, parameters={"path": str(path)})


def send(session, **payload):
    callback = session.create_script.return_value.on.call_args.args[1]
    callback({"type": "send", "payload": payload}, None)


class RewriteCaptureTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "SiglusEngine.exe"
        self.path.write_bytes(b"synthetic same-name executable")
        self.device = Mock()
        self.frida = SimpleNamespace(get_local_device=lambda: self.device, ProcessNotFoundError=ProcessLookupError,
                                     InvalidOperationError=RuntimeError)
        self.game = process(10, self.path)
        self.device.enumerate_processes.return_value = [self.game]
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.err = self.enterContext(redirect_stderr(io.StringIO()))

    def qualify_fixture(self):
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.enterContext(patch.object(rewrite, "IMAGE_SHA256", digest))

    def test_same_name_is_insufficient_and_multiple_instances_are_ambiguous(self):
        other = process(11, self.path.with_name("SIGLUSENGINE.EXE"))
        cs3 = process(12, self.path.with_name(sen3.IMAGE_NAME))
        self.assertIsNone(capture.select_target([cs3], rewrite))
        self.assertIs(capture.select_target([other, cs3], rewrite), other)
        with self.assertRaisesRegex(capture.CaptureError, "PIDs 10, 11"):
            capture.select_target([self.game, other], rewrite)
        with self.assertRaisesRegex(capture.CaptureError, "Unsupported SiglusEngine.exe"):
            capture.capture_session(self.frida, self.device, self.game, rewrite, "fixture")
        self.device.attach.assert_not_called()

    def test_path_change_during_attach_never_loads_script(self):
        self.qualify_fixture()
        other = process(self.game.pid, self.path.parent / "other" / self.path.name)
        self.device.enumerate_processes.return_value = [other]
        with self.assertRaisesRegex(capture.CaptureError, "path changed"):
            capture.capture_session(self.frida, self.device, self.game, rewrite, "fixture")
        session = self.device.attach.return_value
        session.create_script.assert_not_called()
        session.detach.assert_called_once_with()

    def test_restart_ignores_detached_backlog_and_late_messages(self):
        self.qualify_fixture()
        next_game = process(15, self.path)
        self.device.enumerate_processes.side_effect = [[], [self.game], [self.game], [], [next_game], [next_game]]
        old, new = Mock(), Mock()
        self.device.attach.side_effect = [old, new]

        def first_load():
            send(old, type="ready")
            send(old, type="decode-error", detail="stale")
            send(old, type="dialogue", game="rewrite", text="obsolete")
            old.on.call_args.args[1]("process-terminated", None)

        def next_load():
            send(new, type="dialogue", game="rewrite", text="before readiness")
            send(new, type="ready")
            send(old, type="dialogue", game="rewrite", text="late")
            send(new, type="dialogue", game="sen3", text="wrong game")
            send(new, type="decode-error", detail="bad string")
            for _ in range(2):
                send(new, type="dialogue", game="rewrite", text="「𠮷…\n　Ａ！」")
            new.create_script.return_value.on.call_args.args[1]({"type": "error", "description": "end test"}, None)

        old.create_script.return_value.load.side_effect = first_load
        new.create_script.return_value.load.side_effect = next_load
        with patch.object(capture, "sleep"), self.assertRaisesRegex(capture.CaptureError, "script failure: end test"):
            capture.run_capture(self.frida, rewrite)
        self.assertEqual(self.device.attach.call_args_list, [call(10), call(15)])
        source = rewrite.SCRIPT.read_text(encoding="utf-8")
        for session in old, new:
            session.create_script.assert_called_once_with(source, name="rewrite", runtime="qjs")
            session.create_script.return_value.unload.assert_called_once_with()
            session.detach.assert_called_once_with()
        status = self.err.getvalue()
        self.assertEqual(status.count("Waiting for SiglusEngine.exe"), 2)
        self.assertIn("Game exited.", status)
        self.assertEqual(status.count("rewrite: ready."), 1)
        self.assertNotIn("stale", status)
        self.assertIn("bad string", status)
        self.assertEqual(self.out.getvalue(), "「𠮷…\n　Ａ！」\n\n" * 2)

    def test_initialization_failure_and_session_loss(self):
        for event, reason in [
            (("message", {"type": "error", "description": "hook rejected"}), "initialization failure: hook rejected"),
            (("detached", ("connection-terminated", None)), "detached unexpectedly"),
        ]:
            queue = Queue()
            queue.put(event)
            with self.subTest(event=event), self.assertRaisesRegex(capture.CaptureError, reason):
                capture.receive(queue, rewrite.GAME_ID)
        self.assertNotIn("ready", self.err.getvalue())
        self.assertEqual(self.out.getvalue(), "")
