from hashlib import sha256
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shizuru.engines.phyre.sen3 import sen3_localization as local, sen3_quest as quest
from shizuru.translation import ProviderUnavailable


JP, EN = ("data/text/dat/t_quest.tbl", "data/text/dat_en/t_quest.tbl")
NAME = "町のか\u3099っこう"
IDENTITY = {"key": 1, "japanese_text": NAME}
COUNTS = {b"QSChapter": 6, b"QSPartResultAP": 5, b"QSTitle": 114, b"QSText": 317,
          b"QSRank": 16, b"SchoolGrade": 5, b"QSTrophyCheck": 1}


def record(key, english, *, title=None, flags=None, trailer=None, delta=None):
    if title is None:
        # Repeated Japanese and repeated English are distinct records by key.
        group = 1 if key in (1, 2) else key
        title = (f" Name {key if key != 4 else 3} " if english else f"{NAME}{group if group > 1 else ''}").encode()
    if flags is None:
        flags = 1 if key >= 200 else 8
    if delta is None:
        delta = 4 if english and key >= 200 else 0
    body = struct.pack("<HB", key, flags) + title + b"\0Requester\0" + (trailer or bytes([key]) * 13)
    return b"QSTitle\0" + struct.pack("<H", len(body) - delta) + body


def table(english):
    header = struct.pack("<HI", 464, 7) + b"".join(tag + b"\0" + struct.pack("<I", n) for tag, n in COUNTS.items())
    keys = [*range(1, 73), *range(200, 242)]
    if english:
        keys.reverse()
    return header + b"".join(
        b"".join(record(k, english) for k in keys) if tag == b"QSTitle"
        else (tag + b"\0\x01\0x") * count for tag, count in COUNTS.items())


class QuestReaderTests(unittest.TestCase):
    def setUp(self):
        self.game = Path(self.enterContext(TemporaryDirectory()))
        self.image = self.game / "bin" / "x64" / quest.IMAGE_NAME
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b"fixture")
        self.digest = sha256(self.image.read_bytes()).hexdigest()
        for module in (local, quest):
            self.enterContext(patch.object(module, "IMAGE_SHA256", self.digest))
        self.jp, self.en = table(False), table(True)
        self.install(self.jp, self.en)

    def install(self, jp, en):
        tables = []
        for filename, raw in ((JP, jp), (EN, en)):
            path = self.game / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            tables.append((filename, len(raw), sha256(raw).hexdigest()))
        self.enterContext(patch.object(quest, "_TABLES", tuple(tables)))

    def test_reordered_pairs_and_all_short_english_lengths_preserve_exact_title_spans(self):
        lookup = quest.open_quest(self.image)
        start = self.en.index(b" Name 1 ")
        self.assertEqual(lookup(IDENTITY), {
            "state": "available", "method": "conservative", "text": " Name 1 ",
            "source": {"filename": EN, "executable_sha256": self.digest, "resource_size": len(self.en),
                       "resource_sha256": sha256(self.en).hexdigest(), "key": 1, "record_index": 124,
                       "text_start": start, "text_end": start + len(b" Name 1 ")},
        })
        self.assertEqual(lookup(IDENTITY | {"key": 2})["text"], " Name 2 ")
        spans = set()
        for key in (*range(3, 73), *range(200, 242)):
            result = lookup({"key": key, "japanese_text": f"{NAME}{key}"})
            source = result["source"]
            start, end = source["text_start"], source["text_end"]
            self.assertEqual(source["key"], key)
            self.assertEqual(result["text"], f" Name {key if key != 4 else 3} ")
            self.assertEqual(self.en[start:end].decode(), result["text"])
            spans.add((start, end))
        self.assertEqual(len(spans), 112)

    def test_no_text_search_normalization_or_partial_identity(self):
        lookup = quest.open_quest(self.image)
        for invalid in (None, {}, {"key": 1}, {"japanese_text": NAME}, IDENTITY | {"extra": True},
                        *(IDENTITY | {"key": key} for key in (False, True, 1.0, "1", None, 3, 73, 242)),
                        *(IDENTITY | {"japanese_text": text} for text in
                          (NAME[:-1], NAME + " ", NAME.replace("か\u3099", "が"), NAME + "#911c", "Requester", ""))):
            with self.subTest(identity=invalid):
                self.assertEqual(lookup(invalid)["state"], "unavailable")

    def test_rejects_damaged_framing_duplicate_keys_and_unqualified_length_exceptions(self):
        for english, raw in ((False, self.jp), (True, self.en)):
            def replace(key, **fields):
                return raw.replace(record(key, english), record(key, english, **fields))

            changed = [
                raw[:5], raw[:-1], raw + b"\0", raw.replace(b"QSText", b"OtherX", 1),
                raw.replace(record(2, english), record(1, english)),
                raw.replace(record(1, english), record(73, english)),
                replace(1, title=b""), replace(1, title=b"first\0second"), replace(1, title=b"\xff"),
                raw.replace(b"Requester", b"\xfe" * 9, 1), replace(1, flags=1), replace(200, flags=8),
                replace(1, delta=4), replace(200, delta=0 if english else 4), replace(241, delta=2),
            ]
            for index, damaged in enumerate(changed):
                with self.subTest(english=english, damage=index), self.assertRaises(local.Unavailable):
                    quest._titles(damaged, english=english)

    def test_rejects_conflicting_paired_metadata_even_with_matching_fingerprints(self):
        for row in (record(1, True, flags=2), record(2, True, trailer=bytes(13))):
            key, = struct.unpack_from("<H", row, len(b"QSTitle\0") + 2)
            self.install(self.jp, self.en.replace(record(key, True), row))
            with self.assertRaisesRegex(ProviderUnavailable, "quest-table-pair-mismatch"):
                quest.open_quest(self.image)

    def test_fingerprints_and_freshness_cover_both_resources_and_the_executable(self):
        with self.assertRaisesRegex(ProviderUnavailable, "invalid-executable-path"):
            quest.open_quest(self.image.with_name("other.exe"))
        for path in (self.image, self.game / JP, self.game / EN):
            with self.subTest(file=path.name):
                original = path.read_bytes()
                path.write_bytes(original[:-1] + bytes((original[-1] ^ 1,)))
                with self.assertRaisesRegex(ProviderUnavailable, "fingerprint"):
                    quest.open_quest(self.image)
                path.write_bytes(original)
                lookup = quest.open_quest(self.image)
                stamp = path.stat()
                os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns - 2_000_000_000))
                self.assertEqual(lookup(IDENTITY)["state"], "unavailable")
                path.unlink()
                self.assertEqual(lookup(IDENTITY)["reason"], "installed-file-unavailable")
                with self.assertRaisesRegex(ProviderUnavailable, "unavailable"):
                    quest.open_quest(self.image)
                path.write_bytes(original)
