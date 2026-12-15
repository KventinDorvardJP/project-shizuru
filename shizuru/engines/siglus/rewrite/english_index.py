"""Build and read the private Rewrite+ English correspondence metadata index."""

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import astuple, dataclass, fields
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import error as StructError
from tempfile import TemporaryDirectory

from shizuru.translation import ProviderUnavailable
from . import english, english_format, english_voice
from .english_format import FormatError, Record


DEFAULT_INDEX = Path(__file__).resolve().parents[4] / ".local" / "rewrite" / "english.sqlite"
SCHEMA_VERSION = 1
_APPLICATION_ID = 0x535A5257  # SZRW
_POLICIES = ("strict", "record-candidate")
_STRICT_METHODS = {"exact-structure", "anchored-structure", "unique-voice"}
_VOICED_METHOD = "voiced-candidate"
_NO_MATCH = "no-matching-structure"
_METHODS = _STRICT_METHODS | {"record-only", "narration-candidate", _VOICED_METHOD}
_REASONS = {
    "invalid-identity", "japanese-instruction-or-span-mismatch", _NO_MATCH,
    "unsupported-page-boundary", "japanese-body-mismatch", "conflicting-page-context",
    "unverified-page-boundary", "invalid-scene-or-literal",
}
_RECORD_FIELDS = tuple(field.name for field in fields(Record))
_SCHEMA = {
    "provenance": """CREATE TABLE provenance (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT, WITHOUT ROWID""",
    "scene_pair": """CREATE TABLE scene_pair (
    jp_slot INTEGER PRIMARY KEY CHECK (jp_slot >= 0),
    en_slot INTEGER NOT NULL UNIQUE CHECK (en_slot >= 0),
    jp_digest TEXT NOT NULL CHECK (length(jp_digest) = 64),
    en_digest TEXT NOT NULL CHECK (length(en_digest) = 64),
    jp_bytes INTEGER NOT NULL CHECK (jp_bytes > 0),
    en_bytes INTEGER NOT NULL CHECK (en_bytes > 0)
) STRICT, WITHOUT ROWID""",
    "en_record": """CREATE TABLE en_record (
    jp_slot INTEGER NOT NULL REFERENCES scene_pair(jp_slot),
    pc INTEGER NOT NULL,
    string_id INTEGER NOT NULL,
    read_flag INTEGER NOT NULL,
    line INTEGER NOT NULL,
    string_offset INTEGER NOT NULL,
    units INTEGER NOT NULL,
    PRIMARY KEY (jp_slot, pc)
) STRICT, WITHOUT ROWID""",
    "jp_record": """CREATE TABLE jp_record (
    jp_slot INTEGER NOT NULL REFERENCES scene_pair(jp_slot),
    pc INTEGER NOT NULL,
    string_id INTEGER,
    read_flag INTEGER NOT NULL,
    line INTEGER NOT NULL,
    string_offset INTEGER,
    units INTEGER,
    strict_outcome TEXT NOT NULL,
    candidate_outcome TEXT NOT NULL,
    en_pc INTEGER,
    helper_label INTEGER,
    PRIMARY KEY (jp_slot, pc),
    FOREIGN KEY (jp_slot, en_pc) REFERENCES en_record(jp_slot, pc)
) STRICT, WITHOUT ROWID""",
}
_CONTENT_KEYS = {"scene_pair": "jp_slot", "en_record": "jp_slot, pc", "jp_record": "jp_slot, pc"}
_LOOKUP = """SELECT s.en_slot, s.jp_digest, s.en_digest, s.jp_bytes, s.en_bytes,
       j.string_id, j.read_flag, j.line, j.string_offset, j.units,
       j.strict_outcome, j.candidate_outcome, j.en_pc, j.helper_label,
       e.string_id, e.read_flag, e.line, e.string_offset, e.units
FROM jp_record j
JOIN scene_pair s USING (jp_slot)
LEFT JOIN en_record e ON e.jp_slot = j.jp_slot AND e.pc = j.en_pc
WHERE j.jp_slot = ? AND j.pc = ?"""


