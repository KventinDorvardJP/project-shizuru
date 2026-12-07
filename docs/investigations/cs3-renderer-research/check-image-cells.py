"""Offline spatial check for a specimen with one repeating horizontal body run."""

import difflib
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys


def as_float(bits):
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def layout(data):
    m = data["metrics"]
    height = as_float(m["heightBits"])
    x, y = as_float(m["xBits"]), as_float(m["yBits"])
    cells = []
    for g in data["glyphs"]:
        b = g["metricBytes"].encode("latin1")
        half = m["fixed"] >> 1 if m["half"] < 0 else m["half"]
        nominal = half if b[10] & 1 else m["fixed"]
        advance = max(struct.unpack_from("<h", b)[0], nominal) * height * as_float(m["stretchBits"]) / m["units"]
        cells.append((x, y, x + advance, y + height))
        x += advance
    return data["bytes"].encode("latin1").decode(), cells


def check_words(body, cells, result, roi, width, height):
    # Select by text alone. Never search for words near the predicted position.
    candidates = []
    rx, ry = roi
    for words in result["lines"]:
        text = "".join(w[0] for w in words)
        block = difflib.SequenceMatcher(None, body, text, autojunk=False).find_longest_match()
        candidates.append((block.size, block, text, words))
    candidates.sort(key=lambda item: item[0], reverse=True)
    if not candidates or not candidates[0][0] or len(candidates) > 1 and candidates[1][0] == candidates[0][0]:
        return {"uniqueMatch": False}
    length, block, line, words = candidates[0]
    match = body[block.a:block.a + length]
    if body.find(match) != body.rfind(match) or line.find(match) != line.rfind(match):
        return {"uniqueMatch": False}
    theta = math.radians(result["angle"] or 0)
    raw_inside = corrected_inside = chars = position = 0
    dx, dy = [], []
    for word, x, y, w, h in words:
        if len(word) == 1 and block.b <= position < block.b + length:
            left, top, right, bottom = cells[block.a + position - block.b]
            cx, cy = x+w/2, y+h/2
            raw_inside += int(left <= rx+cx < right and top <= ry+cy < bottom)
            x0, y0 = cx-width/2, cy-height/2
            px = rx + width/2 + math.cos(theta)*x0 - math.sin(theta)*y0
            py = ry + height/2 + math.sin(theta)*x0 + math.cos(theta)*y0
            corrected_inside += int(left <= px < right and top <= py < bottom)
            dx.append(px - (left+right)/2)
            dy.append(py - (top+bottom)/2)
            chars += 1
        position += len(word)
    return {"bodyChars": len(body), "longestExact": length, "bodyStart": block.a,
            "wordCenters": chars, "rawInside": raw_inside, "correctedInside": corrected_inside,
            "angle": result["angle"], "maxAbsDx": max(map(abs, dx), default=None),
            "maxAbsDy": max(map(abs, dy), default=None)}


def main():
    manifest = Path(sys.argv[1])
    p = json.loads(manifest.read_text())
    local = manifest.parent
    payload = gzip.decompress((local / p["native"]["privateFile"]).read_bytes())
    if hashlib.sha256(payload).hexdigest() != p["native"]["jsonSha256"]:
        raise ValueError("invalid specimen hash")
    packet = json.loads(payload)
    runs = [layout(d["data"]) for f in packet["invocations"] for d in f["draws"]
            if f.get("box") and d["buffer"] == "body"]
    if len(runs) < 2 or any(run != runs[0] for run in runs):
        raise ValueError("requires a repeated single layout from the typed textbox")
    body, native = runs[0]
    for im in p["images"]:
        pixels = (local / im["name"]).read_bytes()
        if hashlib.sha256(pixels).hexdigest() != im["sha256"]:
            raise ValueError("invalid pixel hash")
        w, h = im["size"]
        x, y, cw, ch = im["client"]
        l, t, r, b = im["frameBounds"]
        x, y = x-l, y-t
        if (w,h) != (r-l,b-t) or cw*9 != ch*16 or not (0<=x<=w-cw and 0<=y<=h-ch):
            raise ValueError("unqualified window/client geometry")
        cells = [(x+a*cw/1920, y+b*ch/1080, x+c*cw/1920, y+d*ch/1080) for a,b,c,d in native]
        for name, rx, ry, rw, rh in [("window",0,0,w,h), ("lowerClientThird",x,y+ch*2//3,cw,ch-ch*2//3)]:
            roi = b"".join(pixels[4*(j*w+rx):4*(j*w+rx+rw)] for j in range(ry,ry+rh))
            proc = subprocess.run([local/"i10-image-words.exe",str(rw),str(rh)], input=roi,
                                  capture_output=True,check=True)
            print(json.dumps({"frame": im["name"], "crop": name,
                              **check_words(body,cells,json.loads(proc.stdout),(rx,ry),rw,rh)}))


if __name__ == "__main__":
    main()
