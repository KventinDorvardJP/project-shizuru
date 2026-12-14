import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from queue import Queue

from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics
from shizuru.engines.phyre.sen3.sen3_identity import FAMILIES, ScriptResources


class ScriptIdentityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for family in FAMILIES:
            (self.root / family / "dat").mkdir(parents=True)
        self.path = self.root / "talk" / "dat" / "fixture.dat"
        self.data = bytearray(128)
        self.data[64:75] = b'\x24\0\0\0\0\0\0abc\x02'
        self.assertEqual(len(self.data), 128)
        self.path.write_bytes(self.data)
        self.evidence = {"size": 128, "pc": 64, "opcode": 0x24, "start": 0, "end": 4,
                         "boundary": 2, "sha256": hashlib.sha256(self.data).hexdigest()}

    def resources(self):
        return ScriptResources(self.root, sen3.IMAGE_SHA256)

    def qualify(self, evidence):
        return self.resources().qualify({"scriptEvidence": evidence})

    def test_complete_resource_digest_qualifies_a_unique_file(self):
        result = self.qualify(self.evidence)
        self.assertEqual(result["script_identity_status"], "qualified")
        self.assertNotIn("scriptEvidence", result)
        self.assertEqual(result["script_identity"], {
            "executable_sha256": sen3.IMAGE_SHA256, "resource_sha256": self.evidence["sha256"],
            "resource_size": 128, "family": "talk", "filename": "fixture.dat", "pc": 64,
            "opcode": 0x24, "page_start": 0, "page_end": 4, "page_boundary": 2,
        })

        # The header, target command and its length stay unchanged.
        self.data[-1] = 1
        self.path.write_bytes(self.data)
        result = self.qualify(self.evidence)
        self.assertEqual(result, {"script_identity_status": "resource-unmatched"})

    def test_duplicate_or_incomplete_installed_resources_abstain(self):
        (self.root / "scena" / "dat" / "duplicate.dat").write_bytes(self.data)
        self.assertEqual(self.qualify(self.evidence), {"script_identity_status": "resource-ambiguous"})
        (self.root / "ani" / "dat").rmdir()
        self.assertEqual(self.qualify(self.evidence), {"script_identity_status": "resource-catalog-incomplete"})

    def test_invalid_spans_and_missing_evidence_do_not_qualify(self):
        resources = self.resources()
        for change in ({"pc": 127}, {"start": 4}, {"end": 4097}, {"boundary": 1}, {"opcode": True}, {"size": 127}):
            with self.subTest(change=change):
                result = resources.qualify({"scriptEvidence": {**self.evidence, **change}})
                self.assertNotIn("script_identity", result)
        self.assertEqual(resources.qualify({"script_identity": {"pc": 32}}),
                         {"script_identity_status": "unsupported-site"})

    def test_qualification_and_late_updates_preserve_terminal_output_and_current_page(self):
        events = Queue()
        reports = []
        active = ActivePageDiagnostics(emit=reports.append)
        dialogue = {"type": "dialogue", "game": sen3.GAME_ID, "text": "同じ。"}
        update = {"type": "script-identity", "game": sen3.GAME_ID, "scriptEvidence": self.evidence}
        for payload in (
            {"type": "ready"}, {**dialogue, "pageId": 1, "scriptEvidence": {"status": "awaiting-textbox"}},
            {**update, "pageId": 1}, {**dialogue, "pageId": 2}, {**update, "pageId": 1}, {**update, "pageId": 2},
            {"type": "page-invalidated", "pageId": 2, "reason": "native-close"}, {**update, "pageId": 2},
            {**dialogue, "pageId": 3, "scriptEvidence": self.evidence},
        ):
            events.put(("message", {"type": "send", "payload": payload}))
        events.put(("detached", ("process-terminated", None)))
        with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()):
            capture.receive(events, sen3.GAME_ID, active, qualify_dialogue=self.resources().qualify)
        self.assertEqual(stdout.getvalue(), "同じ。\n\n" * 3)
        self.assertEqual([(event["page_id"], event["state"], "script_identity" in event) for event in reports], [
            (1, "pending", False), (1, "qualified", True), (1, "invalidated", False), (2, "pending", False),
            (2, "qualified", True), (2, "invalidated", False), (3, "pending", True), (3, "invalidated", False),
        ])
        self.assertIsNone(active.script_identity)
