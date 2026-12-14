"""Private #53 metadata index over the accepted Rewrite+ package reader."""

from collections.abc import Iterable
from contextlib import closing
from dataclasses import asdict
import sqlite3
from struct import error as StructError

from shizuru.engines.siglus.rewrite import english
from shizuru.engines.siglus.rewrite.english_format import FormatError, Record, Scene


SCHEMA_VERSION = 1
_PROVENANCE = {"executable", "jp", "en", "generator", "reader", "scope"}
_STRICT = {"exact-structure", "unique-voice", "anchored-structure"}
_BASELINE = _STRICT | {"record-only", "narration-candidate"}
_UNRESOLVED = {"ambiguous", "unmatched", "unsupported"}

_SCHEMA = """
CREATE TABLE provenance (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE scene_pair (
    jp_slot INTEGER PRIMARY KEY CHECK (jp_slot >= 0),
    en_slot INTEGER NOT NULL UNIQUE CHECK (en_slot >= 0),
    jp_digest TEXT NOT NULL CHECK (length(jp_digest) = 64),
    en_digest TEXT NOT NULL CHECK (length(en_digest) = 64),
    jp_bytes INTEGER NOT NULL CHECK (jp_bytes > 0),
    en_bytes INTEGER NOT NULL CHECK (en_bytes > 0)
);
CREATE TABLE relation (
    jp_slot INTEGER NOT NULL REFERENCES scene_pair(jp_slot),
    relation_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN (
        'one-to-one', 'split', 'merge', 'many-to-many', 'ambiguous', 'unmatched', 'unsupported'
    )),
    method TEXT NOT NULL,
    PRIMARY KEY (jp_slot, relation_id)
) WITHOUT ROWID;
CREATE TABLE jp_record (
    jp_slot INTEGER NOT NULL REFERENCES scene_pair(jp_slot),
    pc INTEGER NOT NULL CHECK (pc >= 0),
    string_id INTEGER,
    read_flag INTEGER NOT NULL,
    line INTEGER NOT NULL,
    string_offset INTEGER,
    units INTEGER,
    relation_id INTEGER NOT NULL,
    member_order INTEGER NOT NULL CHECK (member_order >= 0),
    PRIMARY KEY (jp_slot, pc),
    UNIQUE (jp_slot, relation_id, member_order),
    FOREIGN KEY (jp_slot, relation_id) REFERENCES relation(jp_slot, relation_id)
) WITHOUT ROWID;
CREATE TABLE en_record (
    jp_slot INTEGER NOT NULL REFERENCES scene_pair(jp_slot),
    pc INTEGER NOT NULL CHECK (pc >= 0),
    string_id INTEGER,
    read_flag INTEGER NOT NULL,
    line INTEGER NOT NULL,
    string_offset INTEGER,
    units INTEGER,
    relation_id INTEGER,
    member_order INTEGER CHECK (member_order >= 0),
    CHECK ((relation_id IS NULL) = (member_order IS NULL)),
    PRIMARY KEY (jp_slot, pc),
    UNIQUE (jp_slot, relation_id, member_order),
    FOREIGN KEY (jp_slot, relation_id) REFERENCES relation(jp_slot, relation_id)
) WITHOUT ROWID;
CREATE TABLE baseline (
    jp_slot INTEGER NOT NULL,
    jp_pc INTEGER NOT NULL,
    en_pc INTEGER NOT NULL,
    method TEXT NOT NULL,
    PRIMARY KEY (jp_slot, jp_pc),
    FOREIGN KEY (jp_slot, jp_pc) REFERENCES jp_record(jp_slot, pc),
    FOREIGN KEY (jp_slot, en_pc) REFERENCES en_record(jp_slot, pc)
) WITHOUT ROWID;
"""


def create(db: sqlite3.Connection, provenance: dict[str, str]):
    """Initialize a fresh database. The caller commits and publishes the completed build."""
    if provenance.keys() != _PROVENANCE or any(
        not isinstance(value, str) or not value for value in provenance.values()
    ):
        raise ValueError("incomplete index provenance")
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(f"PRAGMA user_version = {SCHEMA_VERSION};\n{_SCHEMA}")
    db.executemany("INSERT INTO provenance VALUES (?, ?)", sorted(provenance.items()))


def _records(scene, slot):
    records = {record.pc: record for statement in scene.statements for record in statement.records}
    if len(records) != sum(len(statement.records) for statement in scene.statements):
        raise ValueError("duplicate compiled text PC")
    if any(record.scene != slot for record in records.values()):
        raise ValueError("compiled record belongs to another scene")
    return records


