"""Host diagnostics for bounded native positioning during CS3 capture."""

import json
import re
from copy import copy
from dataclasses import asdict, replace
from time import perf_counter_ns
from unicodedata import category
from uuid import uuid4

from . import sen3
from shizuru.capture import status
from .sen3_positioning import (bind_reading_rows, map_item_notice, map_notice_row, map_page, map_reading_block,
                               map_ruby_page, map_trailing_empty_page)


SYSTEM_COLOR = {"family": "system-color", "entry": "exact-start"}
VOICED_NOTICE = {"voiced-notice": "#T#8C#800W", "separator-voiced-notice": "#8C#800W"}
NOTEBOOK_HEIGHT = 32
NOTEBOOK_PITCH = 36
NOTEBOOK_MAX_ADVANCE = 26
BATTLE_HEIGHT = 36
BATTLE_PITCH = 40
BATTLE_MAX_ADVANCE = 29.25
BOOK_CONTROL = re.compile(r"#(?:00[03]c|[1-9][0-9]?R[^#\n]+#|-(?:656|706|810)y)")
QUEST_FIELDS = {
    "notebook": ("title", "description", "progress"),
    "envelope": ("row",),
    "sheet": ("row", "title", "request"),
}


def native_cells_in_bounds(cells):
    return all(0 <= cell.left < cell.right <= 1920 and 0 <= cell.top < cell.bottom <= 1080 for cell in cells)


def positioning_source(*, shadow=False, specimens=False, ocr=False, mouse_lookup=None,
                       active_voice=False, notebook=False, battle=False, battle_lookup=False, book=False, profile=False,
                       quest=False, quest_lookup=False, vm=False):
    names = ("sen3_sample.js", "sen3_active.js")
    if shadow:
        names += ("sen3_shadow.js",)
    if specimens:
        names += ("sen3_specimens.js",)
    flags = ('const SHIZURU_NATIVE_SHADOW = true;\n' if shadow else '') + ('const SHIZURU_OCR = true;\n' if ocr else '')
    if mouse_lookup is not None:
        names += ("sen3_mouse.js",)
        flags += f'const SHIZURU_MOUSE_EVENT = {json.dumps(f"Local\\ShizuruMouse-{mouse_lookup}")};\n'
    if battle_lookup:
        flags += "const SHIZURU_BATTLE_LOOKUP = true;\n"
    if quest_lookup:
        flags += "const SHIZURU_QUEST_LOOKUP = true;\n"
    for enabled, label, filename in ((active_voice, "Active Voice", "sen3_active_voice.js"),
                                     (notebook, "Battle Notebook", "sen3_notebook.js"),
                                     (battle or battle_lookup, "Battle panel", "sen3_battle.js"),
                                     (book, "Book", "sen3_book.js"),
                                     (profile, "Character profile", "sen3_profile.js"),
                                     (quest or quest_lookup, "Quest", "sen3_quest.js"),
                                     (vm, "Vantage Masters", "sen3_vm.js")):
        if enabled:
            try:
                flags += sen3.SCRIPT.with_name(filename).read_text(encoding="utf-8") + "\n"
            except (OSError, UnicodeError):
                status(f"{label} unavailable: could not load the optional observer.")
    source = sen3.capture_source(*names)
    return '"use strict";\n' + flags + source if flags else source


def lookup_projection(text, invisible_spans=()):
    """Use confirmed half-open capture-scalar spans to derive dictionary input."""
    keep = []
    cursor = 0
    for start, end in invisible_spans:
        if type(start) is not int or type(end) is not int or not cursor <= start < end <= len(text):
            raise ValueError("invalid invisible command span")
        keep.extend(range(cursor, start))
        cursor = end
    keep.extend(range(cursor, len(text)))
    return "".join(text[index] for index in keep), keep


