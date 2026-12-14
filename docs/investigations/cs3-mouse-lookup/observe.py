"""Sample the foreground CS3 cursor without changing focus, confinement, or input."""

import argparse
import ctypes as C
from ctypes import wintypes as W
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shizuru.engines.phyre.sen3.sen3 import IMAGE_NAME, IMAGE_SHA256


class CursorInfo(C.Structure):
    _fields_ = [("size", W.DWORD), ("flags", W.DWORD), ("cursor", W.HANDLE), ("pos", W.POINT)]


def api(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.argtypes = args
    fn.restype = result
    return fn


def run(pid, seconds):
    user = C.WinDLL("user32", use_last_error=True)
    kernel = C.WinDLL("kernel32", use_last_error=True)
    byref = C.byref
    ptr = C.POINTER
    dpi = api(user, "SetProcessDpiAwarenessContext", W.BOOL, W.HANDLE)
    foreground = api(user, "GetForegroundWindow", W.HWND)
    window_pid = api(user, "GetWindowThreadProcessId", W.DWORD, W.HWND, ptr(W.DWORD))
    rect = api(user, "GetClientRect", W.BOOL, W.HWND, ptr(W.RECT))
    origin = api(user, "ClientToScreen", W.BOOL, W.HWND, ptr(W.POINT))
    clip = api(user, "GetClipCursor", W.BOOL, ptr(W.RECT))
    info = api(user, "GetCursorInfo", W.BOOL, ptr(CursorInfo))
    key = api(user, "GetAsyncKeyState", C.c_short, C.c_int)
    open_process = api(kernel, "OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
    image = api(kernel, "QueryFullProcessImageNameW", W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, ptr(W.DWORD))
    wait = api(kernel, "WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
    close = api(kernel, "CloseHandle", W.BOOL, W.HANDLE)
    if not dpi(-4):
        raise C.WinError(C.get_last_error())
    handle = open_process(0x101000, False, pid)  # synchronize and query limited information
    if not handle:
        raise C.WinError(C.get_last_error())
    try:
        length = W.DWORD(32768)
        path = C.create_unicode_buffer(length.value)
        if not image(handle, 0, path, byref(length)):
            raise C.WinError(C.get_last_error())
        binary = Path(path.value)
        if binary.name.lower() != IMAGE_NAME.lower():
            raise ValueError("Expected the Japanese CS3 executable")
        with binary.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != IMAGE_SHA256:
                raise ValueError("Unsupported CS3 build")
        print(json.dumps({"start_utc": datetime.now(timezone.utc).isoformat(), "pid": pid,
                          "sha256": IMAGE_SHA256}), flush=True)
        start = time.monotonic()
        previous = None
        last_record = start
        while time.monotonic() - start < seconds:
            status = wait(handle, 0)
            if status == 0:
                print('{"end":"game-exit"}', flush=True)
                return
            if status != 258:
                raise C.WinError(C.get_last_error())
            hwnd = foreground()
            owner = W.DWORD()
            window_pid(hwnd, byref(owner))
            record = {"foreground": owner.value == pid}
            if record["foreground"]:
                client, bounds, point = W.RECT(), W.RECT(), W.POINT()
                cursor = CursorInfo(size=C.sizeof(CursorInfo))
                if (rect(hwnd, byref(client)) and origin(hwnd, byref(point)) and clip(byref(bounds))
                        and info(byref(cursor)) and hwnd == foreground()):
                    record.update(client=[client.right, client.bottom], origin=[point.x, point.y],
                                  clip=[bounds.left, bounds.top, bounds.right, bounds.bottom],
                                  pos=[cursor.pos.x - point.x, cursor.pos.y - point.y],
                                  flags=cursor.flags, shift=key(0x10) < 0)
            now = time.monotonic()
            if record != previous or now - last_record >= 1:
                print(json.dumps({"ms": round(1000 * (now - start)), **record}), flush=True)
                previous, last_record = record, now
            time.sleep(0.008)
        print('{"end":"timeout"}', flush=True)
    finally:
        close(handle)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("--seconds", type=int, default=90)
    args = parser.parse_args()
    run(args.pid, args.seconds)
