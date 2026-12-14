"""Read-only ED83 research adapter. Put the pinned Decompiler2 on PYTHONPATH."""

from functools import cached_property
from pathlib import Path
import sys

from Falcom import ED83
from Common import fileio, log
from Assembler import Disassembler, DisasmContext

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shizuru.engines.phyre.sen3.sen3_correspondence import Alignment, Function
from shizuru.engines.phyre.sen3.sen3_localization_pages import PREFIX, Unsupported, correspondence, pages, voice_sequence
from shizuru.engines.phyre.sen3.sen3_script import Script as ScriptBytes, digest

# The library's DEBUG output can contain script and function names.
log.disabled = True


class Script(ScriptBytes):
    def __init__(self, path):
        super().__init__(path.read_bytes())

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
        stream = fileio.FileStream(self.data, encoding="utf8")
        reader = Reader(stream)
        ctx = DisasmContext(stream)

        def decode(pc, _end):
            stream.Position = pc
            reader.edges = []
            inst = reader.disasmInstruction(ctx)
            return stream.Position, tuple(reader.edges), bool(inst.flags.endBlock)

        return super().function(index, decode)


class Reader(Disassembler):
    def __init__(self, stream):
        super().__init__(ED83.ScenaOpTable)
        self.stream = stream
        self.edges = []

    def addBranch(self, offset):
        self.edges.append((self.stream.Position - 4, offset))
        return self.createCodeBlock(offset)
