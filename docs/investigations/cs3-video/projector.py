"""#65. Read only the verified full-screen OBS projector on the main 1080p display."""

import ctypes as c
from ctypes import wintypes as w
from time import perf_counter, sleep
from contextlib import ExitStack

import cv2
import numpy as np
import psutil

W, H = 1920, 1080
u, g = c.windll.user32, c.windll.gdi32
for func in (u.GetDC, g.CreateCompatibleDC, g.CreateDIBSection, g.SelectObject):
    func.restype = w.HANDLE
g.CreateDIBSection.argtypes = [w.HDC, c.c_void_p, w.UINT, c.POINTER(c.c_void_p), w.HANDLE, w.DWORD]
g.SelectObject.argtypes = [w.HDC, w.HANDLE]
g.BitBlt.argtypes = [w.HDC, c.c_int, c.c_int, c.c_int, c.c_int, w.HDC, c.c_int, c.c_int, w.DWORD]
g.DeleteObject.argtypes = [w.HANDLE]
g.DeleteDC.argtypes = [w.HDC]
u.ReleaseDC.argtypes = [w.HWND, w.HDC]
g.CreateCompatibleDC.argtypes = [w.HDC]
u.SetProcessDpiAwarenessContext(c.c_void_p(-4))


def check(value):
    if not value:
        raise c.WinError()
    return value


def unobstructed(hwnd):
    # Check the entire rectangle, including small pop-ups between test points.
    current = u.GetTopWindow(0)
    for _ in range(512):
        if current == hwnd:
            return True
        if not current:
            break
        if u.IsWindowVisible(current) and not u.IsIconic(current):
            r = w.RECT()
            cloaked = w.DWORD()
            c.windll.dwmapi.DwmGetWindowAttribute(current, 14, c.byref(cloaked), 4)
            # Extended frame bounds omit invisible resize borders on the adjacent monitor.
            if c.windll.dwmapi.DwmGetWindowAttribute(current, 9, c.byref(r), c.sizeof(r)):
                if not u.GetWindowRect(current, c.byref(r)):
                    return False
            if (not cloaked.value
                    and min(r.right, W) > max(0, r.left) and min(r.bottom, H) > max(0, r.top)):
                return False
        current = u.GetWindow(current, 2)  # GW_HWNDNEXT
    return False


class Projector:
    def __init__(self, hwnd):
        self.window = hwnd
        pid = w.DWORD()
        check(u.GetWindowThreadProcessId(hwnd, c.byref(pid)))
        self.obs = psutil.Process(pid.value)
        if self.obs.name().lower() != "obs64.exe" or not self.visible():
            raise ValueError("need an unobstructed main-display OBS projector at 1920x1080")

    def visible(self):
        hwnd = self.window
        title, pid, rect = c.create_unicode_buffer(512), w.DWORD(), w.RECT()
        u.GetWindowTextW(hwnd, title, len(title))
        u.GetWindowThreadProcessId(hwnd, c.byref(pid))
        u.GetClientRect(hwnd, c.byref(rect))
        u.MapWindowPoints(hwnd, 0, c.byref(rect), 2)
        return (pid.value == self.obs.pid and u.IsWindowVisible(hwnd) and not u.IsIconic(hwnd)
                and not u.IsHungAppWindow(hwnd)
                and any(s in title.value.lower() for s in ("projector", "プロジェクタ"))
                and (rect.left, rect.top, rect.right, rect.bottom) == (0, 0, W, H)
                and (u.GetSystemMetrics(0), u.GetSystemMetrics(1)) == (W, H)
                and unobstructed(hwnd)
                and all(u.GetAncestor(u.WindowFromPoint(w.POINT(x, y)), 2) == hwnd
                        for x in (20, 480, 960, 1440, 1899) for y in (20, 270, 540, 810, 1059)))

    def __enter__(self):
        with ExitStack() as resources:
            # GetDC(hwnd) returned a stale OBS backing surface. Copy exactly
            # the verified projector rectangle from the composed display.
            src = check(u.GetDC(0))
            resources.callback(u.ReleaseDC, 0, src)
            dst = check(g.CreateCompatibleDC(src))
            resources.callback(g.DeleteDC, dst)
            # BITMAPINFOHEADER, top-down BI_RGB.
            info = (c.c_int32 * 10)(40, W, -H, 1 | 32 << 16)
            bits = c.c_void_p()
            dib = check(g.CreateDIBSection(src, info, 0, c.byref(bits), None, 0))
            resources.callback(g.DeleteObject, dib)
            old = check(g.SelectObject(dst, dib))
            resources.callback(g.SelectObject, dst, old)
            self.array = np.frombuffer((c.c_ubyte * (W*H*4)).from_address(bits.value),
                                       np.uint8).reshape(H, W, 4)
            self.dst, self.src, self.resources = dst, src, resources.pop_all()
        return self

    def __exit__(self, *exc):
        self.resources.close()

    def grab(self):
        if not self.visible():
            return None
        check(g.BitBlt(self.dst, 0, 0, W, H, self.src, 0, 0, 0x00CC0020))
        check(g.GdiFlush())
        arrival = perf_counter() * 1000
        if not self.visible():
            return None
        return arrival, cv2.cvtColor(self.array, cv2.COLOR_BGRA2BGR)


def paced(deadline):
    """Wait for the next poll. Skip elapsed slots rather than catching up."""
    delay = deadline - perf_counter()
    if delay > 0:
        sleep(delay)
    missed = int(max(0, perf_counter() - deadline) * 60)
    return deadline + (1 + missed)/60, missed


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("hwnd", type=int)
    p.add_argument("still", type=Path)
    args = p.parse_args()
    if not args.still.resolve().is_relative_to(Path(".local").resolve()) or args.still.exists():
        p.error("use a fresh private .local/ still")
    cv2.setNumThreads(1)
    times, missed, distinct = [], 0, set()
    with Projector(args.hwnd) as source:
        start = deadline = perf_counter()
        while perf_counter() - start < 4:
            deadline, skipped = paced(deadline)
            missed += skipped
            pair = source.grab()
            if pair is None:
                raise RuntimeError("projector lost")
            t, image = pair
            times.append(t)
            distinct.add(hash(image[::8, ::8].tobytes()))
        print(len(times), "arrivals", len(distinct), "distinct subsamples", missed,
              "missed slots, intervals ms", np.percentile(np.diff(times), [50, 95, 100]))
        check(cv2.imwrite(str(args.still), cv2.resize(image, (960, 540))))
