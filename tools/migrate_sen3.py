"""Preserve a reviewed pre-#72 collection, without modifying any source or pending row."""

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from shizuru.engines.phyre.sen3.sen3_archive import directory_lock
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen, verify_image
from shizuru.engines.phyre.sen3.sen3_specimens import FILE_NAME, PIXEL_NAME


def receipt(path):
    with path.open("rb") as stream:
        return {"bytes": os.fstat(stream.fileno()).st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def checked(path, expected):
    if path.is_symlink() or receipt(path) != {key: expected[key] for key in ("bytes", "sha256")}:
        raise ValueError(f"unverified or conflicting evidence: {path}")


def preserve(path, source, expected):
    """Publish only complete, verified files. An interrupted copy can be retried."""
    if path.resolve() != path:
        raise ValueError(f"redirected backup path: {path}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temp:
            if isinstance(source, bytes):
                temp.write(source)
            else:
                with source.open("rb") as original:
                    while chunk := original.read(1024 * 1024):
                        temp.write(chunk)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            checked(Path(temp.name), expected)
            os.link(temp.name, path)
    checked(path, expected)


def entries(manifest, directory):
    contents = json.loads(manifest.read_text("utf-8-sig"))
    if isinstance(contents, list):
        # The #69 audit inventoried the entire rolling store. Only its frozen
        # subset belongs to that batch. Other files require their own evidence.
        rows = ((row, Path(row["source"]).name) for row in contents if row.get("frozen") is True)
    else:
        rows = ((row, row["copy"]) for row in contents["files"])
    for row, name in rows:
        path = directory / name
        if not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError("file outside the reviewed snapshot")
        checked(path, row)
        yield path, {key: row[key] for key in ("bytes", "sha256")}


def recorder_enabled(path):
    # Legacy logs forwarded stderr in chunks, including partial lines.
    marker = "CS3 specimens enabled"
    tail = ""
    with path.open("rb") as stream:
        for line in stream:
            if marker.encode() in line:
                return True
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if (isinstance(item, dict) and item.get("source") == "backend"
                    and item.get("stream") == "stderr" and isinstance(item.get("message"), str)):
                message = tail + item["message"]
                if marker in message:
                    return True
                tail = message[-(len(marker) - 1):]
    return False


def collect(local, reviews):
    files, sources, occurrences = {}, {}, {}
    linked = set()
    totals = Counter()

    def add(key, source, digest, label):
        if key in files:
            if files[key]["sha256"] != digest["sha256"]:
                raise ValueError(f"conflicting reviewed copies: {key}")
            files[key]["reviews"].append(label)
        else:
            files[key] = {**digest, "reviews": [label]}
            sources[key] = source

    for label, manifest, directory in reviews:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", label) or f"reviews/{label}.json" in files:
            raise ValueError("use distinct alphanumeric review labels")
        add(f"reviews/{label}.json", manifest, receipt(manifest), label)
        for path, digest in entries(manifest, directory):
            name = path.name
            if FILE_NAME.fullmatch(name):
                packet = read_specimen(path)
                session, native = packet["session"], packet["native"]
                key = session["session_id"], native["record_id"]
                stem = f"cs3-{session['started_unix_ns']}-{key[0]}-{key[1]:06d}"
                if name != f"{stem}-{native['kind']}.json.gz" or occurrences.setdefault(key, name) != name:
                    raise ValueError(f"conflicting session/record: {name}")
                if verify_image(path, packet) is not None:
                    linked.add(f"specimens/{stem}.bgra.gz")
            elif not PIXEL_NAME.fullmatch(name) and path.suffix != ".log":
                raise ValueError(f"unexpected evidence: {name}")
            prefix = "logs" if path.suffix == ".log" else "specimens"
            add(f"{prefix}/{name}", path, digest, label)
            totals[label] += 1
    if linked != {key for key in files if key.endswith(".bgra.gz")}:
        raise ValueError("missing or unreferenced image in reviews")

    active = []
    for path in sorted((local / "cs3-specimens").iterdir()):
        if path.name == ".write-lock":
            continue
        active.append(f"specimens/{path.name}")
    for path in sorted((local / "logs").glob("*.log")):
        if recorder_enabled(path):
            active.append(f"logs/{path.name}")
    unknown = [key for key in active if key not in files]
    if unknown:
        raise ValueError(f"{len(unknown)} unreviewed files, first {unknown[0]}. Preserve and investigate before migration.")
    for key in active:
        path = local / ("logs" if key.startswith("logs/") else "cs3-specimens") / Path(key).name
        checked(path, files[key])
        files[key]["active"] = True
    summary = dict(reviewed=dict(totals), packets=len(occurrences), images=len(linked),
                   active_packets=sum(key.endswith(".json.gz") for key in active),
                   active_images=sum(key.endswith(".bgra.gz") for key in active),
                   enabled_logs=sum(key.endswith(".log") for key in active),
                   bytes=sum(item["bytes"] for item in files.values()))
    return {"version": 1, "files": files, "summary": summary}, sources


def migrate(local, reviews, *, apply=False):
    # Hold the writer's existing lock for this offline, one-time operation.
    local = local.absolute()
    backup = local / "cs3-collection" / "legacy"
    inventory = backup / "inventory.json"
    with directory_lock(local / "cs3-specimens"):
        if inventory.exists():
            # Rechecking a sealed inventory must never adopt newer arrivals.
            saved = json.loads(inventory.read_bytes())
            for name, expected in saved["files"].items():
                path = backup / name
                if not path.resolve().is_relative_to(backup):
                    raise ValueError("invalid legacy inventory path")
                checked(path, expected)
            return saved["summary"]
        if not reviews:
            raise ValueError("supply the accepted assessment manifests before migration")
        data, sources = collect(local, reviews)
        if apply:
            for key, digest in data["files"].items():
                preserve(backup / key, sources[key], digest)
            raw = json.dumps(data, sort_keys=True, indent=2).encode()
            preserve(inventory, raw, {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
        return data["summary"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", nargs=3, action="append", metavar=("LABEL", "MANIFEST", "COPIES"),
                        help="accepted assessment or explicitly verified qualification inventory")
    parser.add_argument("--apply", action="store_true", help="create the verified backup after a clean preview")
    args = parser.parse_args()
    local = Path(__file__).resolve().parents[1] / ".local"
    try:
        reviews = [(label, Path(manifest), Path(copies)) for label, manifest, copies in args.review or []]
        summary = migrate(local, reviews, apply=args.apply)
    except (OSError, KeyError, ValueError, EOFError, TypeError) as error:
        parser.exit(1, f"Migration stopped: {error}\n")
    print("Verified backup" if (local / "cs3-collection/legacy/inventory.json").exists() else "Preview",
          json.dumps(summary))


if __name__ == "__main__":
    main()
