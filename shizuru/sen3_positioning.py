"""Provisional geometry for ordinary CS3 text runs in native 1920 × 1080 space."""

from dataclasses import dataclass
from math import isfinite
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
        right = x + advance
        if not isfinite(right) or right <= x:
            raise ValueError("each advance must form finite bounds with positive width")
        cells.append(CharacterCell(index, x, y, right, bottom))
        x, previous = right, index
    return tuple(cells)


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
