"""Isolated Sen3 archive, retention and crash-recovery checks."""

import errno
import gc
import io
import json
import os
import random
import subprocess
import sys
import unittest
import weakref
from contextlib import closing, redirect_stderr
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

from shizuru.engines.phyre.sen3 import sen3_archive as archive
from shizuru.engines.phyre.sen3.sen3_collection import Collection, counts, database
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen, verify_image
from shizuru.engines.phyre.sen3.sen3_specimens import SpecimenLimits, SpecimenWriter
from tests.test_sen3_specimens import packet


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.active = self.root / "active"
        self.log = self.root / "launch.log"
        self.log.write_bytes(b'{"type":"capture-start"}\n{"type":"session-summary","exit_code":0}\n')
        self.session = "a" * 32
        self.launch = "b" * 32
        self.enterContext(patch.dict(os.environ, {
            "SHIZURU_COLLECTION_ROOT": str(self.root),
            "SHIZURU_COLLECTION_LAUNCH": self.launch,
            "SHIZURU_COLLECTION_LOG": str(self.log),
            "SHIZURU_COLLECTION_PID": "0",
        }))
        self.output = self.enterContext(redirect_stderr(io.StringIO()))
        self.acks = Queue()
        self.receiver = Mock(launch=self.launch)
        self.receiver.saved.side_effect = self.acks.put_nowait

    def writer(self, *, session=None, limit=None, ocr=False, receiver=None):
        writer = SpecimenWriter(limit or SpecimenLimits(), session or self.session, 123, "fixture",
                                ocr=ocr, collection=receiver or self.receiver)
        self.addCleanup(lambda: writer.close() if writer.worker.is_alive() else None)
        return writer

    def test_active_limits_do_not_suppress_verified_native_successes_or_images(self):
        writer = self.writer(limit=SpecimenLimits(2, 4096, 0), ocr=True)
        for record in range(1, 16):
            pixels = bytes([record]) * 700
            writer.ocr(record, {"attempt": 1, "frame": {}}, pixels)
            writer.submit(packet(record, kind="control" if record % 2 else "failure"))
            item = self.acks.get(timeout=3)
            path, = writer.archive.specimens.glob(f"*-{record:06d}-*.json.gz")
            self.assertEqual(item, read_specimen(path))
            self.assertEqual(verify_image(path, item), pixels)
        writer.close()
        self.assertEqual(writer.stats["disk_errors"], 0)
        self.assertEqual(writer.stats["pruned"], 5)
        self.assertEqual(writer.stats["skipped"], 8)
        self.assertEqual(len(list(self.active.glob("*.json.gz"))), 2)
        self.assertEqual(len(list(self.active.glob("*.bgra.gz"))), 2)
        self.assertLessEqual(sum(path.stat().st_size for path in self.active.glob("*.gz")), 4096)
        self.assertEqual(len(list(writer.archive.specimens.glob("*.json.gz"))), 15)
        self.assertFalse((writer.archive.directory / "manifest.json").exists())
        self.assertEqual(archive.main(["finalize", self.launch]), 0)
        self.assertEqual(archive.main(["verify"]), 0)
        manifest = json.loads((writer.archive.directory / "manifest.json").read_bytes())
        self.assertEqual(len(manifest["latest"]), 15)
        self.assertEqual((writer.archive.directory / "session.log").read_bytes(), self.log.read_bytes())
        self.assertIn("bytes free", self.output.getvalue())

    def test_oversize_final_preserves_checkpoint_until_next_session_can_evict_it(self):
        limits = SpecimenLimits(1, 1500, 0)
        writer = self.writer(limit=limits)
        writer.submit(packet(1, final=False))
        self.acks.get(timeout=3)
        writer.submit({**packet(1), "payload": random.Random(42).randbytes(4000).hex()})
        writer.close()
        old, = self.active.glob("*.json.gz")
        self.assertFalse(read_specimen(old)["native"]["final"])
        self.assertEqual(archive.main(["finalize", self.launch]), 0)
        manifest = json.loads((writer.archive.directory / "manifest.json").read_bytes())
        path = writer.archive.specimens / manifest["latest"]["1"]
        self.assertTrue(read_specimen(path)["native"]["final"])
        self.assertEqual(old.read_bytes(), path.with_name(path.name + ".checkpoint").read_bytes())
        following = self.writer(limit=limits, session="c" * 32)
        following.submit(packet(2))
        following.close()
        self.assertEqual(following.stats["disk_errors"], 0)
        self.assertFalse(old.exists())
        self.assertEqual(archive.main(["finalize", self.launch]), 0)
        self.assertEqual(archive.main(["verify"]), 0)

    def test_delayed_checkpoint_cannot_replace_verified_final_or_relabel_its_image(self):
        writer = self.writer(ocr=True)
        writer.ocr(1, {"attempt": 1, "frame": {}}, b"original")
        writer.submit(packet(1))
        self.acks.get(timeout=3)
        writer.submit(packet(1, final=False))
        writer.ocr(1, {"attempt": 2, "frame": {}}, b"later")
        writer.close()
        self.assertEqual(writer.stats["disk_errors"], 0)
        path, = writer.archive.specimens.glob("*.json.gz")
        artifact = read_specimen(path)
        self.assertTrue(artifact["native"]["final"])
        self.assertEqual(len(artifact["ocr_frame"]["attempts"]), 2)
        self.assertEqual(verify_image(path, artifact), b"original")
        self.assertEqual(archive.main(["finalize", self.launch]), 0)

    def test_late_image_reclassification_and_out_of_bounds_replay(self):
        accounting = Collection(lambda event: None, root=self.root, launch=self.launch)
        accounting.attach({"session_id": self.session, "pid": 123})
        writer = self.writer(ocr=True, receiver=accounting)
        event = {"type": "active-page", "state": "sampled", "page_id": 1, "session_id": self.session,
                 "position_source": "native-qualified", "dismissal_bound": True,
                 "cells": [{"left": 1910, "right": 1921, "top": 5, "bottom": 25}]}
        writer.position(event)
        accounting.observe(event)
        checkpoint = Event()
        original = accounting.saved

        def ack(artifact):
            original(artifact)
            checkpoint.set()

        with patch.object(accounting, "saved", ack):
            writer.submit(packet(1, final=False))
            self.assertTrue(checkpoint.wait(3))
            writer.submit(packet(1, kind="control"))
            writer.ocr(1, {"attempt": 1, "frame": {}}, b"pixels")
            writer.close()
        accounting.detach()
        accounting.close()
        self.assertEqual(archive.main(["finalize", self.launch]), 0)
        manifest = json.loads((writer.archive.directory / "manifest.json").read_bytes())
        self.assertEqual(set(manifest["latest"]), {"1"})
        path = writer.archive.specimens / manifest["latest"]["1"]
        artifact = read_specimen(path)
        self.assertEqual(artifact["native"]["kind"], "control")
        self.assertFalse(artifact["host_positions"][0]["in_bounds"])
        self.assertEqual(verify_image(path, artifact), b"pixels")
        self.assertFalse(list(writer.archive.specimens.glob("*.checkpoint")))
        with closing(database(self.root)) as db:
            self.assertEqual(counts(db, self.launch)["pending"]["native"], 1)

    def test_disk_full_never_acknowledges_or_prunes_failed_writes(self):
        writer = self.writer(limit=SpecimenLimits(1, 4096, 0))
        original = archive._install

        def disk_full(path, data):
            if path.name.endswith("-000002-failure.json.gz"):
                raise OSError(errno.ENOSPC, "simulated disk full")
            return original(path, data)

        with patch.object(archive, "_install", disk_full):
            writer.submit(packet(1))
            writer.submit(packet(2))
            writer.close()
        self.assertEqual(self.receiver.saved.call_count, 1)
        self.receiver.gap.assert_called_with("specimen-write-failed")
        self.assertEqual(writer.stats["pruned"], 0)
        self.assertEqual(writer.stats["disk_errors"], 1)
        active, = self.active.glob("*.json.gz")
        self.assertEqual(active.read_bytes(), (writer.archive.specimens / active.name).read_bytes())
        self.assertEqual(archive.main(["finalize", self.launch]), 0)
        self.assertIn("disk_errors", self.output.getvalue())

    def test_repeated_blocked_archive_writes_release_old_raw_images(self):
        class Pixels(bytearray):
            pass

        blocked = self.root / "blocked"
        blocked.write_bytes(b"existing file")
        os.environ["SHIZURU_COLLECTION_ROOT"] = str(blocked)
        errors = Queue()
        self.receiver.gap.side_effect = errors.put_nowait
        writer = self.writer(ocr=True)
        self.assertEqual(errors.get(timeout=3), "archive-unavailable")
        refs = []
        for record in range(1, 13):
            pixels = Pixels(4096)
            refs.append(weakref.ref(pixels))
            writer.ocr(record, {"attempt": 1, "frame": {}}, pixels)
            writer.submit(packet(record))
            self.assertEqual(errors.get(timeout=3), "specimen-write-failed")
        writer.close()
        gc.collect()
        self.assertTrue(all(ref() is None for ref in refs[:-2]))  # two deliberate raw cache entries
        self.assertEqual(writer.stats["disk_errors"], 12)
        self.assertEqual(blocked.read_bytes(), b"existing file")
        self.receiver.saved.assert_not_called()
        self.assertIn("archive unavailable", self.output.getvalue())

    def test_corrupt_or_missing_backup_prevents_pair_pruning_and_manifest_verification(self):
        limits = SpecimenLimits(1, 4096, 0)
        writer = self.writer(ocr=True, limit=limits)
        writer.ocr(1, {"attempt": 1, "frame": {}}, b"first")
        writer.submit(packet(1))
        writer.close()
        active = {path.name: path.read_bytes() for path in self.active.glob("*.gz")}
        image, = writer.archive.specimens.glob("*.bgra.gz")
        image.write_bytes(b"corrupt")
        following = self.writer(session="c" * 32, limit=limits)
        following.submit(packet(2))
        following.close()
        self.assertEqual(following.stats["disk_errors"], 1)
        self.assertEqual({path.name: path.read_bytes() for path in self.active.glob("*.gz")}, active)
        self.assertEqual(archive.main(["finalize", self.launch]), 1)
        self.assertFalse((writer.archive.directory / "manifest.json").exists())
        image.write_bytes(active[image.name])
        self.assertEqual(archive.main(["recover"]), 0)
        self.assertEqual(archive.main(["verify"]), 0)
        (writer.archive.directory / "session.log").write_bytes(b"modified")
        self.assertEqual(archive.main(["verify"]), 1)
        self.assertEqual(archive.main(["finalize", self.launch]), 1)
        self.assertEqual((writer.archive.directory / "session.log").read_bytes(), b"modified")

    def test_unreviewed_legacy_is_preserved_even_on_console_path(self):
        self.active.mkdir()
        old = self.active / f"cs3-100-{'c' * 32}-000001-failure.json.gz"
        old.write_bytes(b"private")
        destination = self.root / "legacy" / "specimens"
        destination.mkdir(parents=True)
        (destination / old.name).write_bytes(old.read_bytes())
        writer = SpecimenWriter(SpecimenLimits(1, 4096, 0), self.session, 123, "fixture")
        writer.submit(packet(1))
        writer.close()
        self.assertIn("Verify legacy migration", self.output.getvalue())
        self.assertEqual(writer.stats["pruned"], 0)
        self.assertEqual(old.read_bytes(), b"private")
        self.assertTrue((writer.archive.directory / "manifest.json").exists())
        self.assertFalse((self.root / "collection.sqlite3").exists())
        self.assertEqual(archive.main(["verify"]), 0)

    def test_closed_log_handoff_and_manifest_retry_are_idempotent(self):
        os.environ["SHIZURU_COLLECTION_PID"] = str(os.getpid())
        writer = self.writer()
        writer.submit(packet(1, final=False))
        writer.close()
        manifest = writer.archive.directory / "manifest.json"
        self.assertEqual(archive.main(["recover"]), 0)
        self.assertFalse(manifest.exists())
        with self.log.open("ab"):
            self.assertEqual(archive.main(["finalize", self.launch]), 1)
        self.assertFalse(manifest.exists())
        self.assertFalse((self.root / "collection.sqlite3").exists())
        manifest.with_name("manifest.json.partial").write_bytes(b"interrupted")
        self.assertEqual(archive.main(["finalize", self.launch]), 0)
        sealed = manifest.read_bytes()
        self.assertIn("missing-final", json.loads(sealed)["gaps"])
        self.assertEqual(archive.main(["finalize", self.launch]), 0)
        self.assertEqual(manifest.read_bytes(), sealed)
        result = subprocess.run([sys.executable, "-B", "-m", "shizuru.sen3_archive", "verify"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("missing-final", result.stderr)

    def test_interrupted_writer_recovers_durable_packets_after_lost_acknowledgement(self):
        writer = self.writer()
        writer.position({"type": "active-page", "session_id": self.session, "page_id": 1,
                         "state": "unavailable", "position_source": "native-qualified"})
        writer.submit(packet(1))
        original = archive._write_json

        def interrupt(path, value):
            if path.name == "writer.json":
                raise OSError("interrupted close")
            return original(path, value)

        with patch.object(archive, "_write_json", interrupt):
            writer.close()
        self.assertFalse((writer.archive.directory / "writer.json").exists())
        self.assertFalse((self.root / "collection.sqlite3").exists())
        self.log.write_bytes(b'{"type":"capture-start"}\n{"partial"')
        (writer.archive.specimens / "broken.json.gz.partial").write_bytes(b"partial")
        self.assertEqual(archive.main(["recover"]), 0)
        self.assertEqual(archive.main(["recover"]), 0)
        self.assertEqual(archive.main(["verify"]), 0)
        manifest = json.loads((writer.archive.directory / "manifest.json").read_bytes())
        for gap in ("writer-interrupted", "unfinished-write", "interrupted-log"):
            self.assertIn(gap, manifest["gaps"])
        with closing(database(self.root)) as db:
            self.assertEqual(counts(db, self.launch)["pending"]["native"], 1)

    def test_another_launch_recovers_a_closed_session_in_the_background(self):
        writer = self.writer()
        writer.submit(packet(1))
        writer.close()
        manifest = writer.archive.directory / "manifest.json"
        self.assertFalse(manifest.exists())
        recovered = Event()
        original = archive.process_archives

        def observe(*args, **kwargs):
            result = original(*args, **kwargs)
            recovered.set()
            return result

        with patch.object(archive, "process_archives", observe):
            following = self.writer(session="c" * 32, receiver=Mock(launch="d" * 32))
            self.assertTrue(recovered.wait(5))
            self.assertTrue(manifest.is_file())
            self.assertFalse((following.archive.directory / "manifest.json").exists())
            following.close()
