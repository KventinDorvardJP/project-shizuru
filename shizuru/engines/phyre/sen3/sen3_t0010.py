"""Preparation-only correspondence for the reviewed t0010.dat function (#70, #71)."""

from itertools import chain
import re
import struct

from . import sen3_localization as local
from .sen3_correspondence import noncrossing
from .sen3_localization_pages import Unsupported, equal_count, read_pages
from .sen3_script import code_name, digest


FUNCTION = 150

# JP position PC, EN predicate PC, JP X, EN true X, EN false X.
_SITES = (
    (0x4e28b, 0x48c14, 1250, 1250, 1080),
    (0x4e428, 0x48d8f, 1150, 1030, 1100),
    (0x4e5cf, 0x48f3c, 1250, 1250, 1150),
    (0x4e984, 0x492a3, 1200, 1200, 1090),
)
_PREDICATE = bytes.fromhex("05 20 14 00 00 00 00 00 02 01")
_RESET = bytes.fromhex("23 01 ff ff ff ff 00 0a")

# Cross-check only after independent context and whole-function pairing.
# JP PC -> EN PC, (JP end, EN end, shared lead, JP ruby width) per page.
# Starts are zero or the previous end + 1, across exactly one 03 separator.
_LOCATORS = {
    0x4db90: (0x485ac, ((83, 54, "", ""), (188, 145, "#E_0#M_A#B_0", ""))),
    0x4dc94: (0x48685, ((53, 50, "", ""),)),
    0x4dcfb: (0x486ec, ((98, 87, "#0T", ""),)),
    0x4de2d: (0x48813, ((65, 66, "", ""),)),
    0x4ded1: (0x488b6, ((86, 51, "#0T", ""), (197, 137, "#E_0#M_0#B_0", ""))),
    0x4dfbd: (0x48966, ((43, 45, "", ""), (136, 114, "#E_8#M_0#B_0", ""))),
    0x4e07a: (0x48a0b, ((34, 34, "#0T", ""), (133, 133, "#E_0#M_0#B_0", ""))),
    0x4e126: (0x48ab7, ((37, 29, "", ""),)),
    0x4e2b7: (0x48c58, ((93, 54, "#0T", "8"),)),
    0x4e33b: (0x48cb5, ((108, 100, "", "6"), (228, 209, "#E_8#M_0#B_0", ""))),
    0x4e454: (0x48dd3, ((49, 36, "#0T", ""), (148, 138, "#E_0#M_0#B_0", ""))),
    0x4e50f: (0x48e84, ((80, 64, "", ""), (183, 175, "#E[J]#M_4#B_0", ""))),
    0x4e5fd: (0x48f82, ((40, 27, "#0T", ""),)),
    0x4e6e5: (0x4905d, ((95, 67, "#2P", ""),)),
    0x4e779: (0x490d3, ((135, 74, "#0T", ""), (240, 174, "#E_0#M_0#B_0", ""))),
    0x4e895: (0x491ad, ((41, 48, "#2P", ""),)),
    0x4e9b0: (0x492e7, ((86, 56, "#0T", ""), (192, 136, "#E_0#M_0#B_0", "6"))),
    0x4ea98: (0x49397, ((43, 7, "#1P", ""),)),
    0x4eafa: (0x493d5, ((40, 85, "#1P", ""),)),
    0x4ee00: (0x49708, ((65, 81, "", ""),)),
    0x4ee71: (0x49789, ((68, 44, "", ""),)),
    0x4eeea: (0x497ea, ((71, 41, "#0T", ""),)),
    0x4f071: (0x49953, ((12, 6, "#K", ""),)),
    0x4f125: (0x49a01, ((86, 83, "", ""), (183, 162, "#E[5]#M_4#B_0", ""))),
    0x4f385: (0x49c4c, ((67, 61, "#1U", ""),)),
}


def qualified(resource, jp, en):
    # prepare() verifies the installed image against this build before decoding.
    return (resource == local.POSITION_RESOURCE
            and local.IMAGE_SHA256 == "d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53"
            and len(jp.data) == 393985 and len(en.data) == 367201
            and digest(jp.data) == "45213ee075fc48778c8d363b18c0defdd33459d103625e0010b02623c82439b4"
            and digest(en.data) == "9caccf8b6dc46f421cb40393a216e94246f8878523ce18b2d2cb8b79c7fcfe02")


