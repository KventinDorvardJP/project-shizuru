"""Exercise private corrections against the real reader with synthetic archive bytes."""

from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from shizuru.engines.siglus.rewrite import english, english_corrections as corrections
from shizuru.engines.siglus.rewrite import english_index, english_provider
from shizuru.translation import ProviderUnavailable
from tests import test_rewrite_english as fixtures, test_rewrite_voice as voice_fixtures


class RewriteCorrectionsTest(unittest.TestCase):
    def setUp(self):
        self.private = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.private / "corrections.json"
        self.enterContext(patch.dict(sys.modules, {
            "siglus_ssu.common": SimpleNamespace(scene_string_xor_key=lambda sid: sid),
        }))
        self.jp = fixtures.scene(0, ["同じ", "同じ"])
        self.en = fixtures.scene(4, ["old", "other", " #2K[keep] ☕ "])
        anchor = fixtures.event(4, "anchor"), fixtures.wait(4)
        self.jp = replace(self.jp, statements=(*self.jp.statements[:-1], *anchor, self.jp.statements[-1]))
        self.en = replace(self.en, statements=(*self.en.statements[:6], *anchor, *self.en.statements[6:]))
        self.key = fixtures.identity(self.jp)
        self.previous = (4, 9, 0, 0, 3)
        self.alternate = (4, 37, 2, 8, 13)

    def reader(self, policy="strict"):
        jp = SimpleNamespace(names=("paired",), prefix_sha256="a" * 64, scene=lambda slot: self.jp)
        en = SimpleNamespace(slots={"paired": 4}, scene=lambda slot: self.en)
        return english._Reader(jp, en, {}, policy)

    def prepare(self, command="replace", *, reader=None, previous=None, alternate=None):
        if reader is None:
            reader = self.reader()
        args = SimpleNamespace(
            command=command, previous_en=self.previous if previous is None else previous,
            replacement_en=self.alternate if alternate is None else alternate,
            review_method="synthetic source comparison", reason="fixture selection", reviewer="fixture reviewer",
        )
        return corrections._prepare(reader, self.key, reader(self.key), args)

    def resolve(self, key=None, policy="strict"):
        return corrections.Corrections(self.path).resolve(self.reader(policy), self.key if key is None else key)

    def write(self, entries):
        self.path.write_text(json.dumps({"version": 1, "corrections": entries}), encoding="utf-8")

    def test_missing_file_and_default_path(self):
        self.assertIsNone(self.resolve())
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(corrections.DEFAULT_CORRECTIONS, root / ".local" / "rewrite" / "corrections.json")

    def test_withhold_does_not_apply_to_identical_body_at_another_pc(self):
        entry = self.prepare("withhold")
        corrections._append(self.path, entry)
        loaded = corrections.Corrections(self.path)
        self.assertEqual(loaded.method(0, 9), "anchored-structure")
        reader = self.reader()
        result = loaded.resolve(reader, self.key)
        self.assertEqual(result["reason"], "reviewed-correction-withheld")
        self.assertNotIn("text", result)
        self.assertEqual(result["source"]["correction"]["review"], entry["review"])
        other = fixtures.identity(self.jp, pc=23)
        self.assertIsNone(loaded.resolve(reader, other))
        self.assertEqual(reader(other)["text"], "other")

    def test_replace_reads_exact_bytes_and_preserves_method_and_uncertainty(self):
        baseline = self.reader()(self.key)
        entry = self.prepare()
        corrections._append(self.path, entry)
        self.assertNotIn("#2K", self.path.read_text(encoding="utf-8"))
        result = self.resolve(dict(self.key, page=5, storageGeneration=6))
        self.assertEqual(result["text"], " #2K[keep] ☕ ")
        self.assertEqual(result["method"], baseline["method"])
        self.assertEqual(result["method"], "anchored-structure")
        source = result["source"]
        self.assertFalse(source["runtime_page_verified"])
        self.assertEqual(source["script_boundary"], baseline["source"]["script_boundary"])
        self.assertEqual(source["storage_generation"], 6)
        self.assertEqual(source["english"]["pc"], self.alternate[1])
        self.assertEqual(source["correction"]["previous_english"], entry["previous_english"])

    def test_changes_to_identity_withhold_instead_of_trying_another_mapping(self):
        self.write([self.prepare()])
        changes = dict(text="別の", readFlag=1, stringId=1, stringOffset=1,
                       units=1, sceneSha256="0" * 64, prefixSha256="0" * 64)
        for field, value in changes.items():
            with self.subTest(field=field):
                result = self.resolve(dict(self.key, **{field: value}))
                self.assertEqual(result["state"], "unavailable")
                self.assertNotIn("text", result)

    def test_binding_mismatches_are_terminal(self):
        for side in ("japanese", "previous_english", "replacement_english"):
            for field in ("resource_sha256", "scene_sha256", "literal_sha256", "string_offset"):
                with self.subTest(side=side, field=field):
                    entry = self.prepare()
                    entry[side][field] = 999 if field == "string_offset" else "0" * 64
                    self.write([entry])
                    self.assertEqual(self.resolve(), english._unavailable("reviewed-correction-conflict"))

    def test_claimed_or_unsupported_replacement_and_wrong_previous_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "structural claimant"):
            self.prepare(alternate=(4, 23, 1, 3, 5))
        with self.assertRaisesRegex(ValueError, "previous English locator"):
            self.prepare(previous=self.alternate)
        statements = list(self.en.statements)
        target = self.en.by_pc[self.alternate[1]]
        statements[target + 1] = replace(statements[target + 1], wait=False)
        self.en = replace(self.en, statements=tuple(statements))
        with self.assertRaisesRegex(ValueError, "matching single-literal"):
            self.prepare()

    def test_evaluation_correction_cannot_promote_a_record_to_strict(self):
        before = fixtures.HELPER, fixtures.VOICE, fixtures.NAME
        self.jp = fixtures.scene(0, ["同じ"], before=before)
        self.en = fixtures.scene(4, ["old"], before=before)
        self.key = fixtures.identity(self.jp)
        evaluation = self.reader("record-candidate")
        entry = self.prepare("withhold", reader=evaluation)
        self.assertEqual(entry["baseline_method"], "record-only")
        self.write([entry])
        self.assertEqual(self.resolve(policy="record-candidate")["reason"], "reviewed-correction-withheld")
        self.assertEqual(self.resolve()["reason"], "unverified-page-boundary")
        with self.assertRaisesRegex(ValueError, "qualified mapping"):
            self.prepare("withhold")

    def test_duplicate_conflicting_or_free_text_artifacts_are_rejected(self):
        original = self.prepare()
        conflicting = self.prepare()
        conflicting["japanese"]["pc"] = 23
        conflicting["previous_english"]["pc"] = 23
        same_target = self.prepare()
        same_target["replacement_english"] = same_target["previous_english"]
        for entries in ([original, original], [original, conflicting], [same_target], [dict(original, text="free")]):
            self.write(entries)
            with self.assertRaisesRegex(ProviderUnavailable, "private Rewrite\\+ corrections"):
                corrections.Corrections(self.path)
        self.path.write_text('{"version":1,"version":1,"corrections":[]}', encoding="utf-8")
        with self.assertRaises(ProviderUnavailable):
            corrections.Corrections(self.path)

    def test_failed_or_concurrent_write_preserves_current_snapshot(self):
        entry = self.prepare("withhold")
        corrections._append(self.path, entry)
        original = self.path.read_bytes()
        second = self.prepare("withhold")
        second["japanese"]["pc"] = 23
        second["previous_english"]["pc"] = 23
        with patch.object(Path, "replace", side_effect=OSError("synthetic failure")):
            with self.assertRaises(OSError):
                corrections._append(self.path, second)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.private.iterdir()), [self.path])
        lock = self.path.with_suffix(".lock")
        lock.touch()
        with self.assertRaisesRegex(ValueError, "already locked"):
            corrections._append(self.path, second)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertTrue(lock.exists())

    def verified_image(self):
        image = self.private / english.IMAGE_NAME
        for attribute in ("_IMAGE", "_JP", "_EN"):
            name = getattr(english, attribute)[0]
            blob = name.encode("ascii")
            image.with_name(name).write_bytes(blob)
            self.enterContext(patch.object(english, attribute, (name, len(blob), sha256(blob).hexdigest())))
        reference = self.reader()
        packages = {b"Scene.pck": reference.jp, b"SceneEN.pck": reference.en}
        for package, scene in ((reference.jp, self.jp), (reference.en, self.en)):
            package._dat = SimpleNamespace(scn_structure_valid=bool)
            package._key = b""
            package._decode = lambda slot, key, raw=scene.data: raw
        self.enterContext(patch.object(english, "check_reader"))
        self.enterContext(patch.object(english, "Package", side_effect=packages.__getitem__))
        return image

    def test_corrections_survive_real_index_rebuild_and_operational_fallback(self):
        image = self.verified_image()
        index = self.private / "english.sqlite"

        other = fixtures.identity(self.jp, pc=23)
        for action in ("withhold", "replace"):
            with self.subTest(action=action):
                self.path.unlink(missing_ok=True)
                index.unlink(missing_ok=True)
                entry = self.prepare(action, reader=english.open_official_english(image))
                corrections._append(self.path, entry)
                saved = self.path.read_bytes()

                def check(backend, fallback=None):
                    with closing(english_provider.open_provider(
                        image, index_path=index, corrections_path=self.path,
                    )) as lookup:
                        initial = lookup(other)
                        self.assertEqual((initial["text"], initial["backend"]), ("other", backend))
                        self.assertEqual(initial.get("fallback_reason"), fallback)
                        result = lookup(self.key)
                        self.assertEqual(result["backend"], "correction")
                        if action == "withhold":
                            self.assertEqual(result["reason"], "reviewed-correction-withheld")
                            self.assertNotIn("text", result)
                        else:
                            self.assertEqual(result["text"], " #2K[keep] ☕ ")
                        self.assertEqual(self.path.read_bytes(), saved)

                check("fallback", "index-missing")
                english_index.build(image, index)
                check("sqlite")
                english_index.build(image, index)
                check("sqlite")
                index.write_bytes(b"invalid SQLite")
                check("fallback", "index-invalid")

    def test_cli_writes_reviewed_metadata_and_inspects_reference_and_active_result(self):
        game = self.private / "game"
        output = StringIO()
        lookup = Mock(return_value={"state": "available", "backend": "sqlite"})
        provider = SimpleNamespace(open_provider=Mock(return_value=lookup))
        with (patch.object(english, "open_official_english", side_effect=lambda *args: self.reader()),
              patch.object(corrections, "DEFAULT_CORRECTIONS", self.path),
              patch.dict(sys.modules, {f"{corrections.__package__}.english_provider": provider}),
              redirect_stdout(output)):
            locator = [str(game), "--jp", "0", "9", "0", "0", "2"]
            corrections.main(["withhold", *locator, "--previous-en", *map(str, self.previous),
                              "--review-method", "comparison", "--reason", "fixture", "--reviewer", "test"])
            self.assertEqual(self.resolve()["reason"], "reviewed-correction-withheld")
            output.seek(0)
            output.truncate()
            corrections.main(["inspect", *locator, "--en", *map(str, self.alternate)])
        report = json.loads(output.getvalue())
        self.assertEqual(report["japanese"]["text"], "同じ")
        self.assertEqual(report["reference"]["text"], "old")
        self.assertEqual(report["inspected_english"]["text"], " #2K[keep] ☕ ")
        self.assertEqual(report["active"]["backend"], "sqlite")
        provider.open_provider.assert_called_once_with(game / english.IMAGE_NAME, policy="strict",
                                                      corrections_path=self.path)
        lookup.close.assert_called_once_with()

    def voiced_installation(self):
        self.jp = voice_fixtures.voiced_scene(0, "声")
        self.en = voice_fixtures.voiced_scene(4, "Quite different.", shift=4, gap=2)
        self.key = fixtures.identity(self.jp, pc=23, text="声")
        self.previous = (4, 27, 1, 1, 16)
        return self.verified_image(), self.private / "english.sqlite"

    def test_cli_authors_voiced_withholding_only_for_an_active_matching_target(self):
        image, index = self.voiced_installation()
        open_provider = english_provider.open_provider

        def open_local(image, policy, *, corrections_path):
            return open_provider(image, policy, index_path=index, corrections_path=corrections_path)

        locator = [str(image.parent), "--jp", "0", "23", "1", "1", "1"]
        review = ["--review-method", "comparison", "--reason", "fixture", "--reviewer", "test"]
        previous = ["--previous-en", *map(str, self.previous)]
        evaluate = ["--policy", "record-candidate"]
        with (patch.object(corrections, "DEFAULT_CORRECTIONS", self.path),
              patch.object(english_provider, "open_provider", side_effect=open_local),
              redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            with self.assertRaises(SystemExit):
                corrections.main(["withhold", *locator, *review, *previous, *evaluate])
            self.assertFalse(self.path.exists())
            english_index.build(image, index)
            with self.assertRaises(SystemExit):
                corrections.main(["withhold", *locator, *review, *previous])
            with self.assertRaises(SystemExit):
                corrections.main(["withhold", *locator, *review, *previous[:-1], "15", *evaluate])
            with self.assertRaises(SystemExit):
                corrections.main(["replace", *locator, *review, *previous, *evaluate,
                                  "--replacement-en", "4", "13", "0", "0", "1"])
            self.assertFalse(self.path.exists())
            corrections.main(["withhold", *locator, *review, *previous, *evaluate])
        entry, = json.loads(self.path.read_text(encoding="utf-8"))["corrections"]
        self.assertEqual((entry["action"], entry["baseline_method"]), ("withhold", "voiced-candidate"))
        self.assertEqual(corrections._location(entry["previous_english"]), self.previous)
        self.assertEqual(entry["previous_english"]["resource_sha256"], english._EN[2])
        self.assertEqual(entry["japanese"]["resource_sha256"], english._JP[2])
        self.assertNotIn("Quite different.", self.path.read_text(encoding="utf-8"))

    def test_voiced_withholding_has_one_verified_index_attempt_and_no_fallback(self):
        image, index = self.voiced_installation()
        english_index.build(image, index)

        def open_index(policy="record-candidate"):
            return closing(english_provider.open_provider(
                image, policy, index_path=index, corrections_path=self.path,
            ))

        with open_index() as lookup:
            args = SimpleNamespace(command="withhold", previous_en=self.previous, review_method="inspection",
                                   reason="fixture", reviewer="test")
            active = lookup(self.key)
            entry = corrections._prepare(lookup.reader, self.key, active, args)
        self.write([dict(entry, action="replace", replacement_english=entry["previous_english"])])
        with self.assertRaises(ProviderUnavailable):
            corrections.Corrections(self.path)
        self.write([entry])

        with patch.object(english._Reader, "_resolve", side_effect=AssertionError("unexpected reference lookup")):
            with open_index() as lookup:
                flank = fixtures.identity(self.jp, pc=9, text="a")
                self.assertEqual(lookup(flank)["backend"], "sqlite")
                pair = lookup.decoded
                with patch.object(lookup.index, "lookup", wraps=lookup.index.lookup) as indexed:
                    result = lookup(self.key)
                    indexed.assert_called_once_with(0, 23, "record-candidate")
                self.assertIs(lookup.decoded, pair)
                self.assertEqual((result["backend"], result["reason"]), ("correction", "reviewed-correction-withheld"))
                self.assertEqual(result["source"]["correction"]["previous_english"], entry["previous_english"])
                self.assertNotIn("text", result)
                self.assertEqual(lookup(dict(self.key, text="音"))["reason"], "japanese-body-mismatch")
                lookup.index.close()
                self.assertEqual(lookup(self.key)["reason"], "no-matching-structure")
                self.assertIsNone(lookup.index)
            with open_index("strict") as lookup:
                self.assertEqual(lookup(self.key)["reason"], "no-matching-structure")
            stale = dict(entry, previous_english=dict(entry["previous_english"], literal_sha256="0" * 64))
            self.write([stale])
            with open_index() as lookup:
                self.assertEqual(lookup(self.key)["reason"], "reviewed-correction-conflict")
            index.unlink()
            with open_index() as lookup:
                self.assertEqual(lookup(self.key)["reason"], "no-matching-structure")


if __name__ == "__main__":
    unittest.main()
