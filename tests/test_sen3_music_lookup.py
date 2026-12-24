import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shizuru.engines.phyre.sen3 import sen3_music_lookup as lookup


class MusicLookupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.image = self.root / "game/bin/x64" / lookup.IMAGE_NAME
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b"fixture executable")
        image_hash = sha256(self.image.read_bytes()).hexdigest()
        self.local = self.root / ".local"
        self.output = self.local / "sen3-ost.json"
        self.research = self.local / "research"
        self.research.mkdir(parents=True)
        self.enterContext(patch.multiple(lookup, LOCAL=self.local, DEFAULT_LOOKUP=self.output,
                                         IMAGE_SHA256=image_hash))
        self.write_json("identity.json", {"exe": image_hash, "catalog": "a" * 64})
        catalog = []
        positions = []
        for disc, count in enumerate(lookup.DISC_LENGTHS, 1):
            for track in range(1, count + 1):
                metadata = {"Title": f"Fixture catalogue {disc}.{track:02}", "TrackNumber": f"{track:02}"}
                if not catalog:
                    metadata["Title"] = lookup.PRE_ORIGINAL
                catalog.append({"i": len(catalog), "metadata": metadata})
                positions.append((f"{disc}.{track:02}", metadata["Title"]))
        self.write_json("catalog.json", catalog)
        self.ids = [f"ed{9000+i}" for i in range(101)] + ["ed8541b", "ed8606", "ed8311", "ed8468"]
        self.rows = []
        files = {}
        for i, source in enumerate(self.ids):
            path = lookup.source_path(self.image, source)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.encode())
            files[source] = {"sha256": sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
            row = {"file_id": source, "relationship": "single file", "album": "Sen III",
                   "disc_track": "", "title": "", "sen3_album_position": "", "detector_label": ""}
            if i < 93:
                position, original = positions[i % 86]
                row.update(disc_track=position, sen3_album_position=position,
                           title="Fixture revised label", detector_label=original)
            elif source == "ed8606":
                row.update(relationship="unresolved", album="", title="Withheld")
            else:
                row.update(relationship="other release", album="Sen I", disc_track="1.01",
                           title="Earlier fixture")
                if source in lookup.TITLE_ONLY:
                    row["album"] = "Sen I Super Arrange"
                    row["disc_track"] = lookup.TITLE_ONLY[source]
            self.rows.append(row)
        self.write_rows()
        files.update({f"c{i:02}": {"sha256": "b" * 64, "bytes": 10} for i in range(len(catalog))})
        self.write_json("files.json", files)
        opening = lookup.source_path(self.image, "ed83_op")
        opening.parent.mkdir(parents=True)
        opening.write_bytes(b"fixture movie")
        self.pre = lookup.source_path(self.image, "ed83_pre")
        self.pre.write_bytes(b"fixture pre-opening")
        self.movies = {
            "ed83_op": {"sha": sha256(opening.read_bytes()).hexdigest(),
                        "candidates": {"c01": {"wave": [[i * 4, 391, .99] for i in range(33)]}}},
            "ed83_pre": {"sha": sha256(self.pre.read_bytes()).hexdigest(),
                         "candidates": {"c00": {"wave": [[i * 4, 42, .99] for i in range(32)]},
                                        "c83": {"wave": [[i * 4, 99, .24] for i in range(32)]}}},
        }
        self.enterContext(patch.object(lookup, "PRE_REVIEW", lookup._checksum(self.movies["ed83_pre"])))
        self.write_json("movie-check.json", self.movies)

    def write_json(self, name, data):
        (self.research / name).write_text(json.dumps(data), encoding="utf-8")

    def write_rows(self):
        with (self.research / "files-to-tracks.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=self.rows[0])
            writer.writeheader()
            writer.writerows(self.rows)

    def prepare(self):
        return lookup.prepare_lookup(self.image, self.research)

    def test_prepare_and_load_preserve_stable_identity_and_original_labels(self):
        entries = self.prepare()
        self.assertEqual(entries, lookup.load_lookup(self.image))
        self.assertEqual(len(entries), 107)
        first, variant = entries["ed9000"], entries["ed9086"]
        self.assertEqual(first.track, variant.track)
        self.assertNotEqual(first.variant, variant.variant)
        self.assertEqual(first.title, "Fixture revised label")
        self.assertEqual(first.original_title, lookup.PRE_ORIGINAL)
        self.assertEqual(entries["ed83_op"].track, "sen3:1.02")
        pre = entries["ed83_pre"]
        self.assertEqual((pre.track, pre.variant, pre.album), ("sen3:1.01", "ed83_pre", "Sen III"))
        self.assertEqual(pre.title, "Spiral of Erebos -Pre Opening Size-")
        self.assertEqual(pre.original_title, "Spiral of Erebos -PreOpening Size-")
        self.assertIsNone(entries["ed8606"].title)
        for source in lookup.TITLE_ONLY:
            self.assertEqual(entries[source].track, source)
            self.assertIsNone(entries[source].album)
            self.assertEqual(entries[source].title, "Earlier fixture")

    def test_v1_is_still_usable_without_the_pre_opening_but_cannot_admit_it(self):
        entries = self.prepare()
        data = json.loads(self.output.read_bytes())
        self.assertEqual(data["version"], 2)
        data["version"] = 1
        data.pop("checksum")

        def save():
            self.output.write_text(json.dumps({**data, "checksum": lookup._checksum(data)}), encoding="utf-8")

        save()
        self.assertEqual(lookup.load_lookup(self.image), {})
        del data["entries"]["ed83_pre"], entries["ed83_pre"]
        save()
        self.pre.unlink()
        self.assertEqual(lookup.load_lookup(self.image), entries)
        prior = self.output.read_bytes()
        with self.assertRaises(FileNotFoundError):
            self.prepare()
        self.assertEqual(self.output.read_bytes(), prior)
        data["version"] = 2
        save()
        self.assertEqual(lookup.load_lookup(self.image), {})

    def test_pre_opening_requires_reviewed_comparison_title_and_installed_file(self):
        self.prepare()
        prior = self.output.read_bytes()

        def rejected():
            with self.assertRaises(ValueError):
                self.prepare()
            self.assertEqual(self.output.read_bytes(), prior)

        candidates = self.movies["ed83_pre"]["candidates"]
        with patch.dict(candidates, c00=candidates["c83"]):
            self.write_json("movie-check.json", self.movies)
            rejected()
        self.write_json("movie-check.json", self.movies)
        catalog = json.loads((self.research / "catalog.json").read_bytes())
        with patch.dict(catalog[0]["metadata"], Title="Spiral of Erebos"):
            self.write_json("catalog.json", catalog)
            rejected()
        self.write_json("catalog.json", catalog)
        self.pre.write_bytes(b"wrong installed movie")
        self.assertEqual(lookup.load_lookup(self.image), {})
        rejected()
        self.movies["ed83_pre"]["sha"] = sha256(self.pre.read_bytes()).hexdigest()
        self.write_json("movie-check.json", self.movies)
        rejected()

    def test_missing_corrupt_and_malicious_metadata_degrade(self):
        self.assertEqual(lookup.load_lookup(self.image), {})
        self.output.write_text("{", encoding="utf-8")
        self.assertEqual(lookup.load_lookup(self.image), {})
        self.prepare()
        data = json.loads(self.output.read_text(encoding="utf-8"))
        data["entries"]["ed9000"]["title"] = "Syntactically valid changed label"
        self.output.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(lookup.load_lookup(self.image), {})
        data["entries"]["ed9000"]["title"] = "\x1b[2J\nspoof"
        data.pop("checksum")
        data["checksum"] = lookup._checksum(data)
        self.output.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(lookup.load_lookup(self.image), {})

    def test_stale_game_file_and_mismatched_image_fail_closed(self):
        self.prepare()
        other_image = self.root / "other/bin/x64" / lookup.IMAGE_NAME
        other_image.parent.mkdir(parents=True)
        other_image.write_bytes(self.image.read_bytes())
        self.assertEqual(lookup.load_lookup(other_image), {})
        with patch.object(lookup, "file_stamp", side_effect=PermissionError):
            self.assertEqual(lookup.load_lookup(self.image), {})
        lookup.source_path(self.image, "ed9000").write_bytes(b"replaced")
        self.assertEqual(lookup.load_lookup(self.image), {})
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertTrue(self.output.is_file())

    def test_invalid_inputs_rejected_before_replacing_output(self):
        self.prepare()
        prior = self.output.read_bytes()
        self.rows[0]["detector_label"] = "incorrect original"
        self.write_rows()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(self.output.read_bytes(), prior)


if __name__ == "__main__":
    unittest.main()
