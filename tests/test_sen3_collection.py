import hashlib
import io
import json
import os
import sqlite3
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from unittest.mock import patch

from shizuru import sen3_collection as cli
from shizuru.engines.phyre.sen3 import sen3_collection as ledger


LAUNCH, SESSION = "a" * 32, "b" * 32


def packet(page, *, session=SESSION, launch=LAUNCH, final=True, record=None, positions=(), failure=None):
    return {"session": {"session_id": session, "collection_launch": launch},
            "native": {"record_id": record or page, "page_id": page, "kind": "failure" if failure else "control",
                       "final": final, "first_failure": {"reason": failure} if failure else None},
            "host_positions": list(positions)}


def position(page, *, session=SESSION, source="native-qualified", state="sampled", **extra):
    return {"type": "active-page", "session_id": session, "page_id": page, "state": state,
            "position_source": source, "cell_count": 1, "dismissal_bound": True, "in_bounds": True, **extra}


def translated(page, *, state="available", **extra):
    return {"type": "translation-page", "provider": "cs3-local", "session_id": SESSION, "page_id": page,
            "state": state, **extra}


def placement(page, reason, state="unavailable", **extra):
    return {"type": "subtitle-placement", "session_id": SESSION, "page_id": page, "position": "auto",
            "state": state, "reason": reason, "eligible": True, **extra}


