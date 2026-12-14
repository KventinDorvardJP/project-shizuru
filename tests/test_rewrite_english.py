"""Synthetic fixtures only. No game files or optional reader installation required."""

from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, pack_into, unpack
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from shizuru.engines.siglus.rewrite import english, english_format
from shizuru.engines.siglus.rewrite.english_format import Record, Scene, Statement
from shizuru.translation import ProviderUnavailable


def event(line, name, **fields):
    return Statement(line, name.encode(), (name,), **fields)


def wait(line):
    return event(line, "global.r", wait=True)


def scene(slot, texts, *, shift=0, before=(), after=()):
    """Small raw string pool, flags and direct text instructions with an aligned statement trace."""
    header, index, pool, flags = bytearray(0x84), bytearray(), bytearray(), bytearray()
    code = bytearray(shift)
    statements = [event(0, "start"), wait(1), *before]
    for sid, text in enumerate(texts):
        raw = text.encode("utf-16-le")
        units, offset, line = len(raw) // 2, len(pool) // 2, 3 + sid
        words = unpack(f"<{units}H", raw)
        pool += pack(f"<{units}H", *(w ^ sid for w in words))
        index += pack("<2I", offset, units)
        flags += pack("<I", line)
        record = Record(slot, len(code) + 9, sid, sid, line, offset, units)
        code += pack("<BiiBi", 2, 20, sid, 49, sid)
        statements.extend([event(line, "CD_TEXT", records=(record,), literal=True), wait(line)])
    statements.extend([event(9, "end"), *after])
    pool_base = len(header) + len(index)
    code_base = pool_base + len(pool)
    pack_into("<6I", header, 0, len(header), code_base, len(code), len(header), len(texts), pool_base)
    pack_into("<2I", header, 0x7C, code_base + len(code), len(texts))
    return Scene(bytes(header + index + pool + code + flags), bytes(code), (), tuple(statements))


def identity(jp, pc=9, text="同じ"):
    record, = jp.statements[jp.by_pc[pc]].records
    return dict(page=1, scene=record.scene, pc=pc, stringId=record.string_id, readFlag=record.read_flag,
                line=record.line, stringOffset=record.string_offset, units=record.units,
                sceneBytes=len(jp.data), sceneSha256=jp.digest, prefixSha256="a" * 64,
                storageGeneration=1, text=text)


VOICE = event(3, "global.koe", voice_args=(13, 20))
NAME = event(3, "CD_NAME", speaker="speaker")
HELPER = event(2, "global.farcall")


