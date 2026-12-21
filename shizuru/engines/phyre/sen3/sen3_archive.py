"""Protect private Sen3 attachments outside rolling retention and seal them after log close."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import zlib
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Thread

from shizuru.capture import status

LOCAL = Path(__file__).resolve().parents[4] / ".local"
IDENTIFIER = re.compile(r"[0-9a-f]{32}")
ARCHIVE_NAME = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{32}")
ERRORS = (OSError, ValueError, OverflowError, KeyError, TypeError, EOFError, zlib.error, sqlite3.Error)


def collection_root():
    root = Path(os.environ.get("SHIZURU_COLLECTION_ROOT", LOCAL / "cs3-collection"))
    if not root.is_absolute() or root.resolve() != root:
        raise ValueError("SHIZURU_COLLECTION_ROOT must be an absolute private directory without redirects")
    return root


def _directory(root, started, session_id):
    if not IDENTIFIER.fullmatch(session_id):
        raise ValueError("Invalid CS3 session ID")
    stamp = datetime.fromtimestamp(int(started) // 10**9, UTC).strftime("%Y%m%dT%H%M%SZ")
    return root / "archives" / f"{stamp}-{session_id}"


@contextmanager
def directory_lock(directory):
    import msvcrt

    with (directory / ".write-lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _install(path, data):
    # Write, flush and check the new bytes before replacing a valid checkpoint.
    partial = path.with_name(path.name + ".partial")
    with partial.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    digest = hashlib.sha256(data).hexdigest()
    if _digest(partial) != digest:
        raise OSError(f"Failed archive readback for {path.name}")
    partial.replace(path)
    return digest


def _write_json(path, value):
    return _install(path, json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True).encode("ascii"))


def _read_json(path):
    with path.open("rb") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Invalid archive file {path.name}")
    return value


def _backup(root, path):
    _, started, session_id, _ = path.name.split("-", 3)
    return _directory(root, started, session_id) / "specimens" / path.name


class SessionArchive:
    def __init__(self, root, session, *, accounting):
        self.root = root
        self.directory = _directory(root, session["started_unix_ns"], session["session_id"])
        self.specimens = self.directory / "specimens"
        self.session = session
        self.launch = session.get("collection_launch", session["session_id"])
        self.accounting = accounting
        self.files = {}
        self.legacy = {}

    @contextmanager
    def open(self, active):
        if self.directory.resolve() != self.directory or not IDENTIFIER.fullmatch(self.launch):
            raise ValueError("Invalid CS3 archive location or launch")
        self.directory.mkdir(parents=True)
        with directory_lock(self.directory):
            self.specimens.mkdir()
            _write_json(self.directory / "session.json", {
                "session": self.session, "launch": self.launch, "accounting": self.accounting,
                "owner_pid": int(os.environ.get("SHIZURU_COLLECTION_PID", 0)) if self.accounting else 0,
                "log": os.environ.get("SHIZURU_COLLECTION_LOG", "") if self.accounting else "",
            })
            # Recovery can hash large existing sessions. Do not put it in the packet queue.
            if self.accounting:
                Thread(target=process_archives, args=(self.root, "recover"),
                       kwargs={"exclude": self.launch}, name="cs3-archive-recovery", daemon=True).start()
            yield self._unmigrated(active)

    def _unmigrated(self, active):
        from .sen3_specimens import FILE_NAME, PIXEL_NAME

        inventory = self.root / "legacy" / "inventory.json"
        if inventory.is_file():
            try:
                files = _read_json(inventory)["files"]
                if not isinstance(files, dict) or not all(isinstance(item, dict) for item in files.values()):
                    return True
                self.legacy = files
            except ERRORS:
                return True
        return any("specimens/" + path.name not in self.legacy and not _backup(self.root, path).is_file()
                   for path in active.glob("cs3-*.gz")
                   if FILE_NAME.fullmatch(path.name) or PIXEL_NAME.fullmatch(path.name))

    def require_backup(self, path):
        """Never retire the only copy of a rolling packet, image, or older evidence."""
        digest = _digest(path)
        backup = _backup(self.root, path)
        candidates = [backup, backup.with_name(path.name + ".checkpoint")]
        legacy = self.legacy.get("specimens/" + path.name)
        if legacy and legacy.get("sha256") == digest and (self.root / "legacy" / "inventory.json").is_file():
            candidates.append(self.root / "legacy" / "specimens" / path.name)
        for candidate in candidates:
            if (candidate.is_file() and candidate.resolve() == candidate and not candidate.samefile(path)
                    and candidate.stat().st_size == path.stat().st_size and _digest(candidate) == digest):
                return
        raise OSError(f"Protected copy missing or different for {path.name}. Verify migration or restore the archive.")

    def save(self, active, metadata, sidecar, pixels):
        name = active.name
        archived = self.specimens / name
        checkpoint = self.specimens / (name + ".checkpoint")
        # Preserve the prior inode across the gap between two atomic replacements.
        # If the rolling update is interrupted or over budget it keeps this exact backup.
        if name in self.files and _digest(archived) != self.files[name]:
            raise OSError("Previously installed CS3 packet changed")
        if name in self.files and active.is_file() and checkpoint.name not in self.files:
            try:
                os.link(archived, checkpoint)
            except OSError:
                _install(checkpoint, archived.read_bytes())
            self.files[checkpoint.name] = self.files[name]
        if sidecar.name in self.files:
            expected = self.files[sidecar.name]
            if _digest(sidecar) != expected or pixels is not None and hashlib.sha256(pixels).hexdigest() != expected:
                raise OSError("Previously installed CS3 image changed")
        elif pixels is not None:
            self.files[sidecar.name] = _install(sidecar, pixels)
        self.files[name] = _install(archived, metadata)

    def rolling_installed(self, name):
        checkpoint = name + ".checkpoint"
        if checkpoint in self.files:
            (self.specimens / checkpoint).unlink()
            del self.files[checkpoint]

    def finish(self, summary):
        try:
            _write_json(self.directory / "writer.json", {"summary": summary, "sha256": self.files})
            if not self.accounting:
                _finalize(self.root, self.directory, _read_json(self.directory / "session.json"))
            else:
                _report(self.directory, "waiting for log close")
        except ERRORS:
            _report(self.directory, "incomplete")
            raise


def _owner_alive(pid):
    if not pid:
        return False
    # On Windows os.kill(pid, 0) would terminate the process.
    import _winapi

    try:
        process = _winapi.OpenProcess(_winapi.SYNCHRONIZE, False, pid)
    except PermissionError:
        return True
    except OSError as error:
        if error.winerror == 87:  # ERROR_INVALID_PARAMETER for a PID that no longer exists.
            return False
        raise
    try:
        return _winapi.WaitForSingleObject(process, 0) == _winapi.WAIT_TIMEOUT
    finally:
        _winapi.CloseHandle(process)


def _copy_log(source, destination):
    if not source.is_absolute() or source.resolve() != source or source == destination:
        raise ValueError("Invalid CS3 session log location")
    # Deny an active writer even if a manual finalize is started with inherited launch variables.
    import _winapi
    import msvcrt

    handle = _winapi.CreateFile(str(source), _winapi.GENERIC_READ, 1, 0, _winapi.OPEN_EXISTING, 0, 0)
    digest = hashlib.sha256()
    partial = destination.with_suffix(".log.partial")
    last = b""
    with os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), "rb") as stream:
        with partial.open("wb") as output:
            for line in stream:
                output.write(line)
                digest.update(line)
                last = line
            output.flush()
            os.fsync(output.fileno())
        if _digest(partial) != digest.hexdigest():
            raise OSError("CS3 log copy failed verification")
        partial.replace(destination)
    try:
        tail = json.loads(last)
    except ValueError:
        return False
    return isinstance(tail, dict) and tail.get("type") == "session-summary"


def _check_packets(directory, session, gaps):
    from .sen3_specimen_replay import read_specimen, verify_image
    from .sen3_specimens import FILE_NAME, PIXEL_NAME

    writer = directory / "writer.json"
    receipts = _read_json(writer) if writer.is_file() else None
    if receipts is None:
        gaps.append("writer-interrupted")
    else:
        totals = receipts["summary"]
        for key in ("queue_dropped", "disk_errors", "image_omitted"):
            if totals[key]:
                gaps.append(key)
        if totals["agent_transport"]["dropped"]:
            gaps.append("transport-dropped")
    hashes, latest = {}, {}
    for path in (directory / "specimens").iterdir():
        if path.name.endswith(".partial"):
            gaps.append("unfinished-write")
            continue
        if path.resolve() != path:
            raise ValueError("Redirected archive specimen")
        hashes[path.name] = _digest(path)
        if PIXEL_NAME.fullmatch(path.name):
            continue
        packet_name = path.name.removesuffix(".checkpoint")
        if not FILE_NAME.fullmatch(packet_name):
            raise ValueError(f"Unexpected CS3 packet {path.name}")
        artifact = read_specimen(path)
        native = artifact["native"]
        record, kind = native["record_id"], native["kind"]
        name = f"cs3-{session['started_unix_ns']}-{session['session_id']}-{record:06d}-{kind}.json.gz"
        if artifact["session"] != session or packet_name != name:
            raise ValueError("CS3 archive packet identity changed")
        verify_image(path, artifact)
        if path.name != packet_name:
            continue
        # A change of classification can leave a checkpoint under the other suffix.
        serial = artifact["writer"]["save_attempts"]
        if record not in latest or serial > latest[record][0]:
            latest[record] = (serial, path.name, native["final"])
    if receipts and receipts["sha256"] != hashes:
        raise ValueError("CS3 archive differs from the writer's verified inventory")
    if any(not item[2] for item in latest.values()):
        gaps.append("missing-final")
    return {str(record): item[1] for record, item in sorted(latest.items())}


def _inventory(directory):
    files = {}
    for path in (*directory.iterdir(), *(directory / "specimens").iterdir()):
        if path.name in (".write-lock", "specimens", "manifest.json", "manifest.json.partial"):
            continue
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Invalid archive file {path.name}")
        files[path.relative_to(directory).as_posix()] = {"bytes": path.stat().st_size, "sha256": _digest(path)}
    return files


def _report(directory, state, size=None):
    try:
        if size is None:
            size = sum(path.stat().st_size for folder in (directory, directory / "specimens")
                       for path in folder.iterdir() if path.is_file())
        capacity = f"{size} bytes, {shutil.disk_usage(directory).free} bytes free"
    except OSError as error:
        capacity = f"disk information unavailable ({error})"
    status(f"CS3 archive {directory.name} {state}. {capacity}.")


def _finalize(root, directory, info, *, verify=False):
    from .sen3_specimen_replay import read_specimen

    manifest = directory / "manifest.json"
    session = info["session"]
    if _directory(root, session["started_unix_ns"], session["session_id"]) != directory:
        raise ValueError("CS3 archive directory does not match session")
    gaps = []
    latest = _check_packets(directory, session, gaps)
    if verify or manifest.exists():
        data = _read_json(manifest)
        if (data["version"] != 1 or data["files"] != _inventory(directory) or data["latest"] != latest
                or not set(gaps).issubset(data["gaps"])
                or data["session_id"] != session["session_id"] or data["launch"] != info["launch"]):
            raise ValueError("CS3 archive manifest mismatch")
    else:
        if info["accounting"]:
            from .sen3_collection import recover_session, session_evidence

            # Acquire the closed log before any attempt to mark an attachment ended.
            if not info["log"]:
                gaps.append("missing-log")
            elif not _copy_log(Path(info["log"]), directory / "session.log"):
                gaps.append("interrupted-log")
            artifacts = (read_specimen(directory / "specimens" / name) for name in latest.values())
            recover_session(root, session["session_id"], artifacts)
            evidence = session_evidence(root, session["session_id"])
            gaps.extend(evidence.get("gaps", {}))
            if evidence.get("state") == "unavailable":
                gaps.append("unavailable-accounting")
            _write_json(directory / "collection.json", evidence)
        data = {"version": 1, "session_id": session["session_id"], "launch": info["launch"],
                "latest": latest, "gaps": sorted(set(gaps)), "files": _inventory(directory)}
        _write_json(manifest, data)
    size = manifest.stat().st_size + sum(item["bytes"] for item in data["files"].values())
    state = "verified" if not data["gaps"] else f"verified with gaps ({', '.join(data['gaps'])})"
    _report(directory, state, size)


def process_archives(root, action, launch=None, *, exclude=None):
    errors = 0
    for directory in (root / "archives").glob("*"):
        if not ARCHIVE_NAME.fullmatch(directory.name):
            continue
        if action == "recover" and (directory / "manifest.json").exists():
            continue
        try:
            if directory.resolve() != directory:
                raise ValueError("Redirected archive directory")
            info = _read_json(directory / "session.json")
            if (launch and launch != info["launch"]) or info["launch"] == exclude:
                continue
            if action != "verify" and _owner_alive(info["owner_pid"]):
                if action == "recover":
                    continue
                if os.environ.get("SHIZURU_COLLECTION_LAUNCH") != info["launch"]:
                    raise OSError("CS3 launch is still active")
            with directory_lock(directory):
                _finalize(root, directory, info, verify=action == "verify")
        except ERRORS as error:
            errors += 1
            if directory.resolve() == directory:
                _report(directory, f"{action} failed ({type(error).__name__})")
            recovery = ("restore damaged files and rerun -m shizuru.sen3_archive verify"
                        if (directory / "manifest.json").exists() else
                        "retry -m shizuru.sen3_archive recover after shutdown")
            status(f"CS3 archive {directory.name}: {error}. Preserve originals, check disk and {recovery}.")
    return int(bool(errors))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    commands.add_parser("finalize", help="seal a closed Electron launch").add_argument("launch")
    commands.add_parser("recover", help="retry interrupted sessions after stopping the overlay")
    commands.add_parser("verify", help="recheck sealed session manifests and specimen contents")
    args = parser.parse_args(argv)
    launch = getattr(args, "launch", None)
    if launch is not None and not IDENTIFIER.fullmatch(launch):
        parser.error("launch must be a 32-character lowercase hex identifier")
    try:
        return process_archives(collection_root(), args.action, launch)
    except ERRORS as error:
        status(f"CS3 archive {args.action} failed: {error}")
        return 1
