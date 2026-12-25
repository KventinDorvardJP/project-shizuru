"""Prepare the selected Vantage Masters preview from verified installed resources."""

from base64 import b64encode
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import zlib

from .sen3 import IMAGE_NAME
from .sen3_localization import _stamp, image_stamp, read_snapshot
from .sen3_vm_assets_rows import printed_blocks


_TABLE = "data/text/dat/t_mg08.tbl"
_TABLE_SIZE = 46_894
_TABLE_SHA256 = "608641583511c05c10972ebd345c4f95dc0a303d7c6361a3fcf3b55d891f9816"
_GROUPS = (("name", 6), ("range", 14), ("flight", 2), ("skill", 2),
           ("body", 4), ("ability", 4), ("magic", 8))
_KEYS = set(range(44)) - {5, 11, 17, 25, 30, 33}
_LAYOUT_SHA256 = "89dc9383b27aebe96fdfa0a47060c57a0e9f468d6762d47ff95e6f23b58509a0"
_WIDTH, _HEIGHT = 300, 160
_ROW_BYTES = _WIDTH * 4


@dataclass(frozen=True)
class _Atlas:
    filename: str
    size: int
    header_size: int
    header_sha256: str
    offset: int
    compressed_size: int
    compressed_sha256: str
    strips_sha256: str


# Build 16668702. The audited directories identify I_MG08_CARD.pkg /
# mg08_card.dds.phyre. Verify them before seeking straight to its LZ4 block.
_JP = _Atlas(
    "data/asset/D3D11/assets.pka", 19_674_934_750, 0xAFFD28,
    "d1d874478a95b0645f2dda6cb790f4e4a175189d277ee07fab470bd4a5729715",
    4_097_760_273, 15_877_885,
    "a3e962adcc871ac3a4507c2baa4276e0cdc09aec866af8a18487d750a376e789",
    "51a8e2d1905bd4ae74073c6971506d2da5508dbefb68cdfd3f6b9e49c9d968fc",
)
_EN = _Atlas(
    "data/asset/D3D11_us/I_MG08_CARD.pkg", 15_892_513, 354,
    "115f0492a04b47d5c213386f476c4f85727be9d28aafc4f64b5617ceff7040ac",
    354, 15_892_159,
    "09dfb95db8a078bd060280bb27cdf99fc345048e6c7b57f1c8c1fbf8144f34a6",
    "9a21f1af10f86793858ccd5c4a8abded925f0bd641b72c6d6286c9ef3f5c97f3",
)


@dataclass(frozen=True)
class VmCard:
    fields: dict[str, str]
    blocks: list[dict]
    english_png: str | None


def _unchanged(path, stamp):
    try:
        return _stamp(path.stat()) == stamp
    except OSError:
        return False


@dataclass(frozen=True)
class VmAssets:
    cards: dict[int, VmCard]
    warnings: tuple[str, ...]
    _required: tuple[tuple[Path, tuple], ...] = ()
    _english: tuple[Path, tuple] | None = None

    def current(self, key):
        """Check file identity on a new occurrence, without rereading textures."""
        if type(key) is not int or key not in self.cards:
            return None
        if not all(_unchanged(*source) for source in self._required):
            return None
        card = self.cards[key]
        if self._english and not _unchanged(*self._english):
            return VmCard(card.fields, card.blocks, None) if card.blocks else None
        return card


def _fields(table):
    # The entire table is fingerprinted. Follow its bounded records and keep
    # the seven raw strings for comparison with the selected Japanese row.
    if len(table) != _TABLE_SIZE or sha256(table).hexdigest() != _TABLE_SHA256:
        raise ValueError("vm-table-fingerprint")
    count, groups = struct.unpack_from("<HI", table)
    pos = 6
    for _ in range(groups):
        pos = table.index(0, pos) + 5
    cards = {}
    for _ in range(count):
        end = table.index(0, pos)
        tag = table[pos:end]
        size, = struct.unpack_from("<H", table, end + 1)
        start = end + 3
        pos = start + size
        if not size or pos > len(table):
            raise ValueError("vm-table-record")
        if tag != b"MG08Card":
            continue
        key, = struct.unpack_from("<H", table, start)
        if key in cards:
            raise ValueError("vm-duplicate-card")
        fields = {}
        for name, skip in _GROUPS:
            start += skip
            end = table.index(0, start, pos)
            fields[name] = table[start:end].decode("utf-8")
            start = end + 1
        if start != pos or not all(fields.values()):
            raise ValueError("vm-card-fields")
        cards[key] = fields
    if pos != len(table) or cards.keys() != {*range(44), 99}:
        raise ValueError("vm-card-directory")
    return cards


def _member(path, source):
    stamp = _stamp(path.stat())
    with path.open("rb") as stream:
        before = _stamp(os.fstat(stream.fileno()))
        if (before[:4] != stamp[:4] or stamp[2] != source.size
                or sha256(stream.read(source.header_size)).hexdigest() != source.header_sha256):
            raise ValueError("vm-directory-fingerprint")
        stream.seek(source.offset)
        data = stream.read(source.compressed_size)
        if (len(data) != source.compressed_size or sha256(data).hexdigest() != source.compressed_sha256
                or before != _stamp(os.fstat(stream.fileno())) or not _unchanged(path, stamp)):
            raise ValueError("vm-texture-fingerprint")
    return data, stamp


