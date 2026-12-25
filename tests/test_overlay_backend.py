import io
import json
import math
import os
import sys
from dataclasses import replace
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Event
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

from shizuru import overlay_backend
from shizuru.music import Observation, _Announcements


class OverlayBackendTests(unittest.TestCase):
    def test_music_menu_heading_is_scoped_to_one_overlay_result_without_changing_terminal(self):
        heading = "【プレストーリー】"
        detail = "page uses controls outside the ordinary geometry path"

        def capture(frida, adapter, *, source, overlay, stop, **options):
            with overlay(123, None) as diagnostics:
                for page, text in enumerate((heading, heading + "続き", "【別の見出し】", "通常の台詞"), 1):
                    diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": text, "pageId": page})
                    for _ in range(2):
                        diagnostics.handle({"type": "page-runs", "pageId": page, "visits": 0,
                                            "dismissalBound": False, "error": detail})
                    diagnostics.clear("native-close")

        for logging, ost, cards in ((False, True, True), (True, True, True), (True, True, False), (False, False, False)):
            protocol, terminal = io.StringIO(), io.StringIO()
            with (self.subTest(logging=logging, ost=ost, cards=cards),
                  patch.object(overlay_backend.sys, "stdout", protocol),
                  patch.object(overlay_backend.sys, "stderr", terminal),
                  patch.object(overlay_backend, "Thread"),
                  patch.object(overlay_backend, "run_capture", side_effect=capture)):
                overlay_backend.run_overlay_backend(Mock(), logging=logging, lookup=True, ost=ost, ost_cards=cards)
                rows = list(map(json.loads, protocol.getvalue().splitlines()))
                marked = [r for r in rows if "music_menu_heading" in r]
                self.assertEqual(marked, [rows[2]] if cards else [])
                if cards:
                    self.assertIs(rows[2]["music_menu_heading"], True)
                    self.assertEqual((rows[2]["state"], rows[2]["position_revision"]), ("unavailable", 1))
                if not logging:
                    self.assertTrue(all("text" not in r and "lookup_text" not in r for r in rows))
                    self.assertNotIn(heading, terminal.getvalue())
                self.assertNotIn("music_menu_heading", terminal.getvalue())
                self.assertTrue(all("music_menu_heading" not in r.get("terminal_diagnostic", "") for r in rows))

    def test_music_menu_heading_rejects_other_native_or_ocr_results(self):
        event = dict(type="active-page", state="unavailable", position_source="native-qualified",
                     position_revision=1, dismissal_bound=False, visits=0, cells=[],
                     detail="page uses controls outside the ordinary geometry path")
        for field, value in dict(type="position-native", state="pending", position_source="ocr",
                                 position_revision=2, dismissal_bound=True, visits=1, cells=[{}],
                                 detail="unrelated failure").items():
            with self.subTest(field=field):
                self.assertFalse(overlay_backend.sen3.is_music_menu_heading("【プレストーリー】", {**event, field: value}))

    def test_ost_enabled_forwarded_to_capture_only_on_opt_in(self):
        for enabled, cards in ((False, False), (True, False), (False, True), (True, True)):
            with (
                patch.object(overlay_backend.sys, "stdout", io.StringIO()),
                patch.object(overlay_backend.sys, "stderr", io.StringIO()),
                patch.object(overlay_backend, "Thread"),
                patch.object(overlay_backend, "run_capture") as capture,
            ):
                overlay_backend.run_overlay_backend(Mock(), ost=enabled, ost_cards=cards)
                capture.assert_called_once()
                self.assertEqual("music_updates" in capture.call_args.kwargs, enabled and cards)
                if enabled:
                    self.assertIs(capture.call_args.kwargs["ost"], True)
                else:
                    self.assertNotIn("ost", capture.call_args.kwargs)

    def test_rewrite_card_scheduling_leaves_other_modes_and_shorter_intervals_alone(self):
        with (patch.object(overlay_backend, "Thread"), patch.object(overlay_backend, "run_capture"),
              patch.object(sys, "getswitchinterval", return_value=0.005) as interval,
              patch.object(sys, "setswitchinterval") as change):
            for options in ({}, {"english": "strict"}, {"english": "strict", "ost": True},
                            {"english": "strict", "ost_cards": True}, {"ost": True, "ost_cards": True}):
                overlay_backend.run_rewrite_overlay_backend(None, **options)
            overlay_backend.run_overlay_backend(None, ost=True, ost_cards=True, official_index="fixture")
            for prior in (0.0005, 0.001):
                interval.return_value = prior
                overlay_backend.run_rewrite_overlay_backend(None, ost=True, ost_cards=True, english="strict")
            change.assert_not_called()

    def test_rewrite_cards_with_english_restore_exact_interval_on_return_and_interrupt(self):
        self.addCleanup(sys.setswitchinterval, math.nextafter(sys.getswitchinterval(), math.inf))
        sys.setswitchinterval(0.007)  # The float returned by CPython is just below 7 ms.
        prior = sys.getswitchinterval()
        observed = []

        def capture(*args, **kwargs):
            observed.append(sys.getswitchinterval())
            if len(observed) == 2:
                raise KeyboardInterrupt

        with (patch.object(overlay_backend, "Thread"), patch.object(overlay_backend, "run_capture", capture)):
            overlay_backend.run_rewrite_overlay_backend(None, ost=True, ost_cards=True, english="strict")
            self.assertEqual(sys.getswitchinterval(), prior)
            with self.assertRaises(KeyboardInterrupt):
                overlay_backend.run_rewrite_overlay_backend(None, ost=True, ost_cards=True, english="record-candidate")
            self.assertEqual(sys.getswitchinterval(), prior)
        self.assertEqual(observed, [0.001, 0.001])

    def test_music_records_keep_same_track_variants_across_renewals(self):
        rows, lines = [], []
        publish = overlay_backend._music_updates("session", emit=rows.append)
        display = _Announcements("generation", lines.append, publish)
        first = Observation("generation", 1, 10, 11, "candidate", "cue", "reads",
                            track="work", title="曲", variant="vocal")
        display.observe(first, 10)
        display.observe(replace(first, sequence=2, observed_at=10.25, expires_at=11.25), 10.25)
        # Change only the variant, keeping the track, title and current expiry.
        changed = replace(first, sequence=3, observed_at=10.5, expires_at=11.25, variant="instrumental")
        display.observe(changed, 10.5)
        display.observe(replace(changed, sequence=4, observed_at=10.75, expires_at=11.75), 10.75)
        self.assertEqual([row["track"] for row in rows], ["work"] * 4)
        self.assertEqual([row["variant"] for row in rows], ["vocal", "vocal", "instrumental", "instrumental"])
        self.assertEqual(len(lines), 2)
        display.observe(replace(changed, sequence=5, observed_at=11, expires_at=12, track=None, variant=None), 11)
        self.assertEqual(rows[-1]["track"], "cue")
        self.assertNotIn("variant", rows[-1])
        display.clear("observer ended")
        self.assertNotIn("variant", rows[-1])

    def test_music_records_preserve_sample_age_and_sequence_across_renewals_and_clears(self):
        protocol = io.StringIO()
        lines = []

        def capture(frida, adapter, *, source, overlay, stop, ost, music_updates):
            with overlay(123, None) as diagnostic:
                send = music_updates(diagnostic.session_id)
                display = _Announcements("generation", lines.append, send)
                sample = Observation("generation", 1, 10, 12.5, "candidate", "cue", "reads",
                                     track="work", title="曲", album="アルバム", cover="release", hashes=("a" * 64,))
                display.observe(sample, 10.5)
                display.observe(replace(sample, sequence=2, observed_at=10.5), 10.5)
                display.observe(replace(sample, generation="old", sequence=3, track="late"), 10.5)
                display.observe(replace(sample, sequence=3, observed_at=10.5, expires_at=13), 10.5)
                display.expire(13)
                display.observe(replace(sample, sequence=4, observed_at=10.75, expires_at=11), 13)
                display.observe(replace(sample, sequence=5, observed_at=13, expires_at=15.5, title=None), 13)
                display.observe(Observation("generation", 6, 13, 13, "unknown", "", "conflict"), 13)
                display.observe(Observation("generation", 7, 13, 14, "stopped", "", "stop"), 13)
                display.clear("observer ended")

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", io.StringIO()),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
            patch.object(overlay_backend, "monotonic", side_effect=[10.5] * 2 + [13] * 5),
            patch.object(overlay_backend, "time_ns", side_effect=[100_500_000_000] * 2 + [103_000_000_000] * 5),
        ):
            overlay_backend.run_overlay_backend(Mock(), ost=True, ost_cards=True)

        start, *rows, end = list(map(json.loads, protocol.getvalue().splitlines()))
        self.assertEqual((start["type"], end["type"]), ("session-start", "session-end"))
        self.assertTrue(all(r["session_id"] == start["session_id"] and r["type"] == "music" for r in rows))
        self.assertEqual([r["sequence"] for r in rows], list(range(1, 8)))
        self.assertEqual([r["state"] for r in rows],
                         ["candidate", "candidate", "unknown", "candidate", "unknown", "stopped", "unknown"])
        self.assertEqual(rows[0], {
            "type": "music", "session_id": start["session_id"], "sequence": 1, "state": "candidate",
            "observed_ms": 100000, "expires_ms": 102500, "track": "work", "title": "曲", "album": "アルバム",
            "cover": "release", "hashes": ["a" * 64],
        })
        self.assertEqual((rows[1]["observed_ms"], rows[1]["expires_ms"]), (100500, 103000))
        self.assertEqual((rows[2]["observed_ms"], rows[2]["expires_ms"]), (103000, 103000))
        self.assertIsNone(rows[3]["title"])
        self.assertTrue(all("track" not in row for row in rows if row["state"] != "candidate"))
        self.assertEqual(sum("streaming candidate" in line for line in lines), 2)

    def test_collection_receives_dialogue_translation_placement_and_final_writer_receipt_before_ack(self):
        from shizuru.engines.phyre.sen3.sen3_collection import session_evidence
        from shizuru.engines.phyre.sen3.sen3_specimens import SpecimenLimits

        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        index = root / "fixture-index"
        index.write_bytes(b"fixture")
        stdin = self.enterContext(TemporaryFile())
        protocol = io.StringIO()
        thread = Mock()
        translated = Queue()
        write = protocol.write

        def record(line):
            write(line)
            event = json.loads(line)
            if event["type"] == "translation-page":
                translated.put(event)
            return len(line)

        protocol.write = record
        launch = "d" * 32
        writer = Mock()

        def capture(frida, adapter, *, source, overlay, stop, specimen_factory):
            with overlay(123, root / "game.exe") as diagnostic:
                session = diagnostic.session_id
                specimen_factory(session, 123, source)
                collection = writer.call_args.kwargs["collection"]
                self.assertEqual(collection.launch, launch)
                for page in (1, 2):
                    diagnostic.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": "文",
                                       "pageId": page, "script_identity": {"pc": page}})
                    self.assertEqual(translated.get(timeout=3)["page_id"], page)
                    diagnostic.handle({"type": "page-runs", "pageId": page, "dismissalBound": True,
                                       "runs": [{"text": "文", "x": 10, "y": 10, "height": 30, "advances": [20]}]})
                # The parent can send a presentation decision immediately before closing stdin.
                stdin.write(json.dumps({"type": "subtitle-placement", "session_id": session, "page_id": 2,
                                        "state": "unavailable", "reason": "no-safe-edge", "eligible": True,
                                        "position": "auto"}).encode() + b"\n")
                stdin.seek(0)
                thread.call_args.kwargs["target"]()
                self.assertTrue(stop.is_set())
                diagnostic.clear()
                # The specimen drain runs after EOF. These are durable control receipts.
                for page in (1, 2):
                    collection.saved({"session": {"session_id": session, "collection_launch": launch},
                                      "native": {"page_id": page, "record_id": page, "final": True, "kind": "control"}})

        def lookup(identity):
            if identity["pc"] == 1:
                return {"state": "unavailable", "reason": "command-unmapped"}
            return {"state": "available", "text": "fixture"}

        with (
            patch.dict(os.environ, {"SHIZURU_COLLECTION_ROOT": str(root), "SHIZURU_COLLECTION_LAUNCH": launch}),
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stdin", stdin),
            patch.object(overlay_backend.sys, "stderr", io.StringIO()),
            patch.object(overlay_backend, "Thread", thread),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
            patch.object(overlay_backend, "open_official_english", return_value=lookup),
            patch("shizuru.engines.phyre.sen3.sen3_specimens.SpecimenWriter", writer),
            patch("shizuru.engines.phyre.sen3.sen3_ocr.OcrFallback"),
        ):
            overlay_backend.run_overlay_backend(Mock(), logging=True, specimens=SpecimenLimits(),
                                                official_index=index, auto_subtitles=True)

        rows = list(map(json.loads, protocol.getvalue().splitlines()))
        reports = [r for r in rows if r["type"] == "collection-counts"]
        self.assertEqual(reports[0]["pending"]["total"], 0)
        self.assertEqual(reports[-1]["session"], {"total": 2, "native": 0, "english": 1, "placement": 1})
        self.assertEqual(reports[-1]["gaps"], 0)
        self.assertEqual(rows[-1], {"type": "overlay-capture-stopped"})
        session = next(r["session_id"] for r in rows if r["type"] == "session-start")
        evidence = session_evidence(root, session)
        self.assertEqual(evidence["metadata"]["index"]["path"], str(index))
        self.assertEqual(evidence["occurrences"][1]["reasons"], {"placement": "no-safe-edge"})

    def test_collector_off_does_not_initialize_accounting_or_open_collection_root(self):
        protocol = io.StringIO()

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as diagnostic:
                diagnostic.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": "試験", "pageId": 1})

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", io.StringIO()),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
            patch("shizuru.engines.phyre.sen3.sen3_collection.Collection") as collection,
            patch("shizuru.engines.phyre.sen3.sen3_archive.collection_root") as root,
        ):
            overlay_backend.run_overlay_backend(Mock())
        collection.assert_not_called()
        root.assert_not_called()
        self.assertNotIn("collection-counts", protocol.getvalue())

    def test_optional_mouse_source_failure_preserves_capture_and_keyboard_events(self):
        protocol = io.StringIO()
        mouse = UUID("11e78a42-e305-4189-840e-241c6b92ce5b")
        load = overlay_backend.positioning_source
        self.assertIn(r"Local\\ShizuruMouse-" + str(mouse), load(mouse_lookup=mouse))
        self.assertNotIn("function installMouseRecenter", load())

        def source(**flags):
            if flags.get("mouse_lookup") is not None:
                raise FileNotFoundError("fixture missing optional adapter")
            return load(**flags)

        def capture(frida, adapter, *, source, overlay, stop):
            self.assertNotIn("function installMouseRecenter", source)
            with overlay(123, None) as diagnostics:
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": "試験", "pageId": 1})
                diagnostics.publish_position("sampled", dismissal_bound=True)

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", io.StringIO()),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "positioning_source", side_effect=source),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock(), lookup=True, mouse_lookup=mouse)

        start, failure, opened, sampled, end = map(json.loads, protocol.getvalue().splitlines())
        self.assertEqual(failure["type"], "mouse-lookup")
        self.assertEqual(failure["state"], "unavailable")
        self.assertEqual(failure["session_id"], start["session_id"])
        self.assertEqual(opened["state"], "pending")
        self.assertEqual(sampled["lookup_text"], "試験")
        self.assertEqual(end["type"], "session-end")

    def test_translation_uses_current_and_late_identity_without_waiting_for_cells(self):
        protocol = io.StringIO()
        translated = Queue()
        original_write = protocol.write

        def write(line):
            count = original_write(line)
            event = json.loads(line)
            if event["type"] == "translation-page":
                translated.put(event)
            return count

        protocol.write = write
        image = Path("game/bin/x64") / overlay_backend.sen3.IMAGE_NAME
        first = {"pc": 64, "page_start": 0, "page_end": 12}
        continuation = {"pc": 64, "page_start": 13, "page_end": 25}
        system = {"pc": 128, "opcode": 0x22, "page_start": 0, "page_end": 12, "page_boundary": 2}
        system_plan = {"family": "system-color", "entry": "exact-start"}
        provider = Mock(side_effect=lambda identity: {"state": "available", "text": "Official English",
                                                     "source": identity})

        def capture(frida, adapter, *, source, overlay, stop):
            def display(diagnostic, page, **identity):
                diagnostic.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": "同じ台詞",
                                   "pageId": page, **identity})

            with overlay(123, image) as diagnostics:
                display(diagnostics, 1, script_identity=first)
                self.assertEqual(translated.get(timeout=2)["source"], first)
                display(diagnostics, 2, script_identity_status="awaiting-textbox")
                self.assertEqual(translated.get(timeout=2)["reason"], "identity-unavailable")
                diagnostics.publish_position("unavailable", detail="fixture")
                diagnostics.handle({"type": "script-identity", "game": adapter.GAME_ID, "pageId": 2,
                                    "script_identity_status": "qualified", "script_identity": continuation})
                self.assertEqual(translated.get(timeout=2)["source"], continuation)
                diagnostics.clear("native-close")
                display(diagnostics, 3, script_identity=first)
                self.assertEqual(translated.get(timeout=2)["source"], first)
                display(diagnostics, 4, nativePlan=system_plan, script_identity_status="awaiting-textbox")
                self.assertEqual(translated.get(timeout=2)["reason"], "identity-unavailable")
                diagnostics.publish_position("unavailable", detail="fixture")
                late = {"type": "script-identity", "game": adapter.GAME_ID, "pageId": 4,
                        "script_identity_status": "qualified", "script_identity": system}
                diagnostics.handle(late)
                self.assertEqual(translated.get(timeout=2)["source"], system)
                diagnostics.clear("native-close")
                diagnostics.handle(late)

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", io.StringIO()),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
            patch.object(overlay_backend, "open_official_english", return_value=provider) as open_provider,
        ):
            overlay_backend.run_overlay_backend(Mock(), logging=True, official_index="index")

        open_provider.assert_called_once_with(image, "index")
        self.assertEqual([call.args[0] for call in provider.call_args_list], [first, continuation, first, system])
        rows = list(map(json.loads, protocol.getvalue().splitlines()))
        system_events = [row for row in rows if row.get("page_id") == 4 and
                         row["type"] in ("active-page", "script-identity")]
        self.assertEqual([(row["type"], row["state"]) for row in system_events], [
            ("active-page", "pending"), ("active-page", "unavailable"),
            ("script-identity", "qualified"), ("active-page", "invalidated"),
        ])
        self.assertEqual(system_events[0]["presentation"], system_plan)
        self.assertEqual(system_events[0]["native_admission"], "system-color")
        self.assertEqual(system_events[2]["script_identity"], system)
        self.assertEqual(system_events[3]["reason"], "native-close")
        self.assertEqual([row["type"] for row in rows
                          if row["type"].startswith("session")], ["session-start", "session-end"])

    def test_active_voice_and_page_lookups_retire_independently_without_touching_ocr(self):
        protocol = io.StringIO()
        results = Queue()
        write = protocol.write

        def collect(line):
            count = write(line)
            event = json.loads(line)
            if event["type"] in ("translation-page", "translation-active-voice"):
                results.put(event)
            return count

        protocol.write = collect
        image = Path("game/bin/x64") / overlay_backend.sen3.IMAGE_NAME
        page_started, page_release, voice_started, voice_release = (Event() for _ in range(4))
        self.addCleanup(page_release.set)
        self.addCleanup(voice_release.set)

        def page_lookup(identity):
            page_started.set()
            page_release.wait(5)
            return {"state": "available", "text": "Ordinary page"}

        def voice_lookup(identity):
            voice_started.set()
            voice_release.wait(5)
            return {"state": "available", "text": "Current line", "source": {"record_index": identity["record_index"]}}

        row = {"record_index": 5, "japanese_text": "試験用の台詞"}
        provider = Mock(side_effect=voice_lookup)

        def capture(frida, adapter, *, source, overlay, stop):
            self.assertIn("function installActiveVoice", source)
            with overlay(123, image) as diagnostic:
                def voice(number, state="pending", **fields):
                    diagnostic.handle({"type": "active-voice", "game": adapter.GAME_ID, "occurrenceId": number,
                                       "state": state, "capturedNs": "101", "identity": row, **fields})

                diagnostic.handle({"type": "active-voice-hook", "game": adapter.GAME_ID, "state": "ready"})
                diagnostic.handle({"type": "dialogue", "game": adapter.GAME_ID, "pageId": 1, "text": "文",
                                   "capturedNs": "100", "script_identity": {"pc": 10}})
                self.assertTrue(page_started.wait(2))
                voice(1)
                self.assertTrue(voice_started.wait(2))
                voice(1)
                voice(2)
                voice(1, "invalidated", reason="late")
                voice_release.set()
                current = results.get(timeout=2)
                self.assertEqual((current["type"], current["provider"], current["output"], current["occurrence_id"]),
                                 ("translation-active-voice", "cs3-active-voice", "official-en", 2))
                self.assertNotIn("page_id", current)
                self.assertEqual(current["source"], {"record_index": 5})
                self.assertEqual((diagnostic.page_id, diagnostic.text, diagnostic.position_revision), (1, "文", 0))
                diagnostic.ocr.reset.assert_called_once_with("100")
                diagnostic.ocr.retire.assert_not_called()
                page_release.set()
                self.assertEqual(results.get(timeout=2)["text"], "Ordinary page")

                diagnostic.handle({"type": "page-invalidated", "pageId": 1, "reason": "native-close"})
                voice(2, "invalidated", reason="queue-reset")
                voice(2)
                voice(3, capturedNs=None)
                voice(4, capturedNs="bad-clock")
                voice(5, game="wrong")
                voice(5)
                self.assertEqual(results.get(timeout=2)["occurrence_id"], 5)
                diagnostic.clear()
                self.assertTrue(results.empty())

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", io.StringIO()),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
            patch.object(overlay_backend, "open_official_english", return_value=page_lookup),
            patch.object(overlay_backend, "open_active_voice", return_value=provider) as open_provider,
            patch("shizuru.engines.phyre.sen3.sen3_ocr.OcrFallback"),
        ):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=True, ocr=True, auto_subtitles=True,
                                                official_index="index")
        open_provider.assert_called_once_with(image)
        self.assertEqual([call.args[0] for call in provider.call_args_list], [row, row, row])
        rows = list(map(json.loads, protocol.getvalue().splitlines()))
        self.assertNotIn("japanese_text", protocol.getvalue())
        self.assertEqual([event["state"] for event in rows if event["type"] == "active-voice-hook"], ["ready"])
        self.assertEqual([(event["occurrence_id"], event["state"], event.get("reason")) for event in rows
                          if event["type"] == "active-voice"], [
            (1, "pending", None), (1, "invalidated", "replaced"),
            (2, "pending", None), (2, "invalidated", "queue-reset"),
            (5, "pending", None), (5, "invalidated", "session-end"),
        ])
        self.assertEqual([event["state"] for event in rows if event["type"] == "active-page"],
                         ["pending", "invalidated"])

    def test_active_voice_requires_official_english(self):
        protocol = io.StringIO()

        def capture(frida, adapter, *, source, overlay, stop):
            self.assertNotIn("function installActiveVoice", source)
            with overlay(123, None) as diagnostic:
                diagnostic.handle({"type": "active-voice", "game": adapter.GAME_ID, "occurrenceId": 1,
                                   "state": "pending", "capturedNs": "101"})

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
            patch.object(overlay_backend, "open_active_voice") as open_provider,
        ):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=True)
        open_provider.assert_not_called()
        self.assertEqual([row["type"] for row in map(json.loads, protocol.getvalue().splitlines())],
                         ["session-start", "session-end"])

    def test_lookup_mode_sends_original_text_only_with_a_bound_sample(self):
        protocol, terminal = io.StringIO(), io.StringIO()
        text = "𠮷文\n次"

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as diagnostics:
                for page, bound in enumerate((False, True), start=1):
                    diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                        "text": text, "pageId": page})
                    diagnostics.handle({"type": "page-runs", "pageId": page, "visits": 128,
                                        "dismissalBound": bound, "runs": [
                                            {"text": "𠮷文", "x": 40, "y": 25, "height": 42, "advances": [32, 32]},
                                            {"text": "次", "x": 40, "y": 70, "height": 42, "advances": [32]},
                                        ]})
                    diagnostics.clear("native-close")

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", terminal),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=True)

        rows = [json.loads(line) for line in protocol.getvalue().splitlines()]
        sent = [row for row in rows if "lookup_text" in row]
        self.assertEqual([(row["page_id"], row["state"], row["lookup_text"]) for row in sent], [(2, "sampled", text)])
        self.assertNotIn("lookup_text", json.loads(sent[0]["terminal_diagnostic"]))

    def test_session_stream_has_identity_and_separate_terminal_dialogue(self):
        protocol, terminal = io.StringIO(), io.StringIO()

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as diagnostics:
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                    "text": "試験", "pageId": 1})
                print("試験")
                diagnostics.handle({"type": "page-runs", "pageId": 1,
                                    "error": "unsupported control", "visits": 0,
                                    "dismissalBound": False})
                diagnostics.clear("native-close")
            with overlay(456, None) as diagnostics:
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                    "text": "𠮷文\n次", "pageId": 1})
                voiced = {"type": "page-runs", "pageId": 1, "visits": 256, "dismissalBound": True,
                          "measuredAdvances": True, "voiceEntry": "separator", "runs": [
                              {"text": "𠮷文", "x": 40, "y": 25, "height": 42, "advances": [33.25, 32.375]},
                              {"text": "次", "x": 40, "y": 71, "height": 42, "advances": [32.375]},
                          ]}
                diagnostics.handle(voiced)
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID, "text": "文", "pageId": 2})
                diagnostics.handle(voiced)
                diagnostics.handle({"type": "page-runs", "pageId": 2, "visits": 128,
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
        voiced_result = next_session[2]
        self.assertIs(voiced_result["dismissal_bound"], True)
        self.assertEqual(voiced_result["voice_entry"], "separator")
        self.assertEqual(voiced_result["native_lines"][0]["advances"], [33.25, 32.375])
        self.assertEqual([cell["char_index"] for cell in voiced_result["cells"]], [0, 1, 3])
        self.assertEqual(voiced_result["cells"][1]["left"], 73.25)
        self.assertEqual(next_session[3]["state"], "invalidated")
        self.assertEqual(next_session[3]["cells"], [])
        self.assertNotIn("dismissal_bound", next_session[5])
        self.assertNotIn("voice_entry", next_session[5])
        self.assertEqual(next_session[5]["state"], "sampled")
        lines = terminal.getvalue().splitlines()
        self.assertEqual([line for line in lines if not line.startswith("{")], ["試験"])
        summaries = [json.loads(line) for line in lines if line.startswith("{")]
        for summary, event in zip(summaries, (row for row in rows if row["type"] == "active-page"), strict=True):
            expected = {key: value for key, value in event.items() if key not in {"cells", "received_ns"}}
            self.assertEqual(summary, {**expected, "cell_count": len(event["cells"])})

    def test_lookup_projection_and_shadow_diagnostics_use_separate_protocol_fields(self):
        protocol, terminal = io.StringIO(), io.StringIO()

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as diagnostics:
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                    "text": "#1P𠮷文\n次", "pageId": 1, "capturedNs": "100"})
                diagnostics.publish_position("unavailable", detail="fixture")
                diagnostics.handle({"type": "page-runs", "pageId": 1, "measuredAdvances": True,
                                    "dismissalBound": True, "invisibleSpans": [[0, 3]],
                                    "presentation": {"family": "P", "entry": "exact-start", "value": "1"},
                                    "runs": [{"text": "𠮷文", "x": 10, "y": 500, "height": 30, "advances": [20, 30]},
                                             {"text": "次", "x": 10, "y": 540, "height": 30, "advances": [25]}]})
                diagnostics.handle({"type": "page-shadow", "pageId": 1, "outcome": "sampled",
                                    "invisible": [[0, 3]], "cells": [{"char_index": i} for i in (3, 4, 6)]})

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", terminal),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock(), lookup=True, shadow=True)
        _, pending, unavailable, sampled, shadow, _ = [json.loads(line) for line in protocol.getvalue().splitlines()]
        self.assertEqual(pending["captured_ns"], "100")
        self.assertEqual((unavailable["position_revision"], sampled["position_revision"]), (1, 2))
        self.assertEqual((sampled["lookup_text"], sampled["lookup_indices"]), ("𠮷文\n次", [3, 4, 5, 6]))
        self.assertEqual([cell["char_index"] for cell in sampled["cells"]], [3, 4, 6])
        self.assertNotIn("text", sampled)
        self.assertEqual((shadow["type"], shadow["cell_count"]), ("position-shadow", 3))
        self.assertNotIn("lookup_text", shadow)
        self.assertNotIn("𠮷", terminal.getvalue())

    def test_system_color_measured_body_preserves_capture_indices_and_rejects_late_results(self):
        protocol = io.StringIO()
        text = "𠮷文\n次"
        runs = [{"text": "𠮷文", "x": 10, "y": 500, "height": 30, "advances": [20, 30]},
                {"text": "次", "x": 10, "y": 540, "height": 30, "advances": [25]}]

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as diagnostics:
                for page, reason in ((1, "native-close"), (2, "native-reset")):
                    diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                        "text": text, "pageId": page,
                                        "nativePlan": {"family": "system-color", "entry": "exact-start"}})
                    result = {"type": "page-runs", "pageId": page, "measuredAdvances": True,
                              "dismissalBound": True, "invisibleSpans": [],
                              "presentation": {"family": "system-color", "entry": "exact-start"},
                              "runs": runs}
                    diagnostics.handle(result)
                    diagnostics.clear(reason)
                    diagnostics.handle(result)

        with (patch.object(overlay_backend.sys, "stdout", protocol),
              patch.object(overlay_backend.sys, "stderr", io.StringIO()),
              patch.object(overlay_backend, "Thread"),
              patch.object(overlay_backend, "run_capture", side_effect=capture)):
            overlay_backend.run_overlay_backend(Mock(), lookup=True)

        active = [row for row in map(json.loads, protocol.getvalue().splitlines())
                  if row["type"] == "active-page"]
        self.assertEqual([row["state"] for row in active],
                         ["pending", "sampled", "invalidated"] * 2)
        for row in (active[1], active[4]):
            self.assertEqual(row["lookup_text"], text)
            self.assertNotIn("lookup_indices", row)
            self.assertEqual(row["presentation"], {"family": "system-color", "entry": "exact-start"})
            self.assertEqual([cell["char_index"] for cell in row["cells"]], [0, 1, 3])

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

    def test_lookup_shutdown_acknowledges_after_capture_returns(self):
        protocol = io.StringIO()
        thread = Mock()

        def capture(frida, adapter, *, source, overlay, stop):
            thread.call_args.kwargs["target"]()
            self.assertTrue(stop.is_set())
            self.assertEqual(protocol.getvalue(), "")

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", io.StringIO()),
            # Lookup now receives viewport snapshots even with OCR disabled.
            TemporaryFile() as stdin,
            patch.object(overlay_backend.sys, "stdin", stdin),
            patch.object(overlay_backend, "Thread", thread),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=True)

        self.assertEqual(json.loads(protocol.getvalue()), {"type": "overlay-capture-stopped"})

    def test_logging_frames_route_terminal_dialogue_and_qualify_failure_text(self):
        protocol, terminal = io.StringIO(), io.StringIO()
        first, second = "𠮷文\n次\n", "別の台詞"

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as diagnostics:
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                    "text": first, "pageId": 1})
                print(first, end="\n\n", flush=True)
                overlay_backend.status("unrelated diagnostic")
                diagnostics.handle({"type": "page-runs", "pageId": 1, "error": "unsupported"})
                diagnostics.handle({"type": "dialogue", "game": adapter.GAME_ID,
                                    "text": second, "pageId": 2})
                print(second, end="\n\n", flush=True)
                diagnostics.handle({"type": "page-runs", "pageId": 1, "error": "late"})
                diagnostics.handle({"type": "page-runs", "pageId": 2, "visits": 1,
                                    "runs": [{"text": second, "x": 0, "y": 0, "height": 20,
                                              "advances": [20] * len(second)}]})

        with (
            patch.object(overlay_backend.sys, "stdout", protocol),
            patch.object(overlay_backend.sys, "stderr", terminal),
            patch.object(overlay_backend, "Thread"),
            patch.object(overlay_backend, "run_capture", side_effect=capture),
        ):
            overlay_backend.run_overlay_backend(Mock(), logging=True)

        rows = [json.loads(line) for line in protocol.getvalue().splitlines()]
        self.assertEqual(rows[0]["executable_sha256"], overlay_backend.sen3.IMAGE_SHA256)
        self.assertEqual(terminal.getvalue(), "unrelated diagnostic\n")
        self.assertEqual("".join(row["message"] for row in rows if row["type"] == "terminal-dialogue"),
                         f"{first}\n\n{second}\n\n")
        active = [row for row in rows if row["type"] == "active-page"]
        self.assertEqual([row["state"] for row in active],
                         ["pending", "unavailable", "invalidated", "pending", "sampled"])
        failure = active[1]
        self.assertEqual((failure["session_id"], failure["page_id"], failure["text"]),
                         (rows[0]["session_id"], 1, first))
        self.assertNotIn("visits", failure)
        self.assertTrue(all("text" not in row for row in active if row is not failure))
        self.assertTrue(all("text" not in json.loads(row["terminal_diagnostic"]) for row in active))
