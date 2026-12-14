import gzip
import json
from hashlib import sha256
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shizuru.engines.phyre.sen3 import sen3_localization as local
from shizuru.engines.phyre.sen3.sen3_correspondence import Comparison
from shizuru.engines.phyre.sen3.sen3_localization_pages import Unsupported, read_pages, selected_page
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder, _compare, _page_rows, _write_index
from shizuru.engines.phyre.sen3.sen3_script import Script
from shizuru.engines.phyre.sen3.sen3_translation import open_official_english
from shizuru.translation import ProviderUnavailable
from collections import Counter


JP = b"\x22\x01\x00Japanese opening\x02\x03Japanese sequel\x02\x00"
EN = b"\x22\x01\x00Official rewrite\x02\x03Only the second page\x02\x00"
PC = 64
RESOURCE = "scena/dat/test.dat"


def voice(key, text):
    return b"\x11" + struct.pack("<I", key) + text


def talk(*pages):
    return b"\x22\x01\x00" + b"\x03".join(p + b"\x02" for p in pages) + b"\0"


def script(code):
    header = struct.pack("<8I", 32, 32, 36, 4, 40, 1, PC, 0xABCDEF00)
    return (header + b"test"[:3] + b"\0" + struct.pack("<IH", PC, 42) + b"Main\0").ljust(PC, b"\0") + code


def sha(data):
    return sha256(data).hexdigest()


class FixtureDecoder:
    """Supply known instruction extents for synthetic script preparation only."""

    def bind(self, data):
        def decode(pc, end):
            opcode = data[pc]
            if opcode == 0x22:
                return data.index(b"\x02\x00", pc + 3, end) + 2, (), False
            if opcode == 0x01:
                return pc + 1, (), True
            if opcode == 0x26:
                return pc + 1, (), False
            raise Unsupported("fixture-opcode")

        return decode


class ReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.game = Path(temporary.name)
        self.index = self.game / "index.json.gz"
        self.image = self.game / "bin" / "x64" / local.IMAGE_NAME
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b"fixture build")
        self.addCleanup(patch.stopall)
        patch.object(local, "IMAGE_SHA256", sha(b"fixture build")).start()
        self.jp, self.en = local.resource_paths(self.game, RESOURCE)
        for path, raw in ((self.jp, JP), (self.en, EN)):
            path.parent.mkdir(parents=True)
            path.write_bytes(script(raw + b"\x01"))

        jp, en = self.jp.read_bytes(), self.en.read_bytes()
        rows = _compare(Script(jp), Script(en), FixtureDecoder(), Counter())
        self.resources = {RESOURCE: [len(jp), sha(jp), len(en), sha(en), rows]}
        patch.object(local, "MANIFESTS", local.manifest_digests(self.resources)).start()
        self.payload = local.metadata(self.resources)
        _write_index(self.index, self.payload)
        self.identity = {
            "family": "scena", "filename": "test.dat", "executable_sha256": local.IMAGE_SHA256,
            "resource_size": len(jp), "resource_sha256": sha(jp), "pc": PC, "opcode": 0x22,
            "page_start": 0, "page_end": 17, "page_boundary": 2,
        }

    def lookup(self, **overrides):
        return local.OfficialEnglishReader(self.game, self.index).lookup(self.identity | overrides)

    def write_payload(self):
        with gzip.open(self.index, "wt", encoding="utf8") as stream:
            json.dump(self.payload, stream)

    def test_selected_page_only_and_official_rewrite(self):
        first = self.lookup()
        self.assertEqual((first.text, first.method, first.page_method), ("Official rewrite", "inferred", "equal-count"))
        self.assertEqual((first.source.filename, first.source.resource_sha256, first.source.pc),
                         ("data/scripts/scena/dat_en/test.dat", sha(self.en.read_bytes()), PC))
        second = self.lookup(page_start=18, page_end=34)
        self.assertEqual(second.text, "Only the second page")
        self.assertEqual((second.source.page_start, second.source.page_end), (18, 39))

    def test_identity_limits_and_exact_span(self):
        for fields, reason in (
            ({"family": "book"}, "unsupported-resource"),
            ({"filename": "../test.dat"}, "unsupported-resource"),
            ({"filename": "wrong.dat"}, "resource-unmapped"),
            ({"executable_sha256": "0" * 64}, "executable-fingerprint"),
            ({"resource_sha256": "0" * 64}, "loaded-resource-fingerprint"),
            ({"resource_size": 1}, "loaded-resource-fingerprint"),
            ({"pc": PC + 1}, "command-unmapped"),
            ({"pc": True}, "invalid-identity"),
            ({"opcode": 0x24}, "opcode-mismatch"),
            ({"page_boundary": 3}, "unsupported-page-boundary"),
            ({"page_start": 1}, "page-unmapped"),
            ({"page_end": 18}, "page-unmapped"),
        ):
            with self.subTest(fields=fields):
                self.assertEqual(self.lookup(**fields), local.UnavailablePage(reason))

    def test_provider_preserves_current_page_and_provenance(self):
        lookup = open_official_english(self.image, self.index)
        first = lookup(self.identity)
        continuation = lookup(self.identity | {"page_start": 18, "page_end": 34})
        self.assertEqual((first["state"], first["text"], first["method"]), ("available", "Official rewrite", "inferred"))
        self.assertEqual((continuation["text"], continuation["source"]["page_start"]), ("Only the second page", 18))
        self.assertEqual(lookup(self.identity | {"page_end": 34}), {"state": "unavailable", "reason": "page-unmapped"})
        self.index.unlink()
        with self.assertRaisesRegex(ProviderUnavailable, "index-missing"):
            open_official_english(self.image, self.index)

    def test_cached_pair_detects_file_change_and_removal(self):
        reader = local.OfficialEnglishReader(self.game, self.index)
        original = self.en.read_bytes()
        with patch.object(local, "read_snapshot", wraps=local.read_snapshot) as reads:
            self.assertIsInstance(reader.lookup(self.identity), local.OfficialPage)
            self.assertIsInstance(reader.lookup(self.identity), local.OfficialPage)
            self.assertEqual(reads.call_count, 2)
        before = self.en.stat()
        self.en.write_bytes(original.replace(b"Official", b"Modified"))
        os.utime(self.en, ns=(before.st_atime_ns, before.st_mtime_ns + 2_000_000_000))
        self.assertEqual(reader.lookup(self.identity).reason, "installed-resource-fingerprint")
        self.en.write_bytes(original)
        self.assertIsInstance(reader.lookup(self.identity), local.OfficialPage)
        self.jp.unlink()
        self.assertEqual(reader.lookup(self.identity).reason, "installed-file-unavailable")

    def test_executable_must_match_installed_build(self):
        reader = local.OfficialEnglishReader(self.game, self.index)
        self.image.write_bytes(b"Different executable")
        self.assertEqual(reader.lookup(self.identity).reason, "executable-changed")
        with self.assertRaisesRegex(local.Unavailable, "executable-fingerprint"):
            local.OfficialEnglishReader(self.game, self.index)

    def test_stale_or_invalid_index(self):
        for field, value, reason in (
            ("version", True, "index-version"),
            ("reader", "old", "index-version"),
            ("decoder", "old", "index-version"),
            ("policy", "old", "index-version"),
            ("executable", "0" * 64, "index-executable-fingerprint"),
            ("resources", {}, "index-resource-manifest"),
            ("resources", {RESOURCE: []}, "index-malformed-or-unreadable"),
        ):
            with self.subTest(field=field, value=value):
                original = self.payload[field]
                self.payload[field] = value
                self.write_payload()
                with self.assertRaisesRegex(local.Unavailable, reason):
                    local.OfficialEnglishReader(self.game, self.index)
                self.payload[field] = original
        self.index.write_bytes(b"\x1f\x8b")
        with self.assertRaisesRegex(local.Unavailable, "index-malformed"):
            local.OfficialEnglishReader(self.game, self.index)
        self.index.unlink()
        with self.assertRaisesRegex(local.Unavailable, "index-missing"):
            local.OfficialEnglishReader(self.game, self.index)

    def test_valid_index_shape_with_inexact_english_boundary(self):
        mapping = self.resources[RESOURCE][4][str(PC)][4][0]
        mapping[3] -= 1
        self.write_payload()
        self.assertEqual(self.lookup().reason, "invalid-installed-page-span")

    def test_valid_first_page_does_not_decode_later_page(self):
        record = talk(b"first", b"second\x10\xff")
        data = script(record)
        self.assertEqual(selected_page(data, PC, len(record), 0, 6).text, "first")
        with self.assertRaises(Unsupported):
            selected_page(data, PC, len(record), 7, len(record) - 4)

    def test_existing_reader_revision_stays_usable(self):
        self.payload["reader"] = "cs3-narrow-page-1"
        self.write_payload()
        self.assertEqual(self.lookup().text, "Official rewrite")

    def test_preparation_and_lookup_for_terminal_system_frames(self):
        for jp, en, expected in (
            (b"\x0bSource\x06", b"\x0bOfficial line\x06", "Official line"),
            (b"\x0cJP #1Cfirst\x01#3Cfollowed #1Cby this\x06",
             b"\x0cOfficial first\x01Official second\x06", "Official first\nOfficial second"),
            (b"\x0cJP #1Cfirst\x01#3Cfollowed #1Cby this\x06",
             b"\x0cBefore #1Cafter\x01#3CMore #1Cwords\x06", "Before #1Cafter\n#3CMore #1Cwords"),
        ):
            with self.subTest(expected=expected):
                jp_record, en_record = (b"\x22\xff\xff" + body + b"\x02\0" for body in (jp, en))
                jp_data, en_data = (script(record + b"\x01") for record in (jp_record, en_record))
                self.jp.write_bytes(jp_data)
                self.en.write_bytes(en_data)
                rows = _compare(Script(jp_data), Script(en_data), FixtureDecoder(), Counter())
                self.assertEqual(rows[str(PC)][4], [[0, len(jp) + 1, 0, len(en) + 1, "single"]])
                self.resources[RESOURCE] = [len(jp_data), sha(jp_data), len(en_data), sha(en_data), rows]
                self.write_payload()
                with patch.object(local, "MANIFESTS", local.manifest_digests(self.resources)):
                    outcome = self.lookup(resource_size=len(jp_data), resource_sha256=sha(jp_data),
                                          page_end=len(jp) + 1)
                    self.assertIsInstance(outcome, local.OfficialPage)
                    self.assertEqual(outcome.text, expected)
                    self.assertEqual((outcome.source.resource_sha256, outcome.source.page_start,
                                      outcome.source.page_end, outcome.source.page_boundary),
                                     (sha(en_data), 0, len(en) + 1, 2))
                    self.assertEqual(self.lookup(resource_size=len(jp_data), resource_sha256=sha(jp_data),
                                                 page_end=len(jp)), local.UnavailablePage("page-unmapped"))


