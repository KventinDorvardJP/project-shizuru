"""Bounded #53 source audit. Output is numeric/structural only, never script lines."""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path, PureWindowsPath

from siglus_ssu import common, pck
from shizuru.engines.siglus.rewrite.english_format import Record

from storage import Lookup
from study import connect, english, identity, provenance, records


# Representative JP PCs: local controls, narration, voice endpoints, edited
# waits, duplicate bodies, multi-record groups and losses relative to #52.
SAMPLE = {
    17: (129934, 130245),
    20: (24647, 93435, 168917, 170061),
    69: (14372, 25150, 184486, 220730, 221062, 427851, 523214, 523463, 619140,
         832594, 1186902, 1190192),
    72: (81604, 82494, 143970, 686192),
    84: (131809,),
    85: (13447, 203703, 439055, 585810),
}


def scripts(package):
    result = {}
    for filename, _, _, data in pck._pck_original_source_entries(package._blob, package.header):
        path = PureWindowsPath(filename)
        if path.suffix.lower() == ".ss" and path.stem in package.slots:
            slot = package.slots[path.stem]
            if slot in result:
                raise ValueError("duplicate source")
            result[slot] = data
    return result


class Evidence:
    def __init__(self, package, slot, source):
        self.lines = common.decode_text_auto(source, stop_at_dos_eof=True, allow_invalid=True)[0].splitlines()
        self.scene = package.scene(slot)
        self.by_line = defaultdict(list)
        self.by_pc = {}
        for record in records(self.scene):
            self.by_line[record.line].append(record.pc)
            self.by_pc[record.pc] = record
        self.voices = defaultdict(list)
        for statement in self.scene.statements:
            if statement.voice_args:
                self.voices[statement.line].append(statement.voice_args)
        self.voiced_lines = sorted(self.voices)
        self.text_lines = sorted(self.by_line)

    def check(self, members):
        # Check the complete authored line, not just presence somewhere in the file.
        record = self.by_pc[members[0]["pc"]]
        line = record.line
        if self.by_line[line] != [m["pc"] for m in members]:
            raise ValueError("not a complete text line")
        raw = self.lines[line - 1]
        if raw.lstrip().startswith("//"):
            raise ValueError("inactive line")
        offset = 0
        for member in members:
            item = self.by_pc[member["pc"]]
            if item != Record(**member):
                raise ValueError("incorrect span")
            text = self.scene.literal(item)
            escaped = text.replace("\\", "\\\\").replace('"', '\\"')
            pos = raw.find(escaped, offset)
            if pos < 0:
                pos = raw.index(text, offset)
                offset = pos + len(text)
            else:
                offset = pos + len(escaped)
        # Compare the suffix after the last literal. A trailing source comment
        # can follow R. A slash pair inside a literal is not a comment here.
        if not raw[offset:].partition("//")[0].rstrip().endswith("R"):
            raise ValueError("check trailing source")
        return line

    def voice_context(self, line):
        """Independent of the aligner's control anchors. Compare whole voice intervals."""
        if line in self.voices:
            return self.voices[line], 0, 0
        i = bisect_left(self.voiced_lines, line)
        if not 0 < i < len(self.voiced_lines):
            return None
        a, b = self.voiced_lines[i - 1:i + 1]
        rank = bisect_left(self.text_lines, line)
        return ((self.voices[a], self.voices[b]), rank - bisect_left(self.text_lines, a),
                bisect_left(self.text_lines, b) - rank)

    def layout(self, line):
        # Independently compare raw intervening code, blank lines and comments.
        # Collapse each text-bearing line to one marker, regardless of record count.
        i = bisect_left(self.voiced_lines, line)
        a, b = self.voiced_lines[i - 1:i + 1]
        return (line - a, [None if n in self.by_line else self.lines[n - 1]
                           for n in range(a + 1, b)])


def extensions(db):
    # One-to-one proposals outside evaluation. No source body is used to choose a link.
    by_slot = defaultdict(list)
    for slot, pc in db.execute("""
        SELECT j.jp_slot, j.pc FROM jp_record j JOIN relation r USING(jp_slot,relation_id)
        LEFT JOIN baseline b ON b.jp_slot=j.jp_slot AND b.jp_pc=j.pc
        WHERE r.kind='one-to-one' AND b.jp_pc IS NULL ORDER BY j.jp_slot, j.pc
    """):
        by_slot[slot].append(pc)
    return by_slot


def audit(db, reader, expand):
    index = Lookup(db, provenance("full"), reader)
    if not index.compatible:
        raise ValueError("rebuild the full database")
    jp, en = scripts(reader.jp), scripts(reader.en)
    counts = Counter()
    for slot, pcs in (extensions(db) if expand else SAMPLE).items():
        peer = reader.en.slots[reader.jp.names[slot]]
        a, b = Evidence(reader.jp, slot, jp[slot]), Evidence(reader.en, peer, en[peer])
        for pc in pcs:
            row = index.inspect(slot, pc)
            group = row["relation"]
            if not group["en"]:
                label, targets = "withheld", [row["baseline"]["en"]]
            else:
                label = "retained" if row["baseline"] else "new"
                targets = group["en"]
            if expand:
                # Focus the stress test on the plausible single-literal subset.
                if not english._valid(identity(reader, a.scene, a.by_pc[pc])):
                    continue
                x = english._page_context(a.scene, a.scene.by_pc[pc])
                y = english._page_context(b.scene, b.scene.by_pc[targets[0]["pc"]])
                if not x or x != y or x.preceding_call is not None:
                    continue
                label = "voice" if x.voice_args else "named" if x.speaker else "unnamed"
            try:
                left, right = a.check(group["jp"]), b.check(targets)
            except ValueError:
                if not expand:
                    raise
                counts[label, "source-review"] += 1
                print("source-review", slot, pc, peer, targets[0]["pc"])
                continue
            va, vb = a.voice_context(left), b.voice_context(right)
            if not va or not vb:
                context = "no-bracket"
            elif va != vb:
                context = "different-bracket" if va[0] != vb[0] else "different-rank"
            elif left in a.voices:
                context = "same-voice"
            elif a.layout(left) == b.layout(right):
                context = "same-bracket-rank-layout"
            else:
                context = "same-bracket-rank-edited-layout"
            counts[label, context] += 1
            if not expand:
                print(slot, pc, left, peer, targets[0]["pc"], right, label, group["method"], context)
    for key, value in sorted(counts.items()):
        print(*key, value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--extensions", action="store_true")
    args = parser.parse_args()
    with closing(connect("full")) as db:
        audit(db, english.open_official_english(args.game / "SiglusEngine.exe"), args.extensions)
