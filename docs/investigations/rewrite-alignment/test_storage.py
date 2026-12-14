"""Synthetic record metadata and original byte spans for the private SQLite study."""

from contextlib import closing
from dataclasses import replace
import sqlite3
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from shizuru.engines.siglus.rewrite import english
from tests.test_rewrite_english import identity, scene

from storage import Lookup, add_pair, create


def relation(jp, en, kind, method="synthetic"):
    return SimpleNamespace(jp=jp, en=en, kind=kind, method=method)


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(sqlite3.connect(":memory:")))
        self.provenance = {
            "executable": english._IMAGE[2], "jp": english._JP[2], "en": english._EN[2],
            "generator": "generator-version", "reader": english.PINNED_READER, "scope": "pilot",
        }
        create(self.db, self.provenance)
        self.jp = scene(1, ["同じ", "同じ", "三", "四", "五", "六"])
        self.en = scene(4, [" first ", "second", "third", "fourth", "other"], shift=4)
        self.next_jp, self.next_en = scene(2, ["次"]), scene(5, ["next"])
        self.relations = [
            relation((9,), (27,), "one-to-one"),
            relation((23, 37), (13,), "merge"),
            relation((51,), (41, 55), "split"),
            relation((65,), (), "unmatched"),
            relation((79,), (), "ambiguous"),
        ]
        self.baseline = {9: (13, "exact-structure"), 23: (27, "record-only"),
                         51: (41, "narration-candidate")}
        self.reader = SimpleNamespace(
            jp=SimpleNamespace(
                _decode=Mock(side_effect=lambda slot, _: {1: self.jp, 2: self.next_jp}[slot].data),
                _key=object(), names=("unpaired", "first", "next"), prefix_sha256="a" * 64,
                scene=Mock(side_effect=AssertionError("unexpected disassembly")),
            ),
            en=SimpleNamespace(
                _decode=Mock(side_effect=lambda slot, _: {4: self.en, 5: self.next_en}[slot].data),
                _key=object(), slots={"first": 4, "next": 5},
                scene=Mock(side_effect=AssertionError("unexpected disassembly")),
            ),
            files={},
        )
        self.enterContext(patch.dict(
            sys.modules, {"siglus_ssu.common": SimpleNamespace(scene_string_xor_key=lambda sid: sid)}
        ))

    def add(self):
        add_pair(self.db, 1, 4, self.jp, self.en, self.relations, self.baseline)

    def lookup(self):
        return Lookup(self.db, self.provenance, self.reader)

    def assertUnavailable(self, result):
        self.assertEqual(result["state"], "unavailable")
        self.assertNotIn("text", result)

    def test_inspects_ordered_metadata_and_unresolved_records(self):
        self.add()
        lookup = self.lookup()
        split = lookup.inspect(1, 51)
        self.assertEqual(split["scene_pair"]["en_digest"], self.en.digest)
        self.assertEqual(split["baseline"]["method"], "narration-candidate")
        self.assertEqual(split["baseline"]["en"]["scene"], 4)
        self.assertEqual(split["relation"]["kind"], "split")
        self.assertEqual([record["pc"] for record in split["relation"]["en"]], [41, 55])
        merge = lookup.inspect(1, 37)
        self.assertIsNone(merge["baseline"])
        self.assertEqual([record["pc"] for record in merge["relation"]["jp"]], [23, 37])
        self.assertEqual(lookup.inspect(1, 65)["relation"]["kind"], "unmatched")
        ambiguous = lookup.inspect(1, 79)
        self.assertEqual(ambiguous["relation"]["kind"], "ambiguous")
        self.assertEqual(ambiguous["relation"]["en"], [])
        self.assertIsNone(lookup.inspect(1, 10))
        self.assertEqual(self.db.execute(
            "SELECT pc, relation_id FROM en_record WHERE relation_id IS NULL"
        ).fetchall(), [(69, None)])
        self.reader.jp._decode.assert_not_called()
        self.reader.en._decode.assert_not_called()

    def test_independent_lookup_for_repeated_bodies_and_evaluation(self):
        self.add()
        lookup = self.lookup()
        self.assertUnavailable(lookup.lookup(identity(self.jp, 23)))
        second = lookup.lookup(identity(self.jp, 23), "record-candidate")
        self.assertEqual(second, {"state": "available", "text": "second", "method": "record-only",
                                  "en_pc": 27})
        first = lookup.lookup(dict(identity(self.jp), page=4, storageGeneration=3))
        self.assertEqual(first["text"], " first ")
        self.assertEqual(first["en_pc"], 13)
        narration = identity(self.jp, 51, text="四")
        self.assertUnavailable(lookup.lookup(narration))
        self.assertEqual(lookup.lookup(narration, "record-candidate")["text"], "third")
        self.assertUnavailable(lookup.lookup(identity(self.jp, 37, text="三"), "record-candidate"))
        self.assertUnavailable(lookup.lookup(identity(self.jp, 65, text="五"), "record-candidate"))
        self.reader.jp._decode.assert_called_once_with(1, self.reader.jp._key)
        self.reader.en._decode.assert_called_once_with(4, self.reader.en._key)

    def test_checks_exact_identity_compatible_source_and_installation(self):
        self.add()
        lookup = self.lookup()
        original = identity(self.jp)
        alterations = dict(scene=87, pc=2 ** 80, stringId=1, readFlag=1, line=1, stringOffset=1,
                           units=1, sceneBytes=1, page=0, storageGeneration=0,
                           sceneSha256="b" * 64, prefixSha256="b" * 64)
        for key, value in alterations.items():
            with self.subTest(key=key):
                self.assertUnavailable(lookup.lookup(dict(original, **{key: value})))
        self.reader.jp._decode.assert_not_called()
        self.assertUnavailable(lookup.lookup(dict(original, text="別の")))
        self.assertUnavailable(lookup.lookup(original, "experimental"))
        with patch.object(english, "_unchanged", return_value=False):
            self.assertUnavailable(lookup.lookup(original))
        self.assertEqual(lookup.lookup(original)["state"], "available")
        self.assertEqual(self.reader.jp._decode.call_count, 2)

    def test_decoded_scene_digest_and_span_are_rechecked(self):
        self.add()
        wrong_length = self.en.data[:-1]
        wrong_digest = bytes([self.en.data[0] ^ 1]) + self.en.data[1:]
        for raw in (wrong_length, wrong_digest):
            with self.subTest(size=len(raw)), patch.object(self.reader.en, "_decode", return_value=raw):
                self.assertUnavailable(self.lookup().lookup(identity(self.jp)))
        self.db.execute("UPDATE en_record SET string_offset = 1 WHERE pc = 13")
        self.assertUnavailable(self.lookup().lookup(identity(self.jp)))

    def test_replaces_cached_pair_and_supports_read_only_connection(self):
        self.add()
        add_pair(self.db, 2, 5, self.next_jp, self.next_en, [relation((9,), (9,), "one-to-one")],
                 {9: (9, "exact-structure")})
        self.db.commit()
        self.db.row_factory = lambda *_: self.fail("lookup used the caller's row factory")
        self.db.execute("PRAGMA query_only = ON")
        lookup = self.lookup()
        self.assertEqual(lookup.inspect(2, 9)["scene_pair"]["en_slot"], 5)
        self.assertEqual(lookup.lookup(identity(self.jp))["text"], " first ")
        self.assertEqual(lookup.lookup(identity(self.next_jp, text="次"))["text"], "next")
        self.assertEqual(lookup.lookup(identity(self.jp))["text"], " first ")
        self.assertEqual([call.args[0] for call in self.reader.jp._decode.call_args_list], [1, 2, 1])
        self.assertEqual([call.args[0] for call in self.reader.en._decode.call_args_list], [4, 5, 4])

    def test_incompatible_schema_generator_and_resources_withhold(self):
        self.add()
        for name in self.provenance:
            lookup = Lookup(self.db, dict(self.provenance, **{name: "mismatch"}), self.reader)
            self.assertIsNone(lookup.inspect(1, 9))
            self.assertUnavailable(lookup.lookup(identity(self.jp)))
        self.db.execute("UPDATE provenance SET value = 'wrong-file' WHERE key = 'en'")
        self.assertUnavailable(Lookup(
            self.db, dict(self.provenance, en="wrong-file"), self.reader
        ).lookup(identity(self.jp)))
        self.db.execute("UPDATE provenance SET value = ? WHERE key = 'en'", (self.provenance["en"],))
        self.db.execute("PRAGMA user_version = 99")
        self.assertUnavailable(self.lookup().lookup(identity(self.jp)))
        self.reader.jp._decode.assert_not_called()
        self.reader.en._decode.assert_not_called()

    def test_rebuild_is_deterministic_and_stores_no_dialogue(self):
        self.add()
        self.db.commit()
        copy = self.enterContext(closing(sqlite3.connect(":memory:")))
        create(copy, dict(reversed(tuple(self.provenance.items()))))
        add_pair(copy, 1, 4, self.jp, self.en, reversed(self.relations),
                 dict(reversed(tuple(self.baseline.items()))))
        copy.commit()
        original = self.db.serialize()
        self.assertEqual(original, copy.serialize())
        for raw in (b" first ", "同じ".encode(), "同じ".encode("utf-16-le")):
            self.assertNotIn(raw, original)
        self.assertEqual(copy.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        self.assertEqual(copy.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_rejects_invalid_partition_and_rolls_back_failed_writes(self):
        for bad in (
            self.relations[:-1],
            self.relations + [relation((79,), (), "unmatched")],
            [relation((9,), (13, 27), "one-to-one"), *self.relations[1:]],
            [relation((9,), (13,), "one-to-one"), *self.relations[1:]],
            [relation((9,), (10,), "one-to-one"), *self.relations[1:]],
        ):
            with self.assertRaises(ValueError):
                add_pair(self.db, 1, 4, self.jp, self.en, bad, self.baseline)
        with self.assertRaises(ValueError):
            add_pair(self.db, 1, 4, self.jp, self.en, self.relations, {9: (5, "record-only")})
        self.assertEqual(self.db.execute("SELECT count(*) FROM scene_pair").fetchone(), (0,))

        self.db.execute("""CREATE TRIGGER reject_write BEFORE INSERT ON baseline
                           BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add()
        self.assertEqual(self.db.execute("SELECT count(*) FROM scene_pair").fetchone(), (0,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM relation").fetchone(), (0,))
        self.db.execute("DROP TRIGGER reject_write")
        self.add()
        self.assertEqual(self.db.execute("SELECT count(*) FROM jp_record").fetchone(), (6,))

    def test_unsupported_record_preserves_missing_span(self):
        statement_index = self.jp.by_pc[79]
        statements = list(self.jp.statements)
        statement = statements[statement_index]
        record, = statement.records
        statements[statement_index] = replace(
            statement, records=(replace(record, string_id=None, string_offset=None, units=None),)
        )
        self.jp = replace(self.jp, statements=tuple(statements))
        self.relations[-1] = relation((79,), (), "unsupported")
        self.add()
        metadata = self.lookup().inspect(1, 79)["relation"]
        self.assertEqual(metadata["kind"], "unsupported")
        self.assertIsNone(metadata["jp"][0]["string_id"])
        self.assertIsNone(metadata["jp"][0]["string_offset"])
        self.assertIsNone(metadata["jp"][0]["units"])
