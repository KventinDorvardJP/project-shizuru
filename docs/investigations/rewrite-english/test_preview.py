"""#51 experimental preview. Synthetic scenes and mock presenter pipes only."""

from contextlib import redirect_stderr
from dataclasses import replace
import io
import json
from queue import Queue
import struct
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from offline import Pair, Resolution
from offline_format import Record
import preview
from replay import occurrence
from shizuru.engines.siglus.rewrite import diagnostics
from test_live import example
from test_offline import entry, scene, text, wait


def fixture(*, helper=False, voice=False, exact=False, speaker="name"):
    data, key = example()
    prefix = [entry(6, "left"), wait(6)]
    if helper:
        prefix.append(entry(7, "global.farcall"))
    if voice:
        prefix.extend([entry(8, "global.koe", voice_args=(13, 20)), entry(8, "CD_NAME", speaker=2)])
    suffix = [wait(8), entry(9, "right")]
    jp_record = Record(0, 9, 1, 0, 8, 0, 3)
    jp = scene([*prefix, replace(text(8, 9), records=(jp_record,)), *suffix],
               data=data, strings=["other", "abc", "name"])
    en = scene([*prefix, text(8, 200, slot=1), *suffix],
               code=jp.code if exact else b"changed", strings=["  x!", "adjacent", speaker])
    left = SimpleNamespace(names=("a",), prefix_sha256=key["prefixSha256"],
                           scene=lambda slot: jp, decoded=lambda slot: jp.data)
    right = SimpleNamespace(slots={"a": 1}, scene=lambda slot: en)
    with patch("offline.Package", side_effect=[left, right]):
        pair = Pair(None, None)
    page = diagnostics.Page(1, 0, "abc", ((0, 0, 1, 1), (1, 0, 1, 1), (0, 1, 1, 1)))
    return pair, page, key


