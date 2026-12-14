"""Attachment-local, read-only official English for fully revealed Rewrite+ pages."""

from collections import Counter
from dataclasses import asdict, dataclass, field
from hashlib import sha256
import os
from pathlib import Path
from struct import error as StructError
from unicodedata import category

from shizuru.translation import ProviderUnavailable
from .english_format import FLOW_OPS, PINNED_READER, FormatError, Package, Record, Scene, check_reader
from .rewrite import IMAGE_NAME, IMAGE_SHA256


_IMAGE = (IMAGE_NAME, 6_003_200, IMAGE_SHA256)
_JP = ("Scene.pck", 17_338_693, "39a1d29a48f9d27035e760d5a49c27013d072da9082441589f0a18670334979b")
_EN = ("SceneEN.pck", 22_602_718, "b176d779587c21fd661127b8223387f5a31217bb6a1f005b71108e8c1ea203ec")
_NARRATION_TARGETS = (114, 118)


@dataclass(frozen=True)
class _PageContext:
    # Compare structural evidence only. The localized text is never a matching criterion.
    text: str = field(repr=False, compare=False)
    speaker: str | None = field(repr=False)
    voice_args: tuple[int, ...]
    preceding_call: bytes | None = field(default=None, repr=False)
    narration_label: int | None = None


def _unbroken(statements):
    return not any(
        statement.entry or FLOW_OPS.intersection(statement.effects)
        for statement in statements
    )


def _align(left: Scene, right: Scene):
    """Match identical programs or unchanged intervals between unique ordered anchors."""
    jp, en = left.statements, right.statements
    if left.code == right.code and left.flow == right.flow and [s.shape for s in jp] == [s.shape for s in en]:
        return "exact-structure", {i: i for i, s in enumerate(jp) if s.records}
    jp_counts = Counter(s.shape for s in jp)
    en_counts = Counter(s.shape for s in en)
    non_anchor_effects = FLOW_OPS.union({"CD_TEXT", "CD_NAME", "CD_COMMAND"})
    en_anchors = {
        s.shape: index for index, s in enumerate(en)
        if en_counts[s.shape] == jp_counts[s.shape] == 1
        and s.effects and not s.entry and not non_anchor_effects.intersection(s.effects)
    }
    jp_anchors = [
        (index, en_anchors[s.shape]) for index, s in enumerate(jp)
        if s.shape in en_anchors and not s.entry
    ]
    en_order = {index: slot for slot, index in enumerate(sorted(en_anchors.values()))}
    matches = {}
    for (i, j), (i_end, j_end) in zip(jp_anchors, jp_anchors[1:]):
        if en_order[j_end] != en_order[j] + 1:
            continue
        a, b = jp[i:i_end + 1], en[j:j_end + 1]
        if not (_unbroken(a) and _unbroken(b)):
            continue
        if len(a) != len(b) or any(
            s.shape != t.shape or len(s.records) != len(t.records)
            or s.line - a[0].line != t.line - b[0].line
            for s, t in zip(a, b)
        ):
            continue
        matches.update((i + k, j + k) for k, s in enumerate(a) if s.records)
    return "anchored-structure", matches


