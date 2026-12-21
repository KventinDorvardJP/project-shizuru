"""Read only the selected official English page from a verified CS3 installation."""

import argparse
from collections import OrderedDict
from dataclasses import asdict, dataclass
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from threading import Lock
import zlib

from .sen3 import IMAGE_NAME, IMAGE_SHA256
from .sen3_identity import FILENAME, PREFIX, RECORD_LIMIT, RESOURCE_LIMIT, SHA256
from .sen3_localization_items import ITEM_TABLE_LIMIT, ITEM_TABLE_SHA256, item_names
from .sen3_localization_pages import selected_page, selected_system_page


VERSION = 1
READER_REVISION = "cs3-narrow-page-5"
SUPPORTED_READER_REVISIONS = (
    "cs3-narrow-page-1", "cs3-narrow-page-2", "cs3-narrow-page-3", "cs3-narrow-page-4", READER_REVISION,
)
DECODER_REVISION = "twnkey-0e841a9ee1a759c9556d38ed1593630540aedf2f-shizuru-1"
LEGACY_POLICY_REVISION = "independent-17-guarded-equal-count-1"
POLICY_REVISION = "independent-17-guarded-equal-count-2"
MANIFESTS = {
    "scena": "dc154682e645e08742a6082317b75cabed9e028c085eab01feca8d2869e23be2",
    "talk": "fd57edb6263793ac5c928c4d672a9dfad2bbd1def9797c5ccafa1f9712fdc10e",
}
POSITION_RESOURCE = "scena/dat/t0010.dat"
POSITION_METHOD = "verified-position-selector"
COMMAND_METHODS = frozenset({
    "whole-function", "verified-block", "local-context", "edited-block-context",
    "normalized-menu-block", "voice-in-edited-block", "voice-on-shared-branch",
    "shared-branch-context", "projected-selector-graph", POSITION_METHOD,
})
PAGE_METHODS = frozenset({"single", "anchored", "same-page-projection", "equal-count"})
INDEX_LIMIT = 32 * 1024 * 1024
IMAGE_LIMIT = 32 * 1024 * 1024


class Unavailable(ValueError):
    """Initialization or file verification could not establish provenance."""


@dataclass(frozen=True)
class Source:
    filename: str  # Path relative to the game installation.
    executable_sha256: str
    resource_sha256: str
    resource_size: int
    pc: int
    opcode: int
    page_start: int
    page_end: int
    page_boundary: int


@dataclass(frozen=True)
class OfficialPage:
    text: str
    method: str
    command_method: str
    page_method: str
    source: Source


@dataclass(frozen=True)
class UnavailablePage:
    reason: str


def resource_paths(game, resource):
    family, _, filename = resource.split("/")
    root = game / "data" / "scripts" / family
    return root / "dat" / filename, root / "dat_en" / filename


def manifest_digests(resources):
    manifests = {family: [] for family in MANIFESTS}
    for resource, (_, jp_sha, _, en_sha, _) in sorted(resources.items()):
        family, _, filename = resource.split("/")
        manifests[family].append([filename, jp_sha, en_sha])
    return {family: sha256(json.dumps(items).encode()).hexdigest() for family, items in manifests.items()}


