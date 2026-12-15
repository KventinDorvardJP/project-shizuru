"""Offline #56 replay of private references and cache entries. Print counts only."""

from collections import defaultdict
import json
from pathlib import Path
import sys

from lookup import Lookup, score
from probe import IMAGES, PRIVATE, acquire, estimate, sample

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rewrite-memory"))
from compare import edits


def check_positions(data):
    lookup = Lookup(data)
    count = 0
    for i, line in enumerate(data["lines"]):
        continuation = ""
        row = i
        while data["lines"][row]["after"] == "soft":
            row += 1
            continuation += data["lines"][row]["text"]
        for j in range(len(line["text"])):
            pair = lookup.offset(i, j)
            if (lookup.position(*pair) != (i, j)
                    or lookup.suffix(i, j) != line["text"][j:] + continuation):
                raise ValueError("position did not round-trip")
            count += 1
    return count


def control(case, ref, obs):
    """Check the three query sites independently of the predicted break labels."""
    rows = [line["text"] for line in ref["lines"]]
    i, j = {"fixture": (0, 8), "f0011": (6, 31), "f0020": (2, 28)}[case]
    suffix = rows[i][j:]
    if case in ("fixture", "f0011"):
        suffix += rows[i + 1]
    lookup = Lookup(obs)
    try:
        result = lookup.suffix(i, j)
        checks = dict(length=len(result), expected=len(suffix), exact=result == suffix)
        if case == "fixture":
            checks["split_word"] = result.startswith(suffix[:6])
            checks["paragraph_stop"] = lookup.suffix(1, 8) == rows[1][-1]
        return checks
    except IndexError:
        return {"missing_position": True}


def comparable(ref, obs):
    """Match #55's whitespace policy only for this additional comparison."""
    def text(data, start):
        return "".join("".join(row["text"] for row in data["lines"][start:]).split())

    def distance(start):
        return edits(text(ref, start), text(obs, start))

    result = {"card": distance(0)}
    if ref["lines"][0]["text"] == obs["lines"][0]["text"]:
        result["body_after_exact_header"] = distance(1)
    return result


def geometry(cards, left):
    """Compare raw cell pixels across both source images, including blank slots."""
    import cv2
    import numpy as np

    patterns = defaultdict(set)
    occupied = empty = errors = mismatches = title_checks = 0
    for png, ref, obs in cards:
        image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
        title, *body = ref["lines"]
        # The last slot of the last body row is empty in both reference images.
        bottom = 54 + len(body) * 20
        blank = image[bottom - 20:bottom, 461:475].tobytes()
        for col, c in enumerate(title["text"]):
            x = 71 + 18 * col
            slot = image[18:38, x:x + 18]
            title_checks += (np.unique(slot[:, :, 2]).size == 1) == c.isspace()
        lengths = [len(title["text"])]
        for row, line in enumerate(body):
            y = 54 + row * 20
            length = 0
            for col in range(32):
                x = left + col * 14
                cell = image[y:y + 20, x:x + 14].tobytes()
                char = line["text"][col:col + 1]
                errors += (cell != blank) != bool(char)
                length += cell != blank
                if char:
                    patterns[char].add(cell)
                    occupied += 1
                else:
                    empty += 1
            lengths.append(length)
        mismatches += lengths != [len(row["text"]) for row in obs["lines"]]
    return dict(left=left, reference_cells=occupied, unused=empty, occupancy_errors=errors,
                codes=len(patterns), patches=len(set().union(*patterns.values())),
                codes_with_multiple_patches=sum(len(p) > 1 for p in patterns.values()),
                title_space_checks=int(title_checks), cards_with_row_length_mismatch=mismatches)


def main():
    cards = []
    for case in IMAGES:
        png, ref = sample(case)
        obs, stats, _ = acquire(png, PRIVATE / "cache")
        report = dict(case=case, original=stats, estimated_original_usd=estimate(stats),
                      scores=score(ref, obs), round_trips=check_positions(obs),
                      suffix=control(case, ref, obs))
        if case != "fixture":
            cards.append((png, ref, obs))
            report["edits_55"] = comparable(ref, obs)
            # Positional audit for these cards only. Review the rows before attributing
            # labels. Equal lengths alone cannot prove correspondence.
            if [len(r["text"]) for r in ref["lines"]] == [len(r["text"]) for r in obs["lines"]]:
                report["label_differences"] = [
                    (i, a["after"], b["after"]) for i, (a, b) in
                    enumerate(zip(ref["lines"], obs["lines"])) if a["after"] != b["after"]]
                report["soft_before_unused_slots"] = [
                    i for i, r in enumerate(obs["lines"]) if i and r["after"] == "soft"
                    and len(r["text"]) < 32]
        print(json.dumps(report))
    for left in (27, 26, 28):
        print(json.dumps(geometry(cards, left)))


if __name__ == "__main__":
    main()
