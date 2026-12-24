import hashlib
import sys
from contextlib import nullcontext
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Timer
from time import monotonic, sleep, time_ns


class CaptureError(Exception):
    pass


def status(message):
    # A concurrent diagnostic must not separate the readiness line from its newline.
    sys.stderr.write(f"{message}\n")
    sys.stderr.flush()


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


def receive(events, game_id, diagnostics=None, detached=None, *, stop=None, specimen_message=None,
            specimen_diagnostics=None, qualify_dialogue=None, on_ready=None):
    deadline = monotonic() + 10
    ready = False
    while stop is None or not stop.is_set():
        ocr = getattr(diagnostics, "ocr", None)
        if ready and ocr is not None and events.empty() and (detached is None or not detached.is_set()):
            ocr.poll()
        timeout = 0.025 if ocr is not None else 0.25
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
        if diagnostics is not None and ended and specimen_diagnostics is None:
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
        if payload.get("type") == "cs3-specimen":
            if specimen_message is not None:
                specimen_message(payload)
            continue
        if ended or (stop is not None and stop.is_set()):
            if specimen_diagnostics is not None:
                specimen_diagnostics(payload)
            continue
        if (ready and qualify_dialogue is not None and payload.get("type") in ("dialogue", "script-identity")
                and payload.get("game") == game_id):
            payload = qualify_dialogue(payload)
        if ready and diagnostics is not None:
            diagnostics.handle(payload)
        if payload.get("type") == "ready" and not ready:
            ready = True
            status(f"{game_id}: ready. Open a fresh conversation. Ctrl+C detaches.")
            if on_ready is not None:
                on_ready()
        elif ready and payload.get("type") == "decode-error":
            status(f"{game_id}: skipped dialogue buffer: {payload.get('detail')}")
        elif ready and payload.get("type") == "dialogue":
            text = payload.get("text")
            if payload.get("game") == game_id and isinstance(text, str):
                sys.stdout.write(f"{text}\n\n")
                sys.stdout.flush()


def capture_session(frida, device, process, adapter, source, diagnostics=None, *, stop=None, overlay=None,
                    specimen_factory=None, music=None):
    path = image_path(process, adapter)
    started_ns = time_ns() if music is not None else None
    verify_image(path, adapter)
    with (nullcontext(diagnostics) if overlay is None else overlay(process.pid, path)) as diagnostic:
        recorder = specimen_factory(diagnostic.session_id, process.pid, source) if specimen_factory else None
        if recorder is not None:
            diagnostic.specimens = recorder
        try:
            attach(frida, device, process, path, adapter, source, diagnostic, stop, recorder,
                   music=music, started_ns=started_ns)
        finally:
            if music is not None:
                music.close()


