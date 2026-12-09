"""Read-only ED83 research adapter. Put the pinned Decompiler2 on PYTHONPATH."""

from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property, lru_cache
from hashlib import sha256
import struct

from Falcom import ED83
from Common import fileio, log
from Assembler import Disassembler, DisasmContext

# The library's DEBUG output can contain script and function names.
log.disabled = True
PREFIX = {0x22: 3, 0x24: 7}


def digest(data):
    return sha256(data).hexdigest()


class Unsupported(ValueError):
    pass


class Script:
    def __init__(self, path):
        self.data = data = path.read_bytes()
        if len(data) < 32:
            raise Unsupported("short header")
        h, name, table, size, names, n, end, magic = struct.unpack_from("<8I", data)
        if (h != 32 or magic != 0xABCDEF00 or size != 4 * n or
                not (h <= name < table <= table + size <= names <= names + 2*n <= end <= len(data))):
            raise Unsupported("header")
        self.header_hash = digest(data[:end])
        self.name = data[name:data.index(0, name, table)]
        self.starts = struct.unpack_from(f"<{n}I", data, table)
        if sorted(set(self.starts)) != list(self.starts) or any(x < end or x >= len(data) for x in self.starts):
            raise Unsupported("function extents")
        pointers = struct.unpack_from(f"<{n}H", data, names)
        if any(p < names + 2*n or p >= end for p in pointers):
            raise Unsupported("function names")
        self.names = [data[p:data.index(0, p, end)] for p in pointers]

    def containing(self, pc):
        i = bisect_right(self.starts, pc) - 1
        if i < 0 or pc >= len(self.data):
            raise Unsupported("offset outside function table")
        return i

    @cached_property
    def named_code(self):
        parser = ED83.Parser.ScenaParser(None)
        parser.functionNameMap = {n.decode("utf8"): True for n in self.names}
        indices = set()
        for i, name in enumerate(self.names):
            if not name or name.startswith(b"_"):
                continue
            if parser.getFunctionType(name.decode("utf8")) == ED83.Parser.ScenaFunctionType.Code:
                indices.add(i)
        return indices

    def function(self, index):
        start = self.starts[index]
        end = self.starts[index+1] if index+1 < len(self.starts) else len(self.data)
        stream = fileio.FileStream(self.data, encoding="utf8")
        reader = Reader(stream)
        ctx = DisasmContext(stream)
        pending = [start]
        seen = {}
        while pending:
            pc = pending.pop()
            while pc not in seen:
                if not start <= pc < end:
                    raise Unsupported("control flow leaves function")
                stream.Position = pc
                reader.edges = []
                inst = reader.disasmInstruction(ctx)
                stop = stream.Position
                if not pc < stop <= end:
                    raise Unsupported("instruction extent")
                edges = tuple(reader.edges)
                raw = self.data[pc:stop]
                if any(not 0 <= pos-pc <= len(raw)-4 or
                       struct.unpack_from("<I", raw, pos-pc)[0] != target for pos, target in edges):
                    raise Unsupported("branch operand")
                seen[pc] = (raw, edges, bool(inst.flags.endBlock))
                pending.extend(target for _, target in edges)
                if inst.flags.endBlock:
                    break
                pc = stop
        pcs = sorted(seen)
        leaders = {start}
        for pc, (raw, edges, terminal) in seen.items():
            leaders.update(target for _, target in edges)
            if (edges or terminal) and pc + len(raw) in seen:
                leaders.add(pc + len(raw))
        leaders = sorted(leaders)
        labels = {pos: i for i, pos in enumerate(leaders)}
        blocks = [[] for _ in leaders]
        graph = []
        talks = {}
        for i, pc in enumerate(pcs):
            raw, edges, terminal = seen[pc]
            if i+1 < len(pcs) and pc + len(raw) > pcs[i+1]:
                raise Unsupported("overlapping instruction")
            block = bisect_right(leaders, pc) - 1
            key = block, len(blocks[block])
            fixed = bytearray(raw)
            for pos, target in edges:
                struct.pack_into("<I", fixed, pos-pc, labels[target])
            if raw[0] in PREFIX:
                talks[key] = (pc, raw)
                fixed = raw[:PREFIX[raw[0]]]
            elif raw[0] == 0x27:
                # SetChrName(string, word). Preserve the trailing character argument.
                term = raw.index(0, 1)
                if len(raw) != term + 3:
                    raise Unsupported("name operand")
                fixed = raw[:1] + raw[term:]
            elif raw[0] == 0x1d:
                # CreateChr(character, model, display name, monster ID, ...).
                left = raw.index(0, 3) + 1
                right = raw.index(0, left)
                fixed = raw[:left] + raw[right:]
            token = (bytes(fixed), tuple(pos-pc for pos, _ in edges))
            blocks[block].append(token)
            if terminal or edges or pc + len(raw) in labels:
                fallthrough = None if terminal else labels[pc + len(raw)]
                # Bind the actual branch predicates, switch cases and ordered targets.
                graph.append((token if edges or terminal else None, fallthrough))
        if len(graph) != len(blocks):
            raise Unsupported("incomplete blocks")
        return Function(blocks, graph, talks)


