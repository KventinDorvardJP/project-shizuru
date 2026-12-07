"""Private, bounded storage for the CS3 native renderer observer."""

import gzip
import hashlib
import json
import os
import re
from collections import OrderedDict, deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Condition, Lock, Thread
from time import perf_counter_ns, time_ns

from . import sen3
from .capture import status

SCHEMA = "shizuru.cs3-native-specimen"
VERSION = 1
MAX_PACKET = 2 * 1024 * 1024
SPECIMEN_DIRECTORY = Path(__file__).resolve().parents[1] / ".local" / "cs3-specimens"
FILE_NAME = re.compile(r"cs3-\d+-[0-9a-f]{32}-\d+-(failure|control)\.json\.gz")


@dataclass(frozen=True)
class SpecimenLimits:
    files: int = 24
    bytes: int = 16 * 1024 * 1024
    controls: int = 4

    @classmethod
    def from_environment(cls):
        def option(name, default, low, high):
            try:
                value = int(os.environ.get(name, default))
            except ValueError:
                raise ValueError(f"{name} must be an integer from {low} to {high}") from None
            if not low <= value <= high:
                raise ValueError(f"{name} must be an integer from {low} to {high}")
            return value

        files = option("SHIZURU_SPECIMEN_FILES", 24, 1, 256)
        mib = option("SHIZURU_SPECIMEN_MIB", 16, 1, 256)
        controls = option("SHIZURU_SPECIMEN_CONTROLS", min(4, files), 0, files)
        return cls(files, mib * 1024 * 1024, controls)


class ViewportHistory:
    def __init__(self):
        self.lock = Lock()
        self.events = deque(maxlen=32)
        self.evicted = 0

    def add(self, event):
        fields = ("pid", "revision", "epoch", "X", "Y", "Width", "Height", "Dpi")
        if any(type(event.get(key)) is not int for key in fields):
            return
        observed = event.get("observed_ns")
        epoch = event.get("epoch_ns")
        if any(not isinstance(value, str) or not value.isascii() or not value.isdigit() or len(value) > 24
               for value in (observed, epoch)):
            return
        point = {key: event[key] for key in fields}
        point.update(observed_ns=observed, epoch_ns=epoch, state=str(event.get("State", ""))[:32],
                     full_client=event.get("full_client") is True)
        with self.lock:
            if len(self.events) == self.events.maxlen:
                self.evicted += 1
            self.events.append(point)

    def for_occurrence(self, pid, start, end):
        if start is None:
            return {"state": "capture-clock-missing"}
        with self.lock:
            matching = [event for event in self.events if event["pid"] == pid]
            evicted = self.evicted
        before = [event for event in matching if int(event["observed_ns"]) <= int(start)]
        during = [event for event in matching if int(start) < int(event["observed_ns"]) <= int(end or start)]
        return {"state": "observed" if before else "no-contemporaneous-snapshot", "at_capture": before[-1] if before else None,
                "changes": during, "history_evicted": evicted}


