"""Synthetic Rewrite+ installation and read-only Windows self-process checks."""

from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import time_ns
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from shizuru.engines.siglus.rewrite import music_files as files
from shizuru.music import MusicContext
from shizuru.music_files import checksum, file_stamp


def _digest(path):
    return sha256(path.read_bytes()).hexdigest()


class RewriteSourceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.image = self.root / files.IMAGE_NAME
        self.image.write_bytes(b"supported fixture")
        self.output = self.root / "local/lookup.json"
        self.labels = self.root / "labels.tsv"
        self.labels.write_text("id\tmenu_title\nbgm001\tFixture\n", encoding="utf-8")
        self.visual = self.root / "mov/visual.omv"
        self.visual.parent.mkdir()
        self.visual.write_bytes(b"reviewed visual-only fixture")
        self.bgm = self.root / "bgm/bgm001.ogg"
        self.bgm.parent.mkdir()
        bgm = {}
        for source, frames in (("bgm001", 777), ("bgm051", 888)):
            path = self.bgm.with_stem(source)
            path.write_bytes(b"OggS\x00\x04" + frames.to_bytes(8, "little") + bytes(13))
            bgm[source.upper()] = [_digest(path), frames]
        self.enterContext(patch.multiple(
            files, DEFAULT_LOOKUP=self.output, IMAGE_SHA256=_digest(self.image),
            BGM_REVIEW=checksum(bgm), VISUAL_REVIEW=checksum({self.visual.name: _digest(self.visual)}),
            MENU_REVIEW=checksum({"BGM001": "Fixture"}),
        ))
        self.cancel = Event()
        self.context = MusicContext("rewrite", files.IMAGE_SHA256, 42, self.image, "session", 123)
        self.sampler = MagicMock()
        self.reader = self.sampler.return_value.__enter__.return_value

    def open(self):
        native = SimpleNamespace(sampler=self.sampler)
        self.enterContext(patch.dict(sys.modules, {"shizuru.music_windows": native}))
        return files.open_sources(self.context, self.cancel)

    def test_private_label_preparation_and_id_only(self):
        for labels, expected in ((self.labels, {"BGM001": "Fixture"}), (None, {})):
            self.assertEqual(files.prepare_lookup(self.image, labels), (2, len(expected)))
            with self.open() as sources:
                self.assertEqual(sources.frames, {"BGM001": 777, "BGM051": 888})
                self.assertEqual(sources.titles, expected)
                self.sampler.assert_called_with(42, self.image, 123)
                self.reader.alive.return_value = False
                self.assertFalse(sources.alive())
        self.assertEqual(self.sampler.return_value.__exit__.call_count, 2)

    def test_optional_release_map_is_bound_to_reviewed_manifest_and_independent_of_title_lookup(self):
        files.prepare_lookup(self.image, self.labels)
        original = self.output.read_bytes()
        mapping = self.root / "assignments.json"
        manifest = self.root / "releases.json"
        assignments = {"BGM001": "rewrite-fixture"}
        releases = {"rewrite-fixture": {"album": "Fixture", "sha256": "a" * 64}}
        self.enterContext(patch.multiple(files, RELEASE_MAP=mapping, MANIFEST=manifest,
                                          RELEASE_REVIEW=checksum([assignments, releases])))
        self.assertEqual(files.load_releases(), {})
        mapping.write_text(json.dumps(assignments), encoding="utf-8")
        self.assertEqual(files.load_releases(), {})
        manifest.write_text(json.dumps(releases), encoding="utf-8")
        self.assertEqual(files.load_releases(), {
            "BGM001": dict(album="Fixture", cover="rewrite-fixture", hashes=("a" * 64,))})
        for path, bad in ((mapping, b'{"BGM051":"rewrite-fixture"}'),
                          (mapping, b'{"BGM001":"extra","BGM001":"rewrite-fixture"}'),
                          (mapping, b'{' * (files.LOOKUP_LIMIT + 1)), (mapping, b'[' * 2000),
                          (manifest, manifest.read_bytes().replace(b"a" * 64, b"b" * 64)),
                          (manifest, b"null")):
            with self.subTest(path=path):
                good = path.read_bytes()
                path.write_bytes(bad)
                self.assertEqual(files.load_releases(), {})
                with self.open() as sources:
                    self.assertEqual(sources.titles, {"BGM001": "Fixture"})
                path.write_bytes(good)
        self.assertEqual(self.output.read_bytes(), original)

    def test_unreviewed_changes_never_replace_lookup(self):
        files.prepare_lookup(self.image)
        previous = self.output.read_bytes()
        for path, new in (
            (self.image, b"other Siglus build"),
            (self.bgm, b"missing EOS"),
            (self.bgm, b"different encoding" + self.bgm.read_bytes()),
            (self.visual, b"audio-capable replacement"),
            (self.labels, b"id\tmenu_title\nbgm051\tUnreviewed\n"),
            (self.labels, self.labels.read_bytes() + b"bgm001\tFixture\n"),
        ):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(new)
                with self.assertRaises(ValueError):
                    files.prepare_lookup(self.image, self.labels)
                self.assertEqual(self.output.read_bytes(), previous)
                path.write_bytes(original)

    def test_missing_corrupt_or_stale_lookup_closes_sampler(self):
        with self.assertRaises(files.LookupUnavailable), self.open():
            self.fail("Missing lookup accepted")
        self.sampler.return_value.__exit__.assert_called_once()
        files.prepare_lookup(self.image)
        prepared = self.output.read_bytes()
        for invalid in (b"{", b'{"bgm":1,"bgm":2}', b" " * (files.LOOKUP_LIMIT + 1)):
            self.output.write_bytes(invalid)
            with self.assertRaises(files.LookupUnavailable), self.open():
                self.fail("Invalid lookup accepted")
        self.output.write_bytes(prepared)
        self.bgm.write_bytes(b"changed")
        with self.assertRaises(files.LookupUnavailable), self.open():
            self.fail("Stale lookup accepted")

    def test_recomputed_checksum_cannot_relabel_or_exempt_other_sources(self):
        files.prepare_lookup(self.image)
        prepared = self.output.read_bytes()
        for key, spoof in (("titles", {"BGM051": "\x1b[2J"}), ("visual", {"other.omv": "fake"}),
                           ("bgm", {"BGM001": [_digest(self.bgm), 888]})):
            data = json.loads(prepared)
            data.pop("checksum")
            data[key] = spoof
            data["checksum"] = checksum(data)
            self.output.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(key=key), self.assertRaises(files.LookupUnavailable), self.open():
                self.fail("Spoof accepted")

    def test_wrong_target_and_precancelled_do_not_sample(self):
        for context in (replace(self.context, build="other"), replace(self.context, game="sen3"),
                        replace(self.context, image=self.image.with_name("other.exe"))):
            with self.assertRaises(ValueError), files.open_sources(context, self.cancel):
                self.fail("Wrong target accepted")
        self.cancel.set()
        with self.assertRaises(InterruptedError), self.open():
            self.fail("Cancelled reader started")
        self.sampler.assert_not_called()

    def test_scan_conservatively_withholds_conflicts_and_incomplete_results(self):
        files.prepare_lookup(self.image)
        with self.open() as sources:
            bgm = ("BGM001", 10, None)
            visual = (None, 11, None)
            for rows, expected in (([], ()), ([visual], ()), ([visual, bgm], ("BGM001",)),
                                   ([bgm, bgm], None), ([bgm, ("BGM051", 12, None)], None), (None, None)):
                self.reader.scan.return_value = rows
                self.assertEqual(sources.scan(self.cancel), expected)
            self.reader.scan.assert_called_with(sources._identify, self.cancel, positions=False)
            self.assertIsNone(sources._identify(self.root / "wav/effect.ogg"))
            for name in ("mov/opening.wmv", "mov/other.mpg", "mov/unknown.omv", "mov/sub/file",
                         "bgm/bgm999.ogg", "other/bgm001.ogg", "other/visual.omv"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    sources._identify(self.root / name)
            for path in (self.bgm, self.visual):
                path.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    sources._identify(path)

    @unittest.skipUnless(sys.platform == "win32", "Windows handles")
    def test_open_visual_and_bgm_handles_require_identity_but_no_position_query(self):
        from shizuru import music_windows

        files.prepare_lookup(self.image)
        with (music_windows.sampler(os.getpid(), Path(sys._base_executable), time_ns()) as reader,
              self.visual.open("rb"), self.bgm.open("rb"),
              patch.object(music_windows, "_position", side_effect=AssertionError)):
            sources = files._Sources(self.image, reader, self.cancel)
            self.assertEqual(sources.scan(self.cancel), ("BGM001",))
            for path in (self.visual, self.bgm):
                original = sources.files[path]
                stamp = file_stamp(path)
                mismatch = (stamp[0], stamp[1] + 1, *stamp[2:])
                sources.files[path] = original[0], mismatch
                with patch.object(files, "file_stamp", side_effect=lambda p: mismatch if p == path else file_stamp(p)):
                    self.assertIsNone(sources.scan(self.cancel))
                sources.files[path] = original


if __name__ == "__main__":
    unittest.main()
