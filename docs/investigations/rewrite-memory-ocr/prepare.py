"""Local-only preparation for #56. Use the two interpreters as documented."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

from lookup import validate
from probe import IMAGES, PRIVATE, ROOT


# Heading first. B = intentional, S = continuation, U = ambiguous, E = end.
LABELS = {"fixture": "SBE", "f0011": "BBBUBBSBSE", "f0020": "BSBSSE"}
HEIGHTS = {"f0011": 262, "f0020": 182}


def preserve(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("refusing to change an existing private input")
    else:
        with path.open("xb") as stream:
            stream.write(data)


def decode(folder):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rewrite-memory"))
    from memory_source import read_source

    for case, height in HEIGHTS.items():
        w, h, bgra = read_source(folder / f"mn_mmb_info_text_{case}.g00")
        if (w, h) != (504, height):
            raise ValueError("unexpected dimensions")
        preserve(PRIVATE / f"{case}.bgra", bgra)
        print(case, w, h)


def card(case):
    import cv2
    import numpy as np

    raw = np.fromfile(PRIVATE / f"{case}.bgra", np.uint8).reshape(HEIGHTS[case], 504, 4)
    ok, png = cv2.imencode(".png", raw)
    if not ok or not np.array_equal(raw, cv2.imdecode(png, cv2.IMREAD_UNCHANGED)):
        raise ValueError("PNG did not preserve all four channels")
    return png.tobytes()


def fixture(rows):
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (292, 160), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/meiryo.ttc", 26)
    for row, y in zip(rows, (12, 49, 116), strict=True):
        draw.text((16, y), row, font=font, fill="black", anchor="lt")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def prepare():
    for case, labels in LABELS.items():
        txt = (PRIVATE / "fixture.txt" if case == "fixture"
               else ROOT / ".local/issue55" / f"{case[1:]}.txt")
        rows = txt.read_text(encoding="utf-8-sig").splitlines()
        boundaries = dict(S="soft", B="break", U="uncertain", E="end")
        ref = validate({"lines": [dict(text=row, after=boundaries[tag])
                                  for row, tag in zip(rows, labels, strict=True)]})
        png = fixture(rows) if case == "fixture" else card(case)
        if sha256(png).hexdigest() != IMAGES[case]:
            raise ValueError("PNG differs from the reviewed sample")
        preserve(PRIVATE / f"{case}.png", png)
        preserve(PRIVATE / f"{case}.reference.json", json.dumps(ref, ensure_ascii=False).encode())
        print(case, len(png), "PNG bytes,", len(rows), "rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--g00", type=Path, help="only decode the two previously identified resources")
    args = parser.parse_args()
    PRIVATE.mkdir(exist_ok=True, parents=True)
    if args.g00:
        decode(args.g00)
    else:
        prepare()
