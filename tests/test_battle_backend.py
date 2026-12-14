import io
import json
import unittest
from concurrent.futures import Future
from pathlib import Path
from queue import Queue
from threading import Event
from time import perf_counter_ns
from unittest.mock import Mock, patch

from shizuru import overlay_backend
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source
from shizuru.engines.phyre.sen3.sen3_ocr import MS, OcrFallback
from shizuru.engines.phyre.sen3.sen3_ocr_hybrid import description_crop
from shizuru.engines.phyre.sen3.sen3_positioning import CharacterCell
from shizuru.engines.phyre.sen3.sen3_specimens import ViewportHistory
from shizuru.translation import ProviderUnavailable


TEXT = "雪解けの町\n春の花"
RUNS = [{"text": "雪解けの町", "x": 100, "y": 728, "height": 36, "advances": [27.75, 28.5, 27.75, 28.5, 27.75]},
        {"text": "春の花", "x": 100, "y": 768, "height": 36, "advances": [28.5] * 3}]


def battle(number, state="pending", **fields):
    event = {"type": "battle", "game": "sen3", "occurrenceId": number, "state": state}
    if state == "pending":
        event.update(capturedNs=str(perf_counter_ns() - 600 * MS), origin={"x": 100, "y": 728},
                     text=TEXT, identity={"key": f"private-{number}"})
    if state == "sampled":
        event["runs"] = RUNS
    return {**event, **fields}


