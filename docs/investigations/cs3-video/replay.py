"""Offline #64. Pace recorded pixels, never supply annotations to recognition."""

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter, sleep

import cv2
import numpy as np
import psutil

from docs.investigations.probes.cs3_ocr_providers import Windows
from shizuru.engines.phyre.sen3.sen3_ocr_alignment import localize
from shizuru.engines.phyre.sen3.sen3_ocr_neural import load_engine, recognize

from panel import Tracker
from retrieval import Search


def ms():
    return perf_counter() * 1000


def provider(name, root):
    if name == "cascade":
        secondary, stop = provider("pp", root)
        primary, close = provider("windows", root)

        def shutdown():
            try:
                close()
            finally:
                stop()

        return (primary, secondary), shutdown
    if name == "windows":
        worker = Windows(root / "i15-bench-words.exe")
        return lambda crop: worker(crop)[0]["words"], worker.close
    engine = load_engine(root)
    return lambda crop: recognize(engine, crop, cv2, np), lambda: None


def align(text, result, box):
    # Correct the OCR angle around the crop center, then undo reference scaling.
    x, y, w, h = box
    cells, _ = localize(text, range(len(text)), result, w, h)
    return [[c.char_index, x + (c.left+c.right)*w/3840, y + (c.top+c.bottom)*h/2160]
            for c in cells]


def attempt(bgr, scan, search, epoch, box):
    t = ms()
    result = scan(cv2.cvtColor(bgr, cv2.COLOR_BGR2BGRA))
    rows = ["".join(word[0] for word in line) for line in result["lines"]]
    read = ms()
    job = dict(rows=rows, scan_ms=read-t, engine_ms=result["recognition_ms"])
    page = search.match(rows)
    matched = ms()
    job.update(match_ms=matched-read, key=page.key if page else None)
    if page:
        english = search.english(page)
        ready = ms()
        job.update(english_ms=ready-matched, english_ready=ready-epoch)
        cells = align(page.text, result, box)
        aligned = ms()
        job.update(cells=cells, align_ms=aligned-ready, positions_ready=aligned-epoch)
        if english:
            job.update(source=asdict(english.source), method=english.method,
                       en_hash=sha256(english.text.encode()).hexdigest())
    return job


def run_job(job, bgr, scan, search, epoch, delay):
    begin = ms()
    job["queue_ms"] = begin - epoch - job["submitted"]
    if delay:
        sleep(delay / 1000)
    if isinstance(scan, tuple):
        first, second = scan
        result = attempt(bgr, first, search, epoch, job["box"])
        if not result.get("cells"):
            retry = attempt(bgr, second, search, epoch, job["box"])
            job.update(windows=result, pp=retry)
            if result["key"] and retry["key"] and result["key"] != retry["key"]:
                result = dict(key=None, conflict=True, rows=result["rows"])
            elif not result["key"] or retry.get("cells"):
                result = retry
    else:
        result = attempt(bgr, scan, search, epoch, job["box"])
    job.update(result)
    job["done"] = ms()-epoch
    return job


def publish(job, generation, eligible, now):
    # Worker completion is not publication. Check the latest observation first.
    if not eligible or job["generation"] != generation:
        job["stale"] = True
    else:
        job["checked"] = now
        if job["key"]:
            job["jp"] = now
            if job.get("source"):
                job["en"] = now
            if job.get("cells"):
                job["positions"] = now


def frames(path, start, stop):
    video = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 4])
    try:
        if not video.isOpened() or [video.get(i) for i in (3, 4, 5)] != [1920, 1080, 60]:
            raise ValueError("expected 1920x1080 60 Hz")
        if not video.set(cv2.CAP_PROP_POS_MSEC, start * 1000 / 60):
            raise ValueError("seek failed")
        for n in range(start, stop):
            if not video.grab():
                raise EOFError(n)
            pts = video.get(cv2.CAP_PROP_POS_MSEC)
            if abs(pts - n * 1000 / 60) > 1:
                raise ValueError(f"unexpected frame timestamp at {n}: {pts}")
            if (n-start) % 2 == 0:
                ok, frame = video.retrieve()
                if not ok:
                    raise EOFError(n)
                yield n, pts, frame
    finally:
        video.release()