@contextmanager
def directory_lock(directory):
    # One short cross-process lock protects pruning and atomic replacement.
    import msvcrt

    with (directory / ".write-lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


class SpecimenWriter:
    """The Frida receiver enqueues snapshots. Only this worker compresses or touches disk."""

    def __init__(self, limits, session_id, pid, source, viewport=None, *, directory=SPECIMEN_DIRECTORY):
        self.directory = directory
        self.limits = limits
        self.viewport = viewport
        self.identity = {"session_id": session_id, "pid": pid, "started_unix_ns": str(time_ns()),
                         "executable": sen3.IMAGE_NAME, "executable_sha256": sen3.IMAGE_SHA256,
                         "observer_bundle_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest()}
        self.pending = OrderedDict()
        self.condition = Condition()
        self.closing = False
        self.positions = OrderedDict()
        self.stats = dict(written=0, bytes_written=0, queue_dropped=0, queue_coalesced=0,
                          queue_high_water=0, disk_errors=0, skipped=0, pruned=0)
        self.transport = {"dropped": 0, "coalesced": 0}
        self.worker = Thread(target=self._consume, name="cs3-specimens", daemon=True)
        self.worker.start()
        status(f"CS3 specimens enabled. Local directory {directory}")

    def position(self, event):
        page = event.get("page_id")
        if page is None:
            return
        history = self.positions.setdefault(page, deque(maxlen=12))
        if len(self.positions) > 12:
            self.positions.popitem(last=False)
        summary = {key: value for key, value in event.items()
                   if key not in {"cells", "text", "lookup_text", "lookup_indices", "native_lines"}}
        summary.update(cell_count=len(event.get("cells", ())), received_qpc_ns=str(perf_counter_ns()))
        history.append(summary)

    def submit(self, packet):
        self.transport = {key: max(self.transport[key], packet["transport"][key]) for key in self.transport}
        positions = list(self.positions.get(packet["page_id"], ()))
        host_failure = next((event for event in positions if event.get("state") == "unavailable"), None)
        if packet["first_failure"] is None and host_failure is not None:
            packet = {**packet, "kind": "failure", "first_failure": {
                "reason": host_failure.get("detail", "host-mapping-unavailable"),
                "received_qpc_ns": host_failure["received_qpc_ns"], "mapper": host_failure.get("position_source"),
            }}
        if (packet["final"] and packet.get("recovery_invocation") is not None
                and (packet["first_failure"] or {}).get("reason") == "observed-no-draw"
                and packet.get("first_renderer_anomaly") is None
                and not packet.get("binding_change") and not packet.get("mapper_failure")
                and not any(event.get("state", event.get("outcome")) == "unavailable" for event in positions)
                and any(event.get("state") == "sampled" and event.get("dismissal_bound") is True for event in positions)):
            # An initial empty reveal followed by qualified geometry supplies a
            # useful control. Keep the early empty invocation inside that file.
            packet = {**packet, "kind": "control"}
        viewport = {"state": "presenter-not-connected"}
        if self.viewport is not None:
            display = packet.get("display") or {}
            end = (packet.get("retirement") or {}).get("qpc_ns") or str(perf_counter_ns())
            viewport = self.viewport.for_occurrence(self.identity["pid"], display.get("captured_ns"), end)
        artifact = {"schema": SCHEMA, "version": VERSION, "session": self.identity, "native": packet,
                    "host_positions": positions, "viewport": viewport,
                    "ocr_frame": {"state": "not-collected"}, "retention": asdict(self.limits)}
        key = packet["record_id"]
        with self.condition:
            if self.closing:
                return
            if key in self.pending:
                self.stats["queue_coalesced"] += 1
            elif len(self.pending) >= 4:
                control = next((other for other, item in self.pending.items() if item["native"]["kind"] == "control"), None)
                self.stats["queue_dropped"] += 1
                if control is None and packet["kind"] == "control":
                    return
                self.pending.pop(control if control is not None else next(iter(self.pending)))
            self.pending[key] = artifact
            self.stats["queue_high_water"] = max(self.stats["queue_high_water"], len(self.pending))
            self.condition.notify()

    def _consume(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending or self.closing)
                if not self.pending:
                    return
                _, artifact = self.pending.popitem(last=False)
                artifact["writer"] = self.stats.copy()
            try:
                self._save(artifact)
            except (OSError, ValueError, OverflowError) as error:
                self.stats["disk_errors"] += 1
                if self.stats["disk_errors"] == 1:
                    status(f"CS3 specimen write failed ({type(error).__name__}): {error}")

    def _save(self, artifact):
        packet = artifact["native"]
        kind = packet["kind"]
        content = json.dumps(artifact, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")
        if len(content) > MAX_PACKET:
            # Preserve a readable explicit loss record instead of a partial JSON stream.
            removed = packet.pop("invocations", [])
            packet["writer_truncated_invocations"] = len(removed)
            content = json.dumps(artifact, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")
            if len(content) > MAX_PACKET:
                raise ValueError("specimen exceeds the uncompressed packet limit")
        compressed = gzip.compress(content, compresslevel=3, mtime=0)
        if len(compressed) > self.limits.bytes:
            self.stats["skipped"] += 1
            return
        if self.directory == SPECIMEN_DIRECTORY and self.directory.resolve() != SPECIMEN_DIRECTORY:
            raise OSError("the default specimen directory must be the local ignored repository directory")
        self.directory.mkdir(parents=True, exist_ok=True)
        session = self.identity
        name = f"cs3-{session['started_unix_ns']}-{session['session_id']}-{packet['record_id']:06d}"
        destination = self.directory / f"{name}-{kind}.json.gz"
        temporary = self.directory / f"{name}-{kind}.json.gz.partial"
        previous = None
        with directory_lock(self.directory):
            # All writers create their temporary files under this lock, so any
            # leftover owned temporary here came from a terminated writer.
            for file in self.directory.iterdir():
                if file.name.endswith(".partial") and FILE_NAME.fullmatch(file.name[:-8]):
                    file.unlink()
            files = []
            for path in self.directory.iterdir():
                match = FILE_NAME.fullmatch(path.name)
                if not match:
                    continue
                size = path.stat().st_size
                if path.name.startswith(f"{name}-"):
                    previous = (path, size)
                else:
                    files.append((path, match[1], size))
            files.sort(key=lambda item: (item[1] != "control", item[0].name))
            total = sum(size for _, _, size in files)
            controls = sum(label == "control" for _, label, _ in files)
            victims = []
            for path, label, size in files:
                if (len(files) - len(victims) < self.limits.files and total + len(compressed) <= self.limits.bytes
                        and controls + (kind == "control") <= self.limits.controls):
                    break
                if kind == "control" and label == "failure":
                    break
                victims.append(path)
                total -= size
                controls -= label == "control"
            if kind == "control" and (len(files) - len(victims) >= self.limits.files
                    or total + len(compressed) > self.limits.bytes or controls >= self.limits.controls):
                if packet["final"] and previous is not None:
                    previous[0].unlink()
                    self.stats["pruned"] += 1
                self.stats["skipped"] += 1
                return
            try:
                temporary.write_bytes(compressed)
                temporary.replace(destination)
                if previous is not None and previous[0] != destination:
                    previous[0].unlink()
                for victim in victims:
                    victim.unlink()
                    self.stats["pruned"] += 1
            finally:
                temporary.unlink(missing_ok=True)
        self.stats["written"] += 1
        self.stats["bytes_written"] += len(compressed)

    def close(self, transport=None):
        with self.condition:
            self.closing = True
            self.condition.notify()
        self.worker.join(timeout=2)
        summary = {**self.stats, "agent_transport": transport or self.transport,
                   "writer_incomplete": self.worker.is_alive()}
        status(f"CS3 specimen writer {json.dumps(summary)}")
