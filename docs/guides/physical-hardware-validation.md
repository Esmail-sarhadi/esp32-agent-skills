# Physical Hardware Validation

This is the procedure that upgrades a result from "simulated" to
"bench". Nothing in this repository has completed it: the physical
adapters ship `validation: unverified`, and no job in the committed
evidence tree was produced on hardware. This guide exists so the first
real bench run is done once, correctly, and can be cited afterwards.

## Preconditions

Do not start until all of these are true:

1. The board is profiled (`boards/<devkit>.json`, see
   [adding-a-new-board.md](adding-a-new-board.md)) and the profile
   carries a source for every pin fact.
2. The bench passed the bring-up checklist in
   [test-bench-setup.md](test-bench-setup.md): power cut, reset, serial,
   estop.
3. The adapter is wired to the bench agent and its identity reports
   `simulated: false` with a real `adapter_version`.
4. The test set is green on the mock. A test that cannot pass
   deterministically with a mock controller is not ready for hardware.

## Procedure

1. **Freeze the configuration.** Record controller id, adapter version,
   firmware hash (the real toolchain's), board revision, instrument
   models and calibration dates in the bench log.
2. **Run the job.** Gates on: approve the build, flash, approve again.
   Do not pre-approve flash on the first hardware run of a test set.
3. **Inspect the evidence.** The records must say `evidence_level:
   bench`, `flash: completed`, `hardware: performed`. If any level says
   `not_run` or `not_performed`, stop — the record disagrees with your
   intent, and the record wins.
4. **Check the levels against reality.** Serial tail exists and matches
   the record's SHA-256; measurements carry expected bands and absolute
   error; the controller object in the record names the real adapter.
5. **Repeat once.** Two consecutive bench runs must both pass and compare
   `same`. A single pass is an anecdote; two comparable passes are a
   result.
6. **Record the bench.** Bench description, wiring, instrument setup,
   environmental conditions (temperature, supply), operator, date.

## What may then be claimed

- "The DUT on this bench passed tests X and Y, approved flash, and the
  evidence records are job ids A and B" — with the records attached.
- Nothing more. A pass proves the tested behavior under the recorded
  conditions; it says nothing about untested pins, temperature extremes,
  EMC, RF compliance, or long-term reliability.
- A regression claim names both job ids and the
  `hil.evidence.compare_records` verdict list.

## What may never be claimed from this repository as shipped

- That any physical board was tested. No job in `evidence/` or in the
  committed examples is a bench run; every committed record is
  `simulated`.
- That the physical adapters are validated. They are `unverified` by
  construction, and the test suite exercises them only against a
  loopback fake agent.

## Updating validation status

When a bench run is recorded, the evidence — not the code — is what
justifies flipping an adapter's `validation` string. Store the job ids
and the bench log with the evidence, change the adapter status in the
same change, and add a pointer to the evidence in that change's
description. Nothing in CI checks honest usage of a validation claim;
reviewers must.
