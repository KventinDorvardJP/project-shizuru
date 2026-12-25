"""Synthetic positions and verified-session doubles. No game files or Frida needed."""

import io
import unittest
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
from pathlib import Path
from threading import Event, Timer
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shizuru import capture, overlay_backend
from shizuru.engines.siglus.rewrite import music, music_files, rewrite
from shizuru.music import MusicContext, _Announcements


TABLE = [["bgm001", "BGM001", 0, -1, 0], ["BGM051", "bgm051", 0, -1, 44100]]
FRAMES = {"BGM001": 441000, "BGM051": 882000}
TITLES = {"BGM001": "テスト"}
STEP = 44100  # 250 ms in bytes
RING = STEP * 32


def reading(position, *, index=0, row=0, cursor=None, instance=1):
    end = 4 * FRAMES[TABLE[row][0].upper()]
    active = dict(type=0, row=row, sound=True, fmt=[2, 16, 44100, end], started=1,
                  loop=1, ready=0, fadeIn=0, fadeOut=0, keep=0, start=0, end=end,
                  repeat=4 * TABLE[row][4], gains=[255] * 8, pos=position, size=RING,
                  cursor=position % RING if cursor is None else cursor)
    other = dict(sound=None, started=0, ready=0, fadeIn=0, fadeOut=0)
    slots = [active, other] if index == 0 else [other, active]
    return dict(instance=instance, named=True, cue=row, id=index, loop=1, movie=[True, ""],
                pause=0, delay=0, volume=255, slots=slots)


