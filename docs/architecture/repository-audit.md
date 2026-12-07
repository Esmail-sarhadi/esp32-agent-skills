# Repository Audit — ESP32 Agent Skills

- Audit date: 2026-12-04
- Commit: `630bba4` (2026-11-30, `main`), `VERSION` = 1.8.0
- Method: full clone, static inspection of every subsystem, execution of the
  repository's own validators and test suite.
- Environment: Windows 10, Python 3.10.1, Git Bash. The test suite was also
  read against `.github/workflows/test.yml` (ubuntu-latest, Python
  3.10/3.12/3.13); CI results in this document are from configuration review,
  not from an executed workflow run.
- Evidence level: static and host execution only. Nothing in this audit was
  verified on ESP32 hardware.

## 1. Repository facts

| Fact | Value | Source |
|---|---|---|
| Tracked files | 1442 | clone output |
| Commits | 630 | `git log --oneline \| wc -l` |
| First commit | 2026-10-31 | `git log --reverse` |
| Release tags | `v1.0.0` only | `git tag` |
| Remote feature branches | 15 | `git branch -a` |
| Skill directories | 659 | `ls skills/ \| wc -l` |
| Tool scripts | 20 (15 checkers + 5 support) | `ls tools/` |
| Test files | 19, 2058 cases | `unittest discover` |
| CI workflows | 2 (`test.yml`, `release.yml`) | `.github/workflows/` |
| README size | 148,518 bytes, one 659-row catalog table | file size, catalog markers |
| License | MIT, © 2026 Esmail Sarhadi | `LICENSE` |
| Python dependencies | none at runtime (stdlib only) | import scan of all 20 tools |
| Repo size | 4.5 MB `.git`, 7.7 MB `skills/`, 348 KB `tools/` | `du -sh` |

## 2. Subsystem inventory

### 2.1 Skills corpus (`skills/`)

- 659 directories. Every directory contains exactly `SKILL.md` and
  `LICENSE.txt` (9 license size variants, no shared copy).
- 6 skills carry a `reference/` subdirectory (singular, never `references/`):
  `esp32-addressable-leds`, `esp32-ble-gatt`, `esp32-debugging`,
  `esp32-field-gotchas`, `esp32-partitions-and-ota`, `esp32-pin-safety`.
  `test_skills_corpus` whitelists only `SKILL.md`, `LICENSE.txt`, `reference`.
- No category field and no grouped manifest. `agent.yaml` holds a flat list of
  659 names; the README holds one flat generated table.
- The only taxonomy is prose: `docs/advanced-skill-expansion.md` describes
  20 domains × 20 skills. Name-based family counts (approximate, overlapping):
  wifi/cloud ≈65, industrial buses ≈64, BLE/RF/LoRa ≈60,
  OTA/partition/storage ≈59, power/sleep/brownout ≈55, debug/RTOS/memory ≈55,
  ADC/analog ≈45, display/audio/USB ≈40, build/manufacturing ≈28,
  security/crypto ≈27, board/pin/SoC ≈25, actuation ≈20, unclassified ≈116.
- Measured shape: 41–119 lines (median 106), 1912–11730 characters
  (median 8132).
- 462 skills carry `version:` (458 × `1.0.0`, 4 × `1.1.0`). Zero skills use
  the optional `metadata:` or `tools:` frontmatter fields.
- Cross-linking: no `related_skills` field exists anywhere; 0 skills reference
  `data/esp32-pins.json`; 11 skills name a checker from `tools/`; 411 skills
  end with an identical "Repository integration" boilerplate paragraph.

### 2.2 Checkers and tools (`tools/`)

20 scripts, all stdlib-only, all with `main(argv=None) -> int` and
`sys.exit(main())`, one argparse parser each (no subparsers except the
dispatcher), `--json` flags, severities `error/warn/info(/ok)`.
Exit convention: 0 pass, 1 findings or parse failure, 2 usage.

The 15 checkers exposed through `esp32_skills_cli.py`: `pincheck`,
`partition`, `power`, `panic`, `airtime`, `modbus-map`, `modbus-frame`,
`mqtt-topic`, `flash-layout`, `i2c`, `i2c-pullup`, `rs485-bias`, `wdt`,
`rtc-clock`, `antenna`.

