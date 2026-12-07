# Data-Driven Test Engine

Status: implemented (Phase 4). Schema: `schemas/test-definition.schema.json`.
Engine: `hil/engine.py`. Definitions: `tests/definitions/` (6 committed).

## Test definition

A JSON document per test case: `id`, `version`, `description`, `category`,
`requirements` (capabilities, boards, socs), `preconditions`, `setup`,
`stimulus`, `observation`, `measurements`, `expected_conditions`,
`cleanup`, `timeout_ms`, `retries` (0-5), `safety` (classification +
approval flag), `evidence_required`.

Categories: boot, connectivity, gpio, adc, i2c, spi, uart, sensors, power,
ota, protocols, regression.

Files are named after the id (`<id>.json`); `python -m hil.engine` validates
a directory and exits non-zero on the first broken definition.

## Closed action vocabulary

Definitions execute against controller methods, one action to one method;
there is no way to express a shell command, a file path or a URL:

| Step action | Controller call |
|---|---|
| `power.enable` | `power_enable(max_duration_ms)` |
| `power.disable` | `power_disable()` |
| `reset` | `reset(method)` |
| `gpio.write` | `gpio_write(pin, value)` |
| `delay` | injected sleeper (advances the same clock the controller uses) |
| `stimulus.gpio_level` / `stimulus.adc_voltage` / `stimulus.serial_inject` | `stimulate(...)` |

Observations read: `serial` (`contains`), `gpio` (pin), `adc` (pin),
`sensor` (sensor_id), `controller` (`power.state` `on`/`off`). Numeric
observations link to a measurement via `params.measurement`.

Unknown actions, unknown parameters and dangling measurement links are
rejected at load time, not at run time.

## Evaluation model

- Measurements declare `expected_min`/`expected_max` plus optional absolute
  and relative tolerances. The allowed interval widens on both sides
  (`min - abs - |min|·rel%`, `max + abs + |max|·rel%`); the bounds are
  inclusive. Out-of-range evidence is a FAILURE.
- Outcomes are exactly: PASSED (every check satisfied), FAILED (evidence
  contradicts the definition), INCONCLUSIVE (evidence missing - no fixture,
  adapter fault, failed cleanup), TIMED_OUT (declared delays exceeded
  `timeout_ms`), BLOCKED (definition does not fit the board/controller, or
  the safety policy refused a step).
- Missing evidence is never PASSED. A failed cleanup downgrades a pass to
  INCONCLUSIVE, because the run is no longer citable.
- `requirements.capabilities` must be present in the controller's
  capability set; `boards`/`socs` must match the profile. A mismatch is
  BLOCKED with the reason, never a silent skip.
- A definition with `safety.requires_approval` refuses to run unless the
  caller passes `approved=True`; the orchestrator (Phase 5) owns the
  job-level approval gates.
- Retries are declared in the definition (max 5); the retry loop itself
  belongs to the orchestrator (Phase 5), which also bounds it by the job's
  budget.

## Determinism

The engine takes an injected `sleeper`; tests pass one that advances the
mock controller's fake clock, so delay steps, power deadlines and
measurements are fully deterministic. On a real adapter the default
sleeper is `time.sleep`.

## Simulation honesty

Mock measurements are synthetic and deterministic. Evidence generated from
them carries `evidence_level: simulated` and `controller.kind: mock`. A
simulated measurement never satisfies a hardware claim.

## Families not simulated

The mock has no buses, no flash and no sleep modes, so I2C/SPI timing,
OTA/recovery and deep-sleep definitions are intentionally absent. They
arrive with physical adapters (Phase 7+) - faking a bus acknowledgement
would produce confident, wrong evidence. The committed six cover boot,
GPIO, ADC, sensors, power and UART.
