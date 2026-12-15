"""Read-only diagnostic for the Japanese Rewrite+ Friend detail cards (#55)."""

from pathlib import Path
import re
from struct import unpack_from

from siglus_ssu import g00, package_version


CLIENT = (1280, 720)
MAX_BYTES = 4 * 1024 * 1024  # One native BGRA client plus cut and chip metadata.
# Scene 99, lines 496–498 and 641–643. Separate child 498 draws three
# 12 by 16 digits with an 11 px advance at card-relative (20, 20).
ID_RECT = (20, 20, 20 + 11 * 2 + 12, 20 + 16)


def read_source(path: Path | str) -> tuple[int, int, bytes]:
    """Read one loose, single-cut Friend card as untrimmed, straight BGRA."""
    if package_version() != "0.5.10":
        raise ValueError("requires the pinned siglus-ssu reader")
    path = Path(path)
    if not re.fullmatch(r"mn_mmb_info_text_f[0-9]{4}\.g00", path.name.lower()):
        raise ValueError("expected a Friend detail resource")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if not 41 <= len(data) <= MAX_BYTES:
        raise ValueError("invalid resource length")
    kind, w, h, count = unpack_from("<BHHI", data)
    if (kind, count) != (2, 1) or not (0 < w <= CLIENT[0] and 0 < h <= CLIENT[1]):
        raise ValueError("expected a native-size, single-cut type 2 image")
    if unpack_from("<6i", data, 9) != (0, 0, w - 1, h - 1, 0, 0):
        raise ValueError("expected one unshifted full-canvas cut")
    packed, unpacked = unpack_from("<II", data, 33)
    if packed != len(data) - 33 or not 0 < unpacked <= MAX_BYTES:
        raise ValueError("invalid compressed block sizes")
    _, _, _, _, raw, cuts = g00._type2_unp_and_cuts(data)
    if len(raw) != unpacked or cuts != [(0, 12, unpacked - 12)]:
        raise ValueError("unexpected cut storage")
    block = raw[12:]
    # Check the inner canvas before the reader allocates its output buffer.
    if unpack_from("<4i", block, 20) != (0, 0, w, h):
        raise ValueError("cut canvas disagrees with outer dimensions")
    pixels, _, _ = g00._render_cut_canvas(block)
    return w, h, pixels


def find_card(frame_bgra: bytes, source: tuple[int, int, bytes]) -> tuple[int, int] | None:
    """Locate an unscaled card by exact opaque RGB outside its separate ID overlay."""
    fw, fh = CLIENT
    w, h, pixels = source
    if len(frame_bgra) != fw * fh * 4 or not (0 < w <= fw and 0 < h <= fh) or len(pixels) != w * h * 4:
        raise ValueError("expected packed native client and source BGRA")
    # WGC alpha need not describe the composited window. Ignore it, and exclude
    # partial source alpha where the underlying UI contributes to the color.
    frame = bytearray(frame_bgra)
    frame[3::4] = b"\xff" * (fw * fh)
    spans = []
    left, top, right, bottom = ID_RECT
    for row in range(h):
        line = pixels[row * w * 4:(row + 1) * w * 4]
        alpha = bytearray(line[3::4])
        if top <= row < bottom and w >= right:
            alpha[left:right] = bytes(right - left)
        for run in re.finditer(b"\xff+", alpha):
            offset = row * fw + run.start()
            spans.append((offset, line[run.start() * 4:run.end() * 4]))
    if not spans:
        return None
    # Search a long run first, then verify every opaque pixel including the
    # bottom of the card. Related progression variants can share upper rows.
    anchor, pattern = max(spans, key=lambda span: len(span[1]))
    found = None
    match = frame.find(pattern)
    while match >= 0:
        origin = match // 4 - anchor
        y, x = divmod(origin, fw)
        if (match % 4 == 0 and 0 <= y <= fh - h and x <= fw - w
                and all(frame.startswith(run, 4 * (origin + offset)) for offset, run in spans)):
            if found is not None:
                return None
            found = x, y
        match = frame.find(pattern, match + 1)
    return found