Support scripts: `validate_skills.py` (skill contract), `gen_manifest.py`
(agent.yaml + `.claude-plugin/*.json`), `gen_readme_catalog.py` (README
catalog), `render_pin_table.py` (pin table reference), `esp32_skills_cli.py`
(dispatcher).

Known inconsistencies:

- `esp32_skills_cli.py --version` prints `esp32-skills 1.0`; `VERSION` says
  1.8.0.
- In `--json` mode the five linters (pincheck, partition_check, flash_layout,
  i2c_address_check, mqtt_topic_check) exit 1 on error findings; the
  calculators (airtime, i2c_pullup, rs485_bias, rtc_slow_clock, wdt_budget,
  antenna_keepout, modbus_frame) return 0 even with error findings. Machine
  consumers cannot rely on one rule.
- `build.py` carries a hand-maintained `MODULES` list that duplicates the
  `TOOLS` map in `esp32_skills_cli.py`; nothing checks the two for drift.
- `build.py` output is not bit-reproducible: `copy2` preserves checkout
  mtimes into zip entries, and PyInstaller is unpinned in `release.yml`.

### 2.3 Data (`data/`)

`esp32-pins.json` (schema `version: 2`), 7 SoCs: `esp32`, `esp32s2`,
`esp32s3`, `esp32c3`, `esp32c6`, `esp32h2`, `esp32p4`.

Each SoC entry is an aggregate constraint set, not per-pin records:
`valid_range`, `reserved_flash`, `input_only`, `uart0`,
`adc2_blocked_by_wifi`, `strapping` (pin → reason), `not_on_wroom`, `usb`,
`notes`, `sources{datasheet,url,idf_gpio}`; optional `jtag`, `adc1`,
`psram_reserved`, `missing_ranges`, `non_contiguous`,
`dedicated_flash_pins`, `usb_hs`.

Provenance is per SoC (datasheet revision + URL), not per pin. There are no
touch fields and no ADC channel numbers. `pincheck.py` consumes all constraint
sets but ignores `sources`, `adc1`, `dedicated_flash_pins`, `usb_hs`.

This database is SoC-level. It contains no board-level facts: no modules, no
board revisions, no wiring, no electrical ratings.

### 2.4 Schemas and validation contracts

`schema/skill.schema.json` (JSON Schema draft 2020-12, `additionalProperties:
false`): required `name` (equals directory, pattern
`^(?:esp32-)?[a-z0-9]+(-[a-z0-9]+)*$`), `description` (min 40 chars, must
start with `Use when `), `license` (enum `MIT`); optional `version`, `tools`,
`metadata`.

`tools/validate_skills.py` (0.37 s for 659 skills, line-based parse, no YAML
or jsonschema dependency) enforces: frontmatter present, name == directory,
name pattern, description prefix and length, unknown keys rejected, body
>= 1200 chars, no `TODO`/`FIXME`.

`tests/test_skills_corpus.py` is stricter than the schema: per skill >= 3 `##`
headings, body > 1500 chars, at least one table/list/code block, forbidden
words (`todo|fixme|lorem|xxx`), `LICENSE.txt` present; corpus-wide *exactly
659 skills*, unique names, unique descriptions (80–400 chars), no stray
files, LF line endings, 40 <= lines <= 120, every name listed in the README.

Additional per-set quality gates: the November issue wave requires 40–120
lines; security advisories 40–140; the 400-skill set requires fixed sections
plus >= 3000 chars; the 100-skill set requires fixed sections, a validation
matrix and four literal safety phrases.

### 2.5 Tests (`tests/`)

19 files, 2058 cases, all stdlib `unittest` (pytest is not required). No
`conftest.py`, `pytest.ini`, `pyproject.toml`, `setup.py`, or requirements
file exists anywhere. No test uses the network. `test_toolkit` skips 4 cases
until `dist/` is built; `test_harness_install` and parts of `test_packaging`
require `bash`.

