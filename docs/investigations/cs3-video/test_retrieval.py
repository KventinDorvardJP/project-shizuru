"""Synthetic retrieval checks and an opt-in, aggregate-only installed self-query."""

from collections import Counter
import os
from statistics import median
from time import perf_counter
import unittest
from unittest.mock import patch

from retrieval import Page, Search, local, project, tokens


def fixture(*texts, guards=()):
    search = Search.__new__(Search)
    pages = [Page(str(i), project(text), None, text) for i, text in enumerate(texts)]
    search._build(pages + list(guards))
    return search


class RetrievalTests(unittest.TestCase):
    def test_body_projection_and_noise(self):
        search = fixture("#E_2#M_A#B_0本日#2Rほんじつ#の予定は\nＡ組と散歩すること。")
        page, = search.pages
        self.assertEqual(page.text, "本日の予定は\nＡ組と散歩すること。")
        self.assertEqual(search.match(["本 日 の予定は", "A組と散歩すろこと。"]), page)
        self.assertIn(page, search.candidates(["予定は", "Ａ組と散歩"]))

    def test_reveal_and_row_boundaries(self):
        text = "今日は天気が良いので\n庭の向こうまで歩きます。"
        search = fixture(text)
        self.assertEqual(search.match(text.split("\n")), search.pages[0])
        for end in range(len(text)):
            self.assertIsNone(search.match(text[:end].split("\n")))
        self.assertIsNone(search.match(["今日は犬気が良いので", "庭の向こうまで歩きます"]))
        self.assertIsNone(search.match([text.replace("\n", "")]))
        self.assertIsNone(search.match(text.split("\n")[::-1]))

    def test_duplicates_short_and_competing_fragments(self):
        text = "窓を閉めてください。"
        for other in (text, "窓を開めてください。", "もう一度\n" + text, text + "\n次です。"):
            self.assertIsNone(fixture(text, other).match([text]))
        self.assertIsNone(fixture(text, guards=[text]).match([text]))
        self.assertIsNone(fixture("明日です。").match(["明日です。"]))
        self.assertIsNone(fixture("…………。").match(["…………。"]))

    def test_two_boxes_and_english_source(self):
        def record(*lines):
            parts = [s.encode() + b"\x02" for s in lines]
            spans = [(0, len(parts[0])), (len(parts[0]) + 1, len(b"\x03".join(parts)))]
            return b"\x22\x01\x00" + b"\x03".join(parts) + b"\0", spans

        jp, js = record("明日は駅前で会います。", "川を渡って帰りました。")
        en, es = record("See you.", "Home again.")
        pc = 64
        left, right = bytes(pc) + jp, bytes(pc) + en
        mappings = [[*j, *e, "equal-count"] for j, e in zip(js, es)]
        commands = {str(pc): [len(jp), pc, len(en), "whole-function", mappings]}
        data = [len(left), local.sha256(left).hexdigest(), len(right), local.sha256(right).hexdigest(), commands]
        # Keep the real span parser, JP reconstruction and reader lookup.
        with (
            patch.object(local, "load_index", return_value={"talk/dat/test.dat": data}),
            patch.object(local, "image_stamp"),
            patch.object(local, "read_snapshot", return_value=(left, None)),
            patch.object(local.OfficialEnglishReader, "_verified_pair", return_value=(left, right)),
        ):
            search = Search(".", "synthetic")
            a, b = search.pages
            self.assertNotEqual(a.key, b.key)
            self.assertIsNone(search.match([a.text, b.text]))
            self.assertEqual(search.match([b.text]), b)
            result = search.english(b)
            self.assertEqual((result.text, result.method), ("Home again.", "inferred"))
            self.assertEqual((result.source.page_start, result.source.page_end), es[1])
            mappings.pop()
            self.assertIsNone(search.english(b))
            self.assertEqual(search.english(a).text, "See you.")
            data[1] = "0" * 64
            with self.assertRaisesRegex(local.Unavailable, "fingerprint"):
                Search(".", "synthetic")


@unittest.skipUnless(os.getenv("CS3_VIDEO_GAME"), "opt in with the qualified installation")
class InstalledChecks(unittest.TestCase):
    def test_installed(self):
        start = perf_counter()
        search = Search(os.environ["CS3_VIDEO_GAME"], ".local/i42/reading.json.gz")
        print("build_s", round(perf_counter() - start, 3), "pages", len(search.pages), search.counts)
        self.assertEqual(len({p.key for p in search.pages}), len(search.pages))
        # Two known #20 cases. Check the previously reviewed omission span and
        # both source pages of a two-JP-to-one-EN command.
        selected = []
        for page in search.pages:
            src = page.source
            if src.filename.endswith("/tk_common.dat") and src.pc == 0x39A4C and not src.page_start:
                self.assertTrue(search.match(page.text.split("\n")) is page)
                en = search.english(page)
                self.assertEqual((en.method, en.source.pc, en.source.page_start, en.source.page_end),
                                 ("inferred", 199490, 0, 9))
                selected.append("omission")
            if src.filename.endswith("/tk_wayne.dat") and src.pc == 0x37D0:
                self.assertTrue(search.match(page.text.split("\n")) is page)
                self.assertTrue(search.english(page) is None)
                selected.append("split")
        self.assertCountEqual(selected, ["omission", "split", "split"])

        totals = Counter()
        timings = []
        for page in search.pages[::37]:
            text = page.text
            rows = text.split("\n")
            start = perf_counter()
            hit = search.match(rows)
            timings.append((perf_counter() - start) * 1000)
            totals["queries"] += 1
            totals["short"] += len(tokens(text)) < 6
            totals["exact"] += hit is page
            totals["wrong"] += hit is not None and hit is not page
            if hit:
                result = search.english(hit)
                totals[result.method if result else "unavailable"] += 1
            for cut in (1, 2, 3):
                totals["partial_hits"] += search.match(text[:-cut].split("\n")) is not None
            if len(rows) > 1:
                totals["multiline"] += 1
                totals["dropped_line_hits"] += search.match(rows[:-1]) is not None
            mid = len(text) // 2
            if text[mid].isalnum():
                changed = text[:mid] + ("仮" if text[mid] != "仮" else "別") + text[mid + 1:]
                noisy = search.match(changed.split("\n"))
                totals["substitutions"] += 1
                totals["recovered"] += noisy is page
                totals["wrong_noisy"] += noisy is not None and noisy is not page
        print(totals)
        print("exact match ms, median / nearest-rank p95", median(timings),
              sorted(timings)[-1 - len(timings) // 20])
        for key in ("wrong", "partial_hits", "dropped_line_hits", "wrong_noisy"):
            self.assertEqual(totals[key], 0, key)
