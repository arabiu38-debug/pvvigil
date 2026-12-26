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
import pvvigil_analysis as pva                                        # noqa: E402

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


LIT = {"mean": 1000.0, "frac_lit": 1.0}
AMBIENT = {"mean": 23.0}


def test_out_of_band_humidity_downgrades_l3_to_l2():
    stats = {
        "temperature_device_C": {"mean": 65.0, "frac_out_of_band": 0.0},
        "temperature_ambient_C": AMBIENT,
        "relative_humidity_pct": {"mean": 20.0, "frac_out_of_band": 0.9},
        "irradiance_W_m2": LIT,
        "max_jv_interval_s": 3600.0,
    }
    res = isos.check_conditions("ISOS-L-3", stats)
    assert not res.conformant
    assert res.achieved == "ISOS-L-2"


def test_conformant_run_is_not_downgraded():
    stats = {
        "temperature_device_C": {"mean": 65.0, "frac_out_of_band": 0.0},
        "temperature_ambient_C": AMBIENT,
        "relative_humidity_pct": {"mean": 50.0, "frac_out_of_band": 0.0},
        "irradiance_W_m2": LIT,
        "max_jv_interval_s": 3600.0,
    }
    assert isos.check_conditions("ISOS-L-3", stats).achieved == "ISOS-L-3"


def test_temperature_excursion_beyond_five_percent_fails():
    stats = {
        "temperature_device_C": {"mean": 65.0, "frac_out_of_band": 0.12},
        "relative_humidity_pct": {"mean": 50.0, "frac_out_of_band": 0.0},
        "irradiance_W_m2": LIT,
        "max_jv_interval_s": 3600.0,
    }
    assert not isos.check_conditions("ISOS-L-3", stats).conformant


def test_run_refuses_to_start_when_rig_cannot_support_protocol(tmp_path):
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-L-3", bias="oc",
                    duration_h=1.0, channels=(0,))
    with pytest.raises(ConformanceError):
        Run(hal, cfg, tmp_path, sleep=NO_SLEEP).execute()


def test_too_slow_jv_cadence_is_rejected_at_preflight(tmp_path):
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-O-3", bias="mppt",
                    duration_h=1.0, jv_interval_s=86400.0, channels=(0,))
    res = Run(hal, cfg, tmp_path, sleep=NO_SLEEP).preflight()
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


def test_simulated_runs_are_labelled_as_simulated(tmp_path):
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="tsim", protocol="ISOS-L-1", bias="mppt",
                    duration_h=0.05, sample_interval_s=900.0,
                    jv_interval_s=86400.0, channels=(0,),
                    jv=SweepConfig(v_start=0.0, v_end=8.0, step_V=0.5, dwell_s=0.0))
    meta = Run(hal, cfg, tmp_path, sleep=NO_SLEEP).execute(
        environment_fn=lambda _t: Environment(30.0, 24.0, 40.0, 1000.0))
    assert meta["simulated"] is True
    assert cl.build(meta)["data_origin"].startswith("SIMULATED")


# ------------------------------------------------------------- schedule ---
def test_tapered_schedule_resolves_burn_in(tmp_path):
    """A tapered schedule must place several sweeps inside the first day."""
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-L-3", bias="mppt",
                    duration_h=1000.0, jv_interval_s=86400.0,
                    jv_schedule="tapered", channels=(0,))
    r = Run(hal, cfg, tmp_path, sleep=NO_SLEEP)
    times_h = [t / 3600.0 for t in r._jv_schedule()]
    assert sum(1 for t in times_h if t <= 24.0) >= 6


def test_fixed_schedule_has_no_early_burst(tmp_path):
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-L-3", bias="mppt",
                    duration_h=1000.0, jv_interval_s=86400.0,
                    jv_schedule="fixed", channels=(0,))
    r = Run(hal, cfg, tmp_path, sleep=NO_SLEEP)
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


# ======================================================================
# Regression tests for the post-v1.0.0 review (REVIEW.md, R1-R18).
# Each fails on the v1.0.0 code and passes after its fix.
# ======================================================================

FAST_JV = SweepConfig(step_V=0.5, dwell_s=0.05)


def _run(tmp_path, protocol, bias, env, duration_h=48.0, **kw):
    hal = get_backend("sim", n_channels=1)
    kw.setdefault("sample_interval_s", 900.0)
    kw.setdefault("jv_interval_s", 86400.0)
    kw.setdefault("jv", FAST_JV)
    cfg = RunConfig(run_id="r", protocol=protocol, bias=bias,
                    duration_h=duration_h, channels=(0,), **kw)
    return Run(hal, cfg, tmp_path).execute(environment_fn=env)


