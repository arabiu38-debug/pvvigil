from .base import HAL, ChannelReading, Environment
from .sim import SimulatedHAL, DeviceParams

__all__ = ["HAL", "ChannelReading", "Environment", "SimulatedHAL", "DeviceParams"]


def get_backend(name: str, **kwargs) -> HAL:
    if name == "sim":
        return SimulatedHAL(**kwargs)
    if name == "pi":
        from .pi import PiHAL
        return PiHAL(**kwargs)
    raise ValueError(f"Unknown backend {name!r}; use 'sim' or 'pi'.")
