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
from shizuru.engines.phyre.sen3.sen3_localization_items import item_names
from shizuru.engines.phyre.sen3.sen3_localization_pages import Unsupported, read_pages, selected_page, selected_system_page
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


def system_talk(*pages):
    return b"\x22\xff\xff" + b"\x03".join(p + b"\x02" for p in pages) + b"\0"


def item(key, literal):
    return b"\x0c\x10" + struct.pack("<H", key) + b"\x07" + literal


def table(records):
    counts = Counter(tag for tag, _, _ in records)
    result = struct.pack("<HI", len(records), 2)
    for tag in (b"item", b"item_q"):
        result += tag + b"\0" + struct.pack("<I", counts[tag])
    for tag, key, name in records:
        payload = struct.pack("<H", key) + b"\0\0flags\0" + bytes(127) + name + b"\0description\0"
        result += tag + b"\0" + struct.pack("<H", len(payload)) + payload
    return result


ITEM_JP = system_talk(item(0x100c, b" source") + b"\x01" + item(9, b" source 2") + b"\x06")
ITEM_EN = system_talk(b"Received\x01" + item(0x100c, b" first, ") + b"\x01 " + item(9, b" second!") + b"\x06")


QUEST_JP = system_talk(b"\x0c" + "クエスト".encode() + b"\x07" + "開始".encode() + b"\x06")
QUEST_EN = system_talk(b"\x0c#3COfficial quest#0C\x06")
VOICED_JP = system_talk(b"\x07" + voice(0x0302, b"#T#8C#800WJP"),
                       voice(0x0102, b"#8C#800WJP second\x01row"))
