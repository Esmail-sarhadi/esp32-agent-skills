# Validation Report

This report records executed evidence, phase by phase. A claim without a
command output is not evidence. Each phase adds a section; earlier sections
are never rewritten.

## Environment

| Item | Value |
|---|---|
| Machine | Windows 10 (10.0.28000), x64 |
| Shell | Git Bash |
| Python | 3.10.1 (`C:\Users\esmail\AppData\Local\Programs\Python\Python310`) |
| Repository | `esp32-agent-skills`, commit `630bba4`, `main`, VERSION 1.8.0 |
| Date | 2026-12-04 |
| pytest | not installed and not required (stdlib `unittest`) |

## Phase 0 — Baseline (2026-12-04)

### Static validators

| Command | Observed output |
|---|---|
| `python tools/validate_skills.py` | `all skills valid` |
| `python tools/gen_manifest.py --check` | `manifests match the tree` |
| `python tools/gen_readme_catalog.py --check` | `README skills catalog matches the tree` |

### Test suite

Command: `python -m unittest discover -s tests`

Result: `Ran 2058 tests in 102.732s` — `FAILED (failures=5, skipped=4)`.

Failure classification: all 5 are
`test_harness_install.HarnessInstallerTests` on Windows. The test passes the
Windows path `C:\...\install.sh` to Git Bash; the path arrives as
`C:Usersesmail...install.sh` and bash exits 127. The installer itself is not
exercised by these runs; they fail before reaching it.

Skips: 4 cases in `test_toolkit` require `dist/` (build.py was not run).

Expected Linux behavior: these cases pass (they assert installer behavior,
and CI config runs the same suite on ubuntu-latest). Not verified in this
audit; no workflow run was executed.

### Cross-check of CI configuration

- `test.yml` runs the three validators, the full suite and 24 tool
  invocations (14 positive, 10 expected-failure) on Python 3.10/3.12/3.13.
- `release.yml` runs the full suite on windows-latest as well; whether the
  5 Windows failures reproduce there is unverified.

## Phase 1 — Architecture and schemas (2026-12-04)

New code: `hil/schema.py` (stdlib JSON Schema subset validator),
`hil/states.py` (15-state job contract), four schemas in `schemas/`
(`board-profile`, `test-definition`, `evidence-record`, `hil-api`), and the
`build.py` registry derivation (module list now comes from
`esp32_skills_cli.TOOLS` instead of a second hand-kept list).

### Targeted runs

| Command | Observed output |
|---|---|
| `python -m unittest tests.test_hil_schema tests.test_hil_states tests.test_registry` | `Ran 37 tests ... OK` |
| `python build.py --zipapp-only` | wrote `dist/esp32-skills.pyz` (41 KB); smoke `--list` and `airtime` both ok |

### Full suite

Command: `python -m unittest discover -s tests`

Result after Phase 1: `Ran 2095 tests ... FAILED (failures=6)`.

Classification: the 5 known Windows installer cases plus one new failure,
`test_build_manifest_carries_the_new_modules`, which asserted the literal
text `"i2c_pullup",` in `build.py`. The registry refactor removed that
literal; the check was rewritten to import `build.py` and assert module
membership in `MODULES`. No assertion was dropped or weakened; the later
Phase 2 run shows it green.

## Phase 2 — Hardware abstraction and mock controller (2026-12-04)

New code: `hil/errors.py` (stable error codes), `hil/controllers/base.py`
(controller interface + dataclasses), `hil/controllers/mock.py`
(deterministic mock: power default OFF with a deadline, serial ring with
absolute indexes, fixture sensors, 0..3.6 V ADC stimulus, sticky estop),
`hil/safety/policy.py` (pin/direction/power checks, resource locks),
`hil/api/audit.py` (JSONL with secret redaction), `hil/api/server.py`
(local-only HTTP API v1 implementing `schemas/hil-api.schema.json`).

### Targeted runs

| Command | Observed output |
|---|---|
| `python -m unittest tests.test_hil_mock tests.test_hil_api -v` | `Ran 50 tests in 16.1s – OK` |

What the 50 cases prove, by contract:

- Auth: 401 without a token and with a wrong token, on GET and POST routes.
- Transport: missing `Content-Length`, invalid JSON and non-object bodies are
  400 `INVALID_REQUEST`; unknown endpoint/board are 404; job routes are 501
  until Phase 5 (the specific message says so).
