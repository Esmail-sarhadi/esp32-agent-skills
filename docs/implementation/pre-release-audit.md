# Pre-Release Audit — ESP32 Agent Skills 2.0

Date: 2026-12-04. Scope: the complete uncommitted working tree of
`esp32-agent-skills` (baseline commit `630bba4`, VERSION 1.8.0) after
Phases 0-8 of the HIL 2.0 program. This audit was read-only: no tracked
file was modified, no test expectation was changed, nothing was
committed, pushed, tagged or released. The only file created is this
report.

Method: every claim below cites a command run and its observed output on
this machine (Windows 10, Git Bash, Python 3.10.1). Where a result could
not be observed here (Linux CI legs), the report says so and reasons from
the mechanism instead of asserting.

Update (2026-12-04, after the owner-approved remediation): section 8
records the TD-06 fix, the green Windows run, the CI and permissions
changes and the debt-register annotation. Sections 1-7 are kept as the
audit-time snapshot; resolved findings in section 7 point to section 8.

## 1. Git integrity

| Check | Command | Observed |
|---|---|---|
| Status | `git status --porcelain` | 17 tracked files modified, all new files untracked; no deletions |
| Whitespace | `git diff --check` | clean |
| Deletions | `git diff --diff-filter=D --stat` | none |
| Diff size | `git diff --stat` | 17 files, 127 insertions(+), 41 deletions(-) |
| Untracked | `git ls-files --others --exclude-standard` | 77 files, all program deliverables |

The 17 modified files: manifests (`.claude-plugin/*`, `agent.yaml`),
workflows (`test.yml`, `release.yml`), `.gitignore`, `AGENTS.md`,
`README.md`, `docs/index.html`, `harnesses/README.md`, two rules files,
and four test files (counts plus one registry-parity rewrite). The 77
untracked files: `hil/` (19 modules), `boards/` (8 profiles), `schemas/`
(4), `tests/definitions/` (6), 11 `tests/test_hil_*.py` plus
`test_registry.py`, `skills/esp32-hardware-in-the-loop/` (2),
`examples/esp32s3-sensor-monitoring/` (4), and 22 docs (including this
report).

No stray artifacts: no `evidence/` output, no `dist/` change, no logs,
no `__pycache__` (gitignored), no temp files. Public interfaces are
untouched: `tools/*.py`, `install.sh`, `install.ps1`, `VERSION`, and the
existing 659 skill directories are unmodified; `build.py` changed only
internally (`MODULES` is derived from `esp32_skills_cli.TOOLS`, with the
parity test in `tests/test_hardware_checkers.py` rewritten to assert
module membership instead of literal text).

## 2. Test integrity — the five Windows failures

All five failures are the same defect, proven by traceback and
reproduction. Full run 7: `Ran 2263 tests in 242.680s - FAILED
(failures=5)`.

| # | Test | Failing assertion | Observed |
|---|---|---|---|
| 1 | `test_codex_installs_to_native_agents_skills_path` | line 32, `returncode == 0` | 127 != 0 |
| 2 | `test_second_install_is_idempotent_and_preserves_existing_file` | line 42, `first.returncode == 0` | 127 != 0 |
| 3 | `test_force_replaces_existing_skill` | line 57, `returncode == 0` | 127 != 0 |
| 4 | `test_dry_run_does_not_create_target` | line 64, `returncode == 0` | 127 != 0 |
| 5 | `test_unknown_harness_fails_clearly` | line 71, `returncode == 2` | 127 != 2 |

Common stderr, e.g. test 1:

```text
/bin/bash: C:UsersesmailDocumentsQoder2026-12-0400bdd2feesp32-agent-skillsinstall.sh: No such file or directory
```

Root cause: `run_installer` (tests/test_harness_install.py:20) calls
`subprocess.run(["bash", str(INSTALLER), ...])`. On Windows, `INSTALLER`
is `C:\...\install.sh`; bash receives the argument with the backslashes
consumed and cannot find the script. Exit 127 is "command not found",
raised before the installer executes.

Evidence that this is environment-specific and not a product regression:

- Reproduced in isolation on this machine:
  `python -m unittest tests.test_harness_install.HarnessInstallerTests.test_unknown_harness_fails_clearly -v`
  → `Ran 1 test in 14.389s ... FAILED (failures=1)`, 127 != 2.
