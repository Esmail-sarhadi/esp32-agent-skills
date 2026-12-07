# ESP32-S3 sensor-monitoring demo (mock bench)

A reproducible hardware-in-the-loop example: one intentional failure, one
bench correction, one regression comparison — with evidence written for
every run. Everything runs against the deterministic mock controller, so
the evidence is labeled `simulated` and no physical board is touched.

## Scenario

An ESP32-S3 sensor node reports ambient temperature over UART. The test
set is two definitions in `definitions/`:

- `boot-banner` — after a hard reset the firmware prints `app: ready`.
- `sensor-ambient-temperature` — the temperature fixture must read inside
  20..26 °C.

Run 1 places the sensor inside the enclosure next to the voltage regulator
(fixture reads 31.5 °C): `boot-banner` passes, the temperature check fails,
and the job ends `FAILED` with a schema-valid evidence record naming the
measurement, its expected band and the absolute error.

The operator relocates the sensor. Run 2 uses the corrected bench fixture
(23.4 °C) and passes — no test criterion changed. The comparator then
reports `boot-banner: same` and `sensor-ambient-temperature: fixed`.

## Run it

From the repository root:

```bash
python examples/esp32s3-sensor-monitoring/run_demo.py
```

Optional argument: evidence output directory (default: `evidence/` inside
this example, gitignored).

Expected output ends with:

```text
Regression comparison (run 1 baseline vs run 2):
  boot-banner                  PASSED       -> PASSED       same
  sensor-ambient-temperature   FAILED       -> PASSED       fixed
  regressions: none
```

The script exits non-zero if either job state or any verdict differs, so
it doubles as a smoke test of the whole pipeline. A captured walkthrough
lives in [docs/examples/simulated-hil-run.md](../../docs/examples/simulated-hil-run.md).

## What this proves — and what it does not

Proves: the job pipeline, approval shortcuts, evaluation policy, evidence
writer and comparator work end to end, and a failure produces a record an
engineer can act on.

Does not prove: anything about real silicon. `evidence_level` is
`simulated`, `flash` is `not_run` and `hardware` is `not_performed` in
every record. A hardware claim needs a physical bench; see
[docs/guides/physical-hardware-validation.md](../../docs/guides/physical-hardware-validation.md).
