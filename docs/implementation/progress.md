# Implementation Progress

Program: ESP32 Agent Skills 2.0 — HIL evolution.
Baseline commit: `630bba4` (VERSION 1.8.0), audited 2026-12-04.

## Feature checklist

### Phase 0 — Repository audit and baseline — [x] complete (2026-12-04)

- [x] Repository cloned; facts extracted from the working tree and git
      history (630 commits, one tag, 659 skills, 20 tools).
- [x] Full subsystem inventory: `docs/architecture/repository-audit.md`.
- [x] Capability statement: `docs/architecture/current-capabilities.md`.
- [x] Debt register (16 items): `docs/architecture/technical-debt.md`.
- [x] Dependency graph: `docs/architecture/dependency-map.md`.
- [x] Validators: `validate_skills.py` → all valid; `gen_manifest.py
      --check` → match; `gen_readme_catalog.py --check` → match.
- [x] Baseline suite: 2058 tests, 102.7 s, 5 failures (Windows-only,
      `test_harness_install` path bug), 4 skips (needs `dist/`).
- [x] `docs/implementation/implementation-plan.md` created.
- [x] `docs/implementation/validation-report.md` seeded with the baseline.
- [x] No source files modified in this phase (docs only).

### Phase 1 — Architecture and schemas — [x] complete (2026-12-04)

- [x] Single checker registry: `build.py` now derives `MODULES` from
      `esp32_skills_cli.TOOLS` (no hand-maintained second list); drift test
      in `tests/test_registry.py`.
- [x] `hil/schema.py`: stdlib JSON Schema subset validator (draft 2020-12
      keywords used by this repo), with `check_schema()` rejecting
      unsupported keywords and cycle control.
- [x] `hil/states.py`: 15-state job machine; PASSED only reachable from
      EVALUATING; bounded retry edge EVALUATING -> BUILDING.
- [x] Schemas (in `schemas/`, following the existing convention):
      `board-profile.schema.json`, `test-definition.schema.json`,
      `evidence-record.schema.json`, `hil-api.schema.json`.
- [x] Tests: `tests/test_hil_schema.py` (21), `tests/test_hil_states.py`
      (11), `tests/test_registry.py` (5) - 37 new cases, all green.
- [x] `build.py --zipapp-only`: artifact builds and smoke-tests with the
      derived module list.
- [x] Architecture docs: `hil-overview.md`, `hil-api.md`, plus drafts for
      board profiles, test engine, agent orchestration, safety and evidence.

Deviation from plan: schemas live in the existing top-level `schemas/`
directory instead of `hil/` subdirectories, matching repository convention;
the docs for later phases are drafts and get finalized in their phases.

### Phase 2 — Hardware abstraction and MockController — [x] complete (2026-12-04)

- [x] `hil/controllers/base.py`: controller interface (identity, health,
      capabilities, power, GPIO, ADC, reset, serial, measurements, stimulus,
      emergency stop) with frozen dataclasses for info/health/measurement.
- [x] `hil/controllers/mock.py`: deterministic mock; power OFF by default
      with a deadline auto-off, serial ring of 2000 lines with absolute
      indexes, fixture-only sensors, per-pin deterministic ADC values,
      0..3.6 V stimulus window, sticky estop, `kind="mock"`/`simulated=True`
      so nothing it produces can pass as bench evidence.
- [x] `hil/safety/policy.py`: profile pin validation (declared/reserved/
      input-only), mandatory power duration bound (1..600000 ms), resource
      locks with `CONFLICT`, no shell passthrough anywhere.
- [x] `hil/errors.py`: stable error codes mapped to HTTP statuses.
- [x] Local-only API v1 in `hil/api/server.py` + `hil/api/audit.py`:
      bind 127.0.0.1 (refused otherwise), bearer token required on every
      route (empty token refused), JSONL audit with secret redaction,
      schema-validated bodies, 1 MiB body cap. Job routes answer
      `NOT_IMPLEMENTED` until Phase 5.
- [x] Tests: `tests/test_hil_mock.py` (20) and `tests/test_hil_api.py` (30,
      real HTTP through urllib) — `Ran 50 tests ... OK`.
- [x] Full suite: 2142 tests, 182.7 s, only the 5 known Windows installer
      failures; no existing test weakened.
- [x] `docs/architecture/hil-api.md` updated from contract to implemented
      state; running example added.

Deviation from plan: the estop endpoint (listed as "planned" in Phase 1)
shipped now, because the mock controller already had the behavior and the
test suite needed it. The audit default is `~/.esp32-hil/audit.jsonl`.

### Phase 3 — Board profile system — [x] complete (2026-12-04)

- [x] `boards/`: `mock-devkit` (synthetic, fully mapped fixture) and 7
      `reference-*` skeletons covering every SoC in `data/esp32-pins.json`;
      skeletons reserve only SoC-sourced flash/UART0/USB pins, carry
      strapping notes, and map no pins at all.
