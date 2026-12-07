# HIL Controller API — v1 Contract

Status: implemented in `hil/api/server.py` against
`schemas/hil-api.schema.json`, and exercised end-to-end over real HTTP by
`tests/test_hil_api.py`. Jobs are driven synchronously by the orchestrator
(Phase 5): `POST /jobs`, `/approve` and `/cancel` run the pipeline up to
the next gate or terminal state. `GET .../results` answers
`NOT_IMPLEMENTED` until evidence records land in Phase 6. This page states
the rules the implementation satisfies; the schema states the message
shapes; the tests are the proof.

## Envelope

Every response is one JSON object:

```json
{"api_version": "v1", "ok": true, "data": {...}, "request_id": "..."}
{"api_version": "v1", "ok": false, "error": {"code": "INVALID_PIN", "message": "..."}}
```

- `api_version` is exactly `"v1"`. Breaking changes bump the URL prefix and
  this constant together.
- Exactly one of `data` or `error` is meaningful; `ok` says which.
- Error `code` is `^[A-Z][A-Z0-9_]{2,63}$`. Reserved codes: `INVALID_REQUEST`,
  `INVALID_BOARD`, `INVALID_PIN`, `INVALID_STATE`, `UNAUTHORIZED`,
  `FORBIDDEN`, `CONFLICT`, `NOT_FOUND`, `SAFETY_BLOCKED`, `CONTROLLER_FAULT`,
  `TIMEOUT`, `LIMIT_EXCEEDED`, `NOT_IMPLEMENTED`, `INTERNAL`.

## Endpoints

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/health` | liveness + controller identity + `simulated` |
| GET | `/api/v1/capabilities` | what this controller can actually do |
| GET | `/api/v1/boards` | profiles visible to the controller |
| GET | `/api/v1/boards/{board_id}` | one profile reference |
| POST | `/api/v1/jobs` | body: `job_create_request`; creates and drives the job to the next gate/terminal state; returns `job_view` |
| GET | `/api/v1/jobs/{job_id}` | `job_view` with full state history |
| POST | `/api/v1/jobs/{job_id}/cancel` | valid from every non-terminal state; 409 on terminal |
| POST | `/api/v1/jobs/{job_id}/approve` | body: `job_approve_request` (`gate`: `build` or `flash`); 409 when the job is not parked at that gate |
| GET | `/api/v1/jobs/{job_id}/results` | `job_results` (result + evidence directory); 409 while running/parked/cancelled |
| POST | `/api/v1/power/enable` | requires `max_duration_ms`; defaults to OFF |
| POST | `/api/v1/power/disable` | always allowed |
| GET | `/api/v1/measurements` | requires DUT power; sensors without fixtures are returned in `unavailable_sensors` |
| POST | `/api/v1/gpio/read` | pin validated against the active board profile |
| POST | `/api/v1/gpio/write` | pin validated; unknown/reserved pins are refused |
| GET | `/api/v1/serial/logs` | bounded ring buffer (`since`, `limit`; limit capped at 500) |
| POST | `/api/v1/reset` | `hard` or `bootloader` only |
| POST | `/api/v1/estop` | software stop; sticky until cleared out-of-band |

Deliberate restrictions, all enforced in code:

- Power and flash operations require approval state in the job record. An
  authorization flag alone is not enough: the orchestrator moves the job to
  `AWAITING_APPROVAL` / `AWAITING_FLASH_APPROVAL` first.
- `power/enable` carries a mandatory duration bound (`max_duration_ms`,
  1..600000). Power without a bound is not expressible in the schema, and the
  controller also drops power at the deadline.
- No endpoint accepts a shell command, a file path to execute, or a URL. The
  controller never shells out with request data.
- GPIO numbers are integers validated against the board profile AND the SoC
  constraints in `data/esp32-pins.json` before any read/write.
- Measurements and bus reads are refused while DUT power is off
  (`SAFETY_BLOCKED`); a measurement never silently returns a stale value.
- The software emergency stop is an override, never a replacement for
  physical protection; the docs and tests say so.

## Transport and security

- Bind address default: `127.0.0.1`. `create_server` refuses any other host;
  remote exposure would be an explicit, reviewed change.
- Authentication: bearer token compared with `hmac.compare_digest`; every
  route, including POST, answers 401 without it. `create_server` refuses an
  empty token, so the API cannot run unauthenticated.
- Request bodies are parsed as JSON objects only, capped at 1 MiB; a missing
  `Content-Length` is a request error; bodies are validated against the
  `$defs` models in `schemas/hil-api.schema.json` before the controller sees
  them.
- Audit log: one JSONL line per request (UTC timestamp, request id, method,
  path, outcome, error code and message on failure). Secret-bearing keys
  (`token`, `authorization`, `password`, `secret`, `api_key`) are redacted
  before writing. Default location: `~/.esp32-hil/audit.jsonl`; tests pass an
  explicit temporary path.
- Concurrency: requests are serialized through one lock per server, and a
  running job additionally holds the `bench` resource lock in
  `SafetyPolicy`; a human-held bench is visible as BLOCKED (fresh job) or
  409 CONFLICT (resume of a parked job).

## Running it today

```python
from hil.api.server import create_server
from hil.boards import load_profile
from hil.controllers.mock import MockController

profile = load_profile("boards/mock-devkit.json")
controller = MockController(profile)
server = create_server(controller, profile, token="local-test-token", port=8787)
server.serve_forever()
```

```bash
curl -H "Authorization: Bearer local-test-token" http://127.0.0.1:8787/api/v1/health
```

## State coupling

`job_view.state` uses exactly the states in `hil/states.py`. The API does
not invent states, and transitions are validated by the orchestrator, not by
the transport layer.