Coverage map: `test_pincheck` (22), `test_partition_check` (8),
`test_power_budget` (6), `test_panic_decode` (7), `test_airtime` (37),
`test_industrial` (61, modbus), `test_hardware_checkers` (40,
RTC/WDT/I²C/RS-485/antenna), `test_toolkit` (63, mqtt/flash_layout/i2c
address/dispatcher/zipapp), `test_tools_extended` (131, direct-import units),
`test_packaging` (21, manifests/schema/installer), `test_readme_catalog` (8),
`test_reference` (2, pin table regeneration), `test_harness_install` (5),
`test_skills_corpus` (71 + 659 generated), plus the prose-quality files
(`test_advanced_skill_quality` 443, `test_expanded_skill_quality` 400,
`test_november_*` 73).

### 2.6 CI (`.github/workflows/`)

`test.yml` — push to `main` and all PRs. One `test` job on ubuntu-latest,
Python 3.10/3.12/3.13: `validate_skills.py`, `gen_manifest.py --check`,
`gen_readme_catalog.py --check`, full `unittest discover`, then 24 tool
invocations (positive and expected-failure smoke checks). One `compile` job
(ubuntu, Python 3.12, PlatformIO cached) compiles `examples/compiled`.

`release.yml` — tag `v*` or manual. Matrix ubuntu-latest + windows-latest,
Python 3.12, `pip install --upgrade pyinstaller` (unpinned), `python
build.py`, full `unittest discover`, artifact smoke tests, upload of
`esp32-skills-{linux,windows}-x64` and the `.pyz`. On tags, `release` job
attaches all three files to the GitHub release automatically
(`softprops/action-gh-release`), no checksums or signing.

No workflow runs on macOS. `install.ps1` is not exercised by CI.

### 2.7 Installation and harness integration

`install.sh` (113 lines) and `install.ps1` (89 lines) copy
`skills/<id>/SKILL.md`, `LICENSE.txt` and `reference/` into harness skill
directories:

| Harness | Destination | Entry point |
|---|---|---|
| Claude Code | `~/.claude/skills` | native plugin via `.claude-plugin/plugin.json` + `marketplace.json` |
| OpenAI Codex | `~/.agents/skills` | AGENTS.md |
| OpenCode | `~/.config/opencode/skills` | `.opencode/README.md` |
| Cursor | — | `.cursor/rules/esp32-domain.mdc` (single always-apply rule) |
| Gemini CLI | — | root `GEMINI.md` |
| Generic | `--target DIR` | — |

Options: `--harness claude|codex|opencode|all`, `--target`, `--list`,
`--dry-run`, `--force`. Existing skill directories are skipped unless
`--force`; with `--force`, `reference/` is deleted and replaced. The installer
ships skills only — not `tools/`, `agents/`, `rules/`, `workflows/`.

### 2.8 Agent and behavior definitions

- `agent.yaml` (713 lines, `spec_version 0.1.0`): an index, not behavior —
  659 skills, 15 checkers, 6 agents, 4 workflows, 6 install mappings.
- `agents/` (6 role briefs, 1.1–1.5 KB each): esp32-architect,
  firmware-implementer, hardware-reviewer, validation-engineer,
  field-failure-investigator, embedded-security-reviewer.
- `rules/` (2): `common/agent-workflow.md`, `embedded/hardware-safety.md`.
- `contexts/` (1): `embedded-engineering.md` (evidence hierarchy).
- `workflows/` (4): `board-bringup`, `field-failure-triage`, `ota-release`,
  `peripheral-integration`.

### 2.9 Documentation (`docs/`)

- `hardware.md` — the only physical record: ESP32-D0WD-V3, 4 MB flash,
  Arduino / ESP-IDF 5.5.5, serial capture recipe (pyserial, DTR/RTS reset,
  COM6), free heap 331072.
- `knowledge-base/` — index, `evidence-policy.md` (grades A–D with allowed
  wording), `expansion-roadmap.md`, `field-failure-casebook.md`,
  `research-execution-matrix.md` (states: one documented physical-board
  bring-up, no broad HIL suite claimed), `components/` (cc1101, hx711,
  max31865, w5500), `protocols/` (4–20 mA, LoRa, Modbus TCP, RS-485),
  `templates/` (2).
