"""Tests for the evidence writer and the regression comparison.

The writer's promises: records are schema-valid, raw data is referenced
with a hash, simulated runs never claim flash or hardware, and failures
carry a classification. The comparator's promise: pass -> fail is a
regression, and inconclusive never counts as a pass.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil import schema as hschema  # noqa: E402
from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import Measurement  # noqa: E402
from hil.controllers.mock import MockController  # noqa: E402
from hil.engine import load_definitions  # noqa: E402
from hil.evidence import (  # noqa: E402
    SCHEMA_PATH,
    EvidenceError,
    compare_records,
    load_job_records,
    write_job_evidence,
)
from hil.orchestrator import Orchestrator  # noqa: E402

PROFILE = load_profile(str(ROOT / "boards" / "mock-devkit.json"))
DEFINITIONS_DIR = str(ROOT / "tests" / "definitions")
DEFINITIONS = {d["id"]: d for d in load_definitions(DEFINITIONS_DIR)}
SCHEMA = hschema.load_schema(SCHEMA_PATH)

FAILING_DEFINITION = {
    "schema_version": "1.0",
    "id": "power-never-on",
    "version": "0.0.1",
    "description": "Observes power on although nothing enabled it.",
    "category": "power",
    "requirements": {"capabilities": ["power"]},
    "observation": [
        {"source": "controller", "params": {"state": "power.state", "expect": "on"}}
    ],
    "timeout_ms": 1000,
    "retries": 0,
    "safety": {"classification": "low", "requires_approval": False},
    "evidence_required": ["power-state"],
}


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_orchestrator(evidence_dir, definitions=None):
    clock = FakeClock()
    fixtures = {"temp": Measurement(sensor_id="temp", unit="temperature_c",
                                    value=23.4)}
    controller = MockController(PROFILE, clock=clock, fixtures=fixtures)
    orchestrator = Orchestrator(
        controller, PROFILE,
        definitions=definitions,
        definitions_dir=None if definitions else DEFINITIONS_DIR,
        sleeper=lambda ms: clock.advance(ms / 1000.0),
        now=lambda: "2026-12-04T12:00:00+00:00",
        evidence_dir=evidence_dir)
    return orchestrator, controller


def run_job(evidence_dir, test_ids, definitions=None, max_retries=0):
    orchestrator, controller = make_orchestrator(evidence_dir, definitions)
    job = orchestrator.create_job({
        "board_id": "mock-devkit",
        "test_ids": list(test_ids),
        "approve_build": True,
        "approve_flash": True,
        "max_retries": max_retries,
    })
    orchestrator.run(job.id)
    return job, orchestrator, controller


def read_records(job):
    records_dir = os.path.join(job.evidence_path, "records")
    records = {}
    for name in sorted(os.listdir(records_dir)):
        with open(os.path.join(records_dir, name), encoding="utf-8") as handle:
            records[name[:-len(".json")]] = json.load(handle)
    return records


class WriterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_passed_job_writes_schema_valid_records(self):
        job, _, _ = run_job(self.tmp.name, ["boot-banner", "sensor-temperature"])
        self.assertEqual(job.state, "PASSED")
        records = read_records(job)
        self.assertEqual(set(records), {"boot-banner", "sensor-temperature"})
        for record in records.values():
            self.assertEqual(hschema.validate(record, SCHEMA), [], record)

    def test_record_labels_simulation_and_never_claims_hardware(self):
        job, _, _ = run_job(self.tmp.name, ["boot-banner"])
        record = read_records(job)["boot-banner"]
        self.assertEqual(record["evidence_level"], "simulated")
        self.assertEqual(record["controller"]["kind"], "mock")
        self.assertEqual(record["levels"], {
            "static": "not_run",
            "host": "not_run",
            "build": "passed",
            "flash": "not_run",
            "hardware": "not_performed",
        })
        self.assertEqual(record["evaluation"]["result"], "PASSED")
        self.assertEqual(record["evaluation"]["classification"], "none")

    def test_measurements_carry_expected_and_actual(self):
        job, _, _ = run_job(self.tmp.name, ["sensor-temperature"])
        entry = read_records(job)["sensor-temperature"]["measurements"][0]
        self.assertEqual(entry["sensor_id"], "temp")
        self.assertEqual(entry["unit"], "temperature_c")
        self.assertAlmostEqual(entry["converted_value"], 23.4)
        self.assertEqual(entry["expected_min"], 20)
        self.assertEqual(entry["expected_max"], 26)
        self.assertEqual(entry["absolute_error"], 0)
        self.assertEqual(entry["validity"], "valid")

    def test_serial_tail_is_referenced_with_matching_hash(self):
        job, _, _ = run_job(self.tmp.name, ["boot-banner"])
        record = read_records(job)["boot-banner"]
        self.assertEqual(len(record["serial_logs"]), 1)
        reference = record["serial_logs"][0]
        path = os.path.join(job.evidence_path, reference["path"])
        with open(path, "rb") as handle:
            data = handle.read()
        self.assertEqual(reference["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(reference["size_bytes"], len(data))

    def test_report_states_hardware_not_performed_and_lists_tests(self):
        job, _, _ = run_job(self.tmp.name, ["boot-banner", "gpio-led-roundtrip"])
        report = (Path(job.evidence_path) / "report.md").read_text(
            encoding="utf-8")
        self.assertIn("Simulated evidence", report)
        self.assertIn("not performed", report)
        self.assertIn("boot-banner", report)
        self.assertIn("gpio-led-roundtrip", report)

    def test_summary_records_attempts_and_history(self):
        job, _, _ = run_job(self.tmp.name, ["boot-banner"])
        with open(os.path.join(job.evidence_path, "summary.json"),
                  encoding="utf-8") as handle:
            summary = json.load(handle)
        self.assertEqual(summary["state"], "PASSED")
        self.assertEqual(len(summary["attempts"]), 1)
        self.assertEqual(summary["attempts"][0],
                         [{"test_id": "boot-banner", "result": "PASSED"}])
        self.assertEqual([e["state"] for e in summary["history"]],
                         [e["state"] for e in job.history])

    def test_failed_job_record_classified_firmware(self):
        definitions = [FAILING_DEFINITION]
        job, _, _ = run_job(self.tmp.name, ["power-never-on"],
                            definitions=definitions)
        self.assertEqual(job.state, "FAILED")
        record = read_records(job)["power-never-on"]
        self.assertEqual(record["evaluation"]["result"], "FAILED")
        self.assertEqual(record["evaluation"]["classification"], "firmware")
        self.assertTrue(record["evaluation"]["failure_reason"])

    def test_blocked_preflight_job_writes_summary_without_records(self):
        orchestrator, controller = make_orchestrator(self.tmp.name)
        job = orchestrator.create_job({
            "board_id": "other-board",
            "test_ids": ["boot-banner"],
            "approve_build": True,
        })
        orchestrator.run(job.id)
        self.assertEqual(job.state, "BLOCKED")
        self.assertEqual(read_records(job), {})
        with open(os.path.join(job.evidence_path, "summary.json"),
                  encoding="utf-8") as handle:
            summary = json.load(handle)
        self.assertEqual(summary["state"], "BLOCKED")
        self.assertTrue(os.path.isfile(os.path.join(job.evidence_path, "report.md")))

    def test_non_terminal_job_is_refused(self):
        orchestrator, controller = make_orchestrator(self.tmp.name)
        job = orchestrator.create_job({
            "board_id": "mock-devkit",
            "test_ids": ["boot-banner"],
            "approve_build": False,
        })
        orchestrator.run(job.id)
        self.assertEqual(job.state, "AWAITING_APPROVAL")
        with self.assertRaises(EvidenceError):
            write_job_evidence(job, PROFILE, controller, DEFINITIONS,
                               self.tmp.name)


def record(test_id="boot-banner", result="PASSED", version="1.0.0",
           level="simulated", board="mock-devkit"):
    return {
        "test_id": test_id,
        "board_id": board,
        "board_profile_version": "0.1.0",
        "test_definition_version": version,
        "evidence_level": level,
        "evaluation": {"result": result},
    }


class CompareTests(unittest.TestCase):
    def test_identical_sets_compare_clean(self):
        result = compare_records([record(), record("gpio-led-roundtrip")],
                                 [record(), record("gpio-led-roundtrip")])
        self.assertFalse(result["has_regressions"])
        self.assertEqual({entry["verdict"] for entry in result["tests"]},
                         {"same"})

    def test_pass_to_fail_is_a_regression(self):
        result = compare_records([record()], [record(result="FAILED")])
        self.assertTrue(result["has_regressions"])
        self.assertEqual(result["regressions"], 1)
        self.assertEqual(result["tests"][0]["verdict"], "regressed")

    def test_fail_to_pass_is_fixed_only_for_the_same_definition_version(self):
        result = compare_records([record(result="FAILED")], [record()])
        self.assertEqual(result["tests"][0]["verdict"], "fixed")
        result = compare_records([record(result="FAILED", version="1.0.0")],
                                 [record(version="1.1.0")])
        self.assertEqual(result["tests"][0]["verdict"], "incomparable")

    def test_inconclusive_never_counts_as_pass(self):
        result = compare_records([record()], [record(result="INCONCLUSIVE")])
        self.assertEqual(result["tests"][0]["verdict"], "inconclusive")
        self.assertFalse(result["has_regressions"])
        result = compare_records([record(result="INCONCLUSIVE")],
                                 [record(result="INCONCLUSIVE")])
        self.assertEqual(result["tests"][0]["verdict"], "inconclusive")

    def test_new_and_missing_tests_are_reported(self):
        result = compare_records(
            [record("boot-banner"), record("uart-boot-messages")],
            [record("boot-banner"), record("adc-bench-voltage")])
        verdicts = {entry["test_id"]: entry["verdict"]
                    for entry in result["tests"]}
        self.assertEqual(verdicts, {
            "boot-banner": "same",
            "uart-boot-messages": "missing",
            "adc-bench-voltage": "new",
        })


class ConsecutiveRunsTests(unittest.TestCase):
    def test_two_consecutive_runs_are_comparable(self):
        with tempfile.TemporaryDirectory() as first, \
                tempfile.TemporaryDirectory() as second:
            job_a, _, _ = run_job(first, ["boot-banner", "sensor-temperature"])
            job_b, _, _ = run_job(second, ["boot-banner", "sensor-temperature"])
            comparison = compare_records(load_job_records(job_a.evidence_path),
                                         load_job_records(job_b.evidence_path))
        self.assertEqual([entry["verdict"] for entry in comparison["tests"]],
                         ["same", "same"])
        self.assertFalse(comparison["has_regressions"])


if __name__ == "__main__":
    unittest.main()
