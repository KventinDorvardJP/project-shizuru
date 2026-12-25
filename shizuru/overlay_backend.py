"""Private stdio transport for the opt-in overlay companion."""

import json
import math
import os
import sys
from contextlib import ExitStack, contextmanager, redirect_stdout
from functools import partial
from threading import Event, Lock, Thread
from time import monotonic, perf_counter_ns, time_ns

from .engines.phyre.sen3 import sen3
from .capture import run_capture, status
from .engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source
from .engines.phyre.sen3.sen3_active_voice import open_active_voice
from .engines.phyre.sen3.sen3_battle import open_battle
from .engines.phyre.sen3.sen3_quest import open_quest
from .engines.phyre.sen3.sen3_translation import open_official_english
from .engines.phyre.sen3.sen3_vm import VmPreview
from .translation import PageTranslations


@contextmanager
def _transport(logging, viewport, *, acknowledge):
    stop = Event()
    protocol = sys.stdout
    protocol_lock = Lock()

    def watch_parent():
        try:
            if viewport is None:
                # Without viewport updates, the companion just holds the pipe open.
                os.read(sys.stdin.fileno(), 1)
                return
            # On a capture failure the parent may still hold the pipe open.
            # Do not block interpreter shutdown on sys.stdin's buffered lock.
            with open(sys.stdin.fileno(), "rb", closefd=False) as reader:
                for line in iter(lambda: reader.readline(2048), b""):
                    try:
                        event = json.loads(line)
                        if isinstance(event, dict):
                            viewport(event)
                    except ValueError:
                        continue
        finally:
            stop.set()

    def emit(event, *, final=False):
        with protocol_lock:
            if stop.is_set() and not final:
                return
            try:
                protocol.write(json.dumps(event, allow_nan=False) + "\n")
                protocol.flush()
            except BrokenPipeError:
                stop.set()

    class DialogueOutput:
        def write(self, text):
            emit({"type": "terminal-dialogue", "message": text})
            return len(text)

        def flush(self):
            pass  # Each protocol record is flushed by emit.

    Thread(target=watch_parent, daemon=True).start()
    with redirect_stdout(DialogueOutput() if logging else sys.stderr):
        yield emit, stop
    if acknowledge and stop.is_set():
        # On Windows a Frida descendant can keep the redirected handles open
        # after this process has detached and exited normally.
        sys.stderr.flush()
        emit({"type": "overlay-capture-stopped"}, final=True)


def run_rewrite_overlay_backend(frida, *, logging=False, lookup=False, english=None, ost=False, ost_cards=False):
    from .engines.siglus.rewrite import rewrite
    from .engines.siglus.rewrite.diagnostics import positioning_source as rewrite_source
    from .engines.siglus.rewrite.overlay import RewriteOverlay

    source = rewrite_source(english=english is not None)
    overlay = RewriteOverlay(logging=logging, lookup=lookup)
    cards = ost and ost_cards
    with _transport(logging, overlay.viewport, acknowledge=True) as (emit, stop), ExitStack() as cleanup:
        subtitles = None
        if english is not None:
            from .engines.siglus.rewrite.subtitles import RewriteSubtitles
            subtitles = RewriteSubtitles(emit, english)
            cleanup.callback(subtitles.close)
        # A cold English lookup can starve the music reader between file checks.
        # Limit GIL contention in this backend without extending evidence leases.
        if cards and english is not None:
            interval = sys.getswitchinterval()
            if interval > 0.001:
                # CPython truncates to microseconds. Its getter can round down by one ULP.
                cleanup.callback(sys.setswitchinterval, math.nextafter(interval, math.inf))
                sys.setswitchinterval(0.001)
        session = partial(overlay.session, emit=emit, subtitles=subtitles)
        options = {"music_updates": partial(_music_updates, emit=emit)} if cards else {}
        run_capture(frida, rewrite, source=source, overlay=session, stop=stop, ost=ost, **options)


