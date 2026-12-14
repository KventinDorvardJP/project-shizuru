import io
import json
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


TITLE = {"text": "#-656y春の花", "hidden": [[0, 6]],
         "rows": [dict(start=0, end=9, x=720, y=140, height=36, width=90)]}
BODY = {"text": "#003c𠮷野#2Rよしの#川#000c\n　　\n#003c\n𠮷野川",
        "hidden": [[0, 5], [7, 14], [15, 20], [24, 29]],
        "rows": [dict(start=0, end=20, x=500, y=240, height=36, width=90),
                 dict(start=30, end=33, x=540, y=384, height=36, width=90)]}
TITLE_RUNS = [dict(text="春の花", x=720, y=140, height=36, advances=[29.25, 27.75, 29.25])]
BODY_RUNS = [dict(text="𠮷野川", x=500, y=240, height=36, advances=[28.5, 27.75, 29.25]),
             dict(text="𠮷野川", x=540, y=384, height=36, advances=[28.5, 27.75, 29.25])]
PROFILE = [{"text": "名前"}, {"text": "#147c見出し", "hidden": [[0, 5]],
                           "rows": [dict(start=5, end=8, x=720, y=140, height=36, width=90)]},
           {"text": "本文"}, {"text": "記録"}, {"text": "本文"}]


def reading(number=1, state="pending", **detail):
    event = dict(type="book", game="sen3", occurrenceId=number, state=state)
    if state == "pending":
        event.update(capturedNs=str(perf_counter_ns() - 600 * MS), blocks=[TITLE, BODY])
    if state == "sampled":
        event.update(blockIndex=1, runs=BODY_RUNS)
    return {**event, **detail}


