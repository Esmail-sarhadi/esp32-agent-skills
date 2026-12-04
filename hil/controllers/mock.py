"""Deterministic mock controller.

This is the first-class test target of the platform: every HIL feature is
built and tested against it before any physical adapter exists. It reports
kind="mock" and simulated=True, so nothing produced through it can be
mistaken for bench evidence.

Behavior is deterministic: sensor values come from explicit fixtures, ADC
values from a fixed per-pin table, and the serial banner is fixed text.
Unsafe or undeclared operations raise through SafetyPolicy.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from hil.controllers.base import (
    CAPABILITIES,
    Controller,
    ControllerInfo,
    Health,
    Measurement,
)
from hil.errors import ControllerFault, NotFound, SafetyBlocked
from hil.safety.policy import MAX_POWER_DURATION_MS, SafetyPolicy

DEFAULT_BANNER = (
    "ESP-ROM: esp32 mock controller",
    "I (120) boot: simulated firmware image",
    "I (150) app: ready",
)
SERIAL_RING_LINES = 2000


class MockController(Controller):
    def __init__(
        self,
        profile: dict,
        *,
        fixtures: Optional[Dict[str, Measurement]] = None,
        banner: Sequence[str] = DEFAULT_BANNER,
        clock: Optional[Callable[[], float]] = None,
        controller_id: str = "mock-1",
    ) -> None:
        self.profile = profile
        self.policy = SafetyPolicy(profile)
        self._info = ControllerInfo(id=controller_id, kind="mock", simulated=True,
                                    adapter_version="1.0")
        self._fixtures = dict(fixtures or {})
        self._banner = tuple(banner)
        self._clock = clock or time.monotonic
        self._started = self._clock()
        self._powered = False
        self._power_until: Optional[float] = None
        self._estop = False
        self._outputs: Dict[int, int] = {}
        self._external_levels: Dict[int, int] = {}
        self._adc_overrides: Dict[int, float] = {}
        self._log: List[str] = []
        self._log_base = 0

    # -- identity and health ------------------------------------------------

    def info(self) -> ControllerInfo:
        return self._info

    def health(self) -> Health:
        status = "degraded" if self._estop else "ok"
        return Health(status=status, info=self._info, uptime_s=self._clock() - self._started)

    def capabilities(self) -> Set[str]:
        return set(CAPABILITIES)

    # -- internals ----------------------------------------------------------

    def _log_line(self, line: str) -> None:
        self._log.append(line)
        if len(self._log) > SERIAL_RING_LINES:
            dropped = len(self._log) - SERIAL_RING_LINES
            del self._log[:dropped]
            self._log_base += dropped

    def _blocked_by_estop(self) -> bool:
        return self._estop

    def _require_power(self, action: str) -> None:
        if self._blocked_by_estop():
            raise SafetyBlocked("emergency stop is engaged; %s refused" % action)
        if self.power_state() != "on":
            raise SafetyBlocked("DUT power is off; %s refused" % action)

    def _check_duration(self, duration_ms: int) -> int:
        if isinstance(duration_ms, bool) or not isinstance(duration_ms, int):
            raise SafetyBlocked("duration must be an integer number of ms")
        if duration_ms < 0:
            raise SafetyBlocked("duration must not be negative")
        if duration_ms > MAX_POWER_DURATION_MS:
            raise SafetyBlocked("duration %d ms exceeds the %d ms bound"
                                % (duration_ms, MAX_POWER_DURATION_MS))
        return duration_ms

    # -- power --------------------------------------------------------------

    def power_enable(self, max_duration_ms: int) -> str:
        if self._blocked_by_estop():
            raise SafetyBlocked("emergency stop is engaged; power refused")
        duration = self.policy.check_power_duration(max_duration_ms)
        self._powered = True
        self._power_until = self._clock() + duration / 1000.0
        self._log_line("I (0) board: power on (bounded %d ms)" % duration)
        return "on"

    def power_disable(self) -> str:
        if self._powered:
            self._log_line("I (0) board: power off")
        self._powered = False
        self._power_until = None
        return "off"

    def power_state(self) -> str:
        if self._powered and self._power_until is not None:
            if self._clock() >= self._power_until:
                self._powered = False
                self._power_until = None
                self._log_line("I (0) board: power timeout off")
        return "on" if self._powered else "off"

    # -- gpio and adc -------------------------------------------------------

    def gpio_read(self, pin: int) -> int:
        self._require_power("gpio read")
        self.policy.check_gpio_pin(pin)
        if pin in self._external_levels:
            return self._external_levels[pin]
        return self._outputs.get(pin, 0)

    def gpio_write(self, pin: int, value: int) -> int:
        self._require_power("gpio write")
        self.policy.check_gpio_write(pin)
        if value not in (0, 1) or isinstance(value, bool):
            raise SafetyBlocked("gpio value must be 0 or 1")
        self._outputs[pin] = value
        return value

    def adc_read(self, pin: int) -> float:
        self._require_power("adc read")
        self.policy.check_adc_pin(pin)
        if pin in self._adc_overrides:
            return self._adc_overrides[pin]
        return round(0.75 + (pin % 8) * 0.125, 3)

    # -- reset and serial ---------------------------------------------------

    def reset(self, method: str) -> str:
        self._require_power("reset")
        if method not in ("hard", "bootloader"):
            raise ControllerFault("unknown reset method %r" % (method,))
        for line in self._banner:
            self._log_line(line)
        return "reset:" + method

    def serial_logs(self, since: int = 0, limit: int = 200) -> Tuple[List[str], int]:
        if isinstance(since, bool) or not isinstance(since, int) or since < 0:
            raise ControllerFault("since must be a non-negative integer")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ControllerFault("limit must be a non-negative integer")
        start = max(since, self._log_base)
        lines = self._log[start - self._log_base:][:limit]
        return lines, start + len(lines)

    # -- measurements and stimulus -----------------------------------------

    def measure(self, sensor_id: str) -> Measurement:
        self._require_power("measurement")
        fixture = self._fixtures.get(sensor_id)
        if fixture is None:
            raise NotFound("no fixture for sensor %r in mock controller" % (sensor_id,))
        return fixture

    def stimulate(self, kind: str, params: dict, duration_ms: int) -> str:
        self._require_power("stimulus")
        self._check_duration(duration_ms)
        if not isinstance(params, dict):
            raise ControllerFault("stimulus params must be an object")
        if kind == "gpio_level":
            pin = params.get("pin")
            value = params.get("value")
            self.policy.check_gpio_pin(pin)
            if value not in (0, 1) or isinstance(value, bool):
                raise SafetyBlocked("gpio level must be 0 or 1")
            self._external_levels[pin] = value
            return "gpio_level:%d=%d" % (pin, value)
        if kind == "adc_voltage":
            pin = params.get("pin")
            volts = params.get("volts")
            self.policy.check_adc_pin(pin)
            if not isinstance(volts, (int, float)) or isinstance(volts, bool):
                raise SafetyBlocked("volts must be a number")
            if volts < 0 or volts > 3.6:
                raise SafetyBlocked("voltage outside the 0..3.6 V bench window")
            self._adc_overrides[pin] = float(volts)
            return "adc_voltage:%d=%.3f" % (pin, float(volts))
        if kind == "serial_inject":
            line = params.get("line")
            if not isinstance(line, str) or not line:
                raise ControllerFault("serial_inject needs a non-empty line")
            self._log_line(line)
            return "serial_inject"
        raise ControllerFault("unknown stimulus kind %r" % (kind,))

    # -- safety -------------------------------------------------------------

    def emergency_stop(self) -> str:
        self._estop = True
        self._powered = False
        self._power_until = None
        self._log_line("I (0) board: EMERGENCY STOP")
        return "estop"

    def clear_emergency_stop(self) -> str:
        self._estop = False
        return "cleared"

    @property
    def estop_engaged(self) -> bool:
        return self._estop

    def iso_now(self) -> str:
        return datetime.fromtimestamp(self._clock(), tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
