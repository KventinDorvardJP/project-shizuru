"""#71 regressions. Opt in to the read-only installed checks with SHIZURU_CS3_TEST_GAME.

Run with ``python -B -m unittest tests.test_sen3_t0010``. For installed checks,
set SHIZURU_CS3_TEST_GAME to the installation and optionally
SHIZURU_CS3_TEST_DECODER to the pinned bridge DLL. No game files are written.
"""

from collections import Counter
import gzip
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shizuru.engines.phyre.sen3 import sen3_localization as local, sen3_t0010 as target
from shizuru.engines.phyre.sen3.sen3_localization_pages import Unsupported
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder, _compare, _write_index
from shizuru.engines.phyre.sen3.sen3_script import Script
from tests.test_sen3_localization import PC, script


RESOURCE = "scena/dat/t0010.dat"
COMMAND_METHOD = "verified-position-selector"
HEADER = bytes.fromhex("24 03 00 00 00 00 00")
CUE = b"#E_0#M_A#B_0"


def record(*parts, header=HEADER):
    return header + b"\x02\x03".join(parts) + b"\x02\x00"


def mapping(*pairs):
    """Derive half-open spans independently from the supplied page bodies."""
    result = []
    js = es = 0
    for jp, en in pairs:
        je, ee = js + len(jp) + 1, es + len(en) + 1
        result.append([js, je, es, ee, "single" if len(pairs) == 1 else "equal-count"])
        js, es = je + 1, ee + 1
    return result


def digest(raw):
    return sha256(raw).hexdigest()


class PageEvidenceTests(unittest.TestCase):
    def test_singleton_and_continuation_preserve_raw_spans(self):
        jp = "省略された文。".encode()
        en = b"Official rewrite\x01with a break."
        self.assertEqual(target.page_rows(record(jp), record(en)), mapping((jp, en)))
        first = b"#0T" + jp
        other = b"#0T" + en
        sequel = CUE + "漢字#2Rかんじ#。".encode()
        rewrite = CUE + b"Different wording."
        self.assertEqual(target.page_rows(record(first, sequel), record(other, rewrite)),
                         mapping((first, other), (sequel, rewrite)))

    def test_control_and_framing_negatives_without_fingerprints(self):
        jp = record(b"#0Topening", CUE + b"continuation")
        first, second = b"#0Tfirst", CUE + b"second"
        en = record(first, second)
        cases = {
            "merge": record(first + b"second"),
            "split": record(first, b"extra", second),
            "reverse": record(second, first),
            "removed cue": record(first, b"second"),
            "moved cue": record(CUE + first, b"second"),
            "duplicated cue": record(first, CUE + second),
            "different cue": record(first, second.replace(b"#E_0", b"#E_8")),
            "opening control": record(b"first", second),
            "broken separator": en.replace(b"\x02\x03", b"\x02\x04"),
            "broken end": en[:-2] + b"\x01\x00",
            "trailing bytes": en + b"\x00",
            "invalid utf8": record(first, CUE + b"\xff"),
            "voice": record(first, CUE + b"\x11\x01\x00\x00\x00second"),
            "empty continuation": record(first, CUE),
            "empty authored row": record(first, CUE + b"second\x01\x01last"),
            "different header": record(first, second, header=HEADER[:1] + b"\x04" + HEADER[2:]),
        }
        for label, altered in cases.items():
            with self.subTest(label=label), self.assertRaises(Unsupported):
                target.page_rows(jp, altered)
        with self.assertRaises(Unsupported):
            target.page_rows(record(b"singleton"), record(b"first", CUE + b"second"))

    def test_context_uses_unique_two_sided_instruction_keys(self):
        before, after1, after2 = b"\x3c\x01", b"\x3c\x03", b"\x3c\x04"
        talk = record(b"same header")
        # The three nearest instruction slots on both sides can be identical.
        # Skip the localized name, position and wait operations to distinguish
        # the commands using full surrounding instruction bytes.
        ignored_before = [b"\x23\x01", b"\x27\x00\x03\x00", before]
        ignored_after = [b"\x26", b"\x27\x00\x03\x00", b"\x23\x01"]
        trace = list(enumerate(ignored_before + [talk] + ignored_after + [after1]
                               + ignored_before + [talk] + ignored_after + [after2], 200))
        self.assertEqual(target._contexts(trace), {(before, after1): 203, (before, after2): 211})
        repeated = trace[:-1] + [(trace[-1][0], after1)]
        with self.assertRaises(Unsupported):
            target._contexts(repeated)


