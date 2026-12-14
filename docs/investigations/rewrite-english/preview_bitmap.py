"""Rasterize the experimental Rewrite+ subtitle for the Win32 presenter."""

import ctypes
import math
import struct
from contextlib import contextmanager
from ctypes import wintypes
from functools import lru_cache


_CLIPPED = "Preview clipped — additional lines omitted."
_BACKGROUND = (35, 26, 20, 240)
_BORDER = bytes((77, 62, 53, 250))
_HEADER = (152, 218, 255)
_BODY = (247, 246, 245)


@lru_cache(maxsize=1)
def _gdi():
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)
    hdc = wintypes.HDC
    handle = wintypes.HANDLE
    integer = ctypes.c_int
    dword = wintypes.DWORD
    pointer = ctypes.c_void_p
    boolean = wintypes.BOOL
    string = wintypes.LPCWSTR
    signatures = {
        "CreateCompatibleDC": (hdc, (hdc,)),
        "DeleteDC": (boolean, (hdc,)),
        "CreateDIBSection": (handle, (hdc, ctypes.c_char_p, dword,
                                      ctypes.POINTER(pointer), handle, dword)),
        "DeleteObject": (boolean, (handle,)),
        "SelectObject": (handle, (hdc, handle)),
        "CreateFontW": (handle, (integer,) * 5 + (dword,) * 8 + (string,)),
        "GetTextExtentExPointW": (boolean, (hdc, string, integer, integer,
                                            ctypes.POINTER(integer), pointer,
                                            ctypes.POINTER(wintypes.SIZE))),
        "SetBkMode": (integer, (hdc, integer)),
        "SetTextColor": (dword, (hdc, dword)),
        "TextOutW": (boolean, (hdc, integer, integer, string, integer)),
        "GdiFlush": (boolean, ()),
    }
    for name, (result, arguments) in signatures.items():
        function = getattr(gdi, name)
        function.restype = result
        function.argtypes = arguments
    return gdi


@contextmanager
def _device_context(gdi):
    dc = gdi.CreateCompatibleDC(None)
    if not dc:
        raise ctypes.WinError()
    try:
        yield dc
    finally:
        gdi.DeleteDC(dc)


@contextmanager
def _select(gdi, dc, handle):
    if not handle:
        raise ctypes.WinError()
    try:
        old = gdi.SelectObject(dc, handle)
        if not old or old == ctypes.c_void_p(-1).value:
            raise ctypes.WinError()
        try:
            yield
        finally:
            gdi.SelectObject(dc, old)
    finally:
        gdi.DeleteObject(handle)