- The installer itself is correct when invoked path-safely:
  `bash install.sh --harness unknown` → exit 2, "unsupported harness";
  `bash install.sh --harness opencode --dry-run` → exit 0, "660 skill(s)
  would be installed".
- The failure names are identical in every run since the Phase 0
  baseline (2058-test run onward), the test file's only change all
  program was the 659→660 constant, and `install.sh` is untouched.
- On POSIX the argument is `/.../install.sh` — no backslashes, no
  mangling; the CI ubuntu legs run the same tests. Not observed here: no
  workflow run was executed in this audit.

Genuine regression: **no**. Recommendation (not applied, needs approval):
invoke as `["bash", INSTALLER.name, *args]` with `cwd=str(ROOT)`, or pass
`os.fspath(INSTALLER).replace(os.sep, "/")`. No assertion changes needed;
the same five cases then exercise the installer on both platforms.

CI inclusion of HIL tests: `test.yml` runs `python -m unittest discover
-s tests -v` on Python 3.10/3.12/3.13, so all 11 `test_hil_*.py` modules
and `test_registry.py` run in normal CI, plus dedicated steps for
`compileall`, `hil.boards`, `hil.engine` and the example demo.

`continue-on-error` implications (windows job in `test.yml`): the job is
informational. Its failure does not fail the workflow run, so a Windows
regression — including the five known ones and any future one — cannot
gate a merge. It remains visible as a failed job in the run view. This
is acceptable only while TD-06 is open and must be removed with the fix.

**High-priority interplay:** `release.yml` runs the same suite on
`windows-latest` inside the `build` job **without** any bypass, and the
`release` job `needs: build`. If the five failures reproduce on GitHub's
Windows runner (same Python + Git Bash mechanism; either MSYS bash strips
the path or a System32 `bash.exe` fails differently — both non-zero), the
`build` job fails and **a `v*` tag will not publish artifacts**. This is
predicted from the mechanism, not observed (no workflow run executed).
Consequence: TD-06 must be fixed before the first 2.0 tag, not after.

## 3. HIL honesty audit

| Probe | Result |
|---|---|
| `"verified"` / `validation = "verified"` anywhere | 0 matches |
| Adapter validation strings | `remote.py:76`, `raspberry_pi.py:19`, `esp32_controller.py:18` all `validation = "unverified"` |
| Mock identity | `ControllerInfo(kind="mock", simulated=True)` (mock.py:49) |
| Record levels emitted | only `"simulated" if simulated else "bench"` (evidence.py:136, 259) |
| Committed evidence records / JSONL logs | none (`git ls-files` matches only pre-existing skill dirs and `docs/knowledge-base/evidence-policy.md`) |
| Example evidence honesty | `tests/test_hil_example.py` asserts every record is `simulated` with `flash: not_run`, `hardware: not_performed`; `tests/test_hil_evidence.py:122` pins the same for the writer |
| "hardware: performed" in docs | 3 occurrences, all stated as the **condition** a bench claim must meet (guides/test-bench-setup.md:64, physical-hardware-validation.md:32), never as a claim |

No simulated execution is presented as physical validation anywhere.

## 4. Documentation consistency

- Counts: 660 skills consistent across README, AGENTS.md,
  current-capabilities, dependency-map, `agent.yaml`, plugin manifests,
  `install.sh --list` (660 lines) and the site (`docs/index.html`:
  660 skills / 15 checkers / 2263 tests). `harnesses/README.md` fixed.
- Validation numbers agree: validation-report and progress both record
  run 7 as 2263 tests / 5 known failures.
- Links: all 23 program docs (README, AGENTS.md, docs/architecture,
  docs/implementation, docs/guides, docs/examples) checked; 0 missing
  relative `.md` targets.
- Generated artifacts: `gen_manifest.py` and `gen_readme_catalog.py` are
  idempotent on this tree (SHA-256 of `agent.yaml`, both plugin
  manifests and `README.md` identical before/after a write-mode run);
  both `--check` modes pass.
- Frozen snapshots untouched by design: `repository-audit.md` keeps its
  baseline numbers. **Finding:** `technical-debt.md` is written as an
  audit-time register; TD-01/02/06/10/12/15 evidence rows now describe
  pre-fix states. Recommend annotating each TD with its resolution
  status in the release commit rather than rewriting the register.

