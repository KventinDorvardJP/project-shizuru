"""Read the selected CS3 battle-panel description from verified installed tables."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import struct

from .sen3 import IMAGE_NAME, IMAGE_SHA256
from .sen3_localization import Unavailable, _stamp, image_stamp, read_snapshot
from shizuru.translation import ProviderUnavailable


_TABLES = (
    ("data/text/dat/t_mons.tbl", 129770, "2caa35dd447e1aa82ef4871748fd12bc90134b2bd94aa2308f3461d39a4dac27"),
    ("data/text/dat_en/t_mons.tbl", 116969, "2d954165fb135eb4661fe3969e738e3d5bda24ebcc22eec9bb857557fe6615c3"),
)
_RECORD_COUNT = 333
_ROW_TAG = b"status\0"
_STATUS_FIELDS_SIZE = 0xc5
_IDENTITY_FIELDS = {"key", "japanese_text"}


@dataclass(frozen=True)
class _Record:
    index: int
    start: int
    name_start: int
    text_start: int
    text_end: int

    def metadata(self, table):
        return table[self.start:self.name_start]

    def text(self, table):
        return table[self.text_start:self.text_end]


def _terminator(table, start, end):
    result = table.find(b"\0", start, end)
    if result < 0:
        raise Unavailable("battle-table-format")
    return result


def _records(table):
    header = (struct.pack("<HI", _RECORD_COUNT, 2) + _ROW_TAG + struct.pack("<I", _RECORD_COUNT)
              + b"char_revise\0" + struct.pack("<I", 0))
    if not table.startswith(header):
        raise Unavailable("battle-table-format")

    offset = len(header)
    records = {}
    for index in range(_RECORD_COUNT):
        size_at = offset + len(_ROW_TAG)
        start = size_at + 2
        if start > len(table) or not table.startswith(_ROW_TAG, offset):
            raise Unavailable("battle-table-format")
        size, = struct.unpack_from("<H", table, size_at)
        offset = start + size
        if offset > len(table):
            raise Unavailable("battle-table-format")

        key_end = _terminator(table, start, offset)
        key = table[start:key_end]
        # Two strings, fixed status fields and a helper string precede the localized fields.
        cursor = key_end + 1
        for _ in range(2):
            cursor = _terminator(table, cursor, offset) + 1
        name_start = _terminator(table, cursor + _STATUS_FIELDS_SIZE, offset) + 1
        name_end = _terminator(table, name_start, offset)
        text_start = name_end + 1
        text_end = _terminator(table, text_start, offset)
        if not key or name_end == name_start or text_end != offset - 1:
            raise Unavailable("battle-table-format")
        if key in records:
            raise Unavailable("battle-ambiguous-records")
        records[key] = _Record(index, start, name_start, text_start, text_end)

    if offset != len(table):
        raise Unavailable("battle-table-format")
    return records


def _verify_installation(files):
    try:
        for path, stamp, change_reason in files:
            if _stamp(path.stat()) != stamp:
                raise Unavailable(change_reason)
    except OSError as error:
        raise Unavailable("installed-file-unavailable") from error


def open_battle(image):
    """Open a per-attachment lookup for an already-qualified battle-panel draw."""
    if (not isinstance(image, Path) or len(image.parents) < 3
            or image != image.parents[2] / "bin" / "x64" / IMAGE_NAME):
        raise ProviderUnavailable("invalid-executable-path")
    game = image.parents[2]
    try:
        files = [(image, image_stamp(game), "executable-changed")]
        snapshots = []
        for name, size, digest in _TABLES:
            path = game / name
            raw, stamp = read_snapshot(path, size, "installed-resource")
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise Unavailable("installed-resource-fingerprint")
            snapshots.append((raw, _records(raw)))
            files.append((path, stamp, "installed-resource-changed"))
        (jp, jp_records), (en, en_records) = snapshots
        if jp_records.keys() != en_records.keys() or any(
                record.metadata(jp) != en_records[key].metadata(en) for key, record in jp_records.items()):
            raise Unavailable("battle-table-pair-mismatch")
        _verify_installation(files)
    except Unavailable as error:
        raise ProviderUnavailable(str(error)) from error

    en_name, en_size, en_digest = _TABLES[1]

    def lookup(identity):
        if not isinstance(identity, dict) or identity.keys() != _IDENTITY_FIELDS:
            return {"state": "unavailable", "reason": "invalid-identity"}
        key, japanese = identity["key"], identity["japanese_text"]
        if not isinstance(key, str) or not key or not isinstance(japanese, str) or not japanese:
            return {"state": "unavailable", "reason": "invalid-identity"}
        try:
            key_bytes, japanese_bytes = key.encode("utf-8"), japanese.encode("utf-8")
        except UnicodeEncodeError:
            return {"state": "unavailable", "reason": "invalid-identity"}

        record = jp_records.get(key_bytes)
        if record is None:
            return {"state": "unavailable", "reason": "battle-record-unavailable"}
        if record.text(jp) != japanese_bytes:
            return {"state": "unavailable", "reason": "battle-text-mismatch"}

        selected = en_records[key_bytes]
        try:
            _verify_installation(files)
            text = selected.text(en).decode("utf-8")
        except Unavailable as error:
            return {"state": "unavailable", "reason": str(error)}
        except UnicodeDecodeError:
            return {"state": "unavailable", "reason": "battle-text-encoding"}
        if not text.strip():
            return {"state": "unavailable", "reason": "battle-text-empty"}

        source = {"filename": en_name, "executable_sha256": IMAGE_SHA256,
                  "resource_sha256": en_digest, "resource_size": en_size, "record_index": selected.index,
                  "text_start": selected.text_start, "text_end": selected.text_end}
        return {"state": "available", "method": "conservative", "text": text, "source": source}

    return lookup
