"""Prepare a metadata-only index for the qualified CS3 Steam corpus."""

from collections import Counter
import ctypes
import gzip
import json
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile
from time import perf_counter

from . import sen3_t0010
from .sen3_correspondence import Comparison
from .sen3_identity import FILENAME, RECORD_LIMIT, RESOURCE_LIMIT
from .sen3_localization import (
    MANIFESTS, POSITION_RESOURCE, Unavailable, image_stamp, load_index, manifest_digests, metadata, read_snapshot,
    resource_paths, verified_item_names,
)
from .sen3_localization_pages import PREFIX, Unsupported, equal_count, page_match, pages, read_pages, system_page_pairs
from .sen3_script import Script, code_name as _code_name, digest


TERMINAL = frozenset({0x01, 0x03, 0x06})
BRANCH = frozenset({0x03, 0x05, 0x06})
MAX_POINTERS = 256


class SenScriptsDecoder:
    def __init__(self, path):
        try:
            self._dll = ctypes.CDLL(str(path.resolve(strict=True)))
            if self._dll.Cs3DecoderAbi() != 1:
                raise Unavailable("decoder-abi")
            self._decode = self._dll.DecodeInstruction
            self._decode.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
            self._decode.restype = ctypes.c_int
        except (OSError, AttributeError) as exc:
            raise Unavailable("decoder-unavailable-or-incompatible") from exc

    def bind(self, data):
        offsets = (ctypes.c_int * (MAX_POINTERS + 1))()
        buffer = ctypes.c_char_p(data)

        def decode(pc, end):
            opcode = data[pc]
            if data.startswith(b"\x54\x4f\x04", pc):
                # This subcommand is one byte short in the pinned SenScripts reader.
                raise Unsupported("model-command-width")
            if opcode == 0:
                raise Unsupported("reachable-padding")
            stop = self._decode(buffer, end, pc, offsets)
            if not pc < stop <= end or not 0 <= offsets[0] <= MAX_POINTERS:
                raise Unsupported("instruction-decode")
            positions = tuple(offsets[1:1 + offsets[0]])
            if (any(not pc < p <= stop - 4 for p in positions)
                    or positions != tuple(sorted(set(positions)))
                    or (opcode in BRANCH) != bool(positions)
                    or (opcode in (3, 5) and len(positions) != 1)):
                raise Unsupported("branch-operands")
            edges = tuple((p, struct.unpack_from("<I", data, p)[0]) for p in positions)
            return stop, edges, opcode in TERMINAL

        return decode


def _page_rows(jp_raw, en_raw, counts, known_items=frozenset()):
    jp, en = read_pages(jp_raw), read_pages(en_raw)
    if not jp or not en:
        counts["unreadable-page-pairs"] += 1
        return []
    if jp[0].system_form or en[0].system_form:
        pairs = list(system_page_pairs(jp, en))
        if not pairs:
            counts["system-page-pair-conflict"] += 1
    else:
        pairs = _ordinary_page_pairs(jp, en, counts)
    result = []
    for a, b, method in pairs:
        if a.item_ids and any(key not in known_items for key in a.item_ids):
            counts["item-name-unavailable"] += 1
            continue
        if max(a.end, b.end) > RECORD_LIMIT:
            counts["page-span-too-large"] += 1
            continue
        result.append([a.start, a.end, b.start, b.end, method])
        counts[method] += 1
    return result


def _ordinary_page_pairs(jp, en, counts):
    fallback = equal_count(jp, en)
    for slot, jp_page in enumerate(jp):
        target, method = page_match(jp, en, slot)
        if target is None:
            if fallback != "equal-count":
                counts[fallback] += 1
                continue
            target, method = slot, fallback
        yield jp_page, en[target], method


