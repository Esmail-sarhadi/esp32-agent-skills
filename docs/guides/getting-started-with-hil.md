# Getting Started with HIL

The hardware-in-the-loop subsystem turns "it compiles" into a recorded,
evaluated claim: a job builds, flashes, observes, measures, evaluates and
writes evidence. It runs entirely on the standard library and ships with a
deterministic mock controller, so you can exercise the whole loop before a
board exists.

## Concepts in one minute

| Concept | Meaning |
|---|---|
| Board profile | `boards/*.json` — which pins are drivable, input-only, reserved, ADC-capable |
| Test definition | `tests/definitions/*.json` — data-only test: setup, stimulus, observation, limits |
| Controller | Owns bench equipment (power, GPIO, ADC, reset, serial, sensors); the mock is `MockController` |
| Job | One run of a test set on a board through the fixed state table |
| Evidence | `evidence/<job_id>/` — per-test records, raw serial tail, summary, report |

## Validate the trees

```bash
python -m hil.boards boards        # every profile parses and cross-checks
python -m hil.engine               # every definition parses and runs on the mock
```

## Run a job without the API

```python
from hil.boards import load_profile
from hil.controllers.mock import MockController
from hil.orchestrator import Orchestrator

profile = load_profile("boards/mock-devkit.json")
controller = MockController(profile)
orchestrator = Orchestrator(controller, profile)   # evidence/ written on terminal states
job = orchestrator.create_job({
    "board_id": profile["id"],
    "test_ids": ["boot-banner", "gpio-led-roundtrip"],
    "approve_build": True,
    "approve_flash": True,
})
job = orchestrator.run(job.id)
print(job.state, job.evaluation_result)
```

Without the `approve_*` flags the job parks at `AWAITING_APPROVAL`; resume
it with `orchestrator.approve(job.id, "build")` and later
`orchestrator.approve(job.id, "flash")`.

## Run a job over the local API

```python
from hil.boards import load_profile
from hil.controllers.mock import MockController
from hil.api.server import create_server

profile = load_profile("boards/mock-devkit.json")
server = create_server(MockController(profile), profile, "a-long-random-token",
                       port=8765)
server.serve_forever()
```

Then:

```bash
curl -s http://127.0.0.1:8765/api/v1/health
curl -s -X POST http://127.0.0.1:8765/api/v1/jobs \
  -H "Authorization: Bearer a-long-random-token" \
  -d '{"board_id": "mock-devkit", "test_ids": ["boot-banner"], "approve_build": true, "approve_flash": true}'
curl -s http://127.0.0.1:8765/api/v1/jobs/<job_id>/results
```

The API binds to `127.0.0.1` and refuses an empty token; nothing off-host
is reachable by default.

## Run the committed example

```bash
python examples/esp32s3-sensor-monitoring/run_demo.py
```

It demonstrates a failure, a bench correction and a regression verdict end
to end — see [docs/examples/simulated-hil-run.md](../examples/simulated-hil-run.md).

## Where to go next

- [writing-test-cases.md](writing-test-cases.md) — add your own definitions.
- [adding-a-new-board.md](adding-a-new-board.md) — map a real devkit.
- [test-bench-setup.md](test-bench-setup.md) — wire a physical bench.
- [physical-hardware-validation.md](physical-hardware-validation.md) — the
  evidence procedure before any hardware claim.
- [../architecture/agent-orchestration.md](../architecture/agent-orchestration.md)
  — state table, gates, retries and classification.

## Reading the result honestly

`job.state == "PASSED"` is necessary, not sufficient. Check each record's
`evidence_level` (`simulated` vs `bench`) and its `levels` object before
citing anything: a mock job records `flash: not_run` and
`hardware: not_performed` even when every test passes.