def _font(gdi, dc, height, weight):
    # Default character set and antialiasing without ClearType for a grayscale mask.
    handle = gdi.CreateFontW(-height, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI")
    return _select(gdi, dc, handle)


def _extent(gdi, dc, text, width):
    units = len(text.encode("utf-16-le")) // 2
    fit = ctypes.c_int()
    size = wintypes.SIZE()
    if not gdi.GetTextExtentExPointW(dc, text, units, width, ctypes.byref(fit), None,
                                     ctypes.byref(size)):
        raise ctypes.WinError()
    return fit.value, size


def _wrap(gdi, dc, text, width, limit):
    lines = []
    text = text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    for remaining in text.split("\n"):
        while remaining:
            fit, size = _extent(gdi, dc, remaining, width)
            if size.cx <= width:
                break
            encoded = remaining.encode("utf-16-le")
            # GDI measures UTF-16 code units. Keep surrogate pairs together at a wrap.
            prefix = encoded[:fit * 2].decode("utf-16-le", errors="ignore")
            if not prefix:
                raise ValueError("Subtitle width cannot fit an English glyph")
            preferred_break = prefix.rfind(" ") + 1
            end = preferred_break if preferred_break > 1 else len(prefix)
            lines.append(remaining[:end])
            if len(lines) >= limit:
                return lines
            remaining = remaining[end:]
        lines.append(remaining)
        if len(lines) >= limit:
            return lines
    return lines


def _body_layout(gdi, dc, text, width, available_height, scale):
    minimum = round(17 * scale)
    sizes = tuple(round(height * scale) for height in (25, 22, 19)) + (minimum,)
    for font_size in sizes:
        with _font(gdi, dc, font_size, 400):
            _, size = _extent(gdi, dc, "Mg", width)
            step = size.cy + round(4 * scale)
            maximum = available_height // step
            lines = _wrap(gdi, dc, text, width, maximum + 1)
            if len(lines) <= maximum:
                return font_size, step, lines
    return minimum, step, lines[:maximum - 1] + [_CLIPPED]


def _draw_lines(gdi, dc, lines, x, y, step):
    for row, line in enumerate(lines):
        units = len(line.encode("utf-16-le")) // 2
        if units and not gdi.TextOutW(dc, x, y + row * step, line, units):
            raise ctypes.WinError()


def _palette(color):
    foreground = (*color, 255)
    return tuple(bytes((value * mask + base * (255 - mask) + 127) // 255
                       for value, base in zip(foreground, _BACKGROUND))
                 for mask in range(256))


def _frame(width, height, mask, panel_width, panel_height, top, body_y, padding, scale):
    frame = bytearray(width * height * 4)
    left = (width - panel_width) // 2
    radius = round(11 * scale)
    header = _palette(_HEADER)
    body = _palette(_BODY)
    for row in range(panel_height):
        edge_distance = min(row, panel_height - 1 - row)
        inset = 0
        if edge_distance < radius:
            circle_y = radius - edge_distance - 0.5
            inset = round(radius - math.sqrt(radius * radius - circle_y * circle_y))
        span = panel_width - 2 * inset
        if edge_distance == 0:
            pixels = _BORDER * span
        else:
            palette = header if row < body_y else body
            offset = (row * panel_width + inset + 1) * 4
            coverage = mask[offset:offset + (span - 2) * 4:4]
            pixels = _BORDER + b"".join(palette[value] for value in coverage) + _BORDER
            if padding + round(2 * scale) <= row < padding + round(15 * scale):
                accent_x = (padding - inset) * 4
                accent = header[255] * round(3 * scale)
                pixels = pixels[:accent_x] + accent + pixels[accent_x + len(accent):]
        start = ((top + row) * width + left + inset) * 4
        frame[start:start + len(pixels)] = pixels
    return bytes(frame)


def bitmap(width: int, height: int, page: int, label: str, text: str) -> bytes:
    """Return a full top-down premultiplied BGRA frame for a client pixel size."""
    if width < 320 or height < 180:
        raise ValueError("Subtitle preview requires at least a 320 × 180 client")
    scale = max(0.6, min(width / 1280, height / 720))
    top = round(26 * scale)
    padding = round(18 * scale)
    panel_width = min(round(874 * scale), width - padding * 2)
    content_width = panel_width - padding * 2
    header_offset = round(11 * scale)
    header_size = round(14 * scale)
    header = f"EXPERIMENTAL  ·  p{page}  ·  {label}"
    gdi = _gdi()

    with _device_context(gdi) as dc:
        with _font(gdi, dc, header_size, 700):
            _, size = _extent(gdi, dc, "Mg", content_width)
            header_step = size.cy + round(2 * scale)
            header_lines = _wrap(gdi, dc, header, content_width - header_offset, 4)
            if len(header_lines) >= 4:
                raise ValueError("Subtitle header cannot fit the preview")

        body_y = padding + len(header_lines) * header_step
        panel_height = body_y + padding
        if text:
            body_y += round(7 * scale)
            available_height = round(height * 0.68) - top - body_y - padding
            body_size, body_step, body_lines = _body_layout(gdi, dc, text, content_width,
                                                          available_height, scale)
            panel_height = body_y + len(body_lines) * body_step + padding

        info = struct.pack("<IiiHHIIiiII", 40, panel_width, -panel_height, 1, 32,
                           0, 0, 0, 0, 0, 0)
        pixels = ctypes.c_void_p()
        dib = gdi.CreateDIBSection(dc, info, 0, ctypes.byref(pixels), None, 0)
        with _select(gdi, dc, dib):
            length = panel_width * panel_height * 4
            ctypes.memset(pixels, 0, length)
            if not gdi.SetBkMode(dc, 1) or gdi.SetTextColor(dc, 0xFFFFFF) == 0xFFFFFFFF:
                raise ctypes.WinError()
            with _font(gdi, dc, header_size, 700):
                _draw_lines(gdi, dc, header_lines, padding + header_offset, padding, header_step)
            if text:
                with _font(gdi, dc, body_size, 400):
                    _draw_lines(gdi, dc, body_lines, padding, body_y, body_step)
            if not gdi.GdiFlush():
                raise ctypes.WinError()
            mask = ctypes.string_at(pixels, length)
    return _frame(width, height, mask, panel_width, panel_height, top, body_y, padding, scale)
