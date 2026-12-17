"""Bounded #65 diagnostic. Only for a visually confirmed 1080p OBS projector."""

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import ctypes as c
import json
from pathlib import Path
from threading import Event
from time import perf_counter, sleep
import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageTk
import psutil

from projector import Projector, paced, u
from live_engine import LiveEngine, ms


def tile(frame, job):
    """Show the actual submitted pixels with estimated target cells. No OCR text redraw."""
    x, y, w, h = job["box"]
    left, top = max(x-14, 0), max(y-26, 0)
    view = frame[top:y+h+12, left:x+w+14].copy()
    for i, cx, cy in job.get("cells", ()):
        a, b = round(cx)-left, round(cy)-top
        cv2.rectangle(view, (a-16, b-17), (a+15, b+16), (210, 240, 45), 1)
        cv2.putText(view, str(i), (a-10, b-18), cv2.FONT_HERSHEY_SIMPLEX, .34,
                    (20, 230, 255), 1, cv2.LINE_AA)
    return view


class Panel:
    """Separate left-display strip. Fixed size and no input hooks."""

    def __init__(self, session, stop):
        if u.GetSystemMetrics(76) > -990:
            raise ValueError("requires a separate display to the left of the projector")
        self.root = r = tk.Tk()
        self.session = session
        r.withdraw()
        r.overrideredirect(True)
        r.geometry("970x240+-990+40")
        r.attributes("-topmost", True)
        self.status = tk.Label(r, bg="#102634", fg="#c0f4ed", anchor="w", padx=14,
                               font=("Segoe UI", 12, "bold"))
        self.status.pack(fill="x", ipady=4)
        tk.Button(r, text="Stop", command=stop.set).place(x=908, y=4, width=55)
        self.image = tk.Label(r, bg="#0c1b25", fg="#c7d2dd", font=("Segoe UI", 12))
        self.image.pack(expand=True, fill="both")
        self.set("Preparing", None)
        r.deiconify()
        r.update()
        if r.winfo_rootx() + r.winfo_width() > 0:
            r.destroy()
            raise RuntimeError("diagnostic is not on the left display")

    def set(self, message, pixels):
        self.status.config(text=f"SHIZURU     {self.session}     /     {message}")
        if pixels is None:
            self.image.config(image="", text="Waiting for a checked page")
            self.photo = None
        else:
            im = Image.fromarray(cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB))
            im.thumbnail((960, 192))
            self.photo = ImageTk.PhotoImage(im)
            self.image.config(image=self.photo, text="")
        self.root.update()


class Meter:
    def __init__(self, obs):
        self.processes = [obs, psutil.Process()]
        self.rows = []
        self.gpu = None
        try:
            dll = c.WinDLL("nvml.dll", winmode=0x800)
            if dll.nvmlInit_v2() == 0:
                self.gpu = dll
                self.handle = c.c_void_p()
                if dll.nvmlDeviceGetHandleByIndex_v2(0, c.byref(self.handle)):
                    self.close()
        except (AttributeError, OSError):
            self.close()
        self.sample("init")

    def sample(self, phase):
        gpu = None
        if self.gpu:
            data = (c.c_uint * 2)()
            if self.gpu.nvmlDeviceGetUtilizationRates(self.handle, c.byref(data)) == 0:
                gpu = data[0]
        self.rows.append([phase, ms(), psutil.cpu_percent(),
                          *(p.cpu_percent()/psutil.cpu_count() for p in self.processes), gpu])

    def baseline(self, phase):
        self.sample("reset")
        for _ in range(5):
            sleep(1)
            self.sample(phase)

    def close(self):
        if self.gpu:
            self.gpu.nvmlShutdown()
            self.gpu = None


