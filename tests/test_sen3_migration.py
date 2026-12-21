import gzip
import hashlib
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from shizuru.engines.phyre.sen3.sen3_specimens import SCHEMA
from tools import migrate_sen3 as migration


class LegacyCollectionTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.local = Path(temporary.name)
        self.active = self.local / "cs3-specimens"
        self.logs = self.local / "logs"
        self.legacy = self.local / "cs3-collection/legacy"
        self.snapshot = self.local / "assessed"
        for folder in self.active, self.logs, self.snapshot:
            folder.mkdir()
        sid = "a" * 32
        stem = f"cs3-123-{sid}-000001"
        self.image = self.active / f"{stem}.bgra.gz"
        self.image.write_bytes(gzip.compress(b"BGRA"))
        self.meta = self.active / f"{stem}-failure.json.gz"
        data = {"schema": SCHEMA, "version": 2, "session": {"session_id": sid, "started_unix_ns": "123"},
                "native": {"record_id": 1, "kind": "failure", "page_id": 2},
                "ocr_frame": {"image": {"state": "stored", "file": self.image.name, "bytes": 4,
                                        "sha256": hashlib.sha256(b"BGRA").hexdigest()}}}
        self.meta.write_bytes(gzip.compress(json.dumps(data).encode()))
        self.log = self.logs / "old.log"
        self.log.write_text("CS3 specimens enabled")
        self.rows = [{"copy": p.name, **migration.receipt(shutil.copyfile(p, self.snapshot / p.name))}
                     for p in (self.log, self.meta, self.image)]
        self.manifest = self.local / "manifest.json"
        self.manifest.write_text(json.dumps({"files": self.rows}))
        self.reviews = [("historical", self.manifest, self.snapshot)]

    def test_preview_overlap_verified_backup_and_later_arrival(self):
        other = self.local / "second.json"
        other.write_text(json.dumps([{"source": row["copy"], **row, "frozen": True} for row in self.rows]))
        self.reviews.append(("second", other, self.snapshot))
        preview = migration.migrate(self.local, self.reviews)
        self.assertEqual((preview["packets"], preview["images"], preview["enabled_logs"]), (1, 1, 1))
        self.assertFalse(self.legacy.exists())
        self.assertEqual(migration.migrate(self.local, self.reviews, apply=True), preview)
        inventory = (self.legacy / "inventory.json").read_bytes()
        self.assertEqual(json.loads(inventory)["files"]["specimens/" + self.meta.name]["reviews"],
                         ["historical", "second"])
        (self.logs / "new.log").write_text("CS3 specimens enabled")
        self.assertEqual(migration.migrate(self.local, [], apply=True), preview)
        self.assertEqual((self.legacy / "inventory.json").read_bytes(), inventory)
        self.assertFalse((self.legacy / "logs/new.log").exists())
        (self.legacy / "specimens" / self.image.name).write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            migration.migrate(self.local, [])
        self.assertEqual(gzip.decompress(self.image.read_bytes()), b"BGRA")

    def test_unfrozen_entry_and_changed_active_evidence_block_migration(self):
        self.manifest.write_text(json.dumps([{"source": row["copy"], **row, "frozen": i != 0}
                                            for i, row in enumerate(self.rows)]))
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            migration.migrate(self.local, self.reviews, apply=True)
        self.manifest.write_text(json.dumps({"files": self.rows}))
        self.meta.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            migration.migrate(self.local, self.reviews, apply=True)
        self.assertFalse(self.legacy.exists())

    def test_interruption_never_seals_incomplete_inventory(self):
        original = migration.preserve

        def interrupted(path, source, expected):
            if path.name == self.image.name:
                raise OSError("full")
            original(path, source, expected)

        with patch.object(migration, "preserve", interrupted), self.assertRaises(OSError):
            migration.migrate(self.local, self.reviews, apply=True)
        self.assertFalse((self.legacy / "inventory.json").exists())
        self.assertTrue((self.legacy / "specimens" / self.meta.name).exists())
        migration.migrate(self.local, self.reviews, apply=True)
        self.assertEqual(migration.migrate(self.local, [])["active_images"], 1)

    def test_unreviewed_log_with_split_recorder_notice_blocks_migration(self):
        chunks = [("stderr", "CS3 spec"), ("stdout", "unrelated"), ("stderr", "imens enabled.")]
        (self.logs / "split.log").write_text("\n".join(
            json.dumps({"source": "backend", "stream": stream, "message": message})
            for stream, message in chunks))
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            migration.migrate(self.local, self.reviews, apply=True)
        self.assertFalse(self.legacy.exists())
