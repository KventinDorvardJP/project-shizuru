"""Installed item names and the qualified single-page item notices."""

from collections import Counter
from dataclasses import dataclass
import re
import struct


ITEM_TABLE_SHA256 = "63bf20518c698089c0fce9b70849c6d33bced3369547788b9fccaa8998fea357"
ITEM_TABLE_LIMIT = 1024 * 1024
DYNAMIC_ITEM = 9998

NO_SPEAKER_TALK = b"\x22\xff\xff"
PLAIN_LINE = rb" *[\x21-\x22\x24-\xff][\x20-\x22\x24-\xff]*"
ITEM = rb"\x0c\x10(..)\x07"
ITEM_ROW = ITEM + PLAIN_LINE
ITEM_JP = re.compile(NO_SPEAKER_TALK + ITEM_ROW + rb"(?:\x01" + ITEM_ROW + rb"){0,2}\x06\x02\x00", re.DOTALL)
ITEM_EN = re.compile(
    NO_SPEAKER_TALK + rb"(?:" + PLAIN_LINE + rb"\x01?)?" + ITEM_ROW
    + rb"(?:\x01[\x20-\x22\x24-\xff]*" + ITEM_ROW + rb"){0,2}\x06\x02\x00", re.DOTALL,
)
ITEM_TOKEN = re.compile(ITEM, re.DOTALL)


@dataclass(frozen=True)
class ItemFrame:
    ids: tuple[int, ...]
    literals: tuple[str, ...]
    jp_layout: bool

    def project(self, names):
        # The item substitutions and the adjacent authored literals are independent.
        if any(key not in names for key in self.ids):
            raise ValueError("item-name-unavailable")
        return self.literals[0] + "".join(name + suffix for name, suffix in zip(
            (names[key] for key in self.ids), self.literals[1:], strict=True))


def item_frame(record):
    jp_layout = ITEM_JP.fullmatch(record) is not None
    if not jp_layout and ITEM_EN.fullmatch(record) is None:
        return None
    ids, literals = [], []
    pos = len(NO_SPEAKER_TALK)
    end = len(record) - 3
    for match in ITEM_TOKEN.finditer(record, pos, end):
        literals.append(bytes(record[pos:match.start()]).replace(b"\x01", b"\n").decode("utf8"))
        ids.append(int.from_bytes(match[1], "little"))
        pos = match.end()
    literals.append(bytes(record[pos:end]).replace(b"\x01", b"\n").decode("utf8"))
    if (DYNAMIC_ITEM in ids or len(set(ids)) != len(ids)
            or not all(all(c == "\n" or c.isprintable() for c in text) for text in literals)):
        raise ValueError("unsupported-item-notice")
    return ItemFrame(tuple(ids), tuple(literals), jp_layout)


def item_names(data):
    """Validate the table framing and return only unique ordinary item names."""
    if not 6 <= len(data) <= ITEM_TABLE_LIMIT:
        raise ValueError("item-table-size")
    entries, kinds = struct.unpack_from("<HI", data)
    if kinds != 2:
        raise ValueError("item-table-kinds")
    expected = {}
    pos = 6
    for _ in range(kinds):
        stop = data.index(0, pos)
        tag = data[pos:stop]
        if tag not in (b"item", b"item_q") or tag in expected or stop + 5 > len(data):
            raise ValueError("item-table-header")
        expected[tag] = struct.unpack_from("<I", data, stop + 1)[0]
        pos = stop + 5
    if sum(expected.values()) != entries:
        raise ValueError("item-table-counts")

    actual, ids = Counter(), Counter()
    names = {}
    for _ in range(entries):
        stop = data.index(0, pos)
        tag = data[pos:stop]
        if tag not in expected or stop + 3 > len(data):
            raise ValueError("item-table-entry")
        start = stop + 3
        pos = start + struct.unpack_from("<H", data, stop + 1)[0]
        if not start + 4 <= pos <= len(data):
            raise ValueError("item-table-entry-size")
        key = struct.unpack_from("<H", data, start)[0]
        actual[tag] += 1
        ids[key] += 1
        if tag == b"item":
            # This installed item layout has a terminated flag string at +4,
            # then 127 fixed bytes before the terminated UTF-8 display name.
            name_at = data.index(0, start + 4, pos) + 128
            name_end = data.index(0, name_at, pos)
            name = data[name_at:name_end].decode("utf8")
            if not name.strip() or not name.isprintable() or "#" in name:
                raise ValueError("item-table-name")
            names[key] = name
    if pos != len(data) or actual != Counter(expected):
        raise ValueError("item-table-framing")
    return {key: name for key, name in names.items() if ids[key] == 1 and key != DYNAMIC_ITEM}