def _page_context(scene: Scene, index: int, narration_target=None):
    """Check one literal and its wait, distinguishing unresolved preceding calls."""
    statements = scene.statements
    current = statements[index]
    if (
        not current.literal or len(current.records) != 1 or index + 1 >= len(statements)
        or not statements[index + 1].wait or statements[index + 1].line != current.line
    ):
        return None
    record = current.records[0]
    if record.line != current.line or not record.units or record.string_id is None:
        return None
    text = scene.literal(record)
    if not text or any(category(char).startswith("C") or char in ("\u2028", "\u2029") for char in text):
        return None
    if narration_target is not None and index >= 2:
        prior, helper = statements[index - 2:index]
        if (prior.wait and helper.effects == ("global.farcall",) and helper.narration_helper
                and helper.narration_helper[0] == narration_target
                and prior.line < helper.line < current.line
                and _unbroken(statements[index - 2:index + 2])
                and (index + 2 == len(statements) or statements[index + 2].line != current.line)):
            return _PageContext(text, None, (), helper.shape, helper.narration_helper[1])
    speaker, voice_args = None, ()
    previous = index - 1
    while previous >= 0:
        statement = statements[previous]
        if statement.wait:
            if _unbroken(statements[previous + 1:index + 2]):
                return _PageContext(text, speaker, voice_args)
            break
        if (
            statement.effects == ("global.farcall",)
            and index - previous == 3
            and previous > 0 and statements[previous - 1].wait
            and statement.line != current.line
            and statements[index - 2].voice_args and statements[index - 1].speaker
            and statements[index - 2].line == statements[index - 1].line == current.line
            and (index + 2 == len(statements) or statements[index + 2].line != current.line)
            and _unbroken(statements[previous:index + 2])
        ):
            return _PageContext(text, speaker, voice_args, statement.shape)
        if statement.speaker is not None and speaker is None:
            speaker = statement.speaker
        elif statement.voice_args and not voice_args:
            voice_args = statement.voice_args
        else:
            break
        previous -= 1
    return None