class IndexUnavailable(Exception):
    """The metadata index cannot be used. Codes are safe for diagnostics."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Entry:
    jp: Record
    en: Record | None
    jp_digest: str
    en_digest: str
    jp_bytes: int
    en_bytes: int
    method: str | None
    reason: str | None
    helper: dict[str, int] | None


def _provenance():
    generator = sha256()
    for module in (__file__, english.__file__, english_format.__file__, english_voice.__file__):
        generator.update(sha256(Path(module).read_bytes().replace(b"\r\n", b"\n")).digest())
    return dict(
        generator=generator.hexdigest(), reader=english_format.PINNED_READER, reader_profile="0",
        executable=json.dumps(english._IMAGE), japanese=json.dumps(english._JP),
        english=json.dumps(english._EN), scope="paired-baseline-and-voiced-candidates",
    )


def _content_digest(db):
    """Detect accidental changes to matching metadata, including valid-looking edits."""
    digest = sha256()
    for table, keys in _CONTENT_KEYS.items():
        digest.update(table.encode("ascii") + b"\n")
        columns = ", ".join(column[1] for column in db.execute(f"PRAGMA table_info({table})"))
        for (data,) in db.execute(f"SELECT CAST(json_array({columns}) AS BLOB) FROM {table} ORDER BY {keys}"):
            digest.update(data)
            digest.update(b"\n")
    return digest.hexdigest()


def _check_integrity(db):
    if (db.execute("PRAGMA integrity_check(1)").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone() is not None):
        raise IndexUnavailable("index-invalid")


def _check_schema(db):
    if (db.execute("PRAGMA application_id").fetchone() != (_APPLICATION_ID,)
            or db.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,)):
        raise IndexUnavailable("index-stale")
    if dict(db.execute("SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL")) != _SCHEMA:
        raise IndexUnavailable("index-invalid")


def _stamp(path):
    return english._stamp(path.stat())


def _require_no_sidecars(path):
    # A published build uses the default rollback journal, closed before replacement.
    # A leftover or active journal could reinterpret an otherwise verified main file.
    for suffix in ("-wal", "-shm", "-journal"):
        try:
            path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            continue
        raise IndexUnavailable("index-changed")


def _valid_digest(digest):
    return len(digest) == 64 and all(char in "0123456789abcdef" for char in digest)


def _valid_record(record, scene_bytes, *, literal=False):
    span = (record.string_id, record.string_offset, record.units)
    if not 0 <= record.pc <= scene_bytes - 5 or record.line < -1:
        return False
    if span == (None, None, None):
        return not literal
    if any(value is None or value < 0 for value in span):
        return False
    if 2 * (record.string_offset + record.units) > scene_bytes:
        return False
    return not literal or (record.pc >= 9 and record.read_flag >= 0 and record.line >= 0 and record.units > 0)


def _check_outcomes(strict, candidate, target, label):
    if (strict not in _STRICT_METHODS | _REASONS or candidate not in _METHODS | _REASONS
            or (strict in _STRICT_METHODS and strict != candidate)
            or ((candidate in _STRICT_METHODS) != (strict in _STRICT_METHODS))
            or ((candidate in _METHODS) != (target is not None))
            or (candidate == _VOICED_METHOD and strict != _NO_MATCH)
            or ((candidate == "narration-candidate") != (label is not None))
            or (label is not None and label not in (2, 17))):
        raise IndexUnavailable("index-invalid")


def _sqlite_read_error(error):
    # Extended SQLite result codes carry the primary code in the low byte.
    primary = getattr(error, "sqlite_errorcode", 0) & 0xff
    return "index-unreadable" if primary == sqlite3.SQLITE_CANTOPEN else "index-invalid"


class Index:
    """Verified read-only metadata from a trusted local build.

    The checksum detects corruption and accidental edits. It cannot authenticate
    an index someone else generated. The caller verifies original archive spans.
    """

    def __init__(self, path=DEFAULT_INDEX):
        self._path = Path(path).absolute()
        self._db = None
        try:
            self._stamp = _stamp(self._path)
        except FileNotFoundError:
            raise IndexUnavailable("index-missing") from None
        except OSError:
            raise IndexUnavailable("index-unreadable") from None
        try:
            _require_no_sidecars(self._path)
            db = self._db = sqlite3.connect(self._path.as_uri() + "?mode=ro", uri=True, timeout=0)
            db.execute("PRAGMA trusted_schema = OFF")
            db.execute("PRAGMA query_only = ON")
            _check_schema(db)
            stored = dict(db.execute("SELECT key, value FROM provenance"))
            digest = stored.pop("content_sha256", None)
            if stored != _provenance():
                raise IndexUnavailable("index-stale")
            _check_integrity(db)
            if digest != _content_digest(db):
                raise IndexUnavailable("index-invalid")
            self._check_unchanged()
        except BaseException as exc:
            self.close()
            if isinstance(exc, sqlite3.Error):
                raise IndexUnavailable(_sqlite_read_error(exc)) from None
            if isinstance(exc, (OSError, UnicodeError)):
                raise IndexUnavailable("index-unreadable") from None
            raise

    def _check_unchanged(self):
        try:
            if _stamp(self._path) == self._stamp:
                _require_no_sidecars(self._path)
                return
        except OSError:
            pass
        raise IndexUnavailable("index-changed") from None

    def close(self):
        db, self._db = self._db, None
        if db is not None:
            try:
                db.close()
            except sqlite3.Error:
                pass

    def lookup(self, slot: int, pc: int, policy: str):
        if self._db is None:
            raise IndexUnavailable("index-closed")
        if policy not in _POLICIES:
            raise ValueError("invalid Rewrite+ index policy")
        if any(type(value) is not int or not 0 <= value < 2**63 for value in (slot, pc)):
            return None
        try:
            self._check_unchanged()
            row = self._db.execute(_LOOKUP, (slot, pc)).fetchone()
            self._check_unchanged()
            if row is None:
                return None
            return _entry(slot, pc, policy, row)
        except sqlite3.Error as exc:
            raise IndexUnavailable(_sqlite_read_error(exc)) from None
        except (ValueError, TypeError):
            raise IndexUnavailable("index-invalid") from None


def _entry(slot, pc, policy, row):
    peer, jp_digest, en_digest, jp_bytes, en_bytes = row[:5]
    jp = Record(slot, pc, *row[5:10])
    strict, candidate, en_pc, label = row[10:14]
    _check_outcomes(strict, candidate, en_pc, label)
    outcome = strict if policy == "strict" else candidate
    method = outcome if outcome in _METHODS else None
    if not (_valid_digest(jp_digest) and _valid_digest(en_digest)
            and en_bytes > 0 and peer >= 0 and _valid_record(jp, jp_bytes, literal=bool(method))):
        raise IndexUnavailable("index-invalid")
    if not method:
        return Entry(jp, None, jp_digest, en_digest, jp_bytes, en_bytes, None, outcome, None)
    en = Record(peer, en_pc, *row[14:])
    if not _valid_record(en, en_bytes, literal=True):
        raise IndexUnavailable("index-invalid")
    helper = None
    if label is not None:
        jp_target, en_target = english._NARRATION_TARGETS
        helper = {"japanese_scene": jp_target, "english_scene": en_target, "label": label}
    return Entry(jp, en, jp_digest, en_digest, jp_bytes, en_bytes, method, None, helper)


def _identity(reader, scene, record):
    # A modeled complete occurrence. Live identity and consumed text are independent checks.
    return dict(scene=record.scene, pc=record.pc, stringId=record.string_id, readFlag=record.read_flag,
                line=record.line, stringOffset=record.string_offset, units=record.units,
                sceneBytes=len(scene.data), sceneSha256=scene.digest, prefixSha256=reader.jp.prefix_sha256,
                text=scene.literal(record), page=1, storageGeneration=1)


def _pair_rows(strict, candidate, slot, peer, left, right):
    jp_rows, en_rows = {}, {}
    alignment = english._align(left, right)
    strict.cached = candidate.cached = slot, left, right, alignment
    try:
        for statement in left.statements:
            for record in statement.records:
                if (record.scene != slot or record.pc in jp_rows
                        or not _valid_record(record, len(left.data))):
                    raise IndexUnavailable("index-invalid")
                jp_rows[record.pc] = _build_row(strict, candidate, record, left, right, peer, en_rows)
    finally:
        strict.cached = candidate.cached = None
    _add_voiced_rows(slot, peer, left, right, alignment[1], jp_rows, en_rows)
    return sorted(jp_rows.values()), [en_rows[pc] for pc in sorted(en_rows)]


def _add_voiced_rows(slot, peer, left, right, matches, jp_rows, en_rows):
    strict = {pc: row[9] for pc, row in jp_rows.items() if row[7] in _STRICT_METHODS}
    proposed = english_voice.additions(left, right, matches, strict)
    if proposed.keys() - jp_rows.keys():
        raise IndexUnavailable("index-invalid")
    # An addition must leave every #52 result and every already claimed target intact.
    eligible = {pc: target for pc, target in proposed.items()
                if jp_rows[pc][7:] == (_NO_MATCH, _NO_MATCH, None, None) and target.pc not in en_rows}
    claims = Counter(target.pc for target in eligible.values())
    for pc, target in eligible.items():
        if claims[target.pc] != 1:
            continue
        _add_target(slot, peer, target, right, en_rows)
        _check_outcomes(_NO_MATCH, _VOICED_METHOD, target.pc, None)
        jp_rows[pc] = (*jp_rows[pc][:8], _VOICED_METHOD, target.pc, None)


def _build_row(strict, candidate, record, left, right, peer, en_rows):
    strict_outcome = candidate_outcome = "invalid-identity"
    en_pc = label = None
    if record.string_id is not None and record.units:
        key = _identity(candidate, left, record)
        a, b = strict(key), candidate(key)
        strict_outcome = a.get("method") or a["reason"]
        candidate_outcome = b.get("method") or b["reason"]
        if "method" in b:
            source = b["source"]["english"]
            en = Record(*(source[name] for name in _RECORD_FIELDS))
            _add_target(record.scene, peer, en, right, en_rows)
            en_pc = en.pc
            if "helper" in b["source"]:
                helper = b["source"]["helper"]
                jp_target, en_target = english._NARRATION_TARGETS
                label = helper["label"]
                if helper != {"japanese_scene": jp_target, "english_scene": en_target, "label": label}:
                    raise IndexUnavailable("index-invalid")
            if "method" in a and (a["source"]["english"] != source or a["text"] != b["text"]):
                raise IndexUnavailable("index-invalid")
    _check_outcomes(strict_outcome, candidate_outcome, en_pc, label)
    return (*astuple(record), strict_outcome, candidate_outcome, en_pc, label)


def _add_target(slot, peer, record, scene, en_rows):
    statement = scene.by_pc.get(record.pc)
    if (record.scene != peer or not _valid_record(record, len(scene.data), literal=True)
            or statement is None or scene.statements[statement].records != (record,)):
        raise IndexUnavailable("index-invalid")
    en_rows[record.pc] = (slot, *astuple(record)[1:])


def _write_index(path, candidate, provenance):
    strict = english._Reader(candidate.jp, candidate.en, candidate.files, "strict")
    counts = {policy: Counter() for policy in _POLICIES}
    pairs = en_targets = 0
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        for statement in _SCHEMA.values():
            db.execute(statement)
        for slot, name in enumerate(candidate.jp.names):
            peer = candidate.en.slots.get(name)
            if peer is None:
                continue
            left, right = candidate.jp.scene(slot), candidate.en.scene(peer)
            jp_rows, en_rows = _pair_rows(strict, candidate, slot, peer, left, right)
            db.execute("INSERT INTO scene_pair VALUES (?, ?, ?, ?, ?, ?)",
                       (slot, peer, left.digest, right.digest, len(left.data), len(right.data)))
            db.executemany("INSERT INTO en_record VALUES (?, ?, ?, ?, ?, ?, ?)", en_rows)
            db.executemany("INSERT INTO jp_record VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", jp_rows)
            counts["strict"].update(row[7] for row in jp_rows)
            counts["record-candidate"].update(row[8] for row in jp_rows)
            pairs += 1
            en_targets += len(en_rows)
            del left, right, jp_rows, en_rows
        if not pairs:
            raise IndexUnavailable("index-invalid")
        stamped = dict(provenance, content_sha256=_content_digest(db))
        db.executemany("INSERT INTO provenance VALUES (?, ?)", sorted(stamped.items()))
    return dict(pairs=pairs, english_targets=en_targets, policies=counts)


def build(image: Path, path=DEFAULT_INDEX):
    """Build offline from the verified #52 resources and publish one complete SQLite file."""
    path = Path(path).absolute()
    try:
        candidate = english.open_official_english(image, "record-candidate")
        if path.resolve() in {resource.resolve() for resource in candidate.files}:
            raise IndexUnavailable("index-unwritable")
        started = _provenance()
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp) / "english.sqlite"
            summary = _write_index(staged, candidate, started)
            with closing(Index(staged)):
                summary.update(bytes=staged.stat().st_size, sha256=sha256(staged.read_bytes()).hexdigest())
            if not english._unchanged(candidate.files) or started != _provenance():
                raise IndexUnavailable("index-changed")
            _require_no_sidecars(path)
            staged.replace(path)
    except (FormatError, StructError, UnicodeError, sqlite3.Error):
        raise IndexUnavailable("index-invalid") from None
    except OSError:
        raise IndexUnavailable("index-unwritable") from None
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("build", help="generate the private index from the original game files")
    prepare.add_argument("game_directory", type=Path)
    args = parser.parse_args()
    try:
        summary = build(args.game_directory / english.IMAGE_NAME)
    except (IndexUnavailable, ProviderUnavailable) as exc:
        parser.exit(1, f"Rewrite+ English index build failed ({exc}).\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
