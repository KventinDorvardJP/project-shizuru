"""Optional game-supplied streaming evidence, independent of the capture queue."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from typing import Callable, Literal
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
    cards: bool = False
    create_script: Callable | None = None  # Bound to this verified session for native observers.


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
    album: str | None = None
    cover: str | None = None
    hashes: tuple[str, ...] = ()


class _Announcements:
    def __init__(self, generation, report, publish=None):
        self.generation = generation
        self.report = report
        self.publish = publish
        self.sequence = -1
        self.observed_at = float("-inf")
        self.current = None  # No decision yet. The first observed unknown is visible.
        self.expires_at = None

    def _update(self, event):
        if self.publish is not None:
            try:
                self.publish(event)
            except Exception as error:
                self.publish = None
                self.report(f"cards unavailable ({type(error).__name__}).")

    def clear(self, reason, event=None):
        if self.current != "unknown":
            self.current = "unknown"
            self.expires_at = None
            self._update(event)  # None for expiry, invalidation or teardown.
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
            self.clear(event.evidence or "no evidence", event)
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
        if self.current != identity or self.expires_at != event.expires_at:
            self._update(event)
        self.expires_at = event.expires_at
        if self.current != identity:
            self.current = identity
            self.report(message)


class MusicObserver:
    """At most one reader and one expiry watchdog per capture host. No pending queue."""

    def __init__(self, adapter, status, *, updates=None):
        self.adapter = adapter
        self.status = status
        self.updates = updates
        self.cancel = Event()
        self.threads = ()

    def _report(self, message):
        try:
            self.status(f"{self.adapter.GAME_ID}: OST {message}")
        except (OSError, ValueError):
            pass  # A closed terminal must not affect dialogue or teardown.

    def start(self, pid, image, started_ns, detached, stop, *, session_id=None, create_script=None):
        try:
            self._start(pid, image, started_ns, detached, stop, session_id, create_script)
        except Exception as error:
            self.cancel.set()
            self._report(f"unavailable ({type(error).__name__}).")

    def _start(self, pid, image, started_ns, detached, stop, session_id, create_script):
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
        # Capture this attachment's immutable destination, even if a blocked
        # reader outlives the overlay session or the PID is recycled.
        publish = self.updates(session_id) if self.updates is not None and session_id else None
        context = MusicContext(self.adapter.GAME_ID, self.adapter.IMAGE_SHA256, pid, image,
                               uuid4().hex, started_ns, cards=publish is not None, create_script=create_script)
        display = _Announcements(context.generation, self._report, publish)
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
