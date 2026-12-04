# Writing Test Cases

A test definition is a JSON file; no Python is needed to add a test and no
code change is needed to run one. This guide shows the shape, the
constraints, and the review checklist before a definition is trusted.

## Where definitions live

- Committed examples: `tests/definitions/`.
- Your project: any directory of `*.json` files; load it with
  `hil.engine.load_definitions(directory)` or give
  `Orchestrator(..., definitions_dir=...)` the path.
- Filename must equal the `id` field (the loader enforces it).

## A complete example

```json
{
  "schema_version": "1.0",
  "id": "sensor-ambient-temperature",
  "version": "1.0.0",
  "description": "The ambient temperature fixture reads inside the 20..26 C band.",
  "category": "sensors",
  "requirements": {"capabilities": ["power", "measurements"], "socs": ["esp32s3"]},
  "setup": [
    {"action": "power.enable", "params": {"max_duration_ms": 30000}}
  ],
  "observation": [
    {"source": "sensor", "params": {"sensor_id": "temp", "measurement": "t"}}
  ],
  "measurements": [
    {"id": "t", "unit": "temperature_c", "expected_min": 20, "expected_max": 26,
     "tolerance_rel_percent": 0, "source": "mock"}
  ],
  "timeout_ms": 3000,
  "retries": 1,
  "safety": {"classification": "low", "requires_approval": false},
  "evidence_required": ["final-state"],
  "cleanup": [
    {"action": "power.disable"}
  ]
}
```

## The closed vocabulary

Sections run in order: `preconditions`, `setup`, `stimulus`, then
`observation`, then `cleanup` (always, even after failures).

Actions (8, nothing else parses): `power.enable`, `power.disable`,
`gpio.write`, `gpio.read`, `adc.read`, `reset`, `delay`, `stimulus.apply`.
Observation sources (5): `serial`, `gpio`, `adc`, `sensor`, `controller`.

There is deliberately no shell, file, or URL action. If a test needs
something the vocabulary cannot express, the controller interface grows a
typed operation — the definition format does not grow a scripting escape.

## Rules that keep results honest

- **One claim per test.** A definition that checks three unrelated things
  produces an ambiguous failure record.
- **Declare requirements.** `capabilities`, `boards`, `socs` — the engine
  refuses (BLOCKED, not FAILED) when the bench cannot honor them.
- **Bound everything.** `timeout_ms` must cover declared delays; a
  `power.enable` duration is mandatory and safety-capped controller-side.
- **Never widen a band to make a run pass.** Change the measurement or the
  expected value only with a recorded reason in the same change; the
  comparator treats a changed definition version as incomparable, so
  silent edits do not turn into "fixed" verdicts.
- **Version it.** `version` participates in regression comparison. Bump it
  when intent changes; keep it when only infrastructure changed.
- **Approval when it matters.** Set `requires_approval: true` for tests
  whose failure mode is physical (actuators, heaters, high current).
  The orchestrator gate and the engine flag are separate layers; both
  must open.

## Validate, run, read

```bash
python -m hil.engine path/to/definitions   # parse + schema check
```

```python
from hil.engine import load_definitions, run_test
from hil.boards import load_profile
from hil.controllers.mock import MockController

profile = load_profile("boards/mock-devkit.json")
controller = MockController(profile)
definition = [d for d in load_definitions("path/to/definitions") if d["id"] == "my-test"][0]
outcome = run_test(definition, controller, profile, approved=True)
print(outcome.result, outcome.notes)
```

Outcomes are PASSED, FAILED, INCONCLUSIVE, TIMED_OUT, BLOCKED. A missing
measurement or fixture yields INCONCLUSIVE — never PASSED. Review a new
definition by running it twice: two identical mock runs must produce
identical checks, otherwise the test depends on hidden state.