def system_reading_projection(text, form, plan=None):
    """Project retained commands only after the guarded parser consumed them."""
    if form == "separator-1C" and re.fullmatch(r"#1C[^#]+", text):
        spans = [(0, 3)]
    elif form == "inline-color" and re.fullmatch(r"[^#\n]+#1C[^#\n]+\n#3C[^#\n]+#1C[^#\n]+", text):
        spans = [match.span() for match in re.finditer(r"#[13]C", text)]
    elif form == "paired-colors" and re.fullmatch(r"(?:[^#\n]+#3C[^#\n]+#1C[^#\n]+\n){2}[^#\n]+", text):
        spans = [match.span() for match in re.finditer(r"#[13]C", text)]
    elif form == "quest-notice" and "#" not in text and "\n" not in text:
        spans = []
    elif form == "item-notice" and "#" not in text:
        rows = text.split("\n")
        splits = plan.get("splits") if isinstance(plan, dict) else None
        if (not isinstance(splits, list) or not 1 <= len(rows) <= 3 or len(splits) != len(rows)
                or plan != {"family": "system-notice", "form": form, "splits": splits}):
            return None
        for row, split in zip(rows, splits):
            if (type(split) is not int or not 0 < split < len(row) or not row[:split].strip()
                    or not row[split:].strip() or any(category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in row)
                    or len(row[:split].encode("utf-8")) >= 255):
                return None
        spans = []
    elif isinstance(form, str) and form in VOICED_NOTICE:
        prefix = VOICED_NOTICE[form]
        body = text[len(prefix):]
        if not text.startswith(prefix) or "#" in body or body.count("\n") > 1 or re.match(r"[A-Za-z0-9_\[\]]", body):
            return None
        spans = [(0, len(prefix))]
    elif form in ("separator-color", "trailing-color") and "#" not in text:
        spans = []
    else:
        return None
    projected, indices = lookup_projection(text, spans)
    if "\\" in projected or any(not row.strip() for row in projected.split("\n")):
        return None
    return projected, indices


def map_system_notice(capture, form, plan, runs):
    projection = system_reading_projection(capture, form, plan)
    if (projection is None or form not in ("quest-notice", "item-notice", "trailing-color", *VOICED_NOTICE)
            or not isinstance(runs, list) or any("role" in run or "charIndex" in run for run in runs)):
        raise ValueError("invalid system notice projection")
    text, indices = projection
    detail = {"lookup_text": text, "presentation": plan}
    if form == "quest-notice":
        cells, detail["notice_boundary"] = map_notice_row(text, runs, plan.get("split"))
    elif form == "item-notice":
        cells, detail["notice_boundaries"] = map_item_notice(text, runs, plan["splits"])
    else:
        if "split" in plan or (form == "trailing-color" and "\n" in text):
            raise ValueError("invalid system notice segments")
        cells = map_page(text, runs, measured_advances=True)
        if text != capture:
            cells = tuple(replace(cell, char_index=indices[cell.char_index]) for cell in cells)
            detail["lookup_indices"] = indices
    if not native_cells_in_bounds(cells):
        raise ValueError("system notice outside native viewport")
    return cells, detail


def composition_capture_prefix(presentation, voice_entry):
    entry, prefix = presentation.get("entry"), presentation.get("prefix")
    if entry not in ("exact-start", "separator") or voice_entry not in (None, entry):
        return None
    key = f"{entry}:{'voiced' if voice_entry else 'unvoiced'}"
    if prefix not in sen3.PREFIX_COMPOSITIONS[key] and prefix not in sen3.PREFIX_COMPOSITIONS["popup:" + key]:
        return None
    # Capture removes a leading size before numeric cleanup, so #4K#4S
    # retains #4S. An exposed leading motion command disappears afterwards.
    prefix = prefix.removeprefix("#4S")
    return re.sub(r"#(?:E\[[0-9]+\]|[EMB]_[0-9]+|[0-9]*[KU]|k)", "", prefix).removeprefix("#M_A")


def map_measured_projection(capture, runs, retained, spans):
    expected = [[0, len(retained)]] if retained else []
    if (not capture.startswith(retained) or spans != expected
            or any(type(index) is not int for span in spans for index in span)):
        raise ValueError("invalid measured prefix projection")
    text, indices = lookup_projection(capture, spans)
    if "#" in text or any(not row.strip() for row in text.split("\n")):
        raise ValueError("invalid measured prefix body")
    cells = map_page(text, runs, measured_advances=True)
    projection = {"lookup_text": text}
    if spans:
        cells = tuple(replace(cell, char_index=indices[cell.char_index]) for cell in cells)
        projection["lookup_indices"] = indices
    return cells, projection


def capture_clock(stamp):
    # Receipt time cannot prove freshness across a focus or viewport change.
    return (isinstance(stamp, str) and len(stamp) <= 20 and stamp.isascii() and stamp.isdigit()
            and 0 < int(stamp) <= perf_counter_ns())


