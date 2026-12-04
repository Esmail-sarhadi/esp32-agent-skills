# Adding a new board profile

A board profile is the only place hardware facts live. Adding a board must
never require a code change: if you find yourself editing a module under
`hil/` to teach it your board, stop - that is a design bug, not a step.

## 1. Start from a template

Copy the closest committed profile in `boards/`, or start from the schema:
`schemas/board-profile.schema.json`. Name the file exactly after the id you
choose:

```
boards/my-board-01.json      # id: "my-board-01" (lowercase, hyphens)
```

The loader refuses a file whose `id` does not match its file name.

## 2. Fill only what you can source

Every field carries provenance or stays `UNKNOWN`:

- list each document you read in `sources[]` - schematic revision, module
  datasheet, vendor page;
- a pin number you cannot read from a document is `UNKNOWN`, never a
  guess; the mission treats an invented spec as a defect worse than a
  missing one;
- `verification.status` starts at `unverified`; move it to
  `static-reviewed` after a second pair of eyes, and to `bench-verified`
  only when a bench run is recorded in `evidence/` (Phase 6).

## 3. Declare pins honestly

- `gpio_mapping` entries need `function` and `direction` (`input`,
  `output`, `bidirectional`). The safety policy refuses to drive anything
  not declared, and refuses to drive `input` pins at all.
- Pins wired to flash, the UART0 console or the native USB connector
  usually belong in `reserved_pins`: the policy then refuses to touch them.
  A pin can be mapped or reserved, never both.
- ADC-capable pins go in `adc.pins`; reserved pins cannot be ADC pins.
- `strapping_pins` records boot-time constraints with a note; strapping
  pins remain usable, but the note travels with the profile.
- Do not copy SoC-wide constraints (flash pins, input-only pins, ADC2 and
  Wi-Fi) into the profile. They stay in `data/esp32-pins.json`, and
  `pincheck.py` remains their authority.

## 4. Validate

```bash
python -m hil.boards boards
```

The command validates every profile in the directory against the schema,
the filename rule and the cross-field rules, and exits non-zero with the
first problem. In CI this runs on every change.

## 5. Use it

```python
from hil.boards import load_profile
from hil.controllers.mock import MockController
from hil.api.server import create_server

profile = load_profile("boards/my-board-01.json")
controller = MockController(profile)
server = create_server(controller, profile, token="local-test-token", port=8787)
```

Every policy decision now follows your profile: undeclared pins are
refused, reserved pins are refused, and the ADC only answers for pins in
`adc.pins`.

## 6. Before calling it verified

- Compare `gpio_mapping` against the physical silkscreen, not only the
  schematic PDF.
- Run the mock workflow first; then the bench workflow once the hardware
  adapter exists (Phase 7). A profile is `bench-verified` only when an
  evidence record exists, not because the JSON validated.
