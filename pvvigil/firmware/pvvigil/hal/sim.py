"""Simulated hardware backend.

This exists so the whole firmware path -- protocol conformance, MPPT, J-V
sweeps, logging, checklist export -- can be exercised and tested without a
board on the bench. It is also what makes the v1.0 release meaningful before
the hardware exists.

EVERYTHING THIS MODULE PRODUCES IS SIMULATED. It is a single-diode module
model with an ion-migration state variable and empirical degradation kinetics.
It reproduces the qualitative behaviour that stability rigs see -- burn-in,
scan-direction hysteresis, thermally accelerated decay -- because those are
what the analysis code has to cope with. It is NOT a prediction of how any
real device behaves, and no number it produces may be reported as a
measurement. Every artifact derived from this module carries that statement;
the labelling was audited across the repository before release.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .base import HAL, ChannelReading, Environment

Q = 1.602176634e-19
KB = 1.380649e-23


@dataclass
class DeviceParams:
    """Single-diode parameters for one minimodule."""

    n_subcells: int = 7
    area_cm2: float = 11.0
    jsc_mA_cm2: float = 21.0          # per sub-cell aperture at 1 sun
    j0_A: float = 4.3e-13        # set so sub-cell Voc lands near 1.13 V
    ideality: float = 1.6
    rs_ohm: float = 12.0
    rsh_ohm: float = 2.0e4

    # degradation kinetics
    burn_in_frac: float = 0.06        # fraction lost in burn-in
    burn_in_tau_h: float = 18.0
    long_tau_h: float = 6800.0        # stretched-exponential lifetime at 65 C
    long_beta: float = 0.80
    ea_eV: float = 0.62               # Arrhenius activation energy
    rh_accel_per_pct: float = 0.006   # humidity acceleration
    rs_growth_per_1000h: float = 0.35 # fractional series-resistance growth

    # ion migration / hysteresis
    ion_tau_s: float = 8.0            # comparable to the sweep duration,
                                      # which is what makes scan direction matter
    ion_strength: float = 0.10

    seed: int = 0


@dataclass
class _DeviceState:
    params: DeviceParams
    t_stress_h: float = 0.0
    ion_state: float = 0.0            # tracks applied voltage with a lag
    rng: np.random.Generator = field(default=None)
    _jitter: float = 1.0          # spread in initial photocurrent
    _tau_jitter: float = 1.0      # spread in long-term lifetime
    _burn_jitter: float = 1.0     # spread in burn-in depth

    def __post_init__(self):
        if self.rng is None:
            self.rng = np.random.default_rng(self.params.seed)
        # Channel-to-channel spread. Real batches vary in kinetics, not only
        # in initial performance, which is why a normalised degradation plot
        # of eight devices fans out rather than tracing one line.
        self._jitter = float(self.rng.normal(1.0, 0.04))
        self._tau_jitter = float(np.clip(self.rng.normal(1.0, 0.14), 0.6, 1.5))
        self._burn_jitter = float(np.clip(self.rng.normal(1.0, 0.25), 0.4, 1.8))


class SimulatedHAL(HAL):
    """A rig of `n_channels` minimodules under a controllable environment."""

    def __init__(
        self,
        n_channels: int = 8,
        params: DeviceParams | None = None,
        seed: int = 20260903,
        v_noise_V: float = 8e-5,
        i_noise_A: float = 3e-7,
    ):
        self._n = n_channels
        self._rng = np.random.default_rng(seed)
        base = params or DeviceParams()
        self._dev = [
            _DeviceState(
                params=DeviceParams(**{**base.__dict__, "seed": seed + i}),
                rng=np.random.default_rng(seed + i),
            )
            for i in range(n_channels)
        ]
        self._v_noise = v_noise_V
        self._i_noise = i_noise_A
        self._env = Environment(
            temperature_device_C=25.0,
            temperature_ambient_C=22.0,
            relative_humidity_pct=45.0,
            irradiance_W_m2=0.0,
        )
        self._applied_V = [0.0] * n_channels
        self._clock_s = 0.0

    # ------------------------------------------------------------ HAL API --
    @property
    def n_channels(self) -> int:
        return self._n

    @property
    def available_channels(self) -> set[str]:
        return {
            "timestamp_utc", "channel", "voltage_V", "current_A",
            "temperature_device_C", "temperature_ambient_C",
            "relative_humidity_pct", "irradiance_W_m2",
        }

    @property
    def backend_name(self) -> str:
        return "SimulatedHAL (NO HARDWARE -- all values are modelled)"

    @property
    def simulated_time(self) -> bool:
        return True

    @property
    def elapsed_s(self) -> float:
        """Simulated seconds since the backend was created."""
        return self._clock_s

    @property
    def has_characterisation_lamp(self) -> bool:
        return True

    def set_environment(self, env: Environment) -> None:
        self._env = env

    def read_environment(self) -> Environment:
        e = self._env
        return Environment(
            temperature_device_C=e.temperature_device_C + float(self._rng.normal(0, 0.15)),
            temperature_ambient_C=e.temperature_ambient_C + float(self._rng.normal(0, 0.2)),
            relative_humidity_pct=max(
                0.0, e.relative_humidity_pct + float(self._rng.normal(0, 0.6))),
            irradiance_W_m2=max(
                0.0, e.irradiance_W_m2 * (1 + float(self._rng.normal(0, 0.004)))),
        )

    def force_voltage(self, channel: int, volts: float) -> ChannelReading:
        self._applied_V[channel] = volts
        return self.measure(channel)

    def measure(self, channel: int) -> ChannelReading:
        dev = self._dev[channel]
        v = self._applied_V[channel]
        i = self._current(dev, v)
        return ChannelReading(
            channel=channel,
            voltage_V=v + float(self._rng.normal(0, self._v_noise)),
            current_A=i + float(self._rng.normal(0, self._i_noise)),
        )

    def advance(self, seconds: float) -> None:
        """Age the devices and relax the ionic state. Simulator-only."""
        self._clock_s += seconds
        hours = seconds / 3600.0
        env = self._env
        for ch, dev in enumerate(self._dev):
            if env.irradiance_W_m2 > 1.0:
                accel = self._acceleration(dev, env)
                dev.t_stress_h += hours * accel
            else:
                # dark storage still degrades, more slowly
                dev.t_stress_h += hours * 0.25 * self._acceleration(dev, env)
            tau = dev.params.ion_tau_s
            alpha = 1.0 - math.exp(-seconds / tau) if tau > 0 else 1.0
            dev.ion_state += alpha * (self._applied_V[ch] - dev.ion_state)

    # --------------------------------------------------------------- model --
    def _acceleration(self, dev: _DeviceState, env: Environment) -> float:
        p = dev.params
        t_k = env.temperature_device_C + 273.15
        ref_k = 65.0 + 273.15
        arr = math.exp((p.ea_eV * Q / KB) * (1.0 / ref_k - 1.0 / t_k))
        rh = math.exp(p.rh_accel_per_pct * max(0.0, env.relative_humidity_pct - 40.0))
        return arr * rh

    def set_irradiance(self, w_m2: float) -> None:
        """Switch the characterisation lamp for a J-V under illumination.

        Dark-storage and electrical-bias protocols age the device in the dark
        but must still be characterised under light, so the logger raises
        illumination for the sweep and restores the ageing condition after.
        """
        e = self._env
        self._env = Environment(
            temperature_device_C=e.temperature_device_C,
            temperature_ambient_C=e.temperature_ambient_C,
            relative_humidity_pct=e.relative_humidity_pct,
            irradiance_W_m2=w_m2,
        )

    def _retention(self, dev: _DeviceState) -> float:
        """Fraction of initial photocurrent still available."""
        p = dev.params
        t = max(dev.t_stress_h, 0.0)
        burn = 1.0 - (p.burn_in_frac * dev._burn_jitter) * (
            1.0 - math.exp(-t / p.burn_in_tau_h))
        longterm = math.exp(-((t / (p.long_tau_h * dev._tau_jitter)) ** p.long_beta))
        return burn * longterm

    def _current(self, dev: _DeviceState, v: float) -> float:
        """Single-diode module current at applied voltage v, in amperes."""
        p = dev.params
        env = self._env
        suns = env.irradiance_W_m2 / 1000.0

        sub_area = p.area_cm2 / p.n_subcells
        iph0 = p.jsc_mA_cm2 * 1e-3 * sub_area * dev._jitter
        iph = iph0 * suns * self._retention(dev)

        t_k = env.temperature_device_C + 273.15
        vt = p.ideality * p.n_subcells * KB * t_k / Q

        # ion migration: lag between applied and internal field shifts
        # recombination, which is what produces scan-direction hysteresis
        lag = v - dev.ion_state
        j0 = p.j0_A * math.exp(p.ion_strength * lag)

        aging_frac = dev.t_stress_h / 1000.0
        rs = p.rs_ohm * (1.0 + p.rs_growth_per_1000h * aging_frac)
        rsh = p.rsh_ohm / (1.0 + 0.8 * aging_frac)

        # solve I = Iph - I0(exp((V+I Rs)/Vt)-1) - (V+I Rs)/Rsh by iteration
        i = iph
        for _ in range(80):
            vj = v + i * rs
            try:
                diode = j0 * (math.exp(min(vj / vt, 80.0)) - 1.0)
            except OverflowError:
                diode = 1e6
            f = iph - diode - vj / rsh - i
            dfd = -(j0 / vt) * math.exp(min(vj / vt, 80.0)) * rs - rs / rsh - 1.0
            step = f / dfd
            i -= step
            if abs(step) < 1e-12:
                break
            i = max(min(i, 5.0), -5.0)
        return i

    # exposed for QA / figures only, never written to a measurement column
    def true_retention(self, channel: int) -> float:
        return self._retention(self._dev[channel])

    def stress_hours(self, channel: int) -> float:
        return self._dev[channel].t_stress_h
