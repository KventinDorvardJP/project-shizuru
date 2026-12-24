"""Installation stamps, stable file digests and private music lookup I/O."""

from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile


def _stamp(info):
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Music source must be a regular file")
    # Windows stat/fstat can report different change times for the same file.
    # CPython 3.12 supplies consistent creation time independently of st_ctime.
    birth = getattr(info, "st_birthtime_ns", info.st_ctime_ns)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, birth


def file_stamp(path: Path):
    if path.resolve(strict=True) != path:
        raise ValueError("Music source is not at its canonical path")
    return _stamp(path.stat())


def fingerprint(path: Path):
    before = file_stamp(path)
    with path.open("rb") as stream:
        if _stamp(os.fstat(stream.fileno())) != before:
            raise ValueError("Music source changed during verification")
        digest = file_digest(stream, "sha256").hexdigest()
        after = _stamp(os.fstat(stream.fileno()))
    if after != before or file_stamp(path) != before:
        raise ValueError("Music source changed during verification")
    return digest, before


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate metadata key")
        result[key] = value
    return result


def parse_lookup(data):
    return json.loads(data, object_pairs_hook=_unique_object)


def checksum(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def write_lookup(output: Path, data, limit: int):
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as stream:
            temp = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        if temp.stat().st_size > limit:
            raise ValueError("Prepared music lookup exceeds the runtime limit")
        temp.replace(output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