def _music_updates(session_id, *, emit):
    # The observer serializes renewals, source changes and locally generated
    # clears. The latter have no provider sequence, so number the output here.
    sequence = 0

    def publish(event):
        nonlocal sequence
        sequence += 1
        # Translate both monotonic timestamps with one offset. Time spent
        # sampling, dispatching or waiting for the pipe consumes validity.
        wall_ms = time_ns() / 1_000_000
        now = monotonic()
        state = event.state if event else "unknown"
        observed = event.observed_at if event else now
        expires = observed if state == "unknown" else event.expires_at
        record = {
            "type": "music", "session_id": session_id, "sequence": sequence, "state": state,
            "observed_ms": int(wall_ms + (observed - now) * 1000),
            "expires_ms": int(wall_ms + (expires - now) * 1000),
        }
        if state == "candidate":
            record.update(track=event.track or event.source, title=event.title, album=event.album,
                          cover=event.cover, hashes=list(event.hashes))
            if event.variant is not None:
                record["variant"] = event.variant
        emit(record)

    return publish


def run_overlay_backend(frida, *, logging=False, lookup=False, shadow=False, specimens=None, ocr=False,
                        hybrid_ocr=False, official_index=None, auto_subtitles=False, mouse_lookup=None,
                        ost=False, ost_cards=False):
    capture_options = {}
    collection = None
    viewport = None
    official = official_index is not None
    vm = lookup or official
    if specimens is not None or ocr or auto_subtitles or vm:
        from .engines.phyre.sen3.sen3_specimens import ViewportHistory
        viewport = ViewportHistory()
    if specimens is not None:
        from .engines.phyre.sen3.sen3_specimens import SpecimenWriter
        capture_options["specimen_factory"] = lambda *args: SpecimenWriter(
            specimens, *args, viewport=viewport, ocr=ocr, collection=collection)

    def parent_event(event):
        if event.get("type") == "subtitle-placement" and collection is not None:
            collection.observe(event)
        else:
            viewport.add(event)

    def emit_translation(event):
        if collection is not None:
            collection.observe(event)
        emit(event)

    def emit_occurrence(event):
        if event["type"] == "translation-page":
            event["type"] = "translation-" + event["provider"].removeprefix("cs3-")
            event["occurrence_id"] = event.pop("page_id")
        emit(event)

    @contextmanager
    def session(pid, image):
        def publish(event):
            # VM is a private atomic display, outside dialogue recording,
            # translation and terminal output (including --log).
            if event["type"] in ("vm", "vm-hook"):
                emit(event)
                return
            if collection is not None:
                collection.observe(event)
            if event["type"] in ("position-ocr", "subtitle-area", "mouse-lookup", "active-voice-hook",
                                  "notebook", "notebook-hook", "notebook-native", "notebook-ocr",
                                  "book", "book-hook", "book-native", "book-ocr",
                                  "profile", "profile-hook", "profile-native", "profile-ocr",
                                  "quest-hook", "quest-native",
                                  "battle-hook", "battle-native", "battle-ocr"):
                emit(event)
                return
            if event["type"] in readers:
                provider = providers.get(event["type"])
                occurrence = event["occurrence_id"]
                # The provider alone needs the raw Japanese record.
                identity = event.pop("identity", None)
                if provider is not None and event["state"] == "invalidated":
                    provider.retire(event["session_id"], occurrence)
                emit(event)
                if provider is not None and event["state"] == "pending":
                    provider.page(event["session_id"], occurrence, identity, None)
                return
            if event["type"] == "position-shadow":
                # Keep the occurrence and decision available in ordinary logs.
                # Native cells and lookup text stay in the direct diagnostic.
                summary = {key: value for key, value in event.items()
                           if key not in {"cells", "lookup_text", "lookup_indices"}}
                summary["cell_count"] = len(event.get("cells", ()))
                emit(summary)
                return
            # Supply dialogue to lookup independently of terminal logging.
            text = event["text"]
            projection = {key: event[key] for key in ("lookup_text", "lookup_indices") if key in event}
            event = {key: value for key, value in event.items() if key not in {"text", "lookup_text", "lookup_indices"}}
            summary = {key: value for key, value in event.items() if key != "cells"}
            summary["cell_count"] = len(event["cells"])
            event["received_ns"] = str(perf_counter_ns())
            if lookup and event["state"] == "sampled" and event.get("dismissal_bound") is True:
                event["lookup_text"] = text
                event.update(projection)
            if event["type"] == "position-native":
                emit(summary)
                return
            terminal = json.dumps(summary, ensure_ascii=False, allow_nan=False)
            if ost and ost_cards and sen3.is_music_menu_heading(text, event):
                event["music_menu_heading"] = True
            if logging:
                event["terminal_diagnostic"] = terminal
                if event["state"] == "unavailable":
                    event["text"] = text
            observe_translation = translations is not None and (
                event["type"] == "script-identity" or
                (event["type"] == "active-page" and event["state"] == "pending"))
            if translations is not None and event["type"] == "active-page" and event["state"] == "invalidated":
                translations.retire(event["session_id"], event["page_id"])
            emit(event)
            if observe_translation:
                translations.page(event["session_id"], event["page_id"], event.get("script_identity"),
                                  event.get("script_identity_status"))
            if not logging:
                status(terminal)

        diagnostic = ActivePageDiagnostics(emit=publish, shadow=shadow, **surfaces)
        if vm:
            diagnostic.vm = VmPreview(diagnostic, pid, viewport, image, lookup=lookup, english=official)
        if ocr or auto_subtitles:
            from .engines.phyre.sen3.sen3_ocr import OcrFallback
            diagnostic.ocr = OcrFallback(diagnostic, pid, viewport, lookup, specimens.controls if specimens else 0,
                                         hybrid=hybrid_ocr, dictionary_ocr=ocr, subtitle_placement=auto_subtitles)
        identity = {"session_id": diagnostic.session_id, "pid": pid}
        if collection is not None:
            collection.attach({**identity, "game": sen3.GAME_ID, "executable": sen3.IMAGE_NAME,
                               "executable_sha256": sen3.IMAGE_SHA256, "ocr": ocr, "hybrid_ocr": hybrid_ocr})
        if logging:
            identity.update(game=sen3.GAME_ID, executable=sen3.IMAGE_NAME, executable_sha256=sen3.IMAGE_SHA256)
        emit({"type": "session-start", **identity})
        if translations is not None:
            translations.attach(diagnostic.session_id, lambda: open_official_english(image, official_index))
            for surface, provider in providers.items():
                provider.attach(diagnostic.session_id, partial(readers[surface], image))
        try:
            if mouse_source_error is not None:
                emit({"type": "mouse-lookup", **identity, "state": "unavailable", "reason": mouse_source_error})
            yield diagnostic
        finally:
            if translations is not None:
                translations.retire(diagnostic.session_id)
                for provider in providers.values():
                    provider.retire(diagnostic.session_id)
            if collection is not None:
                collection.detach()
            emit({"type": "session-end", **identity})

    surfaces = dict(active_voice=official, notebook=lookup, battle=official, battle_lookup=lookup,
                    book=lookup, profile=lookup, quest=official, quest_lookup=lookup)
    flags = dict(shadow=shadow, specimens=specimens is not None, ocr=ocr or auto_subtitles, vm=vm, **surfaces)
    mouse_source_error = None
    try:
        source = positioning_source(**flags, mouse_lookup=mouse_lookup)
    except (OSError, UnicodeError) as error:
        if mouse_lookup is None:
            raise
        source = positioning_source(**flags)
        mouse_source_error = f"could not load the optional CS3 mouse adapter ({error})"

    with _transport(logging, parent_event if viewport else None,
                    acknowledge=lookup or official or specimens is not None) as (emit, stop):
        if specimens is not None:
            from .engines.phyre.sen3.sen3_collection import Collection
            collection = Collection(partial(emit, final=True), official_index=official_index,
                                    auto_subtitles=auto_subtitles)
        # Each surface has its own installation checks, latest request and lifetime.
        translations = None
        readers = {"active-voice": open_active_voice, "battle": open_battle, "quest": open_quest}
        providers = {}
        if official:
            translations = PageTranslations(emit_translation, output="official-en", provider="cs3-local")
            for surface in readers:
                providers[surface] = PageTranslations(emit_occurrence, output="official-en", provider=f"cs3-{surface}")
        if ost:
            capture_options["ost"] = True
            if ost_cards:
                capture_options["music_updates"] = partial(_music_updates, emit=emit)
        try:
            run_capture(frida, sen3, source=source, overlay=session, stop=stop, **capture_options)
        finally:
            if translations is not None:
                translations.close()
                for provider in providers.values():
                    provider.close()
            if collection is not None:
                collection.close()
