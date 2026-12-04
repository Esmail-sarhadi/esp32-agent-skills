# Board Profiles

Status: implemented (Phase 3). Schema: `schemas/board-profile.schema.json`.
Loader and CLI: `hil/boards.py`. Profiles live in `boards/`.

## What a board profile is

One JSON document per board. It answers only what the board actually is:
manufacturer, board revision, SoC, flash, PSRAM, pin mapping, reserved and
strapping pins, USB/JTAG, ADC, peripherals, power constraints, frameworks,
sensors, external components, known limitations.

The mock controller and every later orchestrator consume profiles through
`hil.boards.load_profile` / `load_all`; no module under `hil/` contains a
board id, so a new board is a new file (see
[adding-a-new-board](../guides/adding-a-new-board.md)).

## Provenance rules

- `sources[]` is required and non-empty. Each entry names what it is
  (`datasheet`, `schematic`, `module-spec`, `vendor-page`, `measured`,
  `other`) and its revision when known.
- `verification.status` is one of `unverified`, `static-reviewed`,
  `bench-verified`; `bench-verified` requires a record in `evidence/`
  (wired in Phase 6).
- A value that is not known is the literal string `UNKNOWN`. Numbers and
  booleans accept `"UNKNOWN"` explicitly (the schema's `unknownable_*`
  definitions). No invented revisions, ratings or sensor connections.
- GPIO entries name their own source when the claim comes from wiring, not
  silicon.

## Separation from the SoC database

`data/esp32-pins.json` stays the single source for SoC-level constraints
(valid GPIO range, flash-reserved pins, strapping, input-only, ADC2/Wi-Fi).
Board profiles reference the SoC and add only board-level facts. They must
not duplicate or contradict the SoC database; `pincheck.py` remains the
authority on SoC constraints.

## Loader rules beyond the schema

A schema validates one field at a time; `hil/boards.py` adds the
cross-field rules and rejects the profile as a whole:

- the file must be named `<id>.json` - a profile whose `id` does not match
  its filename is refused, so the pair cannot drift;
- a pin appears at most once in `gpio_mapping`;
- a pin is either mapped or reserved, never both;
- reserved pins are never also declared as ADC pins (the reserve exists to
  keep them untouched).

`python -m hil.boards boards` validates every profile in a directory and
exits non-zero on the first invalid file.

## Committed profiles

| Profile | Kind | Content |
|---|---|---|
| `mock-devkit` | synthetic fixture | 4 mapped pins, 2 ADC pins, 2 sensor fixtures; exists only inside the mock controller |
| `reference-esp32` ... `reference-esp32p4` (7) | skeletons | SoC-reserved, UART0 and USB pins plus strapping notes transcribed from `data/esp32-pins.json`; **no** mapped pins and no ADC pin set, so nothing is drivable until a real schematic is filled in |

The reference skeletons are deliberately empty of mapped pins: a profile
that quietly invented a devkit pinout would let an agent drive hardware
nobody verified. Unknown board facts stay `UNKNOWN`.

## Adding a board

Adding a profile is adding a JSON file that validates. No file under
`hil/` changes. `tests/test_hil_boards.py` proves this with a profile whose
id exists nowhere in the codebase.