- `research/` — field-issue patterns, Stack Overflow pool (96 questions).
- `advanced-skill-expansion.md`, `engineering-expansion.md`, `index.html`.

Claim conventions are prose, not machine-readable: evidence grades A–D
(`evidence-policy.md`), three claim classes (`AGENTS.md`: verified on
hardware / datasheet or driver source / field report), and per-skill
"Evidence quality" classifiers. Allowed wording matters: 0 skills contain
"verified on hardware" or "measured on hardware"; 522 skills say "does not
prove"; 43 say "A passing host test is not hardware qualification"; 56 warn
against claiming hardware validation.

### 2.10 Examples (`examples/`)

`board-facts/` (runnable PlatformIO sketch reporting chip facts),
`compiled/` (compile-only sketch, exercised by CI), and 6 fixtures
(pinmap, good/broken partition CSVs, good/broken Modbus CSVs, panic log).
No firmware binaries are committed (`.gitignore` excludes `.pio`, `dist/`,
`build/`, `*.spec`).

## 3. Baseline results (executed 2026-12-04, Windows, Python 3.10.1)

| Command | Result |
|---|---|
| `python tools/validate_skills.py` | `all skills valid` |
| `python tools/gen_manifest.py --check` | `manifests match the tree` |
| `python tools/gen_readme_catalog.py --check` | catalog matches the tree |
| `python -m unittest discover -s tests` | Ran 2058 tests, 102.7 s; **5 failures, 4 skipped** |

The 5 failures are all in `test_harness_install.HarnessInstallerTests`.
Cause: the test passes `str(INSTALLER)` (a Windows path) to `bash` via
`subprocess.run`; Git Bash strips the backslashes, so bash cannot find
`C:Usersesmail...install.sh` (returncode 127). This is a test portability
bug, not a product bug. The same tests are expected to pass on the
ubuntu-latest CI job. Whether the windows-latest job in `release.yml` hits the
same failure was not verified (no workflow run executed in this audit).

The 4 skips are `dist/`-dependent zipapp cases in `test_toolkit` (build.py
was not run).

## 4. Findings

### 4.1 Stale statistics

| Location | Claim | Actual |
|---|---|---|
| `README.md` prose | 644 skills | 659 |
| `harnesses/README.md` | 101 skills | 659 |
| `docs/index.html` | 201 skills, 10 checkers, 1074 tests | 659 / 15 / 2058 |

The corpus count itself is pinned by tests (`exactly 659`), so the stale
numbers are copy, not drift the CI can see.

### 4.2 Duplicate and overlapping skills

Clear clusters: brownout ×6, ADC ×7–8, deep-sleep ×6. Near-duplicate names
include `esp32-thermocouple-cold-junction` / `-budget`,
`esp32-ota-migration-compatibility` / `esp32-ota-partition-compatibility`,
`esp32-anti-rollback-policy` / `-version-policy`,
`esp32-flash-cache-disabled-isr-audit` / `-path`, `esp32-lorawan-device-lifecycle`
/ `-join-lifecycle`, `esp32-build-provenance-attestation` /
`esp32-firmware-provenance-attestation`, `esp32-wifi-enterprise-eap` /
`-review`, `esp32-fault-injection-hil|network|power|matrix`. Separately, 400 +
43 skills share a near-identical 60-line skeleton.

### 4.3 HIL-adjacent content today

- 410 skills carry the same sentence: "Use host-side deterministic tests for
  pure logic, target-side tests for MCU/peripheral behavior, and system/HIL
  tests for board-level interactions." It is boilerplate, with no procedure.
- One real HIL skill: `esp32-fault-injection-hil` (44 lines: fixture design,
  fault catalogue, CI table, evidence record).
- `esp32-hardware-bringup` (59 lines): scope not a multimeter, strapping
  levels, serial at 115200, boot-loop table.
- `docs/hardware.md`: the only reproducible serial-capture recipe.

### 4.4 Tooling inconsistencies

