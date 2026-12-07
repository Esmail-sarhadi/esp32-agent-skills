"""Abstract hardware controller interface.

A controller owns bench equipment: power switching, GPIO observation and
stimulus, analog and sensor measurement, reset and serial capture. The
device under test is never assumed to be the controller itself.

Capabilities are strings from CAPABILITIES so the API can answer
/api/v1/capabilities without inventing vocabulary per adapter.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import List, Sequence, Set, Tuple

CAPABILITIES = (
    "power",
    "gpio",
    "adc",
    "reset",
    "serial",
    "measurements",
    "stimulus",
)


@dataclass(frozen=True)
class ControllerInfo:
    id: str
    kind: str  # "mock" | "raspberry_pi" | "esp32"
    simulated: bool
    adapter_version: str = "unverified"


@dataclass(frozen=True)
class Health:
    status: str  # "ok" | "degraded" | "fault"
    info: ControllerInfo
    uptime_s: float = 0.0


@dataclass(frozen=True)
class Measurement:
    sensor_id: str
    unit: str
    value: float
    validity: str = "valid"  # "valid" | "invalid" | "questionable"
    timestamp: str = ""
    reference_instrument: str = ""


class Controller(abc.ABC):
    """Every adapter implements this interface; the mock comes first."""

    @abc.abstractmethod
    def info(self) -> ControllerInfo:
        ...

    @abc.abstractmethod
    def health(self) -> Health:
        ...

    @abc.abstractmethod
    def capabilities(self) -> Set[str]:
        ...

    @abc.abstractmethod
    def power_enable(self, max_duration_ms: int) -> str:
        """Enable DUT power for a bounded duration. Returns the power state."""

    @abc.abstractmethod
    def power_disable(self) -> str:
        ...

    @abc.abstractmethod
    def power_state(self) -> str:
        ...

    @abc.abstractmethod
    def gpio_read(self, pin: int) -> int:
        ...

    @abc.abstractmethod
    def gpio_write(self, pin: int, value: int) -> int:
        ...

    @abc.abstractmethod
    def adc_read(self, pin: int) -> float:
        """Return volts measured on an ADC-capable pin."""

    @abc.abstractmethod
    def reset(self, method: str) -> str:
        """method: 'hard' | 'bootloader'."""

    @abc.abstractmethod
    def serial_logs(self, since: int = 0, limit: int = 200) -> Tuple[List[str], int]:
        """Return (lines, next_index) from a bounded ring buffer."""

    @abc.abstractmethod
    def measure(self, sensor_id: str) -> Measurement:
        ...

    @abc.abstractmethod
    def stimulate(self, kind: str, params: dict, duration_ms: int) -> str:
        ...

    @abc.abstractmethod
    def emergency_stop(self) -> str:
        ...
