"""Provisional geometry for ordinary CS3 text runs in native 1920 × 1080 space."""

from dataclasses import dataclass, replace
from math import isfinite, trunc
from typing import Sequence
from unicodedata import category


@dataclass(frozen=True)
class CharacterCell:
    """Half-open rectangle in native units, indexed by decoded page code point."""

    char_index: int
    left: float
    top: float
    right: float
    bottom: float


def character_cells(
    decoded_page: str,
    *,
    origin: tuple[float, float],
    advances: Sequence[float],
    height: float,
    char_indices: Sequence[int],
) -> tuple[CharacterCell, ...]:
    """Build cells for one horizontal run from caller-supplied visible characters.

    Indices address Unicode code points in the decoded page after tag removal.
    They are neither source UTF-8 byte offsets nor native font glyph indices.
    Supply one positive native advance per index and omit hidden controls.
    """
    x, y = origin
    bottom = y + height
    if not all(map(isfinite, (x, y, height, bottom))) or bottom <= y:
        raise ValueError("run origin and height must form finite bounds with positive height")
    if len(advances) != len(char_indices):
        raise ValueError("expected one advance per decoded character index")

    cells = []
    previous = -1
    for index, advance in zip(char_indices, advances):
        if type(index) is not int or not previous < index < len(decoded_page):
            raise ValueError("decoded code-point indices must increase within the page")
        if category(decoded_page[index]) in {"Cc", "Cf", "Cs", "Zl", "Zp"}:
            raise ValueError("line breaks and control characters cannot have cells")
        if type(advance) not in (int, float) or not isfinite(advance) or advance <= 0:
            raise ValueError("each advance must be a finite positive number")
        right = x + advance
        if not isfinite(right) or right <= x:
            raise ValueError("each advance must form finite bounds with positive width")
        cells.append(CharacterCell(index, x, y, right, bottom))
        x, previous = right, index
    return tuple(cells)


def page_lines(page):
    lines = page.split("\n")
    if len(lines) > 128 or len(set(lines)) != len(lines) or any(
        not line or len(line.encode("utf-8")) > 96
        or any(category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for char in line)
        for line in lines
    ):
        raise ValueError("expected distinct nonempty decoded lines of at most 96 UTF-8 bytes")
    return lines


def map_trailing_empty_page(page, runs):
    body, newline, _ = page.rpartition("\n")
    if not newline or not page.endswith("\n") or not body.strip() or len(page_lines(body)) != 1:
        raise ValueError("expected one nonempty body row and one trailing newline")
    if len(runs) != 1 or runs[0]["text"] != body:
        raise ValueError("expected one complete measured body run before the trailing newline")
    run = runs[0]
    return character_cells(page, origin=(run["x"], run["y"]), height=run["height"],
                           advances=run["advances"], char_indices=range(len(body)))


def map_page(page, runs, *, measured_advances=False):
    lines = page_lines(page)
    by_text = {run["text"]: run for run in runs}
    if len(by_text) != len(runs) or set(by_text) != set(lines):
        raise ValueError("expected exactly one sampled geometry for every page line")
    if measured_advances and list(by_text) != lines:
        raise ValueError("measured runs must match authored line order")

    cells = []
    offset = 0
    previous = None
    for line in lines:
        run = by_text[line]
        advances = run["advances"]
        if len(advances) != len(line):
            raise ValueError("expected one advance per decoded code point")
        if not measured_advances and any(width != advances[0] for width in advances):
            raise ValueError("expected one fixed advance per decoded code point")
        if previous is not None and (
            run["x"] != previous["x"] or run["y"] < previous["y"] + previous["height"]
            or run["height"] != previous["height"]
            or (not measured_advances and advances[0] != previous["advances"][0])
        ):
            raise ValueError("sampled lines do not form one ordered textbox")
        cells.extend(character_cells(
            page, origin=(run["x"], run["y"]), advances=advances, height=run["height"],
            char_indices=range(offset, offset + len(line)),
        ))
        offset += len(line) + 1  # Skip the authored newline.
        previous = run
    return tuple(cells)


