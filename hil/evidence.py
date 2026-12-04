"""Evidence records and regression comparison.

The writer turns a finished job into ``evidence/<job_id>/``:

- ``records/<test_id>.json`` - one schema-valid evidence record per test
  execution of the final attempt (the citable one),
- ``serial.txt`` - the raw serial tail, referenced by path+sha256,
- ``summary.json`` - job-level facts, all attempts and corrections,
- ``report.md`` - the human-readable rendering.

The separation the mission demands lives here: raw files are referenced,
never edited; interpretations stay in the records; and the five levels
(static, host, build, flash, hardware) are derived from what actually
happened. A simulated job never claims a flash or a hardware observation.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import platform
from typing import Any, Dict, List, Optional

from hil import schema as hschema

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(ROOT, "schemas", "evidence-record.schema.json")
SERIAL_TAIL_LINES = 400

_BUILT_STATES = {"BUILT", "FLASHING", "RUNNING", "OBSERVING", "EVALUATING",
                 "PASSED", "FAILED"}
_FLASHED_STATES = {"FLASHING", "RUNNING", "OBSERVING", "EVALUATING",
                   "PASSED", "FAILED"}


class EvidenceError(ValueError):
    """Raised when a record would leave the writer invalid or unsupported."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _history_states(job) -> set:
    return {entry["state"] for entry in job.history}


def _levels(job, simulated: bool) -> Dict[str, str]:
    states = _history_states(job)
    outcome = job.runs[-1] if job.runs else []
    return {
        "static": "not_run",
        "host": "not_run",
        "build": "passed" if states & _BUILT_STATES else "not_run",
        # The mock performs no hardware write; claiming "completed" would
        # overstate what happened.
        "flash": "not_run" if simulated else (
            "completed" if states & _FLASHED_STATES else "not_run"),
        "hardware": "not_performed" if simulated else _hardware_level(outcome),
    }


def _hardware_level(outcomes) -> str:
    results = {o.result for o in outcomes}
    if not results:
        return "not_performed"
    if results == {"PASSED"}:
        return "passed"
    if "FAILED" in results:
        return "failed"
    return "inconclusive"


def _classification(job, outcome) -> str:
    if outcome.result == "PASSED":
        return "none"
    if outcome.result == "BLOCKED":
        return "test-setup"
    if outcome.result == "TIMED_OUT":
        return "unknown"
    if outcome.result == "INCONCLUSIVE":
        return "environment"
    return "firmware"


def _measurement_entries(definition, outcome) -> List[Dict[str, Any]]:
    declared = {m["id"]: m for m in definition.get("measurements", [])}
    sensor_by_measurement = {}
    for observation in definition.get("observation", []):
        params = observation.get("params", {})
        if "measurement" in params and "sensor_id" in params:
            sensor_by_measurement[params["measurement"]] = params["sensor_id"]
    entries: List[Dict[str, Any]] = []
    for measurement_id, value in outcome.measurements.items():
        declared_measurement = declared.get(measurement_id, {})
        entry: Dict[str, Any] = {
            "sensor_id": sensor_by_measurement.get(measurement_id,
                                                   measurement_id),
            "unit": declared_measurement.get("unit", "unknown"),
            "raw_value": value,
            "converted_value": value,
            "validity": "valid",
        }
        if "expected_min" in declared_measurement:
            low = float(declared_measurement["expected_min"])
            high = float(declared_measurement["expected_max"])
            entry["expected_min"] = low
            entry["expected_max"] = high
            entry["absolute_error"] = round(
                max(0.0, low - value, value - high), 6)
        entries.append(entry)
    return entries


