"""Offline Rewrite+ record correspondence for already paired scene names.

Only compare decoded structure. An authored group is confined to one source
line ending in an explicit advance wait. A preceding helper or the renderer
can change the displayed span independently of the authored group.
"""

from collections import Counter
from dataclasses import dataclass, field
from itertools import groupby

from shizuru.engines.siglus.rewrite.english_format import FLOW_OPS, Scene, Statement


@dataclass(frozen=True, slots=True)
class Relation:
    jp: tuple[int, ...]
    en: tuple[int, ...]
    kind: str
    method: str


@dataclass(frozen=True, slots=True)
class _WaitGroup:
    prefix: tuple = field(repr=False)
    literal_shapes: frozenset[bytes] = field(repr=False)
    wait_shape: bytes = field(repr=False)
    named: bool


@dataclass(frozen=True, slots=True)
class _Line:
    number: int
    signature: tuple = field(repr=False)
    pcs: tuple[int, ...]
    flow: bool
    group: _WaitGroup | None
    voice: tuple[int, ...]
    control_marker: bool


# Repeated text/presentation scaffolding is too weak to establish location.
_WEAK_EFFECTS = FLOW_OPS | {
    "CD_NAME", "CD_TEXT", "CD_COMMAND", "global.msg_block", "global.koe",
    "global.r", "global.pp", "global.nl", "global.nli", "global.ruby",
    "global.koe_wait_key",
}


def _signature(statements):
    return tuple((s.shape, s.speaker, s.voice_args, s.entry) for s in statements)


def _direct_literal(statement: Statement):
    if not statement.literal or len(statement.records) != 1:
        return False
    record, = statement.records
    return (
        record.line == statement.line
        and record.string_id is not None and record.string_id >= 0
        and record.string_offset is not None and record.string_offset >= 0
        and record.units is not None and record.units > 0
    )


def _wait_group(statements, first, flow):
    if flow or not statements[-1].wait or any(s.wait for s in statements[:-1]):
        return None
    prefix, body = statements[:first], statements[first:-1]
    if not body or not _direct_literal(body[-1]):
        return None
    if (
        any(s.speaker is None and not s.voice_args for s in prefix)
        or sum(s.speaker is not None for s in prefix) > 1
        or sum(bool(s.voice_args) for s in prefix) > 1
    ):
        return None
    literal_shapes = set()
    for i, statement in enumerate(body):
        if _direct_literal(statement):
            literal_shapes.add(statement.shape)
        elif not (
            statement.effects == ("global.pp",) and not statement.records
            and i > 0 and _direct_literal(body[i - 1]) and _direct_literal(body[i + 1])
        ):
            return None
    return _WaitGroup(_signature(prefix), frozenset(literal_shapes), statements[-1].shape,
                      any(s.speaker for s in prefix))


def _lines(scene):
    lines = []
    for number, run in groupby(scene.statements, key=lambda s: s.line):
        statements = tuple(run)
        text = [i for i, s in enumerate(statements) if s.records]
        pcs = tuple(r.pc for i in text for r in statements[i].records)
        effects = {effect for s in statements for effect in s.effects}
        flow = bool(effects & FLOW_OPS) or any(s.entry for s in statements)
        group = _wait_group(statements, text[0], flow) if text else None
        voices = [s.voice_args for s in statements if s.voice_args]
        voice = voices[0] if not flow and len(voices) == 1 else ()
        control_marker = not pcs and not flow and not voice and bool(effects - _WEAK_EFFECTS)
        lines.append(_Line(number, _signature(statements), pcs, flow, group, voice, control_marker))
    return lines


def _marker(line, unique_voices):
    if line.voice and line.voice[0] in unique_voices:
        return ("voice", line.voice)
    if line.control_marker:
        return ("control", line.signature)
    return None


def _anchors(a, b, unique_voices):
    left = [_marker(line, unique_voices) for line in a]
    right = [_marker(line, unique_voices) for line in b]
    left_counts, right_counts = Counter(left), Counter(right)
    positions = {
        key: j for j, key in enumerate(right)
        if key is not None and left_counts[key] == right_counts[key] == 1
    }
    return [(i, positions[key]) for i, key in enumerate(left) if key in positions]


def _order_conflicts(anchors):
    """Flag every inversion participant, including anchors in moved runs."""
    conflicts = set()
    highest = -1
    for i, j in anchors:
        if j < highest:
            conflicts.add(i)
        highest = max(highest, j)
    lowest = float("inf")
    for i, j in reversed(anchors):
        if j > lowest:
            conflicts.add(i)
        lowest = min(lowest, j)
    return conflicts


def _related(a, b, method):
    if len(a.pcs) == len(b.pcs) == 1:
        kind = "one-to-one"
    elif len(a.pcs) == 1:
        kind = "split"
    elif len(b.pcs) == 1:
        kind = "merge"
    else:
        kind = "many-to-many"
    return Relation(a.pcs, b.pcs, kind, method)


def _same_group(a, b):
    return a.group is not None and a.group == b.group


