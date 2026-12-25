"""Prepare private Rewrite+ music evidence and check for competing open files."""

import argparse
from contextlib import contextmanager
import csv
from pathlib import Path

from shizuru.music_files import checksum, file_stamp, fingerprint, parse_lookup, write_lookup

from .rewrite import GAME_ID, IMAGE_NAME, IMAGE_SHA256


DEFAULT_LOOKUP = Path(__file__).resolve().parents[4] / ".local/rewrite-ost.json"
RELEASE_MAP = DEFAULT_LOOKUP.with_name("rewrite-releases.json")
MANIFEST = Path(__file__).with_name("releases.json")
LOOKUP_LIMIT = 128 * 1024
# Canonical #77 maps. BGM ID -> [file SHA-256, final Vorbis granule],
# single-stream Theora filename -> file SHA-256, ID -> reviewed menu label.
BGM_REVIEW = "02a0c653ae41ed33672ba6688ec3327dd8b57dc2b4634d8784ce911957ede4fd"
VISUAL_REVIEW = "a63b2d61d195102648e3f4f6dcfc03b15283668c76096b5cfe348358a7cd597d"
MENU_REVIEW = "71ca95d205993c0797b4ba4f5ea31687789318b84fd191a6485588cbb5ad969f"
# #80 binds the private ID-to-release assignments to the exact public manifest.
RELEASE_REVIEW = "323ccbdc5b0c8cfdeb28b2449f9e05ef4b2fd79d6030e98787112745372f7881"


class LookupUnavailable(ValueError):
    """Missing, invalid or stale preparation for this installation."""


def _read_metadata(path):
    with path.open("rb") as stream:
        raw = stream.read(LOOKUP_LIMIT + 1)
    if len(raw) > LOOKUP_LIMIT:
        raise LookupUnavailable()
    return parse_lookup(raw)


def load_releases():
    """Optional card data. Never infer an edition from a matching title."""
    try:
        assignments = _read_metadata(RELEASE_MAP)
        releases = _read_metadata(MANIFEST)
        if checksum([assignments, releases]) != RELEASE_REVIEW:
            return {}
        return {source: dict(album=releases[slug]["album"], cover=slug, hashes=(releases[slug]["sha256"],))
                for source, slug in assignments.items()}
    except (OSError, ValueError, RecursionError):
        return {}


def _check_review(data):
    if (checksum(data["bgm"]) != BGM_REVIEW or checksum(data["visual"]) != VISUAL_REVIEW
            or data["titles"] != {} and checksum(data["titles"]) != MENU_REVIEW):
        raise ValueError("Unexpected Rewrite+ files or menu labels")


def _frames(path):
    # The last Ogg page fits in 27 header bytes + 255 lacing values and
    # their segments. Accept the result only alongside the reviewed digest.
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - (27 + 255 + 255 * 255)))
        tail = stream.read()
    start = tail.rfind(b"OggS\x00")
    if start < 0 or len(tail) - start < 27 or not tail[start + 5] & 4:
        raise ValueError("Missing end of Vorbis stream")
    return int.from_bytes(tail[start + 6:start + 14], "little")


def _titles(path):
    titles = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            source = row["id"].upper()
            if source in titles:
                raise ValueError("Duplicate menu entry")
            titles[source] = row["menu_title"]
    return titles


