"""Run the committed example end to end and check its evidence.

The demo is the Phase 8 reproducibility proof: a fresh clone can execute it
with the stdlib and get the same verdicts. These tests execute the script
as a user would (subprocess) and then read the records it wrote.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "esp32s3-sensor-monitoring" / "run_demo.py"


class ExampleDemoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_demo(self):
        return subprocess.run(
            [sys.executable, str(DEMO), self.tmp.name],
            capture_output=True, text=True, timeout=120,
        )

    def records(self):
        found = {}
        for record_path in Path(self.tmp.name).glob("*/records/sensor-ambient-temperature.json"):
            with open(record_path, encoding="utf-8") as handle:
                found[record_path.parent.parent.name] = json.load(handle)
        return found

    def test_demo_proves_failure_correction_and_fix(self):
        result = self.run_demo()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("sensor-ambient-temperature=FAILED", result.stdout)
        self.assertIn("sensor-ambient-temperature=PASSED", result.stdout)
        self.assertIn("sensor-ambient-temperature   FAILED       -> PASSED       fixed",
                      result.stdout)
        self.assertIn("regressions: none", result.stdout)

    def test_evidence_records_are_honest_simulated_records(self):
        result = self.run_demo()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        records = self.records()
        self.assertEqual(len(records), 2)
        results = sorted(record["evaluation"]["result"] for record in records.values())
        self.assertEqual(results, ["FAILED", "PASSED"])
        for record in records.values():
            self.assertEqual(record["evidence_level"], "simulated")
            self.assertEqual(record["levels"]["flash"], "not_run")
            self.assertEqual(record["levels"]["hardware"], "not_performed")
            self.assertEqual(record["board_id"], "reference-esp32s3")


if __name__ == "__main__":
    unittest.main()
