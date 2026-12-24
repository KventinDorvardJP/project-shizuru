"""Prepare and read private, installation-bound Sen3 music labels from issue #74."""

import argparse
import csv
from dataclasses import asdict, dataclass
from hashlib import file_digest, sha256
import io
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile

from .sen3 import IMAGE_NAME, IMAGE_SHA256


VERSION = 2
LOCAL = Path(__file__).resolve().parents[4] / ".local"
DEFAULT_LOOKUP = LOCAL / "sen3-ost.json"
RESEARCH = LOCAL / "i74-research"
INPUTS = ("identity.json", "files.json", "files-to-tracks.csv", "catalog.json", "movie-check.json")
BGM_COUNT = 105
LOOKUP_LIMIT = 256 * 1024
SOURCE = re.compile(r"ed[0-9]{4}b?")
DIGEST = re.compile(r"[0-9a-f]{64}")
POSITION = re.compile(r"[1-4]\.[0-9]{2}")
TRACK = re.compile(r"(?:sen[123]|azure|zero):[1-4]\.[0-9]{2}|ed[0-9]{4}b?")
ALBUM_IDS = {"Sen III": "sen3", "Sen I": "sen1", "Sen II": "sen2", "Azure": "azure", "Zero": "zero"}
TITLE_ONLY = {"ed8311": "1.06", "ed8468": "1.09"}
DISC_LENGTHS = (23, 23, 24, 20)
MOVIES = {"ed83_op": "1.02", "ed83_pre": "1.01"}
# Canonical #74 movie-check.json ed83_pre record, including the movie digest
# and all 32 waveform comparisons against both c00 (pre-opening) and c83.
PRE_REVIEW = "66032bcebdc83883c493ccc717dd282737685869dae86e77edf6678c5dc7420c"
PRE_ORIGINAL = "Spiral of Erebos -PreOpening Size-"
PRE_TITLE = "Spiral of Erebos -Pre Opening Size-"


@dataclass(frozen=True)
class Entry:
    track: str
    variant: str
    title: str | None
    original_title: str | None
    album: str | None
    sha256: str
    stamp: tuple[int, int, int, int, int]


def source_path(image: Path, source: str) -> Path:
    game = image.parents[2]
    if source in MOVIES:
        return game / "data/movie/webm" / (source + ".webm")
    if SOURCE.fullmatch(source):
        return game / "data/bgm/opus" / (source + ".opus")
    raise ValueError("Invalid Sen3 music source")


def _stamp(info):
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Music source must be a regular file")
    # Windows stat/fstat can report different change times for the same file.
    # CPython 3.12 supplies consistent creation time independently of st_ctime.
    birth = getattr(info, "st_birthtime_ns", info.st_ctime_ns)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, birth


def file_stamp(path: Path):
    if path.resolve(strict=True) != path:
        raise ValueError("Music source is not at its canonical path")
    return _stamp(path.stat())


def _verified_file(path, expected):
    if not isinstance(expected, str) or not DIGEST.fullmatch(expected):
        raise ValueError("Invalid source digest")
    before = file_stamp(path)
    with path.open("rb") as stream:
        if _stamp(os.fstat(stream.fileno())) != before:
            raise ValueError("Music source changed during verification")
        digest = file_digest(stream, "sha256").hexdigest()
        after = _stamp(os.fstat(stream.fileno()))
    if digest != expected or after != before or file_stamp(path) != before:
        raise ValueError("Music source does not match the reviewed installation")
    return {"sha256": digest, "stamp": before}


def _check_image(image):
    image = Path(image).resolve(strict=True)
    if len(image.parents) < 3 or image != image.parents[2] / "bin/x64" / IMAGE_NAME:
        raise ValueError("Expected the verified Japanese Sen3 executable")
    return image


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate metadata key")
        result[key] = value
    return result


def _json(data):
    return json.loads(data, object_pairs_hook=_unique_object)