class RewriteEnglishTest(unittest.TestCase):
    def setUp(self):
        self.image = Path(self.enterContext(TemporaryDirectory())) / english.IMAGE_NAME
        for attribute in ("_IMAGE", "_JP", "_EN"):
            name = getattr(english, attribute)[0]
            data = name.encode()
            self.image.with_name(name).write_bytes(data)
            self.enterContext(patch.object(english, attribute, (name, len(data), sha256(data).hexdigest())))

        self.common = SimpleNamespace(scene_string_xor_key=lambda sid: sid)
        self.enterContext(patch.dict(sys.modules, {"siglus_ssu.common": self.common}))
        self.check = self.enterContext(patch.object(english, "check_reader"))
        self.jp = SimpleNamespace(names=("paired", "missing"), prefix_sha256="a" * 64, scene=Mock())
        self.en = SimpleNamespace(slots={"paired": 4}, scene=Mock())
        self.packages = self.enterContext(patch.object(
            english, "Package", side_effect=lambda raw: self.jp if raw == b"Scene.pck" else self.en
        ))

    def reader(self, jp, en, **options):
        self.jp.scene.return_value = jp
        self.en.scene.return_value = en
        return english.open_official_english(self.image, **options)

    def assertUnavailable(self, result):
        self.assertEqual(result["state"], "unavailable")
        self.assertTrue(result["reason"])
        self.assertNotIn("text", result)

    def test_repeated_text_distinct_pcs_uses_direct_literal_verbatim(self):
        jp = scene(0, ["同じ", "同じ"])
        en = scene(4, ["omitted", " #2K[keep] ☕ "])
        lookup = self.reader(jp, en)
        second = lookup(identity(jp, pc=23))
        self.assertEqual(second["text"], " #2K[keep] ☕ ")
        self.assertEqual(second["method"], "exact-structure")
        source = second["source"]
        self.assertEqual(source["english"]["scene"], 4)
        self.assertEqual(source["english"]["string_offset"], 7)
        self.assertEqual(source["japanese"]["string_offset"], 2)
        self.assertFalse(source["runtime_page_verified"])
        self.assertEqual(source["policy"], "strict")
        self.assertNotIn("omitted", json.dumps(source))
        first = lookup(dict(identity(jp), page=2, storageGeneration=2))
        self.assertEqual(first["text"], "omitted")
        self.assertEqual(first["source"]["storage_generation"], 2)
        self.jp.scene.assert_called_once_with(0)
        self.en.scene.assert_called_once_with(4)

    def test_shifted_pc_and_anchored_voice_distinguished(self):
        for before, method in (((), "anchored-structure"), ((VOICE, NAME), "unique-voice")):
            jp = scene(0, ["同じ"], before=before)
            en = scene(4, ["English"], shift=4, before=before)
            result = self.reader(jp, en)(identity(jp))
            self.assertEqual(result["method"], method)
            self.assertEqual(result["source"]["english"]["pc"], 13)
            self.assertEqual(result["source"]["script_boundary"], "single-literal")

    def test_explicit_record_only_requires_unique_voice_matching_speaker_and_helper(self):
        before = (HELPER, VOICE, NAME)
        jp = scene(0, ["同じ"], before=before)
        en = scene(4, ["exact"], shift=4, before=before)
        key = identity(jp)
        self.assertUnavailable(self.reader(jp, en)(key))
        result = self.reader(jp, en, policy="record-candidate")(key)
        self.assertEqual(result["method"], "record-only")
        self.assertEqual(result["text"], "exact")
        self.assertEqual(result["source"]["script_boundary"], "unverified")
        for conflict in (
            scene(4, ["exact"], before=before, after=(VOICE,)),
            scene(4, ["exact"], before=(HELPER, VOICE, replace(NAME, speaker="other"))),
            scene(4, ["exact"], before=(HELPER, replace(VOICE, voice_args=(13, 21)), NAME)),
            scene(4, ["exact"], before=(replace(HELPER, shape=b"other"), VOICE, NAME)),
            scene(4, ["exact"], before=(HELPER, VOICE)),
            scene(4, ["exact"], before=(HELPER, VOICE, replace(NAME, entry=True))),
        ):
            self.assertUnavailable(self.reader(jp, conflict, policy="record-candidate")(key))

    def test_reject_changed_waits_split_or_merged_text_branch_and_controls(self):
        jp = scene(0, ["同じ"])
        en = scene(4, ["single"], shift=4)
        start, previous, body, end, last = en.statements
        for changed in (
            scene(4, ["one", "two"], shift=4),
            scene(4, ["one\ntwo"], shift=4),
            replace(en, statements=(start, previous, body, event(3, "global.nl"), last)),
            replace(en, statements=(start, previous, body, body, end, last)),
            replace(en, statements=(start, previous, replace(body, entry=True), end, last)),
            replace(en, statements=(start, previous, body, replace(end, line=4), last)),
            replace(en, statements=(start, previous, body, end, start, last)),
            replace(en, statements=(last, previous, body, end, start)),
        ):
            self.assertUnavailable(self.reader(jp, changed, policy="record-candidate")(identity(jp)))

    def test_each_lookup_rechecks_occurrence_and_entire_japanese_body(self):
        jp = scene(0, ["同じ"])
        lookup = self.reader(jp, scene(4, ["English"]))
        key = identity(jp)
        self.assertEqual(lookup(key)["state"], "available")
        for name, changed in dict(scene=1, pc=10, line=4, stringId=1, stringOffset=1, units=1,
                                  readFlag=1, sceneBytes=0, sceneSha256="b" * 64, prefixSha256="b" * 64,
                                  text="違う", page=False, storageGeneration=0, reason="missing").items():
            with self.subTest(field=name):
                self.assertUnavailable(lookup({**key, name: changed}))
        self.assertUnavailable(lookup(dict(key, text="同", units=1)))
        self.assertUnavailable(lookup(dict(key, text="同じ同", units=3)))
        self.assertUnavailable(lookup({}))

    def test_raw_english_bytes_must_agree_with_disassembly(self):
        jp, en = scene(0, ["同じ"]), scene(4, ["English"])
        # Alter the opcode, flag line, or UTF-16 pool span independently.
        for offset in (-9, -4, 0x84, 0x88):
            data = bytearray(en.data)
            data[offset] ^= 1
            self.assertUnavailable(self.reader(jp, replace(en, data=bytes(data)))(identity(jp)))

    def test_reject_incompatible_reader_versions_and_profiles(self):
        self.check.side_effect = english_format.check_reader
        for version, profile in (("0.5.9", 0), ("0.5.10", 1)):
            module = SimpleNamespace(package_version=lambda: version, const=SimpleNamespace(CONST_PROFILE=profile),
                                     common=SimpleNamespace(scene_string_xor_key=lambda sid: 0x7087))
            with patch.dict(sys.modules, {"siglus_ssu": module}):
                with self.assertRaisesRegex(ProviderUnavailable, "requirements-rewrite.txt"):
                    english.open_official_english(self.image)
        self.packages.assert_not_called()

    def test_missing_reader_bad_policy_and_malformed_package_are_actionable(self):
        with self.assertRaisesRegex(ProviderUnavailable, "strict"):
            english.open_official_english(self.image, "guess")
        self.check.side_effect = ImportError("private")
        with self.assertRaisesRegex(ProviderUnavailable, "requirements-rewrite.txt"):
            english.open_official_english(self.image)
        self.check.side_effect = None
        self.packages.side_effect = RuntimeError("private")
        with self.assertRaisesRegex(ProviderUnavailable, "reader setup") as error:
            english.open_official_english(self.image)
        self.assertNotIn("private", str(error.exception))

    def test_changed_missing_and_wrong_fingerprint_files(self):
        jp, en = scene(0, ["同じ"]), scene(4, ["English"])
        for name in (english.IMAGE_NAME, "Scene.pck", "SceneEN.pck"):
            path = self.image.with_name(name)
            lookup = self.reader(jp, en)
            path.write_bytes(b"x" * len(name))
            with self.assertRaisesRegex(ProviderUnavailable, name):
                english.open_official_english(self.image)
            path.unlink()
            self.assertUnavailable(lookup(identity(jp)))
            with self.assertRaisesRegex(ProviderUnavailable, name):
                english.open_official_english(self.image)
            path.write_bytes(name.encode())


if __name__ == "__main__":
    unittest.main()
