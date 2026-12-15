"""Production generator, SQLite lookup and fallback over synthetic Rewrite+ packages."""

from contextlib import closing
from dataclasses import replace
from functools import partial
from hashlib import sha256
import mmap
from pathlib import Path
from queue import Queue
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import get_ident
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from shizuru.engines.siglus.rewrite import english, english_index, english_provider
from shizuru.engines.siglus.rewrite.subtitles import RewriteSubtitles
from shizuru.translation import ProviderUnavailable
from tests.test_rewrite_english import HELPER, NAME, VOICE, identity, narration_helper, scene


def package(scenes, **fields):
    return SimpleNamespace(**fields, scene=Mock(side_effect=scenes.__getitem__),
                           _dat=SimpleNamespace(scn_structure_valid=bool), _key=b"",
                           _decode=Mock(side_effect=lambda slot, _: scenes[slot].data))


class ProviderTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.image = root / english.IMAGE_NAME
        self.path = root / "english.sqlite"
        self.reviews = root / "corrections.json"
        for attr in ("_IMAGE", "_JP", "_EN"):
            name = getattr(english, attr)[0]
            data = name.encode()
            self.image.with_name(name).write_bytes(data)
            self.enterContext(patch.object(english, attr, (name, len(data), sha256(data).hexdigest())))
        self.enterContext(patch.object(english, "check_reader"))
        common = SimpleNamespace(scene_string_xor_key=lambda sid: sid)
        self.enterContext(patch.dict(sys.modules, {"siglus_ssu.common": common}))

        before = HELPER, VOICE, NAME
        self.left = {
            0: scene(0, ["同じ", "同じ"]),
            1: scene(1, ["同じ"], before=before),
            2: scene(2, ["同じ"], before=(narration_helper(114, 17),)),
            3: scene(3, ["同じ"]),
            4: scene(4, ["大" * 129]),
            114: scene(114, []),
        }
        right = {
            4: scene(4, ["first", " #R[keep] "]),
            5: scene(5, ["voice"], shift=4, before=before),
            6: scene(6, ["narration"], shift=4, before=(narration_helper(118, 17),)),
            7: scene(7, ["unsupported\ncontrol"]),
            8: scene(8, ["oversize"]),
            118: scene(118, []),
        }
        self.jp = package(self.left, names=tuple(map(str, range(115))), prefix_sha256="a" * 64)
        self.en = package(right, slots={str(slot): slot + 4 for slot in self.left})
        self.enterContext(patch.object(english, "Package",
                                       side_effect=lambda raw: self.jp if raw == b"Scene.pck" else self.en))
        english_index.build(self.image, self.path)
        self.jp.scene.reset_mock()
        self.en.scene.reset_mock()

    def open(self, policy="strict"):
        return english_provider.open_provider(self.image, policy, index_path=self.path, corrections_path=self.reviews)

    def test_existing_subtitle_worker_opens_uses_and_releases_sqlite(self):
        events, owners = Queue(), Queue()

        class TrackedIndex(english_index.Index):
            def __init__(self, path):
                super().__init__(path)
                owners.put(get_ident())

            def close(self):
                super().close()
                owners.put(get_ident())

        staged = partial(english_provider.open_provider, index_path=self.path, corrections_path=self.reviews)
        with (patch.object(english_provider, "Index", TrackedIndex),
              patch.object(english_provider, "open_provider", staged),
              closing(RewriteSubtitles(events.put, "record-candidate")) as subtitles):
            with patch.object(mmap, "mmap", return_value=mmap.mmap(-1, 4)):
                subtitles.prepare("fixture")
            try:
                subtitles.attach(self.image)
                self.assertEqual(events.get(timeout=2)["state"], "ready")
                key = identity(self.left[1])
                page = SimpleNamespace(number=1, text=key.pop("text"), count=2, expires=float("inf"))
                subtitles.sample(page, 2, key, {})
                result = events.get(timeout=2)
                self.assertEqual((result["backend"], result["method"], result["text"]),
                                 ("sqlite", "record-only", "voice"))
                self.assertEqual(subtitles.permit.value, 1)
                subtitles.retire(page)
                self.assertEqual(subtitles.permit.value, 0)
            finally:
                subtitles.detach()
            worker = owners.get(timeout=2)
            self.assertNotEqual(worker, get_ident())
            self.assertEqual(owners.get(timeout=2), worker)

    def test_both_policies_preserve_complete_results_and_abstentions(self):
        keys = [identity(self.left[0], 23), dict(identity(self.left[0]), page=7, storageGeneration=19),
                identity(self.left[1]), identity(self.left[2]), identity(self.left[3]),
                identity(self.left[4], text="大" * 129)]
        for policy in ("strict", "record-candidate"):
            reference = english.open_official_english(self.image, policy)
            with closing(self.open(policy)) as lookup:
                for key in keys:
                    with self.subTest(policy=policy, scene=key["scene"], pc=key["pc"]):
                        self.assertEqual(lookup(key), dict(reference(key), backend="sqlite"))

    def test_one_decoded_pair_no_disassembly_and_recheck_all_occurrences(self):
        key = identity(self.left[0])
        with closing(self.open()) as lookup:
            self.assertEqual(lookup(identity(self.left[0], 23))["text"], " #R[keep] ")
            self.assertEqual(lookup(key)["text"], "first")
            for field, value in dict(page=False, storageGeneration=0, units=1, readFlag=4, line=4,
                                     stringId=1, stringOffset=1, pc=22, scene=12, sceneBytes=0,
                                     sceneSha256="b" * 64, prefixSha256="c" * 64, text="別の").items():
                with self.subTest(field=field):
                    result = lookup({**key, field: value})
                    self.assertEqual((result["state"], result["backend"]), ("unavailable", "sqlite"))
                    self.assertNotIn("text", result)
            self.jp._decode.assert_called_once()
            self.en._decode.assert_called_once()
            self.assertEqual(lookup(identity(self.left[1]))["reason"], "unverified-page-boundary")
            self.assertEqual(lookup(key)["text"], "first")
            self.assertEqual([call.args[0] for call in self.jp._decode.call_args_list], [0, 1, 0])
            self.jp.scene.assert_not_called()
            self.en.scene.assert_not_called()
        lookup.close()
        with self.assertRaises(RuntimeError):
            lookup(key)

    def test_no_fallback_on_abstention_or_divergent_source_evidence(self):
        key = identity(self.left[0])
        with closing(self.open()) as lookup:
            entry = lookup.index.lookup(0, 9, "strict")
            conflicts = [
                replace(entry, method=None, en=None, reason="no-matching-structure"),
                replace(entry, en_digest="0" * 64),
                replace(entry, en_bytes=entry.en_bytes + 1),
                replace(entry, en=replace(entry.en, scene=5)),
                replace(entry, en=replace(entry.en, line=77)),
                replace(entry, en=replace(entry.en, units=1)),
                replace(entry, en=replace(entry.en, pc=10)),
            ]
            for row in conflicts:
                with patch.object(lookup.index, "lookup", return_value=row):
                    result = lookup(key)
                    self.assertEqual((result["state"], result["backend"]), ("unavailable", "sqlite"))
                    self.assertNotIn("text", result)
            self.assertEqual(lookup(key)["text"], "first")
            self.jp.scene.assert_not_called()
            self.en.scene.assert_not_called()

    def test_stale_corrupt_or_missing_index_reverts_to_verified_reader(self):
        key = identity(self.left[1])
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA user_version = 0")
        for reason in ("index-stale", "index-invalid", "index-missing"):
            if reason == "index-invalid":
                self.path.write_bytes(b"damaged")
            elif reason == "index-missing":
                self.path.unlink()
            with self.subTest(reason=reason), closing(self.open("record-candidate")) as lookup:
                expected = english.open_official_english(self.image, "record-candidate")(key)
                self.assertEqual(lookup(key), dict(expected, backend="fallback", fallback_reason=reason))
                self.assertEqual(lookup(dict(key, text="別の"))["state"], "unavailable")
        self.assertFalse(self.path.exists())

    def test_mid_attachment_index_failure_is_terminal_for_index_only(self):
        key = identity(self.left[0])
        with closing(self.open()) as lookup:
            self.assertEqual(lookup(key)["backend"], "sqlite")
            lookup.index.close()
            result = lookup(key)
            self.assertEqual((result["text"], result["backend"], result["fallback_reason"]),
                             ("first", "fallback", "index-closed"))
            self.assertIsNone(lookup.decoded)
            self.assertEqual(lookup(identity(self.left[0], 23))["text"], " #R[keep] ")
            self.jp.scene.assert_called_once_with(0)
            self.en.scene.assert_called_once_with(4)

    def test_review_preempts_index_and_reuses_the_only_parsed_pair(self):
        reviews = Mock()
        reviews.method.side_effect = lambda slot, pc: "exact-structure" if pc == 23 else None

        def withhold(reader, key):
            self.assertIsNone(lookup.decoded)
            self.assertEqual(reader(key)["state"], "available")
            return english._unavailable("reviewed-correction-withheld")

        reviews.resolve.side_effect = withhold
        with (patch.object(english_provider, "Corrections", return_value=reviews),
              closing(self.open()) as lookup):
            first, second = identity(self.left[0]), identity(self.left[0], 23)
            self.assertEqual(lookup(first)["text"], "first")
            self.assertEqual(lookup(second), dict(state="unavailable", backend="correction",
                                                  reason="reviewed-correction-withheld"))
            self.assertEqual(lookup(first)["text"], "first")
            self.jp._decode.assert_called_once()
            self.jp.scene.assert_called_once_with(0)
            lookup(identity(self.left[1]))
            self.assertIsNone(lookup.reader.cached)
            self.assertEqual(self.jp._decode.call_count, 2)

    def test_changed_installation_blocks_both_paths_and_setup_precedes_index(self):
        key = identity(self.left[0])
        with closing(self.open()) as lookup:
            self.assertEqual(lookup(key)["state"], "available")
            self.image.with_name("SceneEN.pck").write_bytes(b"bad")
            for backend in ("sqlite", "fallback"):
                if backend == "fallback":
                    lookup.index.close()
                result = lookup(key)
                self.assertEqual((result["backend"], result["state"]), (backend, "unavailable"))
                self.assertIn("installation changed", result["reason"])
                self.assertNotIn("text", result)
        with patch.object(english_provider, "Index") as index, self.assertRaises(ProviderUnavailable):
            self.open()
        index.assert_not_called()
