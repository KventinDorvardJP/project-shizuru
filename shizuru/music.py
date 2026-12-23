"""Optional game-supplied streaming evidence, independent of the capture queue."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from typing import Literal
from uuid import uuid4


@dataclass(frozen=True)
class MusicContext:
    """A verified attachment. A process created after started_ns cannot be its target."""

    game: str
    build: str
    pid: int
    image: Path
    generation: str
    started_ns: int  # Unix time immediately before verifying the executable


@dataclass(frozen=True)
class Observation:
    """One provider decision. Times are monotonic seconds, IDs are game-scoped.

    An adapter's observe_music(context, cancel) yields ordered decisions, including
    unknown on conflict. Only positive stop evidence may establish stopped.
    """

    generation: str
    sequence: int
    observed_at: float
    expires_at: float
    state: Literal["candidate", "unknown", "stopped"]
    source: str
    evidence: str
    track: str | None = None
    variant: str | None = None
    title: str | None = None


class _Announcements:
    def __init__(self, generation, report):
        self.generation = generation
        self.report = report
        self.sequence = -1
        self.observed_at = float("-inf")
        self.current = None  # No decision yet. The first observed unknown is visible.
        self.expires_at = None

    def clear(self, reason):
        if self.current != "unknown":
            self.current = "unknown"
            self.expires_at = None
            self.report(f"unknown ({reason}).")

    def expire(self, now):
        if self.expires_at is not None and now >= self.expires_at:
            self.clear("expired")

    def observe(self, event, now):
        self.expire(now)
        if (event.generation != self.generation or type(event.sequence) is not int or event.sequence <= self.sequence
                or not isfinite(event.observed_at) or not self.observed_at <= event.observed_at <= now):
            return
        self.sequence, self.observed_at = event.sequence, event.observed_at
        if event.state == "unknown":
            self.clear(event.evidence or "no evidence")
            return
        if not isfinite(event.expires_at) or event.expires_at <= now:
            return
        if event.state == "candidate" and event.source and event.evidence:
            identity = (event.source, event.track, event.variant)
            message = f"streaming candidate [{event.evidence}] {event.source}"
            if event.track and event.track != event.source:
                message += f" ({event.track})"
            if event.variant and event.variant != event.source:
                message += f" [{event.variant}]"
            if event.title:
                message += f" — {event.title}"
        elif event.state == "stopped" and event.evidence == "stop":
            identity, message = "stopped", "stopped."
        else:
            self.clear("unconfirmed")
            return
        self.expires_at = event.expires_at
        if self.current != identity:
            self.current = identity
            self.report(message)


class MusicObserver:
    """At most one reader and one expiry watchdog per capture host. No pending queue."""

    def __init__(self, adapter, status):
        self.adapter = adapter
        self.status = status
        self.cancel = Event()
        self.threads = ()

    def _report(self, message):
        try:
            self.status(f"{self.adapter.GAME_ID}: OST {message}")
        except (OSError, ValueError):
            pass  # A closed terminal must not affect dialogue or teardown.

    def start(self, pid, image, started_ns, detached, stop):
        try:
            self._start(pid, image, started_ns, detached, stop)
        except Exception as error:
            self.cancel.set()
            self._report(f"unavailable ({type(error).__name__}).")

    def _start(self, pid, image, started_ns, detached, stop):
        # A blocked native read cannot be interrupted safely. Never accumulate
        # readers across restarts, even if the OS has already recycled the PID.
        if any(thread.is_alive() for thread in self.threads):
            self._report("unavailable (previous observer still closing).")
            return
        self.cancel = cancel = Event()

        def active():
            return not (cancel.is_set() or detached.is_set() or (stop is not None and stop.is_set()))

        if not active():
            return
        context = MusicContext(self.adapter.GAME_ID, self.adapter.IMAGE_SHA256, pid, image, uuid4().hex, started_ns)
        display = _Announcements(context.generation, self._report)
        lock = Lock()

        def read():
            try:
                if not active():
                    return
                events = iter(self.adapter.observe_music(context, cancel))
                try:
                    for event in events:
                        with lock:
                            if not active():
                                break
                            display.observe(event, monotonic())
                finally:
                    close = getattr(events, "close", None)
                    if close is not None:
                        close()
            except Exception as error:
                if active():
                    self._report(f"unavailable ({type(error).__name__}).")
            finally:
                cancel.set()

        def watch():
            try:
                while active():
                    with lock:
                        display.expire(monotonic())
                    # Also revisit parent shutdown and Frida detachment if a
                    # native read or the dialogue consumer stops responding.
                    cancel.wait(0.1)
            finally:
                cancel.set()
                with lock:
                    if display.current is not None:
                        display.clear("observer ended")

        self.threads = (Thread(target=watch, daemon=True, name="music-expiry"),
                        Thread(target=read, daemon=True, name="music-reader"))
        for thread in self.threads:
            thread.start()

    def close(self):
        self.cancel.set()
        deadline = monotonic() + 0.25
        for thread in self.threads:
            if thread.ident is not None:
                thread.join(max(0, deadline - monotonic()))