def bind_reading_rows(text, indices, rows):
    """Pair drawn rows with captured scalars and any independent OCR envelopes."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("missing reading rows")
    cursor = 0
    remaining = {i for i in indices if text[i] != "\n"}
    bound = []
    bounds = {}
    for row in rows:
        start, end = row["start"], row["end"]
        x, y, height = row["x"], row["y"], row["height"]
        # Wraps can consume no LF. Spacer and command-only lines have no draw.
        if (type(start) is not int or type(end) is not int or not cursor <= start < end <= len(text)
                or "\n" in text[start:end]
                or any(type(n) not in (float, int) for n in (x, y, height))
                or not 0 <= x < 1920 or not 0 <= y < y + height <= 1080):
            raise ValueError("invalid reading row")
        cursor = end
        visible = [i for i in range(start, end) if i in remaining]
        if not visible:
            raise ValueError("empty reading row")
        remaining.difference_update(visible)
        bound.append((row, visible))
        width = row.get("width")
        if type(width) in (int, float) and 0 < width <= 1920:
            area = x, y, min(1920, x + width), y + height
            bounds.update(dict.fromkeys(visible, area))
    if any(not text[i].isspace() for i in remaining):
        raise ValueError("incomplete reading rows")
    return bound, bounds


def map_reading_block(text, indices, rows, runs):
    """Map by captured span and draw order, including repeated and indented rows."""
    if not isinstance(runs, list) or not runs:
        raise ValueError("missing measured rows")
    if rows is None:
        # Measurements can qualify without an earlier OCR envelope.
        rows, _ = bind_reading_rows(text, indices, runs)
    cells = []
    for (row, visible), run in zip(rows, runs, strict=True):
        if (run["text"] != "".join(text[i] for i in visible) or not isinstance(run["advances"], list)
                or any(type(run[key]) not in (int, float) or run[key] != row[key] for key in ("x", "y", "height"))
                or any(key in run and (type(run[key]) is not int or run[key] != row[key]) for key in ("start", "end"))):
            raise ValueError("measurement does not match reading row")
        cells.extend(character_cells(text, origin=(run["x"], run["y"]), height=run["height"],
                                     advances=run["advances"], char_indices=visible))
    return tuple(cells)


def integer_join(left, right, advances):
    """Verify the renderer's integer advance and clamp only its fractional overlap."""
    width = sum(advances)
    integer_width = trunc(width)
    seam = right[0].left
    last = left[-1]
    overlap = last.right - seam
    if (seam != left[0].left + integer_width or overlap != width - integer_width
        or last.left >= seam):
        raise ValueError("run join does not match native integer accumulation")
    if overlap:
        left = (*left[:-1], replace(last, right=seam))
    correction = {"char_index": last.char_index, "raw_right": last.right, "right": seam}
    return left + right, correction


def map_notice_row(page, runs, split):
    """Join the two measured scratch buffers at the verified scalar boundary."""
    if type(split) is not int or not 0 < split < len(page) or len(runs) != 2 or "\n" in page:
        raise ValueError("invalid notice split")
    before, after = runs
    if (not page[:split].strip() or not page[split:].strip() or before["y"] != after["y"]
            or before["height"] != after["height"]):
        raise ValueError("notice segments must occupy a single row")
    left = map_page(page[:split], [before], measured_advances=True)
    right = map_page(page[split:], [after], measured_advances=True)
    right = tuple(replace(cell, char_index=split + cell.char_index) for cell in right)
    return integer_join(left, right, before["advances"])


def map_item_notice(page, runs, splits):
    """Map ordered name/literal pairs, including repeated rows and authored newlines."""
    rows = page.split("\n")
    if not 1 <= len(rows) <= 3 or len(splits) != len(rows) or len(runs) != 2 * len(rows):
        raise ValueError("incomplete item notice")
    cells, joins = [], []
    start = 0
    for i, row in enumerate(rows):
        pair = runs[2 * i:2 * i + 2]
        joined, correction = map_notice_row(row, pair, splits[i])
        if i and (pair[0]["x"] != runs[0]["x"] or pair[0]["height"] != runs[0]["height"]
                  or pair[0]["y"] < cells[-1].bottom):
            raise ValueError("item rows do not form one ordered textbox")
        cells.extend(replace(cell, char_index=start + cell.char_index) for cell in joined)
        joins.append({**correction, "char_index": start + correction["char_index"]})
        start += len(row) + 1
    return tuple(cells), joins


