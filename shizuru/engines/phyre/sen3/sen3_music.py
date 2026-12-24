"""Sen3 streaming candidates. File activity cannot establish audible playback or a stop."""

from dataclasses import dataclass
from itertools import count
from pathlib import Path
from time import monotonic

from shizuru.music import Observation

from .sen3 import GAME_ID, IMAGE_SHA256
from .sen3_music_lookup import DIGEST, MOVIES, _json, file_stamp, load_lookup, source_path


# #74 sampled at 250 ms. The BGM cursor normally advanced every second,
# with two seconds between forward advances across a backward loop. Allow
# one poll of uncertainty at each endpoint, but not the 6.75 s movie stall.
_POLL = 0.25
_FRESH = 2.0 + 2 * _POLL
_RELEASES = Path(__file__).with_name("sen3_releases.json")


def _read_releases():
    try:
        data = _json(_RELEASES.read_bytes())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}  # Optional presentation data cannot invalidate the observer.


def _release(entry, releases):
    # Use the reviewed #74 album positions, never a title match. The two
    # Super Arrange passages retain their diagnostic source keys. Only the
    # longer ed8468 comparison in #75 supports showing that release.
    album, _, position = entry.track.partition(":")
    if album == "sen3" and position.startswith(("1.", "2.")):
        slug = "sen3-upper"
    elif album == "sen3" and position.startswith(("3.", "4.")):
        slug = "sen3-lower"
    elif album in ("sen1", "sen2", "azure", "zero"):
        slug = album
    elif entry.track == "ed8468":
        slug = "sen-sav"
    else:
        return None, None, ()
    release = releases.get(slug)
    if isinstance(release, dict):
        label, digest = release.get("album"), release.get("sha256")
        if (isinstance(label, str) and label and label.isprintable()
                and isinstance(digest, str) and DIGEST.fullmatch(digest)):
            return label, slug, (digest,)
    return None, None, ()


@dataclass
class _Cursor:
    position: int
    expires_at: float | None = None
    streaming: bool = False


class Streams:
    """Keep only the previous complete sample and its per-cursor progress."""

    def __init__(self):
        self._previous = {}
        self._at = None

    def observe(self, cursors, now):
        """Return (source, expiry) or None. A partial scan supplies None."""
        previous, self._previous = self._previous, {}
        if self._at is None or not 0 < now - self._at < _FRESH:
            previous = {}
        self._at = now
        if not cursors:
            return None

        source = expiry = None
        current = {}
        for name, handle, position in cursors:
            key = name, handle
            if source is not None and name != source:
                return None  # Even a stationary competitor could be a fade or transition.
            if key in current or position is None or position < 0:
                return None
            source = name
            prior = previous.get(key)
            cursor = current[key] = _Cursor(position)
            if prior is None:
                continue  # Opening a file, even at a nonzero offset, proves nothing.
            fresh = prior.expires_at is not None and now < prior.expires_at
            if position > prior.position:
                # Two advances on this same cursor distinguish ongoing reads
                # from a lone preload. Never sum motion across movie handles.
                cursor.streaming = fresh
                cursor.expires_at = now + _FRESH
            elif fresh and (position == prior.position or prior.streaming):
                # A possible loop can retain a qualified candidate but never
                # extend it. A rewind before qualification breaks the streak.
                cursor.streaming = prior.streaming
                cursor.expires_at = prior.expires_at
            if cursor.streaming and (expiry is None or cursor.expires_at > expiry):
                expiry = cursor.expires_at
        self._previous = current
        return (source, expiry) if expiry is not None else None


def _identifier(image, lookup):
    paths = {source_path(image, source): source for source in lookup}
    data = image.parents[2] / "data"
    movies, bgm = data / "movie", data / "bgm"

    def identify(path):
        source = paths.get(path)
        if source is None:
            # Other movies may carry music. Withhold even a known active
            # BGM when an unsupported container or unknown BGM is open.
            suffix = path.suffix.lower()
            if (suffix == ".webm" or (suffix and movies in path.parents)
                    or (suffix == ".opus" and bgm in path.parents)):
                raise ValueError("Unsupported Sen3 music source")
            return None
        stamp = lookup[source].stamp
        if file_stamp(path) != stamp:
            raise ValueError("Sen3 source changed")
        return source, stamp[:2]

    return identify


def observe(context, cancel):
    if cancel.is_set():
        return
    if context.game != GAME_ID or context.build != IMAGE_SHA256:
        raise ValueError("Unsupported Sen3 build")

    from shizuru.music_windows import sampler
    with sampler(context.pid, context.image, context.started_ns) as reader:
        if cancel.is_set() or not reader.alive():
            return
        lookup = load_lookup(context.image)
        if not lookup:
            now = monotonic()
            reason = "missing, invalid or stale lookup, run the Sen3 OST preparation command"
            yield Observation(context.generation, 1, now, now, "unknown", "", reason)
            return
        identify = _identifier(context.image, lookup)
        releases = _read_releases() if context.cards else {}
        streams = Streams()
        for sequence in count(1):
            if cancel.is_set() or not reader.alive():
                return
            now = monotonic()
            rows = reader.scan(identify, cancel)
            if cancel.is_set() or not reader.alive():
                return
            if monotonic() - now >= _POLL:
                rows = None  # A scan spanning a whole sampling period is incoherent.
            candidate = streams.observe(rows, now)
            if candidate:
                source, expiry = candidate
                entry = lookup[source]
                evidence = "movie-read" if source in MOVIES else "bgm-read"
                album, cover, hashes = _release(entry, releases) if releases else (None, None, ())
                yield Observation(context.generation, sequence, now, expiry, "candidate",
                                  source, evidence, entry.track, entry.variant, entry.title,
                                  album, cover, hashes)
            else:
                reason = "incomplete or unsupported" if rows is None else "no unique advancing source"
                yield Observation(context.generation, sequence, now, now, "unknown", "", reason)
            if cancel.wait(_POLL):
                return
