"""Take a one-shot native geometry sample of an operator-identified CS3 page."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from queue import Empty, Queue

from shizuru import capture

from . import sen3
from .sen3_positioning import map_page, page_lines


def sample_page(frida, page):
    lines = page_lines(page)
    device = frida.get_local_device()
    target = capture.select_target(device.enumerate_processes(scope="full"), sen3)
    if target is None:
        raise capture.CaptureError(f"Start {sen3.IMAGE_NAME} and fully reveal the expected page.")
    path = capture.image_path(target, sen3)
    capture.verify_image(path, sen3)
    events = Queue()
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    source += f"\nsampleRuns({json.dumps(lines)});"
    session = device.attach(target.pid)
    try:
        session.on("detached", lambda reason, crash: events.put({"description": f"Detached: {reason}"}))
        current = capture.select_target(device.enumerate_processes(scope="full"), sen3)
        if current is None or current.pid != target.pid or capture.image_path(current, sen3) != path:
            raise capture.CaptureError("Game changed during attachment.")
        script = session.create_script(source, name="sen3-sample", runtime="qjs")
        try:
            script.on("message", lambda message, data: events.put(message))
            script.load()
            message = events.get(timeout=3)
            payload = message.get("payload", {})
            if payload.get("type") != "native-runs":
                raise capture.CaptureError(message.get("description", "Unexpected sampler response."))
            if payload["error"]:
                raise capture.CaptureError(payload["error"])
            try:
                cells = map_page(page, payload["runs"])
            except ValueError as error:
                raise capture.CaptureError(f"{error} ({payload['visits']} native visits).") from error
            return cells, payload["visits"]
        except Empty as error:
            raise capture.CaptureError("Native sampler did not finish within three seconds.") from error
        finally:
            try:
                script.unload()
            except frida.InvalidOperationError:
                pass  # Target already exited or the script never loaded.
    finally:
        session.detach()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page_file", type=Path, help="UTF-8 decoded text with one authored line per row")
    args = parser.parse_args()
    try:
        import frida
    except ImportError:
        parser.exit(1, "Install the project's Frida dependency before sampling.\n")
    try:
        with args.page_file.open(encoding="utf-8-sig") as file:
            page = file.read(128 * 97 + 1).removesuffix("\n")
        cells, visits = sample_page(frida, page)
    except (capture.CaptureError, OSError, ValueError, frida.InvalidOperationError,
            frida.InvalidArgumentError, frida.PermissionDeniedError, frida.ProcessNotFoundError,
            frida.ProcessNotRespondingError, frida.NotSupportedError, frida.TimedOutError,
            frida.TransportError) as error:
        parser.exit(1, f"Native sample skipped: {error}\n")
    print(json.dumps({"visits": visits, "cells": [asdict(cell) for cell in cells]}))


if __name__ == "__main__":
    main()