def map_ruby_page(page, runs):
    """Reconstruct the two-line C2 source plan and verify its only segment join."""
    lines = page_lines(page)
    roles = ["body-before-ruby", "ruby", "body-after-ruby", "body-final"]
    if len(lines) != 2 or [run["role"] for run in runs] != roles:
        raise ValueError("expected complete ordered ruby and body runs")
    before, ruby, after, final = runs
    if before["text"] + after["text"] != lines[0] or final["text"] != lines[1]:
        raise ValueError("ruby body runs do not match the authored lines")
    annotation = ruby["text"]
    if len(page_lines(annotation)) != 1:
        raise ValueError("expected a single annotation run")
    # Validate annotation metrics without admitting its glyphs to the page.
    character_cells(annotation, origin=(ruby["x"], ruby["y"]), advances=ruby["advances"],
                    height=ruby["height"], char_indices=range(len(annotation)))

    def body_cells(run, index):
        if type(run.get("charIndex")) is not int or run["charIndex"] != index or not run["text"]:
            raise ValueError("invalid ruby body span")
        return character_cells(page, origin=(run["x"], run["y"]), advances=run["advances"],
                               height=run["height"], char_indices=range(index, index + len(run["text"])))

    left = body_cells(before, 0)
    right = body_cells(after, len(before["text"]))
    last_line = body_cells(final, len(lines[0]) + 1)
    if (before["y"] != after["y"] or before["height"] != after["height"]
        or final["x"] != before["x"] or final["height"] != before["height"]
        or last_line[0].top < left[0].bottom):
        raise ValueError("ruby body runs do not form one ordered textbox")
    joined, correction = integer_join(left, right, before["advances"])
    return joined + last_line, correction


@dataclass(frozen=True)
class ViewportTransform:
    """Map native points using caller-verified full-client 16:9 physical geometry.

    Client size and desktop origin are physical pixels. Letterboxing and logical
    DPI coordinates are outside this contract. Fractional positions are retained.
    """

    client_size: tuple[int, int]
    client_origin: tuple[int, int]
    full_client: bool

    def __post_init__(self) -> None:
        width, height = self.client_size
        left, top = self.client_origin
        if self.full_client is not True:
            raise ValueError("viewport must fill the client")
        if any(type(value) is not int for value in (width, height, left, top)):
            raise ValueError("client geometry must be supplied in integer physical pixels")
        if width <= 0 or height <= 0 or width * 9 != height * 16:
            raise ValueError("client size must be positive and exactly 16:9")

    def to_client(self, x: float, y: float) -> tuple[float, float]:
        scale = self.client_size[0] / 1920
        point = x * scale, y * scale
        if not all(map(isfinite, point)):
            raise ValueError("client point must be finite")
        return point

    def to_desktop(self, x: float, y: float) -> tuple[float, float]:
        client_x, client_y = self.to_client(x, y)
        left, top = self.client_origin
        point = left + client_x, top + client_y
        if not all(map(isfinite, point)):
            raise ValueError("desktop point must be finite")
        return point

    def to_native(self, x: float, y: float) -> tuple[float, float]:
        """Convert a physical desktop point to native units without clipping."""
        if not all(map(isfinite, (x, y))):
            raise ValueError("desktop point must be finite")
        left, top = self.client_origin
        scale = self.client_size[0] / 1920
        point = (x - left) / scale, (y - top) / scale
        if not all(map(isfinite, point)):
            raise ValueError("native point must be finite")
        return point

    def hit_test(self, cells: Sequence[CharacterCell], x: float, y: float) -> int | None:
        """Return the unique cell's decoded index at a physical desktop point."""
        if not all(map(isfinite, (x, y))):
            raise ValueError("desktop point must be finite")
        client_left, client_top = self.client_origin
        width, height = self.client_size
        if not (client_left <= x < client_left + width and client_top <= y < client_top + height):
            return None

        match = None
        for cell in cells:
            # Compare in desktop space so an exact projected edge stays half-open.
            left, top = self.to_desktop(cell.left, cell.top)
            right, bottom = self.to_desktop(cell.right, cell.bottom)
            if left <= x < right and top <= y < bottom:
                if match is not None:
                    return None
                match = cell.char_index
        return match
