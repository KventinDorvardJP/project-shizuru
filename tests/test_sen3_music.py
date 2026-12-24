"""Synthetic Sen3 streams and read-only sampling of this Python process."""

import ctypes
from dataclasses import replace
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import time_ns
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from shizuru.engines.phyre.sen3 import sen3, sen3_music as music
from shizuru.engines.phyre.sen3.sen3_music_lookup import file_stamp, source_path
from shizuru.music import MusicContext


def bgm(position, handle=7):
    return [("ed0001", handle, position)]


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.observe = music.Streams().observe

    def qualify(self):
        self.assertIsNone(self.observe(bgm(500), 0))
        self.assertIsNone(self.observe(bgm(510), 1))
        self.assertEqual(self.observe(bgm(520), 2), ("ed0001", 4.5))

    def test_open_preload_or_forward_after_preload_expiry_is_not_a_stream(self):
        for now, offset in [(0, 0), (0.25, 100), (1, 100), (2, 100), (3, 200)]:
            self.assertIsNone(self.observe(bgm(offset), now))
        self.assertEqual(self.observe(bgm(300), 4), ("ed0001", 6.5))

    def test_loop_neither_establishes_nor_renews_but_forward_progress_can_continue(self):
        for now, offset in enumerate((100, 200, 20, 100)):
            self.assertIsNone(self.observe(bgm(offset), now))
        self.assertEqual(self.observe(bgm(200), 4), ("ed0001", 6.5))
        self.assertEqual(self.observe(bgm(20), 5), ("ed0001", 6.5))
        self.assertEqual(self.observe(bgm(20), 5.75), ("ed0001", 6.5))
        self.assertEqual(self.observe(bgm(100), 6), ("ed0001", 8.5))
        self.assertIsNone(self.observe(bgm(100), 8.5))

    def test_two_movie_cursors_do_not_combine_or_keep_a_lost_reader_alive(self):
        def movie(a, b):
            return [("ed83_op", 3, a), ("ed83_op", 4, b)]

        self.assertIsNone(self.observe(movie(1000, 20), 0))
        self.assertIsNone(self.observe(movie(1000, 40), 0.25))
        self.assertIsNone(self.observe(movie(1500, 40), 0.5))
        self.assertEqual(self.observe(movie(1500, 60), 0.75), ("ed83_op", 3.25))
        self.assertIsNone(self.observe([("ed83_op", 3, 1500)], 1))

    def test_pause_or_sampling_gap_needs_new_advances(self):
        self.qualify()
        self.assertEqual(self.observe(bgm(520), 4.25), ("ed0001", 4.5))
        self.assertIsNone(self.observe(bgm(520), 4.5))
        self.assertIsNone(self.observe(bgm(540), 8.75))
        self.assertIsNone(self.observe(bgm(550), 9.75))
        self.assertEqual(self.observe(bgm(560), 10.75), ("ed0001", 13.25))

    def test_missing_incomplete_or_ambiguous_samples_discard_history(self):
        for rows in ([], None, bgm(None), bgm(-1), bgm(530) + bgm(520),
                     bgm(530) + [("ed0002", 2, 0)], bgm(530) + [("ed83_op", 2, 30)]):
            with self.subTest(rows=rows):
                self.qualify()
                self.assertIsNone(self.observe(rows, 3))
                self.assertIsNone(self.observe(bgm(540), 4))
                self.assertIsNone(self.observe(bgm(550), 5))

    def test_same_source_reopened_or_handle_reused_for_a_different_source(self):
        self.qualify()
        self.assertIsNone(self.observe(bgm(530, handle=8), 2.25))
        self.assertIsNone(self.observe(bgm(540, handle=8), 3.25))
        self.assertIsNone(self.observe([("ed0002", 8, 550)], 3.5))
        self.assertIsNone(self.observe([("ed0002", 8, 560)], 4.5))
        self.assertEqual(self.observe([("ed0002", 8, 570)], 5.5), ("ed0002", 8.0))


class ProviderTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name).resolve()
        self.image = self.game / "bin/x64" / sen3.IMAGE_NAME
        self.context = MusicContext("sen3", sen3.IMAGE_SHA256, 42, self.image, "session", 123)
        self.lookup = {}
        for source in ("ed0001", "ed0001b", "ed83_op", "ed83_pre", "ed8606", "ed8311", "ed8468"):
            path = source_path(self.image, source)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic")
            track = {"ed83_op": "sen3:1.02", "ed83_pre": "sen3:1.01"}.get(source, source)
            self.lookup[source] = SimpleNamespace(track=track, variant=source, stamp=file_stamp(path),
                                                  title=None if source == "ed8606" else "題名")
        self.identify = music._identifier(self.image, self.lookup)

    def test_exact_reviewed_install_paths_and_stamp(self):
        for source, entry in self.lookup.items():
            path = source_path(self.image, source)
            self.assertEqual(self.identify(path), (source, entry.stamp[:2]))
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.identify(path)
        for name in ("data/voice/opus/ed0001.opus", "other/data/bgm/opus/ed0001.opus"):
            self.assertIsNone(self.identify(self.game / name))

    def test_unsupported_movie_or_unreviewed_bgm_invalidates_the_scan(self):
        for name in ("data/movie/webm/other.webm", "data/movie/other.mp4",
                     "wrong/ed83_op.webm", "wrong/ed83_pre.webm", "data/bgm/opus/ed0002.opus"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.identify(self.game / name)
        del self.lookup["ed83_pre"]
        with self.assertRaises(ValueError):
            music._identifier(self.image, self.lookup)(self.game / "data/movie/webm/ed83_pre.webm")

    def run_provider(self, scans, lookup, *, running=None, cancelled=None, duration=0.01):
        reader = Mock()
        if running is not None:
            reader.alive.side_effect = running
        sampler = MagicMock()
        sampler.return_value.__enter__.return_value = reader
        native = SimpleNamespace(sampler=sampler)
        cancel = Mock()
        cancel.is_set.side_effect = cancelled
        cancel.is_set.return_value = False
        cancel.wait.side_effect = [False] * (len(scans) - 1) + [True]
        reader.scan.side_effect = scans
        clock = [stamp for i in range(len(scans)) for stamp in (i, i + duration)]
        with (patch.dict(sys.modules, {music.__package__ + ".sen3_music_windows": native}),
              patch.object(music, "load_lookup", return_value=lookup),
              patch.object(music, "monotonic", side_effect=clock)):
            try:
                return list(sen3.observe_music(self.context, cancel))
            finally:
                sampler.assert_called_once_with(42, self.image, 123)
                sampler.return_value.__exit__.assert_called_once()

    def test_provider_identity_transitions_and_unknowns(self):
        sources = ("ed0001", "ed83_op", "ed83_pre", "ed0001b", "ed8606")
        scans = [[(name, 7, i)] for name in sources for i in range(3)] + [None, []]
        with patch.object(music, "_read_releases") as releases:
            events = self.run_provider(scans, self.lookup)
        releases.assert_not_called()
        self.assertEqual([e.sequence for e in events], list(range(1, len(scans) + 1)))
        self.assertTrue(all(e.generation == "session" for e in events))
        candidates = [e for e in events if e.state == "candidate"]
        self.assertEqual([e.variant for e in candidates], list(sources))
        self.assertEqual([e.source for e in candidates], list(sources))
        self.assertEqual([e.title for e in candidates], ["題名"] * 4 + [None])
        self.assertEqual([e.evidence for e in candidates],
                         ["bgm-read", "movie-read", "movie-read", "bgm-read", "bgm-read"])
        self.assertTrue(all(e.state == "unknown" and not e.source for e in events if e not in candidates))

    def test_card_releases_follow_reviewed_positions_and_passages(self):
        releases = music._read_releases()
        for track, slug in (("sen3:1.01", "sen3-upper"), ("sen3:2.22", "sen3-upper"),
                            ("sen3:3.01", "sen3-lower"), ("sen3:4.14", "sen3-lower"),
                            ("sen1:3.18", "sen1"), ("sen2:1.28", "sen2"),
                            ("azure:2.22", "azure"), ("zero:2.03", "zero"), ("ed8468", "sen-sav")):
            with self.subTest(track=track):
                label, cover, hashes = music._release(SimpleNamespace(track=track), releases)
                self.assertEqual(cover, slug)
                self.assertEqual(label, releases[slug]["album"])
                self.assertEqual(hashes, (releases[slug]["sha256"],))
        for track in ("ed8311", "ed8606", "unknown", "sen3:5.01"):
            self.assertEqual(music._release(SimpleNamespace(track=track), releases), (None, None, ()))

    def test_movie_cards_require_continuous_reads_and_clear_on_competition(self):
        self.context = replace(self.context, cards=True)
        scans = [[("ed83_pre", 42, i)] for i in range(4)]
        scans += [scans[-1] + bgm(0), [], *[[("ed8311", 42, i)] for i in range(3)]]
        events = self.run_provider(scans, self.lookup)
        self.assertEqual([e.state for e in events], ["unknown", "unknown", "candidate", "candidate",
                                                     "unknown", "unknown", "unknown", "unknown", "candidate"])
        self.assertEqual((events[2].track, events[2].cover), ("sen3:1.01", "sen3-upper"))
        self.assertTrue(events[2].album and events[2].hashes)
        self.assertEqual((events[-1].title, events[-1].album, events[-1].cover, events[-1].hashes),
                         ("題名", None, None, ()))

    def test_missing_or_malformed_releases_preserve_music_and_titles(self):
        self.context = replace(self.context, cards=True)
        manifest = self.game / "test.json"
        scans = [[("ed83_pre", 42, i)] for i in range(3)]
        ambiguous = '{"sen3-upper":null,"sen3-upper":{"album":"Fixture","sha256":"' + "a" * 64 + '"}}'
        for data in (None, "{", "[]", ambiguous, '{"sen3-upper":{"album":"Fixture","sha256":"bad"}}'):
            with self.subTest(data=data), patch.object(music, "_RELEASES", manifest):
                if data is not None:
                    manifest.write_text(data, encoding="utf-8")
                candidate = self.run_provider(scans, self.lookup)[-1]
                self.assertEqual((candidate.title, candidate.album, candidate.cover, candidate.hashes),
                                 ("題名", None, None, ()))

    def test_missing_lookup_fails_closed_and_releases_sampler(self):
        event, = self.run_provider([bgm(0)], {})
        self.assertEqual((event.generation, event.sequence, event.state), ("session", 1, "unknown"))
        self.assertFalse(event.source or event.track or event.title)
        self.assertEqual(event.evidence, "missing, invalid or stale lookup, run the Sen3 OST preparation command")

    def test_cancellation_and_exit_during_scan_suppress_result_and_close(self):
        self.assertEqual(self.run_provider([bgm(0)], self.lookup, running=[True, True, False]), [])
        self.assertEqual(self.run_provider([bgm(0)], self.lookup, cancelled=[False] * 3 + [True]), [])

    def test_slow_or_failed_scan_cannot_announce(self):
        events = self.run_provider([bgm(0), bgm(10), bgm(20)], self.lookup, duration=1)
        self.assertEqual([e.state for e in events], ["unknown"] * 3)
        with self.assertRaises(PermissionError):
            self.run_provider([PermissionError()], self.lookup)


@unittest.skipUnless(sys.platform == "win32", "Windows handles")
class WindowsSamplerTests(unittest.TestCase):
    def setUp(self):
        from shizuru.engines.phyre.sen3 import sen3_music_windows
        self.native = sen3_music_windows
        self.image = Path(sys._base_executable)
        self.cancel = Event()

    def test_wrong_image_or_recycled_pid_rejected(self):
        for path, start in ((self.image.with_name("other.exe"), time_ns()), (self.image, 1)):
            with self.assertRaises(OSError), self.native.sampler(os.getpid(), path, start):
                self.fail("Wrong process accepted")

    def test_zero_rights_duplicate_preserves_our_offset_and_releases_handles(self):
        path = Path(__file__).resolve()
        info = path.stat()

        def identify(candidate):
            return ("test", (info.st_dev, info.st_ino)) if candidate == path else None

        def handles():
            return dict(self.native._handles(self.native._current))

        with path.open("rb", buffering=0) as source:
            before = handles()
            with self.native.sampler(os.getpid(), self.image, time_ns()) as reader:
                self.assertTrue(reader.alive())
                owned_types = {reader.file_type, handles()[reader.process]}
                for _ in range(8):
                    source.read(3)
                    offset = source.tell()
                    rows = reader.scan(identify, self.cancel)
                    self.assertEqual([pos for _, _, pos in rows], [offset])
                    self.assertEqual(source.tell(), offset)
                self.assertIsNone(reader.scan(lambda p: ("mismatch", (0, 0)) if p == path else None, self.cancel))
                with patch.object(self.native, "_file", return_value=0):  # no bytes returned
                    self.assertIsNone(reader.scan(identify, self.cancel))
                with patch.object(self.native, "_duplicate", return_value=False):
                    self.assertIsNone(reader.scan(identify, self.cancel))
                self.cancel.set()
                self.assertIsNone(reader.scan(identify, self.cancel))
            # Unrelated process-wide events/timers can come and go during a run.
            self.assertFalse([(h, t) for h, t in handles().items() if t in owned_types and before.get(h) != t])

    def test_file_type_error_is_not_a_successful_unknown_type(self):
        with patch.object(self.native, "_type", return_value=0):
            self.assertIsNone(self.native._disk_path(None, None))

        def denied(handle):
            ctypes.set_last_error(5)
            return 0

        with patch.object(self.native, "_type", denied), self.assertRaises(PermissionError):
            self.native._disk_path(None, None)
