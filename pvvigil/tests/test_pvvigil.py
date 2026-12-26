"""Tests for pvvigil.

These are analytic where possible: a test that only checks the code agrees
with itself is worth little, so the metric tests build series with a known
closed-form answer and check the recovered value against it.

Run:  python -m pytest tests/ -q
"""
from __future__ import annotations

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "analysis")]

from pvvigil import Run, RunConfig, get_backend                      # noqa: E402
from pvvigil.hal.base import Environment                              # noqa: E402
from pvvigil.logger import ConformanceError                           # noqa: E402
from pvvigil.measure import MPPTConfig, SweepConfig, extract_params, sweep  # noqa: E402
from pvvigil.protocols import isos                                    # noqa: E402
from pvvigil_analysis import checklist as cl                          # noqa: E402
from pvvigil_analysis import metrics as mx                            # noqa: E402

NO_SLEEP = lambda _s: None  # noqa: E731


# ------------------------------------------------------------ registry ----
def test_registry_is_complete():
    """Six families at three sophistication levels each."""
    assert len(isos.REGISTRY) == 18
    for fam in ("D", "L", "T", "O", "LC", "V"):
        for lvl in (1, 2, 3):
            assert f"ISOS-{fam}-{lvl}" in isos.REGISTRY


def test_level_3_requires_more_than_level_1():
    for fam in ("D", "L", "O", "LC", "V"):
        lo = isos.get(f"ISOS-{fam}-1")
        hi = isos.get(f"ISOS-{fam}-3")
        assert set(lo.required_channels) <= set(hi.required_channels), fam


def test_unknown_protocol_raises_with_a_useful_message():
    with pytest.raises(KeyError) as e:
        isos.get("ISOS-Q-9")
    assert "ISOS-L-3" in str(e.value)


# --------------------------------------------------------- conformance ----
def test_mppt_mandatory_at_l3():
    rig = set(isos.get("ISOS-L-3").required_channels)
    bad = isos.check_capability("ISOS-L-3", rig, "oc")
    assert not bad.conformant
    assert any("MPPT" in f for f in bad.failures)
    good = isos.check_capability("ISOS-L-3", rig, "mppt")
    assert good.conformant


def test_missing_humidity_sensor_blocks_l3():
    rig = set(isos.get("ISOS-L-3").required_channels) - {"relative_humidity_pct"}
    res = isos.check_capability("ISOS-L-3", rig, "mppt")
    assert not res.conformant
    assert any("RH" in f or "humidity" in f for f in res.failures)


def test_out_of_band_humidity_downgrades_l3_to_l2():
    stats = {
        "temperature_device_C": {"mean": 65.0, "frac_out_of_band": 0.0},
        "relative_humidity_pct": {"mean": 20.0, "frac_out_of_band": 0.9},
        "max_jv_interval_s": 3600.0,
    }
    res = isos.check_conditions("ISOS-L-3", stats)
    assert not res.conformant
    assert res.achieved == "ISOS-L-2"


def test_conformant_run_is_not_downgraded():
    stats = {
        "temperature_device_C": {"mean": 65.0, "frac_out_of_band": 0.0},
        "relative_humidity_pct": {"mean": 50.0, "frac_out_of_band": 0.0},
        "max_jv_interval_s": 3600.0,
    }
    assert isos.check_conditions("ISOS-L-3", stats).achieved == "ISOS-L-3"


def test_temperature_excursion_beyond_five_percent_fails():
    stats = {
        "temperature_device_C": {"mean": 65.0, "frac_out_of_band": 0.12},
        "relative_humidity_pct": {"mean": 50.0, "frac_out_of_band": 0.0},
        "max_jv_interval_s": 3600.0,
    }
    assert not isos.check_conditions("ISOS-L-3", stats).conformant


def test_run_refuses_to_start_when_rig_cannot_support_protocol():
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-L-3", bias="oc",
                    duration_h=1.0, channels=(0,))
    with pytest.raises(ConformanceError):
        Run(hal, cfg, ROOT / "data" / "processed" / "_test", sleep=NO_SLEEP).execute()


def test_too_slow_jv_cadence_is_rejected_at_preflight():
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-O-3", bias="mppt",
                    duration_h=1.0, jv_interval_s=86400.0, channels=(0,))
    res = Run(hal, cfg, ROOT / "data" / "processed" / "_test", sleep=NO_SLEEP).preflight()
    assert not res.conformant
    assert any("interval" in f for f in res.failures)