class MonsterDescription:
    """One display-bound Japanese description with a surface-specific lifetime."""

    specimens = None

    def __init__(self, active, surface, layout, *, english=False):
        self.active = active
        self.surface = surface
        self.layout = layout
        self.english = english
        self.session_id = active.session_id
        self.last_id = 0
        self.page_id = None
        self.projection = None
        self.ocr = None

    def emit(self, event):
        # OCR uses page IDs internally. Keep surface IDs out of dialogue diagnostics.
        occurrence = event.pop("page_id")
        self.active.emit({**event, "type": self.surface + "-ocr", "occurrence_id": occurrence})

    def publish(self, state, cells=(), **detail):
        self.active.emit({"type": self.surface, "session_id": self.session_id, "occurrence_id": self.page_id,
                          "state": state, "cells": [asdict(cell) for cell in cells], **detail})

    def retire(self, reason):
        if self.page_id is None:
            return
        if self.ocr is not None:
            self.ocr.retire(perf_counter_ns())
        self.publish("invalidated", reason=reason)
        self.page_id = self.projection = None

    def row_bounds(self, text, origin):
        # Exclude other fields. This envelope never supplies a character box.
        if self.layout is None or not isinstance(origin, dict):
            return None
        height, pitch, max_advance = self.layout
        x, y = origin.get("x"), origin.get("y")
        if (type(x) not in (int, float) or type(y) not in (int, float) or
                not 0 <= x < 1920 or not 0 <= y < 1080):
            return None
        bounds = {}
        start = 0
        for row in text.split("\n"):
            if y + height > 1080:
                return None
            area = x, y, x + max_advance * len(row), y + height
            bounds.update(dict.fromkeys(range(start, start + len(row)), area))
            start += len(row) + 1
            y += pitch
        return bounds

    def handle(self, payload):
        occurrence = payload.get("occurrenceId")
        state = payload.get("state")
        if type(occurrence) is not int or not 0 < occurrence < 2 ** 53:
            return
        if state == "pending" and occurrence > self.last_id:
            self.retire("replaced")
            self.last_id = occurrence
            stamp, text = payload.get("capturedNs"), payload.get("text")
            # Only plain descriptions with verified authored line breaks are admitted.
            if (not capture_clock(stamp) or not isinstance(text, str) or len(text) > 4096 or
                    any(not row.strip() for row in text.split("\n")) or "#" in text or "\\" in text or
                    any(c != "\n" and category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in text)):
                return
            bounds = self.row_bounds(text, payload.get("origin"))
            if not bounds and not self.english:
                return
            self.page_id = occurrence
            if bounds:
                self.projection = lookup_projection(text)
                self.x, self.y = bounds[0][:2]
            self.position_revision = 0
            self.native = False
            if self.ocr is not None:
                self.ocr.reset(stamp, row_bounds=bounds)
                if bounds:
                    self.ocr.bound_ns = int(stamp)
                self.active.ocr.interrupt_obsolete(int(stamp))
            detail = {}
            identity = payload.get("identity")
            if self.english and isinstance(identity, dict) and identity.keys() == {"key"}:
                detail["identity"] = {"key": identity["key"], "japanese_text": text}
            self.publish("pending", captured_ns=stamp, dismissal_bound=True, scalar_count=len(text), **detail)
        elif occurrence == self.page_id and state == "invalidated":
            reason = payload.get("reason")
            self.retire(reason if isinstance(reason, str) and re.fullmatch("[a-z0-9-]+", reason) else "retired")
        elif occurrence == self.page_id and state == "sampled" and self.projection is not None and not self.native:
            text, _ = self.projection
            height, pitch, _ = self.layout
            try:
                runs = payload["runs"]
                if not isinstance(runs, list) or any(
                    not isinstance(run, dict) or any(type(run[k]) not in (int, float) for k in ("x", "y")) or
                    run["x"] != self.x or run["y"] != self.y + i * pitch or
                    run["height"] != height or not isinstance(run["advances"], list)
                    for i, run in enumerate(runs)
                ):
                    raise ValueError("invalid description rows")
                cells = map_page(text, runs, measured_advances=True)
                if not native_cells_in_bounds(cells):
                    raise ValueError("description rows outside native viewport")
            except (KeyError, TypeError, ValueError, OverflowError):
                # Preserve independently eligible OCR even if the native pass is incomplete.
                self.active.emit({"type": self.surface + "-native", "session_id": self.session_id,
                                  "occurrence_id": occurrence, "state": "unavailable", "reason": "invalid-rows"})
                return
            self.native = True
            if self.ocr is not None:
                self.ocr.native = "qualified"
            self.position_revision += 1
            self.publish("sampled", cells, position_revision=self.position_revision, position_source="native-qualified",
                         dismissal_bound=True, lookup_text=text)