def attach(frida, device, process, path, adapter, source, diagnostics, stop, recorder=None, *,
           music=None, started_ns=None):
    events = Queue()
    detached = Event()
    session = None
    script = None
    detach_reason = "host-detach"
    drain_diagnostics = None
    drain_packets = []
    resources = adapter.script_resources(path) if hasattr(adapter, "script_resources") else None

    def on_detached(reason, crash):
        nonlocal detach_reason
        detach_reason = reason
        detached.set()
        events.put(("detached", (reason, crash)))

    def recording_gap(reason):
        collection = getattr(recorder, "collection", None)
        if collection is not None:
            collection.gap(reason)

    def specimen_message(payload, *, acknowledge=True):
        if acknowledge and (detached.is_set() or (stop is not None and stop.is_set())):
            # The agent can have one unacknowledged checkpoint in transit.
            drain_packets.append(payload)
            return
        try:
            recorder.submit(payload["packet"])
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            recording_gap("invalid-specimen-packet")
            status(f"CS3 specimen transport discarded an invalid packet ({type(error).__name__}).")
        finally:
            if acknowledge and not detached.is_set():
                try:
                    script.post({"type": "cs3-specimen-ack"})
                except (frida.InvalidOperationError, frida.TransportError):
                    pass

    def record_during_shutdown(payload):
        nonlocal drain_diagnostics
        if drain_diagnostics is None:
            drain_diagnostics = diagnostics.for_specimen_drain()
        drain_diagnostics.handle(payload)

    def stop_recorder():
        final = None
        if script is not None and not detached.is_set():
            cancellable = frida.Cancellable()
            timer = Timer(1, cancellable.cancel)
            timer.daemon = True
            timer.start()
            try:
                with cancellable:
                    final = script.exports_sync.stop_specimens(detach_reason)
            except (frida.RPCException, frida.OperationCancelledError, frida.InvalidOperationError,
                    frida.TransportError) as error:
                recording_gap("specimen-drain-incomplete")
                status(f"CS3 specimen final drain incomplete ({type(error).__name__}).")
            finally:
                timer.cancel()
        # Map queued results in order using private page state. Submit snapshots
        # after mapping, with the checkpoint ahead of its final replacement.
        for _ in range(events.qsize()):
            kind, message = events.get_nowait()
            if kind == "message" and message.get("type") == "send":
                payload = message.get("payload")
                if isinstance(payload, dict):
                    if payload.get("type") == "cs3-specimen":
                        drain_packets.append(payload)
                    else:
                        record_during_shutdown(payload)
        for payload in drain_packets:
            specimen_message(payload, acknowledge=False)
        if final:
            for packet in final["packets"]:
                specimen_message({"packet": packet}, acknowledge=False)
        elif detached.is_set():
            recording_gap("specimen-drain-unavailable")
            status(f"CS3 specimen final drain unavailable after {detach_reason}. Checkpoints may be incomplete.")
        return {key: final[key] for key in ("dropped", "coalesced")} if final else None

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
        on_ready = None
        if music is not None:
            def start_music(create_script=None):
                music.start(process.pid, path, started_ns, detached, stop,
                            session_id=getattr(diagnostics, "session_id", None), create_script=create_script)

            if getattr(adapter, "MUSIC_SCRIPT", None) is not None:
                # Native readers need the mapped-build handshake. File readers
                # retain their independent startup, even before capture is ready.
                on_ready = lambda: start_music(session.create_script)
            else:
                start_music()
        receive(events, adapter.GAME_ID, diagnostics, detached, stop=stop,
                specimen_message=specimen_message if recorder else None,
                specimen_diagnostics=record_during_shutdown if recorder else None,
                qualify_dialogue=resources.qualify if resources is not None else None,
                on_ready=on_ready)
    except frida.ProcessNotFoundError:
        status("Game exited during attachment.")
    except frida.InvalidOperationError as error:
        if session is None or not session.is_detached:
            raise CaptureError(f"Instrumentation setup failure: {error}") from error
        # A detach during script creation/load may be reported through both APIs.
        receive(events, adapter.GAME_ID, diagnostics, detached, stop=stop,
                specimen_message=specimen_message if recorder else None,
                specimen_diagnostics=record_during_shutdown if recorder else None)
    finally:
        if music is not None:
            music.cancel.set()  # Do not join the reader until after the specimen drain.
        transport = None
        try:
            if recorder is not None:
                transport = stop_recorder()
                if getattr(diagnostics, "ocr", None) is None:
                    diagnostics.specimens = None
            if diagnostics is not None:
                diagnostics.clear()
                if getattr(diagnostics, "ocr", None) is not None:
                    diagnostics.ocr.close()
                diagnostics.specimens = None
        finally:
            try:
                if script is not None:
                    try:
                        script.unload()
                    except frida.InvalidOperationError:
                        pass  # The script can already be destroyed after a target exit.
            finally:
                try:
                    if session is not None:
                        session.detach()
                finally:
                    if recorder is not None:
                        recorder.close(transport)


def run_capture(frida, adapter, *, source=None, diagnostics_factory=None, overlay=None, stop=None,
                specimen_factory=None, ost=False, music_updates=None):
    if source is None:
        source = adapter.capture_source() if hasattr(adapter, "capture_source") else adapter.SCRIPT.read_text(encoding="utf-8")
    device = frida.get_local_device()
    music = None
    if ost and callable(getattr(adapter, "observe_music", None)):
        from .music import MusicObserver
        music = MusicObserver(adapter, status, updates=music_updates)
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
        capture_session(frida, device, target, adapter, source, diagnostics, stop=stop, overlay=overlay,
                        specimen_factory=specimen_factory, music=music)
        wait()