def buffered(source, depth):
    """Bound the decoder lead. Only the replay clock releases frames to the tracker."""
    if not depth:
        yield from source
        return
    with ThreadPoolExecutor(max_workers=1) as decoder:
        fifo = deque(decoder.submit(next, source, None) for _ in range(depth))
        try:
            # Fill before starting the clock. Decoding stays sequential in one worker.
            fifo[-1].result()
            while (frame := fifo.popleft().result()) is not None:
                fifo.append(decoder.submit(next, source, None))
                yield frame
        finally:
            for item in fifo:
                item.cancel()


def replay(path, start, stop, scan, search, pool, delay, buffer, tracker_type):
    tracker = tracker_type()
    samples, jobs, drops = [], [], []
    epoch = pending = last = current = None
    busy = 0
    for n, pts, frame in buffered(frames(path, start, stop), buffer):
        if epoch is None:
            epoch = ms() - pts
        # Decode may buffer, but no frame reaches the tracker before its PTS.
        sleep(max(0, (epoch+pts-ms())/1000))
        before = ms()
        if before-epoch-pts >= 1000/30:
            drops.append(n)
            continue
        generation, box = tracker.step(frame)
        now = ms()
        samples.append([n, pts, before-epoch-pts, now-before, generation, box is not None])
        if current and (generation != current["generation"] or not box):
            current["retired"] = now-epoch
            current = None
        if now-epoch-pts >= 1000/30:
            drops.append(n)
            continue
        if pending and pending.done():
            job = pending.result()
            pending = None
            publish(job, generation, bool(box), ms()-epoch)
            if "jp" in job:
                current = job
        if box and generation != last:
            if pending:
                busy += 1
                continue  # no backlog, retry on the latest stable crop
            x, y, w, h = box
            crop = frame[y:y+h, x:x+w].copy()
            job = dict(frame=n, pts=pts, generation=generation, box=box, submitted=ms()-epoch)
            pending = pool.submit(run_job, job, crop, scan, search, epoch, delay)
            jobs.append(job)
            last = generation
    if pending:
        pending.result()["stale"] = True  # never publish beyond the interval
    return dict(start=start, stop=stop, samples=samples, drops=drops, jobs=jobs, busy_ticks=busy)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("game", type=Path)
    p.add_argument("index", type=Path)
    p.add_argument("output", type=Path, help="new private JSON under .local/")
    p.add_argument("--provider", choices=["windows", "pp", "cascade"], required=True)
    p.add_argument("--console", action="store_true", help="use the separate console panel probe")
    p.add_argument("--frames", type=int, nargs=2, action="append", required=True,
                   metavar=("START", "STOP"), help="absolute 60 Hz frame range, stop excluded")
    p.add_argument("--warm-frame", type=int, required=True, help="earlier development frame")
    p.add_argument("--delay-ms", type=int, default=0, help="stress only, hold worker per job")
    p.add_argument("--buffer", type=int, default=0, help="predecode up to N samples before pacing")
    args = p.parse_args()
    root = Path(".local").resolve()
    if not args.output.resolve().is_relative_to(root) or args.output.exists():
        p.error("choose a fresh private output file under .local/")
    if any(not 0 <= args.warm_frame < start < stop for start, stop in args.frames):
        p.error("require an earlier warm frame and increasing intervals")
    if not 0 <= args.buffer <= 300 or args.delay_ms < 0:
        p.error("expected 0–300 buffered samples and nonnegative delay")
    cv2.setNumThreads(1)
    if args.console:
        from console_panel import Tracker as tracker_type
    else:
        tracker_type = Tracker
    begin = ms()
    search = Search(args.game, args.index)
    built = ms()
    scan, close = provider(args.provider, root)
    init = ms()
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            _, _, frame = next(frames(args.video, args.warm_frame, args.warm_frame+1))
            warm = ms()
            for worker in scan if isinstance(scan, tuple) else (scan,):
                pool.submit(worker, cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA)).result()
            report = dict(provider=args.provider, delay_ms=args.delay_ms, build_ms=built-begin,
                          index_counts=search.counts, init_ms=init-built, warm_ms=ms()-warm)
            report["buffer"] = args.buffer
            report["console"] = args.console
            report["runs"] = [replay(args.video, a, b, scan, search, pool, args.delay_ms, args.buffer,
                                     tracker_type)
                              for a, b in args.frames]
            report["rss_mib"] = psutil.Process().memory_info().rss / 2**20
    finally:
        close()
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False)
    print(args.provider, [(len(r["samples"]), len(r["jobs"]), len(r["drops"]))
                          for r in report["runs"]])


if __name__ == "__main__":
    main()