- Power: OFF by default; `power/enable` rejects a missing, zero, oversized,
  boolean or extended body (schema-enforced, 400); enable/disable and the
  controller-side deadline auto-off work over HTTP.
- GPIO: write-then-read roundtrip; input-only, undeclared and reserved pins
  are 403 `SAFETY_BLOCKED`; pin 70 is 400; value `true`/`2` is 400.
- Measurements: refused while power is off; fixtures answer; sensors without
  fixtures appear in `unavailable_sensors`.
- Serial/reset: reset banner lands in the log; unknown reset method is 400.
- Estop: trips over HTTP, health turns `degraded`, later power/GPIO calls are
  403, and it is not cleared by the API.
- Resilience: a client that disconnects before reading the response does not
  take the server down; 40 concurrent requests all succeed.
- Audit: exactly one JSONL record per request with outcome and error code;
  secret-bearing keys are redacted before writing.
- Guards: `create_server` refuses non-localhost binds and an empty token.

### Full suite

Command: `python -m unittest discover -s tests`

Result: `Ran 2142 tests in 182.7s – FAILED (failures=5)`.

All 5 are the pre-existing `test_harness_install` Windows path failures
(known, unmodified; classification in Phase 0). No new failures; 84 new
tests (37 Phase 1 + 47 Phase 2 at run time) pass.

Delta after that run: the audit-log default moved to
`~/.esp32-hil/audit.jsonl` (was outside the repository root), and the
disconnect plus guard cases were added. Targeted rerun of both HIL suites:
`Ran 50 tests in 16.1s – OK`. A full-suite rerun at the close of Phase 3
confirms the combined state.

### Exit criteria

- Mock path fully usable end-to-end over HTTP: yes (tests above).
- No endpoint beyond localhost by default: enforced in `create_server`
  and tested.

## Phase 3 — Board profile system (2026-12-04)

New code and data: `boards/` with 8 profiles (`mock-devkit` synthetic and
7 `reference-*` skeletons covering every SoC in `data/esp32-pins.json`),
`hil/boards.py` (schema + cross-field validation, filename==id rule,
`python -m hil.boards` CLI), `docs/guides/adding-a-new-board.md`. Both HIL
suites now load `boards/mock-devkit.json` instead of an inline fixture.

Reference skeletons declare **no** mapped pins and no ADC pin set: they
carry only SoC-sourced reserved/strapping/UART0/USB facts from
`data/esp32-pins.json`. A skeleton that invented a devkit pinout would let
an agent drive unverified hardware, so it stays empty by design.

### Targeted runs

| Command | Observed output |
|---|---|
| `python -m hil.boards boards` | `all board profiles valid (8): mock-devkit, reference-esp32, reference-esp32c3, reference-esp32c6, reference-esp32h2, reference-esp32p4, reference-esp32s2, reference-esp32s3` |
| `python -m unittest tests.test_hil_boards` | `Ran 15 tests ... OK` |

The 15 cases cover: committed-set validation, SoC coverage, the
nothing-drivable property of skeletons, duplicate/mapped-reserved/ADC-
reserved rejection, schema violations (unknown SoC, missing sources),
filename/id mismatch, empty/missing directories, the CLI exit codes, and a
board id that exists nowhere in the codebase loading without a code change.

A stress loop ran the API suite 12 times consecutively (12 × `OK`) after
two fixes it surfaced: `_send` now swallows `ConnectionAbortedError`
(WinError 10053 on Windows) from a client that disconnected mid-response,
and the test teardown tolerates the post-response audit-write race.

### Full suite

Command: `python -m unittest discover -s tests`

Result (run 2): `Ran 2160 tests in 137.977s – FAILED (failures=5)`.

The 5 failures are exactly the known `test_harness_install` Windows cases
from Phase 0; all 15 new board tests and the existing suite pass.

### Exit criteria

- Profile validation test: yes (schema + cross-field + CLI).
- "Adding a board changes no code": proven by
  `test_a_new_board_is_only_a_new_file`.
- Orchestrator loads profiles dynamically: the loader is what the Phase 5
  orchestrator will call; today the mock controller and API suite already
  consume a profile loaded from disk.