def _outside_entries(script, decode, english, walked):
    # Script.function rejects any reachable edge that leaves its own extent.
    # Include even the named code that has no unique partner in the other file.
    code = {i for i, name in enumerate(script.names) if code_name(name)}
    if len(code) != 173 or FUNCTION not in code:
        raise Unsupported("position-selector-functions")
    code.remove(FUNCTION)
    if walked is None:
        # Standalone structural verification has no prior walk to reuse.
        for index in sorted(code):
            script.function(index, decode)
    elif walked != code:
        # Preparation must have walked every other function successfully.
        # Missing evidence includes a failed decode, which must not be retried.
        raise Unsupported("position-selector-incomplete-walk")

    # Also cover unaligned direct references, padding and non-code data.
    for jp_pc, head, *_ in _SITES:
        start, join = (head, head + 35) if english else (jp_pc, jp_pc + 8)
        expected = {head + 27: head + 10, head + 35: head + 23} if english else {}
        for target in range(start, join + 1):
            ref = struct.pack("<I", target)
            offset = expected.get(target, -1)
            if script.data.find(ref) != offset or (offset >= 0 and script.data.rfind(ref) != offset):
                raise Unsupported("position-selector-entry")


def _position(x):
    return struct.pack("<BBHHBB", 0x23, 1, x, 120, 0, 10)


def _check_reset(instructions, at, extra):
    """Require name and facial setup, ChrTalk, wait, name clear and position reset."""
    setup = instructions[at:at + 4]
    if (len(setup) != 4 or len(setup[0]) <= 4 or setup[0][0] != 0x27 or not setup[0].endswith(b"\0\xff\xff")
            or not setup[1].startswith(b"\x3c\x04") or setup[2][0] != 0x24 or setup[3] != b"\x26"):
        raise Unsupported("position-selector-setup")
    reset = ([b"\x63\xff\xff\x01"] if extra else []) + [b"\x27\0\xff\xff", _RESET]
    if instructions[at + 4:at + 4 + len(reset)] != reset:
        raise Unsupported("position-selector-reset")


def _trace(script, decode, english):
    start, last, end = (0x48224, 0x49cc4, 0x49cc8) if english else (0x4d804, 0x4f403, 0x4f404)
    if script.starts[FUNCTION:FUNCTION + 2] != (start, end) or any(script.data[last + 1:end]):
        raise Unsupported("position-selector-extent")
    seen = {}

    def record(pc, limit):
        stop, edges, terminal = decode(pc, limit)
        seen[pc] = script.data[pc:stop], edges, terminal
        return stop, edges, terminal

    fn = script.function(FUNCTION, record)
    pcs = sorted(seen)
    if len(pcs) != (362 if english else 350):
        raise Unsupported("position-selector-instruction-count")
    raw = [seen[pc][0] for pc in pcs]
    expected = {last: (b"\x01", (), True)}
    omit, replace = set(), {}
    for jp_pc, head, x, yes, no in _SITES:
        if english:
            arm, jump, other, join = head + 14, head + 22, head + 27, head + 35
            expected[head] = _PREDICATE + struct.pack("<I", other), ((head + 10, other),), False
            expected[arm] = _position(yes), (), False
            expected[jump] = b"\x03" + struct.pack("<I", join), ((jump + 1, join),), True
            expected[other] = _position(no), (), False
            # Both arms do exactly one checked write and converge. Replacing
            # each diamond locally gives the common trace of all 16 paths.
            omit.update((head, jump, other))
            replace[arm] = _position(x)
        else:
            expected[jp_pc] = _position(x), (), False
            join = jp_pc + 8
        if join not in seen:
            raise Unsupported("position-selector-join")
        _check_reset(raw, pcs.index(join), extra=head == 0x48f3c)
    if any(seen.get(pc) != value for pc, value in expected.items()):
        raise Unsupported("position-selector-site")

    # Contiguous instructions, with *only* the edges and terminals above,
    # fix every fallthrough and the complete predecessor set of every join.
    result = []
    next_pc = start
    for pc, (token, _) in zip(pcs, chain.from_iterable(fn.blocks), strict=True):
        data, edges, terminal = seen[pc]
        if pc != next_pc or (pc not in expected and (edges or terminal)):
            raise Unsupported("position-selector-flow")
        if data[0] == 0x22 or (data[0] == 0x23 and (len(data) != 8 or data[1] != 1)):
            raise Unsupported("position-selector-command")
        next_pc += len(data)
        if pc not in omit:
            # Keep the original ChrTalk for page checks. The script walk has
            # already normalized the localized name operands in other tokens.
            result.append((pc, data if data[0] == 0x24 else replace.get(pc, token)))
    return result


