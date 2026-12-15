"""Paired, offline #55 OCR replay. Inputs are private. Print counts and timings only."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from statistics import median
import struct
import subprocess
import sys
from time import perf_counter


ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / ".local/issue55"


def edits(reference, observed):
    """Unit-cost code-point edits. Prefer diagonal, deletion, insertion on ties."""
    previous = [(0, 0, j) for j in range(len(observed) + 1)]
    for i, wanted in enumerate(reference, 1):
        row = [(0, i, 0)]
        for j, actual in enumerate(observed, 1):
            sub, drop, add = previous[j - 1]
            diagonal = sub + (wanted != actual), drop, add
            sub, drop, add = previous[j]
            deletion = sub, drop + 1, add
            sub, drop, add = row[-1]
            insertion = sub, drop, add + 1
            row.append(min(diagonal, deletion, insertion, key=sum))
        previous = row
    return previous[-1]


def cases(folder, numbers):
    import numpy as np

    events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
    refs = {e["name"]: e for e in events if e["kind"] == "reference"}
    frames = {e["seq"]: e for e in events if e["kind"] == "frame"}
    for seq in numbers:
        event = frames[seq]
        if len(event["hits"]) != 1 or not re.fullmatch(r"\d{3}\.bgra", event["file"]):
            raise ValueError("expected one complete display match")
        name, (x, y) = event["hits"][0]
        if not re.fullmatch(r"mn_mmb_info_text_f(?:0011|0020)\.g00", name):
            raise ValueError("outside the two observed cases")
        key = name[-8:-4]
        source = (PRIVATE / f"{key}.bgra").read_bytes()
        ref = refs[name]
        if sha256(source).hexdigest() != ref["digest"]:
            raise ValueError("source changed since the live session")
        h, w = ref["height"], ref["width"]
        card = np.frombuffer(source, np.uint8).reshape(h, w, 4)
        frame = np.fromfile(folder / event["file"], np.uint8).reshape(720, 1280, 4)
        client = frame[y:y + h, x:x + w].copy()
        client[:, :, 3] = 255
        # White backing for the isolated card's corners. No resizing or thresholding.
        alpha = card[:, :, 3:].astype(np.uint16)
        isolated = card.copy()
        isolated[:, :, :3] = (card[:, :, :3] * alpha + 255 * (255 - alpha) + 127) // 255
        isolated[:, :, 3] = 255
        # Manually defined from the ruling. All body rows are visible in both cards.
        region = np.s_[54:h - 26, 20:482]
        if not (np.all(alpha[region] == 255) and np.array_equal(isolated[region], client[region])):
            raise ValueError("body is clipped, transformed or different")
        title, *rows = (PRIVATE / f"{key}.txt").read_text(encoding="utf-8-sig").splitlines()
        if not title or not rows or any(not row for row in rows):
            raise ValueError("expected a private name line and one line per visible row")
        for area in ("body", "card"):
            for side, image in (("source", isolated), ("client", client)):
                if area == "body":
                    yield (seq, area, side), image[region].copy(), rows
                else:
                    prefix = key[:3] if side == "client" else ""
                    yield (seq, area, side), image, [prefix + title, *rows]


def benchmark(label, recognize, samples):
    recognize(samples[0][1])  # One excluded warm-up per provider.
    results = {}
    for cycle in range(3):
        for key, image, truth in (reversed(samples) if cycle % 2 else samples):
            start = perf_counter()
            rows = recognize(image)
            ms = 1000 * (perf_counter() - start)
            first, times = results.setdefault(key, (rows, []))
            if first != rows:
                raise RuntimeError("recognition changed between trials")
            times.append(ms)
    for (seq, area, side), _, truth in samples:
        rows, times = results[seq, area, side]
        # Remove layout whitespace only. Keep native reading order, case, width,
        # punctuation, small kana and any extra text the provider returned.
        reference = "".join("".join(truth).split())
        actual = "".join("".join(rows).split())
        substitutions, missing, extra = edits(reference, actual)
        print(json.dumps(dict(engine=label, seq=seq, area=area, side=side,
                              count=len(reference), rows=len(rows), substitutions=substitutions,
                              missing=missing, extra=extra, median_ms=round(median(times), 2),
                              exact_body_rows=(sum(a == b for a, b in zip(rows, truth))
                                               if area == "body" else None))))
        if side == "client" and area == "body" and rows != results[seq, area, "source"][0]:
            raise RuntimeError("different recognition on identical body pixels")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    parser.add_argument("frames", type=int, nargs="+")
    parser.add_argument("--engine", choices=("windows", "pp"), required=True)
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]{1,40}", args.session):
        parser.error("invalid session label")
    samples = list(cases(PRIVATE / args.session, args.frames))
    if args.engine == "windows":
        with subprocess.Popen([ROOT / ".local/cs3-ocr.exe", "--recognize-stream", str(os.getpid())],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW) as worker:
            def recognize(image):
                h, w = image.shape[:2]
                worker.stdin.write(struct.pack("<II", w, h))
                worker.stdin.write(memoryview(image).cast("B"))
                worker.stdin.flush()
                result = json.loads(worker.stdout.readline())
                if "error" in result:
                    raise RuntimeError(result["error"])
                return ["".join(word[0] for word in row) for row in result["lines"]]

            benchmark(args.engine, recognize, samples)
            worker.stdin.close()
            if worker.wait(timeout=10):
                raise RuntimeError("Windows OCR worker exited unsuccessfully")
    else:
        import cv2
        sys.path.insert(0, str(ROOT))
        from shizuru.engines.phyre.sen3.sen3_ocr_neural import load_engine

        cv2.setNumThreads(1)
        engine = load_engine(ROOT / ".local")

        def recognize(image):
            result = engine(cv2.cvtColor(image, cv2.COLOR_BGRA2BGR))
            return list(result.txts or ())

        benchmark(args.engine, recognize, samples)


if __name__ == "__main__":
    main()