def _compare(jp, en, decoder, counts, known_items=frozenset(), *, resource=None):
    if jp.name != en.name:
        raise Unavailable("paired-script-name")
    left, right = (decoder.bind(script.data) for script in (jp, en))
    jp_counts, en_counts = (Counter(script.names) for script in (jp, en))
    en_indices = {name: i for i, name in enumerate(en.names)}
    walked = (set(), set()) if resource == POSITION_RESOURCE else None
    rows = {}
    for index, name in enumerate(jp.names):
        if not _code_name(name):
            counts["unnamed-or-data-functions"] += 1
            continue
        if jp_counts[name] != 1 or en_counts[name] != 1:
            counts["unqualified-function-name"] += 1
            continue
        if walked is not None and sen3_t0010.FUNCTION in (index, en_indices[name]):
            # The dedicated proof owns this walk. Never retry a failed decode
            # or fall back to a general match for either side of the pair.
            continue
        try:
            a = jp.function(index, left)
            b = en.function(en_indices[name], right)
        except Unsupported as exc:
            counts["withheld-function: " + str(exc)] += 1
            continue
        except ValueError:
            counts["withheld-function: invalid-operand"] += 1
            continue
        counts["decoded-function-pairs"] += 1
        counts["jp-commands"] += len(a.talks)
        counts["en-commands"] += len(b.talks)
        if walked is not None:
            walked[0].add(index)
            walked[1].add(en_indices[name])
        comparison = Comparison(a, b)
        for key, (pc, raw) in a.talks.items():
            counts["readable-jp-pages"] += len(read_pages(raw) or ())
            target, method = comparison.counterpart(key)
            if target is None:
                continue
            en_pc, en_raw = target
            if (len(raw) > PREFIX[raw[0]] + RECORD_LIMIT or
                    len(en_raw) > PREFIX[en_raw[0]] + RECORD_LIMIT):
                counts["command-span-too-large"] += 1
                continue
            mappings = _page_rows(raw, en_raw, counts, known_items)
            rows[str(pc)] = [len(raw), en_pc, len(en_raw), method, mappings]
    if walked is not None:
        try:
            if not sen3_t0010.qualified(resource, jp, en):
                raise Unsupported("position-selector-fingerprint")
            extra = sen3_t0010.prove(jp, en, decoder, walked=walked)
            if (rows.keys() & extra.keys()
                    or {r[1] for r in rows.values()} & {r[1] for r in extra.values()}):
                raise Unsupported("position-selector-conflict")
        except Unsupported as exc:
            counts["withheld-function: " + str(exc)] += 1
        else:
            rows.update(extra)
            counts["decoded-function-pairs"] += 1
            counts["jp-commands"] += len(extra)
            counts["en-commands"] += len(extra)
            counts["readable-jp-pages"] += sum(len(row[4]) for row in extra.values())
            counts.update(page[4] for row in extra.values() for page in row[4])
    return rows


def _catalog(game):
    resources = {}
    for family in MANIFESTS:
        directory = game / "data" / "scripts" / family
        jp, en = ({p.name for p in (directory / lang).iterdir() if FILENAME.fullmatch(p.name)}
                  for lang in ("dat", "dat_en"))
        for name in sorted(jp & en):
            resource = f"{family}/dat/{name}"
            files = [read_snapshot(path, RESOURCE_LIMIT, "installed-resource")[0]
                     for path in resource_paths(game, resource)]
            a, b = files
            resources[resource] = [len(a), digest(a), len(b), digest(b), {}]
    if manifest_digests(resources) != MANIFESTS:
        raise Unavailable("installed-pair-manifest")
    return resources


def _write_index(path, payload):
    path = path.resolve()
    repo = Path(__file__).resolve().parents[4]
    if path.suffixes[-2:] != [".json", ".gz"]:
        raise Unavailable("index-output-extension")
    if path.is_relative_to(repo) and not path.is_relative_to(repo / ".local"):
        raise Unavailable("index-output-outside-local-directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with gzip.open(temporary, "wt", encoding="utf8", compresslevel=6) as stream:
            json.dump(payload, stream, separators=(",", ":"))
        load_index(temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def prepare(game, index, decoder):
    started = perf_counter()
    game = Path(game).resolve()
    original_image = image_stamp(game)
    resources = _catalog(game)
    decoder = SenScriptsDecoder(Path(decoder))
    counts = Counter()
    try:
        known_items = frozenset(verified_item_names(game))
    except Unavailable as exc:
        known_items = frozenset()
        counts[str(exc)] += 1
    try:
        for resource, row in resources.items():
            records = []
            for path, size, expected in zip(resource_paths(game, resource), row[0:4:2], row[1:4:2]):
                data, _ = read_snapshot(path, RESOURCE_LIMIT, "installed-resource")
                if len(data) != size or digest(data) != expected:
                    raise Unavailable("installed-resource-fingerprint")
                records.append(Script(data))
            row[4] = _compare(*records, decoder, counts, known_items, resource=resource)
    finally:
        pages.cache_clear()
    if image_stamp(game) != original_image:
        raise Unavailable("executable-changed")
    index = Path(index)
    _write_index(index, metadata(resources))
    return {"resource-pairs": len(resources), "command-candidates": sum(len(row[4]) for row in resources.values()),
            "index-bytes": index.stat().st_size, "seconds": round(perf_counter() - started, 3), **counts}