def _relation_kind(jp, en):
    if len(jp) == len(en) == 1:
        return "one-to-one"
    if len(jp) == 1:
        return "split"
    if len(en) == 1:
        return "merge"
    return "many-to-many"


def _record_rows(jp_slot, records, membership):
    for pc, record in sorted(records.items()):
        yield (
            jp_slot, pc, record.string_id, record.read_flag, record.line, record.string_offset,
            record.units, *membership.get(pc, (None, None)),
        )


def add_pair(
    db: sqlite3.Connection, jp_slot: int, en_slot: int, left: Scene, right: Scene,
    relations: Iterable, baseline: dict[int, tuple[int, str]],
):
    """Archive one complete pair. Relation IDs are the minimum member JP PC."""
    jp, en = _records(left, jp_slot), _records(right, en_slot)
    groups, jp_members, en_members = [], {}, {}
    for relation in relations:
        kinds = {_relation_kind(relation.jp, relation.en)} if relation.en else _UNRESOLVED
        if not relation.jp or not relation.method or relation.kind not in kinds:
            raise ValueError("invalid relation shape or method")
        relation_id = min(relation.jp)
        groups.append((jp_slot, relation_id, relation.kind, relation.method))
        for pcs, records, members in (
            (relation.jp, jp, jp_members), (relation.en, en, en_members)
        ):
            for order, pc in enumerate(pcs):
                if pc not in records or pc in members:
                    raise ValueError("unknown or repeated relation member")
                members[pc] = (relation_id, order)
    if jp_members.keys() != jp.keys():
        raise ValueError("relations do not cover every Japanese record")
    for jp_pc, (en_pc, method) in baseline.items():
        if jp_pc not in jp or en_pc not in en or method not in _BASELINE:
            raise ValueError("invalid accepted baseline mapping")

    db.execute("SAVEPOINT add_pair")
    try:
        db.execute(
            "INSERT INTO scene_pair VALUES (?, ?, ?, ?, ?, ?)",
            (jp_slot, en_slot, left.digest, right.digest, len(left.data), len(right.data)),
        )
        db.executemany("INSERT INTO relation VALUES (?, ?, ?, ?)", sorted(groups))
        db.executemany("INSERT INTO jp_record VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       _record_rows(jp_slot, jp, jp_members))
        db.executemany("INSERT INTO en_record VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       _record_rows(jp_slot, en, en_members))
        db.executemany(
            "INSERT INTO baseline VALUES (?, ?, ?, ?)",
            ((jp_slot, jp_pc, en_pc, method) for jp_pc, (en_pc, method) in sorted(baseline.items())),
        )
    except BaseException:
        db.execute("ROLLBACK TO add_pair")
        raise
    finally:
        db.execute("RELEASE add_pair")


class Lookup:
    """Inspect a built index or reproduce an archived #52 result from original bytes."""

    def __init__(self, db: sqlite3.Connection, provenance: dict[str, str], reader):
        self.db, self.reader = db, reader
        self._cached = None
        # open_official_english already verified these three compressed resources and
        # the reader version. Compare the index provenance without rehashing the files.
        current = {
            "executable": english._IMAGE[2], "jp": english._JP[2], "en": english._EN[2],
        }
        try:
            with self._cursor() as query:
                self.compatible = (
                    provenance.keys() == _PROVENANCE
                    and all(provenance[key] == digest for key, digest in current.items())
                    and query.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)
                    and dict(query.execute("SELECT key, value FROM provenance")) == provenance
                )
        except sqlite3.Error:
            self.compatible = False

    def _cursor(self):
        cursor = self.db.cursor()
        cursor.row_factory = None
        return closing(cursor)

    def inspect(self, slot: int, pc: int):
        """Return sanitized source locators, baseline outcome and proposed group."""
        if not self.compatible:
            return None
        try:
            with self._cursor() as query:
                row = query.execute(
                    """SELECT s.en_slot, s.jp_digest, s.en_digest, s.jp_bytes, s.en_bytes,
                              r.relation_id, r.kind, r.method, b.method,
                              e.pc, e.string_id, e.read_flag, e.line, e.string_offset, e.units
                       FROM jp_record j
                       JOIN scene_pair s USING (jp_slot)
                       JOIN relation r USING (jp_slot, relation_id)
                       LEFT JOIN baseline b ON b.jp_slot = j.jp_slot AND b.jp_pc = j.pc
                       LEFT JOIN en_record e ON e.jp_slot = b.jp_slot AND e.pc = b.en_pc
                       WHERE j.jp_slot = ? AND j.pc = ?""",
                    (slot, pc),
                ).fetchone()
                if row is None:
                    return None
                en_slot, jp_digest, en_digest, jp_bytes, en_bytes, group, kind, method, old, *target = row
                baseline = None
                if old is not None:
                    baseline = {"en_pc": target[0], "method": old, "en": asdict(Record(en_slot, *target))}
                members = {}
                for side, scene_slot in (("jp", slot), ("en", en_slot)):
                    result = query.execute(
                        f"""SELECT pc, string_id, read_flag, line, string_offset, units
                            FROM {side}_record WHERE jp_slot = ? AND relation_id = ?
                            ORDER BY member_order""",
                        (slot, group),
                    )
                    members[side] = [asdict(Record(scene_slot, *record)) for record in result]
        except (sqlite3.Error, OverflowError):
            return None
        return {
            "scene_pair": dict(jp_slot=slot, en_slot=en_slot, jp_digest=jp_digest,
                               en_digest=en_digest, jp_bytes=jp_bytes, en_bytes=en_bytes),
            "baseline": baseline,
            "relation": {"relation_id": group, "kind": kind, "method": method, **members},
        }

    def lookup(self, identity: dict, policy: str = "strict"):
        """Read one accepted official literal with the complete #52 identity."""
        if not self.compatible:
            return english._unavailable("incompatible-index-provenance")
        if policy not in ("strict", "record-candidate") or not english._valid(identity):
            return english._unavailable("invalid-identity-or-policy")
        try:
            result = self._resolve(identity, _STRICT if policy == "strict" else _BASELINE)
        except (sqlite3.Error, OverflowError, FormatError, StructError, UnicodeError):
            return english._unavailable("invalid-index-or-source-span")
        if not english._unchanged(self.reader.files):
            self._cached = None
            return english._unavailable("installation-changed")
        return result

    def _resolve(self, key, methods):
        slot, pc = key["scene"], key["pc"]
        jp, en = self.reader.jp, self.reader.en
        if slot >= len(jp.names) or key["prefixSha256"] != jp.prefix_sha256:
            return english._unavailable("japanese-package-mismatch")
        with self._cursor() as query:
            row = query.execute(
                """SELECT s.en_slot, s.jp_digest, s.en_digest, s.jp_bytes, s.en_bytes, b.method,
                          j.string_id, j.read_flag, j.line, j.string_offset, j.units,
                          e.pc, e.string_id, e.read_flag, e.line, e.string_offset, e.units
                   FROM baseline b
                   JOIN scene_pair s USING (jp_slot)
                   JOIN jp_record j ON j.jp_slot = b.jp_slot AND j.pc = b.jp_pc
                   JOIN en_record e ON e.jp_slot = b.jp_slot AND e.pc = b.en_pc
                   WHERE b.jp_slot = ? AND b.jp_pc = ?""",
                (slot, pc),
            ).fetchone()
        if row is None or row[5] not in methods:
            return english._unavailable("no-accepted-baseline-for-policy")
        peer, jp_digest, en_digest, jp_bytes, en_bytes, method = row[:6]
        if en.slots.get(jp.names[slot]) != peer:
            return english._unavailable("scene-pair-mismatch")
        if (key["sceneSha256"], key["sceneBytes"]) != (jp_digest, jp_bytes):
            return english._unavailable("japanese-scene-mismatch")
        jp_fields = ("stringId", "readFlag", "line", "stringOffset", "units")
        if tuple(key[field] for field in jp_fields) != row[6:11]:
            return english._unavailable("japanese-instruction-or-span-mismatch")
        source_left, source_right = self._scenes((slot, peer, jp_digest, en_digest, jp_bytes, en_bytes))
        if source_left.literal(Record(slot, pc, *row[6:11])) != key["text"]:
            return english._unavailable("japanese-body-mismatch")
        record = Record(peer, *row[11:])
        return {"state": "available", "method": method, "en_pc": record.pc,
                "text": source_right.literal(record)}

    def _scenes(self, source):
        if self._cached is None or self._cached[0] != source:
            self._cached = None
            slot, peer, jp_digest, en_digest, jp_bytes, en_bytes = source
            decoded = []
            for package, index, digest, size in (
                (self.reader.jp, slot, jp_digest, jp_bytes), (self.reader.en, peer, en_digest, en_bytes)
            ):
                raw = package._decode(index, package._key)
                if not raw or len(raw) != size:
                    raise FormatError("decoded scene length mismatch")
                scene = Scene(raw, b"", (), ())
                if scene.digest != digest:
                    raise FormatError("decoded scene digest mismatch")
                decoded.append(scene)
            self._cached = source, tuple(decoded)
        return self._cached[1]