VOICED_EN = system_talk(b"\x07" + voice(0x0302, b"#T#8C#800W#8CFirst\x01middle\x01last"),
                       voice(0x0102, b"#8C#800W#8CSecond\x01line"))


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
        self.payload["policy"] = "independent-17-guarded-equal-count-1"
        for revision in ("cs3-narrow-page-1", "cs3-narrow-page-2", "cs3-narrow-page-3", "cs3-narrow-page-4"):
            with self.subTest(revision=revision):
                self.payload["reader"] = revision
                self.write_payload()
                self.assertEqual(self.lookup().text, "Official rewrite")

    def test_reader_and_policy_revisions_must_match(self):
        for reader, policy in (
            ("cs3-narrow-page-4", "independent-17-guarded-equal-count-2"),
            ("cs3-narrow-page-5", "independent-17-guarded-equal-count-1"),
        ):
            with self.subTest(reader=reader, policy=policy):
                self.payload.update(reader=reader, policy=policy)
                self.write_payload()
                with self.assertRaisesRegex(local.Unavailable, "index-version"):
                    local.OfficialEnglishReader(self.game, self.index)

    def test_item_notices_use_selected_official_names_and_independent_spans(self):
        names = table([(b"item", 0x100c, b"First name"), (b"item", 9, b"Second name"), (b"item_q", 10, b"Unsupported")])
        table_path = self.game / "data" / "text" / "dat_en" / "t_item_en.tbl"
        table_path.parent.mkdir(parents=True)
        table_path.write_bytes(names)
        jp_data, en_data = (script(record + b"\x01") for record in (ITEM_JP, ITEM_EN))
        self.jp.write_bytes(jp_data)
        self.en.write_bytes(en_data)
        rows = _compare(Script(jp_data), Script(en_data), FixtureDecoder(), Counter(), known_items={0x100c, 9})
        j_end, e_end = len(ITEM_JP) - 4, len(ITEM_EN) - 4
        self.assertEqual(rows[str(PC)][4], [[0, j_end, 0, e_end, "single"]])
        self.resources[RESOURCE] = [len(jp_data), sha(jp_data), len(en_data), sha(en_data), rows]
        self.write_payload()
        with patch.object(local, "MANIFESTS", local.manifest_digests(self.resources)), patch.object(local, "ITEM_TABLE_SHA256", sha(names)):
            reader = local.OfficialEnglishReader(self.game, self.index)
            identity = self.identity | {"resource_size": len(jp_data), "resource_sha256": sha(jp_data), "page_end": j_end}
            actual = reader.lookup(identity)
            self.assertIsInstance(actual, local.OfficialPage)
            self.assertEqual((actual.text, actual.method, actual.page_method),
                             ("Received\nFirst name first, \n Second name second!", "conservative", "single"))
            self.assertEqual((actual.source.pc, actual.source.page_start, actual.source.page_end,
                              actual.source.resource_sha256, actual.source.page_boundary),
                             (PC, 0, e_end, sha(en_data), 2))
            self.assertEqual(reader.lookup(identity | {"page_end": j_end - 1}).reason, "page-unmapped")
            # A cached script pair cannot make the changed item table authoritative.
            table_path.write_bytes(names.replace(b"First name", b"Other name"))
            self.assertEqual(reader.lookup(identity).reason, "item-table-fingerprint")
            table_path.unlink()
            self.assertEqual(reader.lookup(identity).reason, "item-table-unavailable")
            table_path.write_bytes(names)
            self.assertEqual(reader.lookup(identity), actual)
            rows[str(PC)][4][0][3] -= 1
            self.write_payload()
            self.assertEqual(self.lookup(resource_size=len(jp_data), resource_sha256=sha(jp_data), page_end=j_end).reason,
                             "invalid-installed-page-span")

    def test_ambiguous_or_missing_item_names_are_withheld(self):
        names = table([(b"item", 0x100c, b"First"), (b"item", 9, b"One"), (b"item", 9, b"Two"),
                       (b"item_q", 8, b"Unsupported"), (b"item", 9998, b"Dynamic")])
        self.assertEqual(item_names(names), {0x100c: "First"})
        self.assertEqual(_page_rows(ITEM_JP, ITEM_EN, Counter(), known_items=item_names(names)), [])
        for malformed in (names[:-1], names + b"\0", names.replace(b"First", b"#1Cxx"),
                          names.replace(b"First", b"\xffirst"), names[:6] + b"item_q\0" + names[11:]):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                item_names(malformed)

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

    def test_qualified_system_pages_keep_exact_spans_and_projection(self):
        for jp, en, jp_texts, en_texts, method, expected_rows in (
            (QUEST_JP, QUEST_EN, ["クエスト開始"], ["#3COfficial quest#0C"], "single",
             [[0, 22, 0, 23, "single"]]),
            (VOICED_JP, VOICED_EN, ["#T#8C#800WJP", "#8C#800WJP second\nrow"],
             ["#T#8C#800W#8CFirst\nmiddle\nlast", "#8C#800W#8CSecond\nline"], "anchored",
             [[0, 19, 0, 37, "anchored"], [20, 47, 38, 66, "anchored"]]),
        ):
            with self.subTest(method=method):
                self.assertEqual([page.text for page in read_pages(jp)], jp_texts)
                self.assertEqual([page.text for page in read_pages(en)], en_texts)
                jp_data, en_data = (script(record + b"\x01") for record in (jp, en))
                self.jp.write_bytes(jp_data)
                self.en.write_bytes(en_data)
                rows = _compare(Script(jp_data), Script(en_data), FixtureDecoder(), Counter())
                self.assertEqual(rows[str(PC)][4], expected_rows)
                self.resources[RESOURCE] = [len(jp_data), sha(jp_data), len(en_data), sha(en_data), rows]
                self.write_payload()
                with patch.object(local, "MANIFESTS", local.manifest_digests(self.resources)):
                    reader = local.OfficialEnglishReader(self.game, self.index)
                    identity = self.identity | {"resource_size": len(jp_data), "resource_sha256": sha(jp_data)}
                    # Resolve the continuation independently before the first page.
                    for mapping, expected in reversed(list(zip(expected_rows, en_texts))):
                        j_start, j_end, e_start, e_end, _ = mapping
                        current = identity | {"page_start": j_start, "page_end": j_end}
                        result = reader.lookup(current)
                        self.assertIsInstance(result, local.OfficialPage)
                        self.assertEqual((result.text, result.page_method, result.method),
                                         (expected, method, "conservative"))
                        self.assertEqual((result.source.pc, result.source.page_start, result.source.page_end,
                                          result.source.resource_sha256, result.source.page_boundary),
                                         (PC, e_start, e_end, sha(en_data), 2))
                        self.assertEqual(reader.lookup(current | {"page_end": j_end - 1}),
                                         local.UnavailablePage("page-unmapped"))
                    if method == "anchored":
                        # A shape-valid index cannot cross-map a first page to its continuation.
                        j_start, j_end, _, _, _ = expected_rows[0]
                        _, _, e_start, e_end, _ = expected_rows[1]
                        rows[str(PC)][4] = [[j_start, j_end, e_start, e_end, "anchored"]]
                        self.write_payload()
                        self.assertEqual(self.lookup(resource_size=len(jp_data), resource_sha256=sha(jp_data),
                                                     page_start=j_start, page_end=j_end),
                                         local.UnavailablePage("invalid-installed-page-span"))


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

    def test_repeated_indistinguishable_quest_starts_abstain(self):
        jp, en = (Script(script(record + b"\x26" + record + b"\x01"))
                  for record in (QUEST_JP, QUEST_EN))
        self.assertEqual(_compare(jp, en, FixtureDecoder(), Counter()), {})

    def test_item_notice_requires_complete_frames_and_exact_ordered_direct_ids(self):
        known_items = {2, 9, 0x100c, 9998}
        first = system_talk(item(2, b" source\x06"))
        first_en = system_talk(b"Received " + item(2, b" official\x06"))
        self.assertEqual(_page_rows(first, first_en, Counter(), known_items),
                         [[0, len(first) - 4, 0, len(first_en) - 4, "single"]])
        self.assertEqual(_page_rows(ITEM_JP, ITEM_EN, Counter(), known_items)[0][-1], "single")
        for jp, en in (
            (first, system_talk(item(9, b" official\x06"))),
            (first.replace(b"\x22\xff\xff", b"\x22\xff\x00"), first_en),
            (first.replace(b"\x0c\x10", b"\x10"), first_en),
            (first.replace(b"\x07", b"\x08"), first_en),
            (first.replace(b" source", b" "), first_en),
            (first.replace(b" source", b"\xff"), first_en),
            (first.replace(b" source", b"#1Ctext"), first_en),
            (first.replace(b" source", b" source\x01"), first_en),
            (first.replace(b"\x06\x02", b"\x02"), first_en),
            (first[:-1], first_en),
            (first + b"\x00", first_en),
            (first_en, first),  # The source requires the stricter JP row layout.
            (first, first_en.replace(b"Received ", b"#3CReceived ")),
            (first, first_en.replace(b" official", b"")),
            (first, first_en.replace(b" official", b"\x01new row")),
            (first, first_en.replace(b" official", b"\x02\x03another page")),
            (first, system_talk(b"\x0bOrdinary\x06")),
            (ITEM_JP, system_talk(item(9, b" first\x01") + item(0x100c, b" second\x06"))),
            (ITEM_JP, ITEM_EN.replace(item(9, b" second!"), item(0x100c, b" second!"))),
            (system_talk(item(9998, b" source\x06")), system_talk(item(9998, b" official\x06"))),
        ):
            with self.subTest(jp=jp, en=en):
                self.assertEqual(_page_rows(jp, en, Counter(), known_items), [])

    def test_item_page_cannot_project_without_verified_names(self):
        row, = _page_rows(ITEM_JP, ITEM_EN, Counter(), known_items={0x100c, 9})
        jp_span, en_span, method = tuple(row[:2]), tuple(row[2:4]), row[-1]
        with self.assertRaises(Unsupported):
            selected_system_page(ITEM_JP, ITEM_EN, jp_span, en_span, method)
        with self.assertRaisesRegex(ValueError, "item-name-unavailable"):
            selected_system_page(ITEM_JP, ITEM_EN, jp_span, en_span, method, load_item_names=lambda: {9: "Second"})
        self.assertEqual(read_pages(ITEM_JP)[0].text, "")

    def test_asymmetric_or_malformed_quest_start_frames_abstain(self):
        for jp, en in (
            (QUEST_JP, QUEST_JP),
            (QUEST_EN, QUEST_EN),
            (QUEST_JP, system_talk(b"\x0cOrdinary first\x01second\x06")),
            (QUEST_JP.replace(b"\x22\xff\xff", b"\x22\x00\xff"), QUEST_EN),
            (QUEST_JP.replace(b"\x07", b"\x08"), QUEST_EN),
            (QUEST_JP.replace(b"\x07", b"\x07\x07"), QUEST_EN),
            (QUEST_JP.replace(b"\x07", b"\x07#3C"), QUEST_EN),
            (QUEST_JP.replace(b"\x06", b"\x06\x06"), QUEST_EN),
            (QUEST_JP + b"\x00", QUEST_EN),
            (QUEST_JP, QUEST_EN.replace(b"#0C", b"#1C")),
            (QUEST_JP, QUEST_EN.replace(b"Official", b"Off\x01icial")),
            (QUEST_JP, QUEST_EN.replace(b"Official quest", b"\xff")),
            (system_talk(b"\x0c \x07title\x06"), QUEST_EN),
        ):
            with self.subTest(jp=jp, en=en):
                self.assertEqual(_page_rows(jp, en, Counter()), [])

    def test_voiced_frames_require_exact_roles_and_ordered_unique_voice_keys(self):
        jp_first = system_talk(b"\x07" + voice(0x0302, b"#T#8C#800WJP"))
        en_first = system_talk(b"\x07" + voice(0x0302, b"#T#8C#800W#8CEN"))
        self.assertEqual(_page_rows(jp_first, en_first, Counter())[0][-1], "single")
        for jp, en in (
            (VOICED_JP, VOICED_JP),
            (VOICED_JP, en_first),
            (VOICED_JP, VOICED_EN.replace(b"#800W#8C", b"#800W")),
            (VOICED_JP, VOICED_EN.replace(b"#800W#8C", b"#800W#8C#8C")),
            (VOICED_JP, VOICED_EN.replace(b"#8CSecond", b"#8C#TSecond")),
            (VOICED_JP, VOICED_EN.replace(b"\x03\x11", b"\x03\x07\x11")),
            (VOICED_JP, VOICED_EN.replace(b"\x03\x11", b"\x04\x11")),
            (VOICED_JP, VOICED_EN.replace(b"\x02\x00", b"\x08\x00")),
            (VOICED_JP, VOICED_EN.replace(b"\x07\x11", b"\x11", 1)),
            (VOICED_JP, VOICED_EN.replace(b"\x22\xff\xff", b"\x22\x00\xff")),
            (VOICED_JP, VOICED_EN.replace(voice(0x0102, b""), voice(0x0103, b""))),
            (jp_first, en_first.replace(voice(0x0302, b""), voice(0, b""))),
            (VOICED_JP, VOICED_EN.replace(voice(0x0102, b""), voice(0x1000102, b""))),
            (VOICED_JP.replace(voice(0x0102, b""), voice(0x0302, b"")),
             VOICED_EN.replace(voice(0x0102, b""), voice(0x0302, b""))),
            (VOICED_JP.replace(b"JP second\x01row", b"JP\x01second\x01row"), VOICED_EN),
            (VOICED_JP, VOICED_EN.replace(b"middle\x01last", b"middle\x01extra\x01last")),
            (VOICED_JP, VOICED_EN.replace(b"middle", b"")),
            (VOICED_JP, VOICED_EN.replace(b"middle", b"   ")),
        ):
            with self.subTest(jp=jp, en=en):
                self.assertEqual(_page_rows(jp, en, Counter()), [])

    def test_voiced_runtime_checks_frames_without_decoding_future_text(self):
        first, second = _page_rows(VOICED_JP, VOICED_EN, Counter())
        en = VOICED_EN.replace(b"Second", b"\xffecond")
        page = selected_system_page(VOICED_JP, en, tuple(first[:2]), tuple(first[2:4]), first[-1])
        self.assertEqual(page.text, "#T#8C#800W#8CFirst\nmiddle\nlast")
        with self.assertRaises(UnicodeDecodeError):
            selected_system_page(VOICED_JP, en, tuple(second[:2]), tuple(second[2:4]), second[-1])
        for malformed in (
            VOICED_EN.replace(b"Second", b"\x10econd"),
            VOICED_EN.replace(voice(0x0102, b""), voice(0x0103, b"")),
        ):
            with self.subTest(malformed=malformed), self.assertRaises(Unsupported):
                selected_system_page(VOICED_JP, malformed, tuple(first[:2]), tuple(first[2:4]), first[-1])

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