class ReadingTests(unittest.TestCase):
    def test_optional_observers_do_not_disable_others(self):
        read = Path.read_text

        def load(path, **options):
            if path.name == "sen3_book.js":
                raise FileNotFoundError()
            if path.name == "sen3_profile.js":
                return "/* profile fixture */"
            return read(path, **options)

        with patch.object(Path, "read_text", load), patch("shizuru.engines.phyre.sen3.sen3_active.status") as warning:
            prior = positioning_source(notebook=True, profile=True)
            warning.assert_not_called()
            self.assertIn("/* profile fixture */", prior)
            self.assertEqual(positioning_source(notebook=True, profile=True, book=True), prior)
            warning.assert_called_once()
        emit = Mock()
        disabled = ActivePageDiagnostics(emit)
        disabled.handle(reading())
        disabled.handle(reading(type="profile"))
        emit.assert_not_called()

    def test_backend_retains_scalar_indices_without_requests_for_english_or_specimens(self):
        protocol = io.StringIO()

        def capture(frida, adapter, *, source, overlay, stop):
            with overlay(123, None) as active:
                active.specimens = Mock()
                active.handle(dict(type="book-hook", game="sen3", state="ready"))
                active.handle(reading(identity={"key": "private"}))
                active.handle(reading(state="sampled"))
                active.handle(reading(state="sampled", blockIndex=0, runs=TITLE_RUNS))
                active.handle(reading(state="invalidated", reason="closed"))
                active.for_specimen_drain().handle(reading(2))
                active.specimens.position.assert_not_called()

        with (patch.object(overlay_backend.sys, "stdout", protocol),
              patch.object(overlay_backend.sys, "stderr", io.StringIO()),
              patch.object(overlay_backend, "Thread"),
              patch.object(overlay_backend, "PageTranslations") as translations,
              patch.object(overlay_backend, "run_capture", side_effect=capture)):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=True, official_index="fixture")
        translations.return_value.page.assert_not_called()
        start, ready, pending, body, title, end, stop = map(json.loads, protocol.getvalue().splitlines())
        self.assertEqual([e["type"] for e in (start, ready, pending, body, title, end, stop)],
                         ["session-start", "book-hook", "book", "book", "book", "book", "session-end"])
        self.assertEqual((pending["block_count"], body["block_index"], title["block_index"]), (2, 1, 0))
        self.assertEqual(title["lookup_text"], "春の花")
        self.assertEqual(title["lookup_indices"], [6, 7, 8])
        self.assertEqual(body["lookup_text"], "𠮷野川\n　　\n\n𠮷野川")
        self.assertEqual(body["lookup_indices"], [5, 6, 14, 20, 21, 22, 23, 29, 30, 31, 32])
        self.assertEqual([c["char_index"] for c in body["cells"]], [5, 6, 14, 30, 31, 32])
        self.assertEqual((body["cells"][1]["left"], body["cells"][3]["top"]), (528.5, 384))
        for event in (pending, body, title, end):
            self.assertEqual((event["session_id"], event["occurrence_id"]), (start["session_id"], 1))
            self.assertFalse(event.keys() & {"text", "identity", "page_id", "terminal_diagnostic", "script_identity"})
        self.assertFalse("lookup_text" in pending or "lookup_text" in end)

    def test_rejects_unverified_projection_partial_draws_and_retired_occurrences(self):
        events = []
        active = ActivePageDiagnostics(events.append, book=True)
        active.handle(reading(game="other"))
        rejected = [dict(capturedNs=None), dict(blocks=[]), dict(blocks=[{}])]
        for bad in (dict(hidden=[]), dict(hidden=[[0, 4]]), dict(text="#1C本文", hidden=[[0, 3]]),
                    dict(text="不正\x00"), dict(rows=BODY["rows"][:1]), dict(rows=BODY["rows"][::-1])):
            rejected.append(dict(blocks=[{**BODY, **bad}]))
        for i, fields in enumerate(rejected, 1):
            active.handle(reading(i, **fields))
            active.handle(reading(i, "sampled"))
        self.assertEqual(events, [])
        active.handle(reading(10))
        active.handle(reading(10))
        for index in (None, True, -1, 2):
            active.handle(reading(10, "sampled", blockIndex=index))
        self.assertEqual(len(events), 1)
        incomplete = [None, [], BODY_RUNS[:1], BODY_RUNS[::-1], [False]]
        for bad in (dict(x=540), dict(height=32), dict(text="夜の川"), dict(start=5),
                    dict(advances=[29, 29]), dict(advances=[29, 0, 29]), dict(advances=[29, 29, 1900])):
            incomplete.append([{**BODY_RUNS[0], **bad}, BODY_RUNS[1]])
        for runs in incomplete:
            active.handle(reading(10, "sampled", runs=runs))
            self.assertEqual(events[-1]["type"], "book-native")
        active.handle(reading(10, "sampled"))
        active.handle(reading(11))
        active.handle(reading(10, "invalidated"))
        active.handle(reading(10, "sampled"))
        active.handle(reading(11, "sampled"))
        active.handle(dict(type="book-hook", game="sen3", state="unavailable"))
        active.handle(reading(11))
        active.handle(reading(11, "sampled"))
        self.assertEqual([(e["occurrence_id"], e["state"]) for e in events if e["type"] == "book"],
                         [(10, "pending"), (10, "sampled"), (10, "invalidated"),
                          (11, "pending"), (11, "sampled"), (11, "invalidated")])

    def test_wrapped_rows_without_independent_ocr_bounds_can_supply_native_measurements(self):
        events = []
        active = ActivePageDiagnostics(events.append, book=True)
        active.handle(reading(blocks=[{"text": "𠮷野川𠮷野川"}]))
        runs = [{**run, "start": 3 * i, "end": 3 * i + 3} for i, run in enumerate(BODY_RUNS)]
        active.handle(reading(state="sampled", blockIndex=0, runs=runs))
        self.assertEqual([c["char_index"] for c in events[-1]["cells"]], list(range(6)))

    def test_book_ruby_requires_one_or_two_ascii_digits_without_a_leading_zero(self):
        for number in ("0", "01", "100", "1２", "1", "99"):
            with self.subTest(number=number):
                events = []
                active = ActivePageDiagnostics(events.append, book=True)
                text = f"日#{number}Rひ#"
                active.handle(reading(blocks=[{"text": text, "hidden": [[1, len(text)]]}]))
                self.assertEqual([event["state"] for event in events], ["pending"] if number in ("1", "99") else [])

    def test_profile_title_control_and_duplicate_detail_text_are_scoped_by_block(self):
        events = []
        active = ActivePageDiagnostics(events.append, book=True, profile=True)
        active.handle(reading(type="profile", blocks=[PROFILE[1]]))
        self.assertFalse(events)
        active.handle(reading(2, type="profile", blocks=PROFILE))
        active.handle(reading(2, "sampled", type="profile", runs=[{**TITLE_RUNS[0], "text": "見出し"}]))
        self.assertEqual(events[-1]["lookup_indices"], [5, 6, 7])
        for index, top in ((2, 250), (4, 450)):
            run = dict(text="本文", start=0, end=2, x=500, y=top, height=36, advances=[29, 29])
            active.handle(reading(2, "sampled", type="profile", blockIndex=index, runs=[run]))
            self.assertEqual(events[-1]["cells"][0]["top"], top)
            self.assertEqual(events[-1]["block_index"], index)
        active.handle(reading(3, type="profile", blocks=PROFILE[:3]))
        active.handle(reading(2, "sampled", type="profile", blockIndex=4, runs=[run]))
        active.handle(reading(3, "sampled", type="profile", blockIndex=4, runs=[run]))
        self.assertEqual((events[-1]["state"], events[-1]["block_count"]), ("pending", 3))


class ReadingOcrTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.active = ActivePageDiagnostics(self.events.append, notebook=True, book=True, profile=True)
        self.viewport = ViewportHistory()
        stamp = str(perf_counter_ns() - 1000 * MS)
        self.view = dict(pid=123, revision=1, epoch=1, epoch_ns=stamp, observed_ns=stamp, State="fullscreen-window",
                         Width=1920, Height=1080, X=0, Y=0, Dpi=96, full_client=True, hwnd="456",
                         subtitle_session=self.active.session_id, subtitle_page=1, shift=False)
        self.viewport.add(self.view)
        self.ocr = self.active.ocr = OcrFallback(self.active, 123, self.viewport, True, 4, subtitle_placement=True)
        self.addCleanup(self.ocr.close)
        self.jobs = []

        def submit(worker, job):
            self.jobs.append(job)
            return Future()

        self.enterContext(patch.object(self.ocr.pool, "submit", submit))

    def shift(self):
        self.viewport.add({**self.view, "shift": True, "ocr_gesture": 1})
        self.ocr.poll()

    def finish(self, *cells):
        self.ocr.future.set_result(({"alignment": {"state": "localized"}, "subtitle_area": {"left": 0}}, cells, b""))
        self.ocr.poll()

    def test_each_bound_block_has_a_crop_and_native_priority_without_placement(self):
        self.active.handle(reading(blocks=[{"text": "独立"}, TITLE, BODY]))
        self.ocr.poll()
        self.assertFalse(self.jobs)
        self.shift()
        title, = self.jobs
        self.assertEqual(title.text, "春の花")
        self.assertEqual(description_crop(title.row_bounds, 1920, 1080), (720, 140, 90, 36))
        self.assertFalse(title.retain or title.share_subtitle)
        self.finish(CharacterCell(6, 720, 140, 748, 176), CharacterCell(0, 720, 140, 748, 176),
                    CharacterCell(7, 500, 240, 528, 276))
        sample, summary = self.events[-2:]
        self.assertEqual([c["char_index"] for c in sample["cells"]], [6])
        self.assertEqual((summary["type"], summary["block_index"], summary["disposition"]),
                         ("book-ocr", 1, "published"))
        body = self.jobs[-1]
        self.assertEqual(description_crop(body.row_bounds, 1920, 1080), (500, 240, 130, 180))
        self.assertTrue(self.ocr.stage_current(body))
        self.active.handle(reading(state="sampled", blockIndex=1, runs=TITLE_RUNS))
        self.assertEqual(self.events[-1]["position_revision"], 2)
        self.assertTrue(self.ocr.stage_current(body))
        self.active.handle(reading(state="sampled", blockIndex=2))
        self.assertFalse(self.ocr.stage_current(body))
        self.finish(CharacterCell(5, 500, 240, 528, 276))
        self.assertEqual(self.events[-1]["disposition"], "native-preferred")
        self.assertEqual(len(self.jobs), 2)
        self.assertFalse(any(e["type"] == "subtitle-area" for e in self.events))

    def test_replacement_priority_and_view_changes_interrupt_serialized_jobs(self):
        self.active.handle(reading())
        self.shift()
        self.active.handle(reading(2))
        self.assertFalse(self.ocr.stage_current(self.jobs[0]))
        self.finish()
        self.assertEqual((self.events[-1]["occurrence_id"], self.events[-1]["disposition"]), (1, "stale"))
        self.active.handle(reading(type="notebook", text="春の花", origin={"x": 720, "y": 140}))
        self.finish()
        self.assertEqual(self.events[-1]["disposition"], "stale")
        self.assertIs(self.ocr.running, self.active.notebook.ocr)
        self.active.handle(reading(state="invalidated", type="notebook"))
        self.finish()
        self.assertEqual(self.events[-1]["type"], "notebook-ocr")
        self.assertIs(self.ocr.running, self.active.book.blocks[1].ocr)
        self.viewport.add({**self.view, "epoch": 2, "epoch_ns": str(perf_counter_ns()), "State": "background"})
        self.finish()
        self.assertEqual(self.events[-1]["disposition"], "stale")
        self.assertIsNone(self.ocr.future)
        self.active.clear()
        self.assertEqual(self.events[-1]["reason"], "session-end")

    def test_profile_ocr_projects_the_title_and_scopes_same_row_blocks_until_scroll(self):
        # An unlocked heading and detail can share a baseline and repeat the same text.
        pair = [{"text": "雪の町", "rows": [dict(start=0, end=3, x=x, y=574, height=36, width=87.75)]}
                for x in (802, 1026)]
        self.active.handle(reading(type="profile", blocks=[*PROFILE[:3], *pair]))
        self.ocr.poll()
        self.assertFalse(self.jobs)
        self.shift()
        title, = self.jobs
        self.assertEqual((title.text, title.indices), ("見出し", [5, 6, 7]))
        scanner = self.ocr.scanner
        line = [[c, 28 * i, 0, 28, 32] for i, c in enumerate("見出し")]
        scanner.windows.request = Mock(return_value={"lines": [line]})
        scanner.optional.request = Mock(return_value={"lines": []})
        frame = {}
        cells = scanner.recognize(title, frame, bytes(1920 * 1080 * 4))
        self.assertEqual(frame["stages"][0]["crop"], (720, 140, 90, 36))
        scanner.optional.request.assert_not_called()
        self.finish(*cells)
        sample = self.events[-2]
        self.assertEqual((sample["type"], sample["block_index"], sample["lookup_text"]), ("profile", 1, "見出し"))
        self.assertEqual([cell["char_index"] for cell in sample["cells"]], [5, 6, 7])

        heading = self.jobs[-1]
        self.assertEqual(description_crop(heading.row_bounds, 1920, 1080), (802, 574, 88, 36))
        self.finish(CharacterCell(0, 802, 574, 830, 610), CharacterCell(1, 1054, 574, 1082, 610))
        self.assertEqual(self.events[-2]["block_index"], 3)
        self.assertEqual([cell["char_index"] for cell in self.events[-2]["cells"]], [0])
        detail = self.jobs[-1]
        self.assertEqual(description_crop(detail.row_bounds, 1920, 1080), (1026, 574, 88, 36))
        self.assertTrue(self.ocr.stage_current(detail))
        self.active.handle(reading(state="invalidated", type="profile", reason="scroll"))
        self.assertFalse(self.ocr.stage_current(detail))
        self.finish(CharacterCell(1, 1054, 574, 1082, 610))
        self.assertEqual(self.events[-2]["state"], "invalidated")
        summary = self.events[-1]
        self.assertEqual((summary["type"], summary["block_index"], summary["disposition"]),
                         ("profile-ocr", 4, "stale"))
        self.assertTrue(all(job.purpose == "fallback" and not job.share_subtitle for job in self.jobs))
        self.assertFalse(any(event["type"] == "subtitle-area" for event in self.events))


if __name__ == "__main__":
    unittest.main()
