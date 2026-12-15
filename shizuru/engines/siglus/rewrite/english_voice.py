"""Offline evaluation candidates between two established Rewrite+ strict results."""

from bisect import bisect_left
from collections import Counter
from itertools import accumulate

from . import english
from .english_format import Record, Scene


def _voices(scene):
    stream, texts = [], Counter()
    for i, statement in enumerate(scene.statements):
        if statement.effects.count("global.koe") != int(bool(statement.voice_args)):
            return [], {}  # An unparsed call could hide a repeat or a reorder.
        if statement.voice_args:
            stream.append((i + 2, statement.voice_args))  # Expected literal after the name.
        if statement.records:
            texts[statement.line] += len(statement.records)
    return stream, texts


def _direct(scene, i, texts):
    statements = scene.statements
    if i < 3 or i + 1 >= len(statements):
        return None
    prior, voice, name, body, wait = statements[i - 3:i + 2]
    if (not prior.wait or prior.line >= body.line or len(voice.voice_args) != 2 or not name.speaker
            or not (voice.line == name.line == body.line == wait.line) or texts[body.line] != 1
            or (i + 2 < len(statements) and statements[i + 2].line == body.line)):
        return None
    page = english._page_context(scene, i)
    if page and page.preceding_call is None:
        return page
    return None


def _interval(scene, first, last):
    # Include both strict literals and the later wait. Keep line grouping while
    # ignoring the differing number of blank/comment lines in the two scripts.
    span = scene.statements[first:last + 2]
    if len(span) != last - first + 2 or not span[-1].wait or not english._unbroken(span):
        return None
    return tuple((s.shape, s.speaker, s.voice_args, len(s.records), s.literal, s.wait,
                  i > 0 and s.line == span[i - 1].line) for i, s in enumerate(span))


def additions(left: Scene, right: Scene, matches: dict[int, int], strict: dict[int, int]) -> dict[int, Record]:
    """Propose unclaimed JP PC → EN record links for one already paired scene.

    matches uses statement indices. strict contains actual #52 JP → EN PCs.
    The generator additionally requires both #52 outcomes to be structural misses.
    """
    if len(strict) < 2:
        return {}
    jp, jp_texts = _voices(left)
    en, en_texts = _voices(right)
    if not jp or [args for _, args in jp] != [args for _, args in en]:
        return {}

    anchors = sorted((left.by_pc[pc], right.by_pc[target]) for pc, target in strict.items())
    targets = [j for _, j in anchors]
    # An earlier or later strict link must not cross into the selected interval.
    prior_max = list(accumulate(targets, max))
    next_min = list(accumulate(reversed(targets), min))[::-1]
    claimed = set(matches.values())
    intervals, result = {}, {}
    for (i, args), (j, _) in zip(jp, en, strict=True):
        if i in matches or j in claimed or left.voices[args[0]] != 1 or right.voices[args[0]] != 1:
            continue
        k = bisect_left(anchors, (i,))
        if not 0 < k < len(anchors):
            continue
        (a, x), (b, y) = anchors[k - 1:k + 1]
        if not (a < i < b and prior_max[k - 1] == x < j < y == next_min[k]
                and i - a == j - x and b - i == y - j):
            continue
        if k not in intervals:
            signature = _interval(left, a, b)
            intervals[k] = signature is not None and signature == _interval(right, x, y)
        if not intervals[k]:
            continue
        page = _direct(left, i, jp_texts)
        if page and page == _direct(right, j, en_texts):
            result[left.statements[i].records[0].pc] = right.statements[j].records[0]
    return result
