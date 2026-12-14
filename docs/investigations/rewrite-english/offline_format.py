"""Read the #51 archive pair with the pinned, in-memory siglus-ssu reader."""

from collections import Counter
from dataclasses import dataclass, field
from hashlib import blake2b, sha256
from pathlib import Path
from struct import pack, unpack_from


PINNED_READER = "0.5.10"


class StudyError(ValueError):
    pass


@dataclass(frozen=True)
class Record:
    scene: int
    pc: int
    string_id: int | None
    read_flag: int
    line: int
    offset: int | None
    units: int | None


@dataclass(frozen=True)
class Statement:
    line: int
    shape: bytes = field(repr=False)
    effects: tuple[str, ...]
    records: tuple[Record, ...] = ()
    entry: bool = False
    literal: bool = False
    wait: bool = False
    speaker: int | None = None
    voice_args: tuple[int, ...] = ()

    @property
    def voice(self):
        return self.voice_args[0] if self.voice_args else None


@dataclass
class Scene:
    data: bytes = field(repr=False)
    code: bytes = field(repr=False)
    flow: tuple
    strings: list[str] = field(repr=False)
    statements: tuple[Statement, ...] = field(repr=False)
    by_pc: dict[int, int] = field(init=False, repr=False)
    voices: Counter = field(init=False, repr=False)

    def __post_init__(self):
        self.by_pc = {
            record.pc: i for i, item in enumerate(self.statements) for record in item.records
        }
        self.voices = Counter(item.voice for item in self.statements if item.voice is not None)


class Package:
    """An immutable snapshot of the original compressed archive."""

    def __init__(self, path: Path, expected_digest: str):
        try:
            from siglus_ssu import const, package_version
            from siglus_ssu import common, dat, pck
        except ImportError as exc:
            raise StudyError(f"siglus-ssu {PINNED_READER} is required") from exc
        if (
            package_version() != PINNED_READER
            or const.CONST_PROFILE != 0
            or common.scene_string_xor_key(1) != 0x7087
        ):
            raise StudyError(f"expected siglus-ssu {PINNED_READER}, profile 0")
        self._common, self._dat, self._pck = common, dat, pck
        self._blob = path.read_bytes()
        self.sha256 = sha256(self._blob).hexdigest()
        if self.sha256 != expected_digest:
            raise StudyError("archive does not match the expected #51 fingerprint")
        self.size = len(self._blob)
        self.prefix_sha256 = sha256(self._blob[:0x3B44]).hexdigest()
        self.header = common.parse_i32_header(self._blob, const.PACK_HDR_FIELDS, const.PACK_HDR_SIZE)
        names, self._entries, _ = pck._read_pck_scene_directory(self._blob, self.header, "")
        self.slots = {name: i for i, name in enumerate(names)}
        if len(self.slots) != len(names):
            raise StudyError("ambiguous scene names")
        self.names = tuple(names)
        self._context = pck._build_disam_pack_context(self._blob, hdr=self.header, scene_names=names)
        self._key = self._embedded_key()

    def _embedded_key(self):
        if not self.header["scn_data_exe_angou_mod"]:
            return b""
        # The CLI and automatic key resolver log key material. Restrict reads to
        # the archive's own key entries and use only the silent decoding helpers.
        keys = set()
        for _, raw, is_angou in self._pck.iter_pck_key_items(self._blob, self.header):
            if is_angou:
                try:
                    line = self._common.decode_angou_first_line(raw)
                except UnicodeError:
                    continue
                key = self._common.angou_to_exe_el(line)
            else:
                key = self._common.decode_exe_el_key(raw)
            candidate = self._decode(0, key) if key else None
            if candidate and self._dat.scn_structure_valid(candidate):
                keys.add(key)
        if len(keys) != 1:
            raise StudyError("archive has no unique validated embedded key")
        return keys.pop()

    def _decode(self, slot, key):
        offset, length = self._entries[slot]
        start = self.header["scn_data_list_ofs"] + offset
        return self._pck._decode_scene_blob(self._blob[start:start + length], self.header, key)

    def decoded(self, slot: int) -> bytes:
        if not 0 <= slot < len(self.names):
            raise StudyError("scene slot is out of range")
        data = self._decode(slot, self._key)
        if not data or not self._dat.scn_structure_valid(data):
            raise StudyError("invalid decoded scene data")
        return data

    def scene(self, slot: int) -> Scene:
        data = self.decoded(slot)
        parsed = self._dat.dat_disassembly_bundle(
            data, pack_context=self._context, emit_text=False, validated=True
        )
        if not parsed or not parsed["complete"]:
            raise StudyError("incomplete scene disassembly")
        header, meta = parsed["header"], parsed["meta"]
        start = header["scn_ofs"]
        code = data[start:start + header["scn_size"]]
        labels = tuple(parsed["label_list"])
        z_labels = tuple(parsed["z_label_list"])
        commands = tuple(meta["cmd_label_list"])
        entries = set(labels + z_labels).union(offset for _, offset in commands)
        statements = _statements(slot, code, parsed["trace"], parsed["str_list"], meta, entries)
        return Scene(data, code, (labels, z_labels, commands), parsed["str_list"], statements)