# ------------------------------------------------------------ extraction --
def test_extract_params_on_an_analytic_ideal_diode():
    """Closed-form check: Voc must satisfy Iph = I0 (exp(Voc/Vt) - 1)."""
    iph, i0, vt = 0.030, 1e-12, 0.30
    voc_true = vt * math.log(iph / i0 + 1.0)
    vs = np.linspace(0.0, voc_true * 1.05, 900)
    cur = iph - i0 * (np.exp(vs / vt) - 1.0)
    p = extract_params(list(zip(vs, cur)))
    assert p["voc_V"] == pytest.approx(voc_true, rel=1e-3)
    assert p["isc_A"] == pytest.approx(iph, rel=1e-6)
    assert 0.7 < p["fill_factor"] < 0.95


def test_voc_is_interpolated_not_snapped_to_the_grid():
    """A coarse grid must not bias Voc by a whole step."""
    vs = [0.0, 1.0, 2.0, 3.0]
    cur = [0.03, 0.02, 0.01, -0.01]   # zero crossing at V = 2.5
    assert extract_params(list(zip(vs, cur)))["voc_V"] == pytest.approx(2.5, abs=1e-9)


def test_sweep_stores_both_directions():
    hal = get_backend("sim", n_channels=1)
    hal.set_environment(Environment(65.0, 24.0, 50.0, 1000.0))
    res = sweep(hal, 0, SweepConfig(v_start=0.0, v_end=8.0, step_V=0.2,
                                    dwell_s=0.01), sleep=NO_SLEEP)
    assert set(res["directions"]) == {"forward", "reverse"}
    assert res["hysteresis_index"] is not None


def test_scan_rate_is_derived_not_asserted():
    cfg = SweepConfig(step_V=0.02, dwell_s=0.05)
    assert cfg.as_metadata()["scan_rate_V_per_s"] == pytest.approx(0.4)


# ---------------------------------------------------------------- MPPT ----
def test_mppt_finds_the_maximum_power_point():
    hal = get_backend("sim", n_channels=1)
    hal.set_environment(Environment(25.0, 24.0, 40.0, 1000.0))
    ref = extract_params([(v, hal.force_voltage(0, v).current_A)
                          for v in np.arange(0.0, 9.0, 0.02)])
    from pvvigil.measure import MPPTracker
    trk = MPPTracker(MPPTConfig(dwell_s=0.0, step_V=0.05), v_start=4.0)
    best = 0.0
    for _ in range(400):
        _, _, p = trk.update(hal, 0, sleep=NO_SLEEP)
        best = max(best, p)
    assert best >= 0.97 * ref["pce_proxy_W"]


def test_mppt_metadata_reports_algorithm_and_dwell():
    """The consensus statement requires the algorithm and hardware be reported."""
    md = MPPTConfig().as_metadata()
    assert md["algorithm"] and md["dwell_s"] > 0 and md["implementation"]


# ------------------------------------------------------------- metrics ----
def test_t80_recovers_a_known_exponential():
    tau = 500.0
    t = np.linspace(0, 3000, 600)
    p = 100.0 * np.exp(-t / tau)
    expected = -tau * math.log(0.8)
    assert mx.compute_metrics(t, p)["T80"]["value_h"] == pytest.approx(expected, rel=2e-3)


def test_t80_reports_a_reason_when_not_reached():
    t = np.linspace(0, 100, 60)
    r = mx.compute_metrics(t, 100.0 * np.exp(-t / 100000.0))["T80"]
    assert r["value_h"] is None and "remaining" in r["reason"]


def test_extrapolated_t80_is_flagged_as_extrapolated():
    t = np.linspace(1, 200, 200)
    p = 100.0 * np.exp(-((t / 5000.0) ** 0.8))
    r = mx.compute_metrics(t, p)["T80_extrapolated"]
    assert r["extrapolated"] and r["value_h"] > 200 and "stretched" in r["model"]


def test_burn_in_is_found_in_a_two_phase_decay():
    t = np.linspace(0, 1000, 500)
    p = 100.0 * (1 - 0.10 * (1 - np.exp(-t / 20.0))) * np.exp(-t / 8000.0)
    bi, reason = mx.find_burn_in(t, p)
    assert bi is not None and reason == "ok"
    assert 20.0 < bi < 200.0


def test_burn_in_refuses_a_break_point_past_half_the_run():
    t = np.linspace(0, 1000, 60)
    p = 100.0 * np.exp(-((t / 900.0) ** 1.6))   # decay accelerates, flattens late
    bi, reason = mx.find_burn_in(t, p)
    assert bi is None or bi <= 500.0
    if bi is None:
        assert "burn-in" in reason


