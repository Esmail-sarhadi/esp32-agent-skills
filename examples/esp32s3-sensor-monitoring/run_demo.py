#!/usr/bin/env python3
"""Simulated HIL demo: intentional failure -> bench correction -> regression.

Scenario: an ESP32-S3 sensor node reports ambient temperature over UART.
Run 1 places the sensor inside the enclosure next to the voltage regulator;
the fixture reads 31.5 C, outside the 20..26 C band, and the job fails.
The operator relocates the sensor; run 2 uses the corrected bench fixture
(23.4 C) and passes. The evidence comparator then reports the fix.

Everything runs against the deterministic mock controller: the evidence
level is "simulated" and no physical hardware is touched. The demo proves
the workflow and the evidence discipline, not the board.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import Measurement  # noqa: E402
from hil.controllers.mock import MockController  # noqa: E402
from hil.evidence import compare_records, load_job_records  # noqa: E402
from hil.orchestrator import Orchestrator  # noqa: E402

BOARD = ROOT / "boards" / "reference-esp32s3.json"
DEFINITIONS = HERE / "definitions"
EVIDENCE = HERE / "evidence"
TESTS = ["boot-banner", "sensor-ambient-temperature"]


def run_scenario(label: str, temperature_c: float, evidence_dir: Path):
    profile = load_profile(str(BOARD))
    fixtures = {
        "temp": Measurement(sensor_id="temp", unit="temperature_c",
                            value=temperature_c),
    }
    controller = MockController(profile, fixtures=fixtures,
                                controller_id="mock-bench-" + label)
    orchestrator = Orchestrator(controller, profile,
                                definitions_dir=str(DEFINITIONS),
                                evidence_dir=str(evidence_dir))
    job = orchestrator.create_job({
        "board_id": profile["id"],
        "test_ids": list(TESTS),
        "approve_build": True,
        "approve_flash": True,
        "max_retries": 0,
    })
    job = orchestrator.run(job.id)
    return job


def relative(path) -> str:
    try:
        return Path(path).relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def shows(job) -> str:
    outcomes = ", ".join(
        "%s=%s" % (run.test_id, run.result)
        for run in (job.runs[-1] if job.runs else [])
    )
    return outcomes or "(no test runs)"


def main(argv=None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    evidence_dir = Path(arguments[0]) if arguments else EVIDENCE
    print("ESP32-S3 sensor-monitoring demo (mock bench, evidence level: simulated)")
    print("Board profile: %s" % BOARD.relative_to(ROOT).as_posix())
    print()

    print("Run 1: sensor in the regulator's thermal plume (fixture 31.5 C)")
    job1 = run_scenario("run1", 31.5, evidence_dir)
    print("  job %s: %s  (%s)" % (job1.id, job1.state, shows(job1)))
    print("  evaluation_result: %s" % job1.evaluation_result)
    print("  evidence: %s" % relative(job1.evidence_path)
          if job1.evidence_path else "  evidence: none")

    if job1.state != "FAILED":
        print("  expected FAILED on the first run", file=sys.stderr)
        return 1

    print()
    print("Correction: relocate the sensor away from the regulator;")
    print("bench rebuilt with fixture 23.4 C. No test criteria changed.")
    print()
    print("Run 2: corrected bench")
    job2 = run_scenario("run2", 23.4, evidence_dir)
    print("  job %s: %s  (%s)" % (job2.id, job2.state, shows(job2)))
    print("  evaluation_result: %s" % job2.evaluation_result)
    print("  evidence: %s" % relative(job2.evidence_path)
          if job2.evidence_path else "  evidence: none")

    if job2.state != "PASSED":
        print("  expected PASSED on the corrected bench", file=sys.stderr)
        return 1

    print()
    print("Regression comparison (run 1 baseline vs run 2):")
    comparison = compare_records(load_job_records(job1.evidence_path),
                                 load_job_records(job2.evidence_path))
    for entry in comparison["tests"]:
        print("  %-28s %-12s -> %-12s %s"
              % (entry["test_id"], entry["baseline"], entry["current"],
                 entry["verdict"]))
    print("  regressions: %s" % ("none" if not comparison["has_regressions"]
                                 else comparison["regressions"]))

    expected = {"boot-banner": "same", "sensor-ambient-temperature": "fixed"}
    actual = {entry["test_id"]: entry["verdict"] for entry in comparison["tests"]}
    if actual != expected:
        print("  expected verdicts %r, got %r" % (expected, actual),
              file=sys.stderr)
        return 1

    print()
    print("Demo complete: failure recorded, correction applied, fix proven "
          "with evidence (simulated).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