CLI version string, `--json` exit-code split, `MODULES`/`TOOLS` duplication,
non-reproducible build, unpinned PyInstaller, no checksums on release
artifacts, no `compileall`/`py_compile` step in CI.

### 4.5 Windows portability

Five test cases fail under Git Bash on Windows (section 3). `install.ps1` is
shipped but never executed by CI.

## 5. Gap analysis against the HIL 2.0 target architecture

Mission layers: A agent interface, B orchestration, C hardware abstraction
API, D controller adapters, E evidence.

| Capability | Today | Gap |
|---|---|---|
| Agent interface | 6 harness integrations, 664-line corpus, agent.yaml index | no bounded workflow runner, no job model, no approval gates |
| Orchestration | none | job states, retries, timeouts, scheduling, regression comparison |
| Hardware API | none | versioned API, auth, audit log, local-only default |
| Controller adapters | none | MockController, Raspberry Pi adapter, ESP32 firmware protocol |
| Evidence | prose policy (A–D), one hardware log | machine-readable evidence records, firmware hashes, expected vs actual |
| Board profiles | SoC-level constraint DB only | board-level schema, pin mapping, provenance, UNKNOWN policy |
| Test definitions | none (checkers are point checks) | declarative YAML/JSON tests, expected ranges, tolerances |
| Measurements | none (no serial capture tool; `panic_decode` parses files) | measurement model, reference sensors, validity status |
| Safety | rules/hardware-safety.md (prose) | enforceable defaults (power-off, estop), resource locks, policy engine |
| Serial intelligence | `panic_decode` (file/stdin) | live capture, structured parsing, failure classification |
| Simulator | none | deterministic mock hardware, reproducible demo |
| Packaging | zipapp + PyInstaller, stdlib-only scripts | unchanged; new components should keep stdlib-first |

## 6. Compatibility constraints (must not break)

1. The skill contract: frontmatter fields and validation rules in
   `validate_skills.py` and `test_skills_corpus.py`, including the 40–120
   line limit for the base corpus and the exact-659 corpus assertions.
   **Adding `skills/esp32-hardware-in-the-loop/SKILL.md` requires updating
   the count assertions, README catalog, agent.yaml and installer
   expectations in one change.**
2. The generated-artifact flow: `gen_manifest.py --check` and
   `gen_readme_catalog.py --check` must stay green; generated files are
   never edited by hand.
3. The installation UX: `install.sh` / `install.ps1` flags, destinations and
   idempotent behavior.
4. Stdlib-only tools. No third-party runtime dependencies in `tools/`.
5. Exit-code and `--json` conventions where tooling already depends on them.
6. MIT license, existing authorship and attribution.

## 7. Risks

- **Corpus contracts are load-bearing.** Several tests hard-code 659. Any
  change that adds or removes a skill must update tests, manifests and
  installer expectations atomically, or CI fails.
- **Claim inflation.** The repository's credibility rests on its claim
  discipline (no "verified on hardware" claims, explicit UNKNOWN). New HIL
  documentation must preserve that discipline: simulation results must be
  labeled simulated.
- **Tool duplication.** `build.py` already duplicates the checker registry;
  HIL 2.0 must add a single source of truth (e.g. a registry the CLI,
  manifest generator and HIL orchestrator all read) instead of a third copy.
- **Windows drift.** The only failing baseline tests are Windows path bugs;
  new subprocess-based components should normalize paths before handing them
  to bash.
- **Scope.** The repository is one month old with 630 commits and 15 feature
  branches; the audit reflects `main` at `630bba4` only.

## 8. Integration opportunities (for later phases)

- The 15 checkers become the static-analysis stage of the HIL job pipeline;
  a registry can serve the CLI, manifests and orchestrator.
- `data/esp32-pins.json` becomes the SoC level of the board-profile system;
  board profiles reference it instead of duplicating pin constraints.
- The evidence-grade conventions (A–D, claim classes) become the schema for
  machine-readable evidence records.
- `esp32-fault-injection-hil` and `esp32-hardware-bringup` become the routing
  anchors for the new HIL skill.
- `docs/hardware.md`'s serial recipe becomes the reference implementation of
  the serial observation adapter.