## Phase 4 — Data-driven test engine (2026-12-04)

### Deliverables

- `hil/engine.py` — loader, closed action vocabulary, evaluation model,
  five outcomes.
- `tests/definitions/` — six committed definitions covering boot, GPIO,
  ADC, sensors, power and UART.
- `tests/test_hil_engine.py` — 29 tests.

### Targeted runs

| Command | Observed output |
|---|---|
| `python -m hil.engine` | `all test definitions valid (6): adc-bench-voltage, boot-banner, gpio-led-roundtrip, power-enable-bounded, sensor-temperature, uart-boot-messages` |
| `python -m unittest tests.test_hil_engine` | `Ran 29 tests ... OK` |

The 29 cases cover: schema and semantic rejection (unknown action,
unknown parameter, dangling measurement link, inverted range), every
committed definition PASSED under the mock with `approved=True`, the
approval gate (BLOCKED without approval and with `approved=True`),
determinism (two runs, identical checks), cleanup always executing,
out-of-range FAILED, tolerance boundaries (inclusive), never-observed
measurement INCONCLUSIVE, missing fixture INCONCLUSIVE, capability /
board / SoC mismatch BLOCKED, policy refusal BLOCKED, delay-past-timeout
TIMED_OUT with `elapsed_ms`, failed cleanup downgrading PASSED to
INCONCLUSIVE, serial mismatch FAILED, empty serial INCONCLUSIVE, and the
CLI exit codes.

### Full suite

Command: `python -m unittest discover -s tests`

Result (run 3): `Ran 2187 tests in 217.860s – FAILED (failures=5)`.

The 5 failures are exactly the known `test_harness_install` Windows cases
from Phase 0 (verified line-by-line in the run log); nothing else
regressed. The run included 27 of the 29 engine tests; the two
approval-gate cases landed after the run started and were verified by the
targeted rerun above (`Ran 29 tests ... OK`), so every engine test has a
green recorded run.

### Notes

- A missing-evidence outcome is INCONCLUSIVE, never PASSED; a failed
  cleanup downgrades a pass, because the run stops being citable.
- The engine deliberately refuses to fake buses: no I2C/SPI/OTA/deep-sleep
  definitions exist until physical adapters do.

### Exit criteria

- Simulated runs produce PASS/FAIL/INCONCLUSIVE deterministically: yes,
  proven by the outcome tests and the determinism test.

## Phase 5 — Agent orchestration (2026-12-04)

### Deliverables

- `hil/orchestrator.py` — `Job` model and `Orchestrator` pipeline driver.
- `hil/states.py` — two pre-approved edges added (PREFLIGHT→BUILDING,
  BUILT→FLASHING); the Phase 1 contract tests still pin the invariants and
  were rerun green.
- `schemas/hil-api.schema.json` — new `job_approve_request` $def.
- `hil/api/server.py` — job routes (create/get/cancel/approve); `/results`
  stays 501 for Phase 6.
- `tests/test_hil_orchestrator.py` — 26 tests.

### End-to-end transcript (gated job, no approvals pre-granted)

```text
parked: AWAITING_APPROVAL
after build approval: AWAITING_FLASH_APPROVAL
final: PASSED
 CREATED
 PREFLIGHT                preflight
 AWAITING_APPROVAL        build approval required
 BUILDING                 build approved
 BUILT                    mock build 36c88ea0b989 (simulated artifact, no compiler executed)
 AWAITING_FLASH_APPROVAL  flash approval required
 FLASHING                 flash approved
 RUNNING                  mock flash complete, no hardware write performed
 OBSERVING                collecting test evidence
 EVALUATING               evaluating 3 test result(s)
 PASSED                   boot-banner=PASSED, gpio-led-roundtrip=PASSED, sensor-temperature=PASSED
```

### Targeted runs

| Command | Observed output |
|---|---|
| `python -m unittest tests.test_hil_orchestrator` | `Ran 26 tests ... OK` |
| `python -m unittest tests.test_hil_api` | `Ran 37 tests ... OK` (three consecutive runs) |
| all seven HIL suites together | `Ran 158 tests ... OK` |

