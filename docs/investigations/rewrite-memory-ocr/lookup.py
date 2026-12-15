"""Offline text positions and aggregate scores for one OCR card."""

from bisect import bisect_right
from unicodedata import category


def validate(data):
    """Return the original transcription or raise ValueError without quoting it."""
    if type(data) is not dict or data.keys() != {"lines"}:
        raise ValueError("expected a transcription with only a lines field")
    lines = data["lines"]
    if type(lines) is not list or not lines:
        raise ValueError("expected a nonempty list of lines")

    for index, line in enumerate(lines):
        if type(line) is not dict or line.keys() != {"text", "after"}:
            raise ValueError("expected only text and after fields per line")
        text = line["text"]
        if type(text) is not str or not any(
            char.isprintable() and not char.isspace() for char in text
        ):
            raise ValueError("expected visible text on each line")
        if any(category(char) in {"Cc", "Cs", "Zl", "Zp"} for char in text):
            raise ValueError("expected single-line Unicode text without control characters")

        allowed = ("soft", "break", "uncertain") if index < len(lines) - 1 else ("end",)
        if type(line["after"]) is not str or line["after"] not in allowed:
            raise ValueError("expected an explicit boundary and end only on the final line")
    return data


class Lookup:
    """A snapshot of row and paragraph positions, indexed by Unicode code point.

    All coordinates are zero-based and identify an existing character. Spaces
    in the transcription are retained. A break or uncertain boundary starts a
    separate lookup segment. These positions do not describe pixel geometry.
    """

    def __init__(self, data):
        paragraphs = []
        row_starts = []
        row_lengths = []
        chunks = []
        offset = 0
        for line in validate(data)["lines"]:
            text = line["text"]
            row_starts.append((len(paragraphs), offset))
            row_lengths.append(len(text))
            chunks.append(text)
            offset += len(text)
            if line["after"] != "soft":
                paragraphs.append("".join(chunks))
                chunks.clear()
                offset = 0
        self._paragraphs = tuple(paragraphs)
        self._row_starts = tuple(row_starts)
        self._row_lengths = tuple(row_lengths)

    @property
    def paragraphs(self):
        """Lookup segments with each soft wrap joined without a separator."""
        return self._paragraphs

    def offset(self, row, column):
        """Map a visible row and column to a paragraph and offset."""
        _check_index(row, len(self._row_starts))
        _check_index(column, self._row_lengths[row])
        paragraph, start = self._row_starts[row]
        return paragraph, start + column

    def position(self, paragraph, offset):
        """Map a paragraph and offset back to its visible row and column."""
        _check_index(paragraph, len(self.paragraphs))
        _check_index(offset, len(self.paragraphs[paragraph]))
        row = bisect_right(self._row_starts, (paragraph, offset)) - 1
        return row, offset - self._row_starts[row][1]

    def suffix(self, row, column):
        """Return text from a visible position through the end of its segment."""
        paragraph, offset = self.offset(row, column)
        return self.paragraphs[paragraph][offset:]


def _check_index(index, length):
    if type(index) is not int or not 0 <= index < length:
        raise IndexError("expected a valid zero-based code-point position")


def _edit_counts(reference, observed):
    """Use #55 compare.py's unit costs and diagonal, deletion, insertion tie order."""
    previous = [(0, 0, j) for j in range(len(observed) + 1)]
    for i, wanted in enumerate(reference, 1):
        row = [(0, i, 0)]
        for j, actual in enumerate(observed, 1):
            sub, drop, add = previous[j - 1]
            diagonal = sub + (wanted != actual), drop, add
            sub, drop, add = previous[j]
            deletion = sub, drop + 1, add
            sub, drop, add = row[-1]
            insertion = sub, drop, add + 1
            row.append(min(diagonal, deletion, insertion, key=sum))
        previous = row
    substitutions, deletions, insertions = previous[-1]
    return {
        "reference_length": len(reference),
        "observed_length": len(observed),
        "substitutions": substitutions,
        "deletions": deletions,
        "insertions": insertions,
    }


def _lcs_prefix_lengths(reference, observed):
    """Length of the longest common row subsequence for every prefix pair."""
    lengths = [[0] * (len(observed) + 1)]
    for wanted in reference:
        previous = lengths[-1]
        row = [0]
        for j, actual in enumerate(observed):
            row.append(previous[j] + 1 if wanted == actual else max(previous[j + 1], row[-1]))
        lengths.append(row)
    return lengths


def _unambiguous_rows(reference, observed):
    """Find exact row matches shared by every longest common subsequence alignment."""
    prefix = _lcs_prefix_lengths(reference, observed)
    backward = _lcs_prefix_lengths(reference[::-1], observed[::-1])
    longest = prefix[-1][-1]
    candidates = [[] for _ in range(longest)]
    for i, wanted in enumerate(reference):
        for j, actual in enumerate(observed):
            before = prefix[i][j]
            after = backward[len(reference) - i - 1][len(observed) - j - 1]
            if wanted == actual and before + 1 + after == longest:
                candidates[before].append((i, j))
    # An alignment must use one match at each rank. A lone candidate is forced.
    return dict(pairs[0] for pairs in candidates if len(pairs) == 1)


def _join_counts(reference, observed):
    ref_rows = [line["text"] for line in reference]
    obs_rows = [line["text"] for line in observed]
    pairs = _unambiguous_rows(ref_rows, obs_rows)
    counts = {
        "compared": 0,
        "erroneous": 0,
        "missed": 0,
        "aligned_uncertain": 0,
        "reference_uncertain": sum(line["after"] == "uncertain" for line in reference),
        "observed_uncertain": sum(line["after"] == "uncertain" for line in observed),
        "reference_unaligned": len(reference) - 1,
        "observed_unaligned": len(observed) - 1,
    }
    for i, j in pairs.items():
        if pairs.get(i + 1) != j + 1:
            continue
        counts["reference_unaligned"] -= 1
        counts["observed_unaligned"] -= 1
        wanted = reference[i]["after"]
        actual = observed[j]["after"]
        if "uncertain" in (wanted, actual):
            counts["aligned_uncertain"] += 1
            continue
        counts["compared"] += 1
        counts["erroneous"] += wanted == "break" and actual == "soft"
        counts["missed"] += wanted == "soft" and actual == "break"
    return counts


def score(reference, observed):
    """Compare validated transcriptions and return JSON-serializable counts only.

    Raw edits include visual line separators. Reconstructed edits include a
    separator at each intentional break or uncertain boundary. Content edits
    omit layout separators and retain all text whitespace. Exact rows use the
    same visual row index, as in #55. Join errors require exact, unambiguous
    adjacent row matches and known labels on both sides. Rows with recognition
    errors, merges, splits or ambiguous matches can leave boundaries unaligned.
    """
    expected = Lookup(reference)
    actual = Lookup(observed)
    ref_lines = reference["lines"]
    obs_lines = observed["lines"]
    ref_rows = [line["text"] for line in ref_lines]
    obs_rows = [line["text"] for line in obs_lines]
    return {
        "raw": _edit_counts("\n".join(ref_rows), "\n".join(obs_rows)),
        "reconstructed": _edit_counts("\n".join(expected.paragraphs), "\n".join(actual.paragraphs)),
        "content": _edit_counts("".join(ref_rows), "".join(obs_rows)),
        "rows": {
            "reference": len(ref_rows),
            "observed": len(obs_rows),
            "exact_at_index": sum(wanted == seen for wanted, seen in zip(ref_rows, obs_rows)),
        },
        "joins": _join_counts(ref_lines, obs_lines),
    }
