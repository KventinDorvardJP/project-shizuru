"""Observe natural CS3 pages. Emit private numeric receipts without dialogue or dumps."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from queue import Empty, Queue
import sys
from time import monotonic

import frida

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3


def digest(data):
    return sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=6)
    parser.add_argument("--seconds", type=int, default=180)
    args = parser.parse_args()
    device = frida.get_local_device()
    target = capture.select_target(device.enumerate_processes(scope="full"), sen3)
    if target is None:
        raise SystemExit("Launch Japanese CS3 first.")
    exe = Path(capture.image_path(target, sen3))
    capture.verify_image(exe, sen3)
    root = exe.parents[2] / "data" / "scripts"
    by_header = {}
    for path in root.glob("*/dat/*.dat"):
        with path.open("rb") as stream:
            head = stream.read(32)
            size = int.from_bytes(head[24:28], "little")
            if len(head) != 32 or not 32 <= size <= 65536:
                continue
            key = digest(head + stream.read(size - 32))
            by_header.setdefault(key, []).append(path)
    source = "const decoder = (() => { const module = {exports: {}};\n"
    source += sen3.SCRIPT.read_text(encoding="utf-8") + "\nreturn module.exports; })();\n"
    source += (HERE / "observe.js").read_text(encoding="utf-8")
    queue = Queue()
    session = device.attach(target.pid)
    try:
        script = session.create_script(source, runtime="qjs")
        script.on("message", lambda message, _: queue.put(message))
        script.load()
        try:
            deadline = monotonic() + args.seconds
            pages = 0
            while pages < args.pages and monotonic() < deadline:
                try:
                    message = queue.get(timeout=max(0, deadline - monotonic()))
                except Empty:
                    break
                if message["type"] != "send":
                    raise RuntimeError(message.get("description", "observer error"))
                event = message["payload"]
                if event["type"] == "display":
                    header = digest(bytes.fromhex(event.pop("header")))
                    record = bytes.fromhex(event.pop("record"))
                    pc = event["pc"]
                    matches = []
                    for path in by_header.get(header, []):
                        with path.open("rb") as stream:
                            stream.seek(pc)
                            if stream.read(len(record)) == record:
                                matches.append(str(path.relative_to(root).as_posix()))
                    event.update(header_sha256=header, record_sha256=digest(record),
                                 record_size=len(record), files=matches)
                    pages += 1
                print(json.dumps(event), flush=True)
            print(json.dumps({"type": "finished", "displays": pages}), flush=True)
        finally:
            if not session.is_detached:
                script.unload()
    finally:
        if not session.is_detached:
            session.detach()


if __name__ == "__main__":
    main()
