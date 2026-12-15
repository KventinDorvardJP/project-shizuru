"""Compare the production Rewrite+ index with #52 on the #53 inputs.

Run with the repository and docs/investigations/rewrite-alignment on PYTHONPATH.
Only counts, timing, and numeric locations of failures leave this process.
"""

import argparse
from collections import Counter
from contextlib import ExitStack, closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from align import align
from study import EVALUATION, english, identity, records
from validate import CONTROLS, measure, timed
from shizuru.engines.siglus.rewrite.english_provider import open_provider


def compare(expected, actual, key, policy):
    # A silent fallback would make the comparison circular.
    if (actual.get("backend") != "sqlite" or
            {k: v for k, v in actual.items() if k != "backend"} != expected):
        raise ValueError(f"index mismatch at JP {key['scene']}/{key['pc']} in {policy}")


def census(image, corrections):
    counts = Counter()
    reference = english.open_official_english(image, EVALUATION)
    strict = english._Reader(reference.jp, reference.en, reference.files, "strict")
    with ExitStack() as stack:
        providers = {
            r: stack.enter_context(closing(open_provider(image, r.policy, corrections_path=corrections)))
            for r in (strict, reference)
        }
        # Discover the entire paired population from the archives, independently
        # of any generator inventory. Only the two #52 readers share parsed data.
        for slot, name in enumerate(reference.jp.names):
            peer = reference.en.slots.get(name)
            if peer is None:
                continue
            left, right = reference.jp.scene(slot), reference.en.scene(peer)
            counts["pairs"] += 1
            counts["en"] += len(right.by_pc)
            strict.cached = reference.cached = slot, left, right, english._align(left, right)
            abstained = {pc for g in align(left, right) if not g.en for pc in g.jp}
            for record in records(left):
                if not record.units or record.string_id is None:
                    counts["empty"] += 1
                    continue
                key = identity(reference, left, record)
                counts["modeled"] += 1
                for reader, provider in providers.items():
                    expected, actual = reader(key), provider(key)
                    compare(expected, actual, key, reader.policy)
                    if actual["state"] == "available":
                        counts[reader.policy] += 1
                        if reader is reference:
                            counts[actual["method"]] += 1
                            if record.pc in abstained:
                                counts["retained-despite-abstention"] += 1
            strict.cached = reference.cached = None
            del left, right
    print(json.dumps(counts, sort_keys=True), flush=True)
    if (counts["pairs"], counts["en"], counts["empty"], counts["modeled"],
            counts["strict"], counts[EVALUATION], counts["retained-despite-abstention"]) != (
            159, 101344, 431, 101125, 54604, 75430, 464):
        raise ValueError("unexpected #53 population or results")


def benchmark(image, corrections):
    # Reconstruct the same 12 occurrences as #53, outside all timed regions.
    original = english.open_official_english(image)
    scene = original.jp.scene(69)
    by_pc = {r.pc: r for r in records(scene)}
    keys = [identity(original, scene, by_pc[pc]) for pc in CONTROLS]
    del original, scene
    for _ in range(3):
        reader, old_open = timed(english.open_official_english, image, EVALUATION)
        expected, old = measure(reader, keys)
        del reader
        provider, new_open = timed(lambda: open_provider(image, EVALUATION, corrections_path=corrections))
        with closing(provider):
            actual, new = measure(provider, keys)
        for a, b, key in zip(expected, actual, keys * 10, strict=True):
            compare(a, b, key, EVALUATION)
        print(json.dumps(dict(reference=dict(open_ms=round(old_open, 3), **old),
                              indexed=dict(open_ms=round(new_open, 3), **new))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        # Never apply or modify a player's overrides in the generated-policy census.
        check = benchmark if args.timing else census
        check(args.game / english.IMAGE_NAME, Path(tmp) / "absent.json")