def _stamp(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def read_snapshot(path, limit, reason):
    try:
        path_stamp = _stamp(path.stat())
        with path.open("rb") as stream:
            before = _stamp(os.fstat(stream.fileno()))
            data = stream.read(min(before[2], limit) + 1)
            after = _stamp(os.fstat(stream.fileno()))
        if (before == after and path_stamp == _stamp(path.stat())
                and before[:4] == path_stamp[:4] and len(data) == before[2] <= limit):
            return data, path_stamp
    except OSError as exc:
        raise Unavailable(reason + "-unavailable") from exc
    raise Unavailable(reason + "-changed-or-too-large")


def image_stamp(game):
    data, stamp = read_snapshot(game / "bin" / "x64" / IMAGE_NAME, IMAGE_LIMIT, "executable")
    if sha256(data).hexdigest() != IMAGE_SHA256:
        raise Unavailable("executable-fingerprint")
    return stamp


def verified_item_names(game):
    data, _ = read_snapshot(game / "data" / "text" / "dat_en" / "t_item_en.tbl", ITEM_TABLE_LIMIT, "item-table")
    if sha256(data).hexdigest() != ITEM_TABLE_SHA256:
        raise Unavailable("item-table-fingerprint")
    try:
        return item_names(data)
    except ValueError as exc:
        raise Unavailable("item-table-malformed") from exc


def metadata(resources):
    return {"version": VERSION, "reader": READER_REVISION, "decoder": DECODER_REVISION,
            "policy": POLICY_REVISION, "executable": IMAGE_SHA256, "resources": resources}


def _unique_keys(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate index keys")
    return result


def _integer(value, first, last):
    return type(value) is int and first <= value <= last


def _record(pc, length, resource_size):
    return (_integer(pc, 32, resource_size - 1)
            and _integer(length, 5, min(RECORD_LIMIT + max(PREFIX.values()), resource_size - pc)))


def _span(start, end, length):
    return (_integer(start, 0, RECORD_LIMIT - 1)
            and _integer(end, start + 1, min(RECORD_LIMIT, length - min(PREFIX.values()) - 1)))


def _digest(value):
    return isinstance(value, str) and SHA256.fullmatch(value)


def _validate_resources(resources, reader):
    if not isinstance(resources, dict):
        raise ValueError("resource table")
    for resource, (jp_size, jp_sha, en_size, en_sha, rows) in resources.items():
        family, folder, filename = resource.split("/")
        if (family not in MANIFESTS or folder != "dat" or not FILENAME.fullmatch(filename)
                or not _integer(jp_size, 32, RESOURCE_LIMIT) or not _integer(en_size, 32, RESOURCE_LIMIT)
                or not _digest(jp_sha) or not _digest(en_sha) or not isinstance(rows, dict)):
            raise ValueError("resource row")
        english_pcs = set()
        for jp_pc, (jp_length, en_pc, en_length, method, mappings) in rows.items():
            pc = int(jp_pc)
            if (str(pc) != jp_pc or not _record(pc, jp_length, jp_size)
                    or not _record(en_pc, en_length, en_size) or en_pc in english_pcs
                    or method not in COMMAND_METHODS or not isinstance(mappings, list)):
                raise ValueError("command row")
            english_pcs.add(en_pc)
            previous_jp = previous_en = 0
            for j_start, j_end, e_start, e_end, page_method in mappings:
                if (not _span(j_start, j_end, jp_length) or not _span(e_start, e_end, en_length)
                        or j_start < previous_jp or e_start < previous_en or page_method not in PAGE_METHODS):
                    raise ValueError("page row")
                previous_jp, previous_en = j_end, e_end
            if method == POSITION_METHOD and (
                reader != READER_REVISION or resource != POSITION_RESOURCE
                or [m[4] for m in mappings] not in (["single"], ["equal-count", "equal-count"])
            ):
                raise ValueError("position selector provenance")
    if manifest_digests(resources) != MANIFESTS:
        raise Unavailable("index-resource-manifest")


def load_index(path):
    try:
        with gzip.open(path, "rb") as stream:
            raw = stream.read(INDEX_LIMIT + 1)
        if len(raw) > INDEX_LIMIT:
            raise ValueError("index exceeds size bound")
        index = json.loads(raw.decode("utf8"), object_pairs_hook=_unique_keys)
        if not isinstance(index, dict) or index.keys() != metadata({}).keys():
            raise ValueError("index fields")
        policy = POLICY_REVISION if index["reader"] == READER_REVISION else LEGACY_POLICY_REVISION
        if (type(index["version"]) is not int or index["version"] != VERSION
                or index["reader"] not in SUPPORTED_READER_REVISIONS or index["decoder"] != DECODER_REVISION
                or index["policy"] != policy):
            raise Unavailable("index-version")
        if index["executable"] != IMAGE_SHA256:
            raise Unavailable("index-executable-fingerprint")
        _validate_resources(index["resources"], index["reader"])
        return index["resources"]
    except Unavailable:
        raise
    except FileNotFoundError as exc:
        raise Unavailable("index-missing") from exc
    except (OSError, EOFError, ValueError, TypeError, RecursionError, zlib.error) as exc:
        raise Unavailable("index-malformed-or-unreadable") from exc


class OfficialEnglishReader:
    """An installation and index generation. Calls may share verified resource snapshots."""

    def __init__(self, game, index):
        self.game = Path(game).resolve()
        self._resources = load_index(index)
        self._image_path = self.game / "bin" / "x64" / IMAGE_NAME
        self._image_stamp = image_stamp(self.game)
        self._pairs = OrderedDict()
        self._lock = Lock()

    def _verified_pair(self, resource, row):
        paths = resource_paths(self.game, resource)
        with self._lock:
            try:
                if _stamp(self._image_path.stat()) != self._image_stamp:
                    raise Unavailable("executable-changed")
                stamps = tuple(_stamp(path.stat()) for path in paths)
            except OSError as exc:
                self._pairs.pop(resource, None)
                raise Unavailable("installed-file-unavailable") from exc
            cached = self._pairs.pop(resource, None)
            if cached is None or cached[0] != stamps:
                jp_size, jp_sha, en_size, en_sha, _ = row
                snapshots = []
                for path, stamp, (size, digest) in zip(paths, stamps, ((jp_size, jp_sha), (en_size, en_sha))):
                    data, opened = read_snapshot(path, RESOURCE_LIMIT, "installed-resource")
                    if opened != stamp or len(data) != size or sha256(data).hexdigest() != digest:
                        raise Unavailable("installed-resource-fingerprint")
                    snapshots.append(data)
                cached = stamps, tuple(snapshots)
            self._pairs[resource] = cached
            if len(self._pairs) > 8:
                self._pairs.popitem(last=False)
            return cached[1]

    def lookup(self, identity):
        if not isinstance(identity, dict):
            return UnavailablePage("invalid-identity")
        family, filename = identity.get("family"), identity.get("filename")
        if (not isinstance(family, str) or family not in MANIFESTS or not isinstance(filename, str)
                or not FILENAME.fullmatch(filename)):
            return UnavailablePage("unsupported-resource")
        if identity.get("executable_sha256") != IMAGE_SHA256:
            return UnavailablePage("executable-fingerprint")

        resource = f"{family}/dat/{filename}"
        row = self._resources.get(resource)
        if row is None:
            return UnavailablePage("resource-unmapped")
        jp_size, jp_sha, en_size, en_sha, commands = row
        if (type(identity.get("resource_size")) is not int or identity["resource_size"] != jp_size
                or identity.get("resource_sha256") != jp_sha):
            return UnavailablePage("loaded-resource-fingerprint")
        pc, opcode, start, end, boundary = (identity.get(field) for field in
                                            ("pc", "opcode", "page_start", "page_end", "page_boundary"))
        if (not _integer(pc, 32, jp_size - 1) or type(opcode) is not int or opcode not in PREFIX
                or not _integer(start, 0, RECORD_LIMIT - 1) or not _integer(end, start + 1, RECORD_LIMIT)
                or pc + PREFIX[opcode] + end > jp_size or type(boundary) is not int):
            return UnavailablePage("invalid-identity")
        if boundary != 2:
            return UnavailablePage("unsupported-page-boundary")
        command = commands.get(str(pc))
        if command is None:
            return UnavailablePage("command-unmapped")
        jp_length, en_pc, en_length, command_method, mappings = command
        match = next((m for m in mappings if m[0] == start and m[1] == end), None)
        if match is None:
            return UnavailablePage("page-unmapped")
        _, _, en_start, en_end, page_method = match

        try:
            jp, en = self._verified_pair(resource, row)
            if jp[pc] != opcode or en[en_pc] not in PREFIX:
                return UnavailablePage("opcode-mismatch")
            page = selected_system_page(memoryview(jp)[pc:pc + jp_length], memoryview(en)[en_pc:en_pc + en_length],
                                        (start, end), (en_start, en_end), page_method,
                                        load_item_names=lambda: verified_item_names(self.game))
            if page is None:
                selected_page(jp, pc, jp_length, start, end, project=False)
                page = selected_page(en, en_pc, en_length, en_start, en_end)
        except Unavailable as exc:
            return UnavailablePage(str(exc))
        except ValueError:
            return UnavailablePage("invalid-installed-page-span")
        source = Source(f"data/scripts/{family}/dat_en/{filename}", IMAGE_SHA256, en_sha, en_size,
                        en_pc, en[en_pc], en_start, en_end, 2)
        method = "inferred" if page_method == "equal-count" else "conservative"
        return OfficialPage(page.text, method, command_method, page_method, source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "lookup"):
        command = commands.add_parser(name)
        command.add_argument("game", type=Path)
        command.add_argument("index", type=Path)
    commands.choices["prepare"].add_argument("--decoder", type=Path, required=True)
    commands.choices["lookup"].add_argument("identity", type=Path)
    commands.choices["lookup"].add_argument("--show-text", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            from .sen3_localization_prepare import prepare
            print(json.dumps(prepare(args.game, args.index, args.decoder), sort_keys=True))
            return 0
        identity = json.loads(args.identity.read_text(encoding="utf-8-sig"))
        if isinstance(identity, dict) and "script_identity" in identity:
            identity = identity["script_identity"]
        result = OfficialEnglishReader(args.game, args.index).lookup(identity)
    except Unavailable as exc:
        result = UnavailablePage(str(exc))
    except (OSError, ValueError, RecursionError):
        result = UnavailablePage("input-unreadable-or-invalid")

    output = asdict(result)
    if not getattr(args, "show_text", False):
        output.pop("text", None)
    print(json.dumps(output, ensure_ascii=True, sort_keys=True))
    return int(isinstance(result, UnavailablePage))


if __name__ == "__main__":
    from .sen3_localization import main
    raise SystemExit(main())