def _stamp(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _snapshot(path, size, digest):
    try:
        with path.open("rb") as stream:
            before = _stamp(os.fstat(stream.fileno()))
            data = stream.read(size + 1) if before[2] == size else b""
            after = _stamp(os.fstat(stream.fileno()))
        stamp = _stamp(path.stat())
    except OSError:
        raise ProviderUnavailable(f"Check that {path.name} is readable in the Rewrite+ game directory.") from None
    if before != after or after[:4] != stamp[:4] or len(data) != size or sha256(data).hexdigest() != digest:
        raise ProviderUnavailable(f"Check {path.name} against the supported Rewrite+ file and restart Shizuru.")
    return data, stamp


def _unchanged(files):
    try:
        return all(_stamp(path.stat()) == stamp for path, stamp in files.items())
    except OSError:
        return False


_NUMBERS = {"scene", "pc", "stringId", "readFlag", "line", "stringOffset", "units",
            "sceneBytes", "page", "storageGeneration"}
_IDENTITY = _NUMBERS | {"sceneSha256", "prefixSha256", "text"}


def _valid(identity):
    return (isinstance(identity, dict) and identity.keys() == _IDENTITY
            and all(type(identity[k]) is int and identity[k] >= 0 for k in _NUMBERS)
            and identity["page"] > 0 and identity["storageGeneration"] > 0
            and isinstance(identity["text"], str) and 1 <= len(identity["text"]) == identity["units"] <= 128
            and isinstance(identity["sceneSha256"], str) and len(identity["sceneSha256"]) == 64
            and isinstance(identity["prefixSha256"], str))


def _source(package, scene, record):
    name, size, digest = package
    return dict(asdict(record), filename=name, resource_size=size, resource_sha256=digest,
                scene_sha256=scene.digest, scene_bytes=len(scene.data))


def _unavailable(reason):
    return {"state": "unavailable", "reason": reason}


class _Reader:
    """One worker, one verified installation and at most one disassembled pair."""

    def __init__(self, jp, en, files, policy):
        self.jp, self.en = jp, en
        self.files = files
        self.policy = policy
        self.cached = None
        # The two helper signatures are only evidenced for this exact named target pair.
        left, right = _NARRATION_TARGETS
        self.narration_targets = (None, None)
        if (policy == "record-candidate" and left < len(jp.names)
                and en.slots.get(jp.names[left]) == right):
            self.narration_targets = _NARRATION_TARGETS

    def __call__(self, identity):
        if not _valid(identity):
            return _unavailable("invalid-identity")
        try:
            result = self._resolve(identity)
        except (FormatError, StructError, UnicodeError):
            return _unavailable("invalid-scene-or-literal")
        if not _unchanged(self.files):
            return _unavailable("Rewrite+ installation changed. Restart Shizuru.")
        return result

    def _resolve(self, key):
        slot = key["scene"]
        if slot >= len(self.jp.names) or key["prefixSha256"] != self.jp.prefix_sha256:
            return _unavailable("japanese-package-mismatch")
        peer = self.en.slots.get(self.jp.names[slot])
        if peer is None:
            return _unavailable("unpaired-scene")
        if self.cached is None or self.cached[0] != slot:
            self.cached = None
            left, right = self.jp.scene(slot), self.en.scene(peer)
            self.cached = slot, left, right, _align(left, right)
        _, left, right, (method, matches) = self.cached
        # Only the local archive bytes are cached. Recheck the native observation each time.
        if key["sceneBytes"] != len(left.data) or key["sceneSha256"] != left.digest:
            return _unavailable("japanese-scene-mismatch")
        record = Record(slot, key["pc"], key["stringId"], key["readFlag"], key["line"],
                        key["stringOffset"], key["units"])
        index = left.by_pc.get(record.pc)
        if index is None or left.statements[index].records != (record,):
            return _unavailable("japanese-instruction-or-span-mismatch")
        target = matches.get(index)
        if target is None:
            return _unavailable("no-matching-structure")
        jp = _page_context(left, index, self.narration_targets[0])
        en = _page_context(right, target, self.narration_targets[1])
        if not jp or not en:
            return _unavailable("unsupported-page-boundary")
        if jp.text != key["text"]:
            return _unavailable("japanese-body-mismatch")
        if jp != en:
            return _unavailable("conflicting-page-context")
        voice = jp.voice_args[0] if jp.voice_args else None
        unique_voice = voice is not None and left.voices[voice] == right.voices[voice] == 1
        if jp.narration_label is not None:
            method = "narration-candidate"
        elif jp.preceding_call is not None:
            if not unique_voice or self.policy != "record-candidate":
                return _unavailable("unverified-page-boundary")
            method = "record-only"
        elif method == "anchored-structure" and unique_voice:
            method = "unique-voice"

        source = {
            "executable_sha256": IMAGE_SHA256,
            "storage_generation": key["storageGeneration"],
            "policy": self.policy,
            "script_boundary": "unverified" if jp.preceding_call is not None else "single-literal",
            "runtime_page_verified": False,
            "japanese": _source(_JP, left, record),
            "english": _source(_EN, right, right.statements[target].records[0]),
        }
        if jp.narration_label is not None:
            source["helper"] = {"japanese_scene": self.narration_targets[0],
                                "english_scene": self.narration_targets[1], "label": jp.narration_label}
        return {"state": "available", "method": method, "text": en.text, "source": source}


def open_official_english(image, policy="strict"):
    """Open on the PageTranslations worker for one verified Rewrite+ attachment.

    The host binds the completed native map to the occurrence and storage generation.
    Each lookup must supply the complete #51 identity, storageGeneration and captured text.
    """
    if policy not in ("strict", "record-candidate"):
        raise ProviderUnavailable("Choose strict or record-candidate for Rewrite+ English.")
    if not isinstance(image, Path) or image.name.lower() != IMAGE_NAME.lower():
        raise ProviderUnavailable("Select the supported Rewrite+ SiglusEngine.exe.")
    try:
        check_reader()
    except Exception:
        raise ProviderUnavailable(
            f"Rewrite+ English needs siglus-ssu {PINNED_READER} profile 0. "
            "Install requirements-rewrite.txt in the project environment."
        ) from None

    files = {}

    def read(spec):
        name, size, digest = spec
        path = image if spec == _IMAGE else image.with_name(name)
        raw, files[path] = _snapshot(path, size, digest)
        return raw

    read(_IMAGE)
    try:
        jp, en = Package(read(_JP)), Package(read(_EN))
    except ProviderUnavailable:
        raise
    except Exception:
        # The dependency's errors can include private file details.
        raise ProviderUnavailable("Cannot decode Rewrite+ packages. Check the pinned reader setup.") from None
    if not _unchanged(files):
        raise ProviderUnavailable("Rewrite+ installation changed. Restart Shizuru.")
    return _Reader(jp, en, files, policy)