def failure(page, **kwargs):
    return packet(page, positions=[position(page, state="unavailable", detail="source-rejected",
                                           session=kwargs.get("session", SESSION))], **kwargs)


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.messages = self.enterContext(redirect_stderr(io.StringIO()))
        self.index = self.root / "test-index"
        self.index.write_bytes(b"isolated fixture")
        self.events = Queue()

    def start(self, *, launch=LAUNCH, official=False, provider="ready", session=SESSION):
        worker = ledger.Collection(self.events.put, root=self.root, launch=launch,
                                   official_index=self.index if official else None, auto_subtitles=official)
        self.addCleanup(worker.close)
        worker.attach({"session_id": session, "executable_sha256": "test-build"})
        if official:
            worker.observe({"type": "translation-provider", "session_id": session, "provider": "cs3-local",
                            "state": provider})
        return worker

    def wait_for(self, session, pending):
        deadline = monotonic() + 5
        while True:
            report = self.events.get(timeout=max(0, deadline - monotonic()))
            self.assertNotIn("unavailable", report)
            if report["session"]["total"] == session and report["pending"]["total"] == pending:
                return report

    def outcomes(self, session=SESSION):
        data = ledger.session_evidence(self.root, session)
        return {item["id"].split(":")[1]: item for item in data["occurrences"]}

    def test_independent_categories_overlaps_and_recoveries(self):
        worker = self.start(official=True)
        for event in (
            position(1), translated(1, state="unavailable", reason="command-unmapped"),
            position(2), translated(2), placement(2, "no-safe-edge"),
            position(3, state="unavailable", detail="excluded"), position(3, source="ocr"),
            position(4, source="ocr"), {**position(4, state="unavailable"), "type": "position-native"},
            translated(4, state="unavailable", reason="identity-unavailable", identity_status="execution-conflict"),
            position(5, source="ocr"), translated(5), placement(5, "no-reliable-area"),
            placement(5, "page-replaced", "cleared", eligible=False),
            position(6, state="unavailable"), position(6, source="ocr"), position(6),
            translated(6, state="unavailable", reason="identity-unavailable", identity_status="awaiting-textbox"),
            {"type": "script-identity", "session_id": SESSION, "page_id": 6, "script_identity": {"pc": 16}},
            translated(6, source={"pc": 256}, text="private text"),
            placement(6, "no-reliable-area"), placement(6, "bitmap-submitted", "submitted"),
        ):
            worker.observe(event)
        for page in range(1, 7):
            worker.saved(packet(page, final=False))
            worker.saved(packet(page))
            worker.saved(packet(page))
            worker.saved(packet(page, final=False))
        worker.saved(packet(None, record=7, failure="decode-error"))
        worker.detach()
        worker.close()
        result = self.wait_for(6, 6)
        self.assertEqual(result["session"], {"total": 6, "native": 4, "english": 2, "placement": 2})
        self.assertEqual(result["session"], result["pending"])
        self.assertEqual(result["gaps"], 0)
        data = ledger.session_evidence(self.root, SESSION)
        self.assertEqual(data["metadata"]["index"]["sha256"], hashlib.sha256(b"isolated fixture").hexdigest())
        self.assertEqual(data["metadata"]["executable_sha256"], "test-build")
        self.assertNotIn("private text", json.dumps(data))
        rows = self.outcomes()
        self.assertEqual(rows["p1"]["reasons"], {"english": "command-unmapped"})
        self.assertEqual(rows["p2"]["reasons"], {"placement": "no-safe-edge"})
        self.assertEqual(rows["p3"]["reasons"], {"native": "excluded"})
        self.assertTrue(rows["p3"]["outcomes"]["ocr"])
        self.assertEqual(rows["p4"]["reasons"]["english"], "execution-conflict")
        self.assertEqual(rows["p5"]["reasons"]["native"], "ocr-only")
        self.assertEqual(rows["r7"]["reasons"], {"native": "decode-error"})
        self.assertEqual(rows["p6"]["reasons"], {})
        self.assertEqual(rows["p6"]["outcomes"]["visibility"], "unverified")
        self.assertEqual(rows["p6"]["outcomes"]["placement"], "submitted")
        self.assertIn({"pc": 16}, [e.get("script_identity") for e in rows["p6"]["events"]])

    def test_transient_missing_suppressed_and_unavailable_are_not_confirmed(self):
        worker = self.start(official=True)
        for event in (
            translated(1, state="unavailable", identity_status="awaiting-textbox"),
            translated(2), placement(2, "awaiting-area", "pending"),
            translated(3), placement(3, "no-safe-edge", eligible=False),
            translated(4), placement(4, "quest-priority", "suppressed", eligible=False),
            translated(5), placement(5, "no-reliable-area", position="top"),
            translated(6), placement(6, "worker-not-built", "unknown"),
            translated(7), placement(7, "no-reliable-area"), placement(7, "awaiting-renderer", "pending"),
            translated(8), placement(8, "no-safe-edge"), placement(8, "bitmap-reused", "submitted"),
            translated(9), placement(9, "no-reliable-area"),
            placement(9, "no-current-scene", "unknown", area_available=True),
            translated(10), placement(10, "no-safe-edge"), placement(10, "awaiting-bitmap", "pending", edge="top"),
            {"type": "position-ocr", "session_id": SESSION, "page_id": 11, "purpose": "native-control"},
            {**position(12, state="unavailable"), "type": "position-shadow"},
            {**translated(13, state="unavailable"), "provider": "cs3-quest"},
            position(14), {**position(14, state="unavailable"), "type": "position-native"},
            translated(15), placement(15, "no-reliable-area"),
            placement(15, "empty-projection", "suppressed", eligible=False, area_available=True),
        ):
            worker.observe(event)
        for page in range(1, 16):
            worker.saved(packet(page, failure="observer-budget"))
        worker.detach()
        worker.close()
        rows = self.outcomes()
        self.assertEqual([row["reasons"] for row in rows.values()], [{}] * 15)
        self.assertEqual(rows["p1"]["outcomes"]["english"], "awaiting-textbox")
        self.assertEqual(rows["p4"]["outcomes"]["placement"], "suppressed")
        self.assertEqual(rows["p7"]["outcomes"]["placement"], "pending")
        self.assertEqual(rows["p9"]["outcomes"]["placement"], "unknown")
        self.assertEqual(rows["p11"]["outcomes"]["native"], "undecided")
        self.assertEqual(rows["p15"]["outcomes"]["placement"], "suppressed")

    def test_disabled_and_provider_open_failure_are_separate(self):
        for i, (enabled, expected) in enumerate(((False, "disabled"), (True, "provider-unavailable"))):
            session = f"{i + 1:032x}"
            worker = self.start(session=session, official=enabled, provider="unavailable")
            worker.observe({**translated(1, state="unavailable", reason="index-missing"), "session_id": session})
            worker.saved(packet(1, session=session))
            worker.detach()
            worker.close()
            row = self.outcomes(session)["p1"]
            self.assertEqual(row["outcomes"]["english"], expected)
            self.assertEqual(row["reasons"], {})

    def test_bounds_and_binding_survive_repeated_summaries_and_restart(self):
        worker = self.start()
        worker.observe(position(1, cells=[{"left": -3, "right": 1, "top": 10, "bottom": 12}]))
        summary = position(1)
        del summary["in_bounds"]
        bad = packet(1, positions=[summary])
        worker.saved(bad)
        worker.saved(packet(2, positions=[position(2, dismissal_bound=False)]))
        worker.saved(packet(3, positions=[position(3, cell_count=0)]))
        worker.detach()
        worker.close()
        ledger.recover_session(self.root, SESSION, iter([bad]))
        for row in self.outcomes().values():
            self.assertEqual(row["reasons"], {"native": "unusable-native-sample"})
            self.assertEqual(row["revision"], 1)

    def test_session_pending_lifecycle_multiple_attachments_and_active_approval(self):
        worker = self.start()
        self.wait_for(0, 0)
        for page in range(1, 16):
            worker.saved(failure(page))
        worker.detach()
        second = "c" * 32
        worker.attach({"session_id": second})
        for page in range(1, 16):
            worker.saved(failure(page, session=second))
        self.wait_for(30, 30)
        worker.detach()
        worker.close()
        other = "d" * 32
        worker = self.start(launch=other, session=other)
        self.wait_for(0, 30)
        for page in range(1, 26):
            worker.saved(failure(page, session=other, launch=other))
        self.wait_for(25, 55)
        with closing(ledger.database(self.root)) as db:
            batch = ledger.freeze(db)
            self.assertEqual(batch["would_process"], 55)
            self.assertEqual(ledger.preview(db, batch["batch_id"]), batch)
            applied = ledger.process(db, batch["batch_id"], "owner approval fixture")
            self.assertEqual(applied["processed_now"], 55)
            self.assertEqual(ledger.process(db, batch["batch_id"], "repeat")["processed_now"], 0)
        self.wait_for(25, 0)
        worker.detach()
        worker.close()
        self.events = Queue()
        worker = self.start(launch="e" * 32, session="f" * 32)
        self.wait_for(0, 0)
        worker.close()

    def test_partial_acceptance_late_outcomes_and_revisions_are_guarded(self):
        worker = self.start(official=True)
        worker.saved(failure(1))
        worker.saved(failure(2))
        worker.saved(failure(3))
        self.wait_for(3, 3)
        with closing(ledger.database(self.root)) as db:
            batch = ledger.freeze(db, occurrences=[f"{SESSION}:p1", f"{SESSION}:p2"])
            self.assertEqual(batch["would_process"], 2)
            worker.observe(translated(2, state="unavailable", reason="command-unmapped"))
            worker.saved(failure(4))
            self.wait_for(4, 4)
            self.assertEqual(ledger.preview(db, batch["batch_id"])["would_process"], 1)
            result = ledger.process(db, batch["batch_id"], "accepted subset")
            self.assertEqual(result["applied"], [f"{SESSION}:p1"])
            self.wait_for(4, 3)
            worker.saved(failure(1))
            worker.observe(translated(1, state="unavailable", reason="provider-error"))
            self.wait_for(4, 4)
            self.assertEqual(ledger.process(db, batch["batch_id"], "repeat")["processed_now"], 0)
            self.assertEqual(len(ledger.inventory(db)), 4)
            worker.observe(position(1))
            worker.observe(translated(1))
            self.wait_for(3, 3)
            self.assertEqual(len(ledger.inventory(db)), 3)
        worker.close()

    def test_checkpoint_only_missing_ack_and_archive_recovery(self):
        worker = self.start(official=True)
        worker.saved(failure(1, final=False))
        worker.observe(translated(2, state="unavailable", reason="page-unmapped"))
        worker.gap("disk-write-failed")
        worker.detach()
        worker.close()
        self.assertEqual(worker.last["pending"]["total"], 0)
        self.assertEqual(worker.last["gaps"], 3)
        for _ in range(2):
            ledger.recover_session(self.root, SESSION, iter([failure(1), packet(2)]))
            with closing(ledger.database(self.root)) as db:
                counts = ledger.counts(db, LAUNCH)
                self.assertEqual(counts["pending"], {"total": 2, "native": 1, "english": 1, "placement": 0})
                self.assertEqual(counts["gaps"], 1)
        data = ledger.session_evidence(self.root, SESSION)
        self.assertEqual(data["gaps"], {"disk-write-failed": 1})
        with self.assertRaises(ValueError):
            ledger.recover_session(self.root, SESSION, [failure(1, session="c" * 32)])
        with self.assertRaises(ValueError):
            ledger.recover_session(self.root, SESSION, [failure(1, launch="c" * 32)])

    def test_failed_database_reads_and_writes_never_report_a_successful_zero_baseline(self):
        with patch.object(ledger, "database", side_effect=sqlite3.OperationalError("test unavailable")):
            worker = self.start()
            initial = self.events.get(timeout=3)
            self.assertTrue(initial["unavailable"])
            self.assertGreater(initial["gaps"], 0)
            worker.close()
        with patch.object(ledger, "_record", side_effect=sqlite3.OperationalError("test disk full")):
            worker = self.start()
            worker.saved(failure(1))
            self.wait_for(0, 0)
            self.assertTrue(self.events.get(timeout=3)["unavailable"])
            worker.close()
        with closing(ledger.database(self.root)) as db:
            self.assertEqual(ledger.inventory(db), [])
        (self.root / ledger.DB_NAME).rename(self.root / "saved-ledger")
        with self.assertRaisesRegex(OSError, "missing or empty"):
            ledger.database(self.root)

    def test_transient_database_error_retries_the_rolled_back_batch_in_order(self):
        record = ledger._record
        failed = False

        def transient(db, launch, item):
            nonlocal failed
            record(db, launch, item)
            if item["type"] == "saved" and not failed:
                failed = True
                raise sqlite3.OperationalError("simulated busy database")

        with patch.object(ledger, "_record", side_effect=transient):
            worker = self.start()
            self.wait_for(0, 0)
            worker.saved(failure(1))
            self.assertTrue(self.events.get(timeout=3)["unavailable"])
            worker.saved(failure(2))
            self.wait_for(2, 2)
            worker.detach()
            worker.close()
        self.assertTrue(worker.last["gaps"])
        self.assertEqual([row["revision"] for row in self.outcomes().values()], [1, 1])

    def test_late_placement_after_receipt_and_recovery_after_acceptance(self):
        worker = self.start(official=True)
        worker.observe(translated(1))
        worker.saved(packet(1, record=42))
        worker.observe(placement(1, "no-reliable-area"))
        self.wait_for(1, 1)
        worker.observe(placement(1, "awaiting-renderer", "pending", area_available=True))
        self.wait_for(0, 0)
        worker.observe(placement(1, "no-safe-edge", area_available=True))
        self.wait_for(1, 1)
        with closing(ledger.database(self.root)) as db:
            batch = ledger.freeze(db, session=SESSION)
            self.assertEqual(batch["inventory"][0]["record_id"], 42)
            ledger.process(db, batch["batch_id"], "owner confirmation")
        self.wait_for(1, 0)
        worker.detach()
        worker.close()
        ledger.recover_session(self.root, SESSION, iter([packet(1, record=42)]))
        with closing(ledger.database(self.root)) as db:
            self.assertEqual(ledger.counts(db, LAUNCH)["pending"]["total"], 0)
            self.assertEqual(ledger.counts(db, LAUNCH)["session"]["placement"], 1)
        self.assertEqual(self.outcomes()["p1"]["revision"], 3)

    def test_full_queue_signals_recording_loss_without_blocking_capture(self):
        opened, release = Event(), Event()
        connect = ledger.database

        def paused(root):
            opened.set()
            release.wait(5)
            return connect(root)

        with patch.object(ledger, "database", side_effect=paused):
            worker = self.start()
            self.assertTrue(opened.wait(3))
            for _ in range(worker.queue.maxsize + 2):
                worker.saved(failure(1))
            self.assertTrue(worker.queue.full())
            release.set()
            worker.close()
        self.assertEqual(worker.last["gaps"], 3)
        self.assertEqual(worker.last["pending"]["total"], 1)

    def test_cli_frozen_inventory_preview_process_and_replay(self):
        worker = self.start()
        worker.saved(failure(1))
        worker.saved(failure(2))
        worker.close()

        def run(*args):
            with patch.dict(os.environ, {"SHIZURU_COLLECTION_ROOT": str(self.root)}), redirect_stdout(io.StringIO()) as out:
                cli.main(args)
            return json.loads(out.getvalue())

        rows = run("status", "--inventory")["inventory"]
        batch = run("freeze", "--occurrence", rows[0]["id"])
        self.assertEqual(run("preview", batch["batch_id"]), batch)
        with self.assertRaises(SystemExit):
            run("process", batch["batch_id"])
        with self.assertRaises(SystemExit):
            run("freeze", "--occurrence", "bogus")
        args = ("process", batch["batch_id"], "--owner-accepted", "test approval")
        self.assertEqual(run(*args)["processed_now"], 1)
        self.assertEqual(run(*args)["processed_now"], 0)
        self.assertEqual(run("status", "--launch", LAUNCH)["session"]["total"], 2)
        self.assertEqual(run("status", "--inventory")["inventory"], rows[1:])