def _lz4_prefix(data, size):
    """Decode only a bounded prefix of an already fingerprinted raw LZ4 block."""
    raw = bytearray()
    pos = 0

    def length(n):
        nonlocal pos
        if n == 15:
            while True:
                if pos == len(data):
                    raise ValueError("truncated length")
                add = data[pos]
                pos += 1
                n += add
                if add < 255:
                    break
        return n

    while len(raw) < size:
        if pos >= len(data):
            raise ValueError("missing token")
        token = data[pos]
        pos += 1
        literals = length(token >> 4)
        if pos + literals > len(data):
            raise ValueError("missing literals")
        if literals:
            raw.extend(data[pos:pos + min(literals, size - len(raw))])
            pos += literals
        if len(raw) == size:
            break
        if pos + 2 > len(data):
            raise ValueError("missing backref")
        distance = data[pos] + (data[pos + 1] << 8)
        pos += 2
        if not 0 < distance <= len(raw):
            raise ValueError("invalid offset")
        count = min(length(token & 15) + 4, size - len(raw))
        start = len(raw) - distance
        if count <= distance:
            raw.extend(raw[start:start + count])
        else:
            raw.extend((raw[start:] * (count // distance + 1))[:count])
    return raw


def _strips(data, source):
    # Bottom-up 4096-square RGBA8. Only the prefix ending at the top
    # scanline of slot zero is needed. Never unpack the rest of the atlas.
    pitch = 4096 * 4
    end = 2535 + (4096 - 2576) * pitch
    raw = _lz4_prefix(data, end)
    strips = {}
    digest = sha256()
    for key in range(44):
        x, y = _WIDTH * (key % 6), _HEIGHT * (key // 6)
        first = end - (y + 1) * pitch + 4 * x
        pixels = b"".join(raw[i:i + _ROW_BYTES] for i in range(first, first - _HEIGHT * pitch, -pitch))
        digest.update(pixels)
        if any(pixels[3::4]):
            strips[key] = pixels
    # Includes the six transparent slots, in key order. This also checks
    # orientation, selector arithmetic and the exact decoded bytes.
    if strips.keys() != _KEYS or digest.hexdigest() != source.strips_sha256:
        raise ValueError("vm-strip-fingerprint")
    return strips


def _layout(fields, strips):
    blocks = {k: printed_blocks(k, fields[k], strip) for k, strip in strips.items()}
    # One digest pins the visually audited rows and cell edges without
    # distributing transcriptions, images or per-card projections.
    encoded = json.dumps(blocks, sort_keys=True, separators=(",", ":")).encode()
    if sha256(encoded).hexdigest() != _LAYOUT_SHA256:
        raise ValueError("vm-unverified-layout")
    return blocks


def _png(pixels):
    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload))

    if len(pixels) != _ROW_BYTES * _HEIGHT:
        raise ValueError("vm-strip-size")
    header = struct.pack(">IIBBBBB", _WIDTH, _HEIGHT, 8, 6, 0, 0, 0)
    lines = b"".join(b"\0" + pixels[i:i + _ROW_BYTES] for i in range(0, len(pixels), _ROW_BYTES))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
           + chunk(b"IDAT", zlib.compress(lines, 3)) + chunk(b"IEND", b""))
    return b64encode(png).decode("ascii")


def open_vm_assets(image, *, lookup, english):
    """Prepare only enabled features in memory for one verified attachment."""
    if not (lookup or english):
        return VmAssets({}, ())
    if (not isinstance(image, Path) or len(image.parents) < 3
            or image != image.parents[2] / "bin" / "x64" / IMAGE_NAME):
        return VmAssets({}, ("vm-invalid-executable-path",))
    game = image.parents[2]
    try:
        stage = "executable"
        executable = image_stamp(game)
        stage = "card-table"
        table, table_stamp = read_snapshot(game / _TABLE, _TABLE_SIZE, "vm-table")
        fields = _fields(table)
        stage = "japanese-source"
        data, jp_stamp = _member(game / _JP.filename, _JP)
    except (OSError, ValueError, struct.error):
        return VmAssets({}, (f"vm-{stage}-unavailable",))
    required = ((image, executable), (game / _TABLE, table_stamp), (game / _JP.filename, jp_stamp))
    warnings = []
    blocks, images = {}, {}
    localized = None
    if lookup:
        try:
            blocks = _layout(fields, _strips(data, _JP))
        except ValueError:
            warnings.append("vm-unverified-japanese-layout")
    del data
    if english:
        try:
            path = game / _EN.filename
            data, stamp = _member(path, _EN)
            images = {k: _png(pixels) for k, pixels in _strips(data, _EN).items()}
            if not _unchanged(path, stamp):
                raise ValueError("vm-english-changed")
            localized = (path, stamp)
        except (OSError, ValueError, zlib.error):
            images = {}
            warnings.append("vm-english-unavailable")
    if not all(_unchanged(*source) for source in required):
        return VmAssets({}, ("vm-installed-files-changed",))
    cards = {k: VmCard(fields[k], blocks.get(k, []), images.get(k)) for k in blocks.keys() | images.keys()}
    return VmAssets(cards, tuple(warnings), required, localized)