class ReaderProvenanceTests(unittest.TestCase):
    def test_v5_independent_current_page_with_separate_provenance(self):
        jp_parts = (b"#0TJapanese first", CUE + b"Japanese second")
        en_parts = (b"#0TRewritten", CUE + b"Official words\x01next line")
        jp, en = record(*jp_parts), record(*en_parts)
        data_jp, data_en = script(jp + b"\x01"), script(en + b"\x01")
        rows = {str(PC): [len(jp), PC, len(en), COMMAND_METHOD, target.page_rows(jp, en)]}
        resources = {RESOURCE: [len(data_jp), digest(data_jp), len(data_en), digest(data_en), rows]}
        with TemporaryDirectory() as temporary:
            game = Path(temporary)
            for data, path in zip((data_jp, data_en), local.resource_paths(game, RESOURCE)):
                path.parent.mkdir(parents=True)
                path.write_bytes(data)
            image = game / "bin" / "x64" / local.IMAGE_NAME
            image.parent.mkdir(parents=True)
            image.write_bytes(b"fixture build")
            with patch.object(local, "IMAGE_SHA256", digest(b"fixture build")), \
                    patch.object(local, "MANIFESTS", local.manifest_digests(resources)):
                index = game / "index.json.gz"
                payload = local.metadata(resources)
                self.assertEqual(payload["reader"], "cs3-narrow-page-5")
                self.assertEqual(payload["policy"], "independent-17-guarded-equal-count-2")
                _write_index(index, payload)
                reader = local.OfficialEnglishReader(game, index)
                identity = {
                    "family": "scena", "filename": "t0010.dat", "pc": PC, "opcode": 0x24,
                    "executable_sha256": local.IMAGE_SHA256, "resource_sha256": digest(data_jp),
                    "resource_size": len(data_jp), "page_boundary": 2,
                }
                # The continuation works as the reader's very first request.
                for row, expected in reversed(list(zip(mapping(*zip(jp_parts, en_parts)), en_parts))):
                    js, je, es, ee, method = row
                    current = identity | {"page_start": js, "page_end": je}
                    source = local.Source("data/scripts/scena/dat_en/t0010.dat", local.IMAGE_SHA256,
                                          digest(data_en), len(data_en), PC, 0x24, es, ee, 2)
                    self.assertEqual(reader.lookup(current),
                                     local.OfficialPage(expected.decode().replace("\x01", "\n"),
                                                        "inferred", COMMAND_METHOD, method, source))
                    self.assertEqual(reader.lookup(current | {"page_end": je + 1}),
                                     local.UnavailablePage("page-unmapped"))
                self.assertEqual(local.load_index(index), resources)
                # The method belongs to one resource and only the approved
                # singleton or inferred-continuation page policies.
                with patch.object(local, "MANIFESTS", local.manifest_digests({"scena/dat/test.dat": resources[RESOURCE]})):
                    with self.assertRaises(local.Unavailable):
                        _write_index(index, local.metadata({"scena/dat/test.dat": resources[RESOURCE]}))
                pages = rows[str(PC)][4]
                pages[0][4] = "anchored"
                with self.assertRaises(local.Unavailable):
                    _write_index(index, payload)
                pages[0][4] = "equal-count"
                # Earlier readers cannot claim the new command provenance.
                for revision in (1, 2, 3, 4):
                    payload.update(reader=f"cs3-narrow-page-{revision}", policy="independent-17-guarded-equal-count-1")
                    with gzip.open(index, "wt", encoding="utf-8") as stream:
                        json.dump(payload, stream)
                    with self.subTest(revision=revision), self.assertRaises(local.Unavailable):
                        local.load_index(index)


