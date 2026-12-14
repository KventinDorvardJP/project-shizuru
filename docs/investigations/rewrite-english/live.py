"""One private #51 observation. Only metadata for fully revealed literal bodies goes to stdout."""

import argparse
from contextlib import redirect_stdout
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
from threading import Event, Timer

import frida
from siglus_ssu.common import scene_string_xor_key

from shizuru import capture
from shizuru.engines.siglus.rewrite import rewrite

HERE = Path(__file__).resolve().parent


def source():
    positioning = rewrite.SCRIPT.with_name("positioning.js").read_text(encoding="utf-8")
    # Take identity in the same entry callback as #48. Keep #49's serial,
    # invalidation and complete-map gates. Do not edit either installed hook.
    marker = 'send({ type: "rewrite-start",'
    if positioning.count(marker) != 1:
        raise ValueError("Unexpected positioning script")
    positioning = positioning.replace(marker, marker + ' identity: rewriteIdentity(context, page),')
    return "\n".join(((HERE / "identity.js").read_text(encoding="utf-8"),
                      positioning, rewrite.SCRIPT.read_text(encoding="utf-8")))


def same_literal(scene, key, body):
    """Check the native coordinates and raw UTF-16 units against a local decoded JP scene."""
    if len(scene) != key["sceneBytes"] or hashlib.sha256(scene).hexdigest() != key["sceneSha256"]:
        return False
    _, code, size, index, count, pool = struct.unpack_from("<6I", scene)
    pc, sid, flag = key["pc"], key["stringId"], key["readFlag"]
    flags, flag_count = struct.unpack_from("<2I", scene, 0x7c)
    if not (9 <= pc <= size - 5 and 0 <= sid < count and 0 <= flag < flag_count):
        return False
    if struct.unpack_from("<BiiBi", scene, code + pc - 9) != (2, 20, sid, 49, flag):
        return False
    if struct.unpack_from("<I", scene, flags + 4 * flag)[0] != key["line"]:
        return False
    start, units = struct.unpack_from("<2I", scene, index + sid * 8)
    if (start, units) != (key["stringOffset"], key["units"]) or not 1 <= units <= 128:
        return False
    mask = scene_string_xor_key(sid)
    raw = struct.unpack_from(f"<{units}H", scene, pool + start * 2)
    return struct.pack(f"<{units}H", *(u ^ mask for u in raw)) == body.encode("utf-16-le")


class Observation:
    def __init__(self, decoded, emit):
        self.decoded = lru_cache(maxsize=1)(decoded)
        self.emit = emit
        self.clear()

    def clear(self):
        self.key = self.body = None

    def handle(self, event):
        kind, page = event.get("type"), event.get("page")
        if kind == "rewrite-unavailable":
            raise capture.CaptureError("Native positioning is unavailable.")
        if kind == "rewrite-start":
            self.clear()
            key = event.get("identity") or {}
            if key.get("page") == page and "reason" not in key:
                self.key = key
            else:
                capture.status(f"p{page} no identity ({key.get('reason', 'missing')})")
            return
        if self.key is None or page != self.key["page"]:
            return
        if kind == "rewrite-clear":
            capture.status(f"p{page} retired before complete map")
            self.clear()
        elif kind == "dialogue":
            self.body = event["text"]
        elif kind == "rewrite-map":
            key, body = self.key, self.body
            self.clear()  # Drop renewals. A new start is required, even for identical text.
            cells = event["cells"]
            if (not body or len(cells) != len(body) or
                    not same_literal(self.decoded(key["scene"]), key, body)):
                capture.status(f"p{page} rejected source/span")
                return
            self.emit(dict(key, rows=len({cell["y"] for cell in cells})))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=180, choices=range(1, 601), metavar="1..600")
    args = parser.parse_args()
    device = frida.get_local_device()
    process = capture.select_target(device.enumerate_processes(scope="full"), rewrite)
    if not process:
        raise capture.CaptureError("Start the supported Japanese Rewrite+ first.")
    path = capture.image_path(process, rewrite)
    capture.verify_image(path, rewrite)
    from offline import Pair
    pair = Pair(path.with_name("Scene.pck"), path.with_name("SceneEN.pck"))
    destination = sys.stdout

    def emit(receipt):
        print(json.dumps(receipt), file=destination, flush=True)
        capture.status(f"p{receipt['page']} complete JP source, {receipt['rows']} row(s)")

    probe = Observation(pair.jp.decoded, emit)
    stop = Event()
    timer = Timer(args.seconds, stop.set)
    timer.daemon = True
    timer.start()
    try:
        # capture_session rechecks the file and target, handles the handshake
        # and detaches in finally. Discard ordinary console text even on errors.
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
            capture.capture_session(frida, device, process, rewrite, source(), probe, stop=stop)
    except KeyboardInterrupt:
        pass
    finally:
        timer.cancel()
    capture.status("Observation ended.")


if __name__ == "__main__":
    main()