class BattleBackendTests(unittest.TestCase):
    def test_optional_source_and_native_sampling_have_independent_activation(self):
        read = Path.read_text

        def fixture(path, **options):
            if path.name == "sen3_battle.js":
                return "/* battle fixture */"
            return read(path, **options)

        with patch.object(Path, "read_text", fixture):
            for english in (False, True):
                for lookup in (False, True):
                    source = positioning_source(battle=english, battle_lookup=lookup)
                    self.assertEqual("/* battle fixture */" in source, english or lookup)
                    self.assertEqual("const SHIZURU_BATTLE_LOOKUP = true;" in source, lookup)

    def run_backend(self, capture, provider, *, lookup=True, english=True):
        protocol = io.StringIO()
        results = Queue()
        write = protocol.write

        def collect(line):
            count = write(line)
            event = json.loads(line)
            if event["type"] == "translation-battle":
                results.put(event)
            return count

        protocol.write = collect

        def run(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as diagnostic:
                capture(diagnostic, results)
                diagnostic.clear()

        with (patch.object(overlay_backend.sys, "stdout", protocol),
              patch.object(overlay_backend.sys, "stderr", io.StringIO()),
              patch.object(overlay_backend, "Thread"),
              patch.object(overlay_backend, "run_capture", side_effect=run),
              patch.object(overlay_backend, "open_battle", return_value=provider) as opened,
              patch.object(overlay_backend, "open_official_english", side_effect=ProviderUnavailable("no-index"))):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=lookup,
                                                official_index="missing" if english else None)
        if not english:
            opened.assert_not_called()
        self.assertNotIn("private-", protocol.getvalue())
        self.assertNotIn("japanese_text", protocol.getvalue())
        return list(map(json.loads, protocol.getvalue().splitlines()))

    def test_official_only_survives_absent_geometry_and_dialogue_index_without_sending_lookup_text(self):
        provider = Mock(return_value={"state": "available", "text": "First\nSecond", "source": {"record_index": 9}})

        def capture(active, results):
            active.handle(battle(1, origin=None))
            active.handle(battle(1, "sampled"))
            result = results.get(timeout=2)
            self.assertEqual((result["occurrence_id"], result["provider"], result["output"]),
                             (1, "cs3-battle", "official-en"))
            self.assertEqual((result["text"], result["source"]), ("First\nSecond", {"record_index": 9}))
            active.handle(battle(2))
            active.handle(battle(2, "sampled"))
            self.assertEqual(results.get(timeout=2)["occurrence_id"], 2)

        rows = self.run_backend(capture, provider, lookup=False)
        self.assertEqual([call.args[0] for call in provider.call_args_list],
                         [{"key": f"private-{i}", "japanese_text": TEXT} for i in (1, 2)])
        self.assertEqual([e["state"] for e in rows if e["type"] == "battle"],
                         ["pending", "invalidated", "pending", "invalidated"])
        self.assertFalse(any("lookup_text" in e or e.get("text") == TEXT for e in rows))

    def test_japanese_only_measured_rows_require_battle_metrics_but_no_identity_or_english(self):
        def capture(active, _results):
            active.handle(battle(1, identity=None))
            active.handle(battle(1, "sampled", runs=[{**r, "height": 32} for r in RUNS]))
            active.handle(battle(1, "sampled", runs=[RUNS[0], {**RUNS[1], "y": 764}]))
            active.handle(battle(1, "sampled"))
            active.handle(battle(1, "invalidated", reason="panel-closed"))
            active.handle(battle(1, "sampled"))

        rows = self.run_backend(capture, None, english=False)
        self.assertEqual([e["type"] for e in rows[1:-1]],
                         ["battle", "battle-native", "battle-native", "battle", "battle"])
        sample, = (e for e in rows if "lookup_text" in e)
        self.assertEqual(sample["lookup_text"], TEXT)
        self.assertEqual([c["char_index"] for c in sample["cells"]], [0, 1, 2, 3, 4, 6, 7, 8])
        self.assertEqual((sample["cells"][1]["left"], sample["cells"][5]["top"]), (127.75, 768))

    def test_inflight_translation_cannot_cross_replacement_or_exit_and_never_consumes_notebook(self):
        started, release = Event(), Event()
        self.addCleanup(release.set)
        calls = []

        def provider(identity):
            calls.append(identity["key"])
            if len(calls) == 1:
                started.set()
                release.wait(4)
            return {"state": "available", "text": "Current"}

        def capture(active, results):
            active.handle(battle(1))
            self.assertTrue(started.wait(2))
            active.handle(battle(1))
            active.handle(battle(2))
            active.handle(battle(1, "invalidated"))
            active.handle(battle(2, type="notebook"))
            active.handle(battle(2, "sampled"))
            active.handle(battle(2, "invalidated", type="notebook"))
            release.set()
            self.assertEqual(results.get(timeout=2)["occurrence_id"], 2)
            active.handle(battle(2, "invalidated"))
            active.handle(battle(2))
            active.handle(battle(3, identity=None))
            self.assertEqual(results.get(timeout=2)["reason"], "identity-unavailable")
            active.handle(battle(3, "sampled"))
            active.handle({"type": "battle-hook", "game": "sen3", "state": "unavailable"})

        rows = self.run_backend(capture, provider)
        self.assertEqual(calls, ["private-1", "private-2"])
        self.assertEqual([e["occurrence_id"] for e in rows if e["type"] == "translation-battle"], [2, 3])
        self.assertEqual([e["occurrence_id"] for e in rows if e.get("state") == "sampled"], [2, 3])
        self.assertEqual([e.get("reason") for e in rows if e["type"] == "battle" and e["state"] == "invalidated"],
                         ["replaced", "retired", "observer-unavailable"])

    def test_battle_ocr_requires_shift_and_row_bounds_and_rejects_interrupted_work(self):
        events = []
        active = ActivePageDiagnostics(events.append, notebook=True, battle=True, battle_lookup=True)
        viewport = ViewportHistory()
        stamp = str(perf_counter_ns() - 900 * MS)
        view = dict(pid=123, revision=1, epoch=1, epoch_ns=stamp, observed_ns=stamp, State="fullscreen-window",
                    Width=1920, Height=1080, X=0, Y=0, Dpi=96, full_client=True, hwnd="456",
                    subtitle_session=active.session_id, subtitle_page=1)
        viewport.add(view)
        ocr = active.ocr = OcrFallback(active, 123, viewport, True, 0, subtitle_placement=True)
        self.addCleanup(ocr.close)
        self.enterContext(patch.object(ocr.pool, "submit", side_effect=lambda *args: Future()))
        active.handle(battle(1))
        active.handle(battle(1, "sampled", runs=[]))
        ocr.poll()
        self.assertIsNone(ocr.future)
        viewport.add({**view, "shift": True})
        ocr.poll()
        job = active.battle.ocr.job
        self.assertEqual(description_crop(job.row_bounds, 1920, 1080), (100, 728, 147, 76))
        self.assertTrue(ocr.stage_current(job))
        self.assertFalse(job.retain or job.share_subtitle)
        result = ({"alignment": {"state": "localized"}},
                  [CharacterCell(6, 100, 728, 128, 764), CharacterCell(7, 128, 768, 156, 804)], b"")
        active.handle(battle(1, type="notebook"))
        self.assertFalse(ocr.stage_current(job))
        active.handle(battle(1, "invalidated", type="notebook"))
        ocr.future.set_result(result)
        ocr.poll()
        self.assertEqual(events[-1]["disposition"], "stale")
        ocr.future.set_result(result)
        ocr.poll()
        sample, summary = events[-2:]
        self.assertEqual((sample["type"], sample["position_source"], summary["type"]), ("battle", "ocr", "battle-ocr"))
        self.assertEqual([c["char_index"] for c in sample["cells"]], [7])
        active.handle(battle(1, "sampled"))
        self.assertEqual(events[-1]["position_source"], "native-qualified")
        active.handle(battle(2))
        ocr.poll()
        active.clear()
        ocr.future.set_result(result)
        ocr.poll()
        self.assertEqual(events[-1]["disposition"], "stale")
        self.assertFalse(any(e["type"] == "subtitle-area" for e in events))
