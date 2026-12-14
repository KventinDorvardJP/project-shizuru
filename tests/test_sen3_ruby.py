import unittest
from math import inf, nextafter, trunc
from queue import Queue
from threading import Event

from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics
from shizuru.engines.phyre.sen3.sen3_positioning import ViewportTransform, map_ruby_page


def ruby_runs(advances, continuation_count, final_count):
    before = "𠮷" * len(advances)
    after = "次" * continuation_count
    final = "末" * final_count
    origin = 960

    def run(role, text, x, y, height, widths, **detail):
        return {"role": role, "text": text, "x": x, "y": y, "height": height,
                "advances": widths, **detail}

    return before + after + "\n" + final, [
        run("body-before-ruby", before, origin, 85, 42, advances, charIndex=0),
        run("ruby", "注釈", 1000, 70, 21, [16.1875] * 2),
        run("body-after-ruby", after, origin + trunc(sum(advances)), 85, 42,
            [32.375] * len(after), charIndex=len(before)),
        run("body-final", final, origin, 131, 42, [32.375] * len(final),
            charIndex=len(before) + len(after) + 1),
    ]


class RubyGeometryTests(unittest.TestCase):
    def test_measured_joins_clip_only_one_cell_and_keep_half_open_hit_testing(self):
        for advances, after, final, overlap in (
            ([32.375] * 6, 5, 9, 0.25),
            ([33.25] + [32.375] * 6, 2, 12, 0.50),
            ([32.0] * 6, 5, 9, 0),
        ):
            with self.subTest(overlap=overlap):
                page, runs = ruby_runs(advances, after, final)
                cells, correction = map_ruby_page(page, runs)
                skip = len(advances) + after
                seam = runs[2]["x"]
                self.assertEqual(len(cells), skip + final)
                self.assertEqual([c.char_index for c in cells],
                                 [i for i in range(len(page)) if i != skip])
                self.assertEqual(correction, {"char_index": len(advances) - 1,
                                             "raw_right": seam + overlap, "right": seam})
                self.assertEqual(cells[len(advances) - 1].right, cells[len(advances)].left)
                self.assertEqual(cells[len(advances)].right, seam + 32.375)
                self.assertEqual(runs[0]["advances"], advances)
                for size, origin in (((1920, 1080), (0, 0)), ((1280, 720), (9, 38))):
                    view = ViewportTransform(size, origin, True)
                    x, y = view.to_desktop(seam, 100)
                    self.assertEqual([view.hit_test(cells, point, y)
                                      for point in (nextafter(x, -inf), x, nextafter(x, inf))],
                                     [len(advances) - 1, len(advances), len(advances)])
                    self.assertIsNone(view.hit_test(cells, *view.to_desktop(961, 129)))
                    self.assertIsNone(view.hit_test(cells, *view.to_desktop(1001, 72)))

    def test_invalid_joins_and_runs_are_rejected(self):
        for advances, after, final in (([32.375] * 6, 5, 9), ([33.25] + [32.375] * 6, 2, 12)):
            page, runs = ruby_runs(advances, after, final)
            left, annotation, right, last = runs
            for invalid in (
                [left, right, last], [annotation, left, right, last],
                [left, annotation, right, last, last],
                [left, annotation, {**right, "charIndex": 0}, last],
                [left, annotation, {**right, "x": right["x"] + 0.125}, last],
                [left, annotation, {**right, "x": right["x"] - 0.125}, last],
                [left, annotation, {**right, "y": right["y"] + 1}, last],
                [left, annotation, {**right, "height": 41}, last],
                [left, annotation, right, {**last, "y": 126}],
                [left, {**annotation, "advances": [inf, 16]}, right, last],
                [left, annotation, {**right, "advances": [32.375]}, last],
            ):
                with self.subTest(runs=invalid), self.assertRaises(ValueError):
                    map_ruby_page(page, invalid)
        page, runs = ruby_runs([1.125, 0.125], 1, 1)
        with self.assertRaisesRegex(ValueError, "native integer accumulation"):
            map_ruby_page(page, runs)

    def test_structured_ruby_geometry_requires_current_dismissal_binding(self):
        page, runs = ruby_runs([32.375] * 6, 5, 9)
        events = []
        diagnostics = ActivePageDiagnostics(emit=events.append)

        def begin(page_id):
            diagnostics.handle({"type": "dialogue", "game": sen3.GAME_ID, "text": page, "pageId": page_id})

        def report(page_id, bound):
            diagnostics.handle({"type": "page-runs", "pageId": page_id, "segmentedRuby": True,
                                "dismissalBound": bound, "runs": runs, "visits": 384})

        begin(1)
        report(1, False)
        self.assertEqual(events[-1]["state"], "unavailable")
        begin(2)
        report(1, True)
        self.assertEqual(events[-1]["state"], "pending")
        self.assertEqual(events[-1]["page_id"], 2)
        report(2, True)
        self.assertEqual(len(events[-1]["cells"]), 20)
        self.assertEqual(events[-1]["native_lines"][1]["role"], "ruby")
        self.assertEqual(events[-1]["ruby_boundary"]["char_index"], 5)
        diagnostics.clear("native-close")
        report(2, True)
        self.assertEqual(events[-1]["state"], "invalidated")
        begin(3)
        report(3, True)
        stale = {"type": "page-runs", "pageId": 3, "segmentedRuby": True,
                 "dismissalBound": True, "runs": runs}
        queued = Queue()
        queued.put(("message", {"type": "send", "payload": {"type": "ready"}}))
        queued.put(("message", {"type": "send", "payload": stale}))
        queued.put(("detached", ("process-terminated", None)))
        detached = Event()
        detached.set()
        capture.receive(queued, sen3.GAME_ID, diagnostics, detached)
        self.assertEqual([event["state"] for event in events if event["page_id"] == 3],
                         ["pending", "sampled", "invalidated"])
