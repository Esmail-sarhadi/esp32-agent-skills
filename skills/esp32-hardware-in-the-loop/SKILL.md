---
name: esp32-hardware-in-the-loop
description: Use when ESP32 firmware behavior must be proven on a bench instead of argued from a successful compile: build, flash, observe UART, measure sensors or power, evaluate evidence, retry bounded corrections, and report honestly what was actually performed.
license: MIT
version: "1.0.0"
---

# HARDWARE-IN-THE-LOOP EVIDENCE WORKFLOW

## When this skill applies

Invoke this skill when an agent is asked to build firmware, flash a board,
test sensors, verify power consumption, analyze failures, fix code and
prove the fix works. It governs the whole loop — build, flash, observe,
measure, evaluate, correct, re-run — and it governs the evidence that may
be cited afterwards.

This skill is an evidence discipline, not a substitute for the SoC
datasheet, board schematic, safety assessment or a calibrated instrument.
If the available bench cannot measure a claim, the claim stays unverified.
Never present simulated results as hardware results.

## The evidence ladder

Every result belongs to exactly one level. A higher level is never assumed
from a lower one, and a compile never proves hardware behavior.

| Level | What it proves | Typical artifacts |
|---|---|---|
| static | Configuration is internally consistent | pincheck, partition_check, schema validators |
| host | Logic behaves deterministically off-target | unit tests, engine evaluation math |
| firmware build | The image compiles for the target | build log, artifact hash |
| hardware test | The DUT did X on real silicon | serial capture, measurements, bench notes |

The hardware level splits further into `performed`, `not_performed` and
`inconclusive`. A record produced by the mock controller is labeled
`evidence_level: simulated` and `hardware: not_performed`; it may prove
the workflow, never the board.

## Bench model and board profiles

- A **controller** owns bench equipment: power switching, GPIO, ADC, reset,
  serial capture, sensors and stimulus. The DUT is never the controller.
- A **board profile** (`boards/*.json`) declares which pins may be touched,
  which are input-only or reserved, and which are ADC-capable. A pin absent
  from the profile is refused, not guessed.
- A **test definition** (`tests/definitions/*.json`) is data — preconditions,
  setup, stimulus, observation, measurement limits, timeout, retries, cleanup —
  over a closed action vocabulary: no shell, file or URL action exists.

Validate a tree before running anything:

```bash
python -m hil.boards boards
python -m hil.engine
```

Adding a board means adding one profile file; adding a test means adding
one definition file. Neither requires new code.

## Job workflow and approval gates

A job moves through a fixed state table. It parks at approval gates before
building and before flashing; `approve` resumes it. Retries are bounded
(default 1, hard maximum 5) and each retry records the correction it assumed.

```bash
curl -s -X POST http://127.0.0.1:8765/api/v1/jobs \
  -H "Authorization: Bearer $HIL_TOKEN" \
  -d '{"board_id": "mock-devkit", "test_ids": ["boot-banner"]}'
```

Follow `GET /api/v1/jobs/{id}` for state and history, `POST /api/v1/jobs/{id}/approve`
with `{"gate": "build"}` or `{"gate": "flash"}` to pass a gate, and
`GET /api/v1/jobs/{id}/results` after a terminal state.

## Bench safety rules

- Power defaults OFF. Enabling requires a positive, bounded duration that
  the controller enforces itself; an unbounded enable is refused.
- The emergency stop is sticky: once tripped, every power, GPIO and
  stimulus call fails until a human clears the bench.
- Only profile-declared pins may be driven; input-only, reserved and
  undeclared pins are safety blocks.
- GPIO, ADC and stimulus requests are re-validated locally before any
  request leaves the machine, including for remote bench agents.
- Tokens and secrets are redacted from audit logs; the API binds to
  localhost only unless explicitly reconfigured.
- A hardware emergency stop is hardware. Software estop is a convenience,
  not personnel protection.

## Evidence, results and regression

Finished jobs write `evidence/<job_id>/`: one schema-valid record per test,
the raw serial tail with its hash, a summary of attempts and corrections,
and a report carrying an honesty banner. Compare two runs with
`hil.evidence.compare_records`; verdicts are same, regressed, fixed,
changed, new, missing or inconclusive. INCONCLUSIVE is never a pass, and a
pass on a changed definition version is not a fix.

Read the records before citing them: `evaluation.result` is the outcome,
`classification` names firmware vs setup vs environment vs unknown, and
`levels` states exactly which ladder rungs were climbed.

## Honest-claim checklist

Before reporting success, confirm all of the following:

1. The cited job state is PASSED and every test record says `PASSED`.
2. `evidence_level` matches what you claim — `simulated` is never "tested
   on hardware".
3. The `levels` object shows `flash: completed` and `hardware: performed`
   for hardware claims; otherwise say what was not performed.
4. Measurements come with unit, expected range and absolute error.
5. A regression claim names both job ids and the comparator verdict.

For workflow docs see `docs/architecture/agent-orchestration.md`,
`docs/architecture/evidence-model.md` and `docs/guides/writing-test-cases.md`.
For pin-level analysis pair this skill with `esp32-adc-and-sensors`,
`brownout-rail-transient-measurement` and the `tools/` checkers.
