# A Simulated HIL Run, End to End

This walkthrough reproduces `examples/esp32s3-sensor-monitoring` from a
clean checkout and shows every artifact it produces. Everything runs
against the deterministic mock controller: the evidence is labeled
`simulated`, no physical board is involved, and no claim below is a
hardware result.

## Prerequisites

- Python 3.10+ (stdlib only; no packages to install).
- A clone of this repository. All commands run from the repository root.

## The scenario

An ESP32-S3 sensor node reports ambient temperature over UART. Two test
definitions run per job:

| Definition | What it checks |
|---|---|
| `boot-banner` | After a hard reset the firmware prints `app: ready` on UART0 |
| `sensor-ambient-temperature` | The temperature fixture reads inside 20..26 °C |

Run 1 models a sensor mounted inside the enclosure next to the voltage
regulator (fixture 31.5 °C). Run 2 models the corrected bench after the
operator relocates the sensor (fixture 23.4 °C). No test criterion changes
between runs — that is what makes the comparison meaningful.

## Command

```bash
python examples/esp32s3-sensor-monitoring/run_demo.py
```

## Captured output (2026-12-04)

```text
ESP32-S3 sensor-monitoring demo (mock bench, evidence level: simulated)
Board profile: boards/reference-esp32s3.json

Run 1: sensor in the regulator's thermal plume (fixture 31.5 C)
  job c2a9c5d00b0c4b29bda33e51928bcc62: FAILED  (boot-banner=PASSED, sensor-ambient-temperature=FAILED)
  evaluation_result: FAILED
  evidence: examples/esp32s3-sensor-monitoring/evidence/c2a9c5d00b0c4b29bda33e51928bcc62

Correction: relocate the sensor away from the regulator;
bench rebuilt with fixture 23.4 C. No test criteria changed.

Run 2: corrected bench
  job 376cde11d8404330840c474a0356a236: PASSED  (boot-banner=PASSED, sensor-ambient-temperature=PASSED)
  evaluation_result: PASSED
  evidence: examples/esp32s3-sensor-monitoring/evidence/376cde11d8404330840c474a0356a236

Regression comparison (run 1 baseline vs run 2):
  boot-banner                  PASSED       -> PASSED       same
  sensor-ambient-temperature   FAILED       -> PASSED       fixed
  regressions: none

Demo complete: failure recorded, correction applied, fix proven with evidence (simulated).
```

The script exits non-zero if either job state or any verdict differs from
what is printed above, so it is also a smoke test of the whole pipeline.

## What run 1's failure record says

`evidence/<job-1>/records/sensor-ambient-temperature.json` (excerpt):

```json
{
  "test_id": "sensor-ambient-temperature",
  "board_id": "reference-esp32s3",
  "evidence_level": "simulated",
  "levels": {"static": "not_run", "host": "not_run", "build": "passed",
              "flash": "not_run", "hardware": "not_performed"},
  "firmware": {"toolchain": "mock-firmware-v1 (no compiler executed)"},
  "measurements": [{"sensor_id": "temp", "unit": "temperature_c",
                    "raw_value": 31.5, "converted_value": 31.5,
                    "expected_min": 20.0, "expected_max": 26.0,
                    "absolute_error": 5.5, "validity": "valid"}],
  "evaluation": {"result": "FAILED", "classification": "firmware",
                 "failure_reason": "no evidence satisfied the declared conditions"}
}
```

Read it the way an engineer would: the sensor answered (`validity:
valid`), the value was 31.5 °C, 5.5 °C outside the declared band. The
`classification` field is deliberately mechanical — a plain measurement
mismatch is bucketed as `firmware` because the record cannot see the
bench; the demo narrative (sensor placement) is the human root-cause note,
and the raw measurement stays in the record so the bucket can be
challenged. The record also states what was never done — no flash, no
hardware observation — so it cannot be mistaken for a bench result. The
evidence directory also holds `serial.txt` (hash-referenced raw UART
tail), `summary.json` (attempts, corrections, full state history) and
`report.md` (honesty banner and results table).

## What this proves

- The orchestrator drives a job through gates, execution and evaluation
  and terminates deterministically.
- A failing measurement produces a schema-valid, actionable record — not
  a stack trace.
- The comparator turns two evidence sets into `same` / `fixed` verdicts
  without touching test criteria, and never counts an inconclusive result
  as a pass.
- Evidence directories are self-contained: records reference the raw
  serial tail by path and SHA-256.

What it does not prove: anything about silicon, power, or timing on a real
board. For the physical path, see
[../guides/physical-hardware-validation.md](../guides/physical-hardware-validation.md).
