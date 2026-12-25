"""Bind a complete selected VM sprite draw to the installed printed effect strips."""

from time import perf_counter_ns

from .sen3_active import capture_clock


_STRIP = [1495, 660, 1795, 820]
_EDGES = ("left", "top", "right", "bottom")
_RETIRE = {"selection-changed", "not-drawn", "binding-lost", "incomplete-pass", "pass-timeout"}
_WARNINGS = {"vm-stack", "vm-owner", "vm-record", "vm-texture", "vm-fields",
             "vm-strip", "vm-destination", "vm-return", "vm-pass"}


def _blocks(printed):
    """Translate strip-local scalar cells, keeping LF, punctuation and gaps."""
    blocks = []
    for block in printed:
        text, cells = block["text"], block["cells"]
        indices = [i for i, c in enumerate(text) if not c.isspace()]
        if not indices or len(indices) != len(cells):
            raise ValueError("incomplete printed row")
        projected = []
        for index, cell in zip(indices, cells):
            left, top, right, bottom = (cell[edge] for edge in _EDGES)
            if (type(cell["char_index"]) is not int or cell["char_index"] != index or
                    not (0 <= left < right <= 300 and 0 <= top < bottom <= 160)):
                raise ValueError("invalid printed cell")
            projected.append(dict(char_index=index, left=left + _STRIP[0], top=top + _STRIP[1],
                                  right=right + _STRIP[0], bottom=bottom + _STRIP[1]))
        blocks.append({"lookup_text": text, "cells": projected})
    return blocks


class VmPreview:
    """One attachment. Display IDs also change on same-card viewport recovery."""

    def __init__(self, active, pid, viewport, image, *, lookup, english):
        self.active, self.pid, self.viewport = active, pid, viewport
        self.lookup, self.english = lookup, english
        self.ready = self.closed = False
        self.warned = set()
        self.serial = self.draw_id = self.last_ns = 0
        self.occurrence = self.epoch = self.candidate = None
        try:
            # The capture host has verified the image. Prepare once before
            # attachment, never on a frame callback or on the game's thread.
            from .sen3_vm_assets import open_vm_assets
            self.assets = open_vm_assets(image, lookup=lookup, english=english)
        except Exception:
            # This optional provider cannot take down unrelated surfaces.
            # Reader errors can include private paths or malformed text.
            self.assets = None

    def _report(self, state, **details):
        if state == "warning":
            if details["reason"] in self.warned:
                return
            self.warned.add(details["reason"])
        self.active.emit(dict(type="vm-hook", session_id=self.active.session_id, state=state, **details))

    def _retire(self, reason):
        if self.occurrence is not None:
            self.active.emit(dict(type="vm", session_id=self.active.session_id, occurrence_id=self.occurrence,
                                  state="invalidated", captured_ns=str(perf_counter_ns()), reason=reason))
            self.occurrence = self.epoch = None

    def close(self):
        self.closed = True
        self._retire("session-end")
        self.candidate = self.assets = None

    def handle(self, payload):
        if self.closed:
            return
        state = payload.get("state")
        if payload["type"] == "vm-hook":
            if state == "warning" and self.ready:
                reason = payload.get("reason")
                if isinstance(reason, str) and reason in _WARNINGS:
                    self._report("warning", reason=reason)
            if state not in ("ready", "unavailable"):
                return
            self.ready = state == "ready" and self.assets is not None and bool(self.assets.cards)
            if not self.ready:
                self.candidate = None
                self._retire("observer-unavailable")
            self._report("ready" if self.ready else "unavailable")
            if self.assets is not None:
                for reason in self.assets.warnings:
                    self._report("warning", reason=reason)
            return
        draw_id = payload.get("occurrenceId")
        if not self.ready or type(draw_id) is not int or not 0 < draw_id < 2**53:
            return
        if state == "invalidated" and draw_id == self.draw_id:
            self.candidate = None
            reason = payload.get("reason")
            self._retire(reason if isinstance(reason, str) and reason in _RETIRE else "retired")
            return
        if state == "displayed" and draw_id > self.draw_id:
            self._retire("replaced")
            self.draw_id, self.candidate = draw_id, None
            key = payload.get("key")
            if type(key) is not int or key not in self.assets.cards:
                return
            x, y = key % 6 * 300, 2576 + key // 6 * 160
            if (payload.get("uv") != [x, y, x + 300, y + 160] or payload.get("strip") != _STRIP or
                    payload.get("fields") != self.assets.cards[key].fields):
                self._report("warning", reason="unverified-draw")
                return
            self.candidate = key
        elif state != "redraw" or draw_id != self.draw_id or self.candidate is None:
            return
        stamp = payload.get("capturedNs")
        if not capture_clock(stamp) or int(stamp) <= self.last_ns:
            self.candidate = None
            self._retire("invalid-clock")
            return
        self.last_ns = int(stamp)
        view = self.viewport.latest(self.pid)
        if (not view or not view["full_client"] or view["state"] != "fullscreen-window" or
                (view["Width"], view["Height"]) != (1920, 1080) or not view["hwnd"] or
                view["epoch"] <= 0 or not 0 < int(view["epoch_ns"]) < self.last_ns):
            self._retire("viewport-changed")
            return
        if self.epoch != view["epoch"]:
            self._retire("viewport-changed")
            self._display(self.candidate, view["epoch"], stamp)

    def _display(self, key, epoch, stamp):
        # Check file identity on every new display, including refocus. A
        # routine redraw neither rereads the files nor sends another image.
        try:
            card = self.assets.current(key)
        except Exception:
            card = None
        if card is None or card.fields != self.assets.cards[key].fields:
            self.candidate = None
            self._report("warning", reason="changed-resource")
            return
        try:
            blocks = _blocks(card.blocks) if self.lookup else []
        except (KeyError, TypeError, ValueError, OverflowError):
            blocks = []
            self._report("warning", reason="invalid-printed-blocks")
        png = card.english_png if self.english else None
        if self.english and self.assets.cards[key].english_png and not png:
            self._report("warning", reason="changed-english-resource")
        if not blocks and not png:
            self.candidate = None
            return
        self.serial += 1
        self.epoch, self.occurrence = epoch, self.serial
        if self.active.ocr is not None:
            self.active.ocr.interrupt_obsolete(int(stamp))
        self.active.emit(dict(type="vm", session_id=self.active.session_id, state="displayed",
                              occurrence_id=self.occurrence, card_key=key, strip=dict(zip(_EDGES, _STRIP)),
                              viewport_epoch=epoch, dismissal_bound=True, captured_ns=stamp,
                              blocks=blocks, english_png=png))