def _record(job, profile, definition, outcome, info, simulated, levels,
            serial_entry, controller) -> Dict[str, Any]:
    evaluation: Dict[str, Any] = {
        "result": outcome.result,
        "classification": _classification(job, outcome),
    }
    if outcome.result != "PASSED":
        evaluation["failure_reason"] = (
            "; ".join(outcome.notes)
            or "no evidence satisfied the declared conditions")
    elif outcome.notes:
        evaluation["notes"] = "; ".join(outcome.notes)
    return {
        "schema_version": "1.0",
        "job_id": job.id,
        "test_id": outcome.test_id,
        "board_id": str(profile.get("id")),
        "board_profile_version": str(profile.get("version")),
        "test_definition_version": definition["version"],
        "evidence_level": "simulated" if simulated else "bench",
        "firmware": {
            "source_hash": job.firmware_hash,
            "toolchain": "mock-firmware-v1 (no compiler executed)"
            if simulated else "unknown",
        },
        "controller": {"id": info.id, "kind": info.kind},
        "versions": {"python": platform.python_version()},
        "levels": levels,
        "timestamps": {
            "created": job.history[0]["at"],
            "started": next((e["at"] for e in job.history
                             if e["state"] == "PREFLIGHT"), job.history[0]["at"]),
            "finished": job.history[-1]["at"],
        },
        "conditions": {
            "attempt": len(job.runs),
            "retries_used": job.retries_used,
            "power_state": controller.power_state(),
        },
        "serial_logs": [serial_entry] if serial_entry else [],
        "measurements": _measurement_entries(definition, outcome),
        "evaluation": evaluation,
    }


def _serial_tail(controller, job_dir: str) -> Optional[Dict[str, Any]]:
    _, next_index = controller.serial_logs(0, 0)
    since = max(0, next_index - SERIAL_TAIL_LINES)
    lines, _ = controller.serial_logs(since, SERIAL_TAIL_LINES)
    if not lines:
        return None
    data = ("\n".join(lines) + "\n").encode("utf-8")
    path = os.path.join(job_dir, "serial.txt")
    with open(path, "wb") as handle:
        handle.write(data)
    return {"path": "serial.txt", "sha256": _sha256(data), "size_bytes": len(data)}


def _write_report(path: str, job, profile, info, simulated, records,
                  summary) -> None:
    lines = [
        "# HIL job report — %s" % job.id,
        "",
        "- Board: `%s` (profile %s)" % (profile.get("id"), profile.get("version")),
        "- Controller: `%s` (%s)" % (info.id, info.kind),
        "- Job state: **%s**" % job.state,
        "- Evaluation: %s" % job.evaluation_result,
        "- Firmware (mock build hash): `%s`" % job.firmware_hash,
        "- Attempts: %d (retries used: %d)" % (len(job.runs), job.retries_used),
        "",
    ]
    if simulated:
        lines += [
            "> Simulated evidence: controller kind is `mock`. Hardware",
            "> validation was **not performed**; these results cannot be",
            "> quoted as bench or physical-device evidence.",
            "",
        ]
    lines += ["## Test results", "", "| test | result | classification |",
              "|---|---|---|"]
    for record in records:
        lines.append("| %s | %s | %s |" % (
            record["test_id"], record["evaluation"]["result"],
            record["evaluation"]["classification"]))
    if summary["corrections"]:
        lines += ["", "## Corrections (retries)", ""]
        for correction in summary["corrections"]:
            lines.append("- attempt %d: %s" % (
                correction["attempt"], correction["proposal"]))
    lines += ["", "## State history", "", "| at | state | note |", "|---|---|---|"]
    for entry in job.history:
        lines.append("| %s | %s | %s |" % (
            entry["at"], entry["state"], entry.get("note", "")))
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def write_job_evidence(job, profile, controller, definitions,
                       directory: str) -> str:
    """Write the evidence directory for a terminal job; return its path."""
    if job.state not in ("PASSED", "FAILED", "BLOCKED", "TIMED_OUT"):
        raise EvidenceError(
            "evidence is written for finished jobs; %s is %s"
            % (job.id, job.state))
    if job.runs and not job.firmware_hash:
        raise EvidenceError("%s ran tests without a recorded firmware hash"
                            % job.id)
    info = controller.info()
    simulated = bool(info.simulated)
    levels = _levels(job, simulated)
    job_dir = os.path.join(directory, job.id)
    os.makedirs(os.path.join(job_dir, "records"), exist_ok=True)

    schema = hschema.load_schema(SCHEMA_PATH)
    serial_entry = _serial_tail(controller, job_dir)

    records: List[Dict[str, Any]] = []
    if job.runs:
        for outcome in job.runs[-1]:
            definition = definitions[outcome.test_id]
            record = _record(job, profile, definition, outcome, info,
                             simulated, levels, serial_entry, controller)
            errors = hschema.validate(record, schema)
            if errors:
                raise EvidenceError(
                    "record for %s would be invalid: %s"
                    % (outcome.test_id, "; ".join(errors[:5])))
            records.append(record)
            record_path = os.path.join(job_dir, "records",
                                       "%s.json" % outcome.test_id)
            with open(record_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, sort_keys=True)
                handle.write("\n")

    summary = {
        "job_id": job.id,
        "state": job.state,
        "evaluation_result": job.evaluation_result,
        "board_id": profile.get("id"),
        "board_profile_version": profile.get("version"),
        "firmware_sha256": job.firmware_hash,
        "evidence_level": "simulated" if simulated else "bench",
        "controller": {"id": info.id, "kind": info.kind},
        "attempts": [
            [{"test_id": outcome.test_id, "result": outcome.result}
             for outcome in attempt]
            for attempt in job.runs
        ],
        "corrections": job.corrections,
        "history": job.history,
    }
    with open(os.path.join(job_dir, "summary.json"), "w",
              encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True)
        handle.write("\n")
    _write_report(os.path.join(job_dir, "report.md"), job, profile, info,
                  simulated, records, summary)
    return job_dir


