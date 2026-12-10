"""Focused, asset-free checks for the #22 replay's publication boundary."""

from copy import deepcopy
import struct
import unittest

from replay import snapshot_candidates, summarize
from tracking import first_mode
from variant10_replay import measured_extent, study_window, trial_area


def bits(f):
    return int.from_bytes(struct.pack("<f", f), "little")


def fixture():
    data = "界".encode() + b"\x02"
    locals_ = bytearray(128)
    struct.pack_into("<f", locals_, 0x80-0x64, 75)
    draw = dict(qpc_ns="103", buffer="body", native_callers=True, glyph_state="terminated", command_flag=0,
                scratch=dict(state="observed", hex=data[:-1].hex()),
                route=dict(status="stack-observed", wrapper_return_rva=0x304fc5, flush_return_rva=0x301fc2,
                           source_offset=len(data)),
                glyphs=[dict(key=ord("界"), metric_hex="00"*11)],
                metrics=dict(x_bits=bits(100), y_bits=bits(75), height_bits=bits(42), stretch_bits=bits(1),
                             fixed=32, half=16, units=48, transform="0x0"))
    inv = dict(caller_rva=0x3019c5, mode=3, source_offset_in_preparation=0, effective_source="0x1000",
               active_source=dict(state="matches-prepared", bytes=len(data)),
               dispatch=[dict(qpc_ns="101", offset=0, cursor="0x1000", parser_locals_hex=locals_.hex())],
               binding=dict(current=True, typed=True, effective="0x1000"), draws=[draw])
    prep = dict(start=0, end=len(data), address="0x1000", hex=data.hex(), state="observed",
                span=dict(start=0, end=len(data), boundary=2, separator=None))
    return dict(session=dict(pid=7), native=dict(prepared=prep, capture_text="界",
                display=dict(captured_ns="100"), invocations=[inv]), viewport=dict(changes=[],
                at_capture=dict(epoch=1, epoch_ns="85", observed_ns="90", pid=7, full_client=True,
                                Width=1920, Height=1080, state="fullscreen-window")))


class EvidenceBoundary(unittest.TestCase):
    def test_first_tracking_evidence(self):
        native = fixture()["native"]
        first = native["invocations"][0]
        first["binding"]["flags"] = 1
        self.assertEqual(first_mode(native), ("off", "null"))
        later = deepcopy(first)
        later["binding"]["flags"] |= 0x40
        loc = bytearray(128)
        struct.pack_into("<Q", loc, 0x68, 0x123400000000)
        later["dispatch"][0].update(qpc_ns="105", parser_locals_hex=loc.hex())
        native["invocations"].insert(0, later)
        del first["dispatch"][0]["parser_locals_hex"]
        self.assertEqual(first_mode(native), ("off", "unknown"))
        first["binding"]["current"] = False
        self.assertEqual(first_mode(native), ("on", "present"))

    def test_prefix_and_later_conflict(self):
        s = fixture()
        v = s["native"]["invocations"][0]
        first, anchor, _ = snapshot_candidates(s)
        self.assertEqual((first, anchor[:2]), ((101, 75), (103, 75)))
        later = deepcopy(v["draws"][0])
        later.update(qpc_ns="110", metrics={**later["metrics"], "y_bits": bits(800)})
        v["draws"].append(later)
        v.update(result="terminal-body-draw", exit_owner={"current": False})
        self.assertEqual(snapshot_candidates(s)[:2], (first, anchor))
        self.assertTrue(summarize(s)["body_miss"])
        self.assertTrue(summarize(s)["draw_band_miss"])

    def test_binding_and_source_fail_closed(self):
        for change in [dict(mode=1), dict(caller_rva=7), dict(binding={"current": False}),
                       dict(active_source={"state": "observed"}),
                       dict(source_offset_in_preparation=1), dict(effective_source="0x9999")]:
            with self.subTest(change=change):
                s = fixture()
                s["native"]["invocations"][0].update(change)
                self.assertEqual(snapshot_candidates(s), (None, None, []))

    def test_draw_roles_and_markers(self):
        for change in [dict(buffer="auxiliary"), dict(buffer="other"), dict(native_callers=False),
                       dict(glyph_state="truncated"), dict(command_flag=1),
                       dict(route={"status": "stack-range"})]:
            s = fixture()
            s["native"]["invocations"][0]["draws"][0].update(change)
            self.assertEqual(snapshot_candidates(s)[:2], ((101, 75), None))

    def test_close_binding_change_and_epoch_between_samples(self):
        for retirement in ("retirement", "binding_change", "viewport"):
            with self.subTest(retirement=retirement):
                s = fixture()
                if retirement == "viewport":
                    s["viewport"]["changes"] = [dict(epoch=2, epoch_ns="102")]
                else:
                    s["native"][retirement] = dict(qpc_ns="102")
                self.assertEqual(snapshot_candidates(s), ((101, 75), None, []))


class Variant10Window(unittest.TestCase):
    def setUp(self):
        self.start = dict(type="research-variant10", phase="start", session_id="session",
                          pageId=2, epoch=3, captured_ns="42", observedNs="43", variant=10,
                          panelY=816, parserY=867, sizeY=240, font=42, inset=51, bottomInset=51,
                          heightOverride=-1, yOverride=-1, label=True)
        self.stop = {**self.start, "phase": "stop", "observedNs": "99",
                     "extents": {"body": {"top": 213, "bottom": 302}, "speaker": {"top": 159, "bottom": 203}}}

    def test_future_escape_cannot_change_bind_band(self):
        start, stop = study_window([self.start, self.stop])
        self.assertEqual(trial_area(start), dict(left=0, right=1920, top=727, bottom=1080))
        self.assertLess(measured_extent(stop)[0], trial_area(start)["top"])
        self.assertIsNone(trial_area(stop))
        for change in (dict(parserY=877), dict(variant=11), dict(heightOverride=24), dict(font=48),
                       dict(sizeY=float("nan")), dict(label=False)):
            self.assertIsNone(trial_area({**start, **change}))

    def test_stale_summary_cannot_extend_observed_lifetime(self):
        for change in (dict(pageId=3), dict(epoch=4), dict(session_id="other"),
                       dict(captured_ns="10"), dict(observedNs="41")):
            self.assertIsNone(study_window([self.start, {**self.stop, **change}])[1])
        self.assertIsNone(study_window([self.start, {"state": "invalidated"}, self.stop])[1])
        self.assertIsNone(study_window([self.start, self.start, self.stop])[1])


if __name__ == "__main__":
    unittest.main()
