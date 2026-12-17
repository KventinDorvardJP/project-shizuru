"""Check PP box extents on private stills. Offline sensitivity only, never live scores."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import cv2

from replay import Search, align, provider
from score import references


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("game", "index", "baseline", "truth", "session"):
        p.add_argument(field, type=Path)
    p.add_argument("generation", type=int)
    p.add_argument("stills", nargs="+", help="JPEG names from that private session")
    args = p.parse_args()
    labels = json.loads(args.truth.read_text(encoding="utf8"))
    run, = json.loads((args.session/"run.json").read_text(encoding="utf8"))["runs"]
    job, = [j for j in run["jobs"] if j["generation"] == args.generation]
    label, = [q for q in labels if q["full"] <= job["frame"] < q["end"]]
    ref = references(args.game, args.baseline, [label])[label["text"]]
    search = Search(args.game, args.index)
    cv2.setNumThreads(1)
    scan, close = provider("pp", Path(".local"))
    try:
        for name in args.stills:
            frame = cv2.imread(str(args.session/name))
            if frame is None or frame.shape != (1080, 1920, 3):
                p.error("expected a 1920x1080 survey or submission still")
            x, y, w, h = job["box"]
            for pad in (0, 4, 8):
                a, b = max(0, x-pad), max(0, y-pad)
                pixels = frame[b:y+h+pad, a:x+w+pad]
                height, width = pixels.shape[:2]
                result = scan(cv2.cvtColor(pixels, cv2.COLOR_BGR2BGRA))
                rows = ["".join(word[0] for word in line) for line in result["lines"]]
                bottoms = [max(v+dy for _, _, v, _, dy in line) for line in result["lines"] if line]
                page = search.match(rows)
                en = search.english(page) if page else None
                pair = False
                if page and en and len(ref) == 1:
                    s = en.source
                    pair = ref[0] == (page.key, (s.filename, s.resource_sha256, s.pc,
                                     s.page_start, s.page_end, sha256(en.text.encode()).hexdigest(),
                                     en.method))
                cells = align(page.text, result, (a, b, width, height)) if page else []
                by_id = {i: (cx, cy) for i, cx, cy in cells}
                hits = sum(i in by_id and l <= by_id[i][0] < r and t <= by_id[i][1] < bot
                           for i, l, t, r, bot in label["cells"]) if pair else 0
                print(dict(pad=pad, height=height, bottoms=bottoms, returned=bool(page),
                           verified_pair=pair, targets=len(cells), sampled_hits=hits))
    finally:
        close()


if __name__ == "__main__":
    main()