# ---- R1: the conformance engine must fail what it cannot vouch for ----
def test_light_soak_in_the_dark_fails(tmp_path):
    m = _run(tmp_path, "ISOS-L-3", "mppt", lambda t: Environment(65, 23, 50, 0.0))
    assert not m["conformance"]["conformant"]
    assert any("irradiance" in f.lower() for f in m["conformance"]["failures"])


def test_dark_storage_under_light_fails(tmp_path):
    m = _run(tmp_path, "ISOS-D-2", "oc", lambda t: Environment(65, 23, 40, 1000.0))
    assert not m["conformance"]["conformant"]
    assert any("dark" in f for f in m["conformance"]["failures"])


def test_humidity_excursions_fail_even_with_an_in_band_mean():
    stats = {
        "temperature_device_C": {"mean": 65.0, "frac_out_of_band": 0.0},
        "relative_humidity_pct": {"mean": 50.0, "frac_out_of_band": 0.4},
        "irradiance_W_m2": LIT, "max_jv_interval_s": 3600.0,
    }
    assert not isos.check_conditions("ISOS-L-3", stats).conformant


def test_missing_condition_data_is_a_failure_not_a_pass():
    res = isos.check_conditions("ISOS-L-3", {})
    assert not res.conformant
    assert any("No device-temperature data" in f for f in res.failures)


def test_thermal_cycling_without_cycles_fails(tmp_path):
    m = _run(tmp_path, "ISOS-T-3", "oc", lambda t: Environment(25, 23, 40, 0.0))
    assert not m["conformance"]["conformant"]


def test_thermal_cycling_with_cycles_passes(tmp_path):
    def cycle(t):
        hot = (t // (6 * 3600)) % 2 == 1      # 6 h at each end
        return Environment(66.0 if hot else 25.0, 23, 40, 0.0)
    m = _run(tmp_path, "ISOS-T-1", "oc", cycle, duration_h=48.0)
    assert m["conformance"]["conformant"], m["conformance"]
    assert m["conditions"]["temperature_device_C"]["n_cycles"] >= 2


def test_ambient_levels_are_judged_on_laboratory_ambient(tmp_path):
    m = _run(tmp_path, "ISOS-L-1", "mppt", lambda t: Environment(60, 40, 40, 1000.0))
    assert not m["conformance"]["conformant"]
    assert any("ambient" in f for f in m["conformance"]["failures"])


# ---- R2: 65 or 85 C ----
def test_an_85C_run_declared_at_85C_is_conformant(tmp_path):
    env = lambda t: Environment(85, 23, 40, 0.0)                      # noqa: E731
    m = _run(tmp_path, "ISOS-D-2", "oc", env, temperature_setpoint_C=85.0,
             jv_illumination_W_m2=1000.0)
    assert m["conformance"]["conformant"], m["conformance"]
    assert m["protocol"]["temperature_setpoint_C"] == 85.0


def test_undeclared_setpoint_is_rejected_at_preflight(tmp_path):
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-D-2", bias="oc", channels=(0,),
                    temperature_setpoint_C=75.0, jv_illumination_W_m2=1000.0)
    assert not Run(hal, cfg, tmp_path).preflight().conformant


# ---- R3: entries that differ from the consensus statement ----
def test_v3_is_damp_heat_humidity():
    assert isos.get("ISOS-V-3").rh_percent[0] == 85.0
    for code in ("ISOS-D-1", "ISOS-V-1", "ISOS-L-1", "ISOS-LC-1"):
        assert isos.get(code).ambient_C == (23.0, 4.0)


# ---- R4: J-V gaps never exceed the interval ----
def test_jv_gaps_stay_within_the_interval_when_samples_do_not_divide_it(tmp_path):
    m = _run(tmp_path, "ISOS-L-1", "mppt", lambda t: Environment(30, 23, 40, 1000.0),
             duration_h=240.0, sample_interval_s=1000.0)
    assert m["conditions"]["max_jv_interval_s"] <= 86400.0
    assert m["conformance"]["conformant"], m["conformance"]


