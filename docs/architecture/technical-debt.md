# Technical Debt Register — ESP32 Agent Skills 1.8.0

Baseline: commit `630bba4`, 2026-12-04. Each item lists evidence, impact on
the HIL 2.0 program and the phase where it is addressed. Severity is
relative to the HIL 2.0 mission, not to the repository's current scope.

| ID | Severity | Item | Evidence | HIL impact | Fix in |
|---|---|---|---|---|---|
| TD-01 | Low | Stale statistics in prose | README says 644 skills (disk: 659); `harnesses/README.md` says 101; `docs/index.html` says 201 skills / 10 checkers / 1074 tests | Misleads planning; README rewrite happens anyway in Phase 8 | P8 |
| TD-02 | Medium | Corpus count is hard-coded in several places | `tests/test_skills_corpus.py` asserts exactly 659; `test_packaging.py` and `test_harness_install.py` assert 659 installer expectations; README table is generated from the tree | Adding the HIL skill (`skills/esp32-hardware-in-the-loop/`) breaks 3+ test areas unless updated atomically | P8 (skill add), optionally P1 (centralize constant) |
| TD-03 | Low | CLI version string is hard-coded | `esp32_skills_cli.py --version` prints `esp32-skills 1.0`; `VERSION` = 1.8.0 | Version-based capability gating would be wrong | P2 (registry work) |
| TD-04 | Medium | `--json` exit codes are inconsistent | Linters exit 1 on errors in `--json`; calculators exit 0 with error findings (airtime only exits 1 when it computes a duty violation) | A HIL runner cannot treat exit codes as pass/fail for all tools | P5 (orchestrator integration), optionally P2 |
| TD-05 | Medium | Build pipeline is not drift-checked or reproducible | `build.py` `MODULES` duplicates `esp32_skills_cli.TOOLS`; zip entry mtimes inherited from checkout; PyInstaller unpinned in `release.yml`; no checksums on release assets | Evidence records need reproducible tool versions/hashes | P2 (single registry), P6 (evidence), P8 (release hardening) |
| TD-06 | Medium | Test suite is not Windows-portable | 5 failures in `test_harness_install` under Git Bash: Windows path passed to `bash` (`C:Usersesmail...`, rc 127). `release.yml` runs the suite on windows-latest; whether it fails there is unverified | New controller adapters and subprocess-based tests will hit the same class of bug | P2-P3 (path normalization helper + CI on Windows), never weaken tests |
| TD-07 | Medium | No installable package | No `pyproject.toml`/`setup.py`/requirements; tools run from a checkout only | HIL controller/API code must be importable by external test runners; a package (or documented sys.path contract) is needed | P2 |
| TD-08 | Medium | Corpus duplication and overlap | brownout ×6, ADC ×7-8, deep-sleep ×6; ~9 near-duplicate name pairs; 443 skills share a near-identical skeleton | Routing ambiguity when the orchestrator selects skills; the HIL skill must route to the right one | P8 (routing rules), documented P1 |
| TD-09 | Medium | Claim/verification metadata is prose only | Evidence grades A-D in `evidence-policy.md`; no machine-readable field in SKILL.md or data files | The evidence engine needs structured records; cannot derive them from prose | P1 (schema), P7 (evidence engine) |
| TD-10 | Medium | No cross-linking in the corpus | 0 `related_skills`; 0 references to `data/esp32-pins.json`; 11 skills mention a `tools/` checker; 411 carry boilerplate "Repository integration" with no links | The "integration with existing skills" requirement has no existing routing mechanism to extend | P1 (routing design), P8 |
| TD-11 | Low | `install.sh --force` deletes `reference/` | Replaces the whole skill dir, losing local edits in `reference/` | Bench operators editing references locally would lose data | P8 (installer note or backup) |
| TD-12 | Medium | Release auto-publishes on tag | `release.yml` uses `softprops/action-gh-release` on `v*`; unpinned PyInstaller; no checksums | Contradicts "do not automatically publish releases" for this program; artifact provenance weak | P8 |
| TD-13 | Low | 410 skills carry HIL boilerplate with no procedure | Identical sentence about host/target/HIL tests | The new HIL skill must be the single, precise answer; stale sentences should point to it | P8 |
| TD-14 | Low-Medium | Pin database is SoC-level only | No per-pin records, no ADC channel numbers, no touch fields; `pincheck` ignores `sources`, `adc1`, `dedicated_flash_pins`, `usb_hs` | Board profiles will reference this file; unused fields should either be consumed or documented as reference-only | P3 (board profiles) |
| TD-15 | Low | CI never compiles Python | No `compileall`/`py_compile` step; `python-version` matrix exercises the suite only | Cheap guard that new HIL modules import cleanly everywhere | P2 |
| TD-16 | Low | Readme is one 148 KB file | 659-row generated table inline | Not blocking; P8 rewrites the introduction, generator keeps the table | P8 |

