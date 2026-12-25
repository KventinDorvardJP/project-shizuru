from concurrent.futures import Future
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from time import perf_counter_ns
import unittest
from unittest.mock import Mock, patch

from shizuru import overlay_backend
from shizuru.engines.phyre.sen3 import sen3_vm_assets
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source
from shizuru.engines.phyre.sen3.sen3_ocr import MS, OcrFallback
from shizuru.engines.phyre.sen3.sen3_specimens import ViewportHistory
from shizuru.engines.phyre.sen3.sen3_vm import VmPreview
from shizuru.engines.phyre.sen3.sen3_vm_assets import VmCard
from shizuru.translation import ProviderUnavailable


TABLE = {name: f"原表{i}" for i, name in enumerate(("name", "range", "flight", "skill", "body", "ability", "magic"))}
BODY = {"text": "一𠮷\n二", "cells": [
    dict(char_index=0, left=40, top=30, right=54, bottom=48),
    dict(char_index=1, left=57, top=30, right=73, bottom=48),
    dict(char_index=3, left=40, top=50, right=54, bottom=68),
]}
CARD = VmCard(TABLE, [BODY], "private-pixels")
HOOK = dict(type="vm-hook", game="sen3", state="ready")


def view(epoch=1, **changes):
    now = str(perf_counter_ns() - 1200 * MS)
    return dict(pid=123, revision=epoch, epoch=epoch, epoch_ns=now, observed_ns=now, State="fullscreen-window",
                Width=1920, Height=1080, X=0, Y=0, Dpi=96, hwnd="456", full_client=True, shift=True) | changes


def draw(number=1, state="displayed", **changes):
    event = dict(type="vm", game="sen3", state=state, occurrenceId=number, capturedNs=str(perf_counter_ns()))
    if state == "displayed":
        event.update(key=0, fields=TABLE, uv=[0, 2576, 300, 2736], strip=[1495, 660, 1795, 820])
    return event | changes


def assets(card=CARD):
    return Mock(cards={0: card, 43: card}, warnings=(), current=Mock(return_value=card))