# ---- R5: time is measured, not counted ----
def test_hardware_path_waits_out_the_declared_duration(tmp_path):
    clock = [0.0]
    hal = get_backend("sim", n_channels=2)
    cfg = RunConfig(run_id="hw", protocol="ISOS-L-1", duration_h=24.0,
                    sample_interval_s=60.0, jv_interval_s=3600.0, channels=(0, 1),
                    jv=FAST_JV)
    run = Run(hal, cfg, tmp_path,
              sleep=lambda s: clock.__setitem__(0, clock[0] + s),
              clock=lambda: clock[0])
    run.execute(environment_fn=lambda t: Environment(30, 23, 40, 1000.0))
    assert clock[0] == pytest.approx(24 * 3600.0, abs=60.0)
    ts = pva.load_run(tmp_path, "hw")["timeseries"]
    assert ts["elapsed_h"].max() == pytest.approx(24.0, abs=0.02)


def test_simulated_devices_age_by_elapsed_time_only(tmp_path):
    hal = get_backend("sim", n_channels=8)
    cfg = RunConfig(run_id="age", protocol="ISOS-L-1", duration_h=24.0,
                    sample_interval_s=60.0, jv_interval_s=86400.0, jv=FAST_JV)
    Run(hal, cfg, tmp_path).execute(
        environment_fn=lambda t: Environment(30, 23, 40, 1000.0))
    assert hal.elapsed_s / 3600.0 == pytest.approx(24.0, abs=0.05)


# ---- R6: the characterisation lamp ----
def test_lamp_is_switched_off_without_an_environment_function(tmp_path):
    hal = get_backend("sim", n_channels=1)
    hal.set_environment(Environment(65.0, 23.0, 40.0, 0.0))
    cfg = RunConfig(run_id="lamp", protocol="ISOS-D-2", bias="oc", duration_h=24.0,
                    sample_interval_s=900.0, channels=(0,), jv=FAST_JV,
                    jv_illumination_W_m2=1000.0)
    m = Run(hal, cfg, tmp_path).execute()
    assert m["conditions"]["irradiance_W_m2"]["frac_lit"] == 0.0
    assert m["conformance"]["conformant"], m["conformance"]


def test_backend_without_a_lamp_is_rejected_at_preflight(tmp_path):
    from pvvigil.hal.pi import PiHAL
    cfg = RunConfig(run_id="pi", protocol="ISOS-D-2", bias="oc",
                    jv_illumination_W_m2=1000.0)
    res = Run(PiHAL(dry_run=True), cfg, tmp_path).preflight()
    assert any("lamp" in f for f in res.failures)


# ---- R7: holding at open circuit must not forward-bias the device ----
def test_open_circuit_hold_keeps_forced_current_small(tmp_path):
    hal = get_backend("sim", n_channels=1)
    hal.set_environment(Environment(65.0, 23.0, 40.0, 1000.0))
    forced = []
    real = hal.force_voltage

    def spy(ch, v):
        r = real(ch, v)
        forced.append(r.current_A)
        return r
    hal.force_voltage = spy
    run = Run(hal, RunConfig(run_id="oc", protocol="ISOS-L-1", bias="oc",
                             channels=(0,)), tmp_path)
    for _ in range(5):
        run._hold(0)
    assert min(forced) > -5e-3            # less than 5 mA of forward current
    assert abs(forced[-1]) < 1e-3         # and it ends at open circuit


# ---- R8: MPPT starts at the measured MPP ----
def test_tracker_starts_at_the_first_sweeps_maximum_power_point(tmp_path):
    _run(tmp_path, "ISOS-L-3", "mppt", lambda t: Environment(65, 23, 50, 1000.0),
         duration_h=2.0, jv=SweepConfig(step_V=0.05, dwell_s=0.05))
    run = pva.load_run(tmp_path, "r")
    first_pmax = pva.jv_performance(run["jv"], "reverse")["pmax_W"].iloc[0]
    assert run["timeseries"]["power_W"].iloc[0] > 0.95 * first_pmax


# ---- R9: autorange never returns a reading from the wrong range ----
def test_pi_autorange_rereads_after_switching_range():
    from pvvigil.hal import pi

    class Bench(pi.PiHAL):
        def __init__(self):
            super().__init__(dry_run=True)
            self.device_A = 0.033

        def _require_hardware(self):
            pass

        def _set_range(self, ch, rng):
            pass

        def _adc_read(self, k):
            clip = lambda x: max(-pi.ADC_FULL_SCALE_V, min(pi.ADC_FULL_SCALE_V, x))  # noqa: E731
            if k % 2 == 0:
                return clip(5.0 * pi.INA_GAIN_VOLTAGE)
            shunt = pi.SHUNT_LOW_OHM if self._range[0] == "high" else pi.SHUNT_HIGH_OHM
            return clip(self.device_A * shunt * pi.INA_GAIN_CURRENT)

    hal = Bench()
    hal._range[0] = "low"                       # wrong range for 33 mA
    assert hal.measure(0).current_A == pytest.approx(0.033, rel=1e-6)
    assert hal._range[0] == "high"


