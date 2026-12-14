import io
import json
import struct
import unittest
from concurrent.futures import Future
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import Mock, patch

from shizuru import overlay_backend
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source
from shizuru.engines.phyre.sen3.sen3_ocr import MS, OcrFallback
from shizuru.engines.phyre.sen3.sen3_ocr_hybrid import description_crop
from shizuru.engines.phyre.sen3.sen3_positioning import CharacterCell
from shizuru.engines.phyre.sen3.sen3_specimens import ViewportHistory


TEXT = "𠮷野の町\n北海道"
RUNS = [{"text": "𠮷野の町", "x": 768, "y": 558, "height": 32, "advances": [24.5, 26, 26, 26]},
        {"text": "北海道", "x": 768, "y": 594, "height": 32, "advances": [26] * 3}]


def notebook(occurrence=1, state="pending", **detail):
    return {"type": "notebook", "game": "sen3", "occurrenceId": occurrence, "state": state,
            **({"text": TEXT, "capturedNs": str(perf_counter_ns() - 600 * MS),
                "origin": {"x": 768, "y": 558}} if state == "pending" else {}),
            **detail}


class NotebookTests(unittest.TestCase):
    def test_optional_observer_load_and_failure_leave_other_sources_alone(self):
        read = Path.read_text

        def load(path, **options):
            if path.name == "sen3_notebook.js":
                raise FileNotFoundError()
            return read(path, **options)

        ordinary = positioning_source(active_voice=True, ocr=True)
        with patch.object(Path, "read_text", load), patch("shizuru.engines.phyre.sen3.sen3_active.status") as warning:
            self.assertEqual(positioning_source(active_voice=True, ocr=True), ordinary)
            warning.assert_not_called()
            self.assertEqual(positioning_source(active_voice=True, notebook=True, ocr=True), ordinary)
            warning.assert_called_once()
        events = []
        disabled = ActivePageDiagnostics(events.append, active_voice=True)
        disabled.handle(notebook())
        disabled.handle(notebook(state="sampled", runs=RUNS))
        self.assertEqual(events, [])

    def test_backend_forwards_only_bound_lookup_without_translation_or_specimen_requests(self):
        protocol, terminal = io.StringIO(), io.StringIO()

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as active:
                active.specimens = Mock()
                active.handle({"type": "notebook-hook", "game": "sen3", "state": "ready"})
                active.handle(notebook())
                active.handle(notebook(state="sampled", runs=RUNS, script_identity={"pc": 7}))
                active.handle(notebook(state="invalidated", reason="menu-closed"))
                active.for_specimen_drain().handle(notebook(2))
                active.specimens.position.assert_not_called()

        with (patch.object(overlay_backend.sys, "stdout", protocol),
              patch.object(overlay_backend.sys, "stderr", terminal),
              patch.object(overlay_backend, "Thread"),
              patch.object(overlay_backend, "PageTranslations") as translations,
              patch.object(overlay_backend, "run_capture", side_effect=capture)):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=True, official_index="fixture")
        translations.return_value.page.assert_not_called()
        self.assertNotIn(TEXT, terminal.getvalue())
        start, ready, pending, sample, end, stopped = map(json.loads, protocol.getvalue().splitlines())
        self.assertEqual([e["type"] for e in (start, ready, pending, sample, end, stopped)],
                         ["session-start", "notebook-hook", "notebook", "notebook", "notebook", "session-end"])
        self.assertEqual(sample["lookup_text"], TEXT)
        self.assertEqual([c["char_index"] for c in sample["cells"]], [0, 1, 2, 3, 5, 6, 7])
        self.assertEqual(sample["cells"][1]["left"], 792.5)
        self.assertEqual(sample["cells"][4]["top"], 594)
        for event in (pending, sample, end):
            self.assertEqual((event["session_id"], event["occurrence_id"]), (start["session_id"], 1))
            self.assertFalse(event.keys() & {"text", "page_id", "terminal_diagnostic", "script_identity"})
        self.assertTrue("lookup_text" not in pending and "lookup_text" not in end)

    def test_only_fresh_bound_plain_text_and_complete_native_rows_publish(self):
        events = []
        active = ActivePageDiagnostics(events.append, notebook=True)
        active.handle(notebook(game="other"))
        for i, bad in enumerate([{"capturedNs": n} for n in ("0", "bad", None, str(2 ** 64))] +
                                [{"text": s} for s in ("", None, "#1C語", "語\\n", "語\x00", "語\n", "語\ud800")], 1):
            active.handle(notebook(i, **bad))
            active.handle(notebook(i, "sampled", runs=RUNS))
        self.assertEqual(events, [])
        active.handle(notebook(12))
        active.handle(notebook(12))
        for runs in (None, [], RUNS[::-1], RUNS[:1], [False], [{**RUNS[0], "x": -1}, RUNS[1]],
                     [{**run, "x": 760} for run in RUNS], [{**run, "height": 30} for run in RUNS],
                     [RUNS[0], {**RUNS[1], "y": 590}],
                     [RUNS[0], {**RUNS[1], "advances": [26, -26, 26]}]):
            active.handle(notebook(12, "sampled", runs=runs))
            self.assertEqual(events[-1]["type"], "notebook-native")
        active.handle(notebook(12, "sampled", runs=RUNS))
        active.handle(notebook(12, "sampled", runs=RUNS))
        active.handle(notebook(13))
        active.handle(notebook(12, "invalidated"))
        active.handle(notebook(12, "sampled", runs=RUNS))
        active.handle({"type": "notebook-hook", "game": "sen3", "state": "unavailable"})
        active.handle(notebook(13))
        self.assertEqual([(e["occurrence_id"], e["state"]) for e in events if e["type"] == "notebook"],
                         [(12, "pending"), (12, "sampled"), (12, "invalidated"),
                          (13, "pending"), (13, "invalidated")])


class NotebookOcrTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.active = ActivePageDiagnostics(self.events.append, notebook=True, active_voice=True)
        self.viewport = ViewportHistory()
        self.now = perf_counter_ns()
        self.view = dict(pid=123, revision=1, epoch=1, epoch_ns=str(self.now - 1000 * MS),
                         observed_ns=str(self.now - 900 * MS), State="fullscreen-window", Width=1920, Height=1080,
                         Dpi=96, X=0, Y=0, hwnd="456", full_client=True, shift=False,
                         subtitle_session=self.active.session_id, subtitle_page=1)
        self.viewport.add(self.view)
        self.ocr = self.active.ocr = OcrFallback(self.active, 123, self.viewport, True, 4, subtitle_placement=True)
        self.addCleanup(self.ocr.close)
        self.jobs = []

        def submit(_worker, job):
            self.jobs.append(job)
            return Future()

        self.enterContext(patch.object(self.ocr.pool, "submit", submit))
        self.cells = [CharacterCell(5, 768, 594, 794, 626)]

    def shift(self, held=True):
        self.viewport.add({**self.view, "shift": held, "ocr_gesture": 1})
        self.ocr.poll()

    def finish(self):
        self.ocr.future.set_result(({"alignment": {"state": "localized"}, "subtitle_area": {"left": 0}},
                                    self.cells, b""))
        self.ocr.poll()

    def test_ocr_requires_a_measured_origin_and_rejects_cells_in_other_fields_or_authored_rows(self):
        self.shift()
        for i, origin in enumerate((None, [], {"x": -1, "y": 558}, {"y": True, "x": 768},
                                    {"x": 768, "y": 1040}, {"x": float("nan"), "y": 558}), 1):
            self.active.handle(notebook(i, origin=origin))
            self.ocr.poll()
        self.assertFalse(self.jobs)
        self.active.handle(notebook(7))
        self.ocr.poll()
        self.cells = [CharacterCell(0, 767, 557, 769, 559),   # left and top edges count
                      CharacterCell(1, 767, 589, 769, 591),   # bottom edge
                      CharacterCell(2, 871, 557, 873, 559),   # right edge
                      CharacterCell(4, 768, 558, 788, 578),   # authored LF
                      CharacterCell(5, 768, 558, 788, 578),   # correct x, wrong row
                      CharacterCell(6, 768, 594, 788, 614),
                      CharacterCell(7, 848, 594, 868, 614)]   # beyond shorter row
        self.finish()
        self.assertEqual([c["char_index"] for c in self.events[-2]["cells"]], [0, 6])
        self.active.handle(notebook(8, origin={"x": 300, "y": 400}))
        self.ocr.poll()
        self.finish()
        self.assertEqual((self.events[-1]["reason"], self.events[-1]["cell_count"]), ("outside-description", 0))
        self.assertFalse(any(e.get("state") == "sampled" and e["occurrence_id"] == 8 for e in self.events))

    def test_hybrid_uses_current_description_crop_and_stops_on_first_valid_subset(self):
        self.active.handle(notebook())
        self.shift()
        job, = self.jobs
        self.assertEqual(description_crop(job.row_bounds, 1280, 720), (512, 372, 70, 46))
        clipped = self.active.notebook.row_bounds(TEXT, {"x": 1850, "y": 1012})
        self.assertEqual(description_crop(clipped, 1280, 720), (1233, 674, 47, 46))
        scanner = self.ocr.scanner
        pixels = bytearray(1920 * 1080 * 4)
        start = (1920 * 558 + 768) * 4
        pixels[start:start + 4] = b"BGRA"
        row = [[c, i * 20, 36, 20, 24] for i, c in enumerate("北海道")]
        scanner.windows.request = Mock(return_value={"lines": [row]})
        scanner.optional.request = Mock()
        frame = {}
        cells = scanner.recognize(job, frame, pixels)
        scanner.optional.request.assert_not_called()
        scanner.windows.request.assert_called_once()
        header, crop = scanner.windows.request.call_args.args[:2]
        self.assertEqual(struct.unpack("<II", header), (104, 68))
        self.assertEqual((len(crop), crop[:4]), (104 * 68 * 4, b"BGRA"))
        self.assertEqual(frame["hybrid_decisions"][0]["crop"], (768, 558, 104, 68))
        self.assertEqual([c.char_index for c in cells], [5, 6, 7])
        self.assertEqual((cells[0].left, cells[0].top), (768, 594))
        self.active.clear()
        self.finish()

    def test_hybrid_tries_later_stages_if_windows_found_only_unrelated_interface_labels(self):
        self.active.handle(notebook())
        self.shift()
        job, = self.jobs
        scanner = self.ocr.scanner
        pixels = bytes(1920 * 1080 * 4)
        row = lambda x, y: [[c, x + 20 * i, y, 20, 24] for i, c in enumerate("北海道")]
        scanner.windows.request = Mock(return_value={"lines": [row(10, 4)]})
        scanner.optional.request = Mock(return_value={"lines": [row(768, 594)]})
        frame = {}
        cells = scanner.recognize(job, frame, pixels)
        self.assertEqual([cell.char_index for cell in cells], [5, 6, 7])
        self.assertEqual([stage["alignment"]["state"] for stage in frame["stages"]],
                         ["outside-description", "outside-description", "localized"])
        self.assertEqual([stage["crop"] for stage in frame["stages"]],
                         [(768, 558, 104, 68), (0, 0, 1920, 1080), (0, 0, 1920, 1080)])
        scanner.optional.request.assert_called_once()
        self.assertEqual(struct.unpack("<III", scanner.optional.request.call_args.args[0]), (2, 1920, 1080))
        self.assertEqual(frame["provider"], "pp-ocrv5-mobile")
        scanner.optional.request.return_value = {"lines": [row(768, 558)]}
        self.assertFalse(scanner.recognize(job, {}, pixels))
        self.active.clear()
        self.finish()

    def test_only_shift_can_scan_and_native_can_replace_ocr_without_touching_dialogue_or_voice(self):
        self.active.handle(dict(type="dialogue", game="sen3", pageId=1, text="別の台詞",
                                capturedNs=str(self.now - 800 * MS)))
        self.active.handle(dict(type="page-lookup-bound", pageId=1, boundNs=str(self.now - 700 * MS)))
        self.active.handle(dict(type="active-voice", game="sen3", occurrenceId=1, state="pending",
                                capturedNs=str(self.now - 650 * MS)))
        self.active.specimens = Mock()
        self.active.handle(notebook())
        self.active.handle(notebook(state="sampled", runs=[]))
        self.ocr.poll()
        self.assertFalse(self.jobs)
        self.shift()
        job, = self.jobs
        self.assertEqual((job.text, job.indices, job.bound), (TEXT, list(range(len(TEXT))), True))
        self.assertFalse(job.retain or job.share_subtitle)
        self.assertTrue(self.ocr.stage_current(job))
        self.finish()
        sample, summary = self.events[-2:]
        self.assertEqual((sample["type"], sample["position_source"], sample["position_revision"]),
                         ("notebook", "ocr", 1))
        self.assertEqual((summary["type"], summary["occurrence_id"], summary["disposition"]),
                         ("notebook-ocr", 1, "published"))
        self.assertNotIn("page_id", summary)
        self.assertFalse(any(e["type"] == "subtitle-area" for e in self.events))
        self.active.specimens.ocr.assert_not_called()
        self.active.handle(notebook(state="sampled", runs=RUNS))
        self.assertEqual((self.events[-1]["position_source"], self.events[-1]["position_revision"]),
                         ("native-qualified", 2))
        self.ocr.poll()
        self.assertEqual(len(self.jobs), 1)
        self.assertEqual((self.active.page_id, self.active.voice_id, self.active.position_revision), (1, 1, 0))
        self.active.clear("native-close")
        self.assertEqual(self.active.notebook.page_id, 1)
        self.active.clear()
        self.assertEqual(self.events[-1]["reason"], "session-end")
        self.assertIsNone(self.active.notebook.projection)

    def test_late_results_cannot_cross_selection_viewport_or_native_qualification(self):
        self.active.handle(notebook())
        self.shift()
        self.active.handle(notebook(2))
        self.assertFalse(self.ocr.stage_current(self.jobs[0]))
        self.finish()
        self.assertEqual(self.events[-1]["disposition"], "stale")
        self.assertEqual(self.jobs[-1].page, 2)
        self.active.handle(notebook(2, "sampled", runs=RUNS))
        self.finish()
        self.assertEqual(self.events[-1]["disposition"], "native-preferred")
        self.active.handle(notebook(3))
        self.ocr.poll()
        self.viewport.add({**self.view, "epoch": 2, "epoch_ns": str(self.now), "State": "background"})
        self.finish()
        self.assertEqual(self.events[-1]["disposition"], "stale")
        self.viewport.add({**self.view, "epoch": 3, "epoch_ns": str(self.now), "shift": True})
        self.ocr.poll()
        self.assertEqual(len(self.jobs), 3)
        self.assertFalse(any(e.get("position_source") == "ocr" for e in self.events))

    def test_one_worker_rejects_interrupted_dialogue_job_and_resumes_still_bound_dialogue(self):
        self.active.handle(dict(type="dialogue", game="sen3", pageId=1, text="翌月の予定",
                                capturedNs=str(self.now - 800 * MS)))
        self.active.handle(dict(type="page-lookup-bound", pageId=1, boundNs=str(self.now - 700 * MS)))
        self.shift()
        self.active.handle(notebook())
        self.ocr.poll()
        self.assertEqual(len(self.jobs), 1)
        self.assertFalse(self.ocr.stage_current(self.jobs[0]))
        self.finish()
        self.assertEqual((self.events[-1]["type"], self.events[-1]["disposition"]), ("position-ocr", "stale"))
        self.assertEqual(self.jobs[-1].text, TEXT)
        self.active.handle(notebook(state="invalidated", reason="menu-closed"))
        self.finish()
        self.assertEqual((self.events[-1]["type"], self.events[-1]["disposition"]), ("notebook-ocr", "stale"))
        self.assertEqual(self.jobs[-1].text, "翌月の予定")
        self.active.clear()
        self.finish()
        self.assertEqual(self.events[-1]["disposition"], "stale")
