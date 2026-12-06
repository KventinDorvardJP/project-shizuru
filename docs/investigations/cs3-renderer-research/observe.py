"""One passive, bounded observation of the currently displayed CS3 textbox."""

import json
import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
from queue import Empty, Queue
import sys

import frida

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from shizuru import capture, sen3


def game_foreground(pid):
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user32.GetForegroundWindow()
    process = wintypes.DWORD()
    if not hwnd or not user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(process)):
        return None
    return process.value == pid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--next-rejected", action="store_true",
                        help="wait up to 45 seconds for a naturally displayed, source-rejected page")
    selection.add_argument("--next-markup", action="store_true",
                           help="select a fresh capture retaining a hash anywhere in the page")
    parser.add_argument("--compare", action="store_true",
                        help="take a second window without the per-character dispatch hook")
    args = parser.parse_args()
    device = frida.get_local_device()
    processes = device.enumerate_processes(scope="full")
    target = capture.select_target(processes, sen3)
    if not target:
        raise SystemExit("No Japanese CS3 process.")
    capture.verify_image(capture.image_path(target, sen3), sen3)
    source = (sen3.SCRIPT.parent / "sen3_sample.js").read_text(encoding="utf-8")
    # Select sen3.js's existing module-export path. Only the diagnostic installs hooks.
    source += "\nconst captureDecoder = (() => { const module = {exports: {}};\n"
    source += sen3.SCRIPT.read_text(encoding="utf-8")
    source += "\nreturn module.exports.decodePages; })();\n"
    waiting = args.next_rejected or args.next_markup
    source += f"const waitForRejected = {json.dumps(waiting)};\n"
    source += f"const wantMarkup = {json.dumps(args.next_markup)};\n"
    source += f"const compareWindows = {json.dumps(args.compare)};\n"
    source += (HERE / "projection.js").read_text(encoding="utf-8") + "\n"
    source += "\n" + (HERE / "observe.js").read_text(encoding="utf-8")
    messages = Queue()
    session = device.attach(target.pid)
    try:
        script = session.create_script(source, name="cs3-source-correspondence", runtime="qjs")
        script.on("message", lambda message, _: messages.put(message))
        foreground_before = game_foreground(target.pid)
        script.load()
        try:
            event = messages.get(timeout=50 if waiting else 4)
            if event["type"] != "send":
                raise RuntimeError(event.get("description", "Probe error"))
            print(json.dumps({**event["payload"], "gameForegroundBefore": foreground_before,
                              "gameForegroundAfter": game_foreground(target.pid)}, indent=2))
        except Empty:
            raise SystemExit("No completed window before the host deadline.")
        finally:
            if not session.is_detached:
                script.unload()
    finally:
        if not session.is_detached:
            session.detach()


if __name__ == "__main__":
    main()
