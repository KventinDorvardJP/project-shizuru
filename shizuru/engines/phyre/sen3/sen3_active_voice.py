"""Read the selected official CS3 Active Voice line from verified installed tables."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import struct

from .sen3 import IMAGE_NAME, IMAGE_SHA256
from .sen3_localization import Unavailable, _stamp, image_stamp, read_snapshot
from shizuru.translation import ProviderUnavailable


_TABLES = (
    ("data/text/dat/t_active.tbl", 66583, "4d9b852bbaec72976a5110114830a0ab78b21365d9c92bd72d7a26f2cd7b0c01"),
    ("data/text/dat_en/t_active.tbl", 60469, "67a696c4aa89ad5848d2cedc5d041bfad46a79d0656e5cb57b2a90123e105f96"),
)
_RECORD_COUNT = 592
_ROW_TAG = b"ActiveVoiceTableData\0"
_TAIL_SIZE = 20
_RECORD_FIELDS = ("group_id", "record_id", "line_no", "voice_id")
_IDENTITY_FIELDS = {*_RECORD_FIELDS, "record_index", "japanese_text"}


@dataclass(frozen=True)
class _Record:
    fields: tuple[int, int, int, int]
    prefix: bytes
    tail: bytes
    text_start: int
    text_end: int

    def text(self, table):
        return table[self.text_start:self.text_end].decode("utf-8")


def _records(table):
    header = struct.pack("<HI", _RECORD_COUNT, 1) + _ROW_TAG + struct.pack("<I", _RECORD_COUNT)
    if not table.startswith(header):
        raise Unavailable("active-voice-table-format")
    offset = len(header)
    records = []
    try:
        for _ in range(_RECORD_COUNT):
            if not table.startswith(_ROW_TAG, offset):
                raise Unavailable("active-voice-table-format")
            size_at = offset + len(_ROW_TAG)
            size, = struct.unpack_from("<H", table, size_at)
            start = size_at + 2
            offset = start + size
            text_end = offset - _TAIL_SIZE - 1
            # Three words, a NUL-terminated stem, voice and actor words, then terminated text.
            stem_end = table.find(b"\0", start + 6, text_end - 4)
            if offset > len(table) or stem_end <= start + 6:
                raise Unavailable("active-voice-table-format")
            text_start = stem_end + 5
            if table.find(b"\0", text_start, text_end + 1) != text_end:
                raise Unavailable("active-voice-table-format")
            words = struct.unpack_from("<3H", table, start)
            voice_id, = struct.unpack_from("<H", table, stem_end + 1)
            records.append(_Record((*words, voice_id), table[start:text_start],
                                   table[text_end + 1:offset], text_start, text_end))
    except struct.error as error:
        raise Unavailable("active-voice-table-format") from error
    if offset != len(table):
        raise Unavailable("active-voice-table-format")
    if len({record.fields[:3] for record in records}) != _RECORD_COUNT:
        raise Unavailable("active-voice-ambiguous-records")
    return records


def _verify_installation(image, executable, tables):
    try:
        if _stamp(image.stat()) != executable:
            raise Unavailable("executable-changed")
        if any(_stamp(path.stat()) != stamp for path, stamp in tables):
            raise Unavailable("installed-resource-changed")
    except OSError as error:
        raise Unavailable("installed-file-unavailable") from error


def open_active_voice(image):
    """Open a per-attachment lookup using the verified process image's installation."""
    if (not isinstance(image, Path) or len(image.parents) < 3
            or image != image.parents[2] / "bin" / "x64" / IMAGE_NAME):
        raise ProviderUnavailable("invalid-executable-path")
    game = image.parents[2]
    snapshots, tables = [], []
    try:
        executable = image_stamp(game)
        for name, size, digest in _TABLES:
            path = game / name
            raw, stamp = read_snapshot(path, size, "installed-resource")
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise Unavailable("installed-resource-fingerprint")
            tables.append((path, stamp))
            snapshots.append((raw, _records(raw)))
        (jp, jp_records), (en, en_records) = snapshots
        if any(left.prefix != right.prefix or left.tail != right.tail
               for left, right in zip(jp_records, en_records, strict=True)):
            raise Unavailable("active-voice-table-pair-mismatch")
        _verify_installation(image, executable, tables)
    except Unavailable as error:
        raise ProviderUnavailable(str(error)) from error

    en_name, en_size, en_digest = _TABLES[1]

    def lookup(identity):
        if not isinstance(identity, dict) or identity.keys() != _IDENTITY_FIELDS:
            return {"state": "unavailable", "reason": "invalid-identity"}
        index = identity["record_index"]
        fields = tuple(identity[name] for name in _RECORD_FIELDS)
        japanese = identity["japanese_text"]
        if (type(index) is not int or not 0 <= index < len(jp_records)
                or any(type(field) is not int or not 0 <= field <= 0xffff for field in fields)
                or not isinstance(japanese, str) or not japanese):
            return {"state": "unavailable", "reason": "invalid-identity"}

        record = jp_records[index]
        if record.fields != fields:
            return {"state": "unavailable", "reason": "active-voice-record-mismatch"}
        if record.fields[-1] == 0:
            return {"state": "unavailable", "reason": "active-voice-marker"}

        selected = en_records[index]
        try:
            _verify_installation(image, executable, tables)
            if record.text(jp) != japanese:
                return {"state": "unavailable", "reason": "active-voice-text-mismatch"}
            text = selected.text(en)
        except Unavailable as error:
            return {"state": "unavailable", "reason": str(error)}
        except UnicodeDecodeError:
            return {"state": "unavailable", "reason": "active-voice-text-encoding"}

        source = {"filename": en_name, "executable_sha256": IMAGE_SHA256,
                  "resource_sha256": en_digest, "resource_size": en_size,
                  "record_index": index, **dict(zip(_RECORD_FIELDS, selected.fields)),
                  "text_start": selected.text_start, "text_end": selected.text_end}
        return {"state": "available", "method": "conservative", "text": text, "source": source}

    return lookup