class BgmTrackerTests(unittest.TestCase):
    def setUp(self):
        self.tracker = music.BgmTracker(TABLE, FRAMES)
        self.at = 0

    def poll(self, state, opened=("BGM001",), *, interval=0.25, elapsed=0.005):
        self.at += interval
        return self.tracker.observe(state, opened, self.at, elapsed)

    def test_midtrack_both_slots_and_same_cue_restart(self):
        for slot in (0, 1):
            for instance in (1, 2):
                with self.subTest(slot=slot, instance=instance):
                    self.assertIsNone(self.poll(reading(4 * STEP, index=slot, instance=instance)))
                    self.assertEqual(self.poll(reading(5 * STEP, index=slot, instance=instance)), "BGM001")
                    self.assertIsNone(self.poll(reading(6 * STEP, index=slot, instance=instance + 1)))
                    self.assertIsNone(self.poll(None))

    def test_registration_requires_unique_name_exact_stem_supported_span_and_local_file(self):
        a = TABLE[0]
        for table in ([["bgm999", "bgm001", 0, -1, 0]], [["BGM058", "BGM058", 0, -1, 0]],
                      [a, ["BGM001", "bgm002", 0, -1, 0]], [a, ["alias1", "bgm001", 0, -1, 0]],
                      [[*a[:2], 1, -1, 0]], [[*a[:2], 0, 1, 0]], [[*a[:2], 0, -1, -1]],
                      [[*a[:2], 0, -1, FRAMES["BGM001"]]], [a, []], None):
            with self.subTest(table=table):
                self.tracker = music.BgmTracker(table, FRAMES)
                self.assertIsNone(self.poll(reading(0), ()))
                self.assertIsNone(self.poll(reading(STEP), ()))

    def test_requests_and_setup_never_qualify_without_progress(self):
        stalled = reading(0)
        stalled["events"] = ["request", "result", "request"]
        for _ in range(3):
            self.assertIsNone(self.poll(stalled))
        self.assertEqual(self.poll(reading(STEP)), "BGM001")
        self.assertIsNone(self.poll(reading(STEP)))
        self.assertEqual(self.poll(reading(2 * STEP)), "BGM001")

    def test_prepare_pause_release_fade_and_incomplete_samples_require_fresh_progress(self):
        for index, changes in ((None, dict(id=-1, cue=1, named=False, pause=1, delay=7,
                                          volume=0, loop=0, movie=[False, "named"], slots=[])),
                               (0, dict(row=1, type=1, ready=1, started=0, fadeIn=1, fadeOut=1,
                                        keep=1, gains=[255] * 7 + [0], sound=False, fmt=None,
                                        start=4, end=24, repeat=4, size=0, cursor=RING, pos=-4)),
                               (1, dict(started=1, ready=1, fadeOut=1, sound=True))):
            for field, value in changes.items():
                with self.subTest(index=index, field=field):
                    bad = reading(STEP)
                    target = bad if index is None else bad["slots"][index]
                    target[field] = value
                    self.assertIsNone(self.poll(None))
                    self.assertIsNone(self.poll(reading(0)))
                    self.assertIsNone(self.poll(bad))
                    self.assertIsNone(self.poll(reading(2 * STEP)))
                    self.assertEqual(self.poll(reading(3 * STEP)), "BGM001")
        self.assertIsNone(self.poll({"id": 0}))
        self.assertIsNone(self.poll(reading(4 * STEP)))

    def test_file_guard_can_veto_first_or_later_poll_and_never_restore_a_parked_file(self):
        for opened in (None, ("BGM051",), ("BGM001", "BGM051"), ("BGM001", "BGM001")):
            with self.subTest(opened=opened):
                self.assertIsNone(self.poll(reading(0), opened))
                self.assertIsNone(self.poll(reading(STEP)))
                self.assertEqual(self.poll(reading(2 * STEP)), "BGM001")
                self.assertIsNone(self.poll(reading(3 * STEP), opened))
                self.assertIsNone(self.poll(reading(4 * STEP)))
                self.assertIsNone(self.poll(reading(4 * STEP)))
                self.assertEqual(self.poll(reading(5 * STEP), ()), "BGM001")

    def test_position_bounds_inconsistent_motion_stale_or_slow_read(self):
        for bad in (reading(1), reading(STEP, cursor=STEP - 4), reading(3 * STEP),
                    reading(4 * FRAMES["BGM001"] + 4)):
            self.assertIsNone(self.poll(None))
            self.assertIsNone(self.poll(reading(0)))
            self.assertIsNone(self.poll(bad))
        self.assertIsNone(self.poll(reading(0), interval=0.5))
        self.assertIsNone(self.poll(reading(STEP), interval=0.5))
        self.assertIsNone(self.poll(reading(2 * STEP), elapsed=0.25))
        self.assertIsNone(self.poll(reading(3 * STEP)))

    def test_real_announcements_ring_wrap_registered_loop_no_duplicates_and_genuine_returns(self):
        lines = []
        display = _Announcements("fresh", lines.append)
        end, repeat = 4 * FRAMES["BGM051"], 4 * TABLE[1][4]
        sequence = [reading(RING - STEP), reading(RING), reading(RING + STEP),
                    reading(end - STEP - 400, row=1, cursor=0),
                    reading(end - 400, row=1, cursor=STEP),
                    reading(repeat + STEP - 400, row=1, cursor=2 * STEP),
                    reading(0), reading(STEP)]
        for i, state in enumerate(sequence):
            now = 0.25 * i
            event = self.tracker.observation("fresh", i, state, (), now, 0.001, TITLES)
            display.observe(event, now)
        self.assertEqual([line for line in lines if "candidate" in line], [
            "streaming candidate [native-position] rewrite:BGM001 — テスト",
            "streaming candidate [native-position] rewrite:BGM051",
            "streaming candidate [native-position] rewrite:BGM001 — テスト",
        ])
        self.assertFalse(any("stopped" in line for line in lines))

    def test_wrong_repeat_point_and_non_looping_rewind_are_not_progress(self):
        end = 4 * FRAMES["BGM051"]
        self.assertIsNone(self.poll(reading(end - STEP, row=1, cursor=0), ()))
        self.assertIsNone(self.poll(reading(0, row=1, cursor=STEP), ()))
        for position, cursor in ((end - STEP, 0), (4 * TABLE[1][4], STEP)):
            state = reading(position, row=1, cursor=cursor)
            state["loop"] = state["slots"][0]["loop"] = 0
            self.assertIsNone(self.poll(state, ()))

    def test_same_title_edits_keep_distinct_card_keys_and_original_menu_evidence(self):
        # Row 0 now represents the reviewed version with a menu panel.
        table = [["BGM055", "bgm055", 0, -1, 0], TABLE[1]]
        frames = {"BGM055": FRAMES["BGM001"], "BGM051": FRAMES["BGM051"]}
        titles = {"BGM055": "例（演奏）"}
        releases = {"BGM055": dict(album="Fixture", cover="rewrite-fixture", hashes=("a" * 64,))}
        for labels in (titles, {}):
            tracker = music.BgmTracker(table, frames)
            rows, lines = [], []
            display = _Announcements("fresh", lines.append, overlay_backend._music_updates("fixture", emit=rows.append))
            for i, row in enumerate((0, 0, 1, 1, 0, 0)):
                at = 0.25 * i
                event = tracker.observation("fresh", i, reading(i * STEP, row=row), (), at, 0.001, labels, releases)
                display.observe(event, at)
            changes = [r for r in rows if r["state"] == "candidate"]
            self.assertEqual([r["track"] for r in changes], ["rewrite:BGM055", "rewrite:BGM051", "rewrite:BGM055"])
            self.assertEqual([r["title"] for r in changes], [labels.get("BGM055")] * 3)
            cover = "rewrite-fixture" if labels else None
            self.assertEqual([r["cover"] for r in changes], [cover, None, cover])
            self.assertEqual((changes[1]["album"], changes[1]["hashes"]), (None, []))
            self.assertIn("streaming candidate [native-position] rewrite:BGM051" + (" — 例（演奏）" if labels else ""),
                          lines)
            self.assertNotIn("BGM051", labels)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.image = Path(__file__).with_name(rewrite.IMAGE_NAME)
        self.target = SimpleNamespace(pid=10, name=self.image.name, parameters={"path": str(self.image)})
        self.device = Mock()
        self.device.enumerate_processes.return_value = [self.target]
        self.frida = SimpleNamespace(get_local_device=lambda: self.device, ProcessNotFoundError=ProcessLookupError,
                                     InvalidOperationError=RuntimeError)
        self.cancel = Event()
        self.sources = Mock(frames=FRAMES, titles=TITLES)
        self.sources.alive.return_value = True
        self.sources.scan.return_value = ("BGM001",)
        self.closed = Event()

        @contextmanager
        def open_sources(context, cancel):
            try:
                yield self.sources
            finally:
                self.closed.set()

        self.open = self.enterContext(patch.object(music_files, "open_sources", side_effect=open_sources))
        self.script = Mock()
        self.rpc = self.script.exports_sync
        self.context = MusicContext("rewrite", rewrite.IMAGE_SHA256, 10, self.image, "fresh", 1,
                                    create_script=Mock(return_value=self.script))

    def test_cancel_wrong_session_and_stale_lookup_do_not_load_native_reader(self):
        for changes in (dict(game="sen3"), dict(build="other"), dict(create_script=None)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                list(rewrite.observe_music(replace(self.context, **changes), self.cancel))
        self.open.assert_not_called()
        self.open.side_effect = music_files.LookupUnavailable()
        event, = rewrite.observe_music(self.context, self.cancel)
        self.assertEqual(event.state, "unknown")
        self.assertIn("Rewrite+ OST preparation", event.evidence)
        self.cancel.set()
        self.assertEqual(list(rewrite.observe_music(self.context, self.cancel)), [])
        self.open.assert_called_once()
        self.context.create_script.assert_not_called()

    def test_startup_gap_then_fresh_progress_and_cancel_mid_read(self):
        self.rpc.poll.side_effect = [None, dict(table=TABLE, state=reading(0)), dict(state=reading(STEP)),
                                     dict(state=reading(2 * STEP))]
        clock = [0.25 * i + elapsed for i in range(4) for elapsed in (0, 0.001, 0.002)]
        with (patch.object(self.cancel, "wait", return_value=False), patch.object(music, "monotonic", side_effect=clock),
              patch.object(music_files, "load_releases") as releases):
            events = rewrite.observe_music(self.context, self.cancel)
            self.assertEqual(next(events).state, "unknown")
            self.assertEqual(next(events).state, "unknown")
            self.assertEqual(next(events).source, "rewrite:BGM001")
            self.sources.scan.side_effect = lambda cancel: cancel.set()
            self.assertEqual(list(events), [])
            releases.assert_not_called()
        self.assertTrue(self.closed.is_set())
        self.script.load.assert_called_once()
        self.rpc.verify.assert_called_once_with(10)
        self.script.unload.assert_called_once()
        self.assertEqual(self.sources.scan.call_count, 3)

    def test_overlay_cards_and_terminal_share_one_ready_gated_observer_and_movie_clear(self):
        session = self.device.attach.return_value
        dialogue = Mock()
        session.create_script.side_effect = [dialogue, self.script]
        dialogue.load.side_effect = lambda: dialogue.on.call_args.args[1](
            {"type": "send", "payload": {"type": "ready"}}, None)
        self.rpc.poll.side_effect = [dict(table=TABLE, state=reading(0)), dict(state=reading(STEP)),
                                     dict(state=reading(2 * STEP)), dict(state=dict(reading(3 * STEP),
                                                                                 movie=[True, "movie"]))]
        releases = {"BGM001": dict(album="Fixture", cover="rewrite-fixture", hashes=("a" * 64,))}
        lines, rows, stop = [], [], Event()

        @contextmanager
        def transport(*args, **kwargs):
            def emit(row, **kwargs):
                rows.append(row)
                if row.get("state") == "unknown" and row.get("sequence") == 4:
                    stop.set()
            yield emit, stop

        self.script.load.side_effect = lambda: lines.append("music script loaded")
        timeout = Timer(5, stop.set)
        self.addCleanup(timeout.cancel)
        timeout.start()
        with (patch.object(capture, "verify_image"), patch.object(capture, "status", lines.append),
              patch.object(overlay_backend, "_transport", transport),
              patch.object(music_files, "load_releases", return_value=releases) as load):
            overlay_backend.run_rewrite_overlay_backend(self.frida, ost=True, ost_cards=True)
        self.device.attach.assert_called_once_with(10)
        self.assertTrue(any("rewrite: ready" in line for line in lines[:lines.index("music script loaded")]))
        self.open.assert_called_once()
        self.assertTrue(self.open.call_args.args[0].cards)
        load.assert_called_once()
        self.assertEqual(session.create_script.call_count, 2)
        self.assertEqual(sum("candidate" in line for line in lines), 1)
        self.assertEqual([r["type"] for r in rows], ["session-start", *(["music"] * 4), "session-end"])
        self.assertTrue(all(r["session_id"] == rows[0]["session_id"] for r in rows))
        self.assertEqual([r["state"] for r in rows[1:-1]], ["unknown", "candidate", "candidate", "unknown"])
        self.assertEqual([r["sequence"] for r in rows[1:-1]], [1, 2, 3, 4])
        self.assertEqual(rows[2]["track"], "rewrite:BGM001")
        self.assertEqual(rows[2]["title"], TITLES["BGM001"])
        self.assertEqual(rows[2]["cover"], "rewrite-fixture")
        self.assertEqual(rows[2]["hashes"], ["a" * 64])
        self.assertTrue(self.closed.is_set())
        self.script.unload.assert_called_once()
        dialogue.unload.assert_called_once()
        session.detach.assert_called_once()

    def test_disabled_and_detach_before_ready_open_no_music_resources(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                session = Mock()
                self.device.attach.return_value = session
                dialogue = session.create_script.return_value

                def load():
                    send = dialogue.on.call_args.args[1]
                    if enabled:
                        session.on.call_args.args[1]("process-terminated", None)
                    send({"type": "send", "payload": {"type": "ready"}}, None)
                    send({"type": "error", "description": "end test"}, None)

                dialogue.load.side_effect = load
                with patch.object(capture, "verify_image"), patch.object(capture, "status"), \
                        patch.object(capture, "sleep", side_effect=KeyboardInterrupt), \
                        self.assertRaises(KeyboardInterrupt if enabled else capture.CaptureError):
                    capture.run_capture(self.frida, rewrite, ost=enabled)
                self.open.assert_not_called()
                session.create_script.assert_called_once()
                session.detach.assert_called_once()

    def test_capture_ready_gates_script_and_failed_music_rpc_preserves_dialogue_and_cleanup(self):
        session = self.device.attach.return_value
        dialogue = Mock()
        session.create_script.side_effect = [dialogue, self.script]
        ready, stop = Event(), Event()
        lines = []

        def send(payload):
            dialogue.on.call_args.args[1]({"type": "send", "payload": payload}, None)

        def status(line):
            lines.append(line)
            if "rewrite: ready" in line:
                ready.set()
            if "OST unavailable" in line:
                send(dict(type="dialogue", game="rewrite", text="例"))
                dialogue.on.call_args.args[1]({"type": "error", "description": "end test"}, None)

        self.rpc.verify.side_effect = ValueError("private failure")
        self.script.load.side_effect = lambda: self.assertTrue(ready.is_set())
        dialogue.load.side_effect = lambda: send(dict(type="ready"))
        timeout = Timer(3, stop.set)
        self.addCleanup(timeout.cancel)
        timeout.start()
        with patch.object(capture, "verify_image"), patch.object(capture, "status", status), \
                redirect_stdout(io.StringIO()) as stdout, self.assertRaisesRegex(capture.CaptureError, "end test"):
            capture.run_capture(self.frida, rewrite, ost=True, stop=stop)
        self.assertEqual(stdout.getvalue(), "例\n\n")
        self.assertIn("rewrite: OST unavailable (ValueError).", lines)
        self.assertTrue(self.closed.is_set())
        self.device.attach.assert_called_once_with(10)
        self.assertEqual(session.create_script.call_count, 2)
        self.rpc.poll.assert_not_called()
        self.script.unload.assert_called_once()
        dialogue.unload.assert_called_once()
        session.detach.assert_called_once()