@dataclass
class Function:
    blocks: list
    graph: list
    talks: dict

    @cached_property
    def voice_counts(self):
        counts = defaultdict(Counter)
        for (block, _), (_, raw) in self.talks.items():
            prefix = raw[:PREFIX[raw[0]]]
            counts[block, prefix][voice_sequence(raw)] += 1
        return counts


class Alignment:
    def __init__(self, jp, en):
        self.jp, self.en = jp, en
        self.same_graph = jp.graph == en.graph
        self.whole = self.same_graph and jp.blocks == en.blocks
        self.verified = {i for i, (a, b) in enumerate(zip(jp.blocks, en.blocks)) if a == b}

    def counterpart(self, key):
        if not self.same_graph:
            return None, "control-flow-differs"
        block, _ = key
        if block not in self.verified:
            return None, "target-block-differs"
        _, raw = self.jp.talks[key]
        target = self.en.talks[key]
        voice, other = voice_sequence(raw), voice_sequence(target[1])
        if voice is not None and other is not None and voice != other:
            return None, "voice-sequence-conflict"
        group = block, raw[:PREFIX[raw[0]]]
        counts = self.jp.voice_counts[group]
        if counts.total() > 1:
            en_counts = self.en.voice_counts[group]
            if (not voice or not all(voice) or voice != other or None in counts or None in en_counts
                    or counts[voice] != 1 or en_counts[voice] != 1):
                return None, "indistinguishable-command"
        return target, "whole-function" if self.whole else "verified-block"


class Reader(Disassembler):
    def __init__(self, stream):
        super().__init__(ED83.ScenaOpTable)
        self.stream = stream
        self.edges = []

    def addBranch(self, offset):
        self.edges.append((self.stream.Position - 4, offset))
        return self.createCodeBlock(offset)


@dataclass
class Page:
    start: int
    end: int
    text: str
    voices: tuple
    leading_voice: bool


@lru_cache(maxsize=1024)
def pages(record):
    """Narrow, independently bounded page reader. Preserve printable control strings."""
    raw = record[PREFIX[record[0]]:]
    result = []
    start = pos = 0
    text = bytearray()
    voices = []
    while pos < len(raw):
        byte = raw[pos]
        pos += 1
        if byte >= 0x20:
            text.append(byte)
        elif byte == 1:
            text.extend(b"\n")
        elif byte == 0x11 and pos + 4 <= len(raw):
            voices.append(int.from_bytes(raw[pos:pos+4], "little"))
            pos += 4
        elif byte == 0x0b:
            continue
        elif byte == 2 and text.strip():
            result.append(Page(start, pos, text.decode("utf8"), tuple(voices), raw[start] == 0x11))
            if raw[pos:] == b"\0":
                return result
            if raw[pos:pos+1] != b"\x03":
                raise Unsupported("page delimiter")
            pos += 1
            start, text, voices = pos, bytearray(), []
        else:
            raise Unsupported("page-form-outside-reader")
    raise Unsupported("unterminated page")


def voice_sequence(record):
    try:
        return tuple(v for page in pages(record) for v in page.voices)
    except (Unsupported, UnicodeDecodeError):
        return None


def correspondence(jp, en, page):
    if len(jp) == len(en) == 1:
        if jp[0].voices != en[0].voices:
            return None, "voice-disagrees"
        return 0, "single"
    keys = [p.voices for p in jp]
    english = [p.voices for p in en]
    key = keys[page]
    if (len(key) == 1 and key[0] and Counter(keys)[key] == Counter(english)[key] == 1
            and keys == english and jp[page].leading_voice and en[page].leading_voice):
        return english.index(key), "anchored"
    return None, "record-only"