class LookupTest(unittest.TestCase):
    def test_labels_and_literal_preservation_without_enabling_strict_retrieval(self):
        for options, label in [
            ({"exact": True}, "EXACT STRUCTURE"),
            ({"voice": True}, "UNIQUE VOICE"),
            ({}, "INFERRED"),
            ({"voice": True, "helper": True}, "RECORD ONLY — PAGE UNVERIFIED"),
        ]:
            with self.subTest(label=label):
                pair, page, key = fixture(**options)
                source = occurrence(dict(key, rows=2))
                before = pair.resolve(source)
                result = preview.Lookup(pair)(page, key)
                self.assertEqual((result.label, result.text, result.english.pc), (label, "  x!", 200))
                self.assertNotIn("  x!", repr(result))
                self.assertEqual(pair.resolve(source), before)
                if options.get("helper"):
                    self.assertIsNone(pair.resolve(source).english_text)

    def test_mismatches_and_other_abstentions_never_read_a_candidate(self):
        pair, page, key = fixture(helper=True, voice=True)
        lookup = preview.Lookup(pair)
        for change in ({"pc": 10}, {"page": 2}, {"reason": "caller"}, {"prefixSha256": "f" * 64}):
            self.assertEqual(lookup(page, dict(key, **change)).label, "UNAVAILABLE")
        for changed in (replace(page, text="abd"), replace(page, cells=page.cells[:2])):
            self.assertEqual(lookup(changed, key).label, "UNAVAILABLE")
        conflict, _, _ = fixture(helper=True, voice=True, speaker="different")
        self.assertEqual(preview.Lookup(conflict)(page, key).label, "UNAVAILABLE")
        result = pair.resolve(occurrence(dict(key, rows=2)))
        for altered in (Resolution(None, "other reason", result.english),
                        replace(result, english=replace(result.english, string_id=1)),
                        replace(result, english=replace(result.english, scene=0))):
            with patch.object(pair, "resolve", return_value=altered):
                self.assertEqual(lookup(page, key).label, "UNAVAILABLE")


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stderr(io.StringIO()))
        self.clock = self.enterContext(patch.object(diagnostics, "time_ns", return_value=1_000_000_000))
        self.commands = Queue()
        self.eof = Event()
        self.stop = Event()
        self.view = dict(epoch=1, revision=1, pid=12, hwnd="345", State="windowed", Width=1280, Height=720)

        def snapshots():
            yield json.dumps(self.view)
            self.eof.wait(5)

        child = self.enterContext(patch("preview.subprocess.Popen")).return_value
        child.__enter__.return_value = child
        child.stdout = snapshots()
        child.stdin = MagicMock()
        child.stdin.__exit__.side_effect = lambda *_: self.eof.set()
        child.stdin.write.side_effect = lambda data: self.commands.put(struct.unpack("<4i", data)) if len(data) == 16 else None
        self.bitmap = self.enterContext(patch("preview.bitmap", return_value=bytes(1280 * 720 * 4)))
        self.pair, _, self.key = fixture(helper=True, voice=True)

    def open_host(self):
        self.host = self.enterContext(preview.overlay(12, self.pair, self.stop))
        self.assertEqual(self.commands.get(timeout=2), (1, 12, 1, 0))
        with self.host.changed:
            self.assertTrue(self.host.changed.wait_for(lambda: self.host.view is not None, timeout=1))
        self.clock.return_value = 1_100_000_000

    def send(self, kind, page, **extra):
        self.host.handle(dict(game="rewrite", type=kind, page=page,
                              at=self.clock.return_value // 1_000_000, **extra))

    def start(self, number):
        self.send("rewrite-start", number, identity=dict(self.key, page=number))
        self.send("dialogue", number, text="abc")
        self.renew(number)

    def renew(self, number):
        cells = [dict(index=i, x=i * 10, y=550, width=10, height=10) for i in range(3)]
        self.send("rewrite-map", number, hwnd=345, width=1280, height=720, cells=cells)

    def test_renew_once_then_expire_without_events_and_detach(self):
        self.open_host()
        self.start(1)
        self.assertEqual(self.commands.get(timeout=2), (2, 1, 1280, 720))
        self.clock.return_value += 80_000_000
        self.renew(1)
        self.assertEqual(self.commands.get(timeout=2), (0, 0, 0, 0))
        self.assertIn("expired", self.log.getvalue())
        self.assertIn("p1 JP 0/9 EN 1/200 RECORD ONLY", self.log.getvalue())
        self.assertNotIn("  x!", self.log.getvalue())
        self.assertNotIn("abc", self.log.getvalue())
        self.bitmap.assert_called_once()
        self.host.clear()
        self.assertTrue(self.stop.is_set())
        self.assertTrue(self.eof.wait(2))

    def test_clear_before_slow_lookup_and_skip_superseded_requests(self):
        self.open_host()
        self.start(1)
        self.assertEqual(self.commands.get(timeout=2)[0], 2)
        started, release = Event(), Event()
        lookup = self.host.lookup

        def delayed(page, key):
            started.set()
            release.wait(2)
            return lookup(page, key)

        self.host.lookup = Mock(side_effect=delayed)
        self.start(2)
        self.assertTrue(started.wait(1))
        self.assertEqual(self.commands.get(timeout=1)[0], 0)
        self.start(3)
        self.start(4)
        release.set()
        self.assertEqual(self.commands.get(timeout=2)[0], 2)
        self.assertEqual([c.args[0].number for c in self.host.lookup.call_args_list], [2, 4])
        self.assertEqual([c.args[2] for c in self.bitmap.call_args_list], [1, 4])
        self.host.viewport(dict(self.view, epoch=2, State="background"))
        self.assertEqual(self.commands.get(timeout=2)[0], 0)
        self.renew(4)
        self.assertIsNone(self.host.page)

    def test_hide_during_bitmap_and_presenter_failure(self):
        self.open_host()
        hidden = Event()

        def hide(*args):
            self.send("rewrite-clear", 1)
            hidden.set()
            return self.bitmap.return_value

        self.bitmap.side_effect = hide
        self.start(1)
        self.assertTrue(hidden.wait(2))
        self.host.clear("presenter unavailable")
        self.assertTrue(self.stop.is_set())
        self.assertTrue(self.eof.wait(2))
        self.assertTrue(self.commands.empty())
        self.assertEqual(self.host.failure, "presenter unavailable")
