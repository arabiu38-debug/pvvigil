"""Run orchestration and logging.

A run is: declare a protocol, prove the rig can support it, age the devices,
characterise them on a cadence the protocol permits, and at the end judge the
conditions that were actually recorded against the declaration. The conformance
verdict is written into the run metadata, so a downgraded run stays downgraded
wherever the data travels.

Two output files per run:
  <run_id>_timeseries.csv   one row per channel per sample
  <run_id>_jv.csv           one row per J-V point, both scan directions
  <run_id>_metadata.json    declaration, conformance verdict, checklist
"""
from __future__ import annotations

import csv
import json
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
    channels: tuple[int, ...] = tuple(range(8))
    mppt: MPPTConfig = field(default_factory=MPPTConfig)
    jv: SweepConfig = field(default_factory=SweepConfig)
    # NOT_SUPPLIED is the sentinel for operator-supplied fields; see
    # pvvigil_analysis.checklist for why it is not a bracketed tag.
    operator: str = "NOT_SUPPLIED"
    device_description: str = "NOT_SUPPLIED"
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
                 sleep=time.sleep):
        self.hal = hal
        self.cfg = cfg
        self.outdir = pathlib.Path(outdir)
        self.outdir.mkdir(parents=True, exist_ok=True)
        self._sleep = sleep
        self._env_acc: dict[str, list[float]] = {}
        self._jv_times: list[float] = []
        self._trackers: dict[int, MPPTracker] = {}
        self.spec = isos.get(cfg.protocol)

    def _jv_schedule(self) -> list[float]:
        """Times in seconds at which a J-V characterisation is due."""
        total = self.cfg.duration_h * 3600.0
        times: list[float] = []
        if self.cfg.jv_schedule == "tapered":
            times = [h * 3600.0 for h in self.cfg.jv_early_hours if h * 3600.0 <= total]
        start = max(times) if times else 0.0
        t = start
        while t <= total:
            if t not in times:
                times.append(t)
            t += self.cfg.jv_interval_s
        return sorted(set(times))

    # ---------------------------------------------------------- preflight --
    def preflight(self) -> isos.ConformanceResult:
        res = isos.check_capability(
            self.cfg.protocol, self.hal.available_channels, self.cfg.bias
        )
        if self.cfg.jv_interval_s > self.spec.max_jv_interval_s:
            res.failures.append(
                f"J-V interval {self.cfg.jv_interval_s / 3600:.2f} h exceeds the "
                f"{self.spec.max_jv_interval_s / 3600:.2f} h maximum for "
                f"{self.spec.code}."
            )
            res.conformant = False
            res.achieved = None
        return res

    # --------------------------------------------------------------- run ---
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

        t = 0.0
        jv_times = self._jv_schedule()
        jv_queue = list(jv_times)
        start_wall = datetime.now(timezone.utc)

        with open(ts_path, "w", newline="") as fts, open(jv_path, "w", newline="") as fjv:
            wts = csv.DictWriter(fts, fieldnames=ts_cols)
            wjv = csv.DictWriter(fjv, fieldnames=jv_cols)
            wts.writeheader()
            wjv.writeheader()

            total_s = self.cfg.duration_h * 3600.0
            while t <= total_s:
                if environment_fn is not None:
                    self.hal.set_environment(environment_fn(t))
                env = self.hal.read_environment()
                self._accumulate_env(env)
                stamp = self._stamp(start_wall, t)

                if jv_queue and t >= jv_queue[0]:
                    while jv_queue and t >= jv_queue[0]:
                        jv_queue.pop(0)
                    self._jv_times.append(t)
                    lamp = self.cfg.jv_illumination_W_m2
                    if lamp is not None:
                        self.hal.set_irradiance(lamp)
                    for ch in self.cfg.channels:
                        res = sweep(self.hal, ch, self.cfg.jv, sleep=self._sleep)
                        for direction, pts in res["directions"].items():
                            for v, i in pts:
                                wjv.writerow({
                                    "timestamp_utc": stamp, "elapsed_h": t / 3600.0,
                                    "channel": ch, "direction": direction,
                                    "voltage_V": f"{v:.6f}", "current_A": f"{i:.9f}",
                                })
                    if lamp is not None and environment_fn is not None:
                        self.hal.set_environment(environment_fn(t))

                for ch in self.cfg.channels:
                    v, i, p = self._hold(ch)
                    wts.writerow({
                        "timestamp_utc": stamp, "elapsed_h": round(t / 3600.0, 6),
                        "channel": ch, "voltage_V": f"{v:.6f}",
                        "current_A": f"{i:.9f}", "power_W": f"{p:.9f}",
                        "bias_mode": self.cfg.bias,
                        "temperature_device_C": round(env.temperature_device_C, 3),
                        "temperature_ambient_C": round(env.temperature_ambient_C, 3),
                        "relative_humidity_pct": round(env.relative_humidity_pct, 3),
                        "irradiance_W_m2": round(env.irradiance_W_m2, 2),
                    })

                self.hal.advance(self.cfg.sample_interval_s)
                t += self.cfg.sample_interval_s

        meta = self._finalise(pre, start_wall)
        (self.outdir / f"{self.cfg.run_id}_metadata.json").write_text(
            json.dumps(meta, indent=2)
        )
        return meta

    # ------------------------------------------------------------ internals --
    def _hold(self, ch: int):
        b = self.cfg.bias
        if b == "mppt":
            if ch not in self._trackers:
                self._trackers[ch] = MPPTracker(self.cfg.mppt, v_start=5.5)
            return self._trackers[ch].update(self.hal, ch, sleep=self._sleep)
        v = {"oc": None, "sc": 0.0, "fixed_bias": self.cfg.fixed_bias_V,
             "mpp_fixed": 5.8}.get(b, 0.0)
        if b == "oc":
            # hold at open circuit by seeking zero current
            v = self._seek_oc(ch)
        r = self.hal.force_voltage(ch, v)
        return r.voltage_V, r.current_A, r.power_W

    def _seek_oc(self, ch: int, lo: float = 0.0, hi: float = 14.0) -> float:
        for _ in range(24):
            mid = 0.5 * (lo + hi)
            i = self.hal.force_voltage(ch, mid).current_A
            if i > 0:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    def _accumulate_env(self, env: Environment) -> None:
        for k, v in env.as_dict().items():
            self._env_acc.setdefault(k, []).append(v)

    @staticmethod
    def _stamp(start, t) -> str:
        from datetime import timedelta
        return (start + timedelta(seconds=t)).isoformat(timespec="seconds")

    def _env_stats(self) -> dict:
        stats: dict = {}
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
            if k == "temperature_device_C" and self.spec.temperature_C:
                sp, tol = self.spec.temperature_C
                entry["frac_out_of_band"] = round(
                    sum(1 for v in vals if abs(v - sp) > tol) / len(vals), 5
                )
            if k == "relative_humidity_pct" and self.spec.rh_percent:
                sp, tol = self.spec.rh_percent
                entry["frac_out_of_band"] = round(
                    sum(1 for v in vals if abs(v - sp) > tol) / len(vals), 5
                )
            stats[k] = entry
        gaps = [b - a for a, b in zip(self._jv_times, self._jv_times[1:])]
        stats["max_jv_interval_s"] = max(gaps) if gaps else 0.0
        return stats

    def _finalise(self, pre, start_wall) -> dict:
        env_stats = self._env_stats()
        post = isos.check_conditions(self.cfg.protocol, env_stats)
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
        if self.cfg.jv_illumination_W_m2 is not None:
            checklist["jv_characterisation_irradiance_W_m2"] = \
                self.cfg.jv_illumination_W_m2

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
            },
            "preflight": pre.as_dict(),
            "conditions": env_stats,
            "conformance": post.as_dict(),
            "reporting_checklist": checklist,
        }
