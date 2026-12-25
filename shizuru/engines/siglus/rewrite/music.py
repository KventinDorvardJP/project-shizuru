"""Japanese Rewrite+ BGM. Native progress identifies a source. Files can veto it."""

import re
from collections import Counter
from itertools import count
from math import isfinite
from time import monotonic

from shizuru.music import Observation

from .rewrite import GAME_ID, IMAGE_SHA256, MUSIC_SCRIPT


# #78 paired the ring and media positions every 250 ms. Never bridge a
# missed interval or qualify a pair of reads spanning a whole poll.
_POLL = 0.250
_LEASE = 2 * _POLL
_FRAME = 4  # stereo, 16 bits per channel
_RATE = 44100


def _registrations(table, frames):
    """Resolve by bound row. The numeric suffix is not a table index."""
    if not isinstance(table, list) or not 1 <= len(table) <= 100:
        return {}
    rows = []
    for row in table:
        if not isinstance(row, list) or len(row) != 5:
            return {}
        cue, stem, start, end, repeat = row
        if not all(isinstance(name, str) and name.isascii() for name in (cue, stem)):
            return {}
        rows.append((cue.upper(), stem.upper(), start, end, repeat))
    names = Counter(row[0] for row in rows)
    files = Counter(row[1] for row in rows)
    supported = {}
    for index, (cue, stem, start, end, repeat) in enumerate(rows):
        length = frames.get(stem)
        if (cue == stem and re.fullmatch(r"BGM[0-9]{3}", stem)
                and names[cue] == files[stem] == 1
                and all(type(n) is int for n in (start, end, repeat, length))
                and start == 0 and end == -1 and 0 <= repeat < length):
            supported[index] = (stem, _FRAME * length, _FRAME * repeat)
    return supported


def _selected(state, registrations, opened):
    i, row, slots = state["id"], state["cue"], state["slots"]
    if (type(i) is not int or i not in (0, 1) or len(slots) != 2
            or type(row) is not int or row not in registrations or state["named"] is not True
            or state["movie"][1] != "" or state["pause"] != 0 or state["delay"] != 0
            or type(state["volume"]) is not int or not 0 < state["volume"] <= 255):
        return None
    source, end, repeat = registrations[row]
    if opened not in ((), (source,)):
        return None  # Includes incomplete scans, movies and even parked competitors.
    slot, other = slots[i], slots[1 - i]
    if (other["sound"] is not None or other["started"] != 0 or other["ready"] != 0
            or other["fadeOut"] != 0 or other["fadeIn"] != 0):
        return None
    if (slot["type"] != 0 or slot["row"] != row or slot["sound"] is not True
            or slot["started"] != 1 or slot["ready"] != 0 or slot["keep"] != 0
            or slot["fadeIn"] != 0 or slot["fadeOut"] != 0
            or slot["loop"] not in (0, 1) or slot["loop"] != state["loop"]
            or len(slot["gains"]) != 8 or not all(type(g) is int and 0 < g <= 255 for g in slot["gains"])
            or slot["fmt"] != [2, 16, _RATE, end]
            or slot["start"] != 0 or slot["end"] != end or slot["repeat"] != repeat):
        return None
    size, position, cursor = slot["size"], slot["pos"], slot["cursor"]
    if (not all(type(n) is int and n % _FRAME == 0 for n in (size, position, cursor))
            or not 0 <= position <= end or not 0 <= cursor < size):
        return None
    return source, slot


class BgmTracker:
    """At most one prior coherent reading, local to this attachment and cue table."""

    def __init__(self, table, frames):
        self._registrations = _registrations(table, frames)
        self._previous = None

    def observe(self, state, opened, at, elapsed=0.0):
        prior, self._previous = self._previous, None
        if state is None or not isfinite(at) or not 0 <= elapsed < _POLL:
            return None
        try:
            selected = _selected(state, self._registrations, opened)
        except (IndexError, KeyError, TypeError):
            return None  # Incomplete native snapshot.
        if selected is None:
            return None
        source, slot = selected
        key = state["id"], slot["row"], slot["loop"], slot["size"], state.get("instance")
        self._previous = (key, at, slot["pos"], slot["cursor"])
        if prior is None or key != prior[0] or not 0 < at - prior[1] < _LEASE:
            return None

        # Both counters derive from the play cursor. A ring wrap is independent
        # of the source loop, which may restart well past the beginning.
        step = slot["pos"] - prior[2]
        if step < 0 and slot["loop"] and slot["pos"] >= slot["repeat"]:
            step += slot["end"] - slot["repeat"]
        ring_step = (slot["cursor"] - prior[3]) % slot["size"]
        if step == ring_step and 0 < step <= _LEASE * _FRAME * _RATE:
            return source
        return None

    def observation(self, generation, sequence, state, opened, at, elapsed, titles, releases=None):
        source = self.observe(state, opened, at, elapsed)
        if source is None:
            return Observation(generation, sequence, at, at, "unknown", "", "no unique advancing BGM")
        # #80 established the same title for a separate edit without its own
        # menu panel. Retain the source ID for both card identity and artwork.
        title = titles.get("BGM055" if source == "BGM051" else source)
        art = releases.get(source, {}) if source in titles and releases else {}
        return Observation(generation, sequence, at, at + _LEASE, "candidate",
                           f"{GAME_ID}:{source}", "native-position", title=title, **art)


def _poll(context, cancel, sources, native):
    from .music_files import load_releases
    releases = load_releases() if context.cards and sources.titles else {}
    tracker = BgmTracker([], sources.frames)
    for sequence in count(1):
        if cancel.is_set() or not sources.alive():
            return
        at = monotonic()
        sample = native.poll()
        if cancel.is_set() or not sources.alive():
            return
        state = sample.get("state") if sample else None
        if sample and "table" in sample:
            tracker = BgmTracker(sample["table"], sources.frames)
        opened = sources.scan(cancel) if state is not None else None
        if cancel.is_set() or not sources.alive():
            return
        yield tracker.observation(context.generation, sequence, state, opened,
                                  at, monotonic() - at, sources.titles, releases)
        if cancel.wait(max(0, _POLL - (monotonic() - at))):
            return


def observe(context, cancel):
    if cancel.is_set():
        return
    if context.game != GAME_ID or context.build != IMAGE_SHA256 or context.create_script is None:
        raise ValueError("Requires a verified Rewrite+ session")

    from .music_files import LookupUnavailable, open_sources
    try:
        with open_sources(context, cancel) as sources:
            if cancel.is_set() or not sources.alive():
                return
            script = context.create_script(MUSIC_SCRIPT.read_text(encoding="utf-8"),
                                           name="rewrite-music", runtime="qjs")
            try:
                if cancel.is_set():
                    return
                script.load()
                native = script.exports_sync
                if cancel.is_set() or not sources.alive():
                    return
                native.verify(context.pid)
                yield from _poll(context, cancel, sources, native)
            finally:
                script.unload()
    except LookupUnavailable:
        if cancel.is_set():
            return
        now = monotonic()
        yield Observation(context.generation, 1, now, now, "unknown", "",
                          "missing, invalid or stale lookup, run the Rewrite+ OST preparation command")
