"""Page policy and bounded execution replay for the Issue #17 follow-up."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from alignment import PREFIX, read_pages
from index import command
from scripts import Unsupported


def equal_count(jp, en):
    if not jp or not en:
        return "unreadable-pages"
    if len(jp) != len(en):
        return "page-count-differs"
    if [p.voices for p in jp] != [p.voices for p in en]:
        return "page-voice-conflict"
    # A distinctive exact text projection can also contradict an ordinal. Ignore
    # short fragments and punctuation. This uses already-decoded page projections.
    jtext, etext = ([" ".join(p.text.split()) for p in side] for side in (jp, en))
    jc, ec = Counter(jtext), Counter(etext)
    en_at = {s: i for i, s in enumerate(etext)}
    if any(len(s) >= 4 and any(c.isalnum() for c in s) and jc[s] == ec[s] == 1 and en_at[s] != i
           for i, s in enumerate(jtext)):
        return "exact-page-anchor-conflict"
    return "equal-count"


def spans(pages):
    return tuple((page.start, page.end) for page in pages or ())


@dataclass(frozen=True)
class Step:
    pc: int
    en_pc: int
    jp_spans: tuple
    en_spans: tuple
    en_size: int

    def mapping(self, span):
        return self.en_pc, self.en_spans[self.jp_spans.index(span)]

    def read(self, pair, mapping):
        pc, span = mapping
        if pc == self.en_pc and span in self.en_spans:
            record = read_pages(command(pair.en, pc, self.en_size))
            for page in record or ():
                if (page.start, page.end) == span:
                    return page.text
        raise Unsupported("en-page-span")


class IndexedPage:
    """Inspect the same installed command pair for both stateless page policies."""

    def __init__(self, pair, pc):
        jp_size, en_pc, en_size, _, mappings = pair.rows[str(pc)]
        self.jp = read_pages(command(pair.jp, pc, jp_size))
        self.en = read_pages(command(pair.en, en_pc, en_size))
        self.step = Step(pc, en_pc, spans(self.jp), spans(self.en), en_size)
        self.policy = equal_count(self.jp, self.en)
        self.conservative = {tuple(m[:2]): (en_pc, tuple(m[2:4])) for m in mappings}

    def choose(self, span):
        if span not in self.step.jp_spans:
            return "jp-page-boundary", None
        if span in self.conservative:
            return "conservative", self.conservative[span]
        if self.policy == "equal-count":
            return "equal-count", self.step.mapping(span)
        return self.policy, None


# No branch, call, return or thread transfer is eligible between observed commands.
# Start with only talk and the nearby sleep/textbox instructions evidenced in #16/17.
STRAIGHT = frozenset((*PREFIX, 0x16, 0x23, 0x25, 0x26))
MAX_GAP = 3
MAX_INTERVAL = 20


def windows(alignment, rows):
    """Build static two-ended windows within identical blocks of the same function graph."""
    if not alignment.same_graph:
        return
    blocks = defaultdict(list)
    for block, slot in sorted(alignment.jp.talks):
        if block in alignment.verified:
            blocks[block].append(slot)
    for block, slots in blocks.items():
        known = [i for i, slot in enumerate(slots) if str(alignment.jp.talks[block, slot][0]) in rows]
        for left, right in zip(known, known[1:]):
            if not 1 <= right - left - 1 <= MAX_GAP:
                continue
            first, last = slots[left], slots[right]
            interval = alignment.jp.blocks[block][first + 1:last]
            if last - first > MAX_INTERVAL or any(t[0][0] not in STRAIGHT or t[1] for t in interval):
                continue
            steps = []
            for slot in slots[left:right + 1]:
                key = block, slot
                pc, raw = alignment.jp.talks[key]
                en_pc, en_raw = alignment.en.talks[key]
                row = rows.get(str(pc))
                if slot in (first, last):
                    if row[:3] != [len(raw), en_pc, len(en_raw)]:
                        break
                elif alignment.counterpart(key)[1] != "indistinguishable-command":
                    break
                jp, en = read_pages(raw), read_pages(en_raw)
                if equal_count(jp, en) != "equal-count":
                    break
                steps.append(Step(pc, en_pc, spans(jp), spans(en), len(en_raw)))
            else:
                yield tuple(steps)


@dataclass(frozen=True)
class Display:
    scope: tuple
    generation: int
    pc: int
    span: tuple


class SequenceReader:
    """Replay qualified display events. Indexed lookup remains available after every reset."""

    def __init__(self, by_function):
        self.by_function = by_function
        self.active = None
        self.last = None

    def reset(self):
        self.active = self.last = None

    def observe(self, event):
        if event == self.last:
            return "duplicate", None
        if self.last and event.generation < self.last.generation:
            self.active = None
            return "stale", None
        was_active = self.active is not None
        completed = False
        if was_active:
            run, i, p = self.active
            previous = self.last
            if p + 1 < len(run[i].jp_spans):
                generation, i, p = previous.generation, i, p + 1
            else:
                generation, i, p = previous.generation + 1, i + 1, 0
            if (event.scope == previous.scope and i < len(run) and event.generation == generation
                    and event.pc == run[i].pc and event.span == run[i].jp_spans[p]):
                self.last = event
                if 0 < i < len(run) - 1:
                    self.active = run, i, p
                    return "sequence-inferred", run[i].mapping(event.span)
                if i == 0:
                    self.active = run, i, p
                    return "in-window", None
                completed = True
            self.active = None

        self.last = event
        run = self.by_function.get(event.scope[0:2], {}).get(event.pc)
        if run and event.span == run[0].jp_spans[0]:
            self.active = run, 0, 0
            return "synchronized", None
        return ("window-complete" if completed else "desynchronized" if was_active else "independent"), None
