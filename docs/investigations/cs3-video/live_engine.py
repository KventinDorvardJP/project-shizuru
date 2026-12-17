"""#65 research consumer. The caller owns capture, source guards and private output."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import cv2
import numpy as np
import psutil

from console_panel import Tracker
from replay import Search, ms, provider, publish, run_job


class LiveEngine:
    """One run. Drive start, step, expire and finish on the same consumer thread."""

    def __init__(self, game: Path, index: Path):
        self.game, self.index = game, index
        self.tracker = Tracker()
        self.pending = self.current = self.last = self.epoch = None
        self.frame = -1
        self.run = dict(start=0, samples=[], drops=[], jobs=[], busy_ticks=0)

    def __enter__(self):
        with ExitStack() as stack:
            stack.callback(cv2.setNumThreads, cv2.getNumThreads())
            cv2.setNumThreads(1)
            begin = ms()
            self.search = Search(self.game, self.index)
            self.text = {page.key: page.text for page in self.search.pages}
            built = ms()
            self.scan, close = provider("cascade", Path(".local").resolve())
            stack.callback(close)
            self.pool = stack.enter_context(ThreadPoolExecutor(max_workers=1))
            init = ms()
            warm = np.full((96, 512, 4), (108, 84, 25, 255), np.uint8)
            cv2.putText(warm, "Sample 123", (12, 64), cv2.FONT_HERSHEY_SIMPLEX,
                        1.4, (255, 255, 255, 255), 2)
            for scan in self.scan:
                self.pool.submit(scan, warm).result()
            self.report = dict(provider="cascade", console=True, buffer=0, delay_ms=0,
                               build_ms=built-begin, index_counts=self.search.counts,
                               init_ms=init-built, warm_ms=ms()-init)
            self.resources = stack.pop_all()
        return self

    def __exit__(self, *exc):
        try:
            self.resources.close()
        finally:
            self.scan = self.search = self.text = None

    def start(self, epoch):
        """Absolute replay.ms() just before capture, after warmup."""
        self.epoch = epoch

    def _retire(self, now):
        if self.current is not None:
            self.current["retired"] = now
            self.current = None

    def expire(self):
        """On source loss force three fresh samples, even for identical pixels."""
        self._retire(ms()-self.epoch)
        generation = self.tracker.generation
        self.tracker = Tracker()
        self.tracker.generation = generation + 1

    def step(self, n, arrival_ms, bgr):
        """Inspect a normalized 30 Hz sample. Arrival is relative to epoch, before queueing."""
        if n <= self.frame:
            raise ValueError("expected increasing frame IDs")
        self.frame = n
        before = ms()-self.epoch
        if before-arrival_ms >= 1000/30:
            self.run["drops"].append(n)
            return self.current
        generation, box = self.tracker.step(bgr)
        now = ms()-self.epoch
        self.run["samples"].append([n, arrival_ms, before-arrival_ms, now-before,
                                    generation, box is not None])
        if self.current and (generation != self.current["generation"] or not box):
            self._retire(now)
        if now-arrival_ms >= 1000/30:
            self.run["drops"].append(n)
            return self.current

        if self.pending and self.pending.done():
            job = self.pending.result()
            self.pending = None
            publish(job, generation, bool(box), ms()-self.epoch)
            if "checked" in job:
                job["checked_frame"] = n
            if "jp" in job:
                job["text"] = self.text[job["key"]]
                self.current = job
        if box and generation != self.last:
            if self.pending:
                self.run["busy_ticks"] += 1
            else:
                x, y, w, h = box
                crop = bgr[y:y+h, x:x+w].copy()
                job = dict(frame=n, pts=arrival_ms, generation=generation, box=box,
                           submitted=ms()-self.epoch)
                self.pending = self.pool.submit(run_job, job, crop, self.scan,
                                                self.search, self.epoch, 0)
                self.run["jobs"].append(job)
                self.last = generation
        return self.current

    def finish(self, stop):
        """End at the exclusive source frame count. No release during drain."""
        self.expire()
        if self.pending:
            self.pending.result()["stale"] = True
            self.pending = None
        self.run["stop"] = stop
        return dict(self.report, runs=[self.run], rss_mib=psutil.Process().memory_info().rss / 2**20)