# Reviewed #70 PCs and page ends, independent of production locator constants.
# The optional third/fourth ends identify the continuation after the 03 separator.
LOCATORS = (
    (0x4db90, 0x485ac, 83, 54, 188, 145),
    (0x4dc94, 0x48685, 53, 50),
    (0x4dcfb, 0x486ec, 98, 87),
    (0x4de2d, 0x48813, 65, 66),
    (0x4ded1, 0x488b6, 86, 51, 197, 137),
    (0x4dfbd, 0x48966, 43, 45, 136, 114),
    (0x4e07a, 0x48a0b, 34, 34, 133, 133),
    (0x4e126, 0x48ab7, 37, 29),
    (0x4e2b7, 0x48c58, 93, 54),
    (0x4e33b, 0x48cb5, 108, 100, 228, 209),
    (0x4e454, 0x48dd3, 49, 36, 148, 138),
    (0x4e50f, 0x48e84, 80, 64, 183, 175),
    (0x4e5fd, 0x48f82, 40, 27),
    (0x4e6e5, 0x4905d, 95, 67),
    (0x4e779, 0x490d3, 135, 74, 240, 174),
    (0x4e895, 0x491ad, 41, 48),
    (0x4e9b0, 0x492e7, 86, 56, 192, 136),
    (0x4ea98, 0x49397, 43, 7),
    (0x4eafa, 0x493d5, 40, 85),
    (0x4ee00, 0x49708, 65, 81),
    (0x4ee71, 0x49789, 68, 44),
    (0x4eeea, 0x497ea, 71, 41),
    (0x4f071, 0x49953, 12, 6),
    (0x4f125, 0x49a01, 86, 83, 183, 162),
    (0x4f385, 0x49c4c, 67, 61),
)
SITES = ((0x4e28b, 0x48c14), (0x4e428, 0x48d8f),
         (0x4e5cf, 0x48f3c), (0x4e984, 0x492a3))


def reviewed_rows():
    result = {}
    for jpc, epc, je, ee, *tail in LOCATORS:
        pages = [[0, je, 0, ee, "single" if not tail else "equal-count"]]
        if tail:
            pages.append([je + 1, tail[0], ee + 1, tail[1], "equal-count"])
        result[str(jpc)] = [pages[-1][1] + 8, epc, pages[-1][3] + 8, COMMAND_METHOD, pages]
    return result


def replace_at(data, pc, replacement):
    return data[:pc] + replacement + data[pc + len(replacement):]


def flip_at(data, pc):
    return replace_at(data, pc, bytes([data[pc] ^ 1]))


