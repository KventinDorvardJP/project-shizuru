import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from queue import Queue
from threading import Event

from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics


TEXT = "𠮷字\n次"


def dialogue(page_id):
    return {"type": "dialogue", "game": sen3.GAME_ID, "text": TEXT, "pageId": page_id}


def sample(page_id, x=40):
    return {
        "type": "page-runs", "pageId": page_id, "visits": 14, "error": None,
        "runs": [
            {"text": "𠮷字", "x": x, "y": 25, "height": 20, "advances": [10, 10]},
            {"text": "次", "x": x, "y": 50, "height": 20, "advances": [10]},
        ],
    }


def reports(stream):
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.startswith("{")]


class ActivePageTests(unittest.TestCase):
    def test_item_notice_pairs_generated_names_and_literals_by_position(self):
        plan = {"family": "system-notice", "form": "item-notice", "splits": [2, 2, 1]}
        capture = "𠮷字次\n𠮷字次\n日×３"
        notice = {**dialogue(1), "text": capture, "nativePlan": plan, "systemReading": "item-notice"}
        left = {"text": "𠮷字", "x": 100, "y": 500, "height": 42, "advances": [32.375, 32.375]}
        right = {"text": "次", "x": 164, "y": 500, "height": 42, "advances": [32.375]}
        runs = [left, right, {**left, "y": 546}, {**right, "y": 546},
                {**left, "y": 592, "text": "日", "advances": [32.375]},
                {**right, "x": 132, "y": 592, "text": "×３", "advances": [16.5, 32.375]}]
        result = {**sample(1), "runs": runs, "presentation": plan, "measuredAdvances": True, "dismissalBound": True}
        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        active.handle(notice)
        for bad in (
            {"presentation": {**plan, "splits": [2, 2, 2]}}, {"presentation": None}, {"dismissalBound": False},
            {"runs": runs[:-1]}, {"runs": [right, left, *runs[2:]]},
            {"runs": [left, {**right, "x": 164.75}, *runs[2:]]},
            {"runs": [left, right, left, right, *runs[4:]]},
            {"runs": [*runs[:2], {**left, "x": 110, "y": 546}, {**right, "x": 174, "y": 546}, *runs[4:]]},
            {"runs": [*runs[:-1], {**runs[-1], "advances": [16.5, 1900]}]},
        ):
            with self.subTest(bad=bad):
                active.handle({**result, **bad})
                self.assertEqual((updates[-1]["state"], updates[-1]["cells"]), ("unavailable", []))
        active.handle(result)
        mapped = updates[-1]
        self.assertEqual(mapped["lookup_text"], capture)
        self.assertEqual([c["char_index"] for c in mapped["cells"]], [0, 1, 2, 4, 5, 6, 8, 9, 10])
        self.assertEqual([(j["char_index"], j["raw_right"], j["right"]) for j in mapped["notice_boundaries"]],
                         [(1, 164.75, 164), (5, 164.75, 164), (8, 132.375, 132)])
        for split in (None, [2], [2, 2, True], [2, 2, 0], [2, 2, 3]):
            invalid = {**plan, "splits": split}
            active.handle({**notice, "pageId": active.page_id + 1, "nativePlan": invalid})
            active.handle({**result, "pageId": active.page_id, "presentation": invalid})
            self.assertEqual((updates[-1]["state"], updates[-1]["cells"]), ("unavailable", []))

    def test_quest_notice_validates_the_prepared_seam_and_retains_both_capture_indices(self):
        plan = {"family": "system-notice", "form": "quest-notice", "split": 2}
        notice = {**dialogue(1), "text": "𠮷字次", "nativePlan": plan, "systemReading": "quest-notice"}
        left = {"text": "𠮷字", "x": 100, "y": 500, "height": 40, "advances": [30.5, 33.375]}
        right = {"text": "次", "x": 163, "y": 500, "height": 40, "advances": [34]}
        result = {**sample(1), "runs": [left, right], "presentation": plan, "measuredAdvances": True,
                  "dismissalBound": True}
        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        active.handle(notice)
        for bad in (
            {"presentation": None}, {"measuredAdvances": False}, {"dismissalBound": False}, {"invisibleSpans": []},
            {"presentation": {**plan, "split": 1}}, {"segmentedRuby": True}, {"runs": [left]},
            {"runs": [right, left]}, {"runs": [left, {**right, "y": 501}]},
            {"runs": [left, {**right, "x": 163.875}]}, {"runs": [left, {**right, "x": 162}]},
            {"runs": [left, {**right, "advances": [1900]}]}, {"runs": [left, {**right, "text": "木"}]},
        ):
            with self.subTest(bad=bad):
                active.handle({**result, **bad})
                self.assertEqual((updates[-1]["state"], updates[-1]["cells"]), ("unavailable", []))
        active.handle(result)
        self.assertEqual(updates[-1]["lookup_text"], notice["text"])
        self.assertEqual(updates[-1]["notice_boundary"], {"char_index": 1, "raw_right": 163.875, "right": 163})
        self.assertEqual([(cell["char_index"], cell["left"], cell["right"]) for cell in updates[-1]["cells"]],
                         [(0, 100, 130.5), (1, 130.5, 163), (2, 163, 197)])
        active.handle({**notice, "pageId": 2})
        active.handle(result)
        self.assertEqual((updates[-1]["state"], updates[-1]["page_id"]), ("pending", 2))

    def test_native_system_projection_requires_matching_admission_and_preserves_scalar_indices(self):
        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        for page, (form, prefix) in enumerate((
            ("voiced-notice", "#T#8C#800W"), ("separator-voiced-notice", "#8C#800W"), ("trailing-color", ""),
        ), start=1):
            plan = {"family": "system-notice", "form": form}
            body = TEXT if prefix else "𠮷字"
            result = {**sample(page), "presentation": plan, "measuredAdvances": True, "dismissalBound": True}
            if not prefix:
                result["runs"].pop()
            active.handle({**dialogue(page), "text": prefix + body, "systemReading": form, "nativePlan": plan})
            active.handle({**result, "presentation": {"family": "system-color", "entry": "exact-start"}})
            self.assertEqual(updates[-1]["state"], "unavailable")
            active.handle(result)
            self.assertEqual((updates[-1]["text"], updates[-1]["lookup_text"]), (prefix + body, body))
            self.assertEqual([cell["char_index"] for cell in updates[-1]["cells"]],
                             [len(prefix) + i for i, char in enumerate(body) if char != "\n"])
            active.handle({"type": "page-invalidated", "pageId": page, "reason": "native-close"})
            active.handle(result)
            self.assertEqual(updates[-1]["state"], "invalidated")

    def test_popup_plan_cannot_be_bypassed_by_missing_or_invalid_result_metadata(self):
        form = {"family": "prefix-composition", "entry": "exact-start", "prefix": "#4S"}
        valid = {**sample(1), "presentation": form, "voiceEntry": "exact-start",
                 "dismissalBound": True, "measuredAdvances": True, "invisibleSpans": []}
        for bad in (
            {key: value for key, value in valid.items() if key not in ("presentation", "invisibleSpans")},
            {**{key: value for key, value in valid.items() if key != "invisibleSpans"},
             "presentation": {"family": "K", "entry": "exact-start", "value": "4"}},
            {**valid, "runs": sample(1, x=1910)["runs"]},
        ):
            with self.subTest(bad=bad):
                updates = []
                active = ActivePageDiagnostics(emit=updates.append)
                active.handle({**dialogue(1), "nativePlan": form, "voiceEntry": "exact-start"})
                active.handle(bad)
                self.assertEqual((updates[-1]["state"], updates[-1]["cells"]), ("unavailable", []))
                active.handle(valid)
                self.assertEqual(updates[-1]["state"], "sampled")

        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        active.handle({**dialogue(1), "nativePlan": {**form, "prefix": "#5S"}, "voiceEntry": "exact-start"})
        active.handle({key: value for key, value in valid.items() if key not in ("presentation", "invisibleSpans")})
        self.assertEqual((updates[-1]["state"], updates[-1]["cells"]), ("unavailable", []))

    def test_selected_popup_compositions_project_capture_indices(self):
        cases = [
            ("#0T", None, "#0T"), ("#T", None, "#T"),
            ("#0T#2C", None, "#0T#2C"), ("#4K#4S", None, "#4S"),
            ("#4S#T", None, "#T"), ("#2K#F", None, "#F"),
            ("#4S#0T", "exact-start", "#0T"), ("#T", "exact-start", "#T"),
            ("#T#3C", "exact-start", "#T#3C"), ("#3C#1P", "exact-start", "#3C#1P"),
            ("#4K#F", "exact-start", "#F"), ("#4S", "exact-start", ""),
        ]
        for prefix, voice, retained in cases:
            with self.subTest(prefix=prefix, voice=voice):
                updates = []
                active = ActivePageDiagnostics(emit=updates.append)
                form = {"family": "prefix-composition", "entry": "exact-start", "prefix": prefix}
                active.handle({**dialogue(1), "text": retained + TEXT, "nativePlan": form, "voiceEntry": voice})
                result = {**sample(1), "presentation": form, "voiceEntry": voice,
                          "dismissalBound": True, "measuredAdvances": True,
                          "invisibleSpans": [[0, len(retained)]] if retained else []}
                active.handle(result)
                position = updates[-1]
                self.assertEqual((position["state"], position["text"], position["lookup_text"]),
                                 ("sampled", retained + TEXT, TEXT))
                self.assertEqual([c["char_index"] for c in position["cells"]],
                                 [len(retained) + i for i in (0, 1, 3)])
                self.assertEqual(position.get("lookup_indices"),
                                 list(range(len(retained), len(retained) + len(TEXT))) if retained else None)
                active.handle({"type": "page-invalidated", "pageId": 1, "reason": "native-close"})
                active.handle(result)
                self.assertEqual(updates[-1]["state"], "invalidated")

    def test_measured_prefix_runs_publish_native_capture_indices_and_retire_on_replacement(self):
        cases = [
            ({"family": "K", "entry": "exact-start", "value": value}, voiced)
            for value, voiced in (("4", False), ("", False), ("", True), ("1", False), ("2", False))
        ] + [
            ({"family": "E/M/B", "entry": "separator", "expression": "#E_0", "motion": "0"}, True),
            ({"family": "E/M/B", "entry": "separator", "expression": "#E[5]", "motion": "4"}, False),
        ]
        for presentation, voiced in cases:
            with self.subTest(presentation=presentation, voiced=voiced):
                updates = []
                active = ActivePageDiagnostics(emit=updates.append)
                result = {**sample(1), "presentation": presentation,
                          "dismissalBound": True, "measuredAdvances": True}
                if voiced:
                    result["voiceEntry"] = presentation["entry"]
                result["runs"][0]["advances"] = [31, 34]
                active.handle(dialogue(1))
                active.handle(result)
                position = updates[-1]
                self.assertEqual(position["position_source"], "native-qualified")
                self.assertEqual(position["presentation"], result["presentation"])
                self.assertEqual(position.get("voice_entry"), result.get("voiceEntry"))
                self.assertEqual(position["text"], TEXT)
                self.assertNotIn("lookup_text", position)
                self.assertNotIn("lookup_indices", position)
                self.assertEqual([cell["char_index"] for cell in position["cells"]], [0, 1, 3])
                self.assertEqual([cell["left"] for cell in position["cells"]], [40, 71, 40])
                active.handle(dialogue(2))
                active.handle(result)
                self.assertEqual([(event["page_id"], event["state"]) for event in updates],
                                 [(1, "pending"), (1, "sampled"), (1, "invalidated"), (2, "pending")])

    def test_confirmed_shadow_projection_keeps_capture_and_qualified_revisions_independent(self):
        updates = []
        active = ActivePageDiagnostics(emit=updates.append, shadow=True)
        original = "#5S𠮷字"
        active.handle({**dialogue(1), "text": original})
        active.handle({"type": "page-runs", "pageId": 1, "error": "unsupported source"})
        result = {"type": "page-shadow", "pageId": 1, "outcome": "sampled",
                  "invisible": [[0, 3]], "cells": [{"char_index": 3}, {"char_index": 4}]}
        active.handle(result)
        active.handle(result)
        active.clear("native-close")
        self.assertEqual([row["type"] for row in updates], [
            "active-page", "active-page", "position-shadow", "active-page",
        ])
        shadow = updates[2]
        self.assertEqual((shadow["lookup_text"], shadow["lookup_indices"]), ("𠮷字", [3, 4]))
        self.assertEqual(updates[1]["position_revision"], 1)
        self.assertEqual(updates[1]["position_source"], "native-qualified")
        self.assertEqual(updates[3]["text"], original)
        active.handle(dialogue(2))
        active.handle(result)
        active.clear()
        self.assertEqual(updates[-2]["outcome"], "interrupted")
        self.assertEqual(updates[-2]["page_id"], 2)

    def test_composition_projection_requires_verified_admission_and_exact_body(self):
        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        form = {"family": "prefix-composition", "entry": "separator", "prefix": "#E_8#M_2#B[7]#H[2]"}
        capture = "#B[7]#H[2]" + TEXT
        valid = {**sample(1), "presentation": form, "voiceEntry": "separator",
                 "dismissalBound": True, "measuredAdvances": True, "invisibleSpans": [[0, 10]]}
        active.handle({**dialogue(1), "text": capture})
        active.handle(valid)
        self.assertEqual(updates[-1]["state"], "unavailable")
        active.handle({**dialogue(2), "text": capture, "nativePlan": form, "voiceEntry": "separator"})
        self.assertEqual(updates[-1]["native_admission"], "prefix-composition")
        valid["pageId"] = 2
        for bad in ({"invisibleSpans": [[False, 10]]}, {"invisibleSpans": [[0, 10.0]]},
                    {"invisibleSpans": [[0, 9]]}, {"invisibleSpans": [[0, 5], [5, 10]]},
                    {"invisibleSpans": None}, {"voiceEntry": "exact-start"},
                    {"presentation": {**form, "prefix": "#E_0#M_2#B[7]#H[2]"}},
                    {"presentation": {**form, "entry": "exact-start"}},
                    {"measuredAdvances": False}, {"dismissalBound": False}, {"segmentedRuby": True},
                    {"runs": valid["runs"][::-1]}, {"runs": [{**valid["runs"][0], "text": "別"}, valid["runs"][1]]}):
            with self.subTest(bad=bad):
                active.handle({**valid, **bad})
                self.assertEqual((updates[-1]["state"], updates[-1]["cells"]), ("unavailable", []))
                self.assertNotIn("lookup_text", updates[-1])
        active.handle(valid)
        result = updates[-1]
        self.assertEqual((result["text"], result["lookup_text"]), (capture, TEXT))
        self.assertEqual(result["lookup_indices"], [10, 11, 12, 13])
        self.assertEqual([cell["char_index"] for cell in result["cells"]], [10, 11, 13])

        identity = {"family": "prefix-composition", "entry": "exact-start", "prefix": "#E_2#M_2#B_0"}
        active.handle({**dialogue(3), "nativePlan": identity, "voiceEntry": "exact-start"})
        active.handle({**valid, "pageId": 3, "presentation": identity, "voiceEntry": "exact-start", "invisibleSpans": []})
        self.assertEqual(updates[-1]["lookup_text"], TEXT)
        self.assertNotIn("lookup_indices", updates[-1])
        self.assertEqual([cell["char_index"] for cell in updates[-1]["cells"]], [0, 1, 3])

    def test_trailing_empty_line_preserves_text_and_requires_a_complete_bound_measured_run(self):
        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        original = "𠮷字\n"
        active.handle({**dialogue(1), "text": original})
        run = {**sample(1)["runs"][0], "advances": [33.25, 32.375]}
        valid = {**sample(1), "runs": [run], "trailingEmptyLine": True,
                 "measuredAdvances": True, "dismissalBound": True}
        for bad in ({"dismissalBound": False}, {"measuredAdvances": False}, {"segmentedRuby": True},
                    {"trailingEmptyLine": False}, {"runs": []}, {"runs": [run, run]},
                    {"runs": [{**run, "advances": [33.25]}]},
                    {"runs": [{**run, "advances": [33.25, float("inf")]}]}):
            active.handle({**valid, **bad})
            self.assertEqual(updates[-1]["state"], "unavailable")
            self.assertEqual(updates[-1]["cells"], [])
        active.handle(valid)
        self.assertEqual(updates[-1]["state"], "sampled")
        self.assertEqual(updates[-1]["text"], original)
        self.assertEqual([cell["char_index"] for cell in updates[-1]["cells"]], [0, 1])
        self.assertEqual([cell["left"] for cell in updates[-1]["cells"]], [40, 73.25])
        active.handle({"type": "page-invalidated", "pageId": 1, "reason": "native-close"})
        active.handle(valid)
        self.assertEqual(updates[-1]["state"], "invalidated")
        self.assertEqual(updates[-1]["cells"], [])

    def test_measured_metrics_require_binding_and_discard_results_after_close(self):
        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        measured = sample(1)
        measured["runs"][0]["advances"] = [33.25, 32.375]
        active.handle(dialogue(1))
        active.handle({**measured, "measuredAdvances": True, "dismissalBound": False})
        self.assertEqual(updates[-1]["state"], "unavailable")
        active.handle({**measured, "measuredAdvances": True, "dismissalBound": True})
        self.assertEqual(updates[-1]["native_lines"][0]["advances"], [33.25, 32.375])
        self.assertEqual([cell["left"] for cell in updates[-1]["cells"]], [40, 73.25, 40])
        active.handle({"type": "page-invalidated", "pageId": 1, "reason": "native-close"})
        active.handle({**measured, "measuredAdvances": True, "dismissalBound": True})
        self.assertEqual(updates[-1]["state"], "invalidated")
        self.assertNotIn("native_lines", updates[-1])

    def test_unicode_alignment_and_stale_results_for_identical_text(self):
        active = ActivePageDiagnostics()
        with redirect_stderr(io.StringIO()) as err:
            active.handle(dialogue(1))
            active.handle(sample(1))
            active.handle(dialogue(2))
            active.handle(sample(1, x=99))
            active.handle({"type": "page-invalidated", "pageId": 1})
            active.handle(sample(2, x=80))
            active.clear()
            active.handle(sample(2))
        updates = reports(err)
        self.assertEqual([(row["page_id"], row["state"]) for row in updates], [
            (1, "pending"), (1, "sampled"), (1, "invalidated"),
            (2, "pending"), (2, "sampled"), (2, "invalidated"),
        ])
        self.assertTrue(all(row["text"] == TEXT and row["visibility"] == "unverified" for row in updates))
        self.assertEqual({row["session_id"] for row in updates}, {active.session_id})
        self.assertNotEqual(active.session_id, ActivePageDiagnostics().session_id)
        for index, x in [(1, 40), (4, 80)]:
            cells = updates[index]["cells"]
            self.assertEqual([cell["char_index"] for cell in cells], [0, 1, 3])
            self.assertEqual([cell["left"] for cell in cells], [x, x + 10, x])
        self.assertEqual(updates[2]["cells"], [])
        self.assertEqual(updates[5]["cells"], [])

    def test_presentation_measurement_reports_family_and_entry_with_bound_body_cells(self):
        updates = []
        active = ActivePageDiagnostics(emit=updates.append)
        form = {"family": "K", "entry": "exact-start"}
        result = {**sample(1), "presentation": form, "measuredAdvances": True}
        result["runs"][0]["advances"] = [11, 10]
        active.handle(dialogue(1))
        active.handle({**result, "dismissalBound": False})
        self.assertEqual(updates[-1]["state"], "unavailable")
        self.assertEqual(updates[-1]["cells"], [])
        active.handle({**result, "dismissalBound": True})
        self.assertEqual(updates[-1]["presentation"], form)
        self.assertEqual(updates[-1]["native_lines"][0]["advances"], [11, 10])
        self.assertEqual([cell["char_index"] for cell in updates[-1]["cells"]], [0, 1, 3])
        active.handle({"type": "page-invalidated", "pageId": 1, "reason": "native-reset"})
        active.handle({**result, "dismissalBound": True})
        self.assertEqual(updates[-1]["reason"], "native-reset")
        self.assertNotIn("presentation", updates[-1])

    def test_bad_geometry_cannot_interrupt_existing_stdout_capture(self):
        events = Queue()
        for payload in (
            {"type": "ready"}, dialogue(1), {**sample(1), "runs": sample(1)["runs"][:1]},
            dialogue(2), {"type": "page-invalidated", "pageId": 2, "reason": "native-close"}, sample(2),
        ):
            events.put(("message", {"type": "send", "payload": payload}))
        events.put(("detached", ("process-terminated", None)))
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            capture.receive(events, sen3.GAME_ID, ActivePageDiagnostics(), Event())
        self.assertEqual(out.getvalue(), f"{TEXT}\n\n{TEXT}\n\n")
        updates = reports(err)
        self.assertEqual([row["state"] for row in updates], [
            "pending", "unavailable", "invalidated", "pending", "invalidated",
        ])
        self.assertEqual(updates[-1]["reason"], "native-close")
        self.assertEqual(updates[-1]["page_id"], 2)
        self.assertTrue(all(row["cells"] == [] for row in updates))

    def test_detach_invalidates_cells_and_discards_queued_geometry(self):
        active = ActivePageDiagnostics()
        detached = Event()
        events = Queue()
        for payload in ({"type": "ready"}, sample(1, x=99)):
            events.put(("message", {"type": "send", "payload": payload}))
        events.put(("detached", ("process-terminated", None)))
        with redirect_stderr(io.StringIO()) as err:
            active.handle(dialogue(1))
            active.handle(sample(1))
            detached.set()
            capture.receive(events, sen3.GAME_ID, active, detached)
        self.assertEqual([row["state"] for row in reports(err)], ["pending", "sampled", "invalidated"])
        self.assertIsNone(active.page_id)
