import hashlib
import io
import json
import os
import random
import struct
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics
from shizuru.engines.phyre.sen3.sen3_specimen_replay import active_bytes, operands, read_specimen, source_candidates
from shizuru.engines.phyre.sen3.sen3_specimens import SpecimenLimits, SpecimenWriter, ViewportHistory


def packet(record, *, kind="failure", final=True):
    return {"record_id": record, "page_id": record, "kind": kind, "final": final,
            "first_failure": {"reason": "fixture"} if kind == "failure" else None,
            "transport": {"dropped": 0, "coalesced": 0}, "prepared": {"start": 0, "hex": "e6968702"}}


def synthetic_draw():
    metrics = {key: struct.unpack("<I", struct.pack("<f", value))[0] for key, value in
               {"x_bits": 660, "y_bits": 905, "height_bits": 42, "stretch_bits": 1}.items()}
    metrics.update(fixed=32, half=-1, units=64, transform="0x0")
    return {"native_callers": True, "glyph_state": "terminated", "scratch": {"state": "observed", "hex": "e69687"},
            "glyphs": [{"id": 9, "key": ord("文"), "metric_hex": "3000" + "00" * 9}], "metrics": metrics}


class SpecimenReplayTest(unittest.TestCase):
    def test_raw_glyph_and_cursor_operands_recompute_geometry(self):
        test = synthetic_draw()
        self.assertEqual(operands(test), {"state": "recomputed", "glyphs": 1, "font_key_matches": 1,
                         "origin": [660, 905], "height": 42, "advances": [31.5]})
        raw = active_bytes(packet(1), {"source_offset_in_preparation": 0,
                                     "active_source": {"state": "matches-prepared", "bytes": 4}})
        self.assertEqual(source_candidates(raw, bytes.fromhex(test["scratch"]["hex"]),
                         {"status": "stack-observed", "flush_return_rva": 0x301FC2, "source_offset": 4})["anchored_span"], [0, 3])
        self.assertEqual(source_candidates(raw, b"", {})["state"], "empty-scratch")
        self.assertEqual(source_candidates(raw, raw[:-1], {})["state"], "unanchored")
        test["metrics"]["transform"] = "0x100"
        self.assertEqual(operands(test)["state"], "transform-unavailable")
        test["glyph_state"] = "truncated"
        self.assertEqual(operands(test)["state"], "truncated")

    def test_specimen_payload_is_private_to_transport(self):
        events = Queue()
        for event in [{"type": "ready"}, {"type": "cs3-specimen", "packet": packet(1)},
                      {"type": "dialogue", "game": "sen3", "text": "文", "pageId": 1}]:
            events.put(("message", {"type": "send", "payload": event}))
        events.put(("detached", ("process-terminated", None)))
        diagnostics, specimen = Mock(), Mock()
        with patch("sys.stdout", io.StringIO()) as output, redirect_stderr(io.StringIO()):
            capture.receive(events, "sen3", diagnostics, specimen_message=specimen)
        self.assertEqual(output.getvalue(), "文\n\n")
        self.assertEqual([call.args[0]["type"] for call in diagnostics.handle.call_args_list], ["dialogue"])
        specimen.assert_called_once()

    def test_viewport_selection_does_not_assign_a_later_layout_to_capture(self):
        history = ViewportHistory()
        point = {"pid": 4, "revision": 1, "epoch": 2, "epoch_ns": "9", "observed_ns": "10",
                 "X": 12, "Y": 34, "Width": 1280, "Height": 720, "Dpi": 120, "full_client": True}
        history.add(point)
        history.add({**point, "observed_ns": "20", "epoch": 3})
        result = history.for_occurrence(4, "15", "25")
        self.assertEqual(result["at_capture"]["epoch"], 2)
        self.assertEqual(result["changes"][0]["epoch"], 3)
        self.assertIsNone(history.for_occurrence(4, "8", "30")["at_capture"])