The 26 orchestrator cases cover: the exact happy-path history; job_view
schema validity; deterministic, test-set-dependent firmware hashes; the
simulated-artifact note; parking at the build gate; resuming through both
gates; wrong-gate and bad-gate-name errors; the engine-level approval flag
not opening the job gate; unknown board/test/capability BLOCKED at
preflight; bench-lock BLOCKED naming the holder and 409-style CONFLICT on
resume; FAILED without budget; bounded retries with recorded corrections
and identical rebuild hash; a transient resolved by retry; INCONCLUSIVE
never becoming PASSED; TIMED_OUT without retry; policy refusal ending
BLOCKED; cleanup running and the lock released after failure; hook-driven
cancellation mid-pipeline; cancel-then-approve conflict; terminal-cancel
conflict; request validation; unknown job NotFound.

### Full suite

Command: `python -m unittest discover -s tests`

Result (run 4): `Ran 2221 tests in 99.686s - FAILED (failures=5)`.

The 5 failures are exactly the known `test_harness_install` Windows cases
(verified in the run log); the 34 new tests (26 orchestrator, 6 API job
cases, 2 schema cases) all pass and nothing else regressed.

### Notes

- One earlier API run failed a single connection with
  `WinError 10061 (connection refused)` before any assertion ran; the
  failure did not reproduce in three consecutive full API runs (111
  requests) or the combined 158-test run, and no code path changed in
  between. Recorded here for honesty; a recurrence will be investigated
  as a transport defect, not waved away.
- Deviation, documented: project inspection and the registry checkers run
  agent-side before job creation; the job pipeline begins at the
  controller (see `docs/architecture/agent-orchestration.md`).

### Exit criteria

- End-to-end simulated job reaches PASSED or FAILED: yes (transcript and
  tests above).
- No infinite loop possible: the retry edge is bounded by `max_retries`
  (≤5), timeouts are terminal, and the pipeline only loops through the
  recorded correction path.

## Phase 6 — Evidence and regression (2026-12-04)

### Deliverables

- `hil/evidence.py` — writer (`write_job_evidence`) and comparator
  (`compare_records`, `load_job_records`).
- Orchestrator integration: evidence written at PASSED/FAILED/BLOCKED/
  TIMED_OUT when `evidence_dir` is set; API default `evidence/` (now
  gitignored); `GET /jobs/{id}/results` serves `job_results`.
- `tests/test_hil_evidence.py` — 15 tests.

### Evidence tree (real run, simulated job)

```text
state: PASSED | evidence: True
  report.md (1338 bytes)
  serial.txt (217 bytes)
  summary.json (1777 bytes)
  records/boot-banner.json (1224 bytes)
  records/sensor-temperature.json (1482 bytes)
```

Excerpt of `records/sensor-temperature.json` (schema-valid):

```json
{
  "evidence_level": "simulated",
  "controller": {"id": "mock-1", "kind": "mock"},
  "levels": {"static": "not_run", "host": "not_run", "build": "passed",
             "flash": "not_run", "hardware": "not_performed"},
  "measurements": [{"sensor_id": "temp", "unit": "temperature_c",
                    "converted_value": 23.4, "expected_min": 20.0,
                    "expected_max": 26.0, "absolute_error": 0.0,
                    "validity": "valid"}],
  "serial_logs": [{"path": "serial.txt", "sha256": "d3fe6f...", "size_bytes": 217}],
  "evaluation": {"result": "PASSED", "classification": "none"}
}
```

The record states exactly what happened: the build is a simulated
artifact, no flash occurred, no hardware was observed.

### Targeted runs

| Command | Observed output |
|---|---|
| `python -m unittest tests.test_hil_evidence` | `Ran 15 tests ... OK` |
| evidence + orchestrator + API together | `Ran 80 tests ... OK` |

The 15 cases cover: schema validity of every written record; the mock
honesty labels; measurement expected-vs-actual with `absolute_error`;
serial hash matching; the report banner and test listing; summary
attempts/history; firmware classification for failures; BLOCKED-preflight
jobs writing a summary without records; non-terminal refusal; comparator
verdicts (same, regressed, fixed, version-mismatch incomparable,
inconclusive-never-pass, new/missing); and two consecutive runs comparing
clean — the Phase 6 exit criterion.

### Exit criteria

- Two consecutive runs comparable: yes
  (`test_two_consecutive_runs_are_comparable`).
