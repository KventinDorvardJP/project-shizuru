"""One passive, bounded observation of the currently displayed CS3 textbox."""

import json
import argparse
import ctypes
import gzip
from hashlib import sha256
from time import time_ns
from ctypes import wintypes
from pathlib import Path
from queue import Empty, Queue
import sys

import frida

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3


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
    selection.add_argument("--next-page", action="store_true",
                           help="select the next naturally prepared and displayed page, including ordinarily eligible pages")
    parser.add_argument("--compare", action="store_true",
                        help="take a second window without the per-character dispatch hook")
    parser.add_argument("--specimen", action="store_true",
                        help="save original text-renderer operands and event order privately under .local")
    parser.add_argument("--clock-at", type=int, help="start a held specimen near this QPC timestamp in 100 ns units")
    args = parser.parse_args()
    if args.clock_at and (not args.specimen or args.compare or args.next_page or args.next_markup or args.next_rejected):
        parser.error("--clock-at requires a single held --specimen window")
    device = frida.get_local_device()
    processes = device.enumerate_processes(scope="full")
    target = capture.select_target(processes, sen3)
    if not target:
        raise SystemExit("No Japanese CS3 process.")
    capture.verify_image(capture.image_path(target, sen3), sen3)
    source = (sen3.SCRIPT.parent / "sen3_sample.js").read_text(encoding="utf-8")
    # Select sen3.js's existing module-export path. Only the diagnostic installs hooks.
    source += "\n" + sen3.prefix_composition_source()
    source += "const captureDecoder = (() => { const module = {exports: {}};\n"
    source += sen3.SCRIPT.read_text(encoding="utf-8")
    source += "\nreturn module.exports.decodePages; })();\n"
    waiting = args.next_rejected or args.next_markup or args.next_page
    source += f"const waitForRejected = {json.dumps(waiting)};\n"
    source += f"const wantMarkup = {json.dumps(args.next_markup)};\n"
    source += f"const anyPage = {json.dumps(args.next_page)};\n"
    source += f"const compareWindows = {json.dumps(args.compare)};\n"
    source += f"const saveSpecimen = {json.dumps(args.specimen)};\n"
    source += f"const startAtQpc = {json.dumps(args.clock_at)};\n"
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
            event = messages.get(timeout=50 if waiting else 9 if args.clock_at else 4)
            if event["type"] != "send":
                raise RuntimeError(event.get("description", "Probe error"))
            result = {**event["payload"], "gameForegroundBefore": foreground_before,
                      "gameForegroundAfter": game_foreground(target.pid)}
            if args.specimen:
                root = HERE.parents[2] / ".local"
                root.mkdir(exist_ok=True)
                output = root / f"i10-render-{time_ns()}.json.gz"
                result.update(schema="cs3-render-observation/1", imageSha256=sen3.IMAGE_SHA256,
                              observerSha256=sha256(source.encode()).hexdigest(),
                              waitedForPreparation=waiting, pid=target.pid)
                payload = json.dumps(result, separators=(",", ":"), ensure_ascii=True).encode()
                with output.open("xb") as out:
                    out.write(gzip.compress(payload, mtime=0))
                print(json.dumps({"privateFile": output.name, "jsonBytes": len(payload),
                                  "gzipBytes": output.stat().st_size, "jsonSha256": sha256(payload).hexdigest()}))
            else:
                print(json.dumps(result, indent=2))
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
