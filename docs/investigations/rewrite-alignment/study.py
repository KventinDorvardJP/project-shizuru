"""Offline #53 comparison. Run at the repository root with PYTHONPATH set to it."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter

from shizuru.engines.siglus.rewrite import english, english_format


HERE = Path(__file__).resolve().parent
PRIVATE = HERE.parents[2] / ".local" / "issue53"
PILOT = (69, 20, 70, 72, 85)
EVALUATION = "record-candidate"
EXCEPTIONS = {"record-only", "narration-candidate"}


def provenance(scope):
    code = sha256()
    for path in (HERE / "align.py", HERE / "storage.py", HERE / "study.py",
                 Path(english.__file__), Path(english_format.__file__)):
        code.update(sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
    return dict(executable=english._IMAGE[2], jp=english._JP[2], en=english._EN[2],
                generator=code.hexdigest(), reader=english.PINNED_READER, scope=scope)


def records(scene):
    for statement in scene.statements:
        yield from statement.records


def identity(reader, left, record):
    """Model a fresh complete occurrence. This does not establish reachability or reveal."""
    return dict(scene=record.scene, pc=record.pc, line=record.line, readFlag=record.read_flag,
                stringId=record.string_id, stringOffset=record.string_offset, units=record.units,
                text=left.literal(record), sceneBytes=len(left.data), sceneSha256=left.digest,
                prefixSha256=reader.jp.prefix_sha256, page=1, storageGeneration=1)


def baseline(reader, slot, left, right, counts):
    """Call both #52 policies. Share only the immutable pair and policy-independent alignment."""
    if reader.policy != EVALUATION:
        raise ValueError("need evaluation reader")
    strict = english._Reader(reader.jp, reader.en, reader.files, "strict")
    alignment = english._align(left, right)
    strict.cached = reader.cached = slot, left, right, alignment
    results = {}
    for item in records(left):
        if item.string_id is None or not item.units:
            counts["no-direct-span"] += 1
            continue
        key = identity(reader, left, item)
        a, b = strict(key), reader(key)
        method = b.get("method")
        if method is None:
            if "method" in a:
                raise ValueError("evaluation lost strict match")
            counts[b["reason"]] += 1
            continue
        target = b["source"]["english"]["pc"]
        if method in EXCEPTIONS:
            if "method" in a:
                raise ValueError("evaluation exception also emitted by strict")
        elif (a.get("method") != method or a["source"]["english"]["pc"] != target
              or a["text"] != b["text"]):
            raise ValueError("strict and evaluation disagree")
        counts[method] += 1
        results[item.pc] = target, method
    reader.cached = None
    return results, alignment[1]


def compare(reader, left, right, groups, old, anchors, stats):
    """Record a cross-tab, never promote a proposed relation to a display answer."""
    stats["jp"] += len(left.by_pc)
    stats["en"] += len(right.by_pc)
    stats["en-unlinked"] += len(right.by_pc) - sum(len(g.en) for g in groups)
    for group in groups:
        stats["groups/" + group.kind] += 1
        stats["evidence/" + group.method] += len(group.jp)
        for pc in group.jp:
            stats["jp/" + group.kind] += 1
            if pc in old:
                target, method = old[pc]
                outcome = ("withheld" if not group.en else "same" if group.en == (target,)
                           and group.kind == "one-to-one" else "changed")
                stats[("evaluation-only/" if method in EXCEPTIONS else "strict/") + outcome] += 1
            elif group.en:
                stats["new/" + group.kind] += 1
                index = left.by_pc[pc]
                if index in anchors:
                    peers = right.statements[anchors[index]].records
                    stats["existing-structure/" + ("consistent" if any(r.pc in group.en for r in peers)
                                                    else "different")] += 1
                else:
                    stats["outside-structure/" + group.kind] += 1
                if group.kind == "one-to-one":
                    # Separate the new record evidence from the prior script boundary gate.
                    record, = left.statements[index].records
                    if not english._valid(identity(reader, left, record)):
                        stats["new-invalid-identity"] += 1
                        continue
                    a = english._page_context(left, index)
                    b = english._page_context(right, right.by_pc[group.en[0]])
                    if a and a == b and a.preceding_call is None:
                        detail = "voice" if a.voice_args else "named" if a.speaker else "unnamed"
                        stats["new-single-literal-context/" + detail] += 1
            else:
                stats["both-unresolved"] += 1


def inventory(reader):
    def unmatched(package, peer):
        return {slot: len(package.scene(slot).by_pc) for slot, name in enumerate(package.names)
                if name not in peer.slots}

    return dict(jp_only=unmatched(reader.jp, reader.en), en_only=unmatched(reader.en, reader.jp))


def build(image, scope):
    from align import align
    import storage

    started = perf_counter()
    reader = english.open_official_english(image, EVALUATION)
    pairs = {slot: reader.en.slots[name] for slot, name in enumerate(reader.jp.names)
             if name in reader.en.slots}
    slots = PILOT if scope == "pilot" else pairs
    summary = dict(pairs=len(slots), baseline=Counter(), comparison=Counter())
    if scope == "full":
        summary.update(inventory(reader))
    PRIVATE.mkdir(parents=True, exist_ok=True)
    output = PRIVATE / f"{scope}.sqlite"
    stamp = provenance(scope)
    with TemporaryDirectory(dir=PRIVATE) as tmp:
        path = Path(tmp) / "index.sqlite"
        with closing(sqlite3.connect(path)) as db:
            storage.create(db, stamp)
            for slot in slots:
                peer = pairs[slot]
                left, right = reader.jp.scene(slot), reader.en.scene(peer)
                old, anchors = baseline(reader, slot, left, right, summary["baseline"])
                groups = tuple(align(left, right))
                storage.add_pair(db, slot, peer, left, right, groups, old)
                compare(reader, left, right, groups, old, anchors, summary["comparison"])
                del left, right, groups
            db.commit()
            if (db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                    or db.execute("PRAGMA foreign_key_check").fetchone()):
                raise ValueError("invalid database")
        if not english._unchanged(reader.files) or stamp != provenance(scope):
            raise ValueError("resource or generator changed during build")
        path.replace(output)
    summary.update(bytes=output.stat().st_size, sha256=sha256(output.read_bytes()).hexdigest(),
                   seconds=round(perf_counter() - started, 3), provenance=stamp)
    return summary


def connect(scope):
    return sqlite3.connect((PRIVATE / f"{scope}.sqlite").as_uri() + "?mode=ro", uri=True)


def inspect(image, scope, slot, pc):
    import storage

    with closing(connect(scope)) as db:
        reader = english.open_official_english(image)
        index = storage.Lookup(db, provenance(scope), reader)
        if not index.compatible:
            raise ValueError("incompatible index, rebuild it")
        return index.inspect(slot, pc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--pilot", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build")
    query = commands.add_parser("inspect")
    query.add_argument("slot", type=int)
    query.add_argument("pc", type=int)
    args = parser.parse_args()
    image = args.game / "SiglusEngine.exe"
    scope = "pilot" if args.pilot else "full"
    if args.command == "build":
        result = build(image, scope)
    else:
        result = inspect(image, scope, args.slot, args.pc)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