## 5. Security review

| Area | Observation |
|---|---|
| Auth | Bearer token on every route, constant-time compare (`hmac.compare_digest`, server.py:177-179); empty token refused at `create_server` (server.py:360); 401 paths tested |
| Binding | localhost-only guard, `create_server` raises on any other host (server.py:362) |
| Transport | 1 MiB body cap (server.py:44, 189); non-JSON / non-object bodies are 400 `INVALID_REQUEST` |
| Audit log | records only `request_id`, `method`, `path`, `outcome`, `code`, `message` (server.py:137-172); headers and bodies are never logged; secret-named keys redacted (audit.py:10-23) — no token can reach the log |
| Hardware authorization | power default OFF, bounded duration 1..600000 ms enforced by policy and controller deadline; sticky estop (`mock.py:57,85-107`); GPIO restricted to profile-declared pins (`safety/policy.py`); estop end-to-end BLOCKED pinned by `test_hil_safety` |
| Arbitrary execution | zero `subprocess`/`os.system`/`eval`/`exec`/`shell=True` in `hil/`; engine vocabulary closed (pinned by `test_hil_safety`) |
| Dependencies | all `hil/` imports are stdlib or intra-package |
| Secrets in tree | scan for private-key markers, AWS keys, GitHub tokens across new dirs: none |
| CI permissions | `release.yml` release job scoped `contents: write` (line 81); `test.yml` and the release `build` job have no explicit `permissions:` block (default token). **Low finding:** add `permissions: contents: read` to both for least privilege |
| Release workflow changes | comment only (TD-12 note); behavior unchanged |

## 6. Reproducibility

- Generators: idempotent (hash-equal write-mode reruns, above).
- Demo: run twice with independent evidence directories; outputs
  identical after normalizing the two expected varying fields (job UUIDs
  and their evidence paths). Verdicts `same` / `fixed`,
  `regressions: none` both times.
- Tree stability: `git status --porcelain` entry set unchanged before and
  after the audit's generator and demo runs (42 entries).
- Suite: run 7 (2263 tests, 5 known failures) is the recorded state of
  this exact tree.

## 7. Findings and verdict

Critical: none. No uncommitted regression, no secret exposure, no
simulated result presented as hardware, no fabricated evidence.

High:
1. TD-06 blocks the release path: the `windows-latest` leg of
   `release.yml` runs the suite without bypass; the five failures are
   very likely to fail a `v*` tag's build job and skip artifact
   publication. Fix the test invocation (path-safe, assertions
   unchanged), run the suite green on Windows here and in CI, then drop
   the `continue-on-error` flag.
   **Resolved:** fixed at the test call site and verified green on
   Windows - run 8: `Ran 2264 tests in 893.745s - OK`; the
   `continue-on-error` flag is removed (section 8).

Medium:
2. `technical-debt.md` still presents resolved items (TD-01/02/10/15,
   partially TD-12) as open debt; annotate statuses in the release
   commit.
   **Resolved:** every TD item now carries an evidence-backed status row
   (section 8.5).
3. The Windows CI job's `continue-on-error` hides any Windows-only
   regression from gating until TD-06 is fixed; keep the job visible and
   time-box the exception.
   **Resolved:** the flag was removed once run 8 was green (section 8.4).

Low:
4. CI workflows lack explicit least-privilege `permissions` blocks.
   **Resolved:** `permissions: contents: read` added in `test.yml` and
   `release.yml` (section 8.4).
5. `test_hil_example.py` runs the demo with real `time.sleep`-free mock
   paths but takes ~2 s; fine, noted for CI time budgets.

## 8. Post-audit remediation (2026-12-04)

Owner-approved scope: TD-06 fix, Windows verification, conditional CI
tightening, debt annotation, least-privilege permissions, documentation.
Nothing was committed, pushed, tagged or released; no assertion was
relaxed, no test was removed and `install.sh` was not modified. Full run
records: `validation-report.md` (Post-audit remediation section).

### 8.1 Root cause of TD-06 - two layers

1. The harness passed `str(INSTALLER)` (an absolute Windows path) to
   bash; the MSYS runtime consumed the backslashes and bash exited 127
   before running the installer (the five run-7 failures).
