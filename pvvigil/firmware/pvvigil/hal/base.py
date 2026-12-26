"""Hardware abstraction layer: the interface both backends implement.

Keeping the firmware behind this interface is what lets the identical control
path run against the Raspberry Pi HAT and against the simulator, so the
simulated demonstration in v1.0 exercises real firmware rather than a
parallel mock of it.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict


@dataclass
class ChannelReading:
    channel: int
    voltage_V: float
    current_A: float

    @property
    def power_W(self) -> float:
        return self.voltage_V * self.current_A


@dataclass
class Environment:
    temperature_device_C: float
    temperature_ambient_C: float
    relative_humidity_pct: float
    irradiance_W_m2: float

    def as_dict(self) -> dict:
        return asdict(self)


class HAL(ABC):
    """Minimum an instrument backend must provide."""

    @property
    @abstractmethod
    def n_channels(self) -> int: ...

    @property
    @abstractmethod
    def available_channels(self) -> set[str]:
        """Measurand names this rig can actually log, for conformance checks."""

    @property
    @abstractmethod
    def backend_name(self) -> str: ...

    @abstractmethod
    def force_voltage(self, channel: int, volts: float) -> ChannelReading: ...

    @abstractmethod
    def measure(self, channel: int) -> ChannelReading: ...

    @abstractmethod
    def read_environment(self) -> Environment: ...

    @property
    def simulated_time(self) -> bool:
        """True if the backend keeps its own simulated clock (see `elapsed_s`).
        Real hardware runs on wall-clock time."""
        return False

    @property
    def has_characterisation_lamp(self) -> bool:
        """Whether `set_irradiance` can switch a characterisation lamp."""
        return False

    def set_irradiance(self, w_m2: float) -> None:
        """Raise or drop characterisation illumination. On real hardware this
        drives the lamp relay; backends without a lamp should raise."""
        raise NotImplementedError(
            "This backend cannot switch characterisation illumination."
        )

    def advance(self, seconds: float) -> None:
        """Let `seconds` of time pass. No-op on real hardware, where time passes
        by itself; the simulator uses it to move its clock and age devices."""
        return None

    def close(self) -> None:
        return None