- [x] `hil/boards.py`: schema validation plus cross-field rules
      (filename==id, unique pins, mapped∩reserved empty, ADC∩reserved
      empty); `python -m hil.boards boards` validates a directory and exits
      non-zero on the first broken profile.
- [x] `docs/guides/adding-a-new-board.md` written;
      `docs/architecture/board-profiles.md` finalized.
- [x] Tests: `tests/test_hil_boards.py` (15), including a profile id that
      exists nowhere in the codebase - the "new board = new file" proof.
- [x] Mock and API suites consume `boards/mock-devkit.json` through the
      loader (one source of truth for the fixture board).
- [x] Full suite: 2160 tests, 138.0 s, only the 5 known Windows installer
      failures.

Deviation from plan: the reference profiles deliberately contain no mapped
pins. The plan asked for "profiles for representative targets"; inventing
a devkit pinout would break the never-invent-hardware rule, so the
skeletons carry only facts transcribed from `data/esp32-pins.json` and the
guide explains how to fill a real board.

### Phase 4 — Data-driven test engine — [x] complete (2026-12-04)

- [x] Test definitions (6, JSON) in `tests/definitions/`: boot banner, GPIO
      LED roundtrip, ADC bench voltage, sensor fixture, bounded power
      enable, UART boot messages. Families that the mock cannot honestly
      simulate (I2C/SPI bus timing, OTA, deep sleep) are documented as
      waiting for physical adapters instead of being faked.
- [x] `hil/engine.py`: loader with a closed action vocabulary (no shell,
      files or URLs expressible), deterministic execution with injected
      sleeper/clock, timeout budget on declared delays, tolerance
      arithmetic, and five outcomes (PASSED / FAILED / INCONCLUSIVE /
      TIMED_OUT / BLOCKED) that never overstate evidence.
- [x] `python -m hil.engine` validates a definitions directory.
- [x] Tests: `tests/test_hil_engine.py` (29), all green; every committed
      definition passes deterministically on the mock, and the
      `requires_approval` flag refuses to run without approval.
- [x] Full suite: `Ran 2187 tests ... FAILED (failures=5)` — exactly the
      known Windows `test_harness_install` set; the two approval-gate cases
      landed after the run and were verified by a targeted rerun (see
      validation report).

### Phase 5 — Agent orchestration — [x] complete (2026-12-04)

- [x] `hil/orchestrator.py`: `Job` + `Orchestrator` implementing the state
      table (including the two pre-approved edges PREFLIGHT→BUILDING and
      BUILT→FLASHING added to `hil/states.py`), approval gates, bounded
      retries (default 1, max 5) with recorded correction proposals, full
      append-only transition history, bench resource lock via
      `SafetyPolicy`, synchronous driving with hook-based cancellation.
- [x] Mock build/flash honesty: the build artifact is a deterministic
      hash (profile + sorted tests + fixed marker); a retry rebuilds the
      identical firmware and says so; flashing performs no hardware write
      and its note states that.
- [x] Evaluation classification: BLOCKED test → job BLOCKED; TIMED_OUT →
      job TIMED_OUT (no retry); FAILED → bounded retry while budget
      remains, then FAILED; INCONCLUSIVE-only → state FAILED with
      `evaluation_result: INCONCLUSIVE` (no retry, never PASSED); all
      PASSED → PASSED (the only path).
- [x] API: POST `/jobs`, GET `/jobs/{id}`, POST `/jobs/{id}/cancel`,
      POST `/jobs/{id}/approve` (new `job_approve_request` schema $def);
      `/results` stays 501 until Phase 6. Deviation: project inspection
      and registry checkers stay agent-side; the job contract is
      device-facing.
- [x] Tests: `tests/test_hil_orchestrator.py` (26), `tests/test_hil_api.py`
      grown to 37; all HIL suites together: `Ran 158 tests ... OK`.
- [x] Full suite: `Ran 2221 tests ... FAILED (failures=5)` — exactly the
      known Windows `test_harness_install` set (see validation report).

### Phase 6 — Evidence and regression — [x] complete (2026-12-04)

- [x] `hil/evidence.py`: writer producing `evidence/<job_id>/` with
      schema-valid `records/<test_id>.json` (final attempt), `serial.txt`
      (hash-referenced raw tail), `summary.json` (attempts, corrections,
      history) and `report.md` (honesty banner). The writer refuses
      invalid records, non-terminal jobs and jobs without a firmware hash.
- [x] Honest levels: a mock job records `build: passed`, `flash: not_run`
      (no hardware write), `hardware: not_performed`; simulated label and
      controller kind in every record.
- [x] `compare_records`: per-test verdicts (same/regressed/fixed/
      inconclusive/changed/new/missing/incomparable); pass→fail is a
      regression; inconclusive never counts as a pass.
- [x] Orchestrator writes evidence at terminal states (`evidence_dir`
      option; API default `evidence/`, gitignored); `GET /jobs/{id}/results`
      serves `job_results` (409 while unfinished or cancelled).
- [x] Tests: `tests/test_hil_evidence.py` (15) incl. the two-consecutive-
      runs-comparable exit criterion; API job tests grown to 39.