# ---- R15: burn-in is fitted, not snapped to the schedule ----
TAPERED_H = np.array(sorted(set([0, .5, 1, 2, 4, 8, 12, 24] + list(range(24, 1001, 24)))), float)


def test_burn_in_tracks_its_time_constant_on_the_tapered_schedule():
    ends = []
    for tau in (5.0, 50.0):
        p = (1 - 0.06 * (1 - np.exp(-TAPERED_H / tau))) * np.exp(-(TAPERED_H / 6800) ** 0.8)
        bi, _ = mx.find_burn_in(TAPERED_H, p)
        ends.append(bi)
    assert 2 * 5.0 < ends[0] < 5 * 5.0
    assert 2 * 50.0 < ends[1] < 5 * 50.0


def test_no_burn_in_is_reported_when_there_is_none():
    p = np.exp(-(TAPERED_H / 6800) ** 0.8)
    bi, reason = mx.find_burn_in(TAPERED_H, p)
    assert bi is None and "no distinct burn-in" in reason


# ---- R16: extrapolation range contains the true value ----
def test_extrapolated_t80_range_brackets_the_true_value():
    f = lambda t: (1 - 0.06 * (1 - np.exp(-t / 18))) * np.exp(-(t / 9000) ** 1.0)  # noqa: E731
    lo, hi = 0.0, 1e6
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) > 0.8 else (lo, mid)
    t = TAPERED_H[TAPERED_H <= 600]
    r = mx.compute_metrics(t, f(t))["T80_extrapolated"]
    assert r["range_h"][0] <= lo <= r["range_h"][1]
    assert r["value_h"] == pytest.approx(r["range_h"][0], abs=0.1)  # conservative end


# ---- R17: the checklist speaks for every channel ----
def test_checklist_reports_the_median_over_channels():
    per = {0: {"T80": {"value_h": 100.0}, "Ts80": {"value_h": None, "reason": "x"},
               "burn_in_h": 10.0},
           1: {"T80": {"value_h": 300.0}, "Ts80": {"value_h": None, "reason": "x"},
               "burn_in_h": 30.0},
           2: {"T80": {"value_h": 200.0}, "Ts80": {"value_h": None, "reason": "x"},
               "burn_in_h": 20.0}}
    s = cl.summarise(per)
    assert s["t80_h"] == 200.0 and s["burn_in_h"] == 20.0
    assert s["reporting_statistic"] == "median across 3 channels"


# ---- R18: both directions, and V protocols need a bias ----
def test_single_direction_sweeps_are_rejected(tmp_path):
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-L-1", channels=(0,),
                    jv=SweepConfig(directions=("forward",)))
    assert not Run(hal, cfg, tmp_path).preflight().conformant


def test_bias_protocol_with_zero_bias_is_rejected(tmp_path):
    hal = get_backend("sim", n_channels=1)
    cfg = RunConfig(run_id="t", protocol="ISOS-V-1", bias="fixed_bias",
                    fixed_bias_V=0.0, channels=(0,), jv_illumination_W_m2=1000.0)
    assert not Run(hal, cfg, tmp_path).preflight().conformant


# ---- R10: SPICE validation cannot re-report stale output ----
def test_spice_validation_fails_when_ngspice_writes_nothing(tmp_path, monkeypatch):
    import importlib.util
    import shutil
    import subprocess
    spec = importlib.util.spec_from_file_location(
        "validate_frontend", ROOT / "code" / "01_validate_frontend.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    spice = tmp_path / "spice"
    shutil.copytree(ROOT / "hardware" / "spice", spice)
    monkeypatch.setattr(mod, "SPICE", spice)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))
    with pytest.raises(RuntimeError, match="without writing"):
        mod.main()


def test_spice_validation_keeps_outputs_when_ngspice_missing(tmp_path, monkeypatch):
    import importlib.util
    import shutil
    spec = importlib.util.spec_from_file_location(
        "validate_frontend", ROOT / "code" / "01_validate_frontend.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    spice = tmp_path / "spice"
    shutil.copytree(ROOT / "hardware" / "spice", spice)
    monkeypatch.setattr(mod, "SPICE", spice)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="not on the PATH"):
        mod.main()
    for name in mod.OUTPUTS:
        assert (spice / name).exists()
