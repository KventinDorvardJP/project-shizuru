"""CS3 entry points and private paths must survive package moves."""

import subprocess
import sys
import unittest
from pathlib import Path

from shizuru import sen3_localization
from shizuru.engines.phyre.sen3 import sen3_localization as reader, sen3_ocr_neural
from shizuru.engines.phyre.sen3.sen3_localization_prepare import _write_index
from shizuru.engines.phyre.sen3.sen3_ocr import WORKER
from shizuru.engines.phyre.sen3.sen3_ocr_hybrid import HybridScanner
from shizuru.engines.phyre.sen3.sen3_specimens import SPECIMEN_DIRECTORY


ROOT = Path(__file__).resolve().parents[1]


class PackageTests(unittest.TestCase):
    def test_documented_commands_still_reach_their_parsers(self):
        for module, option in (("sen3_localization", "prepare"), ("sen3_sample", "page_file"),
                               ("sen3_specimen_replay", "--replay")):
            with self.subTest(module=module):
                result = subprocess.run([sys.executable, "-m", f"shizuru.{module}", "--help"],
                                        cwd=ROOT, capture_output=True, text=True, check=True)
                self.assertIn(option, result.stdout)

    def test_localization_contract_and_output_guard(self):
        for name in ("OfficialEnglishReader", "OfficialPage", "Unavailable"):
            self.assertIs(getattr(sen3_localization, name), getattr(reader, name))
        with self.assertRaisesRegex(sen3_localization.Unavailable, "index-output-outside-local-directory"):
            _write_index(ROOT / "index.json.gz", {})

    def test_private_paths_and_optional_worker(self):
        local = ROOT / ".local"
        self.assertEqual(SPECIMEN_DIRECTORY, local / "cs3-specimens")
        self.assertEqual(WORKER, local / "cs3-ocr.exe")
        scanner = HybridScanner(WORKER, lambda job: True)
        self.addCleanup(scanner.close)
        self.assertEqual(scanner.optional.command[1:3], ["-m", sen3_ocr_neural.__name__])
        self.assertEqual(Path(scanner.optional.command[-1]), local)