class ReadingBlock:
    """An independently positioned dictionary source within a grouped display."""

    specimens = None

    def __init__(self, display, occurrence, index, stamp, block):
        self.display = display
        self.session_id = display.active.session_id
        self.page_id = occurrence
        self.index = index
        self.position_revision = 0
        self.native = False
        self.text = text = block["text"]
        if (not isinstance(text, str) or "\\" in text
                or any(c != "\n" and category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in text)):
            raise ValueError("invalid reading text")
        hidden = block.get("hidden", [])
        self.role = None
        if display.surface == "book":
            expected = [list(m.span()) for m in BOOK_CONTROL.finditer(text)]
        elif display.surface == "profile":
            # The profile name precedes the separately drawn colored title.
            expected = [[0, 5]] if index == 1 and text.startswith("#147c") else []
        else:
            self.role = block["role"]
            expected = []
        if hidden != expected:
            raise ValueError("unexpected reading controls")
        self.projection = projected, indices = lookup_projection(text, hidden)
        if not projected.strip() or "#" in projected:
            raise ValueError("unsupported reading text")
        self.rows = bounds = None
        if "rows" in block:
            self.rows, bounds = bind_reading_rows(text, indices, block["rows"])
        self.ocr = None
        if display.active.ocr is not None and display.surface != "quest":
            self.ocr = display.active.ocr.lookup_surface(self)
            self.ocr.reset(stamp, row_bounds=bounds)
            if bounds:
                self.ocr.bound_ns = int(stamp)

    def emit(self, event):
        # A late OCR diagnostic still belongs to its original display and block.
        event.pop("page_id")
        self.display.active.emit({**event, "type": self.display.surface + "-ocr",
                                  "occurrence_id": self.page_id, "block_index": self.index})

    def publish(self, state, cells, **detail):
        if self.role is not None:
            detail["role"] = self.role
        self.display.publish(state, block_index=self.index, cells=[asdict(cell) for cell in cells], **detail)

    def measure(self, runs):
        if self.native:
            return
        text, indices = self.projection
        try:
            cells = map_reading_block(self.text, indices, self.rows, runs)
            if not native_cells_in_bounds(cells):
                raise ValueError("reading block outside native viewport")
        except (KeyError, TypeError, ValueError, OverflowError):
            self.display.active.emit({"type": self.display.surface + "-native", "session_id": self.session_id,
                                      "occurrence_id": self.page_id, "block_index": self.index,
                                      "state": "unavailable", "reason": "invalid-rows"})
            return
        self.native = True
        if self.ocr is not None:
            self.ocr.native = "qualified"
        self.position_revision += 1
        self.publish("sampled", cells, position_revision=self.position_revision, position_source="native-qualified",
                     dismissal_bound=True, lookup_text=text, lookup_indices=indices)


class ReadingDisplay:
    """One currently displayed set. Replacement retires every block together."""

    def __init__(self, active, surface, *, lookup=True, english=False):
        self.active = active
        self.surface = surface
        self.lookup = lookup
        self.english = english
        self.last_id = 0
        self.occurrence = None
        self.blocks = ()

    def publish(self, state, **detail):
        self.active.emit({"type": self.surface, "session_id": self.active.session_id,
                          "occurrence_id": self.occurrence, "state": state, **detail})

    def retire(self, reason):
        if self.occurrence is None:
            return
        now = perf_counter_ns()
        for block in self.blocks:
            if block.ocr is not None:
                block.ocr.retire(now)
        self.publish("invalidated", reason=reason)
        self.blocks = ()
        self.occurrence = None

    def handle(self, payload):
        occurrence, state = payload.get("occurrenceId"), payload.get("state")
        if type(occurrence) is not int or not 0 < occurrence < 2 ** 53:
            return
        if state == "pending" and occurrence > self.last_id:
            self.retire("replaced")
            self.last_id = occurrence
            stamp = payload.get("capturedNs")
            if not capture_clock(stamp):
                return
            blocks = payload.get("blocks") if self.lookup else []
            detail = {}
            quest = self.surface == "quest"
            if quest:
                surface = payload.get("surface")
                if not isinstance(surface, str) or surface not in QUEST_FIELDS:
                    return
                detail["surface"] = surface
                key, title = payload.get("key"), payload.get("title")
                if self.english and type(key) is int and isinstance(title, str) and title:
                    detail["identity"] = {"key": key, "japanese_text": title}
            elif not blocks:
                return
            try:
                # Apply the overlay's existing bound to the whole visible set.
                if not isinstance(blocks, list) or len(blocks) > 4096:
                    raise ValueError("invalid reading blocks")
                count = sum(len(block["text"]) for block in blocks)
                if count > 4096:
                    raise ValueError("reading set too large")
                if quest and any(block["role"] not in QUEST_FIELDS[surface] or "rows" not in block for block in blocks):
                    raise ValueError("invalid quest field")
                self.blocks = tuple(ReadingBlock(self, occurrence, i, stamp, block) for i, block in enumerate(blocks))
            except (KeyError, TypeError, ValueError, OverflowError):
                if not quest:
                    return
                # A verified quest selection owns the view even without usable geometry.
                self.blocks, count = (), 0
            self.occurrence = occurrence
            if self.active.ocr is not None:
                self.active.ocr.interrupt_obsolete(int(stamp))
            self.publish("pending", captured_ns=stamp, dismissal_bound=True, block_count=len(self.blocks),
                         scalar_count=count, **detail)
        elif occurrence == self.occurrence and state == "invalidated":
            reason = payload.get("reason")
            self.retire(reason if isinstance(reason, str) and re.fullmatch("[a-z0-9-]+", reason) else "retired")
        elif occurrence == self.occurrence and state == "sampled":
            index = payload.get("blockIndex")
            if type(index) is int and 0 <= index < len(self.blocks):
                self.blocks[index].measure(payload.get("runs"))


