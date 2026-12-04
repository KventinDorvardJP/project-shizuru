import hashlib
import sys
from contextlib import nullcontext
from pathlib import Path
from queue import Empty, Queue
from threading import Event
from time import monotonic, sleep


class CaptureError(Exception):
    pass


def status(message):
    print(message, file=sys.stderr, flush=True)


def select_target(processes, adapter):
    matches = [process for process in processes
               if process.name.casefold() == adapter.IMAGE_NAME.casefold()]
    if len(matches) > 1:
        pids = ", ".join(str(process.pid) for process in matches)
        raise CaptureError(f"Multiple {adapter.IMAGE_NAME} instances (PIDs {pids}). "
                           "Leave only one running and start Shizuru again.")
    return matches[0] if matches else None


def image_path(process, adapter):
    path = Path(process.parameters.get("path") or "")
    if not path.is_absolute() or path.name.casefold() != adapter.IMAGE_NAME.casefold():
        raise CaptureError(f"Cannot verify the executable path for PID {process.pid}.")
    return path


def verify_image(path, adapter):
    with path.open("rb") as image:
        digest = hashlib.file_digest(image, "sha256").hexdigest()
    if digest != adapter.IMAGE_SHA256:
        raise CaptureError(f"Unsupported {path.name} (SHA-256 {digest}). "
                           f"Expected {adapter.IMAGE_SHA256}.")


def receive(events, game_id, diagnostics=None, detached=None, *, stop=None):
    deadline = monotonic() + 10
    ready = False
    while stop is None or not stop.is_set():
        timeout = 0.25
        if not ready:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise CaptureError("Instrumentation did not acknowledge readiness within 10 seconds.")
            timeout = min(timeout, remaining)
        try:
            kind, value = events.get(timeout=timeout)
        except Empty:
            continue

        ended = kind == "detached" or (detached is not None and detached.is_set())
        if diagnostics is not None and ended:
            diagnostics.clear()
        if kind == "detached":
            reason, crash = value
            if reason == "process-terminated" and crash is None:
                status("Game exited.")
                return
            if crash is not None:
                raise CaptureError(f"Target crashed ({reason}): {crash.summary}")
            raise CaptureError(f"Frida session detached unexpectedly ({reason}).")

        if value.get("type") == "error":
            stage = "script" if ready else "initialization"
            detail = value.get("stack") or value.get("description") or "unknown error"
            raise CaptureError(f"Instrumentation {stage} failure: {detail}")
        if value.get("type") != "send":
            continue

        payload = value.get("payload")
        if not isinstance(payload, dict):
            continue
        if ready and diagnostics is not None and not ended:
            diagnostics.handle(payload)
        if payload.get("type") == "ready" and not ready:
            ready = True
            status(f"{game_id}: ready. Open a fresh conversation. Ctrl+C detaches.")
        elif ready and payload.get("type") == "decode-error":
            status(f"{game_id}: skipped dialogue buffer: {payload.get('detail')}")
        elif ready and payload.get("type") == "dialogue":
            text = payload.get("text")
            if payload.get("game") == game_id and isinstance(text, str):
                sys.stdout.write(f"{text}\n\n")
                sys.stdout.flush()


def capture_session(frida, device, process, adapter, source, diagnostics=None, *, stop=None, overlay=None):
    path = image_path(process, adapter)
    verify_image(path, adapter)
    with (nullcontext(diagnostics) if overlay is None else overlay(process.pid)) as diagnostic:
        attach(frida, device, process, path, adapter, source, diagnostic, stop)


def attach(frida, device, process, path, adapter, source, diagnostics, stop):
    events = Queue()
    detached = Event()
    session = None
    script = None

    def on_detached(reason, crash):
        detached.set()
        events.put(("detached", (reason, crash)))

    try:
        status(f"Attaching to {adapter.IMAGE_NAME} (PID {process.pid}).")
        session = device.attach(process.pid)
        session.on("detached", on_detached)
        # Recheck the process after attach in case it exited during fingerprinting.
        current = select_target(device.enumerate_processes(scope="full"), adapter)
        if current is None or current.pid != process.pid:
            status("Game changed during attachment. Retrying detection.")
            return
        if image_path(current, adapter) != path:
            raise CaptureError("The game executable path changed during attachment.")
        script = session.create_script(source, name=adapter.GAME_ID, runtime="qjs")
        script.on("message", lambda message, data: events.put(("message", message)))
        script.load()
        receive(events, adapter.GAME_ID, diagnostics, detached, stop=stop)
    except frida.ProcessNotFoundError:
        status("Game exited during attachment.")
    except frida.InvalidOperationError as error:
        if session is None or not session.is_detached:
            raise CaptureError(f"Instrumentation setup failure: {error}") from error
        # A detach during script creation/load may be reported through both APIs.
        receive(events, adapter.GAME_ID, diagnostics, detached, stop=stop)
    finally:
        try:
            if diagnostics is not None:
                diagnostics.clear()
        finally:
            try:
                if script is not None:
                    try:
                        script.unload()
                    except frida.InvalidOperationError:
                        pass  # The script can already be destroyed after a target exit.
            finally:
                if session is not None:
                    session.detach()


def run_capture(frida, adapter, *, source=None, diagnostics_factory=None, overlay=None, stop=None):
    if source is None:
        source = adapter.SCRIPT.read_text(encoding="utf-8")
    device = frida.get_local_device()
    waiting = False
    def wait():
        if stop is None:
            sleep(1)
        else:
            stop.wait(1)

    while stop is None or not stop.is_set():
        target = select_target(device.enumerate_processes(scope="full"), adapter)
        if target is None:
            if not waiting:
                status(f"Waiting for {adapter.IMAGE_NAME}. Start the supported Japanese game.")
            waiting = True
            wait()
            continue
        waiting = False
        diagnostics = diagnostics_factory() if diagnostics_factory is not None else None
        capture_session(frida, device, target, adapter, source, diagnostics, stop=stop, overlay=overlay)
        wait()