def _contexts(trace):
    """Index each talk by the two closest independent instruction byte strings."""
    result = {}
    for i, (pc, raw) in enumerate(trace):
        if raw[0] != 0x24:
            continue
        neighbors = []
        for step in (-1, 1):
            at = i + step
            # The four branches have already been proved and removed. Skip
            # only positioning, WaitForMsg and SetChrName on the common path.
            while 0 <= at < len(trace) and trace[at][1][0] in (0x23, 0x26, 0x27):
                at += step
            if not 0 <= at < len(trace) or trace[at][1][0] in (0x01, 0x1d, 0x22, 0x24):
                raise Unsupported("position-selector-context")
            neighbors.append(trace[at][1])
        key = tuple(neighbors)
        if key[0][0] != 0x3c or key in result:
            raise Unsupported("position-selector-ambiguous-context")
        result[key] = pc
    return result


def _command_pairs(jp, en):
    left, right = _contexts(jp), _contexts(en)
    if left.keys() != right.keys() or len(left) != 25:
        raise Unsupported("position-selector-contexts-differ")
    pairs = {pc: right[key] for key, pc in left.items()}
    if not noncrossing(pairs.items()):
        raise Unsupported("position-selector-crossing")
    for (pc, a), (target, b) in zip(jp, en, strict=True):
        if a[0] == 0x24:
            if pairs[pc] != target or a[:7] != b[:7]:
                raise Unsupported("position-selector-talk")
        elif a != b:
            raise Unsupported("position-selector-function-differs")
    return pairs


_FIRST = re.compile(r"#(?:0T|[12]P|K|1U)")
_CONTINUATION = re.compile(r"#E(?:_[08]|\[[5J]\])#M_[A04]#B_0")
_RUBY = re.compile(r"#([0-9]+)R[^#\n]+#")


def _controls(raw, page):
    # These records contain literal UTF-8 and 01 breaks, with no hidden
    # binary controls. The ordinary parser has checked the 02/03/NUL framing.
    payload = raw[7 + page.start:7 + page.end - 1]
    if (payload.replace(b"\x01", b"\n") != page.text.encode("utf8")
            or any(not line.strip() for line in page.text.split("\n"))):
        raise Unsupported("position-selector-page-framing")
    lead = (_CONTINUATION if page.start else _FIRST).match(page.text)
    if page.start and not lead:
        raise Unsupported("position-selector-continuation")
    body = page.text[lead.end():] if lead else page.text
    ruby = _RUBY.findall(body)
    plain = _RUBY.sub("", body)
    if len(ruby) > 1 or "#" in plain or not plain.strip():
        raise Unsupported("position-selector-page-controls")
    return lead[0] if lead else "", ruby[0] if ruby else ""


def page_rows(jp_raw, en_raw, *, expected=None):
    if len(jp_raw) < 9 or jp_raw[0] != 0x24 or jp_raw[:7] != en_raw[:7]:
        raise Unsupported("position-selector-talk-header")
    jp, en = read_pages(jp_raw), read_pages(en_raw)
    if not jp or not en or len(jp) not in (1, 2) or equal_count(jp, en) != "equal-count":
        raise Unsupported("position-selector-page-pair")
    method = "single" if len(jp) == 1 else "equal-count"
    rows, observed = [], []
    for a, b in zip(jp, en, strict=True):
        lead, ruby = _controls(jp_raw, a)
        if _controls(en_raw, b) != (lead, ""):
            raise Unsupported("position-selector-controls-differ")
        observed.append((a.end, b.end, lead, ruby))
        rows.append([a.start, a.end, b.start, b.end, method])
    if expected is not None and tuple(observed) != expected:
        raise Unsupported("position-selector-page-locator")
    return rows


def prove(jp, en, decoder, *, walked=(None, None)):
    """Prove the entire function independently of the required fingerprint gate."""
    if (any(s.name != b"t0010" or len(s.names) <= FUNCTION or s.names.count(s.names[FUNCTION]) != 1
            or not code_name(s.names[FUNCTION]) for s in (jp, en))
            or jp.names[FUNCTION] != en.names[FUNCTION]):
        raise Unsupported("position-selector-function-name")
    try:
        left, right = decoder.bind(jp.data), decoder.bind(en.data)
        a, b = _trace(jp, left, False), _trace(en, right, True)
        pairs = _command_pairs(a, b)
        if pairs != {pc: target for pc, (target, _) in _LOCATORS.items()}:
            raise Unsupported("position-selector-command-locators")
        jraw, eraw = dict(a), dict(b)
        rows = {}
        for pc, target in pairs.items():
            source, dest = jraw[pc], eraw[target]
            mappings = page_rows(source, dest, expected=_LOCATORS[pc][1])
            rows[str(pc)] = [len(source), target, len(dest), local.POSITION_METHOD, mappings]
        _outside_entries(jp, left, False, walked[0])
        _outside_entries(en, right, True, walked[1])
        return rows
    except Unsupported:
        raise
    except (IndexError, ValueError, struct.error) as exc:
        raise Unsupported("position-selector-invalid-operand") from exc