class VmTests(unittest.TestCase):
    def attach(self, *, reader=None):
        self.rows, self.viewport = [], ViewportHistory()
        self.viewport.add(view())
        self.active = ActivePageDiagnostics(self.rows.append)
        self.reader = reader if reader is not None else assets()
        with patch.object(sen3_vm_assets, "open_vm_assets", return_value=self.reader):
            self.active.vm = VmPreview(self.active, 123, self.viewport, None, lookup=True, english=True)
        self.active.handle(HOOK)
        self.assertEqual(self.rows.pop()["state"], "ready")
        return self.active.handle

    def test_atomic_projection_persists_on_redraw_and_retires_on_detach(self):
        send = self.attach()
        send(draw())
        send(draw(state="redraw"))
        self.reader.current.assert_called_once_with(0)
        shown, = self.rows
        self.assertEqual((shown["session_id"], shown["occurrence_id"], shown["state"], shown["viewport_epoch"]),
                         (self.active.session_id, 1, "displayed", 1))
        self.assertEqual(shown["strip"], dict(left=1495, top=660, right=1795, bottom=820))
        self.assertEqual(shown["english_png"], CARD.english_png)
        block, = shown["blocks"]
        self.assertEqual(block["lookup_text"], BODY["text"])
        self.assertEqual([c["char_index"] for c in block["cells"]], [0, 1, 3])
        self.assertEqual(block["cells"][1], dict(char_index=1, left=1552, right=1568, top=690, bottom=708))
        self.assertNotIn("fields", shown)
        self.active.for_specimen_drain().handle(draw(2))
        self.active.clear()
        send(HOOK)
        send(draw(2))
        self.assertEqual(len(self.rows), 2)
        self.assertEqual(self.rows[-1]["reason"], "session-end")

    def test_recovery_requires_newer_complete_draw_for_this_pid_and_epoch(self):
        send = self.attach()
        send(draw())
        for epoch, invalid in enumerate([dict(State="background"), dict(Width=1280), dict(pid=8),
                                         dict(Height=720), dict(full_client=False), dict(State="windowed"),
                                         dict(hwnd="0")], start=2):
            self.viewport.add(view(epoch, **invalid))
            send(draw(state="redraw"))
        self.assertIsNone(self.active.vm.occurrence)
        pending = draw(state="redraw")
        self.viewport.add(view(9, epoch_ns=pending["capturedNs"]))
        send(pending)
        self.assertEqual(len(self.rows), 2)
        send(draw(state="redraw"))
        self.assertEqual(self.rows[-1]["viewport_epoch"], 9)
        # Paused game: focus is lost and restored with no intervening passes.
        self.viewport.add(view(10, State="background"))
        self.viewport.add(view(11, epoch_ns=str(perf_counter_ns())))
        send(draw(state="redraw"))
        self.assertEqual([r["occurrence_id"] for r in self.rows], [1, 1, 2, 2, 3])
        self.assertEqual(self.reader.current.call_count, 3)
        self.assertEqual(self.rows[-1]["viewport_epoch"], 11)
        send(draw(state="invalidated", reason="not-drawn"))
        send(draw(state="redraw"))
        send(draw())
        self.assertEqual(self.rows[-1]["reason"], "not-drawn")
        self.assertIsNone(self.active.vm.occurrence)

    def test_late_delivery_invalid_slots_mutated_sources_and_unavailable_observer(self):
        send = self.attach()
        send(draw(game="other"))
        send(draw(occurrenceId=True))
        send(draw(occurrenceId=2**53))
        self.assertFalse(self.rows)
        send(draw())
        send(draw(2, key=43, uv=[300, 3696, 600, 3856]))
        send(draw(1, "invalidated"))
        send(draw(1, "redraw"))
        self.assertEqual(self.rows[-1]["card_key"], 43)
        for n, change in enumerate((
                dict(key=False), dict(key=5), dict(key=99), dict(key=-1),
                dict(fields=TABLE | {"magic": "違う"}), dict(uv=[0, 2577, 300, 2737]),
                dict(strip=[1494, 660, 1794, 820]), dict(capturedNs=None),
                dict(capturedNs="1"), dict(capturedNs=str(perf_counter_ns() + 1000000000))), 3):
            send(draw(n, **change))
            send(draw(n, "redraw"))
            self.assertIsNone(self.active.vm.occurrence)
        self.assertEqual([r["card_key"] for r in self.rows if r["state"] == "displayed"], [0, 43])
        send(draw(20))
        send(HOOK | {"state": "unavailable"})
        send(draw(21))
        self.assertEqual(self.rows[-2]["reason"], "observer-unavailable")
        self.assertEqual(self.rows[-1]["state"], "unavailable")

    def test_file_change_and_invalid_cells_preserve_only_independently_verified_output(self):
        send = self.attach()
        send(draw())
        self.reader.current.return_value = None
        send(draw(2))
        self.assertIsNone(self.active.vm.occurrence)
        self.assertEqual(self.rows[-1]["reason"], "changed-resource")
        self.reader.current.return_value = VmCard(TABLE, [BODY], None)
        send(draw(3))
        self.assertIsNone(self.rows[-1]["english_png"])
        self.assertTrue(self.rows[-1]["blocks"])
        cell = BODY["cells"][0] | {"left": -1}
        self.reader.current.return_value = VmCard(TABLE, [BODY | {"cells": [cell, *BODY["cells"][1:]]}], CARD.english_png)
        send(draw(4))
        self.assertEqual(self.rows[-1]["blocks"], [])
        self.assertEqual(self.rows[-1]["english_png"], CARD.english_png)

    def test_diagnostics_do_not_forward_raw_data_or_repeat_failures(self):
        send = self.attach()
        for reason in ("vm-owner", "private-path", TABLE, "vm-owner"):
            send(HOOK | dict(state="warning", reason=reason, fields=TABLE))
        self.assertEqual(self.rows, [dict(type="vm-hook", state="warning", reason="vm-owner",
                                         session_id=self.active.session_id)])

    def test_selected_card_interrupts_older_dialogue_ocr_and_never_schedules_its_own(self):
        send = self.attach()
        ocr = self.active.ocr = OcrFallback(self.active, 123, self.viewport, True, 0, subtitle_placement=True)
        self.addCleanup(ocr.close)
        submit = self.enterContext(patch.object(ocr.pool, "submit", side_effect=lambda *_: Future()))
        stamp = str(perf_counter_ns() - 900 * MS)
        send(dict(type="dialogue", game="sen3", pageId=1, capturedNs=stamp, text="前の場面"))
        send(dict(type="page-lookup-bound", pageId=1, boundNs=stamp))
        ocr.poll()
        self.assertTrue(ocr.stage_current(ocr.job))
        send(draw())
        self.assertFalse(ocr.stage_current(ocr.job))
        ocr.future.set_result(({"alignment": {"state": "localized"}}, [], b""))
        ocr.poll()
        self.assertEqual(self.rows[-1]["disposition"], "stale")
        self.assertEqual(submit.call_count, 1)
        self.assertEqual(ocr.current_surfaces(), ())
        send(draw(state="invalidated"))
        self.assertEqual(ocr.current_surfaces(), (ocr,))

    def test_missing_vm_script_is_isolated_from_other_observers(self):
        read = Path.read_text

        def source(path, **kwargs):
            if path.name == "sen3_vm.js":
                raise FileNotFoundError()
            return read(path, **kwargs)

        baseline = positioning_source(quest=True, book=True, profile=True)
        with (patch.object(Path, "read_text", source),
              patch("shizuru.engines.phyre.sen3.sen3_active.status") as warning):
            self.assertEqual(positioning_source(quest=True, book=True, profile=True, vm=True), baseline)
            warning.assert_called_once()

    def test_backend_flags_independent_of_index_and_missing_provider_without_terminal_content(self):
        for lookup, english, failed in ((False, False, False), (False, True, False), (True, False, False),
                                        (True, True, False), (True, True, True)):
            rows = []

            @contextmanager
            def transport(logging, parent, *, acknowledge):
                self.assertEqual(bool(parent), lookup or english)
                if parent:
                    parent(view())
                yield rows.append, Event()

            def capture(frida, adapter, *, source, overlay, stop):
                self.assertEqual("function installVm(" in source, lookup or english)
                with overlay(123, None) as active:
                    active.handle(HOOK)
                    active.handle(draw())
                    active.handle(dict(type="dialogue", game="sen3", text="他の台詞", pageId=1))
                    active.clear()

            with (self.subTest(lookup=lookup, english=english, failed=failed),
                  patch.object(overlay_backend, "_transport", transport),
                  patch.object(overlay_backend, "run_capture", capture),
                  patch.object(overlay_backend, "open_official_english", side_effect=ProviderUnavailable("missing-index")),
                  patch.object(sen3_vm_assets, "open_vm_assets", return_value=assets(),
                               side_effect=OSError("private-path") if failed else None) as prepare):
                overlay_backend.run_overlay_backend(Mock(), logging=True, lookup=lookup,
                                                    official_index="custom" if english else None)
                self.assertEqual(prepare.call_count, int(lookup or english))
                if prepare.called:
                    prepare.assert_called_once_with(None, lookup=lookup, english=english)
                displays = [r for r in rows if r["type"] == "vm" and r["state"] == "displayed"]
                self.assertEqual(len(displays), int((english or lookup) and not failed))
                if displays:
                    self.assertEqual(bool(displays[0]["blocks"]), lookup)
                    self.assertEqual(bool(displays[0]["english_png"]), english)
                self.assertTrue(any(r["type"] == "active-page" for r in rows))
                self.assertNotIn("private-path", str(rows))
                self.assertNotIn("原表", str(rows))
                self.assertFalse(any("terminal_diagnostic" in r for r in rows if r["type"].startswith("vm")))
