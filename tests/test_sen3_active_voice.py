from hashlib import sha256
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shizuru.engines.phyre.sen3 import sen3_active_voice as active, sen3_localization as local
from shizuru.translation import ProviderUnavailable


ROW_TAG = b"ActiveVoiceTableData\0"
JP_PATH = "data/text/dat/t_active.tbl"
EN_PATH = "data/text/dat_en/t_active.tbl"
JP_TEXT = "合図\n始めて"
EN_TEXT = "On my mark.\nGo!"
TAIL = bytes(range(20))


def record(words, text, *, stem=b"voice", voice=7, actor=3, tail=TAIL):
    payload = (struct.pack("<3H", *words) + stem + b"\0" + struct.pack("<2H", voice, actor)
               + text + b"\0" + tail)
    return ROW_TAG + struct.pack("<H", len(payload)) + payload


def table(rows):
    return struct.pack("<HI", len(rows), 1) + ROW_TAG + struct.pack("<I", len(rows)) + b"".join(rows)


class ActiveVoiceReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.game = Path(temporary.name)
        self.image = self.game / "bin" / "x64" / active.IMAGE_NAME
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b"fixture build")
        self.image_digest = sha256(self.image.read_bytes()).hexdigest()
        for module, name, value in ((local, "IMAGE_SHA256", self.image_digest),
                                    (active, "IMAGE_SHA256", self.image_digest),
                                    (active, "_RECORD_COUNT", 4)):
            patcher = patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.jp_rows = [record((1, 10, 1), JP_TEXT.encode()), record((1, 11, 1), JP_TEXT.encode()),
                        record((2, 20, 1), b"Other line"), record((3, 30, 1), b"0", stem=b"0", voice=0)]
        self.en_rows = [record((1, 10, 1), EN_TEXT.encode()), record((1, 11, 1), b"Move out."),
                        record((2, 20, 1), b"\xff"), record((3, 30, 1), b"0", stem=b"0", voice=0)]
        self.identity = {"record_index": 0, "group_id": 1, "record_id": 10, "line_no": 1, "voice_id": 7,
                         "japanese_text": JP_TEXT}

    def install_tables(self, *, jp=None, en=None):
        files = []
        for path, raw in ((JP_PATH, table(self.jp_rows) if jp is None else jp),
                          (EN_PATH, table(self.en_rows) if en is None else en)):
            target = self.game / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            files.append((path, len(raw), sha256(raw).hexdigest()))
        return tuple(files)

    def open_fixture(self):
        with patch.object(active, "_TABLES", self.install_tables()):
            return active.open_active_voice(self.image)

    def test_exact_ordinal_selects_localized_rewrite_and_provenance(self):
        lookup = self.open_fixture()
        first = lookup(self.identity)
        second = lookup(self.identity | {"record_index": 1, "record_id": 11})
        self.assertEqual((first["state"], first["method"], first["text"]), ("available", "conservative", EN_TEXT))
        self.assertEqual(second["text"], "Move out.")
        raw = (self.game / EN_PATH).read_bytes()
        start = raw.index(EN_TEXT.encode())
        self.assertEqual(first["source"], {
            "filename": EN_PATH, "executable_sha256": self.image_digest,
            "resource_sha256": sha256(raw).hexdigest(), "resource_size": len(raw),
            "record_index": 0, "group_id": 1, "record_id": 10, "line_no": 1, "voice_id": 7,
            "text_start": start, "text_end": start + len(EN_TEXT.encode()),
        })

    def test_requires_every_identity_field_with_exact_types_and_values(self):
        lookup = self.open_fixture()
        for value in (None, {"record_index": 0}, self.identity | {"extra": 1},
                      self.identity | {"record_index": False}, self.identity | {"record_index": -1},
                      self.identity | {"record_index": 4}, self.identity | {"group_id": True},
                      self.identity | {"record_id": "10"}, self.identity | {"voice_id": 7.0},
                      self.identity | {"line_no": 65536}, self.identity | {"japanese_text": b"raw"}):
            with self.subTest(value=value):
                self.assertEqual(lookup(value), {"state": "unavailable", "reason": "invalid-identity"})
        for name, wrong in (("record_index", 1), ("group_id", 2), ("record_id", 11),
                            ("line_no", 2), ("voice_id", 8)):
            with self.subTest(field=name):
                self.assertEqual(lookup(self.identity | {name: wrong}),
                                 {"state": "unavailable", "reason": "active-voice-record-mismatch"})
        self.assertEqual(lookup(self.identity | {"japanese_text": JP_TEXT.replace("\n", " ")}),
                         {"state": "unavailable", "reason": "active-voice-text-mismatch"})

    def test_markers_and_selected_invalid_utf8_are_unavailable(self):
        lookup = self.open_fixture()
        self.assertEqual(lookup(self.identity | {"record_index": 3, "group_id": 3, "record_id": 30,
                                                "voice_id": 0, "japanese_text": "0"}),
                         {"state": "unavailable", "reason": "active-voice-marker"})
        self.assertEqual(lookup(self.identity | {"record_index": 2, "group_id": 2, "record_id": 20,
                                                "japanese_text": "Other line"}),
                         {"state": "unavailable", "reason": "active-voice-text-encoding"})
        self.assertEqual(lookup(self.identity)["text"], EN_TEXT)

    def test_rejects_unqualified_executable_and_table_snapshots(self):
        tables = self.install_tables()
        with patch.object(active, "_TABLES", tables):
            executable = self.image.read_bytes()
            self.image.write_bytes(b"unqualified build")
            with self.assertRaisesRegex(ProviderUnavailable, "executable-fingerprint"):
                active.open_active_voice(self.image)
            self.image.write_bytes(executable)
            for filename in (JP_PATH, EN_PATH):
                path = self.game / filename
                raw = path.read_bytes()
                path.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
                with self.assertRaisesRegex(ProviderUnavailable, "installed-resource-fingerprint"):
                    active.open_active_voice(self.image)
                path.write_bytes(raw)

    def test_rejects_bad_frame_or_ambiguous_keys_even_with_matching_fingerprint(self):
        raw = table(self.en_rows)
        for changed, reason in ((raw[:-1], "active-voice-table-format"),
                                (raw + b"\0", "active-voice-table-format"),
                                (table([*self.en_rows[:-1], self.en_rows[0]]), "active-voice-ambiguous-records")):
            with self.subTest(reason=reason), patch.object(active, "_TABLES", self.install_tables(en=changed)):
                with self.assertRaisesRegex(ProviderUnavailable, reason):
                    active.open_active_voice(self.image)

    def test_compares_order_and_all_metadata_including_actor_stem_and_tail(self):
        for changed in (record((1, 10, 1), EN_TEXT.encode(), actor=4),
                        record((1, 10, 1), EN_TEXT.encode(), stem=b"other"),
                        record((1, 10, 1), EN_TEXT.encode(), tail=bytes(20))):
            with patch.object(active, "_TABLES", self.install_tables(en=table([changed, *self.en_rows[1:]]))):
                with self.assertRaisesRegex(ProviderUnavailable, "active-voice-table-pair-mismatch"):
                    active.open_active_voice(self.image)
        reordered = table([self.en_rows[1], self.en_rows[0], *self.en_rows[2:]])
        with patch.object(active, "_TABLES", self.install_tables(en=reordered)):
            with self.assertRaisesRegex(ProviderUnavailable, "active-voice-table-pair-mismatch"):
                active.open_active_voice(self.image)

    def test_open_reader_rejects_changed_or_removed_installation_files(self):
        for path, reason in ((self.image, "executable-changed"),
                             (self.game / JP_PATH, "installed-resource-changed"),
                             (self.game / EN_PATH, "installed-resource-changed")):
            with self.subTest(path=path.name):
                lookup = self.open_fixture()
                original = path.stat()
                os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns - 2_000_000_000))
                self.assertEqual(lookup(self.identity), {"state": "unavailable", "reason": reason})
        lookup = self.open_fixture()
        (self.game / EN_PATH).unlink()
        self.assertEqual(lookup(self.identity), {"state": "unavailable", "reason": "installed-file-unavailable"})