## Status after the HIL 2.0 program (2026-12-04)

Statuses below are backed by the working tree and the run records in
`docs/implementation/validation-report.md`. Nothing is marked resolved
without that evidence; the table above stays as audited at baseline.

| ID | Status | Evidence |
|---|---|---|
| TD-01 | Resolved (Phase 8) | `README.md`, `harnesses/README.md` and `docs/index.html` state 660 skills / 15 checkers; the site now reads 2264 tests (2263 at Phase 8 plus the TD-06 regression test). Live numbers match the tree. |
| TD-02 | Mitigated, still open | Counts moved to 660 atomically (`tests/test_skills_corpus.py`, `test_harness_install.py`, `test_november_security_advisories.py`, generated manifests); the constants are still literal, no centralization. |
| TD-03 | Open | `esp32_skills_cli.py --version` still prints `esp32-skills 1.0`; version gating was not built. |
| TD-04 | Open by design | Phase 5 deviation: project inspection/checkers stay agent-side; the HIL job contract is device-facing, so tool exit codes never gate a job verdict. |
| TD-05 | Partially resolved | `MODULES` is derived from `esp32_skills_cli.TOOLS` (Phase 1, `tests/test_registry.py`); evidence records carry the firmware `sha256` and tool version (Phase 6). Zip mtimes, PyInstaller pinning and release checksums remain open. |
| TD-06 | Resolved (post-audit remediation, 2026-12-04) | Two Windows pitfalls, both fixed at the test call site: the script is passed relative to `cwd=ROOT` (an absolute Windows path lost its backslashes and exited 127), and bash is invoked through its absolute `shutil.which()` path (a bare `bash` was resolved by CreateProcess via System32 to the WSL stub, which ignores the `HOME` override). All 6 `test_harness_install` cases pass on Windows; full suite green (`validation-report.md`, run 8: 2264 tests, 0 failures); the Windows CI job is gating (no `continue-on-error`). `install.sh` was not modified. |
| TD-07 | Open | No packaging; the run-from-checkout import contract is documented in `docs/guides/getting-started-with-hil.md`. |
| TD-08 | Open by decision | Near-duplicate skills kept as routing targets (see "Debt deliberately not paid"); the HIL skill routes precisely. |
| TD-09 | Resolved for HIL evidence, open for the corpus | `schemas/evidence-record.schema.json` + `hil/evidence.py` emit structured levels; SKILL.md corpus metadata is still prose. |
| TD-10 | Partially resolved | HIL routing added (`rules/common/agent-workflow.md`, `rules/embedded/hardware-safety.md` -> HIL skill); corpus-wide `related_skills` still absent. |
| TD-11 | Open by decision | The installer was left untouched by the remediation (fix was test-side only); `--force` still replaces the whole skill directory. |
| TD-12 | Open by decision | `release.yml` publication behavior unchanged (note added); tag/release now governed by the three-stage authorization rule. |
| TD-13 | Partially resolved | The HIL skill is the single precise answer; the ~410 boilerplate sentences were not rewritten. |
| TD-14 | Partially resolved | Board profiles consume the SoC-level reserved/strapping facts; `pincheck` still ignores `sources`, `adc1`, `dedicated_flash_pins`, `usb_hs`. |
| TD-15 | Resolved (Phase 8) | `compileall` step in `test.yml` compiles `hil tools tests build.py`. |
| TD-16 | Open by design | The introduction was rewritten; the generated 660-row table still lives inline in `README.md`. |

## Debt deliberately not paid

- The near-duplicate skills themselves are not merged in this program. Each
  is a routing target; merging is a corpus decision outside the HIL scope and
  would break names users may already have installed.
- The prose-quality test sets (400/100-skill skeleton requirements) are not
  relaxed. New skills must meet the strictest applicable rules.

## Rules for new debt

- No new third-party runtime dependency unless unavoidable; prefer the
  standard library (mission Part 13).
- No new hard-coded corpus counts. If a count must exist, derive it from the
  directory listing.
- Every new piece of evidence must record the tool version and firmware
  hash it was produced with (see TD-05).
