"""Synthetic music providers. No game, native sampling, or private metadata."""

import unittest
from dataclasses import replace
from pathlib import Path
from threading import Event
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shizuru.music import MusicObserver, Observation, _Announcements


class AnnouncementTests(unittest.TestCase):
    def setUp(self):
        self.lines = []
        self.display = _Announcements("new", self.lines.append)
        self.sample = Observation("new", 1, 10, 12, "candidate", "cue", "mixer",
                                  track="work", variant="short", title="曲名")
        self.display.observe(self.sample, 10)

    def test_renewal_and_variant_changes_use_identity_instead_of_title(self):
        self.display.observe(replace(self.sample, sequence=2, observed_at=11, expires_at=14), 11)
        self.display.expire(13)
        self.assertEqual(self.lines, ["streaming candidate [mixer] cue (work) [short] — 曲名"])
        self.display.observe(replace(self.sample, sequence=3, observed_at=13, expires_at=15, variant="long"), 13)
        self.assertIn("[long]", self.lines[1])
        self.display.expire(15)
        self.display.expire(16)
        self.assertEqual(self.lines[2:], ["unknown (expired)."])

    def test_stale_generation_order_time_and_expired_evidence_cannot_announce(self):
        invalid = replace(self.sample, source="wrong", sequence=2)
        for event in (replace(invalid, generation="old"), replace(invalid, sequence=1),
                      replace(invalid, observed_at=9), replace(invalid, observed_at=12),
                      replace(invalid, expires_at=float("inf")), replace(invalid, sequence=3, expires_at=11)):
            self.display.observe(event, 11)
        self.display.expire(12)
        self.assertEqual(len(self.lines), 2)
        self.assertEqual(self.lines[-1], "unknown (expired).")

    def test_conflict_and_unproved_stop_clear_to_unknown(self):
        conflict = Observation("new", 2, 11, 11, "unknown", "", "conflict")
        self.display.observe(conflict, 11)
        self.display.observe(replace(conflict, sequence=3), 11)
        self.assertEqual(self.lines[1:], ["unknown (conflict)."])
        self.display.observe(replace(self.sample, sequence=4, observed_at=11, track=None,
                                     variant=None, title=None), 11)
        self.assertEqual(self.lines[-1], "streaming candidate [mixer] cue")
        stop = replace(conflict, sequence=5, state="stopped", evidence="absence", expires_at=12)
        self.display.observe(stop, 11)
        self.assertEqual(self.lines[-1], "unknown (unconfirmed).")
        self.display.observe(replace(stop, sequence=6, evidence="stop"), 11)
        self.assertEqual(self.lines[-1], "stopped.")

    def test_broken_card_output_does_not_interrupt_terminal_announcements(self):
        emit = Mock(side_effect=OSError("private detail"))
        lines = []
        display = _Announcements("new", lines.append, emit)
        display.observe(self.sample, 10)
        display.expire(12)
        emit.assert_called_once()
        self.assertEqual(lines, ["cards unavailable (OSError).",
                                 "streaming candidate [mixer] cue (work) [short] — 曲名", "unknown (expired)."])


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.adapter = SimpleNamespace(GAME_ID="example", IMAGE_SHA256="verified")
        self.lines = []
        self.candidate = Event()
        self.cleared = Event()

        def report(line):
            self.lines.append(line)
            if "streaming candidate" in line:
                self.candidate.set()
            if "unknown" in line:
                self.cleared.set()

        self.observer = MusicObserver(self.adapter, report)
        self.addCleanup(self.observer.close)
        self.detached, self.stop = Event(), Event()

    def start(self):
        self.observer.start(42, Path("example"), 123, self.detached, self.stop)

    def test_initial_unknown_announces_once_until_a_candidate(self):
        finished = Event()

        def provider(context, cancel):
            now = monotonic()
            for sequence in range(1, 4):
                yield Observation(context.generation, sequence, now, now, "unknown", "", "incomplete")
            yield Observation(context.generation, 4, now, now, "unknown", "", "no source")
            yield Observation(context.generation, 5, now, now + 10, "candidate", "A", "cue")
            yield Observation(context.generation, 6, now, now, "unknown", "", "conflict")
            finished.set()

        self.adapter.observe_music = provider
        self.start()
        self.assertTrue(finished.wait(2))
        self.observer.close()
        self.assertEqual(self.lines, ["example: OST unknown (incomplete).",
                                      "example: OST streaming candidate [cue] A",
                                      "example: OST unknown (conflict)."])

    def test_expiry_and_bounded_restart_while_reader_is_stuck(self):
        release, finished = Event(), Event()
        self.addCleanup(release.set)

        def blocked(context, cancel):
            now = monotonic()
            try:
                yield Observation(context.generation, 1, now, now + 0.1, "candidate", "A", "cue")
                release.wait(5)  # Simulate a read that ignores cancellation.
                yield Observation(context.generation, 2, now, now + 10, "candidate", "late", "cue")
            finally:
                finished.set()

        self.adapter.observe_music = Mock(side_effect=blocked)
        self.start()
        self.assertTrue(self.cleared.wait(2))
        self.assertIn("unknown (expired)", self.lines[-1])
        self.observer.close()
        self.assertFalse(finished.is_set())
        self.start()
        self.adapter.observe_music.assert_called_once()
        self.assertIn("previous observer", self.lines[-1])
        release.set()
        self.assertTrue(finished.wait(2))
        self.observer.close()
        self.assertFalse(any("late" in line for line in self.lines))
        self.assertFalse(any(thread.is_alive() for thread in self.observer.threads))

    def test_parent_stop_or_detach_revokes_a_candidate_during_a_read(self):
        def provider(context, cancel):
            now = monotonic()
            yield Observation(context.generation, 1, now, now + 10, "candidate", "A", "cue")
            cancel.wait(2)
            raise RuntimeError("late failure")

        self.adapter.observe_music = provider
        for end in (self.stop, self.detached):
            with self.subTest(end=end):
                self.start()
                self.assertTrue(self.candidate.wait(2))
                end.set()
                self.assertTrue(self.cleared.wait(2))
                self.observer.close()
                self.assertFalse(any(thread.is_alive() for thread in self.observer.threads))
                self.assertEqual(self.lines, ["example: OST streaming candidate [cue] A",
                                              "example: OST unknown (observer ended)."])
                self.lines.clear()
                end.clear()
                self.candidate.clear()
                self.cleared.clear()

    def test_thread_failure_is_nonfatal_and_does_not_open_the_provider(self):
        self.adapter.observe_music = Mock()
        with patch("shizuru.music.Thread.start", side_effect=RuntimeError):
            self.start()
        self.observer.close()
        self.adapter.observe_music.assert_not_called()
        self.assertEqual(self.lines, ["example: OST unavailable (RuntimeError)."])