class SpecimenWriterTest(unittest.TestCase):
    def writer(self, directory, limits=None):
        return SpecimenWriter(limits or SpecimenLimits(), "a" * 32, 123, "bundle", directory=directory)

    @staticmethod
    def migrated(directory):
        backup = directory / ".collection" / "legacy" / "specimens"
        backup.mkdir(parents=True)
        files = {}
        for path in directory.glob("*.gz"):
            data = path.read_bytes()
            (backup / path.name).write_bytes(data)
            files["specimens/" + path.name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        (backup.parent / "inventory.json").write_text(json.dumps({"version": 1, "files": files}))

    def test_gameplay_retention_caps_and_failure_priority_in_a_large_directory(self):
        with patch.dict(os.environ, {"SHIZURU_SPECIMEN_FILES": "1024", "SHIZURU_SPECIMEN_MIB": "8192",
                                     "SHIZURU_SPECIMEN_CONTROLS": "16"}):
            limits = SpecimenLimits.from_environment(ocr=True)
        self.assertEqual(limits, SpecimenLimits(1024, 8 * 1024**3, 16))
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()):
            directory = Path(temporary)
            old = f"cs3-100-{'b' * 32}"
            for index in range(1024):
                stem = f"{old}-{index:06d}"
                kind = "control" if index >= 1008 else "failure"
                (directory / f"{stem}-{kind}.json.gz").write_bytes(b"metadata")
                (directory / f"{stem}.bgra.gz").write_bytes(b"pixels")
            orphan = directory / f"{old}-999999.bgra.gz"
            orphan.touch()
            self.migrated(directory)
            writer = self.writer(directory, limits)
            writer.submit(packet(1))
            writer.close()
            self.assertEqual(len(list(directory.glob("*.json.gz"))), 1024)
            self.assertEqual(len(list(directory.glob("*-control.json.gz"))), 15)
            self.assertEqual(len(list(directory.glob("*-failure.json.gz"))), 1009)
            self.assertFalse((directory / f"{old}-001008.bgra.gz").exists())
            self.assertTrue((directory / f"{old}-000000.bgra.gz").exists())
            self.assertFalse(orphan.exists())
            self.assertEqual(writer.stats["pruned"], 1)
            self.assertEqual(writer.stats["save_attempts"], 1)

    def test_atomic_final_replaces_checkpoint_and_pruning_prefers_failures(self):
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()):
            directory = Path(temporary)
            writer = self.writer(directory, SpecimenLimits(files=2, bytes=3000, controls=1))
            writer.submit(packet(1, kind="control", final=False))
            writer.submit(packet(1, final=True))
            writer.submit(packet(2, kind="control"))
            writer.submit(packet(3))
            writer.close()
            self.assertFalse(writer.worker.is_alive())
            paths = list(directory.glob("*.json.gz"))
            self.assertEqual(len(paths), 2)
            self.assertLessEqual(sum(path.stat().st_size for path in paths), 3000)
            self.assertEqual({(read_specimen(p)["native"]["record_id"], read_specimen(p)["native"]["final"])
                              for p in paths}, {(1, True), (3, True)})
            self.assertEqual(list(directory.glob("*.partial")), [])

    def test_byte_limit_retains_previous_final_if_the_update_is_too_large(self):
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()):
            directory = Path(temporary)
            saved = Event()
            save = SpecimenWriter._save

            def observe_save(writer, artifact):
                save(writer, artifact)
                saved.set()

            with patch.object(SpecimenWriter, "_save", observe_save):
                writer = self.writer(directory, SpecimenLimits(files=8, bytes=900, controls=1))
                writer.submit(packet(1))
                self.assertTrue(saved.wait(1))
                writer.submit({**packet(1), "irregular": random.Random(12).randbytes(4000).hex()})
                writer.close()
            paths = list(directory.glob("*.json.gz"))
            self.assertEqual(len(paths), 1)
            self.assertEqual(read_specimen(paths[0])["native"]["record_id"], 1)
            self.assertEqual(writer.stats["skipped"], 1)

    def test_associated_sidecars_trigger_byte_pruning_before_file_limit(self):
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()):
            directory = Path(temporary)
            old = f"cs3-100-{'b' * 32}"
            failure_image = directory / f"{old}-000001.bgra.gz"
            control_image = directory / f"{old}-000002.bgra.gz"
            failure_image.write_bytes(bytes(1000))
            control_image.write_bytes(bytes(1000))
            (directory / f"{old}-000001-failure.json.gz").write_bytes(b"metadata")
            (directory / f"{old}-000002-control.json.gz").write_bytes(b"metadata")
            self.migrated(directory)
            writer = self.writer(directory, SpecimenLimits(files=512, bytes=2400, controls=16))
            writer.submit(packet(1))
            writer.close()
            self.assertTrue(failure_image.exists())
            self.assertFalse(control_image.exists())
            self.assertEqual(len(list(directory.glob("*.json.gz"))), 2)
            self.assertLessEqual(sum(path.stat().st_size for path in directory.glob("*.gz")), 2400)

    def test_reported_host_mapping_failure_is_not_kept_as_a_control(self):
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()):
            writer = self.writer(Path(temporary))
            writer.position({"type": "active-page", "page_id": 1, "state": "unavailable", "detail": "host gate"})
            writer.submit(packet(1, kind="control"))
            writer.close()
            specimen = read_specimen(next(Path(temporary).glob("*-failure.json.gz")))
            self.assertEqual(specimen["native"]["first_failure"]["reason"], "host gate")

    def test_qualified_recovery_counts_as_control_and_retains_early_no_draw(self):
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()):
            writer = self.writer(Path(temporary))
            early = {**packet(1, final=False), "first_failure": {"reason": "observed-no-draw"}}
            writer.submit(early)
            writer.position({"page_id": 1, "state": "sampled", "dismissal_bound": True})
            writer.submit({**early, "final": True, "recovery_invocation": 19})
            writer.close()
            files = list(Path(temporary).glob("*.json.gz"))
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].name.endswith("-control.json.gz"))
            self.assertEqual(read_specimen(files[0])["native"]["first_failure"]["reason"], "observed-no-draw")

    def test_a_later_renderer_anomaly_keeps_a_recovered_page_in_failure_retention(self):
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()):
            writer = self.writer(Path(temporary), SpecimenLimits(controls=0))
            writer.position({"page_id": 1, "state": "sampled", "dismissal_bound": True})
            writer.submit({**packet(1), "first_failure": {"reason": "observed-no-draw"},
                           "recovery_invocation": 19, "first_renderer_anomaly": 30})
            writer.close()
            specimen = read_specimen(next(Path(temporary).glob("*-failure.json.gz")))
            self.assertEqual(specimen["native"]["first_failure"]["reason"], "observed-no-draw")
            self.assertEqual(specimen["native"]["first_renderer_anomaly"], 30)

    def test_shutdown_maps_queued_results_privately_before_finalizing_specimens(self):
        class Cancellable(nullcontext):
            def cancel(self):
                pass

        frida = SimpleNamespace(Cancellable=Cancellable, ProcessNotFoundError=ProcessLookupError,
                                InvalidOperationError=RuntimeError)
        device = Mock()
        game = SimpleNamespace(pid=123, name=sen3.IMAGE_NAME)
        device.enumerate_processes.return_value = [game]
        script = device.attach.return_value.create_script.return_value
        path = Path(__file__)
        stop = Event()
        published = []

        def emit(event):
            published.append((event["page_id"], event["state"]))
            if event["state"] == "pending":
                stop.set()

        def post(payload):
            script.on.call_args.args[1]({"type": "send", "payload": payload}, None)

        def dialogue(page):
            return {"type": "dialogue", "game": sen3.GAME_ID, "text": "文", "pageId": page}

        def load():
            post({"type": "ready"})
            post(dialogue(1))

        first = {**packet(1), "first_failure": {"reason": "observed-no-draw"}, "recovery_invocation": 19}

        def stop_specimens(_reason):
            post({"type": "page-runs", "pageId": 1, "dismissalBound": True, "error": None,
                  "runs": [{"text": "文", "x": 40, "y": 25, "height": 20, "advances": [10]}]})
            post(dialogue(2))
            post({"type": "cs3-specimen", "packet": packet(2, kind="control", final=False)})
            post({"type": "page-runs", "pageId": 2, "dismissalBound": True, "error": None, "runs": []})
            post({"type": "page-runs", "pageId": 1, "error": "late stale result"})
            return {"packets": [first, packet(2, kind="control")], "dropped": 0, "coalesced": 0}

        script.load.side_effect = load
        script.exports_sync.stop_specimens.side_effect = stop_specimens
        with (TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()) as terminal,
              patch.object(capture, "image_path", return_value=path)):
            diagnostics = ActivePageDiagnostics(emit=emit)
            writer = self.writer(Path(temporary))
            diagnostics.specimens = writer
            capture.attach(frida, device, game, path, sen3, "bundle", diagnostics, stop, writer)
            specimens = {item["native"]["page_id"]: item for item in map(read_specimen, Path(temporary).glob("*.json.gz"))}
        self.assertEqual(published, [(1, "pending"), (1, "invalidated")])
        self.assertEqual(terminal.getvalue(), "文\n\n")
        self.assertEqual(specimens[1]["native"]["kind"], "control")
        self.assertEqual([row["state"] for row in specimens[1]["host_positions"]], ["pending", "sampled", "invalidated"])
        self.assertEqual(specimens[2]["native"]["kind"], "failure")
        self.assertEqual([row["state"] for row in specimens[2]["host_positions"]], ["pending", "unavailable"])
        self.assertTrue(all(item["native"]["final"] for item in specimens.values()))

    def test_queue_overload_is_bounded_and_a_disk_error_does_not_raise_on_capture_thread(self):
        with TemporaryDirectory() as temporary, redirect_stderr(io.StringIO()) as terminal:
            invalid_path = Path(temporary) / "is-a-file"
            invalid_path.touch()
            started, release = Event(), Event()
            save = SpecimenWriter._save

            def slower(writer, artifact):
                started.set()
                if release.wait(1):
                    save(writer, artifact)

            with patch.object(SpecimenWriter, "_save", slower):
                writer = self.writer(invalid_path)
                writer.submit(packet(1))
                self.assertTrue(started.wait(1))
                for record in range(2, 10):
                    writer.submit(packet(record))
                self.assertEqual(len(writer.pending), 4)
                release.set()
                writer.close()
            self.assertEqual(writer.stats["queue_dropped"], 4)
            self.assertEqual(writer.stats["queue_high_water"], 4)
            self.assertEqual(writer.stats["disk_errors"], 5)
            self.assertIn("specimen write failed", terminal.getvalue())
            self.assertIn('"writer_incomplete": false', terminal.getvalue())


if __name__ == "__main__":
    unittest.main()
