"""Narrow CS3 page parsing and the approved independent page policies."""

from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
import re

from .sen3_identity import PREFIX
from .sen3_localization_items import NO_SPEAKER_TALK, PLAIN_LINE, item_frame


# The two single-page system frames use a no-speaker Talk and a trailing 06.
# The printable color commands are part of the projection and retain their offsets.
SYSTEM_FRAME = re.compile(
    rb"\x22\xff\xff(?:\x0b" + PLAIN_LINE + rb"|\x0c(?:"
    + PLAIN_LINE + rb"\x01" + PLAIN_LINE + rb"|"
    + PLAIN_LINE + rb"#1C" + PLAIN_LINE + rb"\x01#3C" + PLAIN_LINE + rb"#1C" + PLAIN_LINE
    + rb"))\x06\x02\x00"
)
QUEST_START_JP = re.compile(NO_SPEAKER_TALK + rb"\x0c(" + PLAIN_LINE + rb"\x07" + PLAIN_LINE + rb")\x06\x02\x00")
QUEST_START_EN = re.compile(NO_SPEAKER_TALK + rb"\x0c(#3C" + PLAIN_LINE + rb"#0C)\x06\x02\x00")


def _voiced_frame(english):
    # Capture the 16-bit voice keys separately from the printable projection.
    key = rb"\x11(..)\x00\x00"
    color = b"#8C" if english else b""
    lines = color + PLAIN_LINE + rb"(?:\x01" + PLAIN_LINE + (rb"){0,2}" if english else rb")?")
    return re.compile(
        NO_SPEAKER_TALK + rb"\x07" + key + rb"(#T#8C#800W" + lines + rb")\x02"
        + rb"(?:\x03" + key + rb"(#8C#800W" + lines + rb")\x02)?\x00",
        re.DOTALL,
    )


VOICED_JP = _voiced_frame(english=False)
VOICED_EN = _voiced_frame(english=True)


class Unsupported(ValueError):
    pass


@dataclass(frozen=True)
class Page:
    start: int
    end: int
    text: str
    voices: tuple
    leading_voice: bool
    system_form: str | None = None
    item_ids: tuple[int, ...] = ()


def _system_pages(record, *, project=True, selected_start=None):
    """Read the complete system frame before projecting a page."""
    prefix = len(NO_SPEAKER_TALK)
    if len(record) <= prefix or record[:prefix] != NO_SPEAKER_TALK:
        return None
    items = item_frame(record)
    if items is not None:
        # Readable framing for command correspondence; no placeholder text.
        # Only the selected English page may be projected using installed names.
        form = "item-jp" if items.jp_layout else "item-en"
        return [Page(0, len(record) - prefix - 1, "", (), False, form, items.ids)]
    if record[prefix] == 0x0c:
        for form, pattern in (("quest-jp", QUEST_START_JP), ("quest-en", QUEST_START_EN)):
            match = pattern.fullmatch(record)
            if match:
                text = ""
                if project and selected_start in (None, 0):
                    text = match[1].replace(b"\x07", b"").decode("utf8")
                return [Page(0, len(record) - prefix - 1, text, (), False, form)]
    if record[prefix] == 0x07:
        for form, pattern in (("voiced-jp", VOICED_JP), ("voiced-en", VOICED_EN)):
            match = pattern.fullmatch(record)
            if match:
                result = []
                start = 0
                for group in (2, 4):
                    if match[group] is None:
                        break
                    voice = int.from_bytes(match[group - 1], "little")
                    if not voice or any(page.voices == (voice,) for page in result):
                        raise Unsupported("system-page-voice")
                    end = match.end(group) - prefix + 1
                    text = ""
                    if project and selected_start in (None, start):
                        text = match[group].replace(b"\x01", b"\n").decode("utf8")
                    result.append(Page(start, end, text, (voice,), True, form))
                    start = end + 1
                return result
    return None


def system_page_pairs(jp, en):
    """Use conservative page matches only, with a complete JP/EN frame on each side."""
    if not jp or not en or (jp[0].system_form, en[0].system_form) not in (
        ("quest-jp", "quest-en"), ("voiced-jp", "voiced-en"),
        ("item-jp", "item-jp"), ("item-jp", "item-en"),
    ):
        return
    if jp[0].item_ids != en[0].item_ids:
        return
    if [p.voices for p in jp] != [p.voices for p in en]:
        return
    for index, page in enumerate(jp):
        target, method = correspondence(jp, en, index)
        if target is not None:
            yield page, en[target], method


