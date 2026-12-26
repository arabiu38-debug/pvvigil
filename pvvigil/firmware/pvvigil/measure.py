"""Measurement routines: hysteresis-aware MPPT and bidirectional J-V sweeps.

The consensus statement warns that a naive perturb-and-observe tracker can be
suboptimal on hysteretic perovskite devices, because the device response to a
voltage perturbation has a slow ionic component: sample too soon and the
tracker reads a transient rather than a steady state, and walks the wrong way.
It also requires that whenever MPPT is used, the algorithm and the hardware be
reported. Both requirements are handled here -- the dwell is explicit and
configurable, and `MPPTConfig.as_metadata()` emits exactly what has to be
reported.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, asdict

from .hal.base import HAL


@dataclass
class MPPTConfig:
    """Parameters of the tracker. All of this lands in the run metadata."""

    algorithm: str = "perturb_and_observe_dwelled"
    step_V: float = 0.020
    dwell_s: float = 2.0          # Author-reviewed default. Chosen to exceed
                                  # the ionic settling time of typical p-i-n
                                  # perovskite stacks. It has NOT been fitted
                                  # to a measured settling time; when the
                                  # settling time of the stack under test is
                                  # known, set it explicitly. The value used
                                  # is always written to the run metadata.
    min_step_V: float = 0.002
    max_step_V: float = 0.100
    adaptive: bool = True
    reversal_confirmations: int = 2   # require N consecutive worse readings
                                      # before reversing, so ionic transients
                                      # do not flip the direction
    v_min: float = 0.0
    v_max: float = 14.0

    def as_metadata(self) -> dict:
        d = asdict(self)
        d["implementation"] = "pvvigil.measure.MPPTracker"
        return d


class MPPTracker:
    """One tracker per channel; holds its own state between calls."""

    def __init__(self, config: MPPTConfig, v_start: float):
        self.cfg = config
        self.v = v_start
        self.step = config.step_V
        self.direction = 1
        self._last_p: float | None = None
        self._worse_count = 0

    def reset_history(self) -> None:
        """Forget the last power reading, e.g. after a J-V sweep has disturbed
        the device, so the next comparison does not trigger a false reversal."""
        self._last_p = None
        self._worse_count = 0

    def update(self, hal: HAL, channel: int, sleep=time.sleep) -> tuple[float, float, float]:
        """Apply the current setpoint, dwell, measure, then decide the next step.

        Returns (voltage, current, power) as actually measured.
        """
        hal.force_voltage(channel, self.v)
        sleep(self.cfg.dwell_s)
        hal.advance(self.cfg.dwell_s)
        r = hal.measure(channel)
        p = r.power_W

        if self._last_p is not None:
            if p < self._last_p:
                self._worse_count += 1
                if self._worse_count >= self.cfg.reversal_confirmations:
                    self.direction *= -1
                    self._worse_count = 0
                    if self.cfg.adaptive:
                        self.step = max(self.cfg.min_step_V, self.step * 0.7)
            else:
                self._worse_count = 0
                if self.cfg.adaptive:
                    self.step = min(self.cfg.max_step_V, self.step * 1.1)

        self._last_p = p
        self.v = min(self.cfg.v_max,
                     max(self.cfg.v_min, self.v + self.direction * self.step))
        return r.voltage_V, r.current_A, p


@dataclass
class SweepConfig:
    """J-V sweep parameters. Both directions are always stored."""

    v_start: float = -0.5
    v_end: float = 8.0
    step_V: float = 0.02
    dwell_s: float = 0.050        # >> the 2 us settling the SPICE deck shows,
                                  # so the limit is device physics, not the
                                  # instrument
    directions: tuple[str, ...] = ("forward", "reverse")
    preconditioning: str = "none"
    precondition_s: float = 0.0
    precondition_V: float = 0.0

    def as_metadata(self) -> dict:
        d = asdict(self)
        # dwell_s == 0 only happens in tests and in dry runs; a scan rate is
        # then undefined rather than infinite, and must be reported as such
        d["scan_rate_V_per_s"] = (
            round(self.step_V / self.dwell_s, 4) if self.dwell_s > 0 else None
        )
        return d


def sweep(hal: HAL, channel: int, cfg: SweepConfig, sleep=time.sleep) -> dict:
    """Run a bidirectional J-V sweep. Returns raw points plus derived params."""
    if cfg.preconditioning != "none" and cfg.precondition_s > 0:
        hal.force_voltage(channel, cfg.precondition_V)
        sleep(cfg.precondition_s)
        hal.advance(cfg.precondition_s)

    out: dict = {"directions": {}, "config": cfg.as_metadata()}
    n = int(round((cfg.v_end - cfg.v_start) / cfg.step_V)) + 1

    for direction in cfg.directions:
        vs = [cfg.v_start + i * cfg.step_V for i in range(n)]
        if direction == "reverse":
            vs = list(reversed(vs))
        pts = []
        for v in vs:
            hal.force_voltage(channel, v)
            sleep(cfg.dwell_s)
            hal.advance(cfg.dwell_s)
            r = hal.measure(channel)
            pts.append((r.voltage_V, r.current_A))
        out["directions"][direction] = pts
        out[direction] = extract_params(pts)

    if len(cfg.directions) == 2:
        pf = out["forward"]["pce_proxy_W"]
        pr = out["reverse"]["pce_proxy_W"]
        denom = max(pf, pr)
        out["hysteresis_index"] = round((pr - pf) / denom, 5) if denom > 0 else None
    return out


def extract_params(points: list[tuple[float, float]]) -> dict:
    """Voc, Isc, MPP and FF from a set of (V, I) points.

    Voc is linearly interpolated at the zero crossing rather than taken as the
    nearest sample, which otherwise biases Voc by up to one step.
    """
    pts = sorted(points, key=lambda p: p[0])
    vs = [p[0] for p in pts]
    is_ = [p[1] for p in pts]

    # Isc: interpolate current at V = 0
    isc = _interp(vs, is_, 0.0)

    # Voc: interpolate voltage at I = 0 on the first sign change
    voc = None
    for k in range(len(pts) - 1):
        if is_[k] > 0 >= is_[k + 1]:
            f = is_[k] / (is_[k] - is_[k + 1])
            voc = vs[k] + f * (vs[k + 1] - vs[k])
            break
    if voc is None:
        voc = max(vs)

    powers = [v * i for v, i in pts]
    pmax = max(powers)
    j = powers.index(pmax)
    ff = (pmax / (voc * isc)) if (voc and isc and voc * isc > 0) else None

    return {
        "voc_V": round(voc, 5),
        "isc_A": round(isc, 8),
        "vmp_V": round(vs[j], 5),
        "imp_A": round(is_[j], 8),
        "pce_proxy_W": round(max(pmax, 0.0), 8),
        "fill_factor": round(ff, 5) if ff and 0 < ff < 1 else None,
    }


def _interp(xs: list[float], ys: list[float], x0: float) -> float:
    for k in range(len(xs) - 1):
        if xs[k] <= x0 <= xs[k + 1]:
            if xs[k + 1] == xs[k]:
                return ys[k]
            f = (x0 - xs[k]) / (xs[k + 1] - xs[k])
            return ys[k] + f * (ys[k + 1] - ys[k])
    return ys[0] if x0 < xs[0] else ys[-1]
