"""Privately inspect and record reviewed corrections to Rewrite+ English mappings."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from struct import error as StructError
from tempfile import NamedTemporaryFile

from shizuru.translation import ProviderUnavailable
from . import english
from .english_format import FormatError
from .english_index import _NO_MATCH, _VOICED_METHOD


DEFAULT_CORRECTIONS = Path(__file__).resolve().parents[4] / ".local" / "rewrite" / "corrections.json"
_LOCATION = ("scene", "pc", "string_id", "string_offset", "units")
_NUMERIC = set(_LOCATION) | {"read_flag", "line", "scene_bytes", "resource_size"}
_DIGESTS = {"scene_sha256", "resource_sha256", "literal_sha256"}
_METHODS = {"exact-structure", "anchored-structure", "unique-voice", "record-only", "narration-candidate",
            _VOICED_METHOD}
_REVIEW_FIELDS = {"method", "reason", "reviewer"}


class _CorrectionError(ValueError):
    pass


def _location(source):
    return tuple(source[name] for name in _LOCATION)


def _binding(source, text):
    return dict(source, literal_sha256=sha256(text.encode("utf-16-le")).hexdigest())


def _valid_binding(binding, filename):
    return (
        isinstance(binding, dict) and binding.keys() == _NUMERIC | _DIGESTS | {"filename"}
        and binding["filename"] == filename
        and all(type(binding[name]) is int and binding[name] >= 0 for name in _NUMERIC)
        and all(binding[name] > 0 for name in ("units", "scene_bytes", "resource_size"))
        and all(isinstance(binding[name], str) and re.fullmatch(r"[0-9a-f]{64}", binding[name])
                for name in _DIGESTS)
    )


def _indexed(entries):
    if not isinstance(entries, list):
        raise _CorrectionError("Expected a list of reviewed Rewrite+ corrections.")
    indexed, previous, replacements = {}, set(), set()
    for entry in entries:
        base = {"action", "japanese", "previous_english", "baseline_method", "review"}
        if not isinstance(entry, dict) or entry.get("action") not in ("withhold", "replace"):
            raise _CorrectionError("Choose withholding or one replacement for each correction.")
        replace = entry["action"] == "replace"
        if entry.keys() != (base | {"replacement_english"} if replace else base):
            raise _CorrectionError("Invalid fields in a reviewed Rewrite+ correction.")
        review = entry["review"]
        if (not isinstance(entry["baseline_method"], str) or entry["baseline_method"] not in _METHODS
                or not isinstance(review, dict) or review.keys() != _REVIEW_FIELDS
                or any(not isinstance(value, str) or not value.strip() for value in review.values())):
            raise _CorrectionError("Each correction needs the original method, review method, reason and reviewer.")
        if replace and entry["baseline_method"] == _VOICED_METHOD:
            raise _CorrectionError("Indexed voiced candidates support withholding only.")
        if (not _valid_binding(entry["japanese"], english._JP[0])
                or not _valid_binding(entry["previous_english"], english._EN[0])
                or (replace and not _valid_binding(entry["replacement_english"], english._EN[0]))):
            raise _CorrectionError("Expected complete original archive and literal bindings.")
        jp = _location(entry["japanese"])[:2]
        en = _location(entry["previous_english"])[:2]
        if jp in indexed or en in previous:
            raise _CorrectionError("Duplicate source or previous English target in the corrections file.")
        indexed[jp] = entry
        previous.add(en)
        if replace:
            target = _location(entry["replacement_english"])[:2]
            if target[0] != en[0] or target in replacements:
                raise _CorrectionError("Duplicate replacement or replacement in a different English scene.")
            replacements.add(target)
    if previous & replacements:
        raise _CorrectionError("A replacement conflicts with a previous English target.")
    return indexed


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _CorrectionError("Duplicate field in the corrections file.")
    return result


def _load(path):
    try:
        with path.open(encoding="utf-8") as stream:
            document = json.load(stream, object_pairs_hook=_unique_keys)
        if (not isinstance(document, dict) or document.keys() != {"version", "corrections"}
                or type(document["version"]) is not int or document["version"] != 1):
            raise _CorrectionError("Unsupported Rewrite+ corrections schema.")
        return _indexed(document["corrections"])
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        raise ProviderUnavailable("Check the private Rewrite+ corrections file and restart Shizuru.") from None


def _record(scene, location):
    index = scene.by_pc.get(location[1])
    if index is not None and len(scene.statements[index].records) == 1:
        record, = scene.statements[index].records
        if (record.scene, record.pc, record.string_id, record.string_offset, record.units) == location:
            return index, record
    raise _CorrectionError("The supplied locator does not identify one original literal.")


def _replacement(reader, key, location):
    _, left, right, (_, matches) = reader.cached
    target, record = _record(right, location)
    if target in matches.values():
        raise _CorrectionError("The replacement already has a structural claimant in the reference reader.")
    jp = english._page_context(left, left.by_pc[key["pc"]], reader.narration_targets[0])
    en = english._page_context(right, target, reader.narration_targets[1])
    if not jp or not en or jp != en:
        raise _CorrectionError("The replacement lacks the matching single-literal page context.")
    return english._source(english._EN, right, record), en.text


class Corrections:
    """One private configuration snapshot per worker, independent of the SQLite index."""

    def __init__(self, path):
        self._entries = _load(path)

    def method(self, scene, pc):
        entry = self._entries.get((scene, pc))
        return entry["baseline_method"] if entry is not None else None

    def resolve(self, reader, key, *, indexed=None):
        """Apply a reviewed decision to its independently checked original mapping."""
        entry = self._entries.get((key["scene"], key["pc"]))
        if entry is None:
            return None
        baseline = indexed if entry["baseline_method"] == _VOICED_METHOD else reader(key)
        if baseline is None:
            return english._unavailable(_NO_MATCH)
        if baseline["state"] != "available":
            return baseline
        source = baseline["source"]
        if (entry["baseline_method"] != baseline["method"]
                or entry["japanese"] != _binding(source["japanese"], key["text"])
                or entry["previous_english"] != _binding(source["english"], baseline["text"])):
            return english._unavailable("reviewed-correction-conflict")
        source = dict(source, correction={
            "action": entry["action"],
            "baseline_method": entry["baseline_method"],
            "previous_english": dict(entry["previous_english"]),
            "review": dict(entry["review"]),
        })
        if entry["action"] == "withhold":
            return dict(english._unavailable("reviewed-correction-withheld"), source=source)
        try:
            target, text = _replacement(reader, key, _location(entry["replacement_english"]))
        except (_CorrectionError, FormatError, StructError, UnicodeError):
            return english._unavailable("reviewed-correction-conflict")
        if entry["replacement_english"] != _binding(target, text):
            return english._unavailable("reviewed-correction-conflict")
        if not english._unchanged(reader.files):
            return english._unavailable("Rewrite+ installation changed. Restart Shizuru.")
        return dict(baseline, text=text, source=dict(source, english=target))


def _offline_key(reader, location):
    left = reader.jp.scene(location[0])
    _, record = _record(left, location)
    return dict(
        scene=record.scene, pc=record.pc, stringId=record.string_id, readFlag=record.read_flag,
        line=record.line, stringOffset=record.string_offset, units=record.units,
        sceneBytes=len(left.data), sceneSha256=left.digest, prefixSha256=reader.jp.prefix_sha256,
        text=left.literal(record), page=1, storageGeneration=1,
    ), english._source(english._JP, left, record)


def _prepare(reader, key, baseline, args):
    if (baseline["state"] != "available"
            or _location(baseline["source"]["english"]) != tuple(args.previous_en)):
        raise _CorrectionError("The previous English locator must match a qualified mapping.")
    if baseline["method"] == _VOICED_METHOD and args.command != "withhold":
        raise _CorrectionError("Indexed voiced candidates support withholding only.")
    entry = {
        "action": args.command,
        "japanese": _binding(baseline["source"]["japanese"], key["text"]),
        "previous_english": _binding(baseline["source"]["english"], baseline["text"]),
        "baseline_method": baseline["method"],
        "review": {"method": args.review_method, "reason": args.reason, "reviewer": args.reviewer},
    }
    if args.command == "replace":
        target, text = _replacement(reader, key, tuple(args.replacement_en))
        entry["replacement_english"] = _binding(target, text)
    return entry


def _append(path, entry):
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_suffix(".lock")
    try:
        lock.open("x").close()
    except FileExistsError:
        raise _CorrectionError("A Rewrite+ correction write is already locked.") from None
    temporary = None
    try:
        entries = [*_load(path).values(), entry]
        indexed = _indexed(entries)
        document = {"version": 1, "corrections": [indexed[key] for key in sorted(indexed)]}
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                prefix=f".{path.name}.", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(document, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        try:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        finally:
            lock.unlink()


def _active_result(game_dir, policy, key):
    from .english_provider import open_provider

    with closing(open_provider(game_dir / english.IMAGE_NAME, policy=policy,
                               corrections_path=DEFAULT_CORRECTIONS)) as active:
        return active(key)


def _inspect(reader, key, jp, baseline, args):
    report = {"policy": reader.policy, "japanese": dict(jp, text=key["text"]), "reference": baseline}
    if args.en is not None:
        peer = reader.en.slots.get(reader.jp.names[key["scene"]])
        if peer is None or peer != args.en[0]:
            raise _CorrectionError("The English locator must belong to the paired scene.")
        right = reader.cached[2] if reader.cached is not None else reader.en.scene(peer)
        index, record = _record(right, tuple(args.en))
        context = english._page_context(right, index, reader.narration_targets[1])
        report["inspected_english"] = dict(
            english._source(english._EN, right, record), text=right.literal(record),
            page_context=None if context is None else {
                "speaker": context.speaker, "voice_args": context.voice_args,
                "preceding_call": context.preceding_call.hex() if context.preceding_call is not None else None,
                "narration_label": context.narration_label,
            },
        )
    try:
        report["active"] = _active_result(args.game_dir, reader.policy, key)
    except ProviderUnavailable as error:
        report["active"] = english._unavailable(str(error))
    try:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    except UnicodeEncodeError:
        print(json.dumps(report, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("game_dir", metavar="GAME_DIR", type=Path)
    common.add_argument("--policy", choices=("strict", "record-candidate"), default="strict")
    location = dict(nargs=5, type=int, metavar=("SCENE", "PC", "STRING", "OFFSET", "UNITS"))
    common.add_argument("--jp", required=True, **location, help="Qualified Japanese literal locator.")
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect", parents=[common], help="Show one mapping privately.")
    inspect.add_argument("--en", **location, help="Inspect one explicitly addressed English literal.")
    for command in ("withhold", "replace"):
        write = commands.add_parser(command, parents=[common], help=f"Record a reviewed {command} correction.")
        write.add_argument("--previous-en", required=True, **location)
        write.add_argument("--review-method", required=True, help="Independent evidence used for the review.")
        write.add_argument("--reason", required=True)
        write.add_argument("--reviewer", required=True)
        if command == "replace":
            write.add_argument("--replacement-en", required=True, **location)
    args = parser.parse_args(argv)
    try:
        reader = english.open_official_english(args.game_dir / english.IMAGE_NAME, args.policy)
        key, jp = _offline_key(reader, tuple(args.jp))
        baseline = reader(key)
        if args.command == "inspect":
            _inspect(reader, key, jp, baseline, args)
            return
        if (args.command == "withhold" and args.policy == "record-candidate"
                and baseline.get("reason") == _NO_MATCH):
            active = _active_result(args.game_dir, args.policy, key)
            if active.get("backend") != "sqlite" or active.get("method") != _VOICED_METHOD:
                raise _CorrectionError("No active indexed voiced candidate for the supplied Japanese locator.")
            baseline = active
        entry = _prepare(reader, key, baseline, args)
        if not english._unchanged(reader.files):
            raise _CorrectionError("Rewrite+ installation changed. Check the original files and retry.")
        _append(DEFAULT_CORRECTIONS, entry)
    except (_CorrectionError, ProviderUnavailable) as error:
        parser.exit(1, f"{error}\n")
    except (FormatError, StructError, UnicodeError, OSError):
        parser.exit(1, "Cannot read the original literals or write the private corrections file.\n")
    print("Saved the private Rewrite+ correction. Restart Shizuru to load it.")


if __name__ == "__main__":
    main()
