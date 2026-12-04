# Physical Adapters and the Bench-Agent Protocol

Status: adapters implemented against the Controller interface (Phase 7).
Validation: **unverified** - no bench run against real hardware has been
recorded for this repository. Nothing produced through these adapters may
be described as hardware-validated until the validation procedure in
`docs/guides/physical-hardware-validation.md` has been performed and its
evidence record committed.

## Adapters

| adapter | module | role |
|---|---|---|
| `RaspberryPiController` | `hil/controllers/raspberry_pi.py` | the Pi owns the bench: relay-switched DUT power, GPIO observation/stimulus lines, ADC instruments, serial capture |
| `Esp32Controller` | `hil/controllers/esp32_controller.py` | the ESP32 itself runs the bench agent; a separate DUT is observed |

Both subclass `RemoteController` (`hil/controllers/remote.py`) and share
one protocol. `ControllerInfo.adapter_version` is `unverified` and
`ControllerInfo.simulated` is always false; a remote agent that claims to
be simulated is refused (`CONTROLLER_FAULT`).

## Protocol

Transport: TCP, loopback by default (`127.0.0.1:8700`), one JSON object
per line, one request then one response per connection.

Request:

```json
{"id": 7, "op": "power_enable", "params": {"max_duration_ms": 5000},
 "token": "optional-shared-secret"}
```

Response:

```json
{"id": 7, "ok": true, "data": "on"}
{"id": 7, "ok": false, "error": {"code": "SAFETY_BLOCKED", "message": "interlock open"}}
```

Rules enforced by the client:

- The op set is a closed enum mirroring the Controller interface exactly:
  `info`, `health`, `capabilities`, `power_enable`, `power_disable`,
  `power_state`, `gpio_read`, `gpio_write`, `adc_read`, `reset`,
  `serial_logs`, `measure`, `stimulate`, `emergency_stop`. No op can carry
  a shell command, a path to execute or a URL.
- Response `id` must match the request; a mismatch, malformed JSON, a
  non-object document or an incomplete line is `CONTROLLER_FAULT`.
- Error codes map onto the same exception classes as the API
  (`SAFETY_BLOCKED` -> `SafetyBlocked`, `NOT_FOUND` -> `NotFound`, unknown
  codes -> `ControllerFault`); a refusal is never retried automatically.
- Per-request timeout (default 5 s) -> `Timeout`; an unreachable agent ->
  `ControllerFault`. There is no reconnect loop.
- Defense in depth: the client re-validates pins and power bounds against
  the board profile with its own `SafetyPolicy` before anything is sent.

## The agent side

The bench agent (a small process on the Pi, or firmware on the ESP32) is
responsible for the actual hardware: relay safety interlocks, pin
direction checks, deadline enforcement (power drops at the bound even if
the host disappears) and local audit. The agent MUST implement the same
refusals - the host-side checks are a second line, not the only one. The
agent's own audit log is part of the evidence chain but is out of scope
for this repository.

## Wiring it up (when hardware exists)

```python
from hil.boards import load_profile
from hil.controllers.raspberry_pi import RaspberryPiController

profile = load_profile("boards/my-bench-board.json")  # filled per the guide
controller = RaspberryPiController(profile, host="127.0.0.1", port=8700,
                                   token=open("~/.esp32-hil/bench-token").read().strip())
```

Then use it exactly like `MockController`: the orchestrator, engine, API
and evidence writer are unchanged. Evidence produced through a physical
adapter carries `evidence_level: bench`; `levels.hardware` reflects what
the controller actually observed.
