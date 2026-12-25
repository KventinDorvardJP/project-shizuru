"""Project the audited Japanese effect bodies onto the installed 300 × 160 strips."""


def _bodies(key, fields):
    # Only the effect bodies have targets. The table has other labels and
    # wrapping for the enlarged panel. These differences are build-specific.
    if 24 <= key <= 33:
        rows = fields["magic"].split("\n")
        if key == 24:
            # The particle after the first stat belongs on line two in print.
            first, second = rows[:2]
            rows[0] = first[:9] + first[10:]
            rows[1] = second[:2] + first[9:10] + second[2:]
        elif key == 28:
            second, third = rows[1:3]
            rows[1] = second + third[:1]
            rows[2] = third[1:]
        elif key == 29:
            text = "".join(rows)
            rows = [text[:15], text[15:30], text[30:]]
        yield rows, (35, 56, 77, 98)
        return

    # An absent skill still has a printed body. Skip the coloured cost prefix.
    body = "".join(fields["body"].split()).rpartition("）")[2]
    if key == 8:
        yield [body[:14], body[14:]], (36, 56)
    else:
        yield [body], (56 if key >= 36 else 36,)
    ability = [s.strip() for s in fields["ability"].split("\n")[1:]]
    if key == 23:
        ability = ["".join(ability)]
    yield ability, (106, 127)


def _edges(text, ink):
    """Minimize stroke cuts and deviation from an estimated Japanese advance."""
    painted = [x for x, mask in enumerate(ink) if mask]
    if not painted or not text:
        raise ValueError("missing-effect-row")
    left, right = painted[0] - 1, painted[-1] + 2
    # The printed face uses roughly 16 px per ordinary character. Search
    # half an advance either side of the predicted edge for the best cut.
    weights = [12 if c.isdecimal() else 16 for c in text]
    if text[-1] in "。、」":
        weights[-1] = 8
    if text[0] == "「":
        weights[0] = 8
    scale = (right - left) / sum(weights)
    best = {left: (0, [left])}
    target = left
    for i, weight in enumerate(weights):
        width = weight * scale
        target += width
        candidates = [right] if i == len(text) - 1 else range(round(target) - 8, round(target) + 9)
        paths = {}
        for x in candidates:
            if not left < x <= right:
                continue
            a, b = ink[x - 1:x + 1]
            # Strongly prefer not to sever a stroke. Two occupied adjacent
            # columns with no common painted row are less costly. These are
            # fit weights only. The audited layout digest gates publication.
            cut = 200 * (a & b).bit_count() + 30 * min(a.bit_count(), b.bit_count())
            choices = [
                (cost + cut + (x - start - width) ** 2 + (x - target) ** 2 / 4, edges + [x])
                for start, (cost, edges) in best.items()
                if 6 <= x - start <= 22 and any(ink[start:x])
            ]
            if choices:
                paths[x] = min(choices)
        best = paths
    if right not in best:
        raise ValueError("unverified-effect-geometry")
    return best[right][1]


def printed_blocks(key, fields, rgba):
    blocks = []
    first = 26 if 24 <= key <= 33 else 41
    for rows, tops in _bodies(key, fields):
        if not rows or len(rows) > len(tops):
            raise ValueError("unverified-effect-rows")
        cells = []
        base = 0
        for row, top in zip(rows, tops):
            # Count dark ink in the interior only. Ignore the ornamental border.
            ink = [0] * 300
            bottom = min(top + 19, 145)
            for y in range(top, bottom):
                start = 4 * 300 * y
                for x in range(first, 282):
                    pos = start + 4 * x
                    if rgba[pos] < 115 and max(rgba[pos + 1:pos + 3]) < 115 and rgba[pos + 3] > 128:
                        ink[x] |= 1 << (y - top)
            edges = _edges(row, ink)
            for i, (a, b) in enumerate(zip(edges, edges[1:])):
                # Narrow glyphs, especially the Japanese brackets, can have a
                # large empty bearing. Leave at most two clear columns per side.
                painted = [x for x in range(a, b) if ink[x]]
                a = max(a, painted[0] - 2)
                b = min(b, painted[-1] + 3)
                cells.append(dict(char_index=base + i, left=a, top=top, right=b, bottom=bottom))
            base += len(row) + 1
        blocks.append(dict(text="\n".join(rows), cells=cells))
    return blocks
