"""Safety policy: the rules that stand between an agent and the bench.

The policy is the single place that decides whether a pin may be driven,
whether a power duration is acceptable, and which operations hold the
shared-equipment lock. Controllers call it before acting.
"""

from __future__ import annotations

from typing import Dict, Optional, Set

from hil.errors import Conflict, InvalidPin, SafetyBlocked

MAX_PIN = 63
MAX_POWER_DURATION_MS = 600000


class SafetyPolicy:
    def __init__(self, profile: dict, max_power_duration_ms: int = MAX_POWER_DURATION_MS) -> None:
        if not isinstance(profile, dict):
            raise SafetyBlocked("board profile must be an object")
        self.profile_id = str(profile.get("id", "unknown"))
        self.max_power_duration_ms = max_power_duration_ms
        self._directions: Dict[int, str] = {}
        for entry in profile.get("gpio_mapping", []) or []:
            pin = entry.get("pin")
            if isinstance(pin, int) and not isinstance(pin, bool):
                self._directions[pin] = str(entry.get("direction", "UNKNOWN"))
        adc = profile.get("adc") or {}
        self.adc_pins: Set[int] = {
            pin for pin in adc.get("pins", []) if isinstance(pin, int)
        }
        self.reserved_pins: Set[int] = {
            pin for pin in profile.get("reserved_pins", []) if isinstance(pin, int)
        }
        self._locks: Dict[str, str] = {}

    def _check_pin_number(self, pin: int) -> int:
        if isinstance(pin, bool) or not isinstance(pin, int):
            raise InvalidPin("pin must be an integer")
        if pin < 0 or pin > MAX_PIN:
            raise InvalidPin("pin %r is outside 0..%d" % (pin, MAX_PIN))
        return pin

    def check_gpio_pin(self, pin: int) -> str:
        """Return the profile direction; refuse anything not declared safe."""
        pin = self._check_pin_number(pin)
        if pin in self.reserved_pins:
            raise SafetyBlocked("pin %d is reserved on board %s"
                                % (pin, self.profile_id))
        if pin not in self._directions:
            raise SafetyBlocked("pin %d is not declared in board profile %s"
                                % (pin, self.profile_id))
        return self._directions[pin]

    def check_gpio_write(self, pin: int) -> str:
        direction = self.check_gpio_pin(pin)
        if direction in ("input", "power", "ground"):
            raise SafetyBlocked("pin %d is %s; driving it is unsafe"
                                % (pin, direction))
        return direction

    def check_adc_pin(self, pin: int) -> int:
        pin = self._check_pin_number(pin)
        if pin not in self.adc_pins:
            raise SafetyBlocked("pin %d is not an ADC pin on board %s"
                                % (pin, self.profile_id))
        return pin

    def check_power_duration(self, max_duration_ms: int) -> int:
        if isinstance(max_duration_ms, bool) or not isinstance(max_duration_ms, int):
            raise SafetyBlocked("power duration must be an integer number of ms")
        if max_duration_ms < 1:
            raise SafetyBlocked("power must be enabled with a positive duration bound")
        if max_duration_ms > self.max_power_duration_ms:
            raise SafetyBlocked("duration bound %d ms exceeds the limit of %d ms"
                                % (max_duration_ms, self.max_power_duration_ms))
        return max_duration_ms

    def acquire(self, resource: str, owner: str) -> None:
        if resource in self._locks and self._locks[resource] != owner:
            raise Conflict("%r is held by %r" % (resource, self._locks[resource]))
        self._locks[resource] = owner

    def release(self, resource: str, owner: str) -> None:
        if self._locks.get(resource) == owner:
            del self._locks[resource]

    def holder(self, resource: str) -> Optional[str]:
        return self._locks.get(resource)
