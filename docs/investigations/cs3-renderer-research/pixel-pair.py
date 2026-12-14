"""Coordinate one private game-window capture with the existing bounded renderer observer."""

import argparse
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import frida

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hwnd", type=int, help="main window handle of the Japanese CS3 process")
    args = parser.parse_args()
    game = capture.select_target(frida.get_local_device().enumerate_processes(scope="full"), sen3)
    if not game:
        raise SystemExit("No Japanese CS3 process")
    capture.verify_image(capture.image_path(game, sen3), sen3)
    ticks = ctypes.c_longlong()
    hz = ctypes.c_longlong()
    if not ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(hz)) or not (
        ctypes.windll.kernel32.QueryPerformanceCounter(ctypes.byref(ticks))
    ):
        raise OSError("QPC unavailable")
    target = ticks.value * 10_000_000 // hz.value + 20_000_000
    local = ROOT / ".local"
    with subprocess.Popen([local / "i10-frame-clock.exe", "cs3", str(game.pid), str(args.hwnd), str(target)],
                          cwd=ROOT, stdout=subprocess.PIPE, text=True,
                          creationflags=subprocess.CREATE_NO_WINDOW) as pixels:
        native = subprocess.run([sys.executable, HERE / "observe.py", "--specimen", "--clock-at", str(target)],
                                cwd=ROOT, capture_output=True, text=True, timeout=15)
        events, _ = pixels.communicate(timeout=7)
    rows = [list(map(int, line.split(",")[1:])) for line in events.splitlines() if line.startswith("game,")]
    observation = json.loads(native.stdout) if native.returncode == 0 else None
    images = []
    for index, stamp, width, height, x, y, cw, ch, l, t, r, b, dpi, foreground in rows:
        path = local / f"i10-window-{target}-{index}.bgra"
        images.append(dict(name=path.name, sha256=sha256(path.read_bytes()).hexdigest(), qpc100ns=stamp,
                           size=[width,height], client=[x,y,cw,ch], frameBounds=[l,t,r,b],
                           dpi=dpi, foreground=bool(foreground)))
    manifest = dict(schema=1, targetQpc100ns=target, pid=game.pid, imageSha256=sen3.IMAGE_SHA256,
                    native=observation, nativeExit=native.returncode, pixelExit=pixels.returncode, images=images)
    name = local / f"i10-pair-{target}.json"
    with name.open("x", encoding="utf8") as out:
        json.dump(manifest, out, indent=2)
    print(json.dumps(dict(manifest=name.name, frames=len(images), nativeExit=native.returncode, pixelExit=pixels.returncode)))
    if native.returncode:
        print(native.stderr, file=sys.stderr)


if __name__ == "__main__":
    main()
