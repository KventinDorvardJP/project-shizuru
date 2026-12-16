from concurrent.futures import Future
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from threading import Event
from time import perf_counter_ns
import unittest
from unittest.mock import Mock, patch

from shizuru import overlay_backend
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source
from shizuru.engines.phyre.sen3.sen3_ocr import MS, OcrFallback
from shizuru.engines.phyre.sen3.sen3_specimens import ViewportHistory
from shizuru.translation import ProviderUnavailable


def row(text, x, y, *, start=0, height=36):
    return dict(start=start, end=start + len(text), x=x, y=y, height=height)


def runs(block):
    return [{**r, "text": block["text"][r["start"]:r["end"]], "advances": [16.5] * (r["end"] - r["start"])}
            for r in block["rows"]]


NAME = "𠮷野の町"
LIST = {"role": "row", "text": NAME, "rows": [row(NAME, 700, 412)]}
TITLE = {"role": "title", "text": NAME, "rows": [row(NAME, 1260, 250, height=29)]}
LONG = "東" * 33
REQUEST = {"role": "request", "text": LONG + "\n　\n\n　川へ",
           "rows": [row(LONG[:20], 1175, 346, height=29), row(LONG[20:], 1175, 378, start=20, height=29),
                    row("　川へ", 1175, 474, start=37, height=29)]}
BLOCKS = [LIST, TITLE, REQUEST]


def quest(number=1, state="pending", **fields):
    event = dict(type="quest", game="sen3", occurrenceId=number, state=state)
    if state == "pending":
        event.update(surface="sheet", capturedNs=str(perf_counter_ns() - 600 * MS), key=number, title=NAME, blocks=BLOCKS)
    return {**event, **fields}


def sample(number=1, index=0, **fields):
    return quest(number, "sampled", blockIndex=index, **({"runs": runs(BLOCKS[index])} | fields))


