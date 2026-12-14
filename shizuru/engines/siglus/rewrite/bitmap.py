"""Top-down BGRA for the existing Win32 layered window."""

# Three bits per row, most significant pixel first.
DIGITS = (
    (7, 5, 5, 5, 7), (2, 6, 2, 2, 7), (7, 1, 7, 4, 7), (7, 1, 7, 1, 7),
    (5, 5, 7, 1, 1), (7, 4, 7, 1, 7), (7, 4, 7, 5, 7), (7, 1, 2, 2, 2),
    (7, 5, 7, 5, 7), (7, 5, 7, 1, 7),
)
BORDER = b"\xf4\xe6\x45\xff"
TAG = b"\x28\x19\x0b\xff"
INK = b"\xff\xff\xff\xff"


def bitmap(width, height, cells):
    """Outline measured cells. Fit integer-scale index tags into the line gaps."""
    pixels = bytearray(width * height * 4)
    scale = width // 640

    def fill(x, y, w, h, color):
        row = color * w
        offset = (y * width + x) * 4
        for _ in range(h):
            pixels[offset:offset + len(row)] = row
            offset += width * 4

    top, bottom = -1, 0
    for index, (x, y, w, h) in enumerate(cells):
        if y != top:
            sy = min(scale, (y - bottom - 2) // 5)
            top = y
        bottom = max(bottom, y + h)
        label = str(index)
        columns = len(label) * 4 - 1
        sx = min(scale, (w - 2) // columns)
        if sx < 1 or sy < 1:
            raise ValueError("insufficient space for index tags")

        fill(x, y, w, 1, BORDER)
        fill(x, y + h - 1, w, 1, BORDER)
        fill(x, y, 1, h, BORDER)
        fill(x + w - 1, y, 1, h, BORDER)

        left = x + (w - columns * sx) // 2
        baseline = y - 5 * sy - 1
        fill(left - 1, baseline - 1, columns * sx + 2, sy * 5 + 2, TAG)
        for digit in label:
            for row, bits in enumerate(DIGITS[int(digit)]):
                for col in range(3):
                    if bits & (4 >> col):
                        fill(left + col * sx, baseline + row * sy, sx, sy, INK)
            left += 4 * sx
    return pixels
