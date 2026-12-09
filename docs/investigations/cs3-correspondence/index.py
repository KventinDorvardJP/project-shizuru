"""Metadata-only proof of concept. English page bytes come from the qualified .dat pair."""

import gzip
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from alignment import PREFIX, read_pages
from scripts import Unsupported, digest


VERSION = 1
DECODER = "ED83:069d7d1ec08c9c2b5367b120e482a51390eb5288:5a66576b3e58ab078eab72994ba990dc851df5dd"
RESOURCE = re.compile(r"(scena|talk)/dat/([a-zA-Z0-9_]+\.dat)")


def paths(root, rel):
    match = RESOURCE.fullmatch(rel)
    if not match:
        raise Unsupported("resource-identity")
    family, name = match.groups()
    return tuple(root / family / locale / name for locale in ("dat", "dat_en"))


def write(path, image_sha, resources):
    path = path.resolve()
    private = Path(__file__).resolve().parents[3] / ".local"
    if not path.is_relative_to(private) or not path.name.endswith(".json.gz"):
        raise Unsupported("index-output-must-be-a-json.gz-in-.local")
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        payload = {"version": VERSION, "decoder": DECODER, "image": image_sha, "resources": resources}
        with gzip.open(temporary, "wt", encoding="utf8") as stream:
            json.dump(payload, stream, separators=(",", ":"))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def command(data, pc, size):
    if not 0 <= pc < pc + size <= len(data) or data[pc] not in PREFIX:
        raise Unsupported("command-span")
    return data[pc:pc + size]


class Pair:
    def __init__(self, jp, en, rows):
        self.jp, self.en, self.rows = jp, en, rows

    def page(self, pc, start, end):
        row = self.rows.get(str(pc))
        if row is None:
            raise Unsupported("command-unmapped")
        jp_size, en_pc, en_size, command_method, mappings = row
        entry = next((m for m in mappings if m[:2] == [start, end]), None)
        if entry is None:
            raise Unsupported("page-unmapped")
        _, _, en_start, en_end, page_method = entry
        jp_pages = read_pages(command(self.jp, pc, jp_size))
        en_pages = read_pages(command(self.en, en_pc, en_size))
        if not jp_pages or not any((p.start, p.end) == (start, end) for p in jp_pages):
            raise Unsupported("jp-page-span")
        match = next((p for p in en_pages or () if (p.start, p.end) == (en_start, en_end)), None)
        if match is None:
            raise Unsupported("en-page-span")
        return match.text, command_method, page_method


class Index:
    def __init__(self, path, root, image_sha):
        with gzip.open(path, "rt", encoding="utf8") as stream:
            self.data = json.load(stream)
        self.root = root
        if self.data.get("version") != VERSION or self.data.get("decoder") != DECODER:
            raise Unsupported("index-version")
        if self.data.get("image") != image_sha:
            raise Unsupported("executable-fingerprint")

    def verify_pair(self, rel, runtime_jp_sha):
        """Hash the installed bytes and return a snapshot for this verified generation."""
        selected = self.data["resources"].get(rel)
        if selected is None:
            raise Unsupported("resource-unmapped")
        jp_sha, en_sha, rows = selected
        if runtime_jp_sha != jp_sha:
            raise Unsupported("runtime-resource-fingerprint")
        try:
            jp, en = (path.read_bytes() for path in paths(self.root, rel))
        except OSError as exc:
            raise Unsupported("installed-resource-unavailable") from exc
        if digest(jp) != jp_sha or digest(en) != en_sha:
            raise Unsupported("installed-resource-fingerprint")
        return Pair(jp, en, rows)
