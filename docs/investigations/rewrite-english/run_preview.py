"""Launch the opt-in Rewrite+ English experiment with the local #51 reader."""

import argparse
from pathlib import Path
import sys
from threading import Event, Thread


def watch_console(stop):
    # Only read this terminal's input. No global shortcut or game input hook.
    import msvcrt

    while not stop.wait(0.1):
        if msvcrt.kbhit() and msvcrt.getwch() in ("q", "Q"):
            stop.set()


def run():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Focus this terminal and press Q to stop.")
    parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    reader = root / ".local/issue51/kotarou/tool"
    if not (reader / "siglus_ssu").is_dir():
        parser.error("Missing #51 reader. See the private setup in rewrite-english/README.md.")
    sys.path[:0] = [str(root), str(reader)]

    from preview import cli

    stop = Event()
    if sys.stdin.isatty():
        print("In this terminal press Q to stop the preview.", file=sys.stderr, flush=True)
        Thread(target=watch_console, args=(stop,), daemon=True).start()
    try:
        return cli(stop)
    finally:
        stop.set()


if __name__ == "__main__":
    raise SystemExit(run())
