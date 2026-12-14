"""Opt-in #51 experimental English preview for one Japanese Rewrite+ attachment."""

from contextlib import contextmanager, redirect_stdout
from dataclasses import dataclass, field
from functools import lru_cache
import os
import struct
import subprocess
from threading import Event, Thread

import frida

import live
from offline import Pair
from offline_format import Record, StudyError
from preview_bitmap import bitmap
from replay import occurrence
from shizuru import capture
from shizuru.engines.siglus.rewrite import rewrite
from shizuru.engines.siglus.rewrite.diagnostics import Diagnostics, PRESENTER


LABELS = {
    "exact-structure": "EXACT STRUCTURE",
    "unique-voice": "UNIQUE VOICE",
    "anchored-structure": "INFERRED",
}
RECORD_ONLY = "RECORD ONLY — PAGE UNVERIFIED"


@dataclass(frozen=True)
class Candidate:
    label: str
    text: str = field(repr=False)
    english: Record | None = None


class Lookup:
    """Use the strict resolver first. Only this preview may disclose a helper case."""

    def __init__(self, pair):
        self.pair = pair
        self.decoded = lru_cache(maxsize=1)(pair.jp.decoded)

    def __call__(self, page, key):
        rejected = Candidate("UNAVAILABLE", "Japanese source or span unverified")
        if (not isinstance(key, dict) or key.get("page") != page.number or "reason" in key
                or len(page.cells) != len(page.text)):
            return rejected
        try:
            source = occurrence(dict(key, rows=len({cell[1] for cell in page.cells})))
            if not live.same_literal(self.decoded(source.scene), key, page.text):
                return rejected
        except (KeyError, ValueError, TypeError, struct.error):
            return rejected

        result = self.pair.resolve(source)
        record = result.english
        label = LABELS.get(result.method)
        if record and label and result.reason is None and result.english_text:
            return Candidate(label, result.english_text, record)
        if (record and result.method is None and result.english_text is None
                and result.reason == "voice-linked record with unproved page boundary"
                and record.scene == self.pair.en_slot(source.scene)):
            # Reuse the same cached pair. Address only the literal identified by
            # the unique voice + speaker decision, never its neighbours.
            _, en, _ = self.pair._scene_pair(source.scene, record.scene)
            index = en.by_pc.get(record.pc)
            if (index is not None and en.statements[index].literal
                    and en.statements[index].records == (record,)
                    and record.string_id is not None and 0 <= record.string_id < len(en.strings)):
                text = en.strings[record.string_id]
                if text and record.units and len(text.encode("utf-16-le")) == record.units * 2:
                    return Candidate(RECORD_ONLY, text, record)
        return Candidate("UNAVAILABLE", "No supported correspondence")