def _checksum(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def _label(value):
    # No controls, terminal escapes, line separators, or hidden direction marks.
    if value is not None and (not isinstance(value, str) or not value
                              or len(value) > 256 or not value.isprintable()):
        raise ValueError("Invalid music label")
    return value


def _entry(source, record):
    entry = Entry(**{**record, "stamp": tuple(record["stamp"])})
    if (entry.variant != source or not TRACK.fullmatch(entry.track)
            or not DIGEST.fullmatch(entry.sha256)
            or len(entry.stamp) != 5 or any(type(value) is not int for value in entry.stamp)):
        raise ValueError("Invalid music entry")
    for label in (entry.title, entry.original_title, entry.album):
        _label(label)
    if source == "ed8606":
        if entry.track != source or any(v is not None for v in (entry.title, entry.original_title, entry.album)):
            raise ValueError("Unresolved BGM must retain only its diagnostic ID")
    elif source in TITLE_ONLY:
        if entry.track != source or entry.album is not None or entry.title is None:
            raise ValueError("Edition unverified for title-only BGM")
    elif (entry.title is None or entry.track == source or entry.album not in ALBUM_IDS
          or not entry.track.startswith(ALBUM_IDS[entry.album] + ":")):
        raise ValueError("Invalid track identity")
    if source in MOVIES and entry.track != "sen3:" + MOVIES[source]:
        raise ValueError("Invalid movie identity")
    if source == "ed83_pre" and (entry.original_title != PRE_ORIGINAL or entry.title != PRE_TITLE):
        raise ValueError("Invalid pre-opening edition")
    return entry


def _catalog_by_position(catalog):
    if len(catalog) != sum(DISC_LENGTHS):
        raise ValueError("Unexpected #74 catalog length")
    positions = {}
    index = 0
    for disc, count in enumerate(DISC_LENGTHS, 1):
        for track in range(1, count + 1):
            row = catalog[index]
            metadata = row["metadata"]
            if row["i"] != index or metadata["TrackNumber"] != f"{track:02}":
                raise ValueError("Unexpected #74 catalog track order")
            positions[f"{disc}.{track:02}"] = _label(metadata["Title"])
            index += 1
    return positions


def _labels(row, positions):
    source = row["file_id"]
    if source == "ed8606":
        if row["relationship"] != "unresolved":
            raise ValueError("Expected unresolved BGM disposition")
        return source, None, None, None
    title = _label(row["title"])
    position, album = row["disc_track"], row["album"]
    if source in TITLE_ONLY:
        if (album != "Sen I Super Arrange" or row["relationship"] != "other release"
                or position != TITLE_ONLY[source]):
            raise ValueError("Unexpected title-only BGM provenance")
        return source, title, title, None
    if not POSITION.fullmatch(position):
        raise ValueError("Invalid reviewed album position")
    track = ALBUM_IDS[album] + ":" + position
    if album == "Sen III":
        original = positions[position]
        if row["sen3_album_position"] != position or row["detector_label"] != original:
            raise ValueError("Crosswalk disagrees with original catalog label")
    else:
        if row["relationship"] != "other release" or row["sen3_album_position"] or row["detector_label"]:
            raise ValueError("Unexpected earlier-release disposition")
        original = title
    return track, title, original, album


def prepare_lookup(image: Path, research: Path = RESEARCH):
    image = _check_image(image)
    output = DEFAULT_LOOKUP
    if output.resolve() != LOCAL.resolve() / "sen3-ost.json" or output in {
        (research / name).resolve() for name in INPUTS
    }:
        raise ValueError("Lookup output must be the private Sen3 lookup")
    # Parse and record hashes from the same byte snapshots.
    inputs = {name: (research / name).read_bytes() for name in INPUTS}
    identity = _json(inputs["identity.json"])
    if identity["exe"] != IMAGE_SHA256 or not DIGEST.fullmatch(identity["catalog"]):
        raise ValueError("Private research identity does not match Sen3")
    executable = _verified_file(image, IMAGE_SHA256)
    files = _json(inputs["files.json"])
    rows = list(csv.DictReader(io.StringIO(inputs["files-to-tracks.csv"].decode("utf-8-sig"))))
    ids = {row["file_id"] for row in rows}
    catalog_ids = {f"c{i:02}" for i in range(sum(DISC_LENGTHS))}
    if (len(rows) != BGM_COUNT or len(ids) != BGM_COUNT or set(files) != ids | catalog_ids
            or not all(SOURCE.fullmatch(source) for source in ids)):
        raise ValueError("Unexpected #74 loose BGM inventory")
    actual = {path.stem for path in source_path(image, "ed8001").parent.glob("*.opus")}
    if actual != ids:
        raise ValueError("Installed BGM inventory differs from #74")
    positions = _catalog_by_position(_json(inputs["catalog.json"]))

    entries = {}
    matched = 0
    matched_positions = set()
    for row in rows:
        source = row["file_id"]
        track, title, original, album = _labels(row, positions)
        verified = _verified_file(source_path(image, source), files[source]["sha256"])
        if files[source]["bytes"] != verified["stamp"][2]:
            raise ValueError("Unexpected BGM length")
        entries[source] = _entry(source, {
            "track": track, "variant": source, "title": title, "original_title": original,
            "album": album, **verified,
        })
        if album == "Sen III":
            matched += 1
            matched_positions.add(track)
    if matched != 93 or len(matched_positions) != 86:
        raise ValueError("Unexpected #74 catalog reconciliation")
    movies = _json(inputs["movie-check.json"])
    # The reviewed opening matched the 1.02 recording in 33 consecutive sections.
    # The full bonus cut also shares material; it does not identify this movie.
    if len(movies["ed83_op"]["candidates"]["c01"]["wave"]) != 33:
        raise ValueError("Missing reviewed opening comparison")
    if _checksum(movies["ed83_pre"]) != PRE_REVIEW:
        raise ValueError("Missing reviewed pre-opening comparison")
    for source, position in MOVIES.items():
        original = positions[position]
        entries[source] = _entry(source, {
            "track": "sen3:" + position, "variant": source, "original_title": original,
            "title": PRE_TITLE if source == "ed83_pre" else original, "album": "Sen III",
            **_verified_file(source_path(image, source), movies[source]["sha"]),
        })
    data = {
        "version": VERSION, "image": str(image), "executable": executable,
        "research": {name: sha256(value).hexdigest() for name, value in inputs.items()},
        "catalog_sha256": identity["catalog"], "entries": {key: asdict(value) for key, value in entries.items()},
    }
    data["checksum"] = _checksum(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as stream:
            temp = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        if temp.stat().st_size > LOOKUP_LIMIT:
            raise ValueError("Prepared Sen3 lookup exceeds the runtime limit")
        temp.replace(output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return entries


def load_lookup(image: Path) -> dict[str, Entry]:
    """Read once per attachment. Missing, malformed or stale metadata has no titles."""
    try:
        image = _check_image(image)
        with DEFAULT_LOOKUP.open("rb") as stream:
            data = stream.read(LOOKUP_LIMIT + 1)
        if len(data) > LOOKUP_LIMIT:
            return {}
        lookup = _json(data)
        if lookup.pop("checksum") != _checksum(lookup):
            return {}
        version = lookup["version"]
        if type(version) is not int or version not in (1, VERSION) or Path(lookup["image"]) != image:
            return {}
        executable = lookup["executable"]
        if executable["sha256"] != IMAGE_SHA256 or tuple(executable["stamp"]) != file_stamp(image):
            return {}
        if (set(lookup["research"]) != set(INPUTS) or not DIGEST.fullmatch(lookup["catalog_sha256"])
                or any(not DIGEST.fullmatch(value) for value in lookup["research"].values())):
            return {}
        records = lookup["entries"]
        actual = {path.stem for path in source_path(image, "ed8001").parent.glob("*.opus")}
        movies = {"ed83_op"} if version == 1 else set(MOVIES)
        if (len(actual) != BGM_COUNT or not all(SOURCE.fullmatch(source) for source in actual)
                or "ed8606" not in records or not actual.issuperset(TITLE_ONLY)
                or set(records) != actual | movies):
            return {}
        entries = {source: _entry(source, record) for source, record in records.items()}
        if any(entry.stamp != file_stamp(source_path(image, source)) for source, entry in entries.items()):
            return {}
        return entries
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}


def main():
    parser = argparse.ArgumentParser(description="Prepare private Sen3 OST labels from reviewed #74 evidence.")
    parser.add_argument("--image", required=True, type=Path, help="Japanese ed8_3_PC_JP.exe")
    parser.add_argument("--research", type=Path, default=RESEARCH, help="Private #74 research directory")
    args = parser.parse_args()
    try:
        entries = prepare_lookup(args.image, args.research)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError) as error:
        # Research data can contain spoilers or arbitrary text. Avoid printing it.
        parser.exit(1, f"Sen3 lookup preparation failed ({type(error).__name__}). Check the reviewed inputs and installation.\n")
    print(f"Prepared {len(entries)} Sen3 music entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
