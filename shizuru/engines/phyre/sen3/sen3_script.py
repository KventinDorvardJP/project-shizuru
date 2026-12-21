"""Shared CS3 script structure and bounded reachable instruction walk."""

from bisect import bisect_right
from hashlib import sha256
import struct

from .sen3_correspondence import Function
from .sen3_localization_pages import PREFIX, Unsupported


DATA_NAMES = frozenset({
    b"ActionTable", b"WeaponAttTable", b"BreakTable", b"AlgoTable", b"SummonTable", b"AddCollision",
    b"PartTable", b"ReactionTable", b"AnimeClipTable", b"FieldMonsterData", b"FieldFollowData", b"ShinigPomBtlset",
})


def code_name(name):
    return name and not name.startswith((b"_", b"BTLSET", b"FC_auto")) and name not in DATA_NAMES


def digest(data):
    return sha256(data).hexdigest()


class Script:
    def __init__(self, data):
        self.data = data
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

    def function(self, index, decoder):
        start = self.starts[index]
        end = self.starts[index+1] if index+1 < len(self.starts) else len(self.data)
        pending = [start]
        seen = {}
        while pending:
            pc = pending.pop()
            while pc not in seen:
                if not start <= pc < end:
                    raise Unsupported("control flow leaves function")
                stop, edges, terminal = decoder(pc, end)
                if not pc < stop <= end:
                    raise Unsupported("instruction extent")
                raw = self.data[pc:stop]
                if any(not 0 <= pos-pc <= len(raw)-4 or
                       struct.unpack_from("<I", raw, pos-pc)[0] != target for pos, target in edges):
                    raise Unsupported("branch operand")
                seen[pc] = (raw, edges, terminal)
                pending.extend(target for _, target in edges)
                if terminal:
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