class Preview(Diagnostics):
    """#49 owns page validity. Keep at most one waiting request and one ready frame."""

    def __init__(self, pid, lookup, stop=None):
        super().__init__(pid, publish=self._publish)
        self.lookup = lookup
        self.stop = Event() if stop is None else stop
        self.failure = self.key = self.request = self.frame = None

    def handle(self, event):
        with self.changed:
            previous = self.page
            super().handle(event)
            if self.page is not None and self.page is not previous:
                self.key = event.get("identity")

    def _publish(self, state, page, epoch, reason=None):
        # Called under Diagnostics.changed. Renewals only extend the lease.
        if state == "sampled":
            self.request = (page, self.key, epoch, *self.view[1:])
        elif state == "invalidated":
            self.key = self.request = self.frame = None
            capture.status(f"preview p{page.number} retired ({reason})")

    def clear(self, reason="session ended"):
        with self.changed:
            if not self.closed:
                if reason != "session ended":
                    self.failure = reason
                self.stop.set()
                super().clear()

    def render(self):
        try:
            while True:
                with self.changed:
                    self.changed.wait_for(lambda: self.closed or self.request is not None)
                    if self.closed:
                        return
                    page, key, epoch, width, height = self.request
                    self.request = None
                candidate = self.lookup(page, key)
                with self.changed:
                    self._expire()
                    if page is not self.page:
                        continue
                pixels = bitmap(width, height, page.number, candidate.label, candidate.text)
                if len(pixels) != width * height * 4:
                    raise ValueError("Invalid frame size")
                jp = (f"{key['scene']}/{key['pc']}" if isinstance(key, dict)
                      and all(type(key.get(k)) is int for k in ("scene", "pc")) else "-")
                record = candidate.english
                en = f"{record.scene}/{record.pc}" if record else "-"
                status = f"preview p{page.number} JP {jp} EN {en} {candidate.label}"
                with self.changed:
                    self._expire()
                    if page is self.page:
                        self.frame = (page, epoch, width, height, pixels, status)
                        self.changed.notify_all()
        except Exception as error:
            self.clear(f"lookup or bitmap failed ({type(error).__name__})")

    def present(self, stream):
        def command(code, argument=0, width=0, height=0, pixels=None):
            stream.write(struct.pack("<4i", code, argument, width, height))
            if pixels is not None:
                stream.write(pixels)
            stream.flush()

        # One writer. Clear an old page even if its replacement is still parsing.
        try:
            with stream:
                command(1, self.pid, self.revision)
                shown = None
                while True:
                    with self.changed:
                        self.changed.wait_for(lambda: self.closed or self.frame is not None
                                              or (shown is not None and shown is not self.page))
                        self._expire()
                        if shown is None:
                            if self.closed:
                                return
                            if self.frame is None:
                                continue
                            page, epoch, width, height, pixels, status = self.frame
                            self.frame = None
                    if shown is not None:
                        command(0)
                        shown = None
                        continue
                    command(2, epoch, width, height, pixels)
                    shown = page
                    capture.status(f"{status} frame sent (epoch {epoch})")
        except OSError:
            self.clear("presenter unavailable")


@contextmanager
def overlay(pid, pair, stop=None):
    host = Preview(pid, Lookup(pair), stop)
    with subprocess.Popen([PRESENTER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as child:
        reader = Thread(target=host.read, args=(child.stdout,))
        writer = Thread(target=host.present, args=(child.stdin,))
        expiry = Thread(target=host.monitor_expiry)
        # An obsolete cold parse need not hold up Ctrl+C or own any pipes.
        renderer = Thread(target=host.render, daemon=True)
        reader.start()
        writer.start()
        expiry.start()
        renderer.start()
        try:
            yield host
        finally:
            host.clear()
            try:
                child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            reader.join()
            writer.join()
            expiry.join()
            renderer.join(timeout=1)


def main(stop=None):
    capture.status("Experimental Rewrite+ English preview. Page boundaries unverified.")
    device = frida.get_local_device()
    process = capture.select_target(device.enumerate_processes(scope="full"), rewrite)
    if process is None:
        raise capture.CaptureError("Start the supported Japanese Rewrite+ first.")
    path = capture.image_path(process, rewrite)
    capture.verify_image(path, rewrite)
    if not PRESENTER.is_file():
        raise capture.CaptureError("Build the native presenter first.")
    with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
        pair = Pair(path.with_name("Scene.pck"), path.with_name("SceneEN.pck"))
        with overlay(process.pid, pair, stop) as host:
            if not host.stop.is_set():
                capture.capture_session(frida, device, process, rewrite, live.source(), host, stop=host.stop)
        if host.failure:
            raise capture.CaptureError(host.failure)


def cli(stop=None):
    try:
        main(stop)
    except KeyboardInterrupt:
        pass
    except capture.CaptureError as error:
        raise SystemExit(f"Preview stopped: {error}") from None
    except (OSError, StudyError) as error:
        raise SystemExit(f"Check archive fingerprints, reader and presenter ({type(error).__name__}).") from None
    except Exception as error:
        raise SystemExit(f"Preview failed ({type(error).__name__}).") from None
    capture.status("Preview ended.")


if __name__ == "__main__":
    cli()