- [x] Full suite: run 6 (covers Phases 6 and 7): 2260 tests, 111.9 s,
      failures=5 — exactly the known Windows `test_harness_install` set
      (run 5 stalled in the environment and was killed; see validation
      report).

### Phase 7 — Safety and security integration — [x] complete (2026-12-04)

- [x] `docs/architecture/safety-model.md` finalized: 16 rules, each mapped
      to the test that proves it, plus the threat model and residual risks.
- [x] Structural pins (`tests/test_hil_safety.py`, 5): closed engine action
      vocabulary, closed observation sources, no shell/path/URL in any API
      request model, remote adapter covers the whole interface, and a
      tripped estop BLOCKS a whole job end-to-end.
- [x] Physical adapters: `RemoteController` (line-protocol bench-agent
      client) with `RaspberryPiController` and `Esp32Controller`;
      `docs/architecture/physical-adapters.md` documents the protocol.
      Local policy re-validates pins and power bounds before any request;
      error codes map onto the API exception classes; no reconnect loops.
      Both adapters carry `validation = "unverified"` - no bench run has
      been recorded, and the docs say so.
- [x] Tests: `tests/test_hil_remote_controllers.py` (17) with a loopback
      fake agent; `tests/test_hil_safety.py` (5).
- [x] Full suite: `Ran 2260 tests ... FAILED (failures=5)` — exactly the
      known Windows `test_harness_install` set (run 6; see validation
      report).

### Phase 8 — Examples, documentation, CI — [x] complete (2026-12-04)

- [x] Skill `skills/esp32-hardware-in-the-loop/SKILL.md` (120 lines,
      7 sections) + `LICENSE.txt`; atomic 660-count updates in the corpus,
      installer and advisory tests; manifests and README catalog
      regenerated by the tools; live docs (AGENTS.md, capabilities,
      dependency map) updated, audit snapshots left frozen.
- [x] Routing rules (TD-10): HIL workflow linked from
      `rules/common/agent-workflow.md` and `rules/embedded/hardware-safety.md`.
- [x] Example `examples/esp32s3-sensor-monitoring/` — intentional failure →
      bench correction → `fixed` verdict, enforced by
      `tests/test_hil_example.py` (2) and walked through in
      `docs/examples/simulated-hil-run.md`.
- [x] Guides: getting started, test bench setup, physical hardware
      validation, writing test cases.
- [x] README tagline + HIL section; stale stats fixed (TD-01) in README,
      harnesses/README and docs/index.html (660 skills, 15 checkers,
      2263 tests).
- [x] CI: compileall + HIL validators + example run in `test.yml`
      (TD-15); Windows suite job with `continue-on-error` and TD-06
      comment; `release.yml` note only (TD-12) — no publishing change.
- [x] Full suite: `Ran 2263 tests ... FAILED (failures=5)` — exactly the
      known Windows `test_harness_install` set (run 7).
- [x] Final validation report written; full diff reviewed (17 tracked
      files modified, all expected); physical-claims audit clean.

### Program closed (2026-12-04)

All Phase 0-8 exit criteria recorded in
`docs/implementation/validation-report.md`. Physical hardware remains
explicitly unverified; nothing was pushed, tagged or released.

### Post-audit remediation — TD-06 fixed (2026-12-04)

- [x] TD-06 fixed at the test call site in `tests/test_harness_install.py`
      (absolute `shutil.which("bash")`; script passed relative to
      `cwd=ROOT`; temp `HOME` honored). One regression test added
      (`test_list_mode_lists_every_skill`); all five original assertions
      unchanged; `install.sh` untouched.
- [x] Individual verification: six case-by-case runs, all OK; run 8:
      `Ran 2264 tests in 893.745s — OK` (0 failures, 0 errors; the +1 is
      the new regression test).
- [x] Windows CI job is gating now (`continue-on-error` removed);
      least-privilege `permissions: contents: read` added to `test.yml`
      and `release.yml` (workflow and build job; release job keeps
      `contents: write`).
- [x] `technical-debt.md` annotated with evidence-backed statuses;
      `pre-release-audit.md` updated with the remediation record.
- [x] Nothing committed, pushed, tagged or released; the three-stage
      authorization rule still applies.

## Open decisions

1. ~~Extract the checker registry~~ Done in Phase 1: `esp32_skills_cli.TOOLS`
   is the single source; `build.py` derives its module list from it; parity
   is test-enforced (`tests/test_registry.py`).
2. JSON (not YAML) for board profiles and test definitions, to keep the
   stdlib-only rule.
3. Corpus count constants (TD-02): derive from the directory listing in the
   same change that adds `skills/esp32-hardware-in-the-loop/` (Phase 8).
4. Physical adapters ship with an explicit `validation: unverified` status
   until a bench run is recorded (mission Part 5 and Part 13).

## Notes

- Every phase must run the full existing suite before and after; the
  Linux-equivalent baseline is "all green except the known Windows installer
  cases".
- Nothing is pushed to GitHub or released from this program without explicit
  authorization.
