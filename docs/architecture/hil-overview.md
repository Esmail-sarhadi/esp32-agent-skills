# HIL 2.0 — Architecture Overview

Status: draft, Phase 1 (2026-12-04). Contracts exist; implementation follows
in Phases 2-8. Nothing in this document claims physical hardware validation.

## Layers and where they live

```
Layer A — Agent interface
    existing corpus (skills/), harness installers, agent.yaml
    + skills/esp32-hardware-in-the-loop/          (Phase 8)
    entry points: docs and SKILL.md routing       (Phase 8)

Layer B — HIL orchestration
    hil/states.py        job state contract        (Phase 1, done)
    hil/orchestrator/    jobs, retries, timeouts   (Phase 5)

Layer C — Hardware abstraction API
    schemas/hil-api.schema.json                    (Phase 1, done)
    hil/api/             local http.server, auth   (Phase 2)

Layer D — Controller adapters
    hil/controllers/base.py                        (Phase 2)
    hil/controllers/mock.py                        (Phase 2, first)
    hil/controllers/raspberry_pi.py                (Phase 7)
    hil/controllers/esp32_controller.py            (Phase 7)

Layer E — Evidence and measurement
    schemas/evidence-record.schema.json            (Phase 1, done)
    hil/evidence/, hil/measurement/                (Phase 6)

Data contracts
    schemas/board-profile.schema.json              (Phase 1, done)
    boards/                                        (Phase 3)
    schemas/test-definition.schema.json            (Phase 1, done)
    hil/testdefs/                                  (Phase 4)

Validation plumbing
    hil/schema.py        stdlib JSON Schema subset (Phase 1, done)
    tools/esp32_skills_cli.py  checker registry    (existing, now the
                                                    single source for the
                                                    build as well)
```

## Hard boundaries

1. `hil/` may import `tools/`; nothing in `tools/` imports `hil/`. The
   shipped tools, zipapp and executables do not change shape.
2. Runtime code is stdlib-only. JSON replaces YAML for profiles, tests and
   evidence; a YAML parser would be a dependency the repository does not
   have.
3. The evidence record keeps build success and hardware success separate in
   the `levels` object (static / host / build / flash / hardware). A job is
   PASSED only after EVALUATING, never because BUILDING or FLASHING
   succeeded (enforced by `hil/states.py`).
4. Simulated evidence is labeled `evidence_level: simulated` and a
   MockController always reports `kind: mock`. Nothing simulated may be
   reported as bench evidence.
5. The controller API binds to 127.0.0.1 by default and requires a bearer
   token. It is a local development interface, not a service.

## Claims policy carried over from 1.8.0

The repository's existing claim discipline applies unchanged: numbers carry
sources, unknown stays `UNKNOWN`, no "measured" without a measurement. Board
profiles cite provenance per claim; evidence records carry the evidence
grade (A-D) when one applies.
