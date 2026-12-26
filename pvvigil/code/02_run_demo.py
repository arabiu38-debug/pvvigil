#!/usr/bin/env python3
"""02 -- Simulated demonstration campaign.

Runs three ISOS protocols end to end through the real firmware path against
the simulated backend. This is what makes v1.0 a working release before the
board exists: the conformance engine, the tracker, the sweep routine, the
logger and the checklist exporter are all the code that will run on hardware.

  run A  ISOS-L-3  1000 h light soak at MPPT, 65 C, 50 % RH -- in tolerance
  run B  ISOS-L-3  the same run, on the SAME simulated devices (identical
                   seed), with the chamber drifting out of band. Sharing the
                   seed makes this a paired comparison: the environment is
                   the only variable, so any difference in outcome is
                   attributable to the drift and not to device spread.
  run C  ISOS-D-2  600 h dark storage at 65 C for contrast

ALL OUTPUT IS SIMULATED. No value here is a measurement.

Runtime is a few seconds. Idempotent: reruns overwrite.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "analysis")]

from pvvigil import Run, RunConfig, get_backend            # noqa: E402
from pvvigil.hal.base import Environment                    # noqa: E402
from pvvigil.hal.sim import DeviceParams                    # noqa: E402
from pvvigil.measure import MPPTConfig, SweepConfig         # noqa: E402

OUT = ROOT / "data" / "processed"
NO_SLEEP = lambda _s: None  # noqa: E731  simulated time advances via hal.advance


def env_stable(t_s: float) -> Environment:
    """Chamber holding setpoint, with realistic small ripple."""
    h = t_s / 3600.0
    return Environment(
        temperature_device_C=65.0 + 0.35 * math.sin(2 * math.pi * h / 6.0),
        temperature_ambient_C=24.0 + 0.5 * math.sin(2 * math.pi * h / 24.0),
        relative_humidity_pct=50.0 + 1.5 * math.sin(2 * math.pi * h / 8.0),
        irradiance_W_m2=1000.0,
    )


def env_drifting(t_s: float) -> Environment:
    """Chamber losing humidity control from ~300 h, as chambers do."""
    h = t_s / 3600.0
    rh = 50.0 if h < 300 else 50.0 - 0.045 * (h - 300)
    temp = 65.0 + 0.35 * math.sin(2 * math.pi * h / 6.0) + (0.004 * (h - 500) if h > 500 else 0)
    return Environment(
        temperature_device_C=temp,
        temperature_ambient_C=24.0,
        relative_humidity_pct=max(12.0, rh),
        irradiance_W_m2=1000.0,
    )


def env_dark(t_s: float) -> Environment:
    return Environment(
        temperature_device_C=65.0 + 0.3 * math.sin(2 * math.pi * (t_s / 3600.0) / 6.0),
        temperature_ambient_C=24.0,
        relative_humidity_pct=38.0,
        irradiance_W_m2=0.0,
    )


def make_run(run_id, protocol, bias, duration_h, env_fn, seed,
             jv_interval_s=86400.0, jv_lamp=None):
    hal = get_backend("sim", n_channels=8, params=DeviceParams(), seed=seed)
    cfg = RunConfig(
        run_id=run_id,
        protocol=protocol,
        bias=bias,
        duration_h=duration_h,
        sample_interval_s=900.0,
        jv_interval_s=jv_interval_s,
        jv_illumination_W_m2=jv_lamp,
        mppt=MPPTConfig(dwell_s=2.0, step_V=0.020),
        jv=SweepConfig(v_start=-0.5, v_end=8.0, step_V=0.05, dwell_s=0.050,
                       preconditioning="none"),
        operator="A. Rabiu",
        device_active_area_cm2=11.0,
        device_description=(
            "SIMULATED 11 cm2 p-i-n minimodule, 7 sub-cells in series "
            "(model only; not a fabricated device)"
        ),
    )
    run = Run(hal, cfg, OUT, sleep=NO_SLEEP)
    t0 = time.time()
    meta = run.execute(environment_fn=env_fn)
    meta["_wall_seconds"] = round(time.time() - t0, 1)
    print(f"  {run_id}: declared {meta['protocol']['declared']}, "
          f"achieved {meta['conformance']['achieved_protocol']}, "
          f"conformant={meta['conformance']['conformant']} "
          f"({meta['_wall_seconds']} s)")
    for f in meta["conformance"]["failures"]:
        print(f"      FAIL: {f}")
    for w in meta["conformance"]["warnings"]:
        print(f"      warn: {w}")
    return meta


def main() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    print("Simulated demonstration campaign (NO HARDWARE)")
    metas = {
        "runA_isos_l3_in_tolerance": make_run(
            "runA_isos_l3_in_tolerance", "ISOS-L-3", "mppt", 1000.0,
            env_stable, seed=20260903),
        "runB_isos_l3_chamber_drift": make_run(
            "runB_isos_l3_chamber_drift", "ISOS-L-3", "mppt", 1000.0,
            env_drifting, seed=20260903),   # same seed as run A: paired
        "runC_isos_d2_dark_65C": make_run(
            "runC_isos_d2_dark_65C", "ISOS-D-2", "oc", 600.0,
            env_dark, seed=20260905, jv_lamp=1000.0),
    }
    (OUT / "campaign_index.json").write_text(json.dumps(
        {k: {"protocol": v["protocol"]["declared"],
             "conformant": v["conformance"]["conformant"],
             "achieved": v["conformance"]["achieved_protocol"]}
         for k, v in metas.items()}, indent=2))
    return metas


if __name__ == "__main__":
    main()
