"""Host diagnostics for bounded native positioning during CS3 capture."""

import json
from dataclasses import asdict
from uuid import uuid4

from . import sen3
from .capture import status
from .sen3_positioning import map_page, map_ruby_page, map_trailing_empty_page


def positioning_source():
    scripts = (sen3.SCRIPT.with_name("sen3_sample.js"), sen3.SCRIPT.with_name("sen3_active.js"), sen3.SCRIPT)
    return "\n".join(script.read_text(encoding="utf-8") for script in scripts)


class ActivePageDiagnostics:
    def __init__(self, emit=None):
        self.session_id = uuid4().hex
        self.emit = emit if emit is not None else self.log
        self.last_id = 0
        self.page_id = None
        self.text = None

    @staticmethod
    def log(event):
        status(json.dumps(event, ensure_ascii=False, allow_nan=False))

    def publish(self, state, cells=(), **detail):
        self.emit({
            "type": "active-page", "session_id": self.session_id, "page_id": self.page_id,
            "text": self.text, "state": state, "visibility": "unverified",
            "cells": [asdict(cell) for cell in cells], **detail,
        })

    def clear(self, reason=None):
        if self.page_id is not None:
            self.publish("invalidated", **({"reason": reason} if reason else {}))
            self.page_id = None
            self.text = None

    def handle(self, payload):
        kind = payload.get("type")
        page_id = payload.get("pageId")
        if type(page_id) is not int:
            return
        if kind == "dialogue":
            text = payload.get("text")
            if page_id > self.last_id and payload.get("game") == sen3.GAME_ID and isinstance(text, str):
                self.clear()
                self.last_id = self.page_id = page_id
                self.text = text
                self.publish("pending")
            return
        if page_id != self.page_id:
            return
        if kind == "page-invalidated":
            self.clear(payload.get("reason"))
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
            if isinstance(presentation, dict):
                family, entry = presentation.get("family"), presentation.get("entry")
                if family in ("E/M/B", "E[]", "K") and entry in ("exact-start", "separator"):
                    metadata["presentation"] = {"family": family, "entry": entry}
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
                    if trailing_empty_line:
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
                    self.publish("sampled", cells, **metadata)
                    return
            self.publish("unavailable", detail=error, **metadata)
