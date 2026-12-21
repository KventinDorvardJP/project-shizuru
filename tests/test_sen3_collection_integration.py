"""The real writer, accounting worker, CLI and archive finalizer in one private store."""

import json
import os
import subprocess
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from unittest.mock import patch

from shizuru.engines.phyre.sen3.sen3_collection import Collection
from shizuru.engines.phyre.sen3.sen3_specimens import SpecimenLimits, SpecimenWriter


class CollectionIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.index = self.root / "index"
        self.index.write_bytes(b"fixture")
        self.enterContext(patch.dict(os.environ, SHIZURU_COLLECTION_ROOT=str(self.root),
                                    SHIZURU_COLLECTION_PID=str(os.getpid())))

    @staticmethod
    def cli(*args, module="sen3_collection"):
        result = subprocess.run([sys.executable, "-B", "-m", "shizuru." + module, *args],
                                capture_output=True, check=True, timeout=30)
        return json.loads(result.stdout) if result.stdout else None

    @contextmanager
    def launch(self, number, pending):
        launch = f"{number:032x}"
        self.log = self.root / f"{launch}.log"
        os.environ.update(SHIZURU_COLLECTION_LAUNCH=launch, SHIZURU_COLLECTION_LOG=str(self.log))
        self.updates = Queue()
        self.collector = Collection(self.updates.put, official_index=self.index, auto_subtitles=True)
        try:
            self.check_counts(0, pending)
            yield
        finally:
            self.collector.close()
        self.log.write_bytes(b'{"type":"session-summary"}\n')
        self.cli("finalize", launch, module="sen3_archive")

    def check_counts(self, session, pending):
        report = self.updates.get(timeout=5)
        self.assertEqual(report["gaps"], 0)
        self.assertEqual((report["session"]["total"], report["pending"]["total"]), (session, pending))
        return report

    def attachment(self, number, count, start=0, previous=0):
        session = f"{number:032x}"
        collector = self.collector
        collector.attach({"session_id": session})
        collector.observe({"type": "translation-provider", "session_id": session, "provider": "cs3-local",
                           "output": "official-en", "state": "ready"})
        # Force the active store to evict failures and skip every comparison.
        writer = SpecimenWriter(SpecimenLimits(files=2, controls=0), session, 1, "fixture", collection=collector)
        try:
            for page in range(1, count + 1):
                identity = {"session_id": session, "page_id": page}
                native, english, placement = page % 3 == 1, page % 3 == 2, page % 3 == 0
                event = {**identity, "type": "active-page", "position_source": "native-qualified",
                         "state": "unavailable" if native else "sampled", "dismissal_bound": True,
                         "cells": [] if native else [{"left": 1, "top": 1, "right": 10, "bottom": 10}]}
                writer.position(event)
                collector.observe(event)
                collector.observe({**identity, "type": "translation-page", "provider": "cs3-local",
                                   "output": "official-en", "state": "unavailable" if english else "available",
                                   **({"reason": "command-unmapped"} if english else {})})
                if placement:
                    collector.observe({**identity, "type": "subtitle-placement", "position": "auto",
                                       "eligible": True, "state": "unavailable", "reason": "no-safe-edge"})
                writer.submit({"record_id": page + 100, "page_id": page, "final": True,
                               "kind": "failure" if native else "control", "first_failure": None,
                               "transport": {"dropped": 0, "coalesced": 0}})
                report = self.check_counts(start + page, previous + start + page)
        finally:
            writer.close()
            collector.detach()
        return report

    def test_real_archive_acknowledgements_restarts_and_external_assessment(self):
        with self.launch(1, 0):
            result = self.attachment(101, 30)
            self.assertEqual(result["session"], dict(total=30, native=10, english=10, placement=10))
        with self.launch(2, 30):
            self.attachment(102, 12, previous=30)
            self.attachment(103, 13, start=12, previous=30)
            batch = self.cli("freeze")["batch_id"]
            self.assertEqual(self.cli("preview", batch)["would_process"], 55)
            command = ("process", batch, "--owner-accepted", "synthetic fixture")
            self.assertEqual(self.cli(*command)["processed_now"], 55)
            self.check_counts(25, 0)
            self.assertEqual(self.cli(*command)["processed_now"], 0)
        with self.launch(3, 0):
            pass
        self.cli("verify", module="sen3_archive")
        manifests = [json.loads(p.read_bytes()) for p in (self.root / "archives").glob("*/manifest.json")]
        self.assertEqual(sorted(len(m["latest"]) for m in manifests), [12, 13, 30])
        self.assertTrue(all(not m["gaps"] and "session.log" in m["files"] for m in manifests))
        self.assertEqual(len(list((self.root / "active").glob("*.json.gz"))), 2)
        self.assertEqual(self.cli("status")["pending"]["total"], 0)
