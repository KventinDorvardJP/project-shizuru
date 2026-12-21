"""Private Sen3 dialogue outcomes, durable writer receipts and assessment batches."""

import hashlib
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from time import perf_counter_ns, time_ns
from uuid import uuid4

from shizuru.capture import status
from .sen3_archive import collection_root


ID = re.compile(r"[0-9a-f]{32}")
DB_NAME = "collection.sqlite3"
SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS sessions (
    session TEXT PRIMARY KEY, launch TEXT NOT NULL, metadata TEXT NOT NULL, ended INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS by_launch ON sessions(launch);
CREATE TABLE IF NOT EXISTS occurrences (
    id TEXT PRIMARY KEY, session TEXT NOT NULL REFERENCES sessions(session),
    record INTEGER, final INTEGER NOT NULL, evidence TEXT NOT NULL,
    reasons TEXT NOT NULL, revision INTEGER NOT NULL, processed TEXT,
    UNIQUE(session, record)
);
CREATE INDEX IF NOT EXISTS pending ON occurrences(processed) WHERE reasons <> '{}' AND processed IS NULL;
CREATE INDEX IF NOT EXISTS missing ON occurrences(session) WHERE NOT final;
CREATE TABLE IF NOT EXISTS gaps (
    launch TEXT NOT NULL, session TEXT NOT NULL, reason TEXT NOT NULL, count INTEGER NOT NULL,
    PRIMARY KEY(launch, session, reason)
);
CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY, frozen_ns INTEGER NOT NULL, inventory TEXT NOT NULL,
    accepted TEXT, applied_ns INTEGER, applied TEXT
);
PRAGMA user_version=1;
COMMIT;
"""


def database(root):
    """Open only the local collection ledger. Never seed counts from rolling specimens."""
    root.mkdir(parents=True, exist_ok=True)
    path = root / DB_NAME
    marker = root / ".collection-initialized"
    if marker.exists() and (not path.is_file() or not path.stat().st_size):
        raise OSError("collection ledger missing or empty, restore it before resuming")
    db = sqlite3.connect(path, timeout=3)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        version, = db.execute("PRAGMA user_version").fetchone()
        if version == 0 and not marker.exists():
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
        elif version != 1:
            raise ValueError("unknown collection ledger version")
        db.execute("PRAGMA synchronous=FULL")
        if not marker.exists():
            marker.touch()
        return db
    except BaseException:
        db.close()
        raise


def _json(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)


def _identity(session, page, record=None):
    number = page if page is not None else record
    if type(number) is not int or not 0 < number < 2**53:
        raise ValueError("invalid page or record ID")
    return f"{session}:p{page}" if page is not None else f"{session}:r{record}"


def _index(index):
    if index is None:
        return None
    path = Path(index).absolute()
    details = {"path": str(path), "observed_unix_ns": str(time_ns())}
    try:
        with path.open("rb") as stream:
            details["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError as error:
        details["error"] = type(error).__name__
    return details


def _observation(event, *, archived=False):
    """Retain source locators and timing, without another copy of text, geometry or pixels."""
    kind = event.get("type")
    if kind not in ("active-page", "position-native", "position-ocr", "script-identity", "subtitle-area",
                    "subtitle-placement", "translation-provider", "translation-page"):
        return None
    if kind.startswith("translation-") and event.get("provider") != "cs3-local":
        return None
    skipped = {"cells", "text", "lookup_text", "lookup_indices", "native_lines",
               "terminal_diagnostic", "hybrid_decisions"}
    item = {key: value for key, value in event.items() if key not in skipped}
    cells = event.get("cells")
    if cells is not None:
        item["cell_count"] = len(cells)
        if cells and event.get("position_source") == "native-qualified":
            item["in_bounds"] = all(0 <= c["left"] < c["right"] <= 1920 and
                                    0 <= c["top"] < c["bottom"] <= 1080 for c in cells)
    if not archived:
        item["received_qpc_ns"] = str(perf_counter_ns())
    return item


def _receipt(artifact):
    """Reduce an already verified archive write before crossing the worker queue."""
    session = artifact["session"]
    native = artifact["native"]
    mapper = native.get("mapper_failure") or {}
    receipt = {key: native.get(key) for key in ("page_id", "record_id", "final", "kind", "retirement")}
    receipt.update(type="saved", session_id=session["session_id"], session=session,
                   first_failure=(native.get("first_failure") or {}).get("reason"),
                   qualified_error=(mapper.get("error") or "unbound-position")
                   if mapper.get("mapper") == "native-qualified" else None,
                   positions=[item for event in artifact.get("host_positions", ())
                              if (item := _observation(event, archived=True)) is not None])
    return receipt


def _mapping(events, saved):
    """Only a usable native result can supersede a native failure, including an OCR recovery."""
    native = None
    ocr = False
    for event in [*events, *saved.get("positions", ())]:
        if event["type"] not in ("active-page", "position-native"):
            continue
        source = event.get("position_source")
        state = event.get("state")
        usable = (state == "sampled" and event.get("dismissal_bound") is True
                  and event.get("cell_count", 0) > 0 and event.get("in_bounds") is not False)
        if source == "ocr" and usable:
            ocr = True
        if source != "native-qualified" or native == "qualified":
            continue
        if native is not None and usable and "in_bounds" not in event:
            # An older archived summary can repeat a rejected sample without
            # the bounds verdict. Only fresh positive evidence can recover it.
            continue
        if usable:
            native = "qualified"
        elif state == "unavailable":
            native = event.get("detail") or "native-unavailable"
        elif state == "sampled":
            native = "unusable-native-sample"
    if saved.get("page_id") is None and saved.get("first_failure") == "decode-error":
        native = "decode-error"
    native = native or saved.get("qualified_error") or ("ocr-only" if saved.get("final") and ocr else None)
    return native, ocr


def _english(metadata, events):
    if metadata.get("index") is None:
        return "disabled", None
    provider = metadata.get("provider", {}).get("state")
    if provider == "unavailable":
        return "provider-unavailable", None
    for event in reversed(events):
        if event["type"] == "script-identity":
            break  # A newer identity superseded the previous translation request.
        if event["type"] != "translation-page":
            continue
        if event.get("state") == "available":
            return "available", None
        if event.get("state") == "unavailable" and event.get("identity_status") == "awaiting-textbox":
            return "awaiting-textbox", None
        if event.get("state") == "unavailable" and provider == "ready":
            return "unavailable", event.get("identity_status") or event.get("reason") or "lookup-unavailable"
        return "unknown", None
    return "pending", None


def _placement(position, events):
    if position not in ("auto", "top", "bottom"):
        return "disabled", None
    result, failure = "unknown", None
    for event in events:
        if event["type"] != "subtitle-placement" or event.get("position") != position:
            continue
        state, reason = event.get("state"), event.get("reason")
        if state == "submitted" and reason in ("bitmap-submitted", "bitmap-reused"):
            result, failure = "submitted", None
        elif (position == "auto" and event.get("eligible") is True and state == "unavailable"
              and reason in ("no-reliable-area", "no-safe-edge")):
            result, failure = "unavailable", reason
        elif state in ("pending", "unknown", "suppressed"):
            # A usable area supersedes an area miss even before the renderer
            # chooses an edge. A clear alone says nothing about placement.
            area = (event.get("area_available") is True or event.get("area")
                    or reason in ("awaiting-renderer", "awaiting-bitmap"))
            if event.get("edge") in ("top", "bottom") or (failure == "no-reliable-area" and area):
                result, failure = state, None
            elif result not in ("submitted", "unavailable"):
                result = state
    return result, failure


def _outcomes(metadata, evidence):
    """Classify independent decisions. Recorder retention labels are not mapping results."""
    saved = evidence.get("saved", {})
    events = evidence["events"]
    final = saved.get("final") is True
    native, ocr = _mapping(events, saved)
    english, lookup_error = _english(metadata, events)
    placement, placement_error = _placement(metadata.get("position"), events)
    reasons = {}
    if native and native != "qualified":
        reasons["native"] = native
    if lookup_error:
        reasons["english"] = lookup_error
    if placement_error and english == "available":
        reasons["placement"] = placement_error
    evidence["outcomes"] = {"native": native or ("undecided" if final else "pending"), "ocr": ocr,
                            "english": english, "placement": placement, "visibility": "unverified"}
    # A checkpoint can be replaced or be all that survives an interrupted session.
    return reasons if final else {}


def _record(db, launch, event):
    kind, session = event["type"], event["session_id"]
    if not isinstance(session, str) or not ID.fullmatch(session):
        raise ValueError("invalid attachment ID")
    if kind == "saved" and event["session"].get("collection_launch", launch) != launch:
        raise ValueError("wrong launch on archive receipt")
    row = db.execute("SELECT launch,metadata FROM sessions WHERE session=?", (session,)).fetchone()
    if row and row["launch"] != launch:
        raise ValueError("attachment belongs to a different launch")
    if kind == "session-start":
        db.execute("INSERT INTO sessions(session,launch,metadata) VALUES (?,?,?)",
                   (session, launch, _json(event["metadata"])))
        return
    if row is None:
        if kind != "saved":
            raise ValueError("no matching attachment")
        # A verified archive can survive a crash before the first database commit.
        metadata = {"recovered": True}
        db.execute("INSERT INTO sessions VALUES (?,?,?,1)", (session, launch, _json(metadata)))
        db.execute("INSERT INTO gaps VALUES (?,?,'recovered-without-accounting',1)", (launch, session))
    else:
        metadata = json.loads(row["metadata"])
    if kind == "session-end":
        db.execute("UPDATE sessions SET ended=1 WHERE session=?", (session,))
        return
    if kind == "translation-provider":
        metadata["provider"] = event
        db.execute("UPDATE sessions SET metadata=? WHERE session=?", (_json(metadata), session))
        return

    key = _identity(session, event.get("page_id"), event.get("record_id"))
    old = db.execute("SELECT * FROM occurrences WHERE id=?", (key,)).fetchone()
    evidence = json.loads(old["evidence"]) if old else {"events": []}
    if kind == "saved":
        record = event["record_id"]
        if type(record) is not int or not 0 < record < 2**53 or type(event["final"]) is not bool:
            raise ValueError("invalid specimen receipt")
        if old and old["record"] not in (None, record):
            raise ValueError("conflicting specimen record")
        if evidence.get("saved") == event or (old and old["final"] and not event["final"]):
            return
        evidence["saved"] = event
    else:
        evidence["events"].append(event)
    saved = evidence.get("saved", {})
    reasons = _outcomes(metadata, evidence)
    previous = json.loads(old["reasons"]) if old else {}
    revision = (old["revision"] if old else 0) + (reasons != previous)
    # A later correction may remove an accepted reason. A genuinely new one
    # must stay pending even if a prior revision of this page was assessed.
    processed = old["processed"] if old and all(previous.get(k) == v for k, v in reasons.items()) else None
    db.execute("""
        INSERT INTO occurrences VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET record=excluded.record, final=excluded.final,
            evidence=excluded.evidence, reasons=excluded.reasons, revision=excluded.revision,
            processed=excluded.processed""",
               (key, session, saved.get("record_id"), bool(saved.get("final")), _json(evidence),
                _json(reasons), revision, processed))


def counts(db, launch=None):
    def totals(where, params=()):
        row = db.execute(f"""
            SELECT count(*) AS total, count(json_extract(reasons,'$.native')) AS native,
                   count(json_extract(reasons,'$.english')) AS english,
                   count(json_extract(reasons,'$.placement')) AS placement
            FROM occurrences WHERE reasons <> '{{}}' AND {where}""", params).fetchone()
        return dict(row)

    gaps, = db.execute("SELECT coalesce(sum(count),0) FROM gaps WHERE ? IS NULL OR launch=?",
                       (launch, launch)).fetchone()
    missing, = db.execute("""SELECT count(*) FROM occurrences JOIN sessions USING(session)
                             WHERE ended AND NOT final AND (? IS NULL OR launch=?)""",
                          (launch, launch)).fetchone()
    return {"type": "collection-counts",
            "session": totals("session IN (SELECT session FROM sessions WHERE launch=?)", (launch,)),
            "pending": totals("processed IS NULL"), "gaps": gaps + missing}


def recover_session(root, session_id, artifacts):
    """Called by archive finalization with the latest verified packet per record."""
    with closing(database(root)) as db:
        for artifact in artifacts:
            receipt = _receipt(artifact)
            launch = receipt["session"].get("collection_launch")
            if not isinstance(launch, str) or not ID.fullmatch(launch) or receipt["session_id"] != session_id:
                raise ValueError("missing or conflicting collection identity")
            with db:
                db.execute("BEGIN IMMEDIATE")
                _record(db, launch, receipt)
        with db:
            db.execute("UPDATE sessions SET ended=1 WHERE session=?", (session_id,))


def session_evidence(root, session_id):
    """Export private observations separately from the immutable specimen files."""
    with closing(database(root)) as db:
        row = db.execute("SELECT launch,metadata FROM sessions WHERE session=?", (session_id,)).fetchone()
        if not row:
            return {"session_id": session_id, "state": "unavailable", "occurrences": []}
        items = [{"id": item["id"], "revision": item["revision"], "reasons": json.loads(item["reasons"]),
                  **json.loads(item["evidence"])}
                 for item in db.execute("SELECT * FROM occurrences WHERE session=? ORDER BY record", (session_id,))]
        metadata = json.loads(row["metadata"])
        gaps = dict(db.execute("""SELECT reason,sum(count) FROM gaps
                                  WHERE launch=? AND session IN ('',?) GROUP BY reason""",
                               (row["launch"], session_id)))
        missing = sum(not item.get("saved", {}).get("final") for item in items)
        if missing:
            gaps["missing-final"] = missing
        return {"session_id": session_id, "launch": row["launch"], "metadata": metadata,
                "gaps": gaps, "occurrences": items}


class Collection:
    """One bounded accounting worker per overlay launch, across game attachments."""

    def __init__(self, emit, *, official_index=None, auto_subtitles=False, root=None, launch=None):
        self.launch = launch or os.environ.get("SHIZURU_COLLECTION_LAUNCH") or uuid4().hex
        if not ID.fullmatch(self.launch):
            raise ValueError("expected a 32-digit lowercase hexadecimal collection launch ID")
        self.root = root
        self.emit = emit
        self.index = official_index
        self.position = ("off" if official_index is None else "auto" if auto_subtitles else
                         os.environ.get("SHIZURU_SUBTITLE_POSITION", "unknown"))
        self.log = os.environ.get("SHIZURU_COLLECTION_LOG")
        self.session = ""
        self.queue = Queue(maxsize=256)
        self.stopping = Event()
        self.loss = Counter()
        self.lock = Lock()
        self.retry = []
        self.last = None
        self.worker = Thread(target=self._run, name="cs3-collection", daemon=True)
        self.worker.start()

    def gap(self, reason):
        with self.lock:
            self.loss[self.session, reason] += 1

    def _submit(self, event):
        try:
            self.queue.put_nowait(event)
        except Full:
            self.gap("accounting-queue-full")

    def attach(self, identity):
        self.session = identity["session_id"]
        self._submit({"type": "session-start", "session_id": self.session,
                      "metadata": {**identity, "log": self.log, "position": self.position}})

    def detach(self):
        self._submit({"type": "session-end", "session_id": self.session})
        self.session = ""

    def observe(self, event):
        try:
            item = _observation(event)
            if item is not None:
                self._submit(item)
        except (KeyError, TypeError, ValueError):
            self.gap("invalid-observation")

    def saved(self, artifact):
        try:
            self._submit(_receipt(artifact))
        except (KeyError, TypeError, ValueError):
            self.gap("invalid-archive-receipt")

    def _run(self):
        while True:
            try:
                with closing(database(self.root or collection_root())) as db:
                    self._serve(db)
                return
            except (OSError, sqlite3.Error, ValueError) as error:
                if self.last is None or not self.last.get("unavailable"):
                    status(f"CS3 collection accounting unavailable ({type(error).__name__}): {error}")
                    self.gap("accounting-unavailable")
                    zeros = dict(total=0, native=0, english=0, placement=0)
                    previous = self.last or dict(type="collection-counts", session=zeros, pending=zeros, gaps=0)
                    self.last = {**previous, "gaps": previous["gaps"] + 1, "unavailable": True}
                    self.emit(self.last)
                if self.stopping.wait(1):
                    status("CS3 accounting incomplete. Check the ledger and recover the verified session archives.")
                    return

    def _serve(self, db):
        version = None
        while True:
            # data_version also changes on a concurrent assessment or archive recovery.
            current, = db.execute("PRAGMA data_version").fetchone()
            if current != version and not self.retry:
                version = current
                report = counts(db, self.launch)
                if report != self.last:
                    self.emit(report)
                    self.last = report
            batch = self.retry
            if not batch:
                try:
                    batch.append(self.queue.get(timeout=0 if self.stopping.is_set() else 0.5))
                    while len(batch) < 32:
                        batch.append(self.queue.get_nowait())
                except Empty:
                    pass
            with self.lock:
                lost, self.loss = self.loss, Counter()
            if not batch and not lost:
                if self.stopping.is_set() and self.queue.empty():
                    return
                continue
            for item in batch:
                if item["type"] == "session-start" and "index" not in item["metadata"]:
                    item["metadata"]["index"] = _index(self.index)
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    for item in batch:
                        try:
                            _record(db, self.launch, item)
                        except (ValueError, KeyError, TypeError, OverflowError, sqlite3.IntegrityError):
                            lost["", "invalid-accounting-event"] += 1
                    for (session, reason), amount in lost.items():
                        db.execute("""INSERT INTO gaps VALUES (?,?,?,?)
                                      ON CONFLICT DO UPDATE SET count=count+excluded.count""",
                                   (self.launch, session, reason, amount))
            except sqlite3.Error:
                # The transaction rolled back. Retry the same bounded batch
                # before newer events rather than discarding an observation.
                with self.lock:
                    self.loss.update(lost)
                raise
            self.retry = []
            if lost:
                status(f"CS3 collection recording gaps: {dict(lost)}")
            version = None

    def close(self):
        if self.stopping.is_set():
            return
        self.stopping.set()
        self.worker.join(timeout=10)
        if self.worker.is_alive():
            status("CS3 accounting drain timed out. Recover the verified session archives.")
        elif self.last:
            status(f"CS3 collection {_json(self.last)}")


def inventory(db, *, session=None, occurrences=()):
    """A private inventory includes identifiers, reason flags and a decision revision."""
    if session and not ID.fullmatch(session):
        raise ValueError("invalid session ID")
    selected = set(occurrences)
    items = [{"id": row["id"], "record_id": row["record"], "revision": row["revision"],
              "reasons": json.loads(row["reasons"])}
             for row in db.execute("""SELECT * FROM occurrences WHERE reasons <> '{}' AND processed IS NULL
                                      AND (? IS NULL OR session=?) ORDER BY id""", (session, session))
             if not selected or row["id"] in selected]
    if selected and len(selected) != len(items):
        raise ValueError("one or more selected occurrences are not pending")
    return items


def freeze(db, **selection):
    with db:
        db.execute("BEGIN IMMEDIATE")
        items = inventory(db, **selection)
        if not items:
            raise ValueError("no pending failures in selection")
        batch = uuid4().hex
        db.execute("INSERT INTO batches(id,frozen_ns,inventory) VALUES (?,?,?)",
                   (batch, time_ns(), _json(items)))
    return preview(db, batch)


def preview(db, batch):
    row = db.execute("SELECT * FROM batches WHERE id=?", (batch,)).fetchone()
    if row is None:
        raise ValueError("unknown assessment batch")
    items = json.loads(row["inventory"])
    for item in items:
        current = db.execute("SELECT revision,processed FROM occurrences WHERE id=?", (item["id"],)).fetchone()
        if not current or current["revision"] != item["revision"]:
            item["state"] = "changed"
        elif current["processed"] is not None:
            item["state"] = "processed"
        else:
            item["state"] = "pending"
    return {"batch_id": batch, "frozen_ns": row["frozen_ns"], "accepted": row["accepted"],
            "applied_ns": row["applied_ns"], "applied": json.loads(row["applied"] or "[]"),
            "would_process": sum(item["state"] == "pending" for item in items) if not row["accepted"] else 0,
            "inventory": items}


def process(db, batch, owner_accepted):
    """Apply an explicit acceptance to unchanged frozen members in a single transaction."""
    if not owner_accepted.strip():
        raise ValueError("an owner acceptance reference is required")
    with db:
        db.execute("BEGIN IMMEDIATE")
        report = preview(db, batch)
        if report["accepted"] is not None:
            return {**report, "processed_now": 0}
        applied = []
        for item in report["inventory"]:
            if item["state"] == "pending":
                db.execute("UPDATE occurrences SET processed=? WHERE id=?", (batch, item["id"]))
                applied.append(item["id"])
        db.execute("UPDATE batches SET accepted=?,applied_ns=?,applied=? WHERE id=?",
                   (owner_accepted, time_ns(), _json(applied), batch))
        return {**preview(db, batch), "processed_now": len(applied)}