class QuestTests(unittest.TestCase):
    def test_missing_optional_quest_source_leaves_other_observers_intact(self):
        read = Path.read_text

        def source(path, **kwargs):
            if path.name == "sen3_quest.js":
                raise FileNotFoundError()
            return read(path, **kwargs)

        baseline = positioning_source(battle=True, notebook=True, profile=True)
        with (patch.object(Path, "read_text", source),
              patch("shizuru.engines.phyre.sen3.sen3_active.status") as warning):
            self.assertEqual(positioning_source(battle=True, notebook=True, profile=True, quest=True), baseline)
            warning.assert_called_once()

    def test_independent_title_copies_long_wrapped_line_and_whitespace_preserve_scalar_positions(self):
        events = []
        active = ActivePageDiagnostics(events.append, quest=True, quest_lookup=True)
        active.ocr = Mock()
        active.handle(quest())
        for index in (2, 0, 1):
            active.handle(sample(index=index))
        pending, body, envelope, title = events
        self.assertEqual(pending["identity"], {"key": 1, "japanese_text": NAME})
        self.assertEqual((pending["surface"], pending["block_count"]), ("sheet", 3))
        self.assertEqual((body["role"], body["lookup_text"]), ("request", REQUEST["text"]))
        self.assertEqual(body["lookup_indices"], list(range(40)))
        self.assertEqual([c["char_index"] for c in body["cells"]], [*range(33), 37, 38, 39])
        self.assertEqual([body["cells"][i]["top"] for i in (0, 20, 33)], [346, 378, 474])
        self.assertEqual([b["block_index"] for b in (envelope, title)], [0, 1])
        self.assertEqual([b["lookup_text"] for b in (envelope, title)], [NAME, NAME])
        self.assertEqual([b["cells"][1]["left"] for b in (envelope, title)], [716.5, 1276.5])
        active.ocr.lookup_surface.assert_not_called()

    def test_incomplete_or_foreign_draws_and_disabled_observer_cannot_recover_old_blocks(self):
        events = []
        active = ActivePageDiagnostics(events.append, quest=True, quest_lookup=True)
        active.for_specimen_drain().handle(quest())
        active.handle(quest(game="other"))
        active.handle(quest(surface="profile"))
        active.handle(quest(2, capturedNs=None))
        self.assertFalse(events)
        active.handle(quest(3, key=True))
        self.assertNotIn("identity", events[-1])
        for change in (dict(x=701), dict(start=1), dict(text="別の町"), dict(advances=[16, 16, 16, 1600])):
            active.handle(sample(3, runs=[runs(LIST)[0] | change]))
            self.assertEqual(events[-1]["type"], "quest-native")
        active.handle(sample(3, 2, runs=runs(REQUEST)[:-1]))
        self.assertEqual(events[-1]["type"], "quest-native")
        active.handle(sample(3))
        active.handle(quest(4, surface="envelope", blocks=[TITLE]))
        self.assertEqual((events[-1]["block_count"], events[-1]["identity"]["key"]), (0, 4))
        active.handle(sample(4))
        active.handle(quest(5, surface="notebook", blocks=[TITLE | {"text": "#147c" + NAME, "hidden": [[0, 5]]}]))
        self.assertEqual(events[-1]["block_count"], 0)
        active.handle(quest(6, surface="notebook", blocks=[TITLE]))
        active.handle(quest(3, "invalidated"))
        active.handle(sample(3))
        active.handle(sample(6, runs=runs(TITLE)))
        active.handle(dict(type="quest-hook", game="sen3", state="unavailable"))
        active.handle(quest(6))
        active.handle(sample(6))
        self.assertEqual([e["occurrence_id"] for e in events if e["state"] == "sampled"], [3, 6])
        self.assertEqual(events[-2]["reason"], "observer-unavailable")

    def test_quest_interrupts_covered_ocr_and_never_schedules_its_own(self):
        events, viewport = [], ViewportHistory()
        active = ActivePageDiagnostics(events.append, quest_lookup=True)
        stamp = str(perf_counter_ns() - 1200 * MS)
        viewport.add(dict(pid=1, revision=1, epoch=1, epoch_ns=stamp, observed_ns=stamp, State="fullscreen-window",
                          Width=1920, Height=1080, X=0, Y=0, Dpi=96, full_client=True, hwnd="456", shift=True))
        ocr = active.ocr = OcrFallback(active, 1, viewport, True, 0, subtitle_placement=True)
        self.addCleanup(ocr.close)
        submit = self.enterContext(patch.object(ocr.pool, "submit", side_effect=lambda *_: Future()))
        captured = str(perf_counter_ns() - 900 * MS)
        active.handle(dict(type="dialogue", game="sen3", pageId=1, capturedNs=captured, text="別の場面"))
        active.handle(dict(type="page-lookup-bound", pageId=1, boundNs=captured))
        ocr.poll()
        self.assertTrue(ocr.stage_current(ocr.job))
        active.handle(quest())
        self.assertFalse(ocr.stage_current(ocr.job))
        ocr.future.set_result(({"alignment": {"state": "localized"}}, [], b""))
        ocr.poll()
        self.assertEqual(events[-1]["disposition"], "stale")
        active.handle(sample())
        ocr.poll()
        self.assertEqual(submit.call_count, 1)
        active.handle(quest(1, "invalidated"))
        self.assertEqual(ocr.current_surfaces(), (ocr,))

    def run_backend(self, exercise, provider, *, lookup=True, english=True):
        rows, results = [], Queue()

        @contextmanager
        def transport(*args, **kwargs):
            def emit(event):
                rows.append(event)
                if event["type"] == "translation-quest":
                    results.put(event)
            yield emit, Event()

        def capture(frida, adapter, *, source, overlay, stop):
            self.assertEqual("function installQuest(" in source, lookup or english)
            self.assertEqual("const SHIZURU_QUEST_LOOKUP = true;" in source, lookup)
            with overlay(123, None) as active:
                exercise(active, results)
                active.clear()

        with (patch.object(overlay_backend, "_transport", transport),
              patch.object(overlay_backend, "run_capture", capture),
              patch.object(overlay_backend, "open_quest", provider),
              patch.object(overlay_backend, "open_official_english", side_effect=ProviderUnavailable("no-index"))):
            overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=lookup,
                                                official_index="missing" if english else None)
        self.assertFalse(any(e.keys() & {"identity", "japanese_text", "title"} for e in rows))
        self.assertEqual(provider.call_count, int(english))
        return rows

    def test_all_flag_combinations_and_unavailable_tables_keep_lookup_and_subtitles_independent(self):
        for english, lookup, failure in ((False, False, False), (False, True, False), (True, False, False),
                                         (True, True, False), (True, True, True)):
            with self.subTest(english=english, lookup=lookup, failure=failure):
                reader = Mock(return_value={"state": "available", "text": "Name"})
                provider = Mock(return_value=reader, side_effect=ProviderUnavailable("missing-table") if failure else None)

                def exercise(active, results):
                    active.handle(dict(type="quest-hook", game="sen3", state="ready"))
                    active.handle(quest())
                    active.handle(sample())
                    if english:
                        result = results.get(timeout=2)
                        self.assertEqual((result["provider"], result["occurrence_id"], result["output"]),
                                         ("cs3-quest", 1, "official-en"))
                        self.assertEqual(result.get("reason") or result.get("text"), "missing-table" if failure else "Name")

                rows = self.run_backend(exercise, provider, lookup=lookup, english=english)
                self.assertEqual([e["lookup_text"] for e in rows if "lookup_text" in e], [NAME] if lookup else [])
                pending = [e for e in rows if e.get("state") == "pending"]
                self.assertEqual([e["block_count"] for e in pending], [3] if lookup else [0] if english else [])
                self.assertEqual(reader.call_count, int(english and not failure))
                if reader.called:
                    reader.assert_called_once_with({"key": 1, "japanese_text": NAME})

    def test_blocked_title_does_not_delay_lookup_or_cross_open_back_and_exit(self):
        started, release = Event(), Event()
        self.addCleanup(release.set)

        def reader(identity):
            if identity["key"] == 1:
                started.set()
                release.wait(5)
            return {"state": "available", "text": f"Name {identity['key']}"}

        def exercise(active, results):
            active.handle(quest())
            self.assertTrue(started.wait(2))
            active.handle(sample())
            self.assertTrue(active.quest.blocks[0].native)
            active.handle(quest(1, "invalidated", reason="back"))
            active.handle(quest(2, surface="envelope", blocks=[LIST]))
            active.handle(sample(1))
            active.handle(quest(1, "invalidated"))
            release.set()
            self.assertEqual(results.get(timeout=2)["text"], "Name 2")
            active.handle(quest(3, key=None))
            self.assertEqual(results.get(timeout=2)["reason"], "identity-unavailable")
            active.handle(sample(3))

        rows = self.run_backend(exercise, Mock(return_value=reader))
        self.assertEqual([e["occurrence_id"] for e in rows if e["type"] == "translation-quest"], [2, 3])
        self.assertEqual([e["occurrence_id"] for e in rows if e.get("state") == "sampled"], [1, 3])
        self.assertEqual([e["reason"] for e in rows if e.get("state") == "invalidated"],
                         ["back", "replaced", "session-end"])
