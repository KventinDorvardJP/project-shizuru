"""Read just the selected quest name from CS3's paired installed QSTitle records."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import struct

from .sen3 import IMAGE_NAME, IMAGE_SHA256
from .sen3_localization import Unavailable, _stamp, image_stamp, read_snapshot
from shizuru.translation import ProviderUnavailable


_TABLES = (
    ("data/text/dat/t_quest.tbl", 62765, "4925f4378f459ffd480b06cac08b126ef35796cf05f1e6bad088d03990c092b2"),
    ("data/text/dat_en/t_quest.tbl", 58017, "3258d26ddbc0a28ae99728c015b88826d3074023a60719bacd262cafb7d56e48"),
)
_COUNTS = {
    b"QSChapter": 6, b"QSPartResultAP": 5, b"QSTitle": 114, b"QSText": 317,
    b"QSRank": 16, b"SchoolGrade": 5, b"QSTrophyCheck": 1,
}
_SHORT_ENGLISH = range(200, 242)
_KEYS = {*range(1, 73), *_SHORT_ENGLISH}


@dataclass(frozen=True)
class _Title:
    index: int
    start: int
    end: int
    text: str
    flags: int
    trailer: bytes


def _titles(table, *, english):
    count = sum(_COUNTS.values())
    header = struct.pack("<HI", count, len(_COUNTS)) + b"".join(
        name + b"\0" + struct.pack("<I", n) for name, n in _COUNTS.items())
    if not table.startswith(header):
        raise Unavailable("quest-table-format")

    offset = len(header)
    titles, counts = {}, Counter()
    for index in range(count):
        tag_end = table.find(b"\0", offset)
        start = tag_end + 3
        if tag_end < 0 or start > len(table) or table[offset:tag_end] not in _COUNTS:
            raise Unavailable("quest-table-format")
        tag = table[offset:tag_end]
        counts[tag] += 1
        size, = struct.unpack_from("<H", table, tag_end + 1)
        offset = start + size
        if not size or offset > len(table):
            raise Unavailable("quest-table-format")
        if tag != b"QSTitle":
            continue
        if size < 3:
            raise Unavailable("quest-table-format")
        key, flags = struct.unpack_from("<HB", table, start)
        if key in titles:
            raise Unavailable("quest-ambiguous-records")

        # The English flags-1 records declare four bytes less than they occupy.
        # Locate both field ends and require the exact discrepancy on these keys.
        first = start + 3
        last = table.find(b"\0", first, offset)
        if last <= first:
            raise Unavailable("quest-table-format")
        tail = table.find(b"\0", last + 1, offset) + 1
        short = key in _SHORT_ENGLISH
        if (not tail or short != (flags == 1) or tail + 13 > len(table)
                or tail + 13 - offset != (4 if english and short else 0)):
            raise Unavailable("quest-table-format")
        offset = tail + 13
        try:
            text = table[first:last].decode("utf-8")
            table[last + 1:tail - 1].decode("utf-8")  # Requester, never part of the name.
        except UnicodeDecodeError as error:
            raise Unavailable("quest-table-encoding") from error
        if not text.strip():
            raise Unavailable("quest-table-format")
        titles[key] = _Title(index, first, last, text, flags, table[tail:offset])

    if offset != len(table) or counts != _COUNTS or titles.keys() != _KEYS:
        raise Unavailable("quest-table-format")
    return titles


def open_quest(image):
    """Bind an attachment to the verified game installation, independently of the script index."""
    if (not isinstance(image, Path) or len(image.parents) < 3
            or image != image.parents[2] / "bin" / "x64" / IMAGE_NAME):
        raise ProviderUnavailable("invalid-executable-path")
    game = image.parents[2]

    def verify_files():
        try:
            for path, stamp in files.items():
                if _stamp(path.stat()) != stamp:
                    raise Unavailable("executable-changed" if path == image else "installed-resource-changed")
        except OSError as error:
            raise Unavailable("installed-file-unavailable") from error

    try:
        files = {image: image_stamp(game)}
        tables = []
        for english, (name, size, digest) in zip((False, True), _TABLES, strict=True):
            path = game / name
            raw, files[path] = read_snapshot(path, size, "installed-resource")
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise Unavailable("installed-resource-fingerprint")
            tables.append(_titles(raw, english=english))
        jp, en = tables
        if any((jp[k].flags, jp[k].trailer) != (en[k].flags, en[k].trailer) for k in jp):
            raise Unavailable("quest-table-pair-mismatch")
        verify_files()
    except Unavailable as error:
        raise ProviderUnavailable(str(error)) from error

    en_name, en_size, en_digest = _TABLES[1]

    def lookup(identity):
        if not isinstance(identity, dict) or identity.keys() != {"key", "japanese_text"}:
            return {"state": "unavailable", "reason": "invalid-identity"}
        key, japanese = identity["key"], identity["japanese_text"]
        if type(key) is not int or not isinstance(japanese, str) or not japanese:
            return {"state": "unavailable", "reason": "invalid-identity"}
        if key not in jp:
            return {"state": "unavailable", "reason": "quest-record-unavailable"}
        if jp[key].text != japanese:
            return {"state": "unavailable", "reason": "quest-title-mismatch"}
        try:
            verify_files()
        except Unavailable as error:
            return {"state": "unavailable", "reason": str(error)}
        record = en[key]
        source = {"filename": en_name, "executable_sha256": IMAGE_SHA256,
                  "resource_sha256": en_digest, "resource_size": en_size,
                  "record_index": record.index, "key": key, "text_start": record.start, "text_end": record.end}
        return {"state": "available", "method": "conservative", "text": record.text, "source": source}

    return lookup