def test_zero_initial_performance_explains_itself():
    t = np.linspace(0, 100, 40)
    r = mx.compute_metrics(t, np.zeros_like(t))
    assert r["T80"]["value_h"] is None
    assert "illumination" in r["T80"]["reason"]


def test_hysteresis_index_sign_convention():
    assert mx.hysteresis_index(1.0, 0.9) > 0     # reverse better than forward
    assert mx.hysteresis_index(0.9, 1.0) < 0
    assert mx.hysteresis_index(0.0, 0.0) is None


# ----------------------------------------------------------- checklist ----
def test_checklist_marks_operator_fields_as_missing():
    fields = isos.checklist_fields("ISOS-L-3")
    chk = {f: cl.UNFILLED for f in fields}
    chk["mppt_algorithm"] = "perturb_and_observe_dwelled"
    c = cl.completeness(chk)
    assert c["fields_missing"] == len(fields) - 1
    assert "device_architecture" in c["missing_fields"]


def test_l3_checklist_demands_mppt_reporting_fields():
    f = isos.checklist_fields("ISOS-L-3")
    for required in ("mppt_algorithm", "mppt_hardware", "mppt_dwell_s"):
        assert required in f


def test_simulated_runs_are_labelled_as_simulated():
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="tsim", protocol="ISOS-L-1", bias="mppt",
                    duration_h=0.05, sample_interval_s=900.0,
                    jv_interval_s=86400.0, channels=(0,),
                    jv=SweepConfig(v_start=0.0, v_end=8.0, step_V=0.5, dwell_s=0.0))
    out = ROOT / "data" / "processed" / "_test"
    meta = Run(hal, cfg, out, sleep=NO_SLEEP).execute(
        environment_fn=lambda _t: Environment(30.0, 24.0, 40.0, 1000.0))
    assert meta["simulated"] is True
    assert cl.build(meta)["data_origin"].startswith("SIMULATED")


# ------------------------------------------------------------- schedule ---
def test_tapered_schedule_resolves_burn_in():
    """A tapered schedule must place several sweeps inside the first day."""
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-L-3", bias="mppt",
                    duration_h=1000.0, jv_interval_s=86400.0,
                    jv_schedule="tapered", channels=(0,))
    r = Run(hal, cfg, ROOT / "data" / "processed" / "_test", sleep=NO_SLEEP)
    times_h = [t / 3600.0 for t in r._jv_schedule()]
    assert sum(1 for t in times_h if t <= 24.0) >= 6


def test_fixed_schedule_has_no_early_burst():
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-L-3", bias="mppt",
                    duration_h=1000.0, jv_interval_s=86400.0,
                    jv_schedule="fixed", channels=(0,))
    r = Run(hal, cfg, ROOT / "data" / "processed" / "_test", sleep=NO_SLEEP)
    times_h = [t / 3600.0 for t in r._jv_schedule()]
    assert sum(1 for t in times_h if t < 24.0) == 1


# ------------------------------------------------------------------ HAL ---
def test_pi_backend_refuses_to_pretend_it_has_hardware():
    from pvvigil.hal.pi import PiHAL
    hal = PiHAL(dry_run=True)
    assert "UNVERIFIED" in hal.backend_name
    with pytest.raises(RuntimeError):
        hal.read_environment()


def test_dac_code_mapping_covers_the_declared_envelope():
    from pvvigil.hal.pi import PiHAL
    hal = PiHAL(dry_run=True)
    assert hal._volts_to_dac_code(-2.0) == 0
    assert hal._volts_to_dac_code(14.5) == 65535
    mid = hal._volts_to_dac_code(6.25)
    assert 32000 < mid < 33600


def test_simulator_degrades_monotonically_under_stress():
    hal = get_backend("sim", n_channels=1)
    hal.set_environment(Environment(65.0, 24.0, 50.0, 1000.0))
    r0 = hal.true_retention(0)
    hal.advance(500 * 3600.0)
    assert hal.true_retention(0) < r0


def test_simulator_ages_more_slowly_in_the_dark():
    lit = get_backend("sim", n_channels=1, seed=1)
    dark = get_backend("sim", n_channels=1, seed=1)
    lit.set_environment(Environment(65.0, 24.0, 50.0, 1000.0))
    dark.set_environment(Environment(65.0, 24.0, 50.0, 0.0))
    for h in (lit, dark):
        h.advance(400 * 3600.0)
    assert dark.true_retention(0) > lit.true_retention(0)
