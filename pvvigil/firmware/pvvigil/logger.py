"""Run orchestration and logging.

A run is: declare a protocol, prove the rig can support it, age the devices,
characterise them on a cadence the protocol permits, and at the end judge the
conditions that were actually recorded against the declaration. The conformance
verdict is written into the run metadata, so a downgraded run stays downgraded
wherever the data travels.

Three output files per run:
  <run_id>_timeseries.csv   one row per channel per sample
  <run_id>_jv.csv           one row per J-V point, both scan directions
  <run_id>_metadata.json    declaration, conformance verdict, checklist

Timing. Every timestamp and every elapsed_h value is read from a clock, not
counted: the backend's simulated clock when it has one, otherwise
time.monotonic(). The logger waits out the remainder of each sample interval
after the measurements are done. A sample that cannot start on time because
the previous work overran is taken late and recorded at the time it was
actually taken; the slots it displaced are counted in the metadata.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone

from .hal.base import HAL, Environment
from .measure import MPPTConfig, MPPTracker, SweepConfig, sweep
from .protocols import isos

SCHEMA_VERSION = "pvvigil-run-1.0"


@dataclass
class RunConfig:
    run_id: str
    protocol: str                      # e.g. "ISOS-L-3"
    bias: str = "mppt"                 # oc | sc | mpp_fixed | mppt | fixed_bias
    duration_h: float = 1000.0
    sample_interval_s: float = 60.0
    jv_interval_s: float = 3600.0
    jv_schedule: str = "tapered"
    """'fixed' sweeps at a constant interval; 'tapered' adds dense early
    characterisation (0, 0.5, 1, 2, 4, 8, 12, 24 h) before settling into the
    fixed interval. Burn-in in perovskite devices happens on a timescale of
    hours; a constant daily cadence cannot resolve it, and a burn-in that
    cannot be resolved makes Ts80 meaningless."""
    jv_early_hours: tuple[float, ...] = (0.0, 0.5, 1.0, 2.0, 4.0, 8.0, 12.0, 24.0)
    fixed_bias_V: float = 0.0
    jv_illumination_W_m2: float | None = None
    """Illumination to apply for J-V characterisation only.

    Dark-storage (ISOS-D) and electrical-bias (ISOS-V) protocols age devices
    without light, but a J-V measured in the dark carries no power and no
    lifetime metric can be computed from it. Setting this raises the
    characterisation lamp for the sweep and restores the ageing condition
    afterwards. The value is recorded in the run metadata because it is part
    of how the reported performance was obtained."""
    temperature_setpoint_C: float | None = None
    """For protocols run at 65 or 85 C: which one. None means 65 C."""
    oc_step_V: float = 0.05
    """Step used to track Voc when holding at open circuit. Each probe stays
    within one step of the previous Voc, so the device is never driven far
    into forward bias."""
    channels: tuple[int, ...] = tuple(range(8))
    mppt: MPPTConfig = field(default_factory=MPPTConfig)
    jv: SweepConfig = field(default_factory=SweepConfig)
    # NOT_SUPPLIED is the sentinel for operator-supplied fields; see
    # pvvigil_analysis.checklist for why it is not a bracketed tag.
    operator: str = "NOT_SUPPLIED"
    device_description: str = "NOT_SUPPLIED"
    device_active_area_cm2: float | None = None
    """Operator-supplied. When given, initial PCE and Jsc can be reported."""
    notes: str = ""

    def as_metadata(self) -> dict:
        d = asdict(self)
        d["mppt"] = self.mppt.as_metadata()
        d["jv"] = self.jv.as_metadata()
        d["channels"] = list(self.channels)
        return d


class ConformanceError(RuntimeError):
    """Raised when the rig cannot support the declared protocol."""


class Run:
    def __init__(self, hal: HAL, cfg: RunConfig, outdir: pathlib.Path,
                 sleep=None, clock=None):
        """`sleep` and `clock` default to the backend's own notion of time.

        A simulated backend keeps simulated time: nothing really sleeps and
        the clock is the simulator's. Real hardware uses time.sleep and
        time.monotonic.
        """
        self.hal = hal
        self.cfg = cfg
        self.outdir = pathlib.Path(outdir)
        self.outdir.mkdir(parents=True, exist_ok=True)
        simulated = bool(getattr(hal, "simulated_time", False))
        if sleep is None:
            sleep = (lambda _s: None) if simulated else time.sleep
        if clock is None:
            clock = (lambda: hal.elapsed_s) if simulated else time.monotonic
        self._sleep = sleep
        self._clock = clock
        self._clock_kind = "simulated" if simulated else "monotonic"
        self._t0 = 0.0
        self._env_acc: dict[str, list[float]] = {}
        self._jv_times: list[float] = []
        self._trackers: dict[int, MPPTracker] = {}
        self._vmp: dict[int, float] = {}
        self._voc: dict[int, float] = {}
        self._timing = {"n_samples": 0, "n_slots_missed": 0, "max_sample_gap_s": 0.0}
        self.spec = isos.get(cfg.protocol)

    # ----------------------------------------------------------- schedule --
    def _sweep_due(self, now: float, last: float | None, early: list[float]) -> bool:
        """Whether a J-V characterisation must run at the sample taken at `now`.

        Always at the first sample; at each early (tapered) time once it has
        passed; and whenever waiting for the next sample would let the gap
        since the last sweep exceed `jv_interval_s`. The last rule is what
        keeps every gap within the interval even when the sample interval
        does not divide it.
        """
        if last is None:
            return True
        if early and now >= early[0] - 1e-9:
            return True
        return now + self.cfg.sample_interval_s - last > self.cfg.jv_interval_s + 1e-9

    def _early_times(self) -> list[float]:
        if self.cfg.jv_schedule != "tapered":
            return []
        total = self.cfg.duration_h * 3600.0
        return sorted(h * 3600.0 for h in self.cfg.jv_early_hours if h * 3600.0 <= total)

    def _jv_schedule(self) -> list[float]:
        """Planned characterisation times in seconds, assuming no sample runs late."""
        total = self.cfg.duration_h * 3600.0
        si = self.cfg.sample_interval_s
        early = self._early_times()
        times: list[float] = []
        last = None
        for k in range(int(math.floor(total / si + 1e-9)) + 1):
            now = k * si
            if self._sweep_due(now, last, early):
                times.append(now)
                last = now
                while early and now >= early[0] - 1e-9:
                    early.pop(0)
        return times

    # ---------------------------------------------------------- preflight --
    def preflight(self) -> isos.ConformanceResult:
        cfg = self.cfg
        res = isos.check_capability(
            cfg.protocol, self.hal.available_channels, cfg.bias,
            cfg.temperature_setpoint_C,
        )

        def fail(msg: str) -> None:
            res.failures.append(msg)
            res.conformant = False
            res.achieved = None

        if cfg.jv_interval_s > self.spec.max_jv_interval_s:
            fail(
                f"J-V interval {cfg.jv_interval_s / 3600:.2f} h exceeds the "
                f"{self.spec.max_jv_interval_s / 3600:.2f} h maximum for "
                f"{self.spec.code}."
            )
        if set(cfg.jv.directions) != {"forward", "reverse"}:
            fail("J-V sweeps must store both scan directions; a one-direction "
                 "J-V on a hysteretic device is not interpretable.")
        if cfg.jv_illumination_W_m2 is not None:
            if self.spec.light:
                fail(f"{self.spec.code} is an illuminated protocol; a separate "
                     "characterisation lamp (jv_illumination_W_m2) is only "
                     "supported for dark protocols.")
            if not getattr(self.hal, "has_characterisation_lamp", False):
                fail("jv_illumination_W_m2 is set but this backend cannot switch "
                     "a characterisation lamp.")
        elif not self.spec.light:
            res.warnings.append(
                "Dark protocol without jv_illumination_W_m2: J-V sweeps will be "
                "taken in the dark and lifetime metrics will be undefined."
            )
        if self.spec.family == "V" and cfg.bias == "fixed_bias" and cfg.fixed_bias_V == 0.0:
            fail(f"{self.spec.code} is an electrical-bias protocol, but "
                 "fixed_bias_V is 0 V.")
        return res

    # --------------------------------------------------------------- run ---
    def _now(self) -> float:
        return self._clock() - self._t0

    def _wait(self, seconds: float) -> None:
        if seconds > 0:
            self._sleep(seconds)
            self.hal.advance(seconds)

    def execute(self, environment_fn=None) -> dict:
        pre = self.preflight()
        if not pre.conformant:
            raise ConformanceError(
                f"Rig cannot support {self.cfg.protocol}:\n  - "
                + "\n  - ".join(pre.failures)
            )

        ts_path = self.outdir / f"{self.cfg.run_id}_timeseries.csv"
        jv_path = self.outdir / f"{self.cfg.run_id}_jv.csv"

        ts_cols = [
            "timestamp_utc", "elapsed_h", "channel", "voltage_V", "current_A",
            "power_W", "bias_mode", "temperature_device_C",
            "temperature_ambient_C", "relative_humidity_pct", "irradiance_W_m2",
        ]
        jv_cols = [
            "timestamp_utc", "elapsed_h", "channel", "direction",
            "voltage_V", "current_A",
        ]

        si = self.cfg.sample_interval_s
        total_s = self.cfg.duration_h * 3600.0
        early = self._early_times()
        last_sweep: float | None = None
        last_sample: float | None = None
        self._t0 = self._clock()
        start_wall = datetime.now(timezone.utc)

        with open(ts_path, "w", newline="") as fts, open(jv_path, "w", newline="") as fjv:
            wts = csv.DictWriter(fts, fieldnames=ts_cols)
            wjv = csv.DictWriter(fjv, fieldnames=jv_cols)
            wts.writeheader()
            wjv.writeheader()

            while True:
                now = self._now()
                if now > total_s + 1e-6:
                    break
                if environment_fn is not None:
                    self.hal.set_environment(environment_fn(now))
                env = self.hal.read_environment()
                self._accumulate_env(env)
                self._timing["n_samples"] += 1
                if last_sample is not None:
                    self._timing["max_sample_gap_s"] = max(
                        self._timing["max_sample_gap_s"], now - last_sample)
                last_sample = now

                if self._sweep_due(now, last_sweep, early):
                    last_sweep = now
                    while early and now >= early[0] - 1e-9:
                        early.pop(0)
                    self._jv_times.append(now)
                    self._characterise(wjv, start_wall, now, environment_fn)

                for ch in self.cfg.channels:
                    v, i, p = self._hold(ch)
                    t_row = self._now()
                    wts.writerow({
                        "timestamp_utc": self._stamp(start_wall, t_row),
                        "elapsed_h": round(t_row / 3600.0, 6),
                        "channel": ch, "voltage_V": f"{v:.6f}",
                        "current_A": f"{i:.9f}", "power_W": f"{p:.9f}",
                        "bias_mode": self.cfg.bias,
                        "temperature_device_C": round(env.temperature_device_C, 3),
                        "temperature_ambient_C": round(env.temperature_ambient_C, 3),
                        "relative_humidity_pct": round(env.relative_humidity_pct, 3),
                        "irradiance_W_m2": round(env.irradiance_W_m2, 2),
                    })

                # next sample: the first slot on the grid after the work just done
                done = self._now()
                k_next = int(math.floor(done / si + 1e-9)) + 1
                k_planned = int(math.floor(now / si + 1e-9)) + 1
                self._timing["n_slots_missed"] += max(0, k_next - k_planned)
                target = k_next * si
                if target > total_s + 1e-6:
                    break
                self._wait(target - self._now())

        meta = self._finalise(pre, start_wall)
        (self.outdir / f"{self.cfg.run_id}_metadata.json").write_text(
            json.dumps(meta, indent=2)
        )
        return meta

    # ------------------------------------------------------------ internals --
    def _characterise(self, wjv, start_wall, now, environment_fn) -> None:
        lamp = self.cfg.jv_illumination_W_m2
        if lamp is not None:
            self.hal.set_irradiance(lamp)
        try:
            for ch in self.cfg.channels:
                t_sweep = self._now()
                stamp = self._stamp(start_wall, t_sweep)
                res = sweep(self.hal, ch, self.cfg.jv, sleep=self._sleep)
                for direction, pts in res["directions"].items():
                    for v, i in pts:
                        wjv.writerow({
                            "timestamp_utc": stamp,
                            "elapsed_h": round(t_sweep / 3600.0, 6),
                            "channel": ch, "direction": direction,
                            "voltage_V": f"{v:.6f}", "current_A": f"{i:.9f}",
                        })
                params = res.get("reverse") or res.get("forward") or {}
                if params.get("pce_proxy_W", 0.0) > 0:
                    self._vmp[ch] = params["vmp_V"]
                    self._voc[ch] = params["voc_V"]
                if ch in self._trackers:
                    self._trackers[ch].reset_history()
        finally:
            if lamp is not None:
                # Always restore the ageing condition, with or without an
                # environment function: a dark protocol must not go on
                # ageing under the characterisation lamp.
                if environment_fn is not None:
                    self.hal.set_environment(environment_fn(now))
                self.hal.set_irradiance(0.0)

    def _hold(self, ch: int):
        b = self.cfg.bias
        if b == "mppt":
            if ch not in self._trackers:
                # seed from the maximum power point of the first J-V sweep
                v0 = self._vmp.get(ch, 0.5 * (self.cfg.mppt.v_min + self.cfg.mppt.v_max))
                self._trackers[ch] = MPPTracker(self.cfg.mppt, v_start=v0)
            return self._trackers[ch].update(self.hal, ch, sleep=self._sleep)
        if b == "oc":
            r = self._track_oc(ch)
        elif b == "mpp_fixed":
            # held at the MPP voltage of the most recent J-V sweep
            r = self.hal.force_voltage(ch, self._vmp.get(ch, 0.0))
        elif b == "fixed_bias":
            r = self.hal.force_voltage(ch, self.cfg.fixed_bias_V)
        else:  # "sc"
            r = self.hal.force_voltage(ch, 0.0)
        return r.voltage_V, r.current_A, r.power_W

    def _track_oc(self, ch: int):
        """Hold at open circuit by tracking Voc in small steps.

        Starts from the last known Voc (from the previous sample or sweep) and
        steps towards the zero crossing, then bisects inside the final step.
        Every probe is within one step of Voc, so the forward current forced
        through the device stays small.
        """
        step = self.cfg.oc_step_V
        vmin, vmax = self.cfg.mppt.v_min, self.cfg.mppt.v_max
        dwell = self.cfg.jv.dwell_s

        def probe(x: float) -> float:
            self.hal.force_voltage(ch, x)
            self._wait(dwell)
            return self.hal.measure(ch).current_A

        v = min(vmax, max(vmin, self._voc.get(ch, 0.0)))
        i = probe(v)
        lo = hi = v
        if i > 0:                       # below Voc: step up
            while i > 0 and v < vmax:
                lo = v
                v = min(vmax, v + step)
                i = probe(v)
            hi = v
        else:                           # at or above Voc: step down
            while i <= 0 and v > vmin:
                hi = v
                v = max(vmin, v - step)
                i = probe(v)
            lo = v
        for _ in range(6):
            if hi - lo < 1e-4:
                break
            mid = 0.5 * (lo + hi)
            if probe(mid) > 0:
                lo = mid
            else:
                hi = mid
        voc = 0.5 * (lo + hi)
        self._voc[ch] = voc
        return self.hal.force_voltage(ch, voc)

    def _accumulate_env(self, env: Environment) -> None:
        for k, v in env.as_dict().items():
            self._env_acc.setdefault(k, []).append(v)

    @staticmethod
    def _stamp(start, t) -> str:
        from datetime import timedelta
        return (start + timedelta(seconds=t)).isoformat(timespec="seconds")

    def _bands(self, kind: str) -> set[tuple[float, float]]:
        """(setpoint, tolerance) pairs any level of this family judges `kind` by."""
        out: set[tuple[float, float]] = set()
        for spec in isos.REGISTRY.values():
            if spec.family != self.spec.family:
                continue
            if kind == "temperature" and spec.temperature_C:
                tol = spec.temperature_C[1]
                for sp in (spec.allowed_setpoints_C or (spec.temperature_C[0],)):
                    out.add((sp, tol))
            if kind == "rh" and spec.rh_percent:
                out.add(spec.rh_percent)
        return out

    def _env_stats(self) -> dict:
        stats: dict = {}
        setpoint = isos.resolve_setpoint(self.spec, self.cfg.temperature_setpoint_C)
        for k, vals in self._env_acc.items():
            if not vals:
                continue
            mean = sum(vals) / len(vals)
            entry = {
                "mean": round(mean, 3),
                "min": round(min(vals), 3),
                "max": round(max(vals), 3),
                "n": len(vals),
            }
            bands = (self._bands("temperature") if k == "temperature_device_C"
                     else self._bands("rh") if k == "relative_humidity_pct" else set())
            if bands:
                by_sp = {
                    f"{sp:g}+/-{tol:g}": round(
                        sum(1 for v in vals if abs(v - sp) > tol) / len(vals), 5)
                    for sp, tol in sorted(bands)
                }
                entry["frac_out_of_band_by_setpoint"] = by_sp
                own = None
                if k == "temperature_device_C" and self.spec.temperature_C:
                    own = (setpoint, self.spec.temperature_C[1])
                if k == "relative_humidity_pct" and self.spec.rh_percent:
                    own = self.spec.rh_percent
                if own is not None:
                    entry["frac_out_of_band"] = by_sp[f"{own[0]:g}+/-{own[1]:g}"]
            if k == "irradiance_W_m2":
                entry["frac_lit"] = round(
                    sum(1 for v in vals if v > isos.LIGHT_ON_W_M2) / len(vals), 5)
            if k == "temperature_device_C" and self.spec.cycle_range_C:
                entry["n_cycles"] = self._count_cycles(vals)
            stats[k] = entry
        gaps = [b - a for a, b in zip(self._jv_times, self._jv_times[1:])]
        stats["max_jv_interval_s"] = round(max(gaps), 3) if gaps else 0.0
        return stats

    def _count_cycles(self, vals: list[float]) -> int:
        """Completed low -> high -> low excursions of the device temperature."""
        low, high = self.spec.cycle_range_C
        if self.spec.allowed_setpoints_C:
            high = isos.resolve_setpoint(self.spec, self.cfg.temperature_setpoint_C)
        lo_lim = isos.CYCLE_ROOM_TEMP_MAX_C if low is None else low + isos.CYCLE_END_TOLERANCE_C
        hi_lim = high - isos.CYCLE_END_TOLERANCE_C
        state, cycles = None, 0
        for v in vals:
            if v <= lo_lim:
                if state == "high":
                    cycles += 1
                state = "low"
            elif v >= hi_lim and state == "low":
                state = "high"
        return cycles

    def _finalise(self, pre, start_wall) -> dict:
        env_stats = self._env_stats()
        post = isos.check_conditions(self.cfg.protocol, env_stats,
                                     self.cfg.temperature_setpoint_C)
        checklist = {
            f: "NOT_SUPPLIED" for f in isos.checklist_fields(self.cfg.protocol)
        }
        # fields the instrument can fill in for itself
        checklist["mppt_algorithm"] = self.cfg.mppt.algorithm
        checklist["mppt_hardware"] = self.hal.backend_name
        checklist["mppt_dwell_s"] = self.cfg.mppt.dwell_s
        checklist["jv_scan_rate_V_per_s"] = self.cfg.jv.as_metadata()["scan_rate_V_per_s"]
        checklist["jv_scan_directions"] = list(self.cfg.jv.directions)
        checklist["jv_dwell_s"] = self.cfg.jv.dwell_s
        checklist["preconditioning"] = self.cfg.jv.preconditioning
        checklist["bias_condition"] = self.cfg.bias
        checklist["n_devices"] = len(self.cfg.channels)
        if self.cfg.device_active_area_cm2 is not None:
            checklist["device_active_area_cm2"] = self.cfg.device_active_area_cm2
        if self.cfg.jv_illumination_W_m2 is not None:
            checklist["jv_characterisation_irradiance_W_m2"] = \
                self.cfg.jv_illumination_W_m2
        setpoint = isos.resolve_setpoint(self.spec, self.cfg.temperature_setpoint_C)

        timing = dict(self._timing)
        timing["clock"] = self._clock_kind
        timing["max_sample_gap_s"] = round(timing["max_sample_gap_s"], 3)
        timing["sample_interval_s"] = self.cfg.sample_interval_s
        timing["elapsed_s"] = round(self._now(), 3)

        return {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.cfg.run_id,
            "started_utc": start_wall.isoformat(timespec="seconds"),
            "backend": self.hal.backend_name,
            "simulated": "Simulated" in self.hal.backend_name,
            "config": self.cfg.as_metadata(),
            "protocol": {
                "declared": self.spec.code,
                "description": self.spec.description,
                "level": self.spec.level,
                "family": self.spec.family,
                "temperature_setpoint_C": setpoint,
            },
            "preflight": pre.as_dict(),
            "timing": timing,
            "conditions": env_stats,
            "conformance": post.as_dict(),
            "reporting_checklist": checklist,
        }
