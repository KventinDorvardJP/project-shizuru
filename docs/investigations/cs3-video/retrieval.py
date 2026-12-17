"""Offline #64 probe. Reconstruct installed candidates, never a live script identity."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import re
import unicodedata

from shizuru.engines.phyre.sen3 import sen3_localization as local
from shizuru.engines.phyre.sen3.sen3_localization_pages import read_pages


@dataclass(frozen=True, slots=True)
class Page:
    key: str
    text: str  # Original body glyphs and authored newlines after presentation commands.
    source: local.Source
    raw: str  # Narrow reader projection, including printable markup.


# Conservative subset of the printable forms in sen3.js and overlay/surface.js.
# Retain the ruby base, discard only the reading. Withhold unresolved markup.
COMMAND = re.compile(
    r"#[0-9]+R[^#\r\n]+#|"
    r"#(?:[EeMBH]_[0-9A-Z]|[EeMBH]\[[0-9A-Z]+\]|[0-9]*[CcFKkPSsTUW])(?![a-zA-Z0-9_\[\]])"
)


def project(raw):
    return COMMAND.sub("", raw).replace(r"\n", "\n")


# Extra vetoes only. A byte shape alone cannot qualify a command or an English
# counterpart. Look outside indexed commands for narrow Talk/ChrTalk frames.
SHAPE = re.compile(
    rb'(?:\x22..|\x24.{6})(?:[\x20-\xff\x01\x0b]|\x11.{4}|\x02\x03)++\x02\x00',
    re.DOTALL,
)


def installed(reader, counts):
    for resource, (size, digest, _, _, commands) in reader._resources.items():
        path, _ = local.resource_paths(reader.game, resource)
        jp, _ = local.read_snapshot(path, local.RESOURCE_LIMIT, "installed-resource")
        if len(jp) != size or sha256(jp).hexdigest() != digest:
            raise local.Unavailable("installed-resource-fingerprint")
        remaining = bytearray(jp)
        for address, (length, _, _, _, mappings) in commands.items():
            pc = int(address)
            if jp[pc] not in local.PREFIX:
                raise local.Unavailable("opcode-mismatch")
            parsed = read_pages(jp[pc:pc + length])
            if not parsed:
                counts["unsupported_commands"] += 1
                continue
            remaining[pc:pc + length] = bytes(length)
            counts["mapped"] += len(mappings)
            for p in parsed:
                counts["parsed"] += 1
                body = project(p.text)
                if "#" in body or "\\" in body or not all(row.strip() for row in body.split("\n")):
                    counts["unsupported_projection"] += 1
                    yield body
                    continue
                source = local.Source(f"data/scripts/{resource}", local.IMAGE_SHA256, digest,
                                      size, pc, jp[pc], p.start, p.end, 2)
                yield Page(f"{resource}:{pc}:{p.start}-{p.end}", body, source, p.text)
        for hit in SHAPE.finditer(remaining):
            for p in read_pages(hit.group()) or ():
                counts["unqualified_shapes"] += 1
                yield project(p.text)


def fold(text):
    return "".join(unicodedata.normalize("NFKC", text).split())


def tokens(text):
    return "".join(c for c in fold(text) if c.isalnum())


def grams(s):
    return (s[i:i + 3] for i in range(len(s) - 2))


def distance(query, source, *, fragment=False):
    """Levenshtein. Free source ends only for competing fragment vetoes."""
    if query == source or (fragment and query in source):
        return 0
    previous = [0] * (len(source) + 1) if fragment else list(range(len(source) + 1))
    for i, a in enumerate(query, 1):
        costs = [i]
        for j, b in enumerate(source):
            costs.append(min(previous[j] + (a != b), previous[j + 1] + 1, costs[j] + 1))
        previous = costs
    return min(previous) if fragment else previous[-1]


def complete(rows, page, budget):
    lines = page.text.split("\n")
    if len(rows) != len(lines):
        return False
    for row, line in zip(rows, lines):
        seen, expected = fold(row), fold(line)
        if seen == expected:
            continue
        a, b = tokens(seen), tokens(expected)
        if not a or not b or expected.startswith(seen) or (b.startswith(a) and a != b):
            return False
        # Require both lexical ends. A dropped final word or a whole missing line
        # must not be repaired with the rest of the installed page.
        if a[0] != b[0] or a[-1] != b[-1]:
            return False
        if not expected[-1].isalnum() and seen[-1].isalnum():
            return False
        budget -= distance(a, b)
        if budget < 0:
            return False
    return True


class Search:
    def __init__(self, game, index):
        self.reader = local.OfficialEnglishReader(game, index)
        self.counts = Counter()
        self._build(installed(self.reader, self.counts))

    def _build(self, items):
        pages, guards = [], []
        for item in items:
            if isinstance(item, Page):
                pages.append(item)
            else:
                guards.append(item)
        self.pages = tuple(pages)
        self._keys = [tokens(page.text) for page in pages] + [tokens(s) for s in guards]
        self._postings = defaultdict(list)
        for i, key in enumerate(self._keys):
            for gram in set(grams(key)):
                self._postings[gram].append(i)

    def _votes(self, query):
        votes = Counter()
        for gram in grams(query):
            votes.update(self._postings.get(gram, ()))
        return votes

    def candidates(self, rows):
        """Ranked diagnostic list only. Never display these fragment hits."""
        query = tokens("".join(rows))
        return [self.pages[i] for i, _ in self._votes(query).most_common() if i < len(self.pages)]

    def match(self, rows):
        """Supply stable body rows only. Returns at most one installed hypothesis."""
        query = tokens("".join(rows))
        if len(query) < 6 or not re.search(r"[ぁ-ヿ㐀-鿿]", query):
            return None
        budget = len(query) // 6
        # Each edit can disrupt at most three query windows. Count each query
        # position, even repeated grams. No top-k truncation before ambiguity checks.
        floor = len(query) - 2 - 3 * budget
        hit = None
        for i, votes in self._votes(query).items():
            if votes < floor or len(self._keys[i]) < len(query) - budget:
                continue
            if distance(query, self._keys[i], fragment=True) > budget:
                continue
            if hit is not None or i >= len(self.pages):
                return None
            hit = self.pages[i]
            if not complete(rows, hit, budget):
                return None
        return hit

    def english(self, page):
        """Ask the reader about this installed span, preserving its method and source."""
        s = page.source
        _, _, family, _, filename = s.filename.split("/")
        result = self.reader.lookup(dict(
            family=family, filename=filename, executable_sha256=s.executable_sha256,
            resource_sha256=s.resource_sha256, resource_size=s.resource_size, pc=s.pc,
            opcode=s.opcode, page_start=s.page_start, page_end=s.page_end, page_boundary=s.page_boundary,
        ))
        return result if isinstance(result, local.OfficialPage) else None