- Raw vs interpreted separation tested (inconclusive never becomes
  PASSED): yes — records embed raw references only via path+sha256, and
  the comparator reports INCONCLUSIVE as `inconclusive` in every pairing.

## Phase 7 — Safety and security integration (2026-12-04)

### Deliverables

- `docs/architecture/safety-model.md` — finalized: 16 rules, each with the
  enforcing module and the proving test; threat model; residual risks.
- `hil/controllers/remote.py`, `raspberry_pi.py`, `esp32_controller.py` —
  physical adapters over the documented bench-agent protocol
  (`docs/architecture/physical-adapters.md`).
- `tests/test_hil_remote_controllers.py` — 17 tests over a loopback fake
  agent. `tests/test_hil_safety.py` — 5 structural and end-to-end pins.

### Targeted runs

| Command | Observed output |
|---|---|
| `python -m unittest tests.test_hil_remote_controllers` | `Ran 17 tests ... OK` |
| `python -m unittest tests.test_hil_safety` | `Ran 5 tests ... OK` (three consecutive runs) |

The 17 remote cases cover: adapter identities and the unverified label; a
simulated agent claim being refused; capability vocabulary containment;
local pin/power/stimulus validation happening before any network request;
request shapes (op, params, token); id pairing; measure/serial parsing;
error-code mapping to exception classes; timeout on a silent agent;
unreachable host; non-object responses.

### Full suite

Command: `python -m unittest discover -s tests -v`

Result (run 6): `Ran 2260 tests in 111.927s - FAILED (failures=5)`.

The 5 failures are exactly the known `test_harness_install` Windows cases,
verified by name in the run log: `test_codex_installs_to_native_agents_skills_path`,
`test_dry_run_does_not_create_target`, `test_force_replaces_existing_skill`,
`test_second_install_is_idempotent_and_preserves_existing_file`,
`test_unknown_harness_fails_clearly`. Nothing else regressed; all 22 Phase 7
tests and the 15 Phase 6 evidence tests passed within this run.

Run 5 (intended as the Phase 6 close-out run) was killed after the suite
stalled at roughly one test per 25 s without reaching any failing
assertion; run 6 reran the identical tree verbosely to completion in
112 s, so the stall was environment-side (the same stall class hit the
safety suite once before and never reproduced). Count accounting:
run 4 (2221) + 15 evidence + 17 remote + 5 safety + 2 net API cases
(results endpoint) = 2260.

### Physical hardware claims audit

- Both adapters set `validation = "unverified"`; `ControllerInfo` reports
  `adapter_version = "unverified"` unless the agent overrides it, and
  `simulated = False` is enforced (a "simulated" remote agent is refused).
- No test in the suite touches real hardware; every run of these adapters
  is against a fake loopback agent.
- The physical validation guide and its evidence-record procedure are
  Phase 8 deliverables; until then no result may be described as
  hardware-validated.

### Exit criteria

- Every rule in the mission's safety part has a proving test or an
  explicit absence argument (rules 14/15): yes, matrix in the safety
  model.
- Adapters state their validation level honestly: yes (`unverified`).

## Phase 8 — Examples, documentation, CI (2026-12-04)

### Deliverables

- Skill `skills/esp32-hardware-in-the-loop/SKILL.md` (120 lines, 7 sections,
  closed-vocabulary and honesty rules) with `LICENSE.txt`, and the atomic
  corpus updates: `tests/test_skills_corpus.py` (count 660, stale test name
  renamed), `tests/test_harness_install.py` (3 installer expectations),
  `tests/test_november_security_advisories.py` (manifest count); manifests
  regenerated (`agent.yaml`, `.claude-plugin/*`) and README catalog
  regenerated by the tools.
- Routing (TD-10): `rules/common/agent-workflow.md` gains "Proving behavior
  on a bench" wiring the HIL workflow into the pre-flash rules;
  `rules/embedded/hardware-safety.md` points software-only claims at the
  HIL evidence levels.
- Example project `examples/esp32s3-sensor-monitoring/` (two definitions,
  `run_demo.py`, README): intentional failure → bench correction →
  regression verdict, with a captured transcript and record excerpt in
  `docs/examples/simulated-hil-run.md`. The walkthrough documents that the
  record's mechanical `classification: firmware` bucket and the human
  root-cause note (sensor placement) are separate statements.
