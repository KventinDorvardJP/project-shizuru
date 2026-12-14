"""Replay private #51 identities in any order. No text is printed, even on success."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from offline import Occurrence, Pair


def occurrence(row):
    # Accept only the observation's numeric identity fields and hex digests.
    fields = ("scene", "pc", "stringId", "readFlag", "line", "stringOffset", "units", "sceneBytes")
    numbers = [row[k] for k in fields]
    digests = [row[k] for k in ("sceneSha256", "prefixSha256")]
    if (not all(type(x) is int and x >= 0 for x in numbers + [row["page"], row["rows"]])
            or not 1 <= row["rows"] <= row["units"] <= 128
            or not all(isinstance(d, str) and len(d) == 64 and
                       set(d) <= set("0123456789abcdef") for d in digests)):
        raise ValueError("Invalid observation")
    return Occurrence(*numbers, *digests)


def replay(pair, row):
    source = occurrence(row)
    result = pair.resolve(source)
    return {
        "page": row["page"], "rows": row["rows"],
        "jp": [source.scene, source.pc, source.string_id, source.string_offset, source.units],
        "method": result.method, "abstention": result.reason,
        "en_record": asdict(result.english) if result.english else None,
        "retrieved": result.english_text is not None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    pair = Pair(args.game / "Scene.pck", args.game / "SceneEN.pck")
    with args.observations.open(encoding="utf-8-sig") as observations:
        for line in observations:
            print(json.dumps(replay(pair, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
