"""Reassemble two documented C1 layouts privately and replay them without CS3."""

import argparse
import base64
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from math import inf, nextafter
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from shizuru.engines.phyre.sen3.sen3_positioning import ViewportTransform, map_ruby_page

ASSET_HASH = "b40ec45e2bbd5747417cc47b8751761ce519cd669b0b714dbcc89d288fdc588e"
ROLES = ["body-before-ruby", "ruby", "body-after-ruby", "body-final"]
# Page start, preceding separator bytes to include, then the four run observations.
# Text spans refer to the published asset intervals. Metrics are C1 live transcriptions.
LAYOUTS = [
    (0x7470, 0, [
        (2, 20, 563, 85, 42, [32.375] * 6),
        (23, 47, 644, 70, 21, [16.1875] * 6 + [16.625, 16.1875]),
        (48, 63, 757, 85, 42, [32.375] * 5),
        (64, 91, 563, 131, 42, [33.25] + [32.375] * 8),
    ]),
    (0x7524, 1, [
        (12, 33, 544, 85, 42, [33.25] + [32.375] * 6),
        (36, 48, 707, 70, 21, [16.1875] * 4),
        (49, 55, 771, 85, 42, [34.125] * 2),
        (56, 92, 544, 131, 42, [32.375] * 12),
    ]),
]


def assemble(data, output):
    asset = (data / "scripts/talk/dat/tk_michael.dat").read_bytes()
    if sha256(asset).hexdigest() != ASSET_HASH:
        raise ValueError("asset fingerprint mismatch")
    cases = []
    for start, separator, layout in LAYOUTS:
        end = start + layout[-1][1]
        source = asset[start - separator:end + 1]
        if source[-1] != 2 or (separator and source[0] != 3):
            raise ValueError("page boundary mismatch")
        draws = [
            dict(role=role, text=asset[start + a:start + b].decode(), x=x, y=y, height=h, advances=widths)
            for role, (a, b, x, y, h, widths) in zip(ROLES, layout, strict=True)
        ]
        cases.append(dict(source=base64.b64encode(source).decode(), draws=draws))
    packet = dict(schema="cs3-c1-reconstruction/1", assetSha256=ASSET_HASH,
                  provenance=dict(source="verified installed page interval", runText="C1 matched asset spans",
                                  metrics="C1 live transcription", roles="C1 source plan and branch interpretation"),
                  cases=cases)
    payload = json.dumps(packet, ensure_ascii=False, separators=(",", ":")).encode()
    compressed = gzip.compress(payload, mtime=0)
    with output.open("xb") as out:
        out.write(compressed)
    print(json.dumps(dict(cases=len(cases), jsonBytes=len(payload), gzipBytes=len(compressed),
                          jsonSha256=sha256(payload).hexdigest())))


def map_draws(decoded, draws):
    slots = decoded.get("slots") or []
    if len(draws) != 4 or len(slots) != 4:
        raise ValueError("incomplete decoded plan or draw sequence")
    runs = []
    for slot, draw in zip(slots, draws, strict=True):
        if (slot["role"], slot["text"]) != (draw["role"], draw["text"]):
            raise ValueError("draw differs from decoded source slot")
        runs.append({**draw, "charIndex": slot.get("charIndex")})
    return map_ruby_page(decoded["text"], runs)


def replay(case):
    process = subprocess.run(["node", str(HERE / "offline-decoder.cjs")], input=case["source"],
                             text=True, capture_output=True, check=True, encoding="utf-8")
    decoded = json.loads(process.stdout)
    draws = case["draws"]
    cells, correction = map_draws(decoded, draws)
    join = correction["right"]
    # Use native resolution to avoid moving adjacent representable test points by scaling.
    view = ViewportTransform((1920, 1080), (0, 0), True)
    hits = [view.hit_test(cells, x, draws[0]["y"] + 1)
            for x in (nextafter(join, -inf), join, nextafter(join, inf))]
    rejected = []
    mutations = {"partial": draws[:-1], "role": [draws[1], draws[0], *draws[2:]],
                 "seam": [*draws[:2], {**draws[2], "x": join + 0.125}, draws[3]],
                 "missingAdvance": [{**draws[0], "advances": draws[0]["advances"][:-1]}, *draws[1:]]}
    for name, changed in mutations.items():
        try:
            map_draws(decoded, changed)
        except ValueError:
            rejected.append(name)
        else:
            raise AssertionError("unexpected acceptance of " + name)
    shifted = deepcopy(draws)
    shifted[1]["x"] += 100
    same_body = map_draws(decoded, shifted)[0] == cells
    shifted = deepcopy(draws)
    shifted[0]["advances"][0] += 0.125
    shifted[0]["advances"][1] -= 0.125
    changed_cells, changed_join = map_draws(decoded, shifted)
    moved_boundary = changed_cells[0].right - cells[0].right
    if not same_body or moved_boundary != 0.125 or changed_join != correction:
        raise AssertionError("counterexample result changed")
    return dict(bodyCells=len(cells), rawJoinOverlap=correction["raw_right"] - join,
                seamHits=hits, rejected=rejected, shiftedAnnotationSameBody=same_body,
                equalTotalMovedBoundary=moved_boundary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("assemble")
    build.add_argument("data", type=Path)
    build.add_argument("output", type=Path, help="new private local gzip file containing game text")
    read = commands.add_parser("replay")
    read.add_argument("record", type=Path)
    args = parser.parse_args()
    if args.command == "assemble":
        assemble(args.data, args.output)
    else:
        packet = json.loads(gzip.decompress(args.record.read_bytes()))
        if packet["schema"] != "cs3-c1-reconstruction/1" or packet["assetSha256"] != ASSET_HASH:
            raise ValueError("unqualified reconstruction")
        print(json.dumps([replay(case) for case in packet["cases"]], indent=2))
