"""Remote bench-agent controllers: shared client for physical adapters.

A physical adapter does not drive hardware from this process. It speaks a
line-delimited JSON protocol to a local bench agent (a process on the
Raspberry Pi or on the ESP32 itself) that owns the actual pins, relays and
serial ports:

- one JSON object per line, request then response;
- request:  {"id": <int>, "op": "<name>", "params": {...}, "token": "..."}
- response: {"id": <int>, "ok": true, "data": <json>}
            {"id": <int>, "ok": false, "error": {"code": ..., "message": ...}}

The op set is a closed enum that mirrors the Controller interface exactly -
there is no op that carries a shell command, a file path to execute or a
URL. Error codes map onto the same exception classes the API uses.

Every adapter built on this client is explicitly `validation = "unverified"`:
no bench run against real hardware has been recorded for this repository,
so no result produced through these adapters may be described as verified.
The local process re-validates pins and power bounds with its own
SafetyPolicy before anything is sent, so a compromised agent response is
not the only line of defense.
"""

from __future__ import annotations

import json
import socket
from typing import Any, Dict, List, Optional, Set, Tuple

from hil.controllers.base import (
    CAPABILITIES,
    Controller,
    ControllerInfo,
    Health,
    Measurement,
)
from hil.errors import (
    Conflict,
    ControllerFault,
    InvalidBoard,
    InvalidPin,
    InvalidRequest,
    LimitExceeded,
    NotFound,
    SafetyBlocked,
    Timeout,
    Unauthorized,
)
from hil.safety.policy import SafetyPolicy

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8700
DEFAULT_TIMEOUT_S = 5.0
MAX_LINE_BYTES = 65536
MAX_STIMULUS_DURATION_MS = 600000

_ERRORS = {
    "SAFETY_BLOCKED": SafetyBlocked,
    "INVALID_PIN": InvalidPin,
    "INVALID_REQUEST": InvalidRequest,
    "INVALID_BOARD": InvalidBoard,
    "NOT_FOUND": NotFound,
    "CONFLICT": Conflict,
    "TIMEOUT": Timeout,
    "CONTROLLER_FAULT": ControllerFault,
    "UNAUTHORIZED": Unauthorized,
    "LIMIT_EXCEEDED": LimitExceeded,
}