# -- regression comparison ----------------------------------------------------


def load_job_records(directory: str) -> List[Dict[str, Any]]:
    records_dir = os.path.join(directory, "records")
    if not os.path.isdir(records_dir):
        raise EvidenceError("%r holds no records directory" % directory)
    records = []
    for name in sorted(os.listdir(records_dir)):
        if name.endswith(".json"):
            with open(os.path.join(records_dir, name), encoding="utf-8") as handle:
                records.append(json.load(handle))
    return records


_COMPARABLE_FIELDS = ("board_id", "board_profile_version",
                      "test_definition_version", "evidence_level")


def compare_records(baseline: List[Dict[str, Any]],
                    current: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-test verdicts between two record sets.

    A pass -> fail flip is a regression; fail -> pass is only meaningful
    ("fixed") when the definition version and evidence level match. Anything
    touching INCONCLUSIVE is reported as inconclusive, never as a pass.
    """
    baseline_by_id = {record["test_id"]: record for record in baseline}
    current_by_id = {record["test_id"]: record for record in current}
    tests = []
    for test_id in sorted(set(baseline_by_id) | set(current_by_id)):
        old = baseline_by_id.get(test_id)
        new = current_by_id.get(test_id)
        entry: Dict[str, Any] = {
            "test_id": test_id,
            "baseline": old["evaluation"]["result"] if old else None,
            "current": new["evaluation"]["result"] if new else None,
        }
        if old is None:
            entry["verdict"] = "new"
        elif new is None:
            entry["verdict"] = "missing"
        elif any(old.get(field) != new.get(field) for field in _COMPARABLE_FIELDS):
            entry["verdict"] = "incomparable"
        elif old["evaluation"]["result"] == new["evaluation"]["result"]:
            entry["verdict"] = ("inconclusive"
                                if new["evaluation"]["result"] == "INCONCLUSIVE"
                                else "same")
        elif (old["evaluation"]["result"] == "PASSED"
              and new["evaluation"]["result"] == "FAILED"):
            entry["verdict"] = "regressed"
        elif (old["evaluation"]["result"] == "FAILED"
              and new["evaluation"]["result"] == "PASSED"):
            entry["verdict"] = "fixed"
        elif "INCONCLUSIVE" in (old["evaluation"]["result"],
                                new["evaluation"]["result"]):
            entry["verdict"] = "inconclusive"
        else:
            entry["verdict"] = "changed"
        tests.append(entry)
    regressions = sum(1 for entry in tests if entry["verdict"] == "regressed")
    return {
        "tests": tests,
        "regressions": regressions,
        "has_regressions": regressions > 0,
    }
