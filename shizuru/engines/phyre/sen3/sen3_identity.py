"""Match complete loaded-resource fingerprints to an attachment's Japanese CS3 files."""

import hashlib
import re
from collections import defaultdict


FAMILIES = ("ani", "battle", "book", "minigame", "scena", "talk")
RESOURCE_LIMIT = 1024 * 1024
RECORD_LIMIT = 4096
SHA256 = re.compile(r"[0-9a-f]{64}")
FILENAME = re.compile(r"[a-zA-Z0-9_-]+\.dat", re.IGNORECASE | re.ASCII)
PREFIX = {0x22: 3, 0x24: 7}
UNQUALIFIED = frozenset({"unsupported-site", "execution-conflict", "unproven-resource", "awaiting-textbox",
                         "textbox-conflict", "resource-changed", "display-unverified"})


class ScriptResources:
    def __init__(self, root, executable_sha256):
        self.executable_sha256 = executable_sha256
        self.files = defaultdict(list)
        self.incomplete = False
        for family in FAMILIES:
            try:
                paths = tuple((root / family / "dat").iterdir())
            except OSError:
                self.incomplete = True
                continue
            for path in paths:
                if path.suffix.lower() != ".dat":
                    continue
                try:
                    with path.open("rb") as stream:
                        data = stream.read(RESOURCE_LIMIT + 1)
                except OSError:
                    # An unreadable candidate could duplicate a readable file.
                    self.incomplete = True
                    continue
                if 32 <= len(data) <= RESOURCE_LIMIT:
                    self.files[len(data), hashlib.sha256(data).hexdigest()].append((family, path.name))

    def qualify(self, payload):
        event = payload.copy()
        evidence = event.pop("scriptEvidence", None)
        event.pop("script_identity", None)
        state, identity = self._verify(evidence)
        event["script_identity_status"] = state
        if identity is not None:
            event["script_identity"] = identity
        return event

    def _verify(self, evidence):
        if evidence is None:
            return "unsupported-site", None
        if not isinstance(evidence, dict):
            return "invalid-evidence", None
        state = evidence.get("status")
        if isinstance(state, str) and state in UNQUALIFIED:
            return state, None

        fields = ("size", "pc", "opcode", "start", "end", "boundary")
        sha256 = evidence.get("sha256")
        if (any(type(evidence.get(key)) is not int for key in fields) or
                not isinstance(sha256, str) or not SHA256.fullmatch(sha256)):
            return "invalid-evidence", None
        size, pc, opcode, start, end, boundary = (evidence[key] for key in fields)
        prefix = PREFIX.get(opcode)
        if (prefix is None or not 32 <= pc < size <= RESOURCE_LIMIT or not 0 <= start < end <= RECORD_LIMIT or
                pc + prefix + end > size or boundary not in (0, 2, 3)):
            return "invalid-evidence", None

        if self.incomplete:
            return "resource-catalog-incomplete", None
        matches = self.files.get((size, sha256), ())
        if not matches:
            return "resource-unmatched", None
        if len(matches) != 1:
            return "resource-ambiguous", None
        family, filename = matches[0]
        if not FILENAME.fullmatch(filename):
            return "resource-unsupported", None
        return "qualified", {
            "executable_sha256": self.executable_sha256, "resource_sha256": sha256, "resource_size": size,
            "family": family, "filename": filename, "pc": pc, "opcode": opcode,
            "page_start": start, "page_end": end, "page_boundary": boundary,
        }