class CorrespondenceTests(unittest.TestCase):
    def test_page_policies(self):
        for jp, en, methods in (
            (talk(b"JP"), talk(b"EN"), ["single"]),
            (talk(voice(7, b"JP"), b"JP2"), talk(voice(7, b"EN"), b"EN2"), ["anchored", "equal-count"]),
            (talk(b"First", b"Second"), talk(b"Second", b"First"), []),
            (talk(voice(7, b"JP"), b"Later"), talk(b"EN", voice(7, b"Earlier")), []),
            (talk(b"JP", b"JP2"), talk(b"Combined"), []),
            (talk(b"JP"), talk(b"EN", b"Split"), []),
        ):
            with self.subTest(methods=methods):
                self.assertEqual([row[-1] for row in _page_rows(jp, en, Counter())], methods)

    def test_repeated_indistinguishable_dialogue_abstains(self):
        a, b = (Script(script(talk(a) + b"\x26" + talk(a) + b"\x01")) for a in (b"JP", b"EN"))
        decoder = FixtureDecoder()
        left, right = (s.function(0, decoder.bind(s.data)) for s in (a, b))
        comparison = Comparison(left, right)
        for key in left.talks:
            self.assertEqual(comparison.counterpart(key), (None, "indistinguishable-command"))

    def test_missing_decoder_is_explicit(self):
        with self.assertRaisesRegex(local.Unavailable, "decoder-unavailable"):
            SenScriptsDecoder(Path("missing-decoder.dll"))

    def test_unverified_terminal_system_frames_are_unreadable(self):
        for header, body in (
            (b"\x22\x01\0", b"\x0bVoice owner\x06"),
            (b"\x24\xff\xff\0\0\0\0", b"\x0bOther opcode\x06"),
            (b"\x22\xff\xff", b"\x0bWrapped\x01body\x06"),
            (b"\x22\xff\xff", b"\x0bExtra#1Chash\x06"),
            (b"\x22\xff\xff", b"\x0cMissing\x01tail"),
            (b"\x22\xff\xff", b"\x0bInline\x06control\x06"),
            (b"\x22\xff\xff", b"\x0bDouble tail\x06\x06"),
            (b"\x22\xff\xff", b"\x0b" + voice(1, b"Extra control\x06")),
            (b"\x22\xff\xff", b"\x0bFirst\x02\x03Later\x06"),
            (b"\x22\xff\xff", b"\x0cFirst\x01    \x06"),
            (b"\x22\xff\xff", b"\x0cFirst\x01Second\x01Third\x06"),
            (b"\x22\xff\xff", b"\x0cFirst#1Ccolor\x01#3CSecond\x06"),
            (b"\x22\xff\xff", b"\x0cFirst#1Ccolor\x01#3CSecond#2Cother\x06"),
            (b"\x22\xff\xff", b"\x0b\xff\x06"),
        ):
            with self.subTest(header=header, body=body):
                self.assertIsNone(read_pages(header + body + b"\x02\0"))


if __name__ == "__main__":
    unittest.main()