def _regrouped(a, b):
    return (
        _same_group(a, b) and len(a.pcs) != len(b.pcs)
        and len(a.group.literal_shapes) == 1
    )


def _record_or_group(a, b, record_method, group_method):
    method = record_method if len(a.pcs) == len(b.pcs) == 1 else group_method
    return _related(a, b, method)


def _ordered_anchor(a, b, unique_voices):
    if not a.voice or a.voice[0] not in unique_voices or not _same_group(a, b):
        return None
    if not (a.signature == b.signature or _regrouped(a, b)):
        return None
    return _record_or_group(a, b, "ordered-voice", "voice-wait-group")


def _set_reason(a, result, method, kind="ambiguous"):
    for i, line in a:
        if line.group is not None:
            result[i] = Relation(line.pcs, (), kind, method)


def _interval(a, b, start, end, result, method):
    """Process a flow-free gap between adjacent, stationary structural anchors."""
    i, j = start
    i_end, j_end = end
    left, right = a[i + 1:i_end], b[j + 1:j_end]
    if not any(line.pcs for line in left):
        return
    if not any(line.pcs for line in right) and (
        [line.signature for line in left if not line.pcs] == [line.signature for line in right]
    ):
        _set_reason(enumerate(left, i + 1), result, "empty-english-interval", "unmatched")
        return
    same_lines = (
        len(left) == len(right)
        and a[i_end].number - a[i].number == b[j_end].number - b[j].number
        and all(x.number - a[i].number == y.number - b[j].number for x, y in zip(left, right))
    )
    if not same_lines:
        _set_reason(enumerate(left, i + 1), result, "changed-interval")
        return

    changes = [
        k for k, (x, y) in enumerate(zip(left, right))
        if x.signature != y.signature
    ]
    if not changes:
        for k, (x, y) in enumerate(zip(left, right), i + 1):
            if _same_group(x, y):
                result[k] = _record_or_group(x, y, method, "matched-wait-group")
        return

    _set_reason(enumerate(left, i + 1), result, "changed-interval")
    # Without a voice the two anchors and a matching name must isolate
    # exactly one authored text group. Anonymous runs stay unresolved.
    if len(changes) == 1 and sum(bool(line.pcs) for line in left) == 1:
        k, = changes
        x, y = left[k], right[k]
        if _regrouped(x, y) and x.group.named:
            result[i + 1 + k] = _related(x, y, "bounded-wait-group")


def _gap(a, b, start, end, result):
    i, j = start
    i_end, j_end = end
    left, right = a[i + 1:i_end], b[j + 1:j_end]
    if any(line.flow for line in (*left, *right)):
        _set_reason(enumerate(left, i + 1), result, "flow-boundary")
        return
    # Identical non-display commands can repeat scene-wide but be unique
    # between two established anchors. Refine the gap with those commands.
    anchors = [(i + 1 + x, j + 1 + y) for x, y in _anchors(left, right, ())]
    conflicts = _order_conflicts(anchors)
    cuts = [start, *anchors, end]
    method = "local-control-interval" if anchors else "ordered-interval"
    for first, last in zip(cuts, cuts[1:]):
        if first[0] not in conflicts and last[0] not in conflicts:
            _interval(a, b, first, last, result, method)
        else:
            _set_reason(enumerate(a[first[0] + 1:last[0]], first[0] + 1), result, "anchor-order-conflict")


def align(left: Scene, right: Scene) -> tuple[Relation, ...]:
    """Partition the Japanese text instructions without reusing English PCs."""
    a, b = _lines(left), _lines(right)
    result = {
        i: (Relation(line.pcs, (), "ambiguous", "unanchored") if line.group
            else Relation(line.pcs, (), "unsupported", "unsupported-authored-line"))
        for i, line in enumerate(a) if line.pcs
    }
    if (
        left.code and left.code == right.code and left.flow == right.flow
        and [(s.signature, s.number, s.pcs) for s in a] == [(s.signature, s.number, s.pcs) for s in b]
    ):
        for i, (x, y) in enumerate(zip(a, b)):
            if _same_group(x, y):
                result[i] = _record_or_group(x, y, "exact-program", "exact-wait-group")
        return tuple(result.values())

    unique_voices = {
        voice for voice, count in left.voices.items() if count == right.voices[voice] == 1
    }
    anchors = _anchors(a, b, unique_voices)
    conflicts = _order_conflicts(anchors)
    boundaries = set()
    for i, j in anchors:
        x, y = a[i], b[j]
        if i in conflicts:
            _set_reason(((i, x),), result, "anchor-order-conflict")
            continue
        if x.control_marker and y.control_marker:
            boundaries.add(i)
            continue
        linked = _ordered_anchor(x, y, unique_voices)
        if linked:
            result[i] = linked
            boundaries.add(i)

    for first, last in zip(anchors, anchors[1:]):
        i, j = first
        i_end, _ = last
        if i in boundaries and i_end in boundaries:
            _gap(a, b, first, last, result)
        elif i in conflicts or i_end in conflicts:
            _set_reason(enumerate(a[i + 1:i_end], i + 1), result, "anchor-order-conflict")
    return tuple(result.values())
