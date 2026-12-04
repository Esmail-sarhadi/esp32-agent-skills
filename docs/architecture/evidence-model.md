# Evidence Model

Status: implemented (Phase 6). Writer and comparator: `hil/evidence.py`.
Schema: `schemas/evidence-record.schema.json`. Runtime output:
`evidence/<job_id>/` (gitignored; tests use temporary directories).

## One record per test execution

`evidence/<job_id>/` contains:

| file | meaning |
|---|---|
| `records/<test_id>.json` | one schema-valid record per test of the final attempt (the citable one) |
| `serial.txt` | raw serial tail, referenced by path and sha256 from each record |
| `summary.json` | job-level facts: state, evaluation, firmware hash, every attempt, corrections, full history |
| `report.md` | human-readable rendering with the honesty banner |

Required record fields: job id, test id, board id, board profile version,
test definition version, `evidence_level` (`simulated` | `host` | `bench`),
firmware source hash, controller identity and kind, five-level result
object, timestamps, evaluation.

The `levels` object keeps the validation levels distinct:

| level | values | meaning |
|---|---|---|
| static | passed / failed / not_run | existing checkers |
| host | passed / failed / not_run | host-side tests |
| build | passed / failed / not_run | firmware build |
| flash | completed / failed / not_run | flashing the DUT |
| hardware | passed / failed / inconclusive / not_performed | DUT behavior observed |

A mock job records `build: passed`, `flash: not_run` (no hardware write
happened) and `hardware: not_performed`. A simulated record can never be
quoted as hardware validation, whatever its evaluation says.

## Raw versus interpreted

- Raw evidence: `serial.txt` (hash-addressed), measurement samples,
  firmware hash, timestamps. Files are referenced, never edited.
- Interpreted results: expected vs actual, errors, validity, failure
  classification. Kept in the record, never merged into raw files.

## Refusals

The writer refuses to emit a record that fails schema validation
(`EvidenceError`), refuses non-terminal jobs, and refuses a job that ran
tests without a recorded firmware hash. Invalid evidence is an error, not
a warning.

## Grades

The optional `grade` (A-D) reuses the repository's evidence policy
(`docs/knowledge-base/evidence-policy.md`). The writer does not assign
grades; they remain a human/agent judgement stored in the same letter.

## Regression comparison

`compare_records(baseline, current)` pairs records by test id. Records are
comparable when board id, board profile version, test definition version
and evidence level match. Verdicts: `same`, `regressed` (pass -> fail),
`fixed` (fail -> pass, only meaningful for the same definition version),
`inconclusive` (anything touching INCONCLUSIVE - never a pass), `changed`,
`new`, `missing`, `incomparable`. `has_regressions` turns true only for a
pass -> fail flip on comparable records.