class RemoteController(Controller):
    """Controller backed by a bench agent; see the module docstring."""

    kind = "remote"
    validation = "unverified"

    def __init__(self, profile: Dict[str, Any], *,
                 host: str = DEFAULT_HOST,
                 port: int = DEFAULT_PORT,
                 token: Optional[str] = None,
                 timeout_s: float = DEFAULT_TIMEOUT_S,
                 controller_id: Optional[str] = None) -> None:
        if not isinstance(profile, dict):
            raise SafetyBlocked("board profile must be an object")
        self.profile = profile
        self.host = host
        self.port = port
        self.timeout_s = timeout_s
        self.policy = SafetyPolicy(profile)
        self._token = token
        self._controller_id = controller_id or self.kind.replace("_", "-") + "-agent"
        self._next_id = 0

    # -- transport ----------------------------------------------------

    def _request(self, op: str, params: Optional[Dict[str, Any]] = None) -> Any:
        self._next_id += 1
        request_id = self._next_id
        payload: Dict[str, Any] = {"id": request_id, "op": op,
                                   "params": params or {}}
        if self._token is not None:
            payload["token"] = self._token
        line = json.dumps(payload, sort_keys=True) + "\n"
        try:
            with socket.create_connection((self.host, self.port),
                                          timeout=self.timeout_s) as sock:
                sock.settimeout(self.timeout_s)
                sock.sendall(line.encode("utf-8"))
                reader = sock.makefile("rb")
                raw = reader.readline(MAX_LINE_BYTES)
        except socket.timeout:
            raise Timeout("bench agent did not answer %r within %.1f s"
                          % (op, self.timeout_s)) from None
        except OSError as error:
            raise ControllerFault("bench agent unreachable at %s:%d (%s)"
                                  % (self.host, self.port, error)) from None
        return self._parse_response(op, request_id, raw)

    def _parse_response(self, op: str, request_id: int, raw: bytes) -> Any:
        if not raw or not raw.endswith(b"\n"):
            raise ControllerFault(
                "bench agent sent an incomplete response to %r" % op)
        try:
            response = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ControllerFault("bench agent sent invalid JSON for %r" % op) from None
        if not isinstance(response, dict):
            raise ControllerFault("bench agent response for %r is not an object" % op)
        if response.get("id") != request_id:
            raise ControllerFault("bench agent answered a different request id")
        if response.get("ok") is True:
            return response.get("data")
        error = response.get("error") or {}
        error_class = _ERRORS.get(str(error.get("code")), ControllerFault)
        raise error_class(str(error.get("message") or "bench agent refused %r" % op))

    # -- Controller interface -----------------------------------------

    def info(self) -> ControllerInfo:
        data = self._request("info")
        if not isinstance(data, dict):
            raise ControllerFault("bench agent info is not an object")
        if data.get("simulated"):
            raise ControllerFault(
                "a remote adapter cannot report itself as simulated")
        return ControllerInfo(
            id=str(data.get("id") or self._controller_id),
            kind=self.kind,
            simulated=False,
            adapter_version=str(data.get("adapter_version") or "unverified"),
        )

    def health(self) -> Health:
        data = self._request("health")
        if not isinstance(data, dict):
            raise ControllerFault("bench agent health is not an object")
        return Health(status=str(data.get("status", "fault")),
                      info=self.info(),
                      uptime_s=float(data.get("uptime_s", 0.0)))

    def capabilities(self) -> Set[str]:
        data = self._request("capabilities")
        if not isinstance(data, list):
            raise ControllerFault("bench agent capabilities are not a list")
        unknown = set(data) - set(CAPABILITIES)
        if unknown:
            raise ControllerFault("bench agent reports unknown capabilities: %s"
                                  % ", ".join(sorted(unknown)))
        return set(data)

    def power_enable(self, max_duration_ms: int) -> str:
        self.policy.check_power_duration(max_duration_ms)
        return str(self._request("power_enable",
                                 {"max_duration_ms": max_duration_ms}))

    def power_disable(self) -> str:
        return str(self._request("power_disable"))

    def power_state(self) -> str:
        return str(self._request("power_state"))

    def gpio_read(self, pin: int) -> int:
        self.policy.check_gpio_pin(pin)
        data = self._request("gpio_read", {"pin": pin})
        return int(data)

    def gpio_write(self, pin: int, value: int) -> int:
        self.policy.check_gpio_write(pin)
        data = self._request("gpio_write", {"pin": pin, "value": value})
        return int(data)

    def adc_read(self, pin: int) -> float:
        self.policy.check_adc_pin(pin)
        data = self._request("adc_read", {"pin": pin})
        return float(data)

    def reset(self, method: str) -> str:
        if method not in ("hard", "bootloader"):
            raise InvalidRequest("reset method must be 'hard' or 'bootloader'")
        return str(self._request("reset", {"method": method}))

    def serial_logs(self, since: int = 0, limit: int = 200) -> Tuple[List[str], int]:
        data = self._request("serial_logs", {"since": since, "limit": limit})
        if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
            raise ControllerFault("bench agent serial response is malformed")
        return [str(line) for line in data["lines"]], int(data["next_index"])

    def measure(self, sensor_id: str) -> Measurement:
        data = self._request("measure", {"sensor_id": sensor_id})
        if not isinstance(data, dict):
            raise ControllerFault("bench agent measurement is not an object")
        return Measurement(
            sensor_id=str(data.get("sensor_id", sensor_id)),
            unit=str(data.get("unit", "unknown")),
            value=float(data["value"]),
            validity=str(data.get("validity", "valid")),
            timestamp=str(data.get("timestamp", "")),
            reference_instrument=str(data.get("reference_instrument", "")),
        )

    def stimulate(self, kind: str, params: dict, duration_ms: int) -> str:
        if (isinstance(duration_ms, bool) or not isinstance(duration_ms, int)
                or duration_ms < 0 or duration_ms > MAX_STIMULUS_DURATION_MS):
            raise SafetyBlocked("stimulus duration must be an integer between "
                                "0 and %d ms" % MAX_STIMULUS_DURATION_MS)
        return str(self._request("stimulate", {"kind": kind,
                                               "params": params,
                                               "duration_ms": duration_ms}))

    def emergency_stop(self) -> str:
        return str(self._request("emergency_stop"))
