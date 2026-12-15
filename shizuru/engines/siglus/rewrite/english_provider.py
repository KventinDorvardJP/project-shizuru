"""Attachment-local Rewrite+ English from a private index and the original packages."""

from struct import error as StructError

from . import english
from .english_corrections import DEFAULT_CORRECTIONS, Corrections
from .english_format import FormatError, Record, Scene
from .english_index import DEFAULT_INDEX, _VOICED_METHOD, Index, IndexUnavailable


def open_provider(image, policy="strict", *, index_path=DEFAULT_INDEX, corrections_path=DEFAULT_CORRECTIONS):
    """Open on the subtitle worker. Neither local file can qualify an installation."""
    reader = english.open_official_english(image, policy=policy)
    corrections = Corrections(corrections_path)
    return _Provider(reader, corrections, index_path)


def _decode(package, slot):
    # The generator already disassembled the verified pair. Reuse the original
    # instruction and string-pool checks in Scene.literal without parsing a trace.
    raw = package._decode(slot, package._key)
    if not raw or not package._dat.scn_structure_valid(raw):
        raise FormatError("invalid decoded scene data")
    return Scene(raw, b"", (), ())


class _Provider:
    def __init__(self, reader, corrections, index_path):
        self.reader, self.corrections = reader, corrections
        self.decoded = None
        self.index = None
        try:
            self.index = Index(index_path)
        except IndexUnavailable as error:
            self.fallback_reason = error.code

    def _drop_index(self):
        self.decoded = None
        if self.index is not None:
            self.index.close()
            self.index = None

    def close(self):
        self._drop_index()
        self.reader = self.corrections = None

    def __call__(self, key):
        reader = self.reader
        if reader is None:
            raise RuntimeError("Rewrite+ English provider is closed")
        correction = None
        if not english._valid(key):
            result = english._unavailable("invalid-identity")
        else:
            slot = key["scene"]
            if slot >= len(reader.jp.names) or key["prefixSha256"] != reader.jp.prefix_sha256:
                result = english._unavailable("japanese-package-mismatch")
            elif (peer := reader.en.slots.get(reader.jp.names[slot])) is None:
                result = english._unavailable("unpaired-scene")
            else:
                correction = self.corrections.method(slot, key["pc"])
                try:
                    result = self._resolve(key, peer, correction)
                except (FormatError, StructError, UnicodeError):
                    result = english._unavailable("invalid-scene-or-literal")
            if not english._unchanged(reader.files):
                result = english._unavailable("Rewrite+ installation changed. Restart Shizuru.")

        if correction is not None:
            return dict(result, backend="correction")
        if self.index is None:
            return dict(result, backend="fallback", fallback_reason=self.fallback_reason)
        return dict(result, backend="sqlite")

    def _resolve(self, key, peer, correction):
        if correction == _VOICED_METHOD:
            indexed = self._lookup_index(key, peer)
            return self.corrections.resolve(self.reader, key, indexed=indexed)
        if correction is not None:
            self.decoded = None
            return self.corrections.resolve(self.reader, key) or english._unavailable("reviewed-correction-conflict")
        indexed = self._lookup_index(key, peer)
        return self.reader(key) if indexed is None else indexed

    def _lookup_index(self, key, peer):
        if self.index is None:
            return None
        try:
            entry = self.index.lookup(key["scene"], key["pc"], self.reader.policy)
        except IndexUnavailable as error:
            # An operational failure retires the index for this attachment.
            # Abstention, conflicting evidence and review decisions are final.
            self._drop_index()
            self.fallback_reason = error.code
            return None
        return self._indexed(key, peer, entry)

    def _pair(self, slot, peer):
        # A reviewed correction can have populated the reference reader's
        # parsed pair. Reuse it, or release it before decoding another pair.
        if self.reader.cached is not None:
            if self.reader.cached[0] == slot:
                return self.reader.cached[1:3]
            self.reader.cached = None
        if self.decoded is None or self.decoded[0] != slot:
            self.decoded = None
            self.decoded = slot, _decode(self.reader.jp, slot), _decode(self.reader.en, peer)
        return self.decoded[1:]

    def _indexed(self, key, peer, entry):
        if entry is None:
            return english._unavailable("japanese-instruction-or-span-mismatch")
        if (key["sceneSha256"], key["sceneBytes"]) != (entry.jp_digest, entry.jp_bytes):
            return english._unavailable("japanese-scene-mismatch")
        expected = Record(key["scene"], key["pc"], key["stringId"], key["readFlag"],
                          key["line"], key["stringOffset"], key["units"])
        if expected != entry.jp:
            return english._unavailable("japanese-instruction-or-span-mismatch")
        if entry.en is not None and entry.en.scene != peer:
            return english._unavailable("scene-pair-mismatch")

        left, right = self._pair(expected.scene, peer)
        if ((left.digest, len(left.data)) != (entry.jp_digest, entry.jp_bytes)
                or (right.digest, len(right.data)) != (entry.en_digest, entry.en_bytes)):
            return english._unavailable("scene-pair-mismatch")
        if left.literal(expected) != key["text"]:
            return english._unavailable("japanese-body-mismatch")
        if entry.reason is not None:
            return english._unavailable(entry.reason)
        source = {
            "executable_sha256": english.IMAGE_SHA256,
            "storage_generation": key["storageGeneration"],
            "policy": self.reader.policy,
            "script_boundary": ("unverified" if entry.method in ("record-only", "narration-candidate")
                                else "single-literal"),
            "runtime_page_verified": False,
            "japanese": english._source(english._JP, left, entry.jp),
            "english": english._source(english._EN, right, entry.en),
        }
        if entry.helper is not None:
            if (entry.helper["japanese_scene"], entry.helper["english_scene"]) != self.reader.narration_targets:
                return english._unavailable("scene-pair-mismatch")
            source["helper"] = entry.helper
        return {"state": "available", "method": entry.method, "text": right.literal(entry.en), "source": source}