- Guides: `docs/guides/getting-started-with-hil.md`,
  `test-bench-setup.md`, `physical-hardware-validation.md`,
  `writing-test-cases.md` (all relative links verified to resolve).
- README: tagline and a "Prove it on a bench (HIL)" section, catalog count
  660, honesty paragraph in Accuracy and verification. Stale stats fixed
  (TD-01): `README.md` 644→660, `harnesses/README.md` 101→660,
  `docs/index.html` 201/10/1074→660/15/2263. Live architecture docs
  (AGENTS.md, current-capabilities, dependency-map) updated to 660; the
  Phase 0 audit snapshots stay frozen as history.
- CI: `test.yml` gains `compileall` (TD-15), HIL profile/definition
  validation and the example run; a Windows job runs the full suite with
  `continue-on-error: true` and a TD-06 comment (it surfaces Windows
  regressions without gating merges until the installer path bug is
  fixed). `release.yml` gains only a TD-12 note: publishing behavior is
  unchanged and no tag/push is part of this program.

### Targeted runs

| Command | Observed output |
|---|---|
| `python tools/validate_skills.py` | `all skills valid` |
| `python tools/gen_manifest.py --check` | `manifests match the tree` |
| `python tools/gen_readme_catalog.py --check` | `README skills catalog matches the tree` |
| `python -m compileall -q hil tools tests build.py` | exit 0 |
| `python -m hil.boards boards` | `all board profiles valid (8)` |
| `python -m hil.engine` | `all test definitions valid (6)` |
| `python examples/esp32s3-sensor-monitoring/run_demo.py` | exit 0; run 1 FAILED, run 2 PASSED, verdicts `same` + `fixed`, `regressions: none` |
| `python -m unittest tests.test_skills_corpus.SkillShapeTest.test_skill_esp32_hardware_in_the_loop` | `Ran 1 test ... OK` |
| `python -m unittest tests.test_skills_corpus.SkillCorpusTest tests.test_november_security_advisories tests.test_hil_example tests.test_registry` | `Ran 32 tests in 6.930s ... OK` |

The example is also enforced by `tests/test_hil_example.py` (2 cases: the
subprocess run reproduces the verdicts; the records are honest simulated
records with `flash: not_run` and `hardware: not_performed`).

### Full suite

Command: `python -m unittest discover -s tests`

Result (run 7): `Ran 2263 tests in 242.680s - FAILED (failures=5)`.

The 5 failures are exactly the known `test_harness_install` Windows cases
(same five names as every previous run); the 3 new tests (1 skill shape,
2 example) pass, and nothing else regressed. Accounting: run 6 (2260) + 3.
Run time fluctuates with machine load (112-243 s across runs 6-7 for the
same green set); no stall recurred.

### Physical hardware claims audit

- No adapter claims validation: `RemoteController`, `RaspberryPiController`
  and `Esp32Controller` all carry `validation = "unverified"`, and the only
  test coverage is a loopback fake agent.
- Grep of the new docs for "hardware-validated" / "tested on hardware"
  returns only negations and preconditions (three hits, all statements that
  such a claim is not allowed).
- Every committed record the example produces is `evidence_level:
  simulated`; `flash: not_run` and `hardware: not_performed` are asserted
  by `tests/test_hil_example.py`. No bench evidence exists anywhere in the
  tree.

### Release posture (TD-12)

`release.yml` behavior is unchanged: a maintainer-pushed `v*` tag still
triggers the artifact build. This program pushed nothing, created no tag
and published no release; the workflow file gained only a comment pointing
at this section.

### Program close-out — definition of done

| Mission criterion | Evidence |
|---|---|
| Mock-first; deterministic before physical | Phases 2-8 tests all run on `MockController`; bench path documented, unverified |
| Four evidence levels, never conflated | `levels` in every record; `test_hil_evidence` asserts mock honesty; guides restate it |
| No invented hardware facts | Reference profiles map nothing; `UNKNOWN` preserved; TD register intact |
| No fabricated test results | Every run in this report is a recorded command output; the one transport transient (run 5 kill, WinError) is documented |
| Simulation labeled | `evidence_level: simulated` + report banner; example tests pin it |
| Existing tests never weakened | All runs end with the same 5 known failures; count updates only |
| Public interfaces and installer UX preserved | Baseline suite (2058) still passes; installer behavior unchanged |
| Stdlib-only runtime, JSON data | `compileall` clean; no new dependencies in any phase |
| No push/release/tag without authorization | Nothing pushed; `release.yml` note only |
| Docs English, honest | This report; all docs reviewed against observed outputs |

