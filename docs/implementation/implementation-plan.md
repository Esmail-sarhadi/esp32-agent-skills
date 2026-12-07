# Implementation Plan — ESP32 Agent Skills 2.0 (HIL)

Program: turn the repository into an evidence-driven, mock-first,
Hardware-in-the-Loop development and validation platform without breaking any
existing capability.

Status legend: [x] complete, [ ] planned.

## Program rules (from the mission, binding for every phase)

1. Mock first. Every feature is developed and tested against a deterministic
   MockController before any physical adapter claims support.
2. Never mark a test PASSED because build or flash succeeded. Four levels are
   always distinct: static, host tests, firmware build, hardware test
   (performed / not performed / inconclusive).
3. No invented hardware facts. Unknown stays `UNKNOWN`. Board profiles cite
   provenance; simulation results are labeled simulated.
4. Preserve compatibility: skill contract, generated artifacts, installer UX,
   stdlib-only runtime, MIT license and attribution.
5. No GitHub pushes, no releases, no tag creation without explicit
   authorization. Local commits only on request.
6. New code lives outside the existing import graph: `tools/` may stay
   untouched; `hil/` may import `tools/` (via the registry), never the
   reverse.
7. stdlib only for runtime code. JSON for data and schemas (a YAML parser
   would be a new dependency; the mission allows JSON "based on repository
   conventions").

## Architecture decisions taken at planning time

- **New package `hil/`** (Python, stdlib) with subpackages `api`,
  `controllers`, `orchestrator`, `safety`, `evidence`, `measurement`,
  `serial`, plus `hil/registry.py` as the single checker registry.
- **`boards/` at top level** for board profiles and their JSON Schema.
  Profiles are data; adding one never edits `hil/`.
- **Test definitions in JSON** under `hil/testdefs/<family>/`.
- **Controller API**: `http.server`-based, versioned `/api/v1`, bound to
  127.0.0.1 by default, bearer token from a local file, JSONL audit log,
  explicit error codes, typed models via `dataclasses`.
- **Job states**: CREATED, PREFLIGHT, AWAITING_APPROVAL, BUILDING, BUILT,
  AWAITING_FLASH_APPROVAL, FLASHING, RUNNING, OBSERVING, EVALUATING, PASSED,
  FAILED, BLOCKED, CANCELLED, TIMED_OUT; transitions validated by a table.
- **Evidence**: `evidence/<job_id>/` runtime directory (gitignored) with
  `record.json`, raw artifacts (logs, measurements) and a rendered
  `report.md`; raw and interpreted data separated.
- **Registry**: extend `esp32_skills_cli.TOOLS` into a data-driven registry
  read by CLI, manifest generator, build script and HIL orchestrator
  (removes the `build.py` duplication, TD-05; keeps `--list` behavior).

## Phase 0 — Repository audit and baseline (complete)

Deliverables:

- [x] `docs/architecture/repository-audit.md`
- [x] `docs/architecture/current-capabilities.md`
- [x] `docs/architecture/technical-debt.md`
- [x] `docs/architecture/dependency-map.md`
- [x] Baseline validators green (`validate_skills`, `gen_manifest --check`,
      `gen_readme_catalog --check`)
- [x] Baseline test suite run recorded: 2058 tests, 5 Windows-only failures
      (installer path bug), 4 skips
- [x] `docs/implementation/implementation-plan.md`, `progress.md`,
      `validation-report.md`

Exit criteria met. No source changes were made in Phase 0.

## Phase 1 — Architecture and schemas (complete)

Deliverables:

- [x] `hil/registry.py`: single checker registry; CLI, `gen_manifest.py`,
      `build.py` read it; `--list` output unchanged; drift test added.
- [x] JsonSchemas (draft 2020-12, matching `schema/skill.schema.json` style):
      `boards/board-profile.schema.json`,
      `hil/testdefs/test-definition.schema.json`,
      `hil/evidence/evidence-record.schema.json`,
      `hil/api/models.schema.json` (request/response envelope).
- [x] Stdlib schema validator: a small `hil/schema.py` (no jsonschema
      dependency) + tests.
- [x] State machine module with transition table + tests.
- [x] `docs/architecture/hil-overview.md`, `hil-api.md`,
      `board-profiles.md`, `test-engine.md`, `agent-orchestration.md`,
      `safety-model.md`, `evidence-model.md` (skeletons refined per phase).

Exit criteria: registry parity test green; schemas validate the example data
committed with them; all existing tests unchanged and green (Linux).

## Phase 2 — Hardware abstraction and MockController (complete)

Deliverables:

- [x] `hil/controllers/base.py`: abstract controller interface (health,
      identify, power, gpio read/write, analog read, reset, serial,
      measurements, stimulus, emergency stop).
- [x] `hil/controllers/mock.py`: deterministic simulated hardware (seeded
      fixture per board profile).
- [x] `hil/safety/policy.py`: power default OFF, bounded actions, estop
      override, resource locks, pin validation against board profile,
      no shell passthrough.
- [x] API server on 127.0.0.1 + bearer token + audit JSONL + `/api/v1`
      endpoints (`health`, `capabilities`, `boards`, `jobs`, `power`,
      `measurements`, `gpio`, `serial/logs`, `reset`) with explicit error
      codes and timeouts.
- [x] Tests: API contracts, auth, estop, power default, invalid GPIO,
      concurrent access, disconnect handling.

Exit criteria: mock path fully usable; no endpoint exposed beyond localhost
by default.

## Phase 3 — Board profile system (complete)

Deliverables:

- [x] `boards/` schema + profiles for representative targets, starting with
      the SoCs already in `data/esp32-pins.json` (esp32, s2, s3, c3, c6, h2,
      p4); each field either sourced or `UNKNOWN`; SoC constraints reference
      `data/esp32-pins.json` instead of duplicating it.
- [x] Loader + validation + tests proving a new board requires no `hil/`
      code change.
- [x] `docs/guides/adding-a-new-board.md`.

Exit criteria: profile validation test; orchestrator loads profiles
dynamically.

## Phase 4 — Data-driven test engine (complete)

Deliverables:

- [x] JSON test definitions for the families the mock controller supports:
      boot/reset, GPIO, ADC, I2C, UART, SPI, sensors, power, protocols
      (MQTT/Modbus), OTA/recovery, deep sleep (only those implementable
      against mock + checkers).
- [x] Engine: discovery, preconditions, setup/cleanup, timeouts, retry
      policy, expected-range evaluation with tolerances, evidence hooks.
- [x] Tests: schema validation, evaluation math, timeout and retry behavior.

Exit criteria: simulated runs produce PASS/FAIL/INCONCLUSIVE deterministically.

## Phase 5 — Agent orchestration (complete)

Deliverables:

- [x] Job model implementing the state table; approval gates
      (`AWAITING_APPROVAL`, `AWAITING_FLASH_APPROVAL`); bounded retries
      (configurable, default low); full transition history.
- [x] Workflow runner: select board profile → preflight → build (mock) →
      flash (mock) → observe → evaluate → classify failures → propose
      correction → rerun → regression subset. Deviation: project inspection
      and the registry checkers run agent-side before job creation; the job
      contract stays device-facing (documented in
      `docs/architecture/agent-orchestration.md`).
- [x] Tests: state transitions, retry limits, timeout, cancellation,
      conflicting jobs (resource lock), cleanup after failure.

Exit criteria: end-to-end simulated job reaches PASSED or FAILED with
evidence; no infinite loop possible.

## Phase 6 — Evidence and regression (complete)

Deliverables:

- [x] Evidence record writer per job (schema-valid): job id, firmware hash
      (of the mock build artifact), board id + profile version, test
      definition version, tool/framework versions, build/flash results,
      serial logs, measurements, expected vs actual, timestamps, conditions,
      evaluation, failure reason, validity level.
- [x] Regression comparison: rerun evidence vs baseline evidence; per-test
      diff; flaky/inconclusive classification.
- [x] `docs/architecture/evidence-model.md`, `docs/guides/...` updates.

Exit criteria: two consecutive runs comparable; raw vs interpreted separation
tested (inconclusive never becomes PASSED).

## Phase 7 — Safety and security integration (complete)

Deliverables:

- [x] Policy tests for all mission Part 7 rules that are testable in mock:
      power default OFF, estop precedence, bounded durations, resource locks,
      authorization requirements, no arbitrary shell, GPIO validated against
      profile, secrets redaction in logs, local-only binding, audit trail.
- [x] Threat model + safety model documents finalized.
- [x] Physical adapters (`raspberry_pi.py`, `esp32_controller.py`) implemented
      against the documented interface with a documented protocol; hardware
      validation explicitly marked not performed.

Exit criteria: every safety rule has a test; adapters state their validation
level honestly.

## Phase 8 — Examples, documentation, CI, release readiness (complete)

Deliverables:

- [x] Skill `skills/esp32-hardware-in-the-loop/SKILL.md` (40–120 lines, 3+
      sections), with atomic updates to the corpus-count tests, manifests and
      installer expectations (TD-02), plus routing rules in `rules/` linking
      HIL skill to existing checkers/skills (TD-10).
- [x] Example project (ESP32-S3 sensor monitoring, mock scenario) with
      reproducible end-to-end run and one intentional failure → correction →
      regression; `docs/examples/simulated-hil-run.md`.
- [x] Guides: getting started, test bench, physical hardware validation,
      writing test-cases.
- [x] README: intro rewrite keeping the generated catalog; stale stats fixed
      (TD-01).
- [x] CI: extend `test.yml` for `hil/` tests and `compileall` (TD-15);
      Windows job for the suite (TD-06); no automatic publishing changes
      without approval (TD-12 noted, not "fixed" by silently changing
      release behavior).
- [x] Final validation report; full diff review; physical-hardware claims
      audit.

## Definition of done (program level)

All mission Part 14 criteria, each backed by a command output in
`docs/implementation/validation-report.md`. Where physical hardware is
required, the mock path is complete and the physical gap is documented.
