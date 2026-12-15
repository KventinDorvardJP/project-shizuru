"""Short, private, owner-operated Rewrite+ Friend diagnostic. See README.md."""

import argparse
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
from pathlib import Path
from queue import Queue
import re
import subprocess
import sys
from time import perf_counter_ns, sleep, time_ns

import frida

from memory_source import read_source, find_card

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from shizuru import capture
from shizuru.engines.siglus.rewrite import rewrite


def target(device):
    game = capture.select_target(device.enumerate_processes(scope="full"), rewrite)
    if game is None:
        raise capture.CaptureError("Start the verified game first")
    path = capture.image_path(game, rewrite)
    capture.verify_image(path, rewrite)
    return game.pid, path


def foreground(pid):
    u = c.windll.user32
    u.GetForegroundWindow.restype = w.HWND
    hwnd = u.GetForegroundWindow()
    owner = w.DWORD()
    u.GetWindowThreadProcessId(w.HWND(hwnd), c.byref(owner))
    if owner.value != pid or u.IsIconic(w.HWND(hwnd)):
        return None
    return hwnd


def client(hwnd, pid):
    # The existing WGC helper checks the foreground window, physical size and DPI
    # before AND after reading the cursor-free window. No desktop capture.
    start = perf_counter_ns()
    job = subprocess.run([ROOT / ".local/cs3-ocr.exe", str(hwnd), str(pid),
                          "1280", "720", "96", "windowed", "capture-only"],
                         capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
    elapsed = (perf_counter_ns() - start) / 1e6
    if job.returncode:
        return dict(error=job.stderr.decode("ascii", "replace").strip()), None
    header, _, pixels = job.stdout.partition(b"\n")
    meta = json.loads(header)
    if not meta.get("capture_only") or len(pixels) != 1280 * 720 * 4:
        raise RuntimeError("Unexpected helper result")
    return dict(meta, acquire_ms=elapsed), pixels


def load(path):
    start = perf_counter_ns()
    source = read_source(path)
    ms = (perf_counter_ns() - start) / 1e6
    width, height, data = source
    return source, dict(width=width, height=height, decode_ms=ms,
                        digest=hashlib.sha256(data).hexdigest())


def sample(pid, directory, script, messages, log, out):
    # Fixed after the exploratory pass. Never follow arbitrary filenames or
    # depend on the game reopening an image when revisiting a selection.
    cards = {}
    for suffix in ("0010", "0011", "0012", "0020"):
        name = f"mn_mmb_info_text_f{suffix}.g00"
        cards[name], info = load(directory / name)
        log("reference", name=name, **info)
    if messages.get(timeout=8) != {"ready": True}:
        raise RuntimeError("Observer startup failed")
    log("ready")
    print("Memory observer ready. Waiting for the foreground game.", flush=True)
    deadline = perf_counter_ns() + 180_000_000_000
    current = previous = retained = None
    count = 0
    while count < 100 and perf_counter_ns() < deadline and not (out / "stop").exists():
        while not messages.empty():
            event = messages.get_nowait()
            if "error" in event:
                raise RuntimeError(event["error"])
            log("open", **event)
        hwnd = foreground(pid)
        if not hwnd:
            if current:
                log("lost-focus")
            current = None
            sleep(.1)
            continue
        seq = count
        count += 1
        before = script.exports_sync.context()
        meta, pixels = client(hwnd, pid)
        after = script.exports_sync.context()
        if pixels is None:
            log("capture-failed", seq=seq, **meta)
            current = None
            sleep(.4)
            continue
        key = hashlib.sha256(pixels).hexdigest()
        if key != previous:
            retained = f"{seq:03d}.bgra"
            (out / retained).write_bytes(pixels)
            previous = key
        start = perf_counter_ns()
        hits = [(name, xy) for name, source in cards.items()
                if (xy := find_card(pixels, source)) is not None]
        match_ms = (perf_counter_ns() - start) / 1e6
        log("frame", seq=seq, file=retained, before=before, after=after,
            hits=hits, match_ms=match_ms, **meta)
        unique = hits[0] if len(hits) == 1 else None
        if unique != current or seq == 0:
            print(f"Frame {seq}, match {unique}", flush=True)
        if unique and unique != current:
            # Re-open on a new positive display match even after game-side reuse.
            name, xy = unique
            fresh, info = load(directory / name)
            log("read", seq=seq, name=name, same=fresh == cards[name], **info)
            if fresh != cards[name]:
                raise RuntimeError("Source changed during observation")
        current = unique
        sleep(.25)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", help="fresh name under .local/issue55")
    label = parser.parse_args().session
    if not re.fullmatch("[a-zA-Z0-9_-]{1,40}", label):
        parser.error("invalid session label")
    if not (ROOT / ".local/cs3-ocr.exe").is_file():
        parser.error("build the WGC helper first")
    device = frida.get_local_device()
    pid, path = target(device)
    out = ROOT / ".local/issue55" / label
    out.mkdir(parents=True)
    messages = Queue()
    with (out / "events.jsonl").open("x", encoding="utf-8") as stream:
        def log(kind, **data):
            print(json.dumps(dict(kind=kind, ns=time_ns(), **data)), file=stream, flush=True)

        session = device.attach(pid)
        try:
            if target(device) != (pid, path):
                raise RuntimeError("Game changed")
            js = Path(__file__).with_name("observe.js").read_text(encoding="utf-8")
            script = session.create_script(js, runtime="qjs")
            script.on("message", lambda m, _: messages.put(m["payload"] if m["type"] == "send"
                                                          else {"error": "observer error"}))
            session.on("detached", lambda *_: messages.put({"error": "game detached"}))
            script.load()
            try:
                sample(pid, path.parent / "g00", script, messages, log, out)
            finally:
                if not session.is_detached:
                    script.unload()
        finally:
            session.detach()
            print("Observer detached.", flush=True)


if __name__ == "__main__":
    main()