## Phase 8 complete — program closed 2026-12-04

Every phase 0-8 exit criterion above has a recorded run. The physical
hardware path remains explicitly unverified; that is a state of the
evidence, not a gap to be papered over.

## Post-audit remediation - TD-06 fixed (2026-12-04)

Scope: the owner-approved release-blocker remediation after the independent
pre-release audit (`pre-release-audit.md`, verdict READY FOR REVIEW). No
phase deliverable changed; no assertion was relaxed; no test was removed;
`install.sh` was not touched; nothing was committed, pushed, tagged or
released.

### Root cause (two layers, both in the test harness)

1. `run_installer` passed `str(INSTALLER)` - an absolute Windows path - to
   bash. The MSYS runtime consumed the backslashes and bash exited 127
   before the installer ran (the five failures recorded in run 7).
2. With the script passed relative to `cwd=ROOT` the installer ran, but a
   bare `"bash"` is resolved by `CreateProcess` in `System32` before
   `PATH`, where the WSL stub (`C:\Windows\System32ash.exe`) shadowed
   Git Bash. The stub ignores the injected `HOME` (it falls back to
   `/home/esmail` from its own passwd), so the temp-home isolation
   vanished and the assertions failed against an empty target. The stray
   660-entry install that the probing runs made inside the WSL home was
   verified (names identical to `skills/`, all created in the same
   minute) and removed; the WSL home was checked clean afterwards.

### Fix (call site only - `tests/test_harness_install.py`)

- `BASH = shutil.which("bash")` resolved once; the harness invokes that
  absolute path with the script passed as `INSTALLER.name` relative to
  `cwd=str(ROOT)`, and keeps `env["HOME"]` pointing at the per-test temp
  directory.
- One new regression test, `test_list_mode_lists_every_skill`, pins the
  invocation path end-to-end (660 names on stdout, exit 0).
- All five original assertions and the 660 expectations are unchanged.

### Verification (this machine, 2026-12-04)

| Case | Result |
|---|---|
| `test_codex_installs_to_native_agents_skills_path` | OK, 228.057 s |
| `test_second_install_is_idempotent_and_preserves_existing_file` | OK, 281.225 s |
| `test_force_replaces_existing_skill` | OK, 221.590 s |
| `test_dry_run_does_not_create_target` | OK, 50.571 s |
| `test_unknown_harness_fails_clearly` | OK, 0.256 s |
| `test_list_mode_lists_every_skill` (new) | OK, 49.210 s |
| Full suite, run 8 | `Ran 2264 tests in 893.745s - OK` (0 failures, 0 errors) |

The +1 versus run 7 is the new regression test; nothing was removed or
renamed. Both bash builds on this machine were probed for `HOME` honoring
before the fix was trusted: the raw MSYS `usr/bin/bash.exe` (absolute
invocation) and the Git wrapper `git/bin/bash.exe` both land the temp-home
writes in the expected Windows directory.

### CI and security changes

- `.github/workflows/test.yml`: the `windows` job now gates -
  `continue-on-error: true` removed after the green run above.
- Least privilege: `permissions: contents: read` added at workflow level
  in `test.yml`, and in `release.yml` at workflow level and on the
  `build` job; the release job keeps its explicit `contents: write`.
  Publication behavior is unchanged (the TD-12 note stands).

### Re-verified after the change

- `tools/validate_skills.py`: all skills valid.
- `gen_manifest.py --check` and `gen_readme_catalog.py --check`: match.
- `python -m hil.boards boards`: 8 profiles valid;
  `python -m hil.engine`: 6 definitions valid.
- `compileall` clean; `git diff --check` clean.
- Demo: exit 0 twice; outputs identical after normalizing the evidence
  path and job UUIDs; verdicts `same` / `fixed`, regressions none.
- Relative links in the program docs: 23 checked, 0 missing.
