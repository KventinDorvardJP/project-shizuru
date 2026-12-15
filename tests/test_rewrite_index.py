"""Production index fixtures using synthetic Rewrite+ resources and policies."""

from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from shizuru.engines.siglus.rewrite import english, english_index
from shizuru.engines.siglus.rewrite.english_index import Index, IndexUnavailable, build
from shizuru.engines.siglus.rewrite.english_provider import open_provider
from tests.test_rewrite_english import HELPER, NAME, VOICE, identity, narration_helper, scene


class RewriteIndexTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.image = self.root / english.IMAGE_NAME
        self.path = self.root / "private" / "english.sqlite"
        for attribute in ("_IMAGE", "_JP", "_EN"):
            name = getattr(english, attribute)[0]
            raw = name.encode("ascii")
            self.image.with_name(name).write_bytes(raw)
            self.enterContext(patch.object(english, attribute, (name, len(raw), sha256(raw).hexdigest())))
        common = SimpleNamespace(scene_string_xor_key=lambda sid: sid)
        self.enterContext(patch.dict(sys.modules, {"siglus_ssu.common": common}))
        self.enterContext(patch.object(english, "check_reader"))
        voiced = (HELPER, VOICE, NAME)
        self.left = {
            0: scene(0, ["同じ", "同じ", "", "あ" * 129]),
            1: scene(1, ["同じ"], before=voiced),
            2: scene(2, ["同じ"], before=(narration_helper(114, 17),)),
            114: scene(114, []),
        }
        self.right = {
            4: scene(4, ["private text fixture A", "private text fixture B", "", "long JP"]),
            5: scene(5, ["voice"], before=voiced),
            6: scene(6, ["narration"], before=(narration_helper(118, 17),)),
            118: scene(118, []),
        }
        jp = SimpleNamespace(names=("plain", "voice", "narration", *map(str, range(3, 114)), "target"),
                             prefix_sha256="a" * 64, scene=self.left.__getitem__)
        en = SimpleNamespace(slots={"plain": 4, "voice": 5, "narration": 6, "target": 118},
                             scene=self.right.__getitem__)
        self.enterContext(patch.object(english, "Package", side_effect=lambda raw: jp if raw == b"Scene.pck" else en))

    def assertIndexUnavailable(self, code, operation, *args):
        with self.assertRaises(IndexUnavailable) as caught:
            operation(*args)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(str(caught.exception), code)

    def edit(self, statement, *, restamp=False):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(statement)
            if restamp:
                db.execute("UPDATE provenance SET value = ? WHERE key = 'content_sha256'",
                           (english_index._content_digest(db),))

    def test_deterministic_build_and_both_policies_use_existing_provider(self):
        with patch.object(english, "_align", wraps=english._align) as align:
            summary = build(self.image, self.path)
        self.assertEqual(align.call_count, 4)
        self.assertEqual(summary["pairs"], 4)
        self.assertEqual(summary["english_targets"], 4)
        other = self.root / "other.sqlite"
        self.assertEqual(summary, build(self.image, other))
        self.assertEqual(self.path.read_bytes(), other.read_bytes())
        self.assertNotIn(b"private text fixture", self.path.read_bytes())
        self.assertNotIn("private text fixture".encode("utf-16-le"), self.path.read_bytes())

        peers = {0: 4, 1: 5, 2: 6, 114: 118}
        with closing(Index(self.path)) as index:
            for policy in ("strict", "record-candidate"):
                baseline = english.open_official_english(self.image, policy)
                for slot, left in self.left.items():
                    right = self.right[peers[slot]]
                    for pc in left.by_pc:
                        with self.subTest(policy=policy, slot=slot, pc=pc):
                            record, = left.statements[left.by_pc[pc]].records
                            body = left.literal(record) if record.units else ""
                            decision = baseline(identity(left, pc=pc, text=body))
                            entry = index.lookup(slot, pc, policy)
                            self.assertEqual(entry.jp, record)
                            self.assertEqual((entry.jp_digest, entry.jp_bytes), (left.digest, len(left.data)))
                            self.assertEqual((entry.en_digest, entry.en_bytes), (right.digest, len(right.data)))
                            self.assertEqual(entry.method, decision.get("method"))
                            self.assertEqual(entry.reason, decision.get("reason"))
                            if decision["state"] == "available":
                                self.assertEqual(entry.en.pc, decision["source"]["english"]["pc"])
                                self.assertEqual(right.literal(entry.en), decision["text"])
                                self.assertEqual(entry.helper, decision["source"].get("helper"))
                            else:
                                self.assertIsNone(entry.en)
                                self.assertIsNone(entry.helper)
                self.assertIsNone(index.lookup(0, 999, policy))
                self.assertIsNone(index.lookup(3, 9, policy))
                self.assertIsNone(index.lookup(0, 2**70, policy))

    def test_missing_stale_corrupt_and_closed_are_operational_failures(self):
        self.assertIndexUnavailable("index-missing", Index, self.path)
        build(self.image, self.path)
        index = Index(self.path)
        index.close()
        index.close()
        self.assertIndexUnavailable("index-closed", index.lookup, 0, 9, "strict")
        self.edit("UPDATE provenance SET value = 'previous-generator' WHERE key = 'generator'")
        self.assertIndexUnavailable("index-stale", Index, self.path)
        build(self.image, self.path)
        self.edit("PRAGMA user_version = 99")
        self.assertIndexUnavailable("index-stale", Index, self.path)
        self.path.write_bytes(b"this file is not a SQLite database")
        self.assertIndexUnavailable("index-invalid", Index, self.path)

    def test_sqlite_cantopen_after_stat_is_unreadable(self):
        build(self.image, self.path)
        key = identity(self.left[0])
        expected = english.open_official_english(self.image)(key)
        for code in (sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_CANTOPEN_ISDIR):
            with self.subTest(code=code):
                denied = sqlite3.OperationalError("private path detail")
                denied.sqlite_errorcode = code
                with patch.object(sqlite3, "connect", side_effect=denied):
                    self.assertIndexUnavailable("index-unreadable", Index, self.path)
                    with closing(open_provider(self.image, index_path=self.path,
                                               corrections_path=self.root / "corrections.json")) as provider:
                        self.assertEqual(provider(key), dict(expected, backend="fallback",
                                                             fallback_reason="index-unreadable"))

    def test_voiced_additions_preserve_baseline_and_require_unclaimed_targets(self):
        left, right = scene(0, ["同じ"] * 5 + [""]), scene(4, ["A", "B", "C", "D", "E", "F"])
        self.left[0], self.right[4] = left, right
        baseline_align = english._align
        flank = {left.by_pc[9]: right.by_pc[9]}

        def align(jp, en):
            return ("anchored-structure", flank) if jp is left else baseline_align(jp, en)

        def target(pc):
            record, = right.statements[right.by_pc[pc]].records
            return record

        def additions(jp, en, matches, strict):
            if jp is not left:
                return {}
            self.assertIs(en, right)
            self.assertEqual(matches, flank)
            self.assertEqual(strict, {9: 9})
            return {
                9: target(37),    # Existing #52 result.
                23: target(23),   # Eligible, unclaimed target.
                37: target(9),    # Target claimed by #52.
                51: target(65),   # Conflicting proposals for one target.
                65: target(65),
                79: target(79),   # Invalid JP identity.
            }

        with (patch.object(english, "_align", side_effect=align),
              patch.object(english_index.english_voice, "additions", side_effect=additions)):
            summary = build(self.image, self.path)
            self.assertEqual(summary, build(self.image, self.root / "second.sqlite"))
        self.assertEqual(summary["policies"]["record-candidate"]["voiced-candidate"], 1)
        with closing(Index(self.path)) as index:
            for policy in ("strict", "record-candidate"):
                baseline = index.lookup(0, 9, policy)
                self.assertEqual((baseline.method, baseline.en), ("anchored-structure", target(9)))
                for pc in (37, 51, 65):
                    self.assertEqual(index.lookup(0, pc, policy).reason, "no-matching-structure")
                self.assertEqual(index.lookup(0, 79, policy).reason, "invalid-identity")
            strict = index.lookup(0, 23, "strict")
            self.assertEqual(strict.reason, "no-matching-structure")
            self.assertIsNone(strict.en)
            voiced = index.lookup(0, 23, "record-candidate")
            self.assertEqual((voiced.method, voiced.en), ("voiced-candidate", target(23)))
            self.assertIsNone(voiced.helper)

    def test_checksum_detects_valid_looking_edit_or_deleted_key(self):
        for statement in (
            "UPDATE jp_record SET en_pc = 23 WHERE jp_slot = 0 AND pc = 9",
            "UPDATE jp_record SET strict_outcome = 'unique-voice', candidate_outcome = 'unique-voice' "
            "WHERE jp_slot = 0 AND pc = 9",
            "DELETE FROM jp_record WHERE jp_slot = 0 AND pc = 9",
            "UPDATE scene_pair SET jp_digest = printf('%064d', 0) WHERE jp_slot = 0",
        ):
            with self.subTest(statement=statement):
                build(self.image, self.path)
                self.edit(statement)
                self.assertIndexUnavailable("index-invalid", Index, self.path)

    def test_checks_fk_schema_and_policy_specific_row_validation(self):
        build(self.image, self.path)
        self.edit("UPDATE jp_record SET en_pc = 9999 WHERE jp_slot = 0 AND pc = 9", restamp=True)
        self.assertIndexUnavailable("index-invalid", Index, self.path)
        build(self.image, self.path)
        self.edit("CREATE TABLE unrelated (data TEXT)")
        self.assertIndexUnavailable("index-invalid", Index, self.path)

        for statement, slot in (
            ("UPDATE jp_record SET strict_outcome = 'record-only' WHERE jp_slot = 1", 1),
            ("UPDATE jp_record SET helper_label = 9 WHERE jp_slot = 2", 2),
            ("UPDATE jp_record SET candidate_outcome = 'voiced-candidate' WHERE jp_slot = 1", 1),
            ("UPDATE jp_record SET candidate_outcome = 'voiced-candidate', "
             "strict_outcome = 'no-matching-structure' WHERE jp_slot = 2", 2),
            ("UPDATE en_record SET string_offset = 9999 WHERE jp_slot = 0 AND pc = 9", 0),
        ):
            with self.subTest(statement=statement):
                build(self.image, self.path)
                self.edit(statement, restamp=True)
                with closing(Index(self.path)) as index:
                    self.assertIndexUnavailable("index-invalid", index.lookup, slot, 9, "record-candidate")

    def test_open_index_detects_file_changes_and_journal(self):
        build(self.image, self.path)
        with closing(Index(self.path)) as index:
            stamp = self.path.stat()
            os.utime(self.path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1_000_000_000))
            self.assertIndexUnavailable("index-changed", index.lookup, 0, 9, "strict")
        with closing(Index(self.path)) as index:
            self.path.with_suffix(".sqlite-journal").touch()
            self.assertIndexUnavailable("index-changed", index.lookup, 0, 9, "strict")
        self.assertIndexUnavailable("index-changed", Index, self.path)

    def test_failed_stage_or_replace_preserves_existing_index_and_cleans_up(self):
        build(self.image, self.path)
        previous = self.path.read_bytes()
        write = english_index._write_index

        def corrupt_stage(path, *args):
            summary = write(path, *args)
            path.write_bytes(b"bad staged index")
            return summary

        with patch.object(english_index, "_write_index", side_effect=corrupt_stage):
            self.assertIndexUnavailable("index-invalid", build, self.image, self.path)
        replace = Mock(side_effect=OSError("private path detail"))
        with patch.object(Path, "replace", replace):
            self.assertIndexUnavailable("index-unwritable", build, self.image, self.path)
        replace.assert_called_once()
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertIndexUnavailable("index-unwritable", build, self.image, self.image.with_name("Scene.pck"))


if __name__ == "__main__":
    unittest.main()
