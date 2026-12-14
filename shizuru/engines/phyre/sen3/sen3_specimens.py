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
from shizuru.capture import status

SCHEMA = "shizuru.cs3-native-specimen"
VERSION = 2
MAX_PACKET = 2 * 1024 * 1024
SPECIMEN_DIRECTORY = Path(__file__).resolve().parents[4] / ".local" / "cs3-specimens"
FILE_NAME = re.compile(r"cs3-\d+-[0-9a-f]{32}-\d+-(failure|control)\.json\.gz")
PIXEL_NAME = re.compile(r"(cs3-\d+-[0-9a-f]{32}-\d+)\.bgra\.gz")


@dataclass(frozen=True)
class SpecimenLimits:
    files: int = 24
    bytes: int = 16 * 1024 * 1024
    controls: int = 4

    @classmethod
    def from_environment(cls, *, ocr=False):
        def option(name, default, low, high):
            try:
                value = int(os.environ.get(name, default))
            except ValueError:
                raise ValueError(f"{name} must be an integer from {low} to {high}") from None
            if not low <= value <= high:
                raise ValueError(f"{name} must be an integer from {low} to {high}")
            return value

        files = option("SHIZURU_SPECIMEN_FILES", 24, 1, 1024)
        mib = option("SHIZURU_SPECIMEN_MIB", 64 if ocr else 16, 1, 8192)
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
                     full_client=event.get("full_client") is True, shift=event.get("shift") is True)
        gesture = event.get("ocr_gesture")
        point["ocr_gesture"] = gesture if type(gesture) is int and 0 <= gesture <= 2**53 - 1 else 0
        hwnd = event.get("hwnd")
        point["hwnd"] = hwnd if isinstance(hwnd, str) and hwnd.isascii() and hwnd.isdigit() and int(hwnd) else None
        subtitle_session, subtitle_page = event.get("subtitle_session"), event.get("subtitle_page")
        if isinstance(subtitle_session, str) and len(subtitle_session) == 32 and type(subtitle_page) is int:
            point.update(subtitle_session=subtitle_session, subtitle_page=subtitle_page)
        with self.lock:
            if self.events and all(self.events[-1][key] == point[key] for key in ("pid", "revision", "observed_ns")):
                self.events[-1] = point
                return
            if len(self.events) == self.events.maxlen:
                self.evicted += 1
            self.events.append(point)

    def latest(self, pid):
        with self.lock:
            latest = self.events[-1] if self.events else None
            return latest if latest and latest["pid"] == pid else None

    def first_change(self, view):
        with self.lock:
            for event in self.events:
                if event["pid"] == view["pid"] and event["epoch"] > view["epoch"]:
                    # A coalesced or evicted transition cannot establish the old end time.
                    return int(event["epoch_ns"]) if event["epoch"] == view["epoch"] + 1 else 0
        return None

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

    def __init__(self, limits, session_id, pid, source, viewport=None, *, directory=SPECIMEN_DIRECTORY, ocr=False):
        self.directory = directory
        self.limits = limits
        self.viewport = viewport
        self.pixel_enabled = ocr
        self.identity = {"session_id": session_id, "pid": pid, "started_unix_ns": str(time_ns()),
                         "executable": sen3.IMAGE_NAME, "executable_sha256": sen3.IMAGE_SHA256,
                         "observer_bundle_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest()}
        self.pending = OrderedDict()
        self.condition = Condition()
        self.closing = False
        self.positions = OrderedDict()
        self.packets = OrderedDict()
        self.ocr_attempts = OrderedDict()
        self.pixels = OrderedDict()
        self.stats = dict(written=0, bytes_written=0, queue_dropped=0, queue_coalesced=0,
                          queue_high_water=0, disk_errors=0, skipped=0, pruned=0)
        self.stats.update(images_written=0, image_bytes_written=0, image_omitted=0, ocr_unassociated=0)
        self.stats.update(save_attempts=0, save_total_ns=0, save_max_ns=0)
        self.transport = {"dropped": 0, "coalesced": 0}
        self.worker = Thread(target=self._consume, name="cs3-specimens", daemon=True)
        self.worker.start()
        status(f"CS3 specimens enabled. Local directory {directory}")

    def position(self, event):
        page = event.get("page_id")
        if page is None:
            return
        history = self.positions.setdefault(page, deque())
        if len(self.positions) > 12:
            self.positions.popitem(last=False)
        summary = {key: value for key, value in event.items()
                   if key not in {"cells", "text", "lookup_text", "lookup_indices", "native_lines"}}
        summary.update(cell_count=len(event.get("cells", ())), received_qpc_ns=str(perf_counter_ns()))
        if len(history) == 12:
            obsolete = next((i for i, item in enumerate(history) if item.get("position_source") == "ocr"), 0)
            del history[obsolete]
        history.append(summary)

    def ocr(self, page, attempt, pixels):
        evidence = self.ocr_attempts.setdefault(page, {"attempts": [], "attempts_omitted": 0})
        attempts = evidence["attempts"]
        if len(self.ocr_attempts) > 12:
            self.ocr_attempts.popitem(last=False)
        if pixels and not any(item.get("image_candidate") for item in attempts):
            self.pixels[page] = pixels
            if len(self.pixels) > 2:
                self.pixels.popitem(last=False)
            attempt["image_candidate"] = True
        attempts.append(attempt)
        if len(attempts) > 4:
            obsolete = next(i for i, item in enumerate(attempts) if not item.get("image_candidate"))
            attempts.pop(obsolete)
            evidence["attempts_omitted"] += 1
        if (packet := self.packets.get(page)) is not None:
            self.submit(packet)

    def submit(self, packet):
        self.transport = {key: max(self.transport[key], packet["transport"][key]) for key in self.transport}
        page = packet["page_id"]
        if self.pixel_enabled and page is not None:
            self.packets[page] = packet
            self.packets.move_to_end(page)
            if len(self.packets) > 12:
                self.packets.popitem(last=False)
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
                and any(event.get("state") == "sampled" and event.get("dismissal_bound") is True and
                        event.get("position_source", "native-qualified") == "native-qualified" for event in positions)):
            # An initial empty reveal followed by qualified geometry supplies a
            # useful control. Keep the early empty invocation inside that file.
            packet = {**packet, "kind": "control"}
        viewport = {"state": "presenter-not-connected"}
        if self.viewport is not None:
            display = packet.get("display") or {}
            end = (packet.get("retirement") or {}).get("qpc_ns") or str(perf_counter_ns())
            viewport = self.viewport.for_occurrence(self.identity["pid"], display.get("captured_ns"), end)
        artifact = {"schema": SCHEMA, "version": VERSION if self.pixel_enabled else 1, "session": self.identity, "native": packet,
                    "host_positions": positions, "viewport": viewport,
                    "ocr_frame": {"state": "not-collected"}, "retention": asdict(self.limits)}
        if self.pixel_enabled:
            evidence = self.ocr_attempts.get(page, {})
            attempts = list(evidence.get("attempts", ()))
            retirement = (packet.get("retirement") or {}).get("qpc_ns")
            if retirement:
                attempts = [self._before_retirement(attempt, int(retirement)) for attempt in attempts]
            artifact["ocr_frame"] = {"state": "attempted" if attempts else "not-attempted", "attempts": attempts,
                                     "attempts_omitted": evidence.get("attempts_omitted", 0),
                                     "image": {"state": "no-pixels"}}
            artifact["_pixels"] = self.pixels.get(page)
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

    @staticmethod
    def _before_retirement(attempt, retirement):
        stamp = attempt["frame"].get("compositor_ns")
        if stamp is None or int(stamp) < retirement:
            return attempt
        return {**attempt, "evidence_omitted": "frame-after-native-retirement", "cells": [],
                "frame": {"compositor_ns": stamp}, "image_candidate": False}

    def _consume(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending or self.closing)
                if not self.pending:
                    return
                _, artifact = self.pending.popitem(last=False)
                artifact["writer"] = self.stats.copy()
            started = perf_counter_ns()
            try:
                self._save(artifact)
            except (OSError, ValueError, OverflowError) as error:
                self.stats["disk_errors"] += 1
                if self.stats["disk_errors"] == 1:
                    status(f"CS3 specimen write failed ({type(error).__name__}): {error}")
            finally:
                elapsed = perf_counter_ns() - started
                self.stats["save_attempts"] += 1
                self.stats["save_total_ns"] += elapsed
                self.stats["save_max_ns"] = max(self.stats["save_max_ns"], elapsed)

    def _inventory(self):
        """Return completed metadata and its associated sidecar sizes under the writer lock."""
        metadata = {}
        images = {}
        with os.scandir(self.directory) as entries:
            for entry in entries:
                filename = entry.name
                if match := FILE_NAME.fullmatch(filename):
                    stem = filename.rsplit("-", 1)[0]
                    metadata.setdefault(stem, []).append((filename, match[1], entry.stat()))
                elif match := PIXEL_NAME.fullmatch(filename):
                    images[match[1]] = entry.stat().st_size
                elif filename.endswith(".partial") and (FILE_NAME.fullmatch(filename[:-8]) or
                                                        PIXEL_NAME.fullmatch(filename[:-8])):
                    (self.directory / filename).unlink()
        for stem in images.keys() - metadata.keys():
            (self.directory / f"{stem}.bgra.gz").unlink()
        files = []
        for stem, checkpoints in metadata.items():
            # An interrupted change of classification can leave both metadata names.
            # Keep the last installed snapshot and its shared sidecar.
            checkpoints.sort(key=lambda entry: entry[2].st_mtime_ns, reverse=True)
            filename, kind, info = checkpoints[0]
            for duplicate, _, _ in checkpoints[1:]:
                (self.directory / duplicate).unlink()
            files.append((stem, self.directory / filename, kind, info.st_size + images.get(stem, 0)))
        return files

    def _save(self, artifact):
        packet = artifact["native"]
        kind = packet["kind"]
        pixels = artifact.pop("_pixels", None)
        if self.directory == SPECIMEN_DIRECTORY and self.directory.resolve() != SPECIMEN_DIRECTORY:
            raise OSError("the default specimen directory must be the local ignored repository directory")
        self.directory.mkdir(parents=True, exist_ok=True)
        session = self.identity
        name = f"cs3-{session['started_unix_ns']}-{session['session_id']}-{packet['record_id']:06d}"
        destination = self.directory / f"{name}-{kind}.json.gz"
        temporary = self.directory / f"{name}-{kind}.json.gz.partial"
        image = self.directory / f"{name}.bgra.gz"
        previous = None
        with directory_lock(self.directory):
            inventory = self._inventory()
            image_bytes, new_image = self._image(artifact, pixels, image)
            compressed = self._metadata(artifact)
            if image_bytes + len(compressed) > self.limits.bytes and image_bytes:
                artifact["ocr_frame"]["image"] = {"state": "omitted-byte-limit"}
                self.stats["image_omitted"] += 1
                image_bytes, new_image = 0, None
                compressed = self._metadata(artifact)
            if len(compressed) > self.limits.bytes:
                self.stats["skipped"] += 1
                return
            size_incoming = len(compressed) + image_bytes
            files = []
            for stem, path, label, size in inventory:
                if stem == name:
                    previous = path
                else:
                    files.append((path, label, size))
            files.sort(key=lambda item: (item[1] != "control", item[0].name))
            total = sum(size for _, _, size in files)
            controls = sum(label == "control" for _, label, _ in files)
            victims = []
            for path, label, size in files:
                if (len(files) - len(victims) < self.limits.files and total + size_incoming <= self.limits.bytes
                        and controls + (kind == "control") <= self.limits.controls):
                    break
                if kind == "control" and label == "failure":
                    break
                victims.append(path)
                total -= size
                controls -= label == "control"
            if kind == "control" and (len(files) - len(victims) >= self.limits.files
                    or total + size_incoming > self.limits.bytes or controls >= self.limits.controls):
                if packet["final"] and previous is not None:
                    self._remove(previous)
                    self.stats["pruned"] += 1
                self.stats["skipped"] += 1
                return
            try:
                if new_image is not None:
                    try:
                        part = image.with_suffix(".gz.partial")
                        part.write_bytes(new_image)
                        part.replace(image)
                        self.stats["images_written"] += 1
                        self.stats["image_bytes_written"] += len(new_image)
                    except OSError:
                        self.stats["disk_errors"] += 1
                        self.stats["image_omitted"] += 1
                        artifact["ocr_frame"]["image"] = {"state": "image-write-failed"}
                        compressed = self._metadata(artifact)
                    finally:
                        part.unlink(missing_ok=True)
                temporary.write_bytes(compressed)
                temporary.replace(destination)
                if not image_bytes:
                    image.unlink(missing_ok=True)
                if previous is not None and previous != destination:
                    previous.unlink()
                for victim in victims:
                    self._remove(victim)
                    self.stats["pruned"] += 1
            finally:
                temporary.unlink(missing_ok=True)
        self.stats["written"] += 1
        self.stats["bytes_written"] += len(compressed)

    def _image(self, artifact, pixels, path):
        if artifact["version"] == 1:
            return 0, None
        ocr = artifact["ocr_frame"]
        attempt = next((attempt for attempt in ocr["attempts"] if attempt.get("image_candidate")), None)
        if attempt is None:
            return 0, None
        if path.exists() and pixels is None:
            # Reuse the installed hash and size on a later checkpoint after raw cache eviction.
            for kind in ("failure", "control"):
                prior = self.directory / f"{path.name[:-8]}-{kind}.json.gz"
                if prior.exists():
                    with gzip.open(prior, "rb") as stream:
                        ocr["image"] = json.loads(stream.read(MAX_PACKET))["ocr_frame"]["image"]
                    return path.stat().st_size, None
        if pixels is None:
            ocr["image"] = {"state": "pixel-cache-evicted"}
            self.stats["image_omitted"] += 1
            return 0, None
        compressed = None if path.exists() else gzip.compress(pixels, compresslevel=1, mtime=0)
        size = path.stat().st_size if compressed is None else len(compressed)
        ocr["image"] = {"state": "stored", "file": path.name, "sha256": hashlib.sha256(pixels).hexdigest(),
                        "format": "BGRA8", "attempt": attempt["attempt"], "bytes": len(pixels), "compressed_bytes": size}
        return size, compressed

    @staticmethod
    def _metadata(artifact):
        def encode():
            return json.dumps(artifact, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")

        content = encode()
        if len(content) > MAX_PACKET:
            packet = artifact["native"].copy()
            artifact["native"] = packet
            packet["writer_truncated_invocations"] = len(packet.pop("invocations", ()))
            content = encode()
        if len(content) > MAX_PACKET:
            raise ValueError("specimen exceeds the uncompressed packet limit")
        return gzip.compress(content, compresslevel=3, mtime=0)

    def _remove(self, path):
        path.unlink()
        (self.directory / (path.name.rsplit("-", 1)[0] + ".bgra.gz")).unlink(missing_ok=True)

    def close(self, transport=None):
        with self.condition:
            self.closing = True
            self.stats["ocr_unassociated"] = sum(page not in self.packets for page in self.ocr_attempts)
            self.condition.notify()
        self.worker.join(timeout=2)
        summary = {**self.stats, "agent_transport": transport or self.transport,
                   "writer_incomplete": self.worker.is_alive()}
        status(f"CS3 specimen writer {json.dumps(summary)}")