def capture(source, epoch, folder, stop, latest, log, seconds):
    # No replay or growing queue. Keep private, sparse survey stills plus a
    # half-resolution binary stroke mask at each poll to bracket visual transitions.
    times = log["arrivals"]
    deadline = epoch / 1000
    prev = pause = None
    with source, (folder/"masks.bin").open("xb") as masks:
        while not stop.is_set() and perf_counter() - epoch/1000 < seconds:
            deadline, missed = paced(deadline)
            pair = source.grab()
            if pair is None:
                if pause is None:
                    pause = ms()-epoch
                    log["pauses"].append([len(times), pause, None])
                    latest.append(None)
                if ms()-epoch-pause > 5000 or not source.obs.is_running():
                    return "surface lost"
                sleep(.05)
                continue
            arrival, frame = pair
            if pause is not None:
                log["pauses"][-1][2] = arrival-epoch
                pause = prev = None
            n = len(times)
            times.append(arrival-epoch)
            if missed:
                log["missed"].append([n, missed])
            # The consumer may pop the single element at any time. Never
            # replace a pending loss notification with a new frame.
            if n % 2 == 0 and None not in latest:
                latest.append((n, times[n], frame))
            small = cv2.resize(frame, (960, 540), interpolation=cv2.INTER_AREA)
            ink = cv2.inRange(small, (151, 151, 151), (255, 255, 255))
            masks.write(np.packbits(ink))
            fingerprint = hash(frame[::12, ::12].tobytes())
            if fingerprint == prev:
                log["repeated"].append(n)
            prev = fingerprint
            if n % 15 == 0:
                if not cv2.imwrite(str(folder/f"{n}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 90]):
                    raise IOError("survey write failed")
        return "stop" if stop.is_set() else "time limit"


def measure(engine, source, panel, stop, meter, folder, seconds):
    log = dict(session=folder.name, arrivals=[], repeated=[], missed=[], display=[], skipped=[],
               gaps=[], pauses=[])
    latest = deque(maxlen=1)
    epoch = ms()
    engine.start(epoch)
    last, previous, current = -2, None, None
    ready = False
    tick, seen = 0, 0
    meter.sample("reset")
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(capture, source, epoch, folder, stop, latest, log, seconds)
        try:
            while not worker.done() and not stop.is_set():
                now = ms()-epoch
                if previous is not None and now-previous > 100:
                    engine.expire()
                    current = previous = None
                    log["gaps"].append(now)
                    panel.set("Signal gap", None)
                    log["display"].append([last, None, ms()-epoch])
                if not latest:
                    panel.root.update()
                    sleep(.001)
                    continue
                item = latest.pop()
                if item is None:
                    engine.expire()
                    current = previous = None
                    panel.set("Paused    /    Projector obscured", None)
                    log["display"].append([last, None, ms()-epoch])
                    print("PAUSED", last, flush=True)
                    ready = False
                    continue
                n, arrival, frame = item
                if n > last+2:
                    log["skipped"].extend(range(last+2, n, 2))
                last = n
                old_count = len(engine.run["jobs"])
                job = engine.step(n, arrival, frame)
                if len(engine.run["jobs"]) > old_count:
                    submitted = frame
                if engine.run["samples"] and engine.run["samples"][-1][0] == n:
                    previous = arrival
                if None in latest or stop.is_set():
                    continue
                if not ready:
                    panel.set("Ready    /    Main projector    /    Local OCR", None)
                    print(f"READY {folder.name}  1920x1080  projector verified  local cascade warm",
                          flush=True)
                    ready = True
                if job is not current:
                    current = job
                    if job:
                        gen = job["generation"]
                        message = f"P{gen}     JP    /    EN {job.get('method', 'withheld')}    /    {len(job.get('cells', []))} targets"
                        panel.set(message, tile(submitted, job))
                        seen += 1
                    else:
                        panel.set("Clear", None)
                    log["display"].append([n, job["generation"] if job else None, ms()-epoch])
                    if job and not cv2.imwrite(str(folder/f"p{gen}.jpg"), submitted,
                                               [cv2.IMWRITE_JPEG_QUALITY, 97]):
                        raise IOError("target still write failed")
                if now >= tick + 1000:
                    meter.sample("live")
                    tick = now
                    print(f"{now/1000:.1f}s  id {n}  jobs {len(engine.run['jobs'])}  releases {seen}"
                          f"  last10 polls repeated {sum(i>n-10 for i in log['repeated'][-10:])}"
                          f"  CPU/OBS/self/GPU {meter.rows[-1][2:]}", flush=True)
                panel.root.update()
        finally:
            stop.set()
            engine.expire()
            panel.set("Stopped", None)
            log["display"].append([last, None, ms()-epoch])
        log["reason"] = worker.result()
    log["end"] = ms()-epoch
    log.update(engine.finish(len(log["arrivals"])))
    return log


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("game", type=Path)
    p.add_argument("index", type=Path)
    p.add_argument("hwnd", type=int)
    p.add_argument("folder", type=Path)
    p.add_argument("--seconds", type=int, default=180, choices=range(1, 181), metavar="1..180")
    args = p.parse_args()
    if not args.folder.resolve().is_relative_to(Path(".local").resolve()) or args.folder.exists():
        p.error("supply a new private directory under .local/")
    source = Projector(args.hwnd)
    args.folder.mkdir(parents=True)
    stop, meter = Event(), Meter(source.obs)
    try:
        meter.baseline("before")
        with LiveEngine(args.game, args.index) as engine:
            panel = Panel(args.folder.name, stop)
            try:
                log = measure(engine, source, panel, stop, meter, args.folder, args.seconds)
            finally:
                panel.root.destroy()
        (args.folder/"run.json").write_text(json.dumps(log, allow_nan=False), encoding="utf8")
        print("RELEASED", log["reason"], len(log["arrivals"]), "frames", flush=True)
        meter.baseline("after")
        print("OBS responsive projector", bool(source.visible()), flush=True)
    finally:
        meter.close()
        (args.folder/"load.json").write_text(json.dumps(meter.rows), encoding="utf8")


if __name__ == "__main__":
    main()