@unittest.skipUnless(os.environ.get("SHIZURU_CS3_TEST_GAME"), "set SHIZURU_CS3_TEST_GAME for installed checks")
class InstalledFunctionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = Path(os.environ["SHIZURU_CS3_TEST_GAME"])
        decoder_path = Path(os.environ.get("SHIZURU_CS3_TEST_DECODER", ".local/cs3-decoder/cs3_decoder.dll"))
        local.image_stamp(cls.game)
        cls.jp, cls.en = (Script(path.read_bytes()) for path in local.resource_paths(cls.game, RESOURCE))
        cls.decoder = SenScriptsDecoder(decoder_path)
        cls.expected = reviewed_rows()

    def raw_pairs(self):
        for pc, (jlen, epc, elen, _, _) in self.expected.items():
            pc = int(pc)
            yield pc, epc, self.jp.data[pc:pc + jlen], self.en.data[epc:epc + elen]

    def reject_structure(self, jp=None, en=None):
        # Explicitly bypass qualification. Changed digests cannot hide a weak
        # structural guard, and prove() must fail closed on a mismatched input.
        with self.assertRaises(Unsupported):
            target.prove(self.jp if jp is None else Script(jp), self.en if en is None else Script(en), self.decoder)

    def test_exact_locators_and_preparation_gate(self):
        self.assertTrue(target.qualified(RESOURCE, self.jp, self.en))
        self.assertFalse(target.qualified("talk/dat/t0010.dat", self.jp, self.en))
        with patch.object(local, "IMAGE_SHA256", "0" * 64):
            self.assertFalse(target.qualified(RESOURCE, self.jp, self.en))
        self.assertEqual(target.prove(self.jp, self.en, self.decoder), self.expected)
        baseline = _compare(self.jp, self.en, self.decoder, Counter())
        expanded = _compare(self.jp, self.en, self.decoder, Counter(), resource=RESOURCE)
        self.assertTrue(set(baseline).isdisjoint(self.expected))
        self.assertEqual(expanded, baseline | self.expected)
        self.assertEqual(_compare(self.jp, self.en, self.decoder, Counter(), resource="talk/dat/t0010.dat"), baseline)

    def test_first_decode_failure_withholds_entire_addition(self):
        self.assertTrue(target.qualified(RESOURCE, self.jp, self.en))
        bridge, english = self.decoder, self.en.data

        class FailOnce:
            def __init__(self, site):
                self.site = site
                self.visits = 0

            def bind(self, data):
                actual = bridge.bind(data)

                def decode(pc, end):
                    result = actual(pc, end)
                    if data is english and pc == self.site:
                        self.visits += 1
                        if self.visits == 1:
                            raise Unsupported("simulated-decode-failure")
                    return result

                return decode

        items = frozenset(local.verified_item_names(self.game))
        baseline = _compare(self.jp, self.en, bridge, Counter(), items)
        self.assertEqual(len(baseline), 985)
        # Function 3 is named code outside the target and has no prior mapped
        # rows. A failed walk there removes evidence of no outside entries.
        self.assertTrue(all(self.en.containing(row[1]) != 3 for row in baseline.values()))
        # A transient decode failure must suppress every new row while leaving
        # all previously matched commands and their pages intact.
        for site in (0x48c14, self.en.starts[3]):
            with self.subTest(site=site):
                decoder = FailOnce(site)
                result = _compare(self.jp, self.en, decoder, Counter(), items, resource=RESOURCE)
                self.assertEqual(decoder.visits, 1)
                self.assertTrue(set(self.expected).isdisjoint(result))
                self.assertEqual(result, baseline)

    def test_both_resource_fingerprints_and_unique_function_identity(self):
        # Change a literal independently of the control-flow/locator proof.
        for data, pc, english in ((self.jp.data, 0x4ea98, False), (self.en.data, 0x49397, True)):
            modified = Script(flip_at(data, pc + 7))
            jp, en = (self.jp, modified) if english else (modified, self.en)
            with self.subTest(english=english):
                self.assertFalse(target.qualified(RESOURCE, jp, en))
                rows = _compare(jp, en, self.decoder, Counter(), resource=RESOURCE)
                self.assertTrue(set(self.expected).isdisjoint(rows))

        for original, english in ((self.jp.data, False), (self.en.data, True)):
            # Give function 149 the same name as function 150 in the actual
            # script header, retaining both function extents and all code.
            names_offset = struct.unpack_from("<I", original, 16)[0]
            pointer = original[names_offset + 2 * 150:names_offset + 2 * 151]
            duplicate = replace_at(original, names_offset + 2 * 149, pointer)
            with self.subTest(duplicate_name_in_english=english):
                if english:
                    self.reject_structure(en=duplicate)
                else:
                    self.reject_structure(jp=duplicate)

    def test_all_branch_predicates_position_operands_and_edges(self):
        for jpc, head in SITES:
            for offset in (2, 4, 8):
                with self.subTest(site=head, predicate_byte=offset):
                    self.reject_structure(en=flip_at(self.en.data, head + offset))
            for p, data, english in ((jpc, self.jp.data, False), (head + 14, self.en.data, True),
                                     (head + 27, self.en.data, True)):
                # Both bytes of X and all the unchanged tail operands matter.
                for offset in range(2, 8):
                    with self.subTest(pc=p, english=english, position_byte=offset):
                        changed = flip_at(data, p + offset)
                        if english:
                            self.reject_structure(en=changed)
                        else:
                            self.reject_structure(jp=changed)
            for operand, destination in ((head + 10, head + 35), (head + 23, head + 27)):
                with self.subTest(site=head, branch=operand):
                    self.reject_structure(en=replace_at(self.en.data, operand, struct.pack("<I", destination)))
            for offset in (14, 22, 27, 35):
                destination = struct.pack("<I", head + offset)
                other = next(h for _, h in SITES if h != head)
                with self.subTest(site=head, inside_entry=offset):
                    self.reject_structure(en=replace_at(self.en.data, other + 10, destination))
                with self.subTest(site=head, outside_entry=offset):
                    # Reviewed outside branch operand in function 3 (#70).
                    self.reject_structure(en=replace_at(self.en.data, 0x208a, destination))
            with self.subTest(site=head, outside_unaligned_reference=True):
                # The raw reference check supplements decoded function edges.
                self.reject_structure(en=self.en.data + b"\x00" + struct.pack("<I", head + 27))

    def test_names_and_post_talk_resets(self):
        decode = self.decoder.bind(self.en.data)
        end = self.en.starts[151]
        for _, head in SITES:
            join = head + 35
            stop, _, _ = decode(join, end)
            # A changed localized name is permitted by the command proof, but
            # the changed full EN resource still does not qualify.
            altered = Script(flip_at(self.en.data, join + 2))
            self.assertEqual(target.prove(self.jp, altered, self.decoder), self.expected)
            self.assertFalse(target.qualified(RESOURCE, self.jp, altered))
            with self.subTest(site=head, name_argument=True):
                self.reject_structure(en=flip_at(self.en.data, stop - 1))
            pc = stop
            while pc < end and self.en.data[pc:pc + 8] != bytes.fromhex("23 01 ff ff ff ff 00 0a"):
                pc, _, _ = decode(pc, end)
            self.assertLess(pc, end)
            with self.subTest(site=head, reset_pc=pc):
                self.reject_structure(en=flip_at(self.en.data, pc + 2))

    def test_repeated_and_crossing_contexts_and_different_header(self):
        def path(script):
            decode = self.decoder.bind(script.data)
            pc, end = script.starts[150:152]
            result = []
            while pc < end:
                stop, edges, terminal = decode(pc, end)
                if script.data[pc] not in (0x03, 0x05):
                    result.append((pc, script.data[pc:stop]))
                if terminal and not edges:
                    return result
                pc = edges[0][1] if terminal else stop
            self.fail("unterminated function")

        left, right = path(self.jp), path(self.en)
        jp_contexts, en_contexts = target._contexts(left), target._contexts(right)
        self.assertTrue(jp_contexts.keys() == en_contexts.keys())
        self.assertEqual({j: en_contexts[k] for k, j in jp_contexts.items()},
                         {int(j): row[1] for j, row in self.expected.items()})

        def anchor(pc, side, trace=right):
            index = next(i for i, (p, _) in enumerate(trace) if pc == p) + side
            while trace[index][1][0] in (0x03, 0x05, 0x23, 0x26, 0x27):
                index += side
            return index

        for a, b in ((0x486ec, 0x48a0b), (0x48dd3, 0x492e7), (0x49397, 0x493d5)):
            cloned = right.copy()
            for side in (-1, 1):
                x, y = anchor(a, side), anchor(b, side)
                cloned[y] = (cloned[y][0], right[x][1])
            with self.subTest(cloned=(a, b)), self.assertRaises(Unsupported):
                target._contexts(cloned)

        crossed = right.copy()
        for side in (-1, 1):
            x, y = anchor(0x485ac, side), anchor(0x48813, side)
            crossed[x] = (right[x][0], right[y][1])
            crossed[y] = (right[y][0], right[x][1])
        crossed_contexts = target._contexts(crossed)
        self.assertTrue(crossed_contexts.keys() == jp_contexts.keys())
        ordered = [crossed_contexts[key] for key in sorted(jp_contexts, key=jp_contexts.get)]
        self.assertNotEqual(ordered, sorted(ordered))
        with self.assertRaisesRegex(Unsupported, "crossing"):
            target._command_pairs(left, crossed)

        # Swap real, same-length surrounding instructions in the EN copy.
        swapped = self.en.data
        for side in (-1, 1):
            x, y = right[anchor(0x485ac, side)], right[anchor(0x497ea, side)]
            self.assertEqual(len(x[1]), len(y[1]))
            swapped = replace_at(replace_at(swapped, x[0], y[1]), y[0], x[1])
        self.reject_structure(en=swapped)

        # Clone one context in BOTH language copies. Their normalized order
        # and reviewed PCs can still agree, so uniqueness is essential.
        clones = []
        for original, trace, a, b in ((self.jp.data, left, 0x4dcfb, 0x4ee71),
                                       (self.en.data, right, 0x486ec, 0x49789)):
            for side in (-1, 1):
                x, y = trace[anchor(a, side, trace)], trace[anchor(b, side, trace)]
                self.assertEqual(len(x[1]), len(y[1]))
                original = replace_at(original, y[0], x[1])
            clones.append(original)
        self.reject_structure(jp=clones[0], en=clones[1])

        # Whole-function agreement must also reject changing just a talk header.
        self.reject_structure(en=replace_at(self.en.data, 0x486ec, self.en.data[0x48685:0x48685 + 7]))

    def test_repeated_headers_and_pinned_command_locators(self):
        cases = Counter()
        for (p, q, jr, er), (r, t, js, es) in combinations(self.raw_pairs(), 2):
            if er[:7] != es[:7]:
                continue
            cases["same header"] += 1
            try:
                target.page_rows(jr, es)
                target.page_rows(js, er)
            except Unsupported:
                cases["page rejected"] += 1
                self.assertNotIn((p, r), ((0x4e454, 0x4e9b0), (0x4ea98, 0x4eafa)))
            else:
                cases["page allowed"] += 1
                self.assertNotEqual((p, r), (0x4dcfb, 0x4e07a))  # p5 versus p11–12
            # Same total size, preserving byte offsets beyond the two commands.
            altered = Script(self.en.data[:q] + es + self.en.data[q + len(er):t] + er + self.en.data[t + len(es):])
            self.assertFalse(target.qualified(RESOURCE, self.jp, altered))
            if p == 0x4ea98 and r == 0x4eafa:  # p28/p29: both page shapes survive, reviewed PC shifts.
                with self.assertRaises(Unsupported):
                    target.prove(self.jp, altered, self.decoder)
        self.assertEqual(cases, {"same header": 78, "page rejected": 66, "page allowed": 12})

    def test_page_counterexamples_and_literal_redistribution(self):
        for pc, epc, jr, er in self.raw_pairs():
            parts = er[7:-2].split(b"\x02\x03")
            if len(parts) == 1:
                with self.subTest(pc=pc, change="split singleton"), self.assertRaises(Unsupported):
                    target.page_rows(jr, record(parts[0], CUE + b"example", header=er[:7]))
                continue
            first, second = parts
            cue = re.match(rb"#E(?:_[08]|\[[5J]\])#M_[A04]#B_0", second)[0]
            body = second[len(cue):]
            variants = {
                "split": record(first, b"example", second, header=er[:7]),
                "merge": record(first + b" " + body, header=er[:7]),
                "reverse": record(second, first, header=er[:7]),
                "removed cue": record(first, body, header=er[:7]),
                "moved cue": record(cue + first, body, header=er[:7]),
                "duplicated cue": record(first, cue + second, header=er[:7]),
                "separator": er.replace(b"\x02\x03", b"\x02\x04"),
                "end frame": er[:-2] + b"\x01\x00",
            }
            for label, altered in variants.items():
                with self.subTest(pc=pc, change=label), self.assertRaises(Unsupported):
                    target.page_rows(jr, altered)
            if pc == 0x4db90:
                # #70: a relocated literal can preserve boundary controls and
                # an equal-length exchange can preserve even the reviewed PCs
                # and exact spans. Only the full resource digest rejects both.
                cut = first.rindex(b" ") + 1
                moved = record(first[:cut], cue + first[cut:] + body, header=er[:7])
                self.assertEqual(len(moved), len(er))
                self.assertNotEqual(target.page_rows(jr, moved), target.page_rows(jr, er))
                altered = Script(replace_at(self.en.data, epc, moved))
                self.assertFalse(target.qualified(RESOURCE, self.jp, altered))
                with self.assertRaises(Unsupported):
                    target.prove(self.jp, altered, self.decoder)
                i = re.search(rb"[a-zA-Z]{4}", first).start()
                k = next(m.start() for m in re.finditer(rb"[a-zA-Z]{4}", body)
                         if body[m.start():m.start() + 4] != first[i:i + 4])
                swapped = record(first[:i] + body[k:k + 4] + first[i + 4:],
                                 cue + body[:k] + first[i:i + 4] + body[k + 4:], header=er[:7])
                self.assertTrue(swapped != er)
                self.assertEqual(target.page_rows(jr, swapped), target.page_rows(jr, er))
                altered = Script(replace_at(self.en.data, epc, swapped))
                self.assertEqual(target.prove(self.jp, altered, self.decoder), self.expected)
                self.assertFalse(target.qualified(RESOURCE, self.jp, altered))


if __name__ == "__main__":
    unittest.main()
