# Agent Orchestration

Status: implemented (Phase 5). Job model and pipeline: `hil/orchestrator.py`.
State contract: `hil/states.py`. HTTP surface: `hil/api/server.py`.

## Job model

A job is created with a board id, one or more test definition ids, up to
two approval flags (`approve_build`, `approve_flash`, both default false in
the API) and a retry budget (`max_retries`, default 1, capped at 5). The
job id is random; the job history is append-only: every transition is a
`{state, at, note}` record and iterations are never collapsed.

Execution is synchronous: `Orchestrator.run` drives the pipeline until it
parks at a gate or reaches a terminal state, holding the `bench` resource
lock for the duration of each drive. `POST /jobs`, `POST /jobs/{id}/approve`
and `POST /jobs/{id}/cancel` are the three ways a job moves. A background
runner for slow physical adapters arrives with the adapters; the state
machine it will use is the same one.

## Pipeline

```
CREATED -> PREFLIGHT -> [AWAITING_APPROVAL] -> BUILDING -> BUILT
        -> [AWAITING_FLASH_APPROVAL] -> FLASHING -> RUNNING -> OBSERVING
        -> EVALUATING -> PASSED | FAILED | BLOCKED | TIMED_OUT
                         \-> BUILDING (bounded retry)
```

- PREFLIGHT verifies that the attached board matches the job, every test
  id exists, and every definition's requirements fit the controller and
  profile. A mismatch is BLOCKED with the reason; nothing runs.
- The bench lock conflicts are BLOCKED at preflight (a job that cannot even
  start) or a 409 CONFLICT when a parked job tries to resume while a human
  holds the bench.
- BUILDING hashes profile id+version, sorted test ids and a fixed
  `mock-firmware-v1` marker. The artifact is deterministic: a retry
  rebuilds the identical simulated firmware and the BUILT note says so. No
  fake "corrected binary" is ever produced.
- FLASHING performs no hardware write on the mock; its note states that.
- OBSERVING executes the job's definitions through the engine with the
  injected sleeper. Each attempt is stored as a list of `TestRun` records.

## Evaluation and classification

Exactly one outcome per attempt:

- Any BLOCKED test -> job BLOCKED (`classification: setup-or-policy`): a
  refused test is not firmware evidence.
- Any TIMED_OUT test -> job TIMED_OUT. Timeouts are not retried.
- Any FAILED test -> `classification: firmware`; while budget remains the
  job records a correction proposal naming the failing tests and re-enters
  BUILDING; with budget exhausted it ends FAILED.
- Only INCONCLUSIVE evidence -> job FAILED with `evaluation_result:
  INCONCLUSIVE`: the evidence does not support PASSED, and pretending a
  missing measurement is a firmware defect would be equally dishonest, so
  no retry is spent on it.
- All PASSED -> job PASSED. This is the only path to PASSED, and it cannot
  be reached from BUILDING, BUILT or FLASHING.

## Approval gates

With `approve_build: false` the job parks at AWAITING_APPROVAL before any
build; `approve_flash` governs the second gate. `approve(job_id, gate)`
must name the gate the job is actually parked at, otherwise 409 CONFLICT.
The engine-level `requires_approval` flag stays a second line of defense:
the orchestrator passes `approved=True` to the engine only inside a job
drive, i.e. after the job gate that the flag belongs to has been crossed.

## Cancellation

`cancel` moves any non-terminal job to CANCELLED immediately, including
from inside a pipeline hook: the orchestrator unwinds the drive at the
next transition and releases the bench lock. Cancelling a terminal job is
409 CONFLICT.

## Checker stage scope

Repository checkers (static tools in `tools/`, routed by the skills) run
agent-side via the CLI, before a job is created; the job pipeline starts at
the controller. A firmware project path is deliberately not part of the
job contract, so the controller API stays a device-facing surface.

## Agent obligations

- The agent may not edit a test's acceptance criteria to convert a FAILED
  into a PASSED. Changing a definition is a reviewed change with its own
  version number.
- The final report distinguishes static analysis, host tests, firmware
  build, flash result, hardware test (passed / failed / inconclusive / not
  performed).
- When the controller is a mock, every result is labeled simulated.