class ActivePageDiagnostics:
    def __init__(self, emit=None, *, shadow=False, active_voice=False, notebook=False,
                 battle=False, battle_lookup=False, book=False, profile=False, quest=False, quest_lookup=False):
        self.session_id = uuid4().hex
        self.emit = emit if emit is not None else self.log
        self.last_id = 0
        self.page_id = None
        self.active_voice = active_voice and emit is not None
        self.last_voice_id = 0
        self.voice_id = None
        self.notebook = self.battle = None
        self.book = ReadingDisplay(self, "book") if book and emit is not None else None
        self.profile = ReadingDisplay(self, "profile") if profile and emit is not None else None
        self.vm = None
        self.quest = None
        if (quest or quest_lookup) and emit is not None:
            self.quest = ReadingDisplay(self, "quest", lookup=quest_lookup, english=quest)
        if notebook and emit is not None:
            layout = NOTEBOOK_HEIGHT, NOTEBOOK_PITCH, NOTEBOOK_MAX_ADVANCE
            self.notebook = MonsterDescription(self, "notebook", layout)
        if (battle or battle_lookup) and emit is not None:
            layout = (BATTLE_HEIGHT, BATTLE_PITCH, BATTLE_MAX_ADVANCE) if battle_lookup else None
            self.battle = MonsterDescription(self, "battle", layout, english=battle)
        self.text = None
        self.position_revision = 0
        self.shadow_enabled = shadow
        self.shadow_finished = False
        self.specimens = None
        self.ocr = None
        self.projection = None
        self.script_identity = None
        self.composition_plan = None
        self.system_plan = False
        self.notice_plan = None
        self.system_reading = None

    def for_specimen_drain(self):
        diagnostics = copy(self)
        diagnostics.emit = lambda _event: None
        diagnostics.ocr = None
        diagnostics.active_voice = False
        diagnostics.notebook = diagnostics.battle = diagnostics.book = diagnostics.profile = None
        diagnostics.quest = diagnostics.vm = None
        return diagnostics

    @staticmethod
    def log(event):
        status(json.dumps(event, ensure_ascii=False, allow_nan=False))

    def publish(self, state, cells=(), *, event_type="active-page", **detail):
        event = {
            "type": event_type, "session_id": self.session_id, "page_id": self.page_id,
            "text": self.text, "state": state, "visibility": "unverified",
            "cells": [asdict(cell) for cell in cells], **detail,
        }
        if self.specimens is not None:
            self.specimens.position(event)
        self.emit(event)

    def publish_position(self, state, cells=(), *, invisible_spans=(), **detail):
        if state == "sampled" and invisible_spans:
            text, indices = lookup_projection(self.text, invisible_spans)
            detail.update(lookup_text=text, lookup_indices=indices)
        if self.ocr is not None:
            native_eligible = (state == "sampled" and detail.get("dismissal_bound") is True and cells and
                               native_cells_in_bounds(cells))
            if not native_eligible and (self.ocr.native == "qualified" or self.ocr.should_preserve_position()):
                if self.ocr.native != "qualified":
                    self.ocr.native = "failed"
                self.publish(state, cells, event_type="position-native", position_source="native-qualified", **detail)
                return
            self.ocr.native = "qualified" if native_eligible else "failed"
        self.position_revision += 1
        self.publish(state, cells, position_revision=self.position_revision,
                     position_source="native-qualified", **detail)

    def publish_shadow(self, payload):
        if not self.shadow_enabled or self.shadow_finished:
            return
        self.shadow_finished = True
        outcome = payload["outcome"]
        position = {}
        if outcome == "sampled":
            try:
                text, indices = lookup_projection(self.text, payload["invisible"])
                cells = payload["cells"]
                expected = [index for index in indices if self.text[index] not in "\r\n"]
                if not expected or [cell["char_index"] for cell in cells] != expected:
                    raise ValueError("shadow cells do not match the capture projection")
                position = {"cells": cells, "lookup_text": text, "lookup_indices": indices}
            except (KeyError, TypeError, ValueError):
                outcome = "unavailable"
                payload = {**payload, "reason": "invalid-shadow-projection"}
        event = {
            "type": "position-shadow", "session_id": self.session_id, "page_id": self.page_id,
            "position_source": "native-shadow", "outcome": outcome, **position,
            **{key: payload[key] for key in ("reason", "attempts", "elapsed_ms", "counts", "rejections")
               if key in payload},
        }
        if self.specimens is not None:
            self.specimens.position(event)
        self.emit(event)

    def clear(self, reason=None, retired_ns=None):
        # The capture host clears the attachment before draining the OCR worker.
        if reason is None:
            self.retire_voice("session-end")
            if self.vm is not None:
                self.vm.close()
            for description in (self.notebook, self.battle, self.book, self.profile, self.quest):
                if description is not None:
                    description.retire("session-end")
        self.clear_page(reason, retired_ns)

    def clear_page(self, reason=None, retired_ns=None):
        if self.page_id is not None:
            self.script_identity = None
            self.composition_plan = None
            self.system_plan = False
            self.notice_plan = None
            self.system_reading = None
            if self.ocr is not None:
                self.ocr.retire(retired_ns or perf_counter_ns())
            self.publish_shadow({"outcome": "interrupted", "reason": reason or "occurrence-retired"})
            self.publish("invalidated", **({"reason": reason} if reason else {}))
            self.page_id = None
            self.text = None

    def retire_voice(self, reason):
        if self.voice_id is not None:
            self.emit({"type": "active-voice", "session_id": self.session_id, "occurrence_id": self.voice_id,
                       "state": "invalidated", "reason": reason})
            self.voice_id = None

    def handle_voice(self, payload):
        occurrence = payload.get("occurrenceId")
        if type(occurrence) is not int or not 0 < occurrence < 2 ** 53:
            return
        if payload.get("state") == "invalidated" and occurrence == self.voice_id:
            self.retire_voice(payload.get("reason"))
        elif payload.get("state") == "pending" and occurrence > self.last_voice_id:
            self.retire_voice("replaced")
            self.last_voice_id = occurrence
            stamp = payload.get("capturedNs")
            if not capture_clock(stamp):
                return
            self.voice_id = occurrence
            self.emit({"type": "active-voice", "session_id": self.session_id, "occurrence_id": occurrence,
                       "state": "pending", "captured_ns": stamp, "identity": payload.get("identity")})

    def handle(self, payload):
        kind = payload.get("type")
        if kind in ("vm", "vm-hook"):
            if self.vm is not None and payload.get("game") == sen3.GAME_ID:
                self.vm.handle(payload)
            return
        if kind in ("notebook", "notebook-hook", "battle", "battle-hook", "book", "book-hook",
                    "profile", "profile-hook", "quest", "quest-hook"):
            description = getattr(self, kind.removesuffix("-hook"))
            if description is not None and payload.get("game") == sen3.GAME_ID:
                if kind == description.surface:
                    description.handle(payload)
                elif payload.get("state") in ("ready", "unavailable"):
                    if payload["state"] == "unavailable":
                        description.retire("observer-unavailable")
                    self.emit({"type": kind, "session_id": self.session_id, "state": payload["state"]})
            return
        if kind in ("active-voice", "active-voice-hook"):
            if self.active_voice and payload.get("game") == sen3.GAME_ID:
                if kind == "active-voice":
                    self.handle_voice(payload)
                elif payload.get("state") in ("ready", "unavailable"):
                    self.emit({"type": kind, "session_id": self.session_id, "state": payload["state"]})
            return
        if kind == "mouse-lookup" and payload.get("state") in ("ready", "unavailable"):
            self.emit({"type": kind, "session_id": self.session_id, "state": payload["state"],
                       "reason": str(payload.get("reason", ""))})
            return
        page_id = payload.get("pageId")
        if type(page_id) is not int:
            return
        if kind == "dialogue":
            text = payload.get("text")
            if page_id > self.last_id and payload.get("game") == sen3.GAME_ID and isinstance(text, str):
                self.clear_page()
                self.last_id = self.page_id = page_id
                self.text = text
                self.position_revision = 0
                self.shadow_finished = False
                timing = {}
                if "capturedNs" in payload:
                    stamp = payload["capturedNs"]
                    timing["captured_ns"] = stamp if isinstance(stamp, str) and stamp.isascii() and stamp.isdigit() else None
                if self.ocr is not None:
                    self.projection = lookup_projection(text)
                    self.ocr.reset(timing.get("captured_ns"))
                self.script_identity = payload.get("script_identity")
                identity = {key: payload[key] for key in ("script_identity", "script_identity_status") if key in payload}
                plan, voice = payload.get("nativePlan"), payload.get("voiceEntry")
                admission = {}
                self.system_plan = plan == SYSTEM_COLOR and voice is None
                self.system_reading = payload.get("systemReading")
                if self.system_plan:
                    admission = {"native_admission": "system-color", "presentation": plan}
                elif isinstance(plan, dict) and plan.get("family") == "system-notice":
                    self.notice_plan = plan
                    if voice is None and plan.get("form") == self.system_reading and self.system_reading is not None:
                        admission = {"native_admission": "system-notice", "presentation": plan}
                    else:
                        self.notice_plan = {}
                elif isinstance(plan, dict) and plan.get("family") == "prefix-composition":
                    # Even a malformed declaration must not fall back to ordinary rows.
                    self.composition_plan = (plan.get("entry"), voice, plan.get("prefix"))
                    if composition_capture_prefix(plan, voice) is not None:
                        admission = {"native_admission": "prefix-composition", "presentation": plan}
                        if voice is not None:
                            admission["voice_entry"] = voice
                self.publish("pending", **timing, **identity, **admission)
            return
        if page_id != self.page_id:
            return
        if kind == "page-invalidated":
            stamp = payload.get("retiredNs")
            retired = int(stamp) if isinstance(stamp, str) and stamp.isascii() and stamp.isdigit() else None
            self.clear_page(payload.get("reason"), retired)
        elif (kind == "script-identity" and payload.get("game") == sen3.GAME_ID
              and "script_identity_status" in payload):
            self.script_identity = payload.get("script_identity")
            identity = {key: payload[key] for key in ("script_identity", "script_identity_status") if key in payload}
            self.publish(payload.get("script_identity_status"), event_type="script-identity", **identity)
        elif kind == "page-lookup-bound" and self.ocr is not None:
            stamp = payload.get("boundNs")
            if isinstance(stamp, str) and stamp.isascii() and stamp.isdigit() and self.ocr.capture_ns:
                bound = int(stamp)
                if self.ocr.capture_ns <= bound <= perf_counter_ns():
                    if self.system_reading != payload.get("systemReading"):
                        return
                    if self.system_reading is not None:
                        projection = system_reading_projection(self.text, self.system_reading, self.notice_plan)
                        if projection is None:
                            return
                        self.projection = projection
                    self.ocr.bound_ns = bound
        elif kind == "page-shadow":
            self.publish_shadow(payload)
        elif kind == "page-runs":
            error = payload.get("error")
            metadata = {}
            visits = payload.get("visits")
            if type(visits) is int:
                metadata["visits"] = visits
            binding = payload.get("dismissalBound")
            if type(binding) is bool:
                metadata["dismissal_bound"] = binding
            voice_entry = payload.get("voiceEntry")
            if voice_entry in ("exact-start", "separator"):
                metadata["voice_entry"] = voice_entry
            presentation = payload.get("presentation")
            family = presentation.get("family") if isinstance(presentation, dict) else None
            measured_prefix = False
            retained = None
            if self.system_plan or family == "system-color":
                measured_prefix = True
                if self.system_plan and presentation == SYSTEM_COLOR and voice_entry is None:
                    metadata["presentation"] = presentation
                    retained = ""  # The binary command contributes no captured scalars.
            elif self.composition_plan is not None or family == "prefix-composition":
                measured_prefix = True
                if family == "prefix-composition" and self.composition_plan == (
                        presentation.get("entry"), voice_entry, presentation.get("prefix")):
                    retained = composition_capture_prefix(presentation, voice_entry)
                    if retained is not None:
                        metadata["presentation"] = {key: presentation[key] for key in ("family", "entry", "prefix")}
            elif isinstance(presentation, dict):
                entry = presentation.get("entry")
                value = presentation.get("value")
                if family == "P":
                    measured_prefix = True
                    values = ("1", "2") if voice_entry is None else ("1", "2", "4", "7")
                    if entry == "exact-start" and voice_entry in (None, "exact-start") and value in values:
                        metadata["presentation"] = {"family": family, "entry": entry, "value": value}
                        prefix = re.match(r"^#([1247])P(?![A-Za-z0-9_])", self.text)
                        if prefix and prefix[1] == value:
                            retained = prefix[0]
                elif family in ("E/M/B", "E[]", "K") and entry in ("exact-start", "separator"):
                    metadata["presentation"] = {"family": family, "entry": entry}
                    if family == "K" and entry == "exact-start" and value in ("", "1", "2", "4"):
                        metadata["presentation"]["value"] = value
                    expression, motion = presentation.get("expression"), presentation.get("motion")
                    if (family == "E/M/B" and entry == "separator" and motion in ("0", "2", "4")
                            and expression in ("#E_0", "#E_2", "#E_4", "#E_8", "#E[1]", "#E[3]", "#E[5]", "#E[9]")):
                        metadata["presentation"].update(expression=expression, motion=motion)
            trailing_empty_line = payload.get("trailingEmptyLine") is True
            if trailing_empty_line:
                metadata["trailing_empty_line"] = True
            if not error:
                try:
                    measured_advances = payload.get("measuredAdvances") is True
                    segmented_ruby = payload.get("segmentedRuby") is True
                    if (measured_advances or segmented_ruby) and binding is not True:
                        raise ValueError("measured advances require a dismissal-bound page")
                    runs = payload["runs"]
                    if self.system_reading is not None or self.notice_plan is not None or family == "system-notice":
                        if (family != "system-notice" or presentation != self.notice_plan or voice_entry is not None
                                or not measured_advances or segmented_ruby or trailing_empty_line or "invisibleSpans" in payload):
                            raise ValueError("system page has no qualified native geometry")
                        cells, projection = map_system_notice(self.text, self.system_reading, presentation, runs)
                        metadata.update(projection)
                    elif measured_prefix or "invisibleSpans" in payload:
                        if retained is None or not measured_advances or segmented_ruby or trailing_empty_line:
                            raise ValueError("invalid measured prefix projection")
                        if metadata["presentation"]["family"] in ("prefix-composition", "system-color") and (
                                "\\" in self.text or any("role" in run or "charIndex" in run for run in runs)):
                            raise ValueError("invalid measured prefix body")
                        cells, projection = map_measured_projection(
                            self.text, runs, retained, payload.get("invisibleSpans"))
                        if (self.system_plan or self.composition_plan is not None) and not native_cells_in_bounds(cells):
                            kind = "system message" if self.system_plan else "prefix composition"
                            raise ValueError(f"{kind} outside native viewport")
                        metadata.update(projection)
                        if metadata["presentation"]["family"] == "prefix-composition":
                            metadata["presentation"]["capture_prefix"] = len(retained)
                    elif trailing_empty_line:
                        if not measured_advances or segmented_ruby:
                            raise ValueError("trailing empty line requires ordinary measured advances")
                        cells = map_trailing_empty_page(self.text, runs)
                    elif segmented_ruby:
                        cells, correction = map_ruby_page(self.text, runs)
                    else:
                        cells = map_page(self.text, runs, measured_advances=measured_advances)
                except (KeyError, TypeError, ValueError, OverflowError) as mapping_error:
                    error = str(mapping_error)
                else:
                    if segmented_ruby:
                        metadata["ruby_boundary"] = correction
                    if measured_advances or segmented_ruby:
                        metadata["native_lines"] = [
                            {field: run[field] for field in ("x", "y", "height", "advances", "role", "charIndex")
                             if field in run} for run in runs
                        ]
                    self.publish_position("sampled", cells, **metadata)
                    return
            self.publish_position("unavailable", detail=error, **metadata)
