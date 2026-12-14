from hashlib import sha256
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shizuru.engines.phyre.sen3 import sen3_battle as battle, sen3_localization as local
from shizuru.translation import ProviderUnavailable


JP_PATH = "data/text/dat/t_mons.tbl"
EN_PATH = "data/text/dat_en/t_mons.tbl"
JP_TEXT = "怪物か\u3099出た。\n遠くへ逃げた。"
EN_TEXT = "  It vanished!\nOur search is over.\n"
ROW_TAG = b"status\0"
STATUS_FIELDS = bytes(range(0xc5))


def record(key, description, *, name=b"Enemy", status=STATUS_FIELDS):
    payload = b"\0".join((key, b"model", b"variant", status + b"helper", name, description, b""))
    return ROW_TAG + struct.pack("<H", len(payload)) + payload


def table(rows):
    count = struct.pack("<I", len(rows))
    return (struct.pack("<HI", len(rows), 2) + ROW_TAG + count
            + b"char_revise\0" + struct.pack("<I", 0) + b"".join(rows))


class BattleReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.game = Path(temporary.name)
        self.image = self.game / "bin" / "x64" / battle.IMAGE_NAME
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b"fixture build")
        self.image_digest = sha256(self.image.read_bytes()).hexdigest()
        for module, name, value in ((local, "IMAGE_SHA256", self.image_digest),
                                    (battle, "IMAGE_SHA256", self.image_digest),
                                    (battle, "_RECORD_COUNT", 3)):
            patcher = patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        jp_body = JP_TEXT.encode("utf-8")
        jp_name = "怪物".encode("utf-8")
        self.jp_rows = [record(b"test_a", jp_body, name=jp_name),
                        record(b"test_b", jp_body, name=jp_name),
                        record(b"test_c", b"Other description", name=jp_name)]
        self.en_rows = [record(b"test_b", b"A different localized description."),
                        record(b"test_c", b"An unrelated translation."),
                        record(b"test_a", EN_TEXT.encode("utf-8"))]
        self.identity = {"key": "test_a", "japanese_text": JP_TEXT}

    def install_tables(self, *, jp=None, en=None):
        files = []
        for path, raw in ((JP_PATH, table(self.jp_rows) if jp is None else jp),
                          (EN_PATH, table(self.en_rows) if en is None else en)):
            target = self.game / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            files.append((path, len(raw), sha256(raw).hexdigest()))
        return tuple(files)

    def open_fixture(self, **tables):
        with patch.object(battle, "_TABLES", self.install_tables(**tables)):
            return battle.open_battle(self.image)

    def test_selects_by_key_with_repeated_japanese_and_reordered_english(self):
        lookup = self.open_fixture()
        english = EN_TEXT.encode("utf-8")
        raw = (self.game / EN_PATH).read_bytes()
        start = raw.index(english)
        self.assertEqual(lookup(self.identity), {
            "state": "available", "method": "conservative", "text": EN_TEXT,
            "source": {
                "filename": EN_PATH, "executable_sha256": self.image_digest,
                "resource_sha256": sha256(raw).hexdigest(), "resource_size": len(raw),
                "record_index": 2, "text_start": start, "text_end": start + len(english),
            },
        })
        result = lookup(self.identity | {"key": "test_b"})
        self.assertEqual(result["text"], "A different localized description.")
        self.assertEqual(result["source"]["record_index"], 0)

    def test_requires_selected_key_and_exact_japanese(self):
        lookup = self.open_fixture()
        for invalid in (
            None, {"key": "test_a"}, self.identity | {"extra": True},
            self.identity | {"key": b"test_a"}, self.identity | {"key": ""},
            self.identity | {"japanese_text": JP_TEXT.encode("utf-8")},
            self.identity | {"japanese_text": ""}, self.identity | {"japanese_text": "\ud800"},
        ):
            with self.subTest(identity=invalid):
                self.assertEqual(lookup(invalid), {"state": "unavailable", "reason": "invalid-identity"})
        self.assertEqual(lookup(self.identity | {"key": "unknown"}),
                         {"state": "unavailable", "reason": "battle-record-unavailable"})
        for revised in (JP_TEXT.replace("\n", " "), JP_TEXT.replace("か\u3099", "が"), JP_TEXT + " "):
            with self.subTest(text=revised):
                self.assertEqual(lookup(self.identity | {"japanese_text": revised}),
                                 {"state": "unavailable", "reason": "battle-text-mismatch"})

    def test_withholds_undecodable_or_blank_selected_english(self):
        for description, reason in ((b"\xff", "battle-text-encoding"), (b" \n ", "battle-text-empty")):
            with self.subTest(reason=reason):
                en = table([*self.en_rows[:-1], record(b"test_a", description)])
                lookup = self.open_fixture(en=en)
                self.assertEqual(lookup(self.identity), {"state": "unavailable", "reason": reason})
                self.assertEqual(lookup(self.identity | {"key": "test_b"})["state"], "available")

    def test_rejects_unqualified_executable_and_table_snapshots(self):
        with patch.object(battle, "_TABLES", self.install_tables()):
            with self.assertRaisesRegex(ProviderUnavailable, "invalid-executable-path"):
                battle.open_battle(self.image.with_name("other.exe"))
            executable = self.image.read_bytes()
            self.image.write_bytes(b"unexpected build")
            with self.assertRaisesRegex(ProviderUnavailable, "executable-fingerprint"):
                battle.open_battle(self.image)
            self.image.write_bytes(executable)
            for filename in (JP_PATH, EN_PATH):
                with self.subTest(file=filename):
                    path = self.game / filename
                    raw = path.read_bytes()
                    path.write_bytes(raw[:-2] + bytes((raw[-2] ^ 1, raw[-1])))
                    with self.assertRaisesRegex(ProviderUnavailable, "installed-resource-fingerprint"):
                        battle.open_battle(self.image)
                    path.write_bytes(raw)

    def test_rejects_malformed_and_ambiguous_tables(self):
        en = table(self.en_rows)
        for changed in (en[:-1], en + b"\0", table([*self.en_rows[:-1], record(b"test_a", b"first\0second")])):
            with patch.object(battle, "_TABLES", self.install_tables(en=changed)):
                with self.assertRaisesRegex(ProviderUnavailable, "battle-table-format"):
                    battle.open_battle(self.image)
        jp = table([*self.jp_rows[:-1], self.jp_rows[0]])
        en = table([*self.en_rows[:-1], self.en_rows[0]])
        for changed in ({"jp": jp}, {"en": en}):
            with self.subTest(language=tuple(changed)), patch.object(battle, "_TABLES", self.install_tables(**changed)):
                with self.assertRaisesRegex(ProviderUnavailable, "battle-ambiguous-records"):
                    battle.open_battle(self.image)

    def test_rejects_changed_key_set_or_conflicting_structural_metadata(self):
        for row in (record(b"unpaired", b"Description"),
                    record(b"test_a", b"Description", status=bytes(0xc5))):
            en = table([*self.en_rows[:-1], row])
            with patch.object(battle, "_TABLES", self.install_tables(en=en)):
                with self.assertRaisesRegex(ProviderUnavailable, "battle-table-pair-mismatch"):
                    battle.open_battle(self.image)

    def test_open_reader_rejects_changed_or_removed_installation_files(self):
        for path, reason in ((self.image, "executable-changed"),
                             (self.game / JP_PATH, "installed-resource-changed"),
                             (self.game / EN_PATH, "installed-resource-changed")):
            with self.subTest(file=path.name, reason=reason):
                lookup = self.open_fixture()
                original = path.stat()
                os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns - 2_000_000_000))
                self.assertEqual(lookup(self.identity), {"state": "unavailable", "reason": reason})
        lookup = self.open_fixture()
        (self.game / EN_PATH).unlink()
        self.assertEqual(lookup(self.identity), {"state": "unavailable", "reason": "installed-file-unavailable"})
