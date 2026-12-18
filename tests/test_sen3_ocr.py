import tempfile
import unittest
import json
import sys
from concurrent.futures import Future
from subprocess import CompletedProcess, TimeoutExpired
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics
from shizuru.engines.phyre.sen3.sen3_ocr import Job, MS, NATIVE_OPPORTUNITY_MS, OcrFallback, acquire, scan, subtitle_area
from shizuru.engines.phyre.sen3.sen3_ocr_alignment import localize
from shizuru.engines.phyre.sen3.sen3_positioning import CharacterCell
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen, verify_image
from shizuru.engines.phyre.sen3.sen3_specimens import SpecimenLimits, SpecimenWriter, ViewportHistory


def word(text, x, y, width=None, height=20):
    return [text, x, y, 20 * len(text) if width is None else width, height]


def glyphs(text, x, y):
    return [word(char, x + 20 * i, y) for i, char in enumerate(text)]


class LocalizationTests(unittest.TestCase):
    def align(self, text, *rows, indices=None, angle=0):
        return localize(text, indices if indices is not None else list(range(len(text))),
                        {"angle": angle, "lines": rows}, 1280, 720)

    def test_positioned_wrapping_multiline_and_supplementary_indices(self):
        text = "𠮷野の町へ出発する。\n一緒に歩こう。"
        indices = [i + (3 if i >= 2 else 0) for i in range(len(text))]
        cells, report = self.align(text, glyphs("一緒に歩こう", 430, 378), glyphs("𠮷野の町へ", 420, 330),
                                   glyphs("出発する", 430, 354), indices=indices)
        self.assertEqual(report["matched_rows"], 3)
        self.assertEqual([cell.char_index for cell in cells], [indices[i] for i, c in enumerate(text) if c not in "。\n"])
        self.assertEqual(cells[0].left, 630)

    def test_errors_leave_holes_and_repeated_source_or_screen_abstains(self):
        text = "町外れまで歩いて帰ろう"
        good = [word(char, 350 + i * 20, 480) for i, char in enumerate(text)]
        wrong = [*good]
        wrong[6] = word("出", 350 + 6 * 20, 480)
        cells, _ = self.align(text, wrong)
        self.assertEqual([c.char_index for c in cells], [i for i in range(len(text)) if i != 6])
        self.assertFalse(self.align(text + "\n" + text, good)[0])
        self.assertFalse(self.align(text, good, [word(text, 300, 300)])[0])

    def test_ruby_baseline_and_mixed_group_geometry(self):
        cells, _ = self.align("北海道の街", [word("ほっかいどう", 99, 100, 45, 9), *glyphs("北海道", 100, 113),
                                        word("の", 166, 120, 14, 13), word("街", 181, 113)])
        self.assertEqual([c.char_index for c in cells], list(range(5)))
        cells, _ = self.align("北海道A街", [*glyphs("北海道", 100, 113), word("A街", 160, 113, 30)])
        self.assertEqual([c.char_index for c in cells], [0, 1, 2])
        self.assertFalse(self.align("北海道", [word("北海道", 100, 113)], angle=90)[0])
        rotated, _ = self.align("北海道", glyphs("北海道", 100, 113), angle=5)
        self.assertNotEqual(rotated[0].top, 113 * 1.5)

    def test_subtitle_band_protects_corroborated_rows_and_rejects_conflicts_and_missing_rows(self):
        japanese = "北海道の街\n一緒に歩こう"
        top = glyphs("北海道の街", 340, 45)
        bottom = glyphs("一緒に歩こう", 350, 69)
        cells, report = self.align(japanese, top, bottom)
        area = subtitle_area(japanese, list(range(len(japanese))), cells, report)
        self.assertEqual(area, {"left": 0, "top": 3.5, "right": 1920, "bottom": 197.5})
        first, partial = self.align(japanese, top)
        self.assertIsNone(subtitle_area(japanese, list(range(len(japanese))), first, partial))
        self.assertIsNone(subtitle_area(japanese, list(range(len(japanese))), cells,
                                        {**report, "conflicting_rows": 1}))

    def test_subtitle_band_accounts_for_short_authored_row_beside_a_strong_anchor(self):
        japanese = "はい\n一緒に歩こう"
        cells, report = self.align(japanese, glyphs("一緒に歩こう", 350, 69))
        area = subtitle_area(japanese, list(range(len(japanese))), cells, report)
        self.assertLess(area["top"], 45 * 1.5)
        self.assertTrue(all(cell.char_index >= 3 for cell in cells))
        self.assertIsNone(subtitle_area("はい", [0, 1], [], report))
        weak = "はい\n北海道"
        cells, report = self.align(weak, glyphs("北海道", 350, 69))
        self.assertIsNone(subtitle_area(weak, list(range(len(weak))), cells, report))


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.active = ActivePageDiagnostics(self.events.append)
        self.viewport = ViewportHistory()
        self.ocr = self.active.ocr = OcrFallback(self.active, 123, self.viewport, True, 0)
        self.addCleanup(self.ocr.close)
        self.now = perf_counter_ns()
        self.view = dict(pid=123, revision=1, epoch=1, epoch_ns=str(self.now - 900_000_000),
                         observed_ns=str(self.now - 800_000_000), State="windowed", Width=1280, Height=720,
                         Dpi=96, X=0, Y=0, hwnd="456", full_client=True, shift=True)
        self.viewport.add(self.view)
        self.active.handle(dict(type="dialogue", game="sen3", pageId=1, text="北海道", capturedNs=str(self.now - 600_000_000)))
        self.active.handle(dict(type="page-lookup-bound", pageId=1, boundNs=str(self.now - 550_000_000)))

    def job(self):
        self.active.position_revision += 1
        self.ocr.job = Job(1, self.active.position_revision, self.viewport.latest(123), self.now, 1,
                           "fallback", False, True, "北海道", [0, 1, 2])

    def complete(self):
        self.ocr.complete({"compositor_ns": str(self.now + 1)}, [CharacterCell(1, 10, 10, 30, 30)], b"", closing=False)

    def test_native_failure_does_not_outrank_reserved_ocr_and_native_recovery_wins(self):
        self.job()
        self.active.publish_position("unavailable", detail="sampling exhausted", dismissal_bound=True)
        self.assertEqual(self.events[-1]["type"], "position-native")
        self.complete()
        self.assertEqual(self.events[-1]["disposition"], "published")
        self.assertEqual(self.events[-2]["lookup_text"], "北海道")
        self.active.publish_position("sampled", [CharacterCell(1, 10, 10, 30, 30)], dismissal_bound=True)
        self.assertEqual(self.events[-1]["position_revision"], 2)
        self.complete()
        self.assertEqual(self.events[-1]["disposition"], "native-preferred")

    def test_projected_p_result_replaces_ocr_and_discards_late_unprojected_completion(self):
        self.check_projected_native("#1P", {"family": "P", "entry": "exact-start", "value": "1"})

    def test_bound_system_colors_project_dictionary_and_auto_without_changing_capture(self):
        self.ocr.subtitle_placement = True
        for page, (form, capture, visible) in enumerate([
            ("separator-color", "北海道の街", "北海道の街"),
            ("separator-1C", "#1C北海道の街", "北海道の街"),
            ("trailing-color", "北海道の街", "北海道の街"),
            ("inline-color", "𠮷野の#1C町へ\n#3C一緒に#1C歩こう", "𠮷野の町へ\n一緒に歩こう"),
            ("quest-notice", "明日の星を見よう", "明日の星を見よう"),
            ("voiced-notice", "#T#8C#800W大きな\n明日の星", "大きな\n明日の星"),
            ("separator-voiced-notice", "#8C#800W北海道の街", "北海道の街"),
            ("paired-colors", "大#3C阪#1C府\n東#3C京#1C都\n北海の街", "大阪府\n東京都\n北海の街"),
        ], start=2):
            request = {**self.view, "shift": False, "subtitle_session": self.active.session_id, "subtitle_page": page}
            self.viewport.add(request)
            self.active.handle(dict(type="dialogue", game="sen3", pageId=page, text=capture,
                                    systemReading=form, capturedNs=str(self.now - 600 * MS)))
            bound = dict(type="page-lookup-bound", pageId=page, systemReading=form, boundNs=str(self.now - 550 * MS))
            self.active.handle({**bound, "pageId": page - 1})
            self.active.handle({**bound, "systemReading": "unknown"})
            self.assertIsNone(self.ocr.bound_ns)
            self.assertEqual(self.active.projection[0], capture)
            self.active.handle(bound)
            self.active.handle(dict(type="page-runs", pageId=page, error="unqualified native geometry",
                                    dismissalBound=True, visits=0))
            place = self.ocr.subtitle_job(self.ocr.current_view(), self.now)
            self.assertEqual(place.text, visible)
            self.assertEqual("".join(capture[i] for i in place.indices), visible)
            self.viewport.add({**request, "shift": True})
            job = self.ocr.job = self.ocr.dictionary_job(self.ocr.current_view(), self.now)
            self.assertEqual((job.text, job.indices), (place.text, place.indices))
            self.assertTrue(job.share_subtitle)
            rows = [glyphs(row, 340, 45 + i * 28) for i, row in enumerate(visible.split("\n"))]
            cells, alignment = localize(job.text, job.indices, {"angle": 0, "lines": rows}, 1280, 720)
            area = subtitle_area(job.text, job.indices, cells, alignment)
            self.assertIsNotNone(area)
            self.ocr.complete({"alignment": alignment, "subtitle_area": area}, cells, b"", closing=False)
            sampled, band, summary = self.events[-3:]
            self.assertEqual((sampled["text"], sampled["lookup_text"], sampled["lookup_indices"]),
                             (capture, visible, job.indices))
            self.assertEqual([cell["char_index"] for cell in sampled["cells"]],
                             [i for i in job.indices if capture[i] != "\n"])
            self.assertEqual((band["type"], band["area"], summary["disposition"]), ("subtitle-area", area, "published"))
            self.active.handle(dict(type="page-invalidated", pageId=page, reason="native-close"))
            self.active.handle(bound)
            self.ocr.complete({"alignment": alignment, "subtitle_area": area}, cells, b"", closing=False)
            self.assertEqual(self.events[-1]["disposition"], "stale")
            self.assertIsNone(self.ocr.bound_ns)

    def test_malformed_system_reading_cannot_supply_a_projection_or_native_geometry(self):
        for page, (form, capture) in enumerate([
            ("separator-1C", "#3C北海道"), ("inline-color", "北海道#1Cの街\n#3C歩こう"),
            ("trailing-color", "#1C北海道"), ("unknown", "北海道"),
            ("quest-notice", "北#1C海道"), ("voiced-notice", "#8C#800W北海道"),
            ("separator-voiced-notice", "#T#8C#800W北海道"), ("paired-colors", "北#3C海#1C道\n街"),
        ], start=2):
            self.active.handle(dict(type="dialogue", game="sen3", pageId=page, text=capture,
                                    systemReading=form, capturedNs=str(self.now - 600 * MS)))
            self.active.handle(dict(type="page-lookup-bound", pageId=page, systemReading=form,
                                    boundNs=str(self.now - 550 * MS)))
            self.assertIsNone(self.ocr.bound_ns)
            self.active.handle(dict(type="page-runs", pageId=page, dismissalBound=True, runs=[
                dict(text=capture, x=10, y=500, height=30, advances=[20] * len(capture)),
            ]))
            self.assertEqual(self.events[-1]["state"], "unavailable")

    def test_projected_composition_replaces_ocr_and_discards_late_unprojected_completion(self):
        self.check_projected_native("#B[7]#H[2]", {
            "family": "prefix-composition", "entry": "separator", "prefix": "#E_8#M_2#B[7]#H[2]",
        }, "separator")

    def check_projected_native(self, prefix, form, voice=None):
        capture = prefix + "𠮷字\n次"
        start = len(prefix)
        native_plan = {"nativePlan": form, "voiceEntry": voice} if voice else {}
        self.active.handle(dict(type="dialogue", game="sen3", pageId=2, text=capture,
                                capturedNs=str(self.now - 600 * MS), **native_plan))
        self.active.handle(dict(type="page-lookup-bound", pageId=2, boundNs=str(self.now - 550 * MS)))
        self.ocr.job = self.ocr.dictionary_job(self.ocr.current_view(), self.now)
        self.assertEqual(self.ocr.job.text, capture)
        self.assertEqual(self.ocr.job.indices, list(range(len(capture))))
        result = dict(type="page-runs", pageId=2, presentation=form, voiceEntry=voice,
                      dismissalBound=True, measuredAdvances=True, invisibleSpans=[[0, start]], runs=[
                          dict(text="𠮷字", x=10, y=500, height=30, advances=[20, 30]),
                          dict(text="次", x=10, y=540, height=30, advances=[25]),
                      ])
        mismatched = {**form, "prefix": "#E_8#M_2#B[8]#H[2]"} if voice else {**form, "value": "2"}
        for overrides in ({"invisibleSpans": [[0, float(start)]]}, {"invisibleSpans": [[1, start + 1]]},
                          {"invisibleSpans": None}, {"presentation": mismatched}, {"measuredAdvances": False},
                          {"runs": result["runs"][:1]}):
            self.active.handle({**result, **overrides})
            self.assertEqual(self.events[-1]["type"], "position-native")
            self.assertEqual(self.events[-1]["state"], "unavailable")
            self.assertNotIn("lookup_indices", self.events[-1])
        self.active.handle({k: v for k, v in result.items() if k != "invisibleSpans"})
        self.assertEqual(self.events[-1]["state"], "unavailable")

        frame = {"compositor_ns": str(self.now + 1)}
        cells = [CharacterCell(start, 10, 500, 30, 530)]
        self.ocr.complete(frame, cells, b"", closing=False)
        self.assertEqual(self.events[-2]["lookup_text"], capture)
        self.assertEqual(self.events[-2]["position_revision"], 1)
        self.active.handle(result)
        native = self.events[-1]
        self.assertEqual((native["text"], native["lookup_text"], native["lookup_indices"]),
                         (capture, "𠮷字\n次", list(range(start, start + 4))))
        self.assertEqual([cell["char_index"] for cell in native["cells"]], [start, start + 1, start + 3])
        self.assertEqual((native["position_source"], native["position_revision"]), ("native-qualified", 2))
        self.ocr.complete(frame, cells, b"", closing=False)
        self.assertIs(self.events[-2], native)
        self.assertEqual(self.events[-1]["disposition"], "native-preferred")

        self.active.handle(dict(type="dialogue", game="sen3", pageId=3, text=capture,
                                capturedNs=str(self.now + 5)))
        self.active.handle(result)
        self.ocr.complete(frame, cells, b"", closing=False)
        self.assertEqual(self.events[-2]["state"], "pending")
        self.assertEqual(self.events[-1]["disposition"], "stale")

    def test_results_are_rejected_after_viewport_page_and_binding_changes(self):
        self.job()
        self.viewport.add({**self.view, "epoch": 2, "epoch_ns": str(self.now), "observed_ns": str(self.now)})
        self.complete()
        self.assertEqual(self.events[-1]["reason"], "frame-after-viewport-change")
        self.active.handle(dict(type="page-invalidated", pageId=1, reason="native-close", retiredNs=str(self.now)))
        self.complete()
        self.assertEqual(self.events[-1]["disposition"], "stale")
        self.assertEqual(self.events[-1]["reason"], "frame-after-retirement")
        self.assertFalse(any(event["state"] == "sampled" for event in self.events if event["type"] == "active-page"))

    def test_missing_intermediate_viewport_epoch_withholds_the_pixel_association(self):
        self.job()
        self.viewport.add({**self.view, "epoch": 3, "epoch_ns": str(self.now + 3), "observed_ns": str(self.now + 3)})
        self.complete()
        self.assertEqual(self.events[-1]["reason"], "frame-after-viewport-change")

    def test_lookup_accepts_1080p_fullscreen_window_and_rejects_unsafe_layouts(self):
        fullscreen = {**self.view, "State": "fullscreen-window", "Width": 1920, "Height": 1080}
        self.viewport.add(fullscreen)
        self.assertIsNotNone(self.ocr.current_view())
        self.job()
        self.complete()
        self.assertEqual(self.events[-1]["disposition"], "published")
        for changes in ({"State": "background"}, {"full_client": False}, {"Width": 1280, "Height": 720}):
            self.viewport.add({**fullscreen, **changes})
            self.assertIsNone(self.ocr.current_view())

    def test_shift_starts_while_native_is_still_pending_and_unbound_work_is_withheld(self):
        self.ocr.worker = lambda job: ({"compositor_ns": str(job.started)}, [], b"")
        self.ocr.poll()
        self.assertEqual(self.ocr.job.purpose, "fallback")
        self.assertEqual(self.ocr.native, "pending")
        self.ocr.job.bound = False
        self.complete()
        self.assertEqual(self.events[-1]["disposition"], "unbound")

    def test_repress_requests_one_fresh_scan_each_and_held_shift_does_not_rescan(self):
        jobs = []

        def submit(_worker, job):
            jobs.append(job)
            future = Future()
            future.set_result(({"compositor_ns": str(job.started)}, [], b""))
            return future

        def pulse(gesture, shift=True):
            self.viewport.add({**self.view, "ocr_gesture": gesture, "shift": shift})
            self.ocr.retry_at = 0
            self.ocr.poll()
            self.ocr.poll()

        with patch.object(self.ocr.pool, "submit", submit):
            for _ in range(4):
                pulse(1)
            self.assertEqual([j.attempt for j in jobs], [1, 2])
            for gesture in (2, 3):
                pulse(gesture - 1, shift=False)
                for _ in range(4):
                    pulse(gesture)
            self.assertEqual([j.attempt for j in jobs], [1, 2, 3, 4])
            self.assertEqual([j.revision for j in jobs], [1, 2, 3, 4])
            self.assertEqual([j.purpose for j in jobs[2:]], ["lookup-retry", "lookup-retry"])
            self.ocr.native = "qualified"
            pulse(4)
            self.assertEqual(len(jobs), 4)

    def test_coalesced_press_after_recorder_exhaustion_respects_binding_and_completion(self):
        self.ocr.attempts = 2  # Recorder used both automatic scans before the first press.
        self.ocr.bound_ns = None
        self.viewport.add({**self.view, "ocr_gesture": 1})
        self.ocr.worker = lambda job: ({"compositor_ns": str(job.started)}, [], b"")
        self.ocr.poll()
        self.assertIsNone(self.ocr.job)
        self.ocr.bound_ns = self.now
        self.ocr.poll()
        self.assertEqual(self.ocr.job.attempt, 3)
        self.ocr.future.result()
        self.ocr.poll()
        self.ocr.complete_geometry = True
        self.viewport.add({**self.view, "ocr_gesture": 2})
        self.ocr.retry_at = 0
        self.ocr.poll()
        self.assertIsNone(self.ocr.job)

    def test_same_index_subset_and_superset_conflicts_replace_publication(self):
        a = CharacterCell(0, 10, 10, 30, 30)
        b = CharacterCell(1, 30, 10, 50, 30)
        moved = CharacterCell(0, 100, 100, 120, 120)
        c = CharacterCell(2, 120, 100, 140, 120)
        for current in ([moved, b], [moved], [moved, b, c]):
            with self.subTest(current=current):
                self.ocr.selected = {0: a, 1: b}
                self.job()
                self.ocr.complete({}, current, b"", closing=False)
                self.assertEqual(self.events[-1]["disposition"], "geometry-replaced")
                self.assertEqual(self.events[-2]["position_revision"], self.ocr.job.revision)
                self.assertEqual(list(self.ocr.selected.values()), current)

    def test_empty_result_and_minor_rectangle_jitter_preserve_cells(self):
        cell = CharacterCell(0, 10, 10, 30, 30)
        self.ocr.selected = {0: cell}
        for current in ([], [CharacterCell(0, 11, 9, 31, 29)]):
            self.job()
            self.ocr.complete({}, current, b"", closing=False)
            self.assertEqual(self.events[-1]["disposition"], "no-improvement")
            self.assertEqual(self.ocr.selected, {0: cell})

    def enable_subtitles(self):
        self.ocr.lookup = self.ocr.dictionary_ocr = False
        self.ocr.subtitle_placement = True
        self.viewport.add({**self.view, "shift": False})
        return {**self.view, "shift": False, "subtitle_session": self.active.session_id, "subtitle_page": 1}

    def test_subtitle_capture_requires_current_translation_and_no_lookup_gesture(self):
        request = self.enable_subtitles()
        cells = [CharacterCell(i, 800 + 20 * i, 75, 820 + 20 * i, 100) for i in range(3)]
        jobs = []

        def submit(job):
            jobs.append(job)
            return {"compositor_ns": str(job.started)}, cells, b""

        self.ocr.subtitle_worker = submit
        self.ocr.poll()
        self.assertIsNone(self.ocr.job)
        self.viewport.add({**request, "subtitle_page": 2})
        self.ocr.poll()
        self.assertIsNone(self.ocr.job)
        self.viewport.add(request)
        self.active.publish_position("unavailable", detail="unsupported controls", dismissal_bound=True)
        revision = self.active.position_revision
        self.ocr.poll()
        self.ocr.future.result()
        self.ocr.poll()
        self.assertEqual(len(jobs), 1)
        self.assertEqual((jobs[0].purpose, jobs[0].retain, jobs[0].bound), ("subtitle-area", False, True))
        self.assertEqual(self.events[-1]["type"], "subtitle-area")
        self.assertEqual(self.events[-1]["area"]["top"], 11)
        self.assertEqual(self.active.position_revision, revision)
        self.assertFalse(self.ocr.selected)

    def test_subtitle_fallback_retries_once_and_discards_native_takeover_and_retirement(self):
        request = self.enable_subtitles()
        self.viewport.add(request)
        self.ocr.native = "failed"
        self.ocr.subtitle_worker = lambda j: ({"compositor_ns": str(j.started)}, [], b"")
        self.ocr.poll()
        self.ocr.future.result()
        self.ocr.poll()
        self.assertEqual(self.events[-1]["reason"], "no-reliable-area")
        self.ocr.subtitle_retry_at = 0
        self.ocr.poll()
        self.ocr.future.result()
        self.ocr.native = "qualified"
        self.ocr.poll()
        self.assertEqual(sum(e["type"] == "subtitle-area" for e in self.events), 1)
        self.ocr.native = "failed"
        self.ocr.poll()
        self.assertIsNone(self.ocr.job)
        self.assertEqual(self.ocr.subtitle_attempts, 2)

        for change in ("viewport", "close"):
            with self.subTest(change=change):
                self.ocr.subtitle_attempts = 0
                self.ocr.subtitle_retry_at = 0
                self.ocr.poll()
                self.ocr.future.result()
                if change == "viewport":
                    self.viewport.add({**request, "epoch": 2, "epoch_ns": str(self.now + 1)})
                else:
                    self.active.clear("native-close")
                self.ocr.poll()
                self.assertEqual(sum(e["type"] == "subtitle-area" for e in self.events), 1)
                # Use a new history for the next independent retirement case.
                self.ocr.viewport = ViewportHistory()
                self.ocr.viewport.add(request)

    def test_native_has_a_bounded_opportunity_and_failure_opens_the_earlier_window(self):
        request = self.enable_subtitles()
        self.viewport.add(request)
        view = self.ocr.current_view()
        self.assertIsNone(self.ocr.subtitle_job(view, self.now))
        deadline = self.ocr.capture_ns + NATIVE_OPPORTUNITY_MS * MS
        self.assertIsNone(self.ocr.subtitle_job(view, deadline - 1))
        self.ocr.native = "qualified"
        self.assertIsNone(self.ocr.subtitle_job(view, deadline))
        self.ocr.native = "pending"
        self.assertEqual(self.ocr.subtitle_job(view, deadline).purpose, "subtitle-area")
        self.ocr.native = "failed"
        self.assertEqual(self.ocr.subtitle_job(view, self.now).purpose, "subtitle-area")

    def test_system_retry_reserves_the_second_windows_frame_without_delaying_shift(self):
        request = self.enable_subtitles()
        self.ocr.hybrid = True
        self.ocr.dictionary_ocr = self.ocr.lookup = True
        self.viewport.add(request)
        view = self.ocr.current_view()
        self.ocr.native = "failed"
        for form in ("separator-color", "separator-1C", "inline-color", "trailing-color", None):
            with self.subTest(form=form):
                self.active.system_reading = form
                self.ocr.subtitle_attempts = self.ocr.subtitle_retry_at = 0
                first = self.ocr.subtitle_job(view, self.now)
                self.assertEqual(first.attempt, 1)
                with patch("shizuru.engines.phyre.sen3.sen3_ocr.perf_counter_ns", return_value=self.now):
                    self.ocr.complete_subtitle(first, {}, [], current=True)
                deadline = (self.ocr.capture_ns + NATIVE_OPPORTUNITY_MS * MS if form
                            else self.now + 500 * MS)
                self.assertIsNone(self.ocr.subtitle_job(view, deadline - 1))
                held = {**view, "shift": True}
                self.ocr.attempts = 0
                lookup = self.ocr.dictionary_job(held, self.now)
                self.assertEqual(lookup.purpose, "fallback")
                self.assertEqual(lookup.hybrid_dialogue, form is None)
                self.assertIsNone(self.ocr.subtitle_job(held, deadline))
                retry = self.ocr.subtitle_job(view, deadline)
                self.assertEqual(retry.attempt, 2)
                self.assertEqual(retry.hybrid_dialogue, form is None)
                self.assertIsNone(self.ocr.subtitle_job(view, deadline + 3000 * MS))

    def hybrid_retry(self, shift, *, complementary=False):
        self.ocr = self.active.ocr = OcrFallback(self.active, 123, self.viewport, True, 0,
                                                   hybrid=True, subtitle_placement=True)
        self.addCleanup(self.ocr.close)
        self.ocr.scanner.panel_installed = True
        text = "#F北海道の町へ\n一緒に歩こう" if complementary else "#F北海道です\n一緒に歩こう"
        self.viewport.add({**self.view, "shift": shift, "subtitle_session": self.active.session_id, "subtitle_page": 2})
        self.active.handle(dict(type="dialogue", game="sen3", pageId=2, text=text, capturedNs=str(self.now - 600 * MS)))
        self.active.handle(dict(type="page-lookup-bound", pageId=2, boundNs=str(self.now - 550 * MS)))
        self.ocr.native = "failed"
        lower = glyphs("一緒に歩こう", 340, 69)
        windows = [glyphs("南海道の町へ", 340, 45), lower] if complementary else [lower]
        pp = ([glyphs("北海道の町へ", 340, 45), glyphs("XY一緒に歩こう", 300, 69)] if complementary else
              [glyphs("北海道です", 340, 45), lower])
        with (patch("shizuru.engines.phyre.sen3.sen3_ocr.scan", return_value=({}, [], b"pixels")),
              patch.object(self.ocr.scanner.windows, "request", return_value={"lines": windows}),
              patch.object(self.ocr.scanner.optional, "request", side_effect=(
                  ([{"box": None}] if shift else []) + [{"box": None}, {"lines": pp}]))):
            self.ocr.poll()
            self.ocr.future.result()
            self.ocr.poll()
            self.assertFalse(self.ocr.subtitle_ready)
            self.assertEqual(sorted(self.ocr.selected), list(range(text.index("\n") + 1, len(text))) if shift else [])
            self.ocr.retry_at = self.ocr.subtitle_retry_at = 0
            self.ocr.poll()
            self.assertEqual(self.ocr.job.attempt, 2)
            self.ocr.future.result()
        return text

    def test_ordinary_hybrid_auto_retry_can_place_without_publishing_lookup(self):
        self.hybrid_retry(shift=False)
        self.ocr.poll()
        band = self.events[-1]
        self.assertEqual((band["type"], band["source"], band["attempt"]), ("subtitle-area", "pp-ocrv5-mobile", 2))
        self.assertEqual(band["hybrid_decisions"][-1]["japanese_by_row"], [5, 6])
        self.assertEqual(band["area"], {"left": 0, "top": 3.5, "right": 1920, "bottom": 197.5})
        self.assertFalse(self.ocr.selected)
        self.assertEqual(self.ocr.attempts, 0)

    def test_ordinary_hybrid_shift_retry_publishes_only_the_independent_full_proposal(self):
        text = self.hybrid_retry(shift=True)
        self.ocr.poll()
        sampled, band, summary = self.events[-3:]
        self.assertEqual((sampled["text"], sampled["lookup_text"]), (text, text))
        self.assertEqual([c["char_index"] for c in sampled["cells"]], [2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13])
        self.assertEqual((band["source"], summary["provider"], summary["disposition"]),
                         ("dictionary-pp-ocrv5-mobile", "pp-ocrv5-mobile", "published"))
        self.assertEqual(self.ocr.subtitle_attempts, 0)

    def test_completed_neural_retry_cannot_restore_a_retired_page(self):
        self.hybrid_retry(shift=True)
        self.active.clear("native-close")
        self.ocr.poll()
        self.assertEqual(self.events[-1]["disposition"], "stale")
        self.assertFalse(self.ocr.selected)
        self.assertFalse(any(e["type"] == "subtitle-area" for e in self.events))

    def test_completed_complementary_rows_cannot_cross_viewport_epochs(self):
        self.hybrid_retry(shift=True, complementary=True)
        frame, cells, _ = self.ocr.future.result()
        self.assertEqual(len(cells), 12)
        self.assertEqual(frame["stages"][frame["selected_stage"]]["derived"], "windows-corroborated-suffix")
        self.viewport.add({**self.view, "epoch": 2, "epoch_ns": str(self.now + 1)})
        self.ocr.poll()
        self.assertEqual(self.events[-1]["disposition"], "stale")
        self.assertFalse(any(e["type"] == "subtitle-area" for e in self.events))

    def test_completed_neural_auto_retry_yields_to_native(self):
        self.hybrid_retry(shift=False)
        self.ocr.native = "qualified"
        self.ocr.poll()
        self.assertFalse(self.ocr.subtitle_ready)
        self.assertFalse(any(e["type"] == "subtitle-area" and e["area"] for e in self.events))

    def trailing_job(self, page, text="北海道の街。", form="trailing-color"):
        self.ocr.subtitle_placement = self.ocr.hybrid = True
        request = {**self.view, "subtitle_session": self.active.session_id, "subtitle_page": page}
        self.viewport.add(request)
        self.active.handle(dict(type="dialogue", game="sen3", pageId=page, text=text,
                                systemReading=form, capturedNs=str(self.now - 600 * MS)))
        self.active.handle(dict(type="page-lookup-bound", pageId=page, systemReading=form,
                                boundNs=str(self.now - 550 * MS)))
        self.ocr.native = "failed"
        self.ocr.job = job = self.ocr.dictionary_job(self.ocr.current_view(), self.now)
        cells, alignment = localize(job.text, job.indices, {"lines": [glyphs(text, 340, 45)]}, 1280, 720)
        return request, cells, dict(provider="pp-ocrv5-mobile", geometry="ctc-estimate", alignment=alignment)

    def test_complete_trailing_dictionary_frame_supplies_auto_after_windows_misses(self):
        request, cells, frame = self.trailing_job(2)
        self.ocr.subtitle_attempts = 2
        self.assertEqual(len(cells), 5)  # Six scalars including punctuation.
        self.viewport.add({**request, "shift": False})
        self.ocr.complete(frame, cells, b"", closing=False)
        sampled, area, summary = self.events[-3:]
        self.assertEqual((sampled["state"], summary["disposition"]), ("sampled", "published"))
        self.assertEqual((area["type"], area["source"]), ("subtitle-area", "dictionary-pp-ocrv5-mobile"))
        self.assertEqual(area["area"], subtitle_area(self.ocr.job.text, self.ocr.job.indices, cells, frame["alignment"]))
        self.assertTrue(self.ocr.subtitle_ready)
        self.assertEqual(self.ocr.subtitle_attempts, 2)

    def test_trailing_band_requires_current_unconflicted_complete_dictionary_publication(self):
        for page, case in enumerate(("ordinary", "system-color", "separator-color", "inline-color", "separator-1C",
                                     "multiline", "partial", "wrong-index", "row-conflict", "budget", "speaker",
                                     "failure", "replaced", "unchanged", "unbound", "stale", "native", "retired",
                                     "no-translation", "already-placed", "no-shift", "wrong-geometry"), start=2):
            with self.subTest(case=case):
                form = case if case in ("separator-color", "separator-1C", "inline-color") else "trailing-color"
                request, cells, frame = self.trailing_job(page)
                self.active.system_reading = None if case in ("ordinary", "system-color") else form
                self.active.system_plan = case == "system-color"
                if case == "multiline":
                    self.ocr.job.text = "北海道\nの街"
                elif case == "partial":
                    cells.pop()
                elif case == "wrong-index":
                    cells[-1] = CharacterCell(5, 700, 75, 720, 100)
                elif case in ("row-conflict", "budget", "speaker"):
                    key = {"row-conflict": "conflicting_rows", "budget": "alignment_budget_exhausted",
                           "speaker": "speaker_cells_withheld"}[case]
                    frame["alignment"][key] = 1
                elif case == "failure":
                    frame["error"] = "stage-timeout"
                elif case == "replaced":
                    self.ocr.selected = {0: CharacterCell(0, 0, 0, 10, 10)}
                elif case == "unchanged":
                    self.ocr.selected = {c.char_index: c for c in cells}
                elif case == "unbound":
                    self.ocr.bound_ns = None
                elif case == "stale":
                    self.viewport.add({**request, "epoch": 2, "epoch_ns": str(self.now + 1)})
                elif case == "native":
                    self.ocr.native = "qualified"
                elif case == "retired":
                    self.active.clear("native-close")
                elif case == "no-translation":
                    self.viewport.add({**request, "subtitle_page": page - 1})
                elif case == "already-placed":
                    self.ocr.subtitle_ready = True
                elif case == "no-shift":
                    self.ocr.job.view = {**self.ocr.job.view, "shift": False}
                elif case == "wrong-geometry":
                    frame["geometry"] = "word"
                self.ocr.complete(frame, cells, b"", closing=False)
                self.assertFalse(any(e["type"] == "subtitle-area" for e in self.events))
                self.ocr.viewport = self.viewport = ViewportHistory()

    def test_shift_cancels_placement_and_reuses_bound_dictionary_windows_evidence(self):
        request = self.enable_subtitles()
        self.ocr.dictionary_ocr = self.ocr.lookup = True
        self.ocr.native = "failed"
        self.viewport.add(request)
        cells = [CharacterCell(i, 800 + 20 * i, 75, 820 + 20 * i, 100) for i in range(3)]
        area = subtitle_area("北海道", [0, 1, 2], cells, {})
        jobs = []
        def submit(_worker, job):
            jobs.append(job)
            return Future()
        with patch.object(self.ocr.pool, "submit", submit):
            self.ocr.poll()
            self.assertTrue(self.ocr.stage_current(jobs[0]))
            self.viewport.add({**request, "shift": True, "ocr_gesture": 1})
            self.assertFalse(self.ocr.stage_current(jobs[0]))
            self.ocr.future.set_result(({"error": "stage-cancelled"}, [], b""))
            self.ocr.poll()
            self.assertEqual(self.ocr.subtitle_attempts, 0)
            self.assertEqual(jobs[1].purpose, "fallback")
            self.assertTrue(jobs[1].share_subtitle)
            self.ocr.future.set_result(({"subtitle_area": area}, cells, b""))
            self.ocr.poll()
            self.assertTrue(self.ocr.subtitle_ready)
            self.assertEqual(self.ocr.selected, {c.char_index: c for c in cells})
            self.assertEqual(next(e for e in self.events if e["type"] == "subtitle-area")["source"],
                             "dictionary-windows")
            self.viewport.add(request)
            self.ocr.poll()
            self.assertEqual(len(jobs), 2)


class ImageTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows capture subprocess")
    def test_capture_acquisition_can_cancel_a_running_helper(self):
        started = perf_counter_ns()
        self.assertIsNone(acquire([sys._base_executable, "-c", "import time; time.sleep(30)"],
                                  lambda: perf_counter_ns() - started < 250 * MS))

    @staticmethod
    def packet(record):
        return {"record_id": record, "page_id": record, "kind": "failure", "final": True, "first_failure": {},
                "transport": {"dropped": 0, "coalesced": 0}, "display": None}

    def test_late_image_patches_final_and_retention_counts_the_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            writer = SpecimenWriter(SpecimenLimits(1, 4000, 0), "c" * 32, 123, "bundle", directory=path, ocr=True)
            writer.submit(self.packet(1))
            writer.ocr(1, {"attempt": 1, "frame": {"lines": []}}, bytes(range(256)) * 16)
            writer.close()
            file, = path.glob("*.json.gz")
            record = read_specimen(file)
            self.assertTrue(record["native"]["final"])
            self.assertEqual(verify_image(file, record), bytes(range(256)) * 16)
            writer = SpecimenWriter(SpecimenLimits(1, 4000, 0), "d" * 32, 123, "bundle", directory=path, ocr=True)
            writer.submit(self.packet(2))
            writer.close()
            self.assertFalse(list(path.glob("*.bgra.gz")))
            self.assertFalse(file.exists())

    def test_final_retirement_withholds_a_frame_stamped_after_the_occurrence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            writer = SpecimenWriter(SpecimenLimits(), "c" * 32, 123, "bundle", directory=path, ocr=True)
            writer.ocr(1, {"attempt": 1, "frame": {"compositor_ns": "10"}}, b"pixels")
            writer.submit({**self.packet(1), "retirement": {"qpc_ns": "9"}})
            writer.close()
            file, = path.glob("*.json.gz")
            evidence = read_specimen(file)["ocr_frame"]
            self.assertEqual(evidence["attempts"][0]["evidence_omitted"], "frame-after-native-retirement")
            self.assertEqual(evidence["image"]["state"], "no-pixels")
            self.assertFalse(list(path.glob("*.bgra.gz")))

    def test_repeated_gestures_keep_image_attempt_and_bound_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            writer = SpecimenWriter(SpecimenLimits(), "c" * 32, 123, "bundle", directory=path, ocr=True)
            for attempt in range(1, 10):
                writer.ocr(1, {"attempt": attempt, "frame": {}}, b"original" if attempt == 2 else b"")
            writer.submit(self.packet(1))
            writer.close()
            file, = path.glob("*.json.gz")
            record = read_specimen(file)
            evidence = record["ocr_frame"]
            self.assertEqual([item["attempt"] for item in evidence["attempts"]], [2, 7, 8, 9])
            self.assertEqual(evidence["attempts_omitted"], 5)
            self.assertEqual(evidence["image"]["attempt"], 2)
            self.assertEqual(verify_image(file, record), b"original")

    def test_compositor_clock_can_lead_dequeue_but_cannot_precede_the_request(self):
        now = perf_counter_ns()
        view = dict(hwnd="123", pid=123, Width=1280, Height=720, Dpi=96, state="windowed")
        job = Job(1, 1, view, now - 100_000_000, 1, "fallback", False, True, "北海道", [0, 1, 2])
        frame = dict(dequeued_ns=str(now - 20_000_000), compositor_ns=str(now - 16_000_000),
                     angle=0, lines=[glyphs("北海道", 1, 1)])
        with patch("shizuru.engines.phyre.sen3.sen3_ocr.subprocess.run") as worker:
            worker.return_value = CompletedProcess([], 0, json.dumps(frame).encode() + b"\n", b"")
            _, cells, _ = scan(job)
            self.assertEqual(len(cells), 3)
            frame["compositor_ns"] = str(job.started - 1)
            worker.return_value = CompletedProcess([], 0, json.dumps(frame).encode() + b"\n", b"")
            self.assertEqual(scan(job)[0]["error"], "invalid-compositor-time")
            worker.side_effect = TimeoutExpired([], 2.5)
            self.assertEqual(scan(job)[0]["error"], "worker-timeout")


if __name__ == "__main__":
    unittest.main()
