"""Localize a native CS3 lookup projection in Windows OCR word rectangles."""

import math
import unicodedata as ud
from dataclasses import dataclass

from .sen3_positioning import CharacterCell


def key(char):
    # Punctuation and spacing contribute physical advances but provide weak anchors.
    normal = ud.normalize("NFKC", char)
    return normal if len(normal) == 1 and ud.category(normal)[0] in "LN" else ""


def japanese(char):
    return ("\u3041" <= char <= "\u30ff" or "\u3400" <= char <= "\u9fff" or
            "\U00020000" <= char <= "\U000323af")


def source_rows(text, indices):
    rows = [[]]
    for char, index in zip(text, indices, strict=True):
        if char == "\n":
            rows.append([])
        elif token := key(char):
            rows[-1].append((token, index))
    return [row for row in rows if row]


def align_row(tokens, rows, spend):
    """Return exact matches on a unique best bounded edit path into one authored row."""
    length = len(tokens)
    if not 3 <= length <= 160 or sum(map(japanese, tokens)) < 3:
        return None
    limit = min(2, length // 6)
    candidates = []
    recognized = "".join(tokens)
    for row in rows:
        # For exact-only rows, use the same substring operation as the reference.
        native = "".join(token for token, _ in row)
        first = native.find(recognized)
        if first >= 0:
            pairs = [(i, row[first + i][1]) for i in range(length)]
            candidates.append((0, native.find(recognized, first + 1) < 0, pairs))
    if candidates or not limit:
        return candidates[0][2] if len(candidates) == 1 and candidates[0][1] else None

    seeds = [recognized[i * length // (limit + 1):(i + 1) * length // (limit + 1)] for i in range(limit + 1)]
    for row in rows:
        native = "".join(token for token, _ in row)
        if len(row) < length - limit or not any(seed in native for seed in seeds):
            continue
        if not spend(length * len(row)):
            return None
        # Free source prefix/suffix permits wrapping and progressive reveal. Count
        # optimal paths so repeats and equivalent insert/delete placements abstain.
        costs = [[0] * (len(row) + 1)]
        ways = [[1] * (len(row) + 1)]
        parents = [[]]
        for i, token in enumerate(tokens, 1):
            costs.append([i])
            ways.append([1])
            parents.append([(i - 1, 0)])
            for j, (source, _) in enumerate(row, 1):
                choices = ((i - 1, j - 1, token != source), (i - 1, j, 1), (i, j - 1, 1))
                best = min(costs[a][b] + change for a, b, change in choices)
                paths = [(a, b) for a, b, change in choices if costs[a][b] + change == best]
                costs[i].append(best)
                ways[i].append(min(2, sum(ways[a][b] for a, b in paths)))
                parents[i].append(paths[0])
        best = min(costs[-1])
        if best > limit:
            continue
        ends = [j for j, cost in enumerate(costs[-1]) if cost == best]
        i, j = length, ends[0]
        unique = len(ends) == 1 and ways[i][j] == 1
        pairs = []
        while i:
            a, b = parents[i][j]
            if a == i - 1 and b == j - 1 and tokens[a] == row[b][0]:
                pairs.append((a, row[b][1]))
            i, j = a, b
        candidates.append((best, unique, pairs[::-1]))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    cost, unique, pairs = candidates[0]
    if (not unique or (len(candidates) > 1 and candidates[1][0] == cost) or
            sum(japanese(tokens[i]) for i, _ in pairs) < 3):
        return None
    return pairs


@dataclass(frozen=True)
class Word:
    text: str
    left: float
    top: float
    width: float
    height: float

    @property
    def baseline(self):
        return self.top + self.height

    def atoms(self):
        # Windows reports word extents. Grouped boxes anchor the row but supply
        # no measured boundary for an individual scalar.
        box = (self.left, self.top, self.width, self.height) if len(self.text) == 1 else None
        return [(token, box) for char in self.text if (token := key(char))]


def pixel_cell(box, index, width, height, cosine, sine):
    left, top, w, h = box
    points = []
    for x, y in ((left, top), (left + w, top), (left, top + h), (left + w, top + h)):
        dx, dy = x - width / 2, y - height / 2
        points.append((width / 2 + cosine * dx - sine * dy, height / 2 + sine * dx + cosine * dy))
    xs, ys = zip(*points)
    if min(xs) < 0 or max(xs) > width or min(ys) < 0 or max(ys) > height:
        return None
    return CharacterCell(index, min(xs) * 1920 / width, min(ys) * 1080 / height,
                         max(xs) * 1920 / width, max(ys) * 1080 / height)


def localize(text, indices, recognition, width, height):
    """Return proven capture indices and partial physical geometry, plus a decision."""
    angle = recognition.get("angle")
    angle = 0 if angle is None else angle
    lines = recognition["lines"]
    if not math.isfinite(angle) or abs(angle) > 12:
        return [], {"state": "unsupported-angle"}
    if len(text) > 512 or len(lines) > 96 or any(len(line) > 160 for line in lines):
        return [], {"state": "alignment-budget"}
    theta = math.radians(angle)
    rows = source_rows(text, indices)
    remaining = 64_000
    budget_exhausted = False

    def spend(count):
        nonlocal remaining, budget_exhausted
        if count > remaining:
            budget_exhausted = True
            return False
        remaining -= count
        return True

    matches = []
    for line in lines:
        words = sorted((Word(*word) for word in line), key=lambda word: word.left)
        if not words or any(not w.text or len(w.text) > 160 or
                            not all(map(math.isfinite, (w.left, w.top, w.width, w.height))) or
                            w.width <= 0 or w.height <= 0 for w in words):
            continue
        largest = max(words, key=lambda w: w.height)
        # Reject annotation-sized words clearly above the body baseline. Keep
        # small kana on the baseline, even when Windows groups ruby into the row.
        body = [w for w in words if w.height >= largest.height * .65 or
                w.baseline >= largest.baseline - largest.height * .30]
        if any(abs(w.baseline - largest.baseline) > largest.height * .55 for w in body):
            continue
        atoms = [atom for word in body for atom in word.atoms()]
        pairs = align_row([token for token, _ in atoms], rows, spend)
        if not pairs:
            continue
        cells = [cell for i, index in pairs if (box := atoms[i][1]) is not None
                 if (cell := pixel_cell(box, index, width, height, math.cos(theta), math.sin(theta))) is not None]
        matches.append((pairs[0][1], pairs[-1][1], largest.top, largest.height, cells))

    cells = []
    conflicts = 0
    for match in matches:
        start, end, top, line_height, found = match
        if any(other is not match and (other[0] <= end and other[1] >= start or
                (other[0] < start and other[2] > top - line_height * .45) or
                (other[0] > start and other[2] < top + line_height * .45)) for other in matches):
            conflicts += 1
        else:
            cells.extend(found)
    cells.sort(key=lambda cell: cell.char_index)
    return cells, {"state": "localized" if cells else "ambiguous-rows" if conflicts else "no-reliable-match",
                   "recognized_rows": len(lines), "matched_rows": len(matches) - conflicts,
                   "conflicting_rows": conflicts, "projected_tokens": sum(map(len, rows)),
                   "alignment_budget_exhausted": budget_exhausted}