def selected_system_page(jp_record, en_record, jp_span, en_span, method, *, load_item_names=None):
    jp = _system_pages(jp_record, project=False)
    en = _system_pages(en_record, selected_start=en_span[0])
    if jp is None and en is None:
        return None
    for source, target, expected_method in system_page_pairs(jp, en):
        if (source.start, source.end) == jp_span and (target.start, target.end) == en_span and method == expected_method:
            if target.item_ids:
                if load_item_names is None:
                    raise Unsupported("item-table-unavailable")
                return replace(target, text=item_frame(en_record).project(load_item_names()))
            return target
    raise Unsupported("system-page-pair")


def page_at(operand, start, *, project=True, system_frame=False):
    """Walk one page from a previously established start and require its framing."""
    raw = bytearray()
    voices = []
    pos = start
    while pos < len(operand):
        byte = operand[pos]
        pos += 1
        if byte >= 0x20:
            if project:
                raw.append(byte)
        elif byte == 1:
            if project:
                raw.append(10)
        elif byte == 0x11 and pos + 4 <= len(operand):
            if project:
                voices.append(int.from_bytes(operand[pos:pos + 4], "little"))
            pos += 4
        elif byte == 0x0b:
            continue
        elif system_frame and byte in (0x0c, 0x06):
            continue
        elif byte == 2:
            if not ((pos == len(operand) - 1 and operand[pos] == 0)
                    or (pos < len(operand) - 1 and operand[pos] == 3)):
                raise Unsupported("page delimiter")
            if project and not raw.strip():
                raise Unsupported("empty page")
            return Page(start, pos, raw.decode("utf8"), tuple(voices), operand[start] == 0x11)
        else:
            raise Unsupported("page-form-outside-reader")
    raise Unsupported("unterminated page")


@lru_cache(maxsize=1024)
def pages(record):
    system = _system_pages(record)
    if system is not None:
        return system
    operand = memoryview(record)[PREFIX[record[0]]:]
    system_frame = SYSTEM_FRAME.fullmatch(record) is not None
    result = []
    start = 0
    while True:
        page = page_at(operand, start, system_frame=system_frame)
        result.append(page)
        if operand[page.end] == 0:
            return result
        start = page.end + 1


def selected_page(data, pc, size, start, end, *, project=True):
    """Verify the exact span by walking from the operand start through that page."""
    record = memoryview(data)[pc:pc + size]
    operand = record[PREFIX[record[0]]:]
    if not 0 <= start < end < len(operand) or operand[-1] != 0:
        raise Unsupported("page span")
    pos = 0
    while pos < start:
        preceding = page_at(operand, pos, project=False)
        if operand[preceding.end] != 3:
            raise Unsupported("page start")
        pos = preceding.end + 1
    if pos != start:
        raise Unsupported("page start")
    page = page_at(operand, start, project=project, system_frame=SYSTEM_FRAME.fullmatch(record) is not None)
    if page.end != end:
        raise Unsupported("page end")
    return page


def voice_sequence(record):
    try:
        return tuple(v for page in pages(record) for v in page.voices)
    except ValueError:
        return None


def correspondence(jp, en, page):
    if len(jp) == len(en) == 1:
        if jp[0].voices != en[0].voices:
            return None, "voice-disagrees"
        return 0, "single"
    keys = [p.voices for p in jp]
    english = [p.voices for p in en]
    key = keys[page]
    if (len(key) == 1 and key[0] and Counter(keys)[key] == Counter(english)[key] == 1
            and keys == english and jp[page].leading_voice and en[page].leading_voice):
        return english.index(key), "anchored"
    return None, "record-only"


def read_pages(raw):
    try:
        return pages(raw)
    except ValueError:
        return None


def page_match(jp, en, i):
    # Preserve the previous rule, including its requirement for ordered voice keys.
    mapped, method = correspondence(jp, en, i)
    if mapped is None and len(jp) == len(en) and all(
        (a.text, a.voices, a.leading_voice) == (b.text, b.voices, b.leading_voice) for a, b in zip(jp, en)
    ):
        return i, "same-page-projection"
    return mapped, method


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
