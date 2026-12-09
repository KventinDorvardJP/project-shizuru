"""Independent command correspondence shared with the #16 and #17 studies."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property
import struct

from .sen3_localization_pages import PREFIX, read_pages, voice_sequence

@dataclass
class Function:
    blocks: list
    graph: list
    talks: dict

    @cached_property
    def voice_counts(self):
        counts = defaultdict(Counter)
        for (block, _), (_, raw) in self.talks.items():
            prefix = raw[:PREFIX[raw[0]]]
            counts[block, prefix][voice_sequence(raw)] += 1
        return counts


class Alignment:
    def __init__(self, jp, en):
        self.jp, self.en = jp, en
        self.same_graph = jp.graph == en.graph
        self.whole = self.same_graph and jp.blocks == en.blocks
        self.verified = {i for i, (a, b) in enumerate(zip(jp.blocks, en.blocks)) if a == b}

    def counterpart(self, key):
        if not self.same_graph:
            return None, "control-flow-differs"
        block, _ = key
        if block not in self.verified:
            return None, "target-block-differs"
        _, raw = self.jp.talks[key]
        target = self.en.talks[key]
        voice, other = voice_sequence(raw), voice_sequence(target[1])
        if voice is not None and other is not None and voice != other:
            return None, "voice-sequence-conflict"
        group = block, raw[:PREFIX[raw[0]]]
        counts = self.jp.voice_counts[group]
        if counts.total() > 1:
            en_counts = self.en.voice_counts[group]
            if (not voice or not all(voice) or voice != other or None in counts or None in en_counts
                    or counts[voice] != 1 or en_counts[voice] != 1):
                return None, "indistinguishable-command"
        return target, "whole-function" if self.whole else "verified-block"


NON_ANCHOR_OPS = frozenset((*PREFIX, 0x01, 0x03, 0x26))
SELECTOR_IF = (bytes.fromhex("05 20 14 00 00 00 00 00 02 01 00 00 00 00"), (10,))


def without_targets(token):
    if token is None:
        return None
    data, offsets = token
    if not offsets:
        return token
    masked = bytearray(data)
    for pos in offsets:
        masked[pos:pos + 4] = bytes(4)
    return bytes(masked), offsets


def without_menu_label(token):
    # ED83 MenuCmd(29) and OP_75, subcommand 01: BB + string + 32-bit value.
    # Preserve the operation, menu selector, string terminator and trailing value.
    data, offsets = token
    if not offsets and data[:2] in (b"\x29\x01", b"\x75\x01") and len(data) >= 8:
        end = data.find(0, 3)
        if end == len(data) - 5:
            return (data[:3] + data[end:], offsets)
    return token


def successors(node):
    token, fallthrough = node
    targets = () if token is None else tuple(struct.unpack_from("<I", token[0], i)[0] for i in token[1])
    return targets + (fallthrough,)


def shared_blocks(jp, en):
    """Follow comparable labeled edges from entry, preserving one-to-one block identity."""
    pending, seen = [(0, 0)], set()
    left, right = defaultdict(set), defaultdict(set)
    while pending:
        a, b = pending.pop()
        if (a, b) in seen:
            continue
        seen.add((a, b))
        left[a].add(b)
        right[b].add(a)
        jnode, enode = jp.graph[a], en.graph[b]
        if without_targets(jnode[0]) != without_targets(enode[0]):
            continue
        pending.extend((x, y) for x, y in zip(successors(jnode), successors(enode))
                       if x is not None and y is not None)
    # Reject graphs with a shared path that leads to conflicting block identities.
    if any(len(v) != 1 for v in (*left.values(), *right.values())):
        return {}
    signatures = [Counter(tuple(map(without_targets, block)) for block in f.blocks) for f in (jp, en)]
    result = {}
    for a, b in seen:
        x, y = (tuple(map(without_targets, f.blocks[i])) for f, i in ((jp, a), (en, b)))
        if x == y and signatures[0][x] == signatures[1][y] == 1:
            result[a] = b
    return result


def selector(token):
    data, offsets = token
    return not offsets and len(data) == 11 and data[:2] == b"\x23\x05"


def project_selectors(fn):
    """Collapse the observed EN selector diamond in the comparison graph only."""
    collapsed = 0
    i = 0
    while i + 3 < len(fn.blocks):
        head, arm, other, join = range(i, i + 4)
        body, alternate = fn.blocks[arm], fn.blocks[other]
        control = fn.graph[head][0]
        if (without_targets(control) != SELECTOR_IF or successors(fn.graph[head]) != (other, arm)
                or len(body) != 2 or len(alternate) != 1 or not selector(body[0]) or not selector(alternate[0])
                or body[0][0][4:] != alternate[0][0][4:] or body[1][0][0] != 0x03
                or successors(fn.graph[arm]) != (join, None) or successors(fn.graph[other]) != (join,)):
            i += 1
            continue
        incoming = {n: set() for n in (arm, other, join)}
        for src, node in enumerate(fn.graph):
            for target in successors(node):
                if target in incoming:
                    incoming[target].add(src)
        if incoming != {arm: {head}, other: {head}, join: {arm, other}}:
            i += 1
            continue

        # The shortened token cannot occur in a real decoded instruction.
        prefix = fn.blocks[head][:-1] + [(b"\x23\x05" + body[0][0][4:], ())]
        blocks = fn.blocks[:head] + [prefix + fn.blocks[join]] + fn.blocks[join + 1:]
        graph = fn.graph[:head] + fn.graph[join:]

        def remap(target):
            return target - 3 if target is not None and target > join else target

        def retarget(token):
            if token is None or not token[1]:
                return token
            raw, offsets = token
            data = bytearray(raw)
            for offset in offsets:
                struct.pack_into("<I", data, offset, remap(struct.unpack_from("<I", raw, offset)[0]))
            return bytes(data), offsets

        talks = {(head if block == join else remap(block), slot + len(prefix) if block == join else slot): value
                 for (block, slot), value in fn.talks.items()}
        fn = Function([list(map(retarget, block)) for block in blocks],
                      [(retarget(t), remap(f)) for t, f in graph], talks)
        collapsed += 1
        # A second diamond may start in the same merged block.
    return fn, collapsed


def project_jp_selectors(jp, projected):
    if jp.graph != projected.graph:
        return None
    blocks = [block.copy() for block in jp.blocks]
    for jblock, eblock in zip(blocks, projected.blocks):
        for i, (data, _) in enumerate(eblock):
            if len(data) != 9 or data[:2] != b"\x23\x05":
                continue
            if (i >= len(jblock) or not selector(jblock[i]) or jblock[i][0][4:] != data[2:]):
                return None
            jblock[i] = eblock[i]
    # This deliberately requires that all other instructions and edges agree.
    return Function(blocks, jp.graph, jp.talks) if blocks == projected.blocks else None


def informative(token):
    # Return, jump and WaitForMsg alone merely delimit otherwise identical talks.
    return token[0][0] not in NON_ANCHOR_OPS


def context_keys(block, slots, *, edited):
    """Index short exact windows, requiring nearby non-dialogue bytecode."""
    keys = defaultdict(list)
    for i in slots:
        for radius in (1, 2, 3):
            before = tuple(block[max(0, i - radius):i])
            after = tuple(block[i + 1:i + 1 + radius])
            left = any(t[0][0] not in PREFIX for t in before)
            right = any(t[0][0] not in PREFIX for t in after)
            if any(map(informative, before + after)) and (not edited or (left and right)):
                keys[radius, before, block[i], after].append(i)
    return keys


def unique_pairs(left, right):
    return {(ls[0], right[key][0]) for key, ls in left.items()
            if len(ls) == 1 and len(right.get(key, ())) == 1}


def noncrossing(pairs):
    ordered = sorted(pairs)
    return all(a < b and x < y for (a, x), (b, y) in zip(ordered, ordered[1:]))


class Comparison:
    def __init__(self, jp, en):
        self.baseline = Alignment(jp, en)
        self.proposals = {}
        self.evidence = Counter()
        if not jp.talks:
            return
        blocks = ({i: i for i in range(len(jp.blocks))} if self.baseline.same_graph else shared_blocks(jp, en))
        by_block = []
        for fn in (jp, en):
            groups = defaultdict(dict)
            for (block, slot), (_, raw) in fn.talks.items():
                groups[block][slot] = raw
            by_block.append(groups)
        for a, b in blocks.items():
            if a in by_block[0] and b in by_block[1]:
                self.compare_block(a, b, by_block[0][a], by_block[1][b])
        if not self.baseline.same_graph:
            self.compare_selectors(jp, en)

    def compare_selectors(self, jp, en):
        projected, collapsed = project_selectors(en)
        if not collapsed:
            return
        self.evidence["functions_with_selector_diamonds"] += 1
        self.evidence["selector_diamonds"] += collapsed
        left = project_jp_selectors(jp, projected)
        if left is None:
            return
        self.evidence["fully_verified_selector_projections"] += 1
        aligned = Comparison(left, projected)
        for key, (_, raw) in jp.talks.items():
            target, _ = aligned.counterpart(key)
            voice = voice_sequence(raw)
            if target is not None and voice is not None and voice == voice_sequence(target[1]):
                prior = self.proposals.get(key)
                if prior is None or prior[0] == target:
                    self.proposals[key] = target, "projected-selector-graph"
                else:
                    del self.proposals[key]
                    self.evidence["projection_disagrees_with_shared_branch"] += 1

    def compare_block(self, a, b, jp, en):
        baseline = self.baseline
        jblock, eblock = baseline.jp.blocks[a], baseline.en.blocks[b]
        edited = baseline.same_graph and a not in baseline.verified
        menu_normalized = False
        if edited:
            normalized = [list(map(without_menu_label, block)) for block in (jblock, eblock)]
            if normalized[0] == normalized[1]:
                menu_normalized = True
                jblock, eblock = normalized
        jcontext, econtext = (context_keys(block, raw, edited=edited)
                              for block, raw in ((jblock, jp), (eblock, en)))
        contexts = unique_pairs(jcontext, econtext)
        header_counts = Counter(jblock[i] for i in jp)
        groups = []
        for records in (jp, en):
            anchors = defaultdict(list)
            for slot, raw in records.items():
                voice = voice_sequence(raw)
                if voice and all(voice):
                    anchors[raw[:PREFIX[raw[0]]], voice].append(slot)
            groups.append(anchors)
        voices = unique_pairs(*groups)
        # This measures the structural predictor without using voice to select or veto a pair.
        voice_targets = dict(voices)
        if noncrossing(contexts):
            for i, j in contexts:
                if i in voice_targets and header_counts[jblock[i]] > 1:
                    self.evidence["heldout_voice_agrees" if voice_targets[i] == j else "heldout_voice_disagrees"] += 1
        menu_slots = {(i, i) for i in jp if header_counts[jblock[i]] == 1} if menu_normalized else set()
        evidence = contexts | voices | menu_slots
        if not noncrossing(evidence):
            self.evidence["blocks_with_conflicting_anchors"] += 1
            return
        context_method = ("shared-branch-context" if not baseline.same_graph else
                          "edited-block-context" if edited else "local-context")
        for i, j in sorted(evidence):
            jvoice, evoice = voice_sequence(jp[i]), voice_sequence(en[j])
            if jvoice is None or evoice is None or jvoice != evoice:
                self.evidence["unreadable_or_conflicting_voice"] += 1
                continue
            if (i, j) in menu_slots:
                method = "normalized-menu-block"
            elif (i, j) in voices and (edited or not baseline.same_graph):
                # Require complete visibility of competing voice sequences for a voice-only proposal.
                if (i, j) not in contexts and any(voice_sequence(raw) is None for raw in (*jp.values(), *en.values())):
                    continue
                method = "voice-in-edited-block" if edited else "voice-on-shared-branch"
            elif (i, j) in contexts and (edited or i == j):
                method = context_method
            else:
                continue
            self.proposals[a, i] = (baseline.en.talks[b, j], method)

    def counterpart(self, key):
        old = self.baseline.counterpart(key)
        if old[0] is not None or old[1] == "voice-sequence-conflict":
            return old
        return self.proposals.get(key, old)