2. After switching to a relative script name, a bare `"bash"` was found
   to be resolved by `CreateProcess` in `System32` before `PATH`, so the
   WSL stub shadowed Git Bash. The stub ignores an injected `HOME`
   (passwd fallback `/home/esmail`), which silently broke the temp-home
   isolation and failed the count assertions. The stray install the
   probing runs made inside the WSL home (660 entries, names identical
   to `skills/`, same-minute timestamps, nothing else in `~/.agents`)
   was verified and removed; the WSL home was confirmed clean.

### 8.2 Code change (`tests/test_harness_install.py`, call site only)

- `BASH = shutil.which("bash")`; invocation is
  `[BASH, INSTALLER.name, *args]` with `cwd=str(ROOT)` and the per-test
  `HOME` override. Both bash builds on this machine (raw MSYS
  `usr/bin/bash.exe` via absolute path, Git wrapper `git/bin/bash.exe`)
  were probed to honor the temp `HOME` before the fix was trusted.
- New regression test `test_list_mode_lists_every_skill` pins the
  invocation (660 names, exit 0). The five original tests and all their
  assertions are unchanged.

### 8.3 Windows results

| Case | Result |
|---|---|
| five original `test_harness_install` cases | all OK (228.1 s / 281.2 s / 221.6 s / 50.6 s / 0.3 s) |
| new `--list` regression case | OK (49.2 s) |
| full suite, run 8 | `Ran 2264 tests in 893.745s` - OK (0 failures, 0 errors) |

2264 = 2263 (run 7) + 1 new regression test; nothing was removed or
renamed.

### 8.4 CI and permissions

- `test.yml`: the `windows` job now gates merges (`continue-on-error`
  removed after the green run 8).
- `test.yml` and `release.yml`: `permissions: contents: read` at workflow
  level, plus the same on the release `build` job; the release job keeps
  its explicit `contents: write`. Publication behavior unchanged (TD-12).

### 8.5 Debt register status

`technical-debt.md` now carries a status table for TD-01..TD-16:
resolved TD-01, TD-06, TD-15; partially resolved TD-05, TD-09 (HIL
evidence only), TD-10, TD-13, TD-14; open/unchanged TD-03, TD-04, TD-07,
TD-08, TD-11, TD-12, TD-16 - each row citing its evidence. No item is
marked resolved without a recorded run.

### 8.6 Re-verification battery

`validate_skills` all valid; `gen_manifest --check` and
`gen_readme_catalog --check` match the tree; `hil.boards` validates all 8
profiles; `hil.engine` validates all 6 definitions; `compileall` and
`git diff --check` clean; the example demo is deterministic across two
runs (identical after normalizing the evidence path and job UUIDs,
verdicts `same` / `fixed`); 23 relative doc links checked, 0 missing.

## Remaining actions before release

Done in the post-audit remediation (evidence in section 8):

1. ~~Apply the TD-06 invocation fix; rerun the full suite on Windows~~ -
   done: `Ran 2264 tests in 893.745s - OK` (2263 + 1 regression test).
2. ~~Remove `continue-on-error` from the Windows job~~ - done.
3. ~~Annotate `technical-debt.md` entries with resolution status~~ - done.
4. ~~Add `permissions: contents: read` to `test.yml` and the release
   build job~~ - done (`test.yml`; `release.yml` workflow + build job).

Still required, each under its own authorization:

5. Stage the tree, review the staged diff (`git status` + `git diff
   --cached`), create the 2.0 commit - only after explicit authorization.
6. Push and observe the first real CI run (Linux matrix, the now-gating
   Windows job, release build legs), then tag and release under separate
   explicit authorizations. Only with that CI evidence should the verdict
   move to READY FOR RELEASE.

## Verdict

**READY FOR REVIEW.**

All audit findings are closed with recorded evidence: TD-06 is fixed at
the test call site and the Windows suite is green on this machine (run 8:
2264 tests, 0 failures, 0 errors), the Windows CI job gates, the debt
register is annotated and least-privilege permissions are in place. No
critical or high finding remains open. The verdict is not READY FOR
RELEASE yet because no workflow has run for this tree - the first real
CI observation needs the authorized push - and because commit, push and
tag are three separate, still-pending owner authorizations.