_DIRECT = ("CD_NL", "CD_ELM_POINT", "CD_PUSH", "CD_COMMAND")


def _simple_command(event, name, *, args=()):
    return (
        event.get("_call_name") == name
        and event["ret_form"] == 0
        and not event["named_ids"]
        and event["arg_layout"] == [{"form": form} for form in args]
    )


def _pushed(event, form):
    if event["op"] == "CD_PUSH" and event.get("form") == form:
        return event["value"]
    return None


def _statement_details(group):
    ops = tuple(event["op"] for event in group)
    literal = False
    wait = False
    speaker = None
    voice_args = ()
    if ops in (_DIRECT + ("CD_PUSH", "CD_TEXT"), _DIRECT + ("CD_PUSH", "CD_NAME")):
        string_id = _pushed(group[-2], 20)
        if string_id is not None and _simple_command(group[3], "global.msg_block"):
            if ops[-1] == "CD_TEXT":
                literal = True
            else:
                speaker = string_id
    if ops == _DIRECT + ("CD_POP",):
        wait = (
            _pushed(group[2], 10) == 14
            and _simple_command(group[3], "global.r")
            and group[4].get("form") == 0
        )
    # The usual global.koe is preceded in this same source statement by
    # msg_block. The first positional argument is the voice number.
    if ops[:4] == _DIRECT and ops[-1] == "CD_POP" and _simple_command(group[3], "global.msg_block"):
        rest = group[4:-1]
        if rest and len(rest) in (4, 5) and rest[0]["op"] == "CD_ELM_POINT":
            call = rest[-1]
            values = tuple(_pushed(event, 10) for event in rest[1:-1])
            if (
                all(value is not None for value in values)
                and _simple_command(call, "global.koe", args=(10,) * (len(values) - 1))
                and group[-1].get("form") == 0
                and values[1] >= 0
            ):
                voice_args = values[1:]
    return literal, wait, speaker, voice_args


def _statements(slot, code, events, strings, meta, entries):
    starts = [i for i, event in enumerate(events) if i == 0 or event["op"] == "CD_NL"]
    boundaries = starts[1:] + [len(events)]
    for_strings = meta["str_index_list"]
    read_flags = meta["read_flag_list"]
    statements = []
    for first, end in zip(starts, boundaries):
        digest = blake2b(digest_size=16)
        effects, records = [], []
        line = -1
        entry = False
        for i in range(first, end):
            event = events[i]
            op, pc = event["op"], event["ofs"]
            after = events[i + 1] if i + 1 < len(events) else None
            segment = code[pc:after["ofs"] if after else len(code)]
            entry |= pc in entries
            if op == "CD_NL":
                line = unpack_from("<i", segment, 1)[0]
                segment = segment[:1]
            elif op == "CD_PUSH" and event["form"] == 20:
                if after and after["op"] in ("CD_TEXT", "CD_NAME"):
                    segment = segment[:5]
                else:
                    # Resource and other command operands must compare exactly.
                    # Keep their content fingerprints transient as well.
                    raw = strings[event["value"]].encode("utf-16le", errors="surrogatepass")
                    segment = segment[:5] + blake2b(raw, digest_size=16).digest()
            elif op == "CD_TEXT":
                read_flag = unpack_from("<i", segment, 1)[0]
                string_id = _pushed(events[i - 1], 20) if i > first else None
                if string_id is None:
                    offset, units = None, None
                else:
                    offset, units = for_strings[string_id]
                source_line = read_flags[read_flag] if 0 <= read_flag < len(read_flags) else -1
                records.append(Record(slot, pc, string_id, read_flag, source_line, offset, units))
                effects.append(op)
                segment = segment[:1]
            elif op == "CD_COMMAND":
                name = event.get("_call_name") or op
                effects.append(name)
                if name == "global.koe":
                    segment = segment[:-4]  # Compiler read flag, separate from voice number.
                segment += name.encode("utf-8", errors="surrogatepass")
            elif op in FLOW_OPS or op == "CD_NAME":
                effects.append(op)
            digest.update(pack("<I", len(segment)))
            digest.update(segment)
        literal, wait, speaker, voice_args = _statement_details(events[first:end])
        statements.append(
            Statement(line, digest.digest(), tuple(effects), tuple(records), entry,
                      literal, wait, speaker, voice_args)
        )
    return tuple(statements)


FLOW_OPS = frozenset({
    "CD_GOTO", "CD_GOTO_TRUE", "CD_GOTO_FALSE", "CD_GOSUB", "CD_GOSUBSTR",
    "CD_RETURN", "CD_EOF", "CD_SEL_BLOCK_START", "CD_SEL_BLOCK_END",
})