def prepare_lookup(image: Path, labels: Path | None = None):
    image = image.resolve(strict=True)
    digest, executable = fingerprint(image)
    if image.name.lower() != IMAGE_NAME.lower() or digest != IMAGE_SHA256:
        raise ValueError("Expected the supported Japanese Rewrite+ executable")
    bgm, visual, stamps = {}, {}, {}
    for path in (image.parent / "bgm").glob("*.ogg"):
        source = path.stem.upper()
        digest, stamp = fingerprint(path)
        bgm[source] = (digest, _frames(path))
        if file_stamp(path) != stamp:
            raise ValueError("BGM changed during verification")
        stamps[source] = stamp
    for path in (image.parent / "mov").glob("*.omv"):
        name = path.name.lower()
        visual[name], stamps[name] = fingerprint(path)
    titles = _titles(labels) if labels else {}
    data = {
        "image": str(image), "executable": executable, "bgm": bgm,
        "visual": visual, "titles": titles, "stamps": stamps,
    }
    _check_review(data)
    data["checksum"] = checksum(data)
    if DEFAULT_LOOKUP.resolve() != DEFAULT_LOOKUP:
        raise ValueError("Expected a private local lookup")
    write_lookup(DEFAULT_LOOKUP, data, LOOKUP_LIMIT)
    return len(bgm), len(titles)


class _Sources:
    def __init__(self, image, reader, cancel):
        data = _read_metadata(DEFAULT_LOOKUP)
        if (data.pop("checksum") != checksum(data) or Path(data["image"]) != image
                or tuple(data["executable"]) != file_stamp(image)):
            raise LookupUnavailable()
        _check_review(data)
        self.reader = reader
        self.frames = {source: pair[1] for source, pair in data["bgm"].items()}
        self.titles = data["titles"]
        self.bgm = image.parent / "bgm"
        self.movies = image.parent / "mov"
        self.files = {}
        for source in self.frames:
            if cancel.is_set():
                raise InterruptedError()
            path = self.bgm / (source.lower() + ".ogg")
            stamp = tuple(data["stamps"][source])
            if file_stamp(path) != stamp:
                raise LookupUnavailable()
            self.files[path] = source, stamp
        # Only check a visual exemption when it would actually be used.
        for name in data["visual"]:
            self.files[self.movies / name] = None, tuple(data["stamps"][name])

    def alive(self):
        return self.reader.alive()

    def _identify(self, path):
        if path in self.files:
            source, stamp = self.files[path]
            if file_stamp(path) != stamp:
                raise ValueError("Rewrite+ source changed")
            # Even a visual exemption must match the *open handle's* identity.
            return source, stamp[:2]
        suffix = path.suffix.lower()
        if (self.bgm in path.parents or self.movies in path.parents
                or suffix in {".wmv", ".mpg", ".omv"}
                or suffix == ".ogg" and path.stem.lower().startswith("bgm")):
            raise ValueError("Competing or unverified Rewrite+ source")

    def scan(self, cancel):
        rows = self.reader.scan(self._identify, cancel, positions=False)
        if rows is None or cancel.is_set():
            return None
        ids = tuple(source for source, _, _ in rows if source is not None)
        return ids if len(ids) <= 1 else None


@contextmanager
def open_sources(context, cancel):
    if (context.game != GAME_ID or context.build != IMAGE_SHA256
            or context.image.name.lower() != IMAGE_NAME.lower()):
        raise ValueError("Unsupported Rewrite+ build")
    if cancel.is_set():
        raise InterruptedError()
    from shizuru.music_windows import sampler
    with sampler(context.pid, context.image, context.started_ns) as reader:
        try:
            sources = _Sources(context.image, reader, cancel)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
            raise LookupUnavailable() from error
        yield sources


def main():
    parser = argparse.ArgumentParser(description="Prepare private Japanese Rewrite+ BGM identification.")
    parser.add_argument("--image", required=True, type=Path, help="Japanese Rewrite+ SiglusEngine.exe")
    parser.add_argument("--labels", type=Path, help="Optional reviewed #77 menu TSV")
    args = parser.parse_args()
    try:
        count, titles = prepare_lookup(args.image, args.labels)
    except (OSError, ValueError, KeyError, AttributeError, csv.Error) as error:
        parser.exit(1, f"Rewrite+ preparation failed ({type(error).__name__}). Check the installation and labels.\n")
    print(f"Prepared {count} Rewrite+ BGM IDs with {titles} menu labels.")


if __name__ == "__main__":
    main()
