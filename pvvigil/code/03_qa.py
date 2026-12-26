#!/usr/bin/env python3
"""03 -- QA and degradation metrics.

Writes data/processed/qa_report.txt (read this before trusting anything) and
paper/stats.json (every number any document quotes is interpolated from here,
so text and data cannot disagree).
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "analysis")]

import pvvigil                                        # noqa: E402
from pvvigil.protocols import isos                    # noqa: E402
import pvvigil_analysis as pva                        # noqa: E402
from pvvigil_analysis import checklist as cl          # noqa: E402

OUT = ROOT / "data" / "processed"
PAPER = ROOT / "paper"
RUNS = ["runA_isos_l3_in_tolerance", "runB_isos_l3_chamber_drift",
        "runC_isos_d2_dark_65C"]
MODULE_AREA_CM2 = 11.0
ONE_SUN_W_CM2 = 0.1


def pce_pct(pmax_W: float) -> float:
    return 100.0 * pmax_W / (MODULE_AREA_CM2 * ONE_SUN_W_CM2)


def _fmt(run: dict) -> str:
    m = run.get("T80_h")
    return f"{m['median']:.0f}" if m else "not reached"


def _diverged(a: dict, b: dict) -> bool:
    """Paired per-channel test.

    Runs A and B share a seed, so channel k in A and channel k in B are the
    same simulated device under different environments. Comparing medians
    against the channel spread would be the wrong test: the spread is
    between-device variation that the pairing removes. The right test is that
    every channel individually lasts at least as long under the drifted
    (drier) chamber.
    """
    pa, pb = a.get("per_channel_metrics", {}), b.get("per_channel_metrics", {})
    pairs = []
    for ch in pa:
        ta = (pa[ch].get("T80") or {}).get("value_h")
        tb = (pb.get(ch, {}).get("T80") or {}).get("value_h")
        if ta and tb:
            pairs.append((ta, tb))
    if len(pairs) < 4:
        return False
    return all(tb >= ta for ta, tb in pairs)


def main() -> dict:
    lines: list[str] = []
    stats: dict = {"runs": {}, "frontend": {}, "protocols": {}}

    def w(s: str = "") -> None:
        lines.append(s)
        print(s)

    version = pvvigil.__version__
    stats["version"] = version
    w("=" * 74)
    w(f"pvvigil QA REPORT  --  v{version}")
    w("=" * 74)
    w("ALL DEVICE DATA IN THIS REPORT IS SIMULATED. The pvvigil HAT does not")
    w("exist yet. No value below is a measurement of a physical device.")
    w("")

    # ---------------------------------------------------------- front end --
    fv = json.loads((ROOT / "hardware" / "spice" / "frontend_validation.json").read_text())
    stats["frontend"] = fv
    w("-" * 74)
    w("1. ANALOG FRONT END (ngspice, hardware/spice/channel_frontend.cir)")
    w("-" * 74)
    checks = [
        ("C1 amplifier sinks photocurrent (quadrant IV)", fv["C1_amplifier_sinks_while_generating"],
         f"max sink {fv['C1_max_sink_mA']:.1f} mA"),
        ("C2 shunt burden within INA input range", fv["C2_within_ina_input_range"],
         f"{fv['C2_max_shunt_burden_V']:.3f} V vs {fv['C2_ina_input_limit_V']} V limit"),
        ("C3 settling faster than the J-V dwell", fv["C3_dwell_sufficient"],
         f"{fv['C3_settling_to_0p1pct_s'] * 1e6:.2f} us vs {fv['C3_firmware_dwell_s'] * 1e3:.0f} ms dwell"),
        ("C4 compliance clamp above envelope, below damage", 
         fv["C4_clamp_above_envelope"] and fv["C4_clamp_protects_dut"],
         f"clamps at {fv['C4_hardware_clamp_mA']:.0f} mA (envelope {fv['C4_spec_envelope_mA']:.0f} mA)"),
    ]
    for name, ok, detail in checks:
        w(f"  [{'PASS' if ok else 'FAIL'}] {name:<48s} {detail}")
    if fv.get("current_measured_at"):
        w(f"  Device current measured {fv['current_measured_at']}; "
          f"error amplifier modelled as {fv.get('error_amp_model', 'ideal')}")
    w(f"  Kelvin sensing removes {fv['two_wire_error_at_mpp_mV']:.1f} mV of lead error at MPP")
    w(f"  (a two-wire design would carry that error into every Voc reading)")
    w("")

    # ---------------------------------------------------------- protocols --
    w("-" * 74)
    w("2. PROTOCOL REGISTRY")
    w("-" * 74)
    fams: dict[str, int] = {}
    for code, spec in isos.REGISTRY.items():
        fams[spec.family] = fams.get(spec.family, 0) + 1
    w(f"  {len(isos.REGISTRY)} protocols across {len(fams)} families: "
      + ", ".join(f"{k} ({v})" for k, v in sorted(fams.items())))
    stats["protocols"] = {"n_protocols": len(isos.REGISTRY),
                          "n_families": len(fams),
                          "families": {k: v for k, v in sorted(fams.items())}}
    w("")

    # --------------------------------------------------------------- runs --
    w("-" * 74)
    w("3. RUNS")
    w("-" * 74)
    for rid in RUNS:
        run = pva.load_run(OUT, rid)
        meta, ts, jv = run["metadata"], run["timeseries"], run["jv"]
        perf = pva.jv_performance(jv, "reverse")
        hyst = pva.hysteresis_series(jv)

        w(f"\n  RUN {rid}")
        w(f"    declared {meta['protocol']['declared']} -> achieved "
          f"{meta['conformance']['achieved_protocol']} "
          f"(conformant={meta['conformance']['conformant']})")
        for f in meta["conformance"]["failures"]:
            w(f"      FAIL  {f}")
        for x in meta["conformance"]["warnings"]:
            w(f"      warn  {x}")

        n_ch = ts["channel"].nunique()
        w(f"    rows: timeseries {len(ts):,} ({n_ch} channels), J-V {len(jv):,}")
        w(f"    J-V sweeps: {perf.groupby('channel').size().iloc[0]} per channel, "
          f"both directions")

        # sanity checks
        bad_v = int((ts["voltage_V"].abs() > 16.5).sum())
        bad_i = int((ts["current_A"].abs() > 0.30).sum())
        nan_ct = int(ts.isna().sum().sum() + jv.isna().sum().sum())
        w(f"    sanity: |V|>16.5 V: {bad_v}   |I|>300 mA: {bad_i}   NaNs: {nan_ct}")
        assert bad_v == 0 and bad_i == 0, "readings outside the design envelope"

        # metrics per channel
        per_ch = {}
        for ch, g in perf.groupby("channel"):
            m = pva.compute_metrics(g["elapsed_h"].to_numpy(),
                                    g["pmax_W"].to_numpy())
            per_ch[int(ch)] = m
        t80s = [v["T80"]["value_h"] for v in per_ch.values() if v["T80"]["value_h"]]
        ts80s = [v["Ts80"]["value_h"] for v in per_ch.values() if v["Ts80"]["value_h"]]
        bis = [v["burn_in_h"] for v in per_ch.values() if v["burn_in_h"]]
        init_pce = [pce_pct(v["initial_performance"]) for v in per_ch.values()]

        def summ(name, arr, unit):
            if not arr:
                w(f"    {name}: not reached in any channel within the run")
                return None
            a = np.array(arr, dtype=float)
            w(f"    {name}: median {np.median(a):.1f} {unit} "
              f"(range {a.min():.1f}-{a.max():.1f}, n={len(a)}/{len(per_ch)})")
            return {"median": round(float(np.median(a)), 3),
                    "min": round(float(a.min()), 3),
                    "max": round(float(a.max()), 3),
                    "n": len(a), "n_channels": len(per_ch)}

        s_init = summ("initial PCE", init_pce, "%")
        s_t80 = summ("T80", t80s, "h")
        s_ts80 = summ("Ts80", ts80s, "h")
        s_bi = summ("burn-in end", bis, "h")
        if not bis:
            reasons = sorted({v["burn_in_reason"] for v in per_ch.values()})
            w(f"      ({reasons[0]})")
        ext = [v["T80_extrapolated"] for v in per_ch.values()
               if (v.get("T80_extrapolated") or {}).get("value_h")]
        s_ext = None
        if ext:
            vals = np.array([e["value_h"] for e in ext])
            lo = min(e["range_h"][0] for e in ext)
            hi = max(e["range_h"][1] for e in ext)
            w(f"    T80 EXTRAPOLATED (not reached): median {np.median(vals):.0f} h; "
              f"model range across channels {lo:.0f}-{hi:.0f} h")
            s_ext = {"median": round(float(np.median(vals)), 3),
                     "range_low": lo, "range_high": hi, "n": len(ext)}

        hy = hyst["hysteresis_index"]
        w(f"    hysteresis index: median {hy.median():.4f} "
          f"(range {hy.min():.4f} to {hy.max():.4f})")

        cond = meta["conditions"]
        for k in ("temperature_device_C", "relative_humidity_pct"):
            if k in cond:
                c = cond[k]
                oob = c.get("frac_out_of_band")
                w(f"    {k}: mean {c['mean']:.2f} "
                  f"[{c['min']:.2f}, {c['max']:.2f}]"
                  + (f", out of band {oob:.2%}" if oob is not None else ""))

        cfg = meta["config"]
        irr = cfg.get("jv_illumination_W_m2") or (
            meta["conditions"].get("irradiance_W_m2", {}).get("mean")
            if isos.get(meta["protocol"]["declared"]).light else None)
        summary = cl.summarise(per_ch, perf, hyst,
                               area_cm2=cfg.get("device_active_area_cm2"),
                               irradiance_W_m2=irr)
        chk = cl.build(meta, summary=summary)
        comp = cl.completeness(chk)
        w(f"    checklist: {comp['fields_filled']}/{comp['fields_total']} fields "
          f"auto-filled ({comp['completeness_pct']} %); "
          f"{comp['fields_missing']} need the operator")

        stats["runs"][rid] = {
            "declared_protocol": meta["protocol"]["declared"],
            "achieved_protocol": meta["conformance"]["achieved_protocol"],
            "conformant": meta["conformance"]["conformant"],
            "failures": meta["conformance"]["failures"],
            "n_timeseries_rows": int(len(ts)),
            "n_jv_rows": int(len(jv)),
            "n_channels": int(n_ch),
            "duration_h": float(perf["elapsed_h"].max()),
            "initial_pce_pct": s_init,
            "T80_h": s_t80,
            "Ts80_h": s_ts80,
            "burn_in_h": s_bi,
            "T80_extrapolated_h": s_ext,
            "hysteresis_index_median": round(float(hy.median()), 5),
            "checklist_completeness_pct": comp["completeness_pct"],
            "checklist_missing_fields": comp["missing_fields"],
            "per_channel_metrics": per_ch,
        }
        (OUT / f"{rid}_checklist.md").write_text(
            cl.to_markdown(chk, f"ISOS reporting checklist -- {rid}"))

    # ------------------------------------------------------- spot checks --
    w("")
    w("-" * 74)
    w("4. NAMED SPOT CHECKS (confirmed by hand by the author for v1.0.0 -- see "
      "docs/VERIFICATION_RECORD.md; rerun here, not re-confirmed)")
    w("-" * 74)
    a = stats["runs"]["runA_isos_l3_in_tolerance"]
    b = stats["runs"]["runB_isos_l3_chamber_drift"]
    spots = [
        ("S1", "Run A holds ISOS-L-3; run B is downgraded to ISOS-L-2 "
               "solely because of humidity (mean and excursions outside 50+/-10 %)",
         b["achieved_protocol"] == "ISOS-L-2" and a["conformant"]
         and all("humidity" in f.lower() for f in b["failures"])),
        ("S2", "Paired on identical devices: every channel lasts at least as "
               "long under the drifted (drier) chamber than under the "
               f"in-tolerance one (median A {_fmt(a)} h vs B {_fmt(b)} h)",
         _diverged(a, b)),
        ("S3", "Every channel shows a fitted burn-in, ending before its T80",
         all(v["burn_in_h"] is not None
             and v["burn_in_h"] < (v["T80"]["value_h"] or 1e9)
             for v in a["per_channel_metrics"].values())),
        ("S4", "Reverse-scan Pmax exceeds forward-scan Pmax "
               "(positive hysteresis index), as the ion-lag model intends",
         a["hysteresis_index_median"] > 0),
        ("S5", "Run C is characterised under the lamp, so its dark-storage "
               "lifetime metrics are computable rather than divide-by-zero",
         (stats["runs"]["runC_isos_d2_dark_65C"]["initial_pce_pct"] or {}).get("median", 0) > 5),
    ]
    for tag, desc, ok in spots:
        w(f"  [{'PASS' if ok else 'CHECK'}] {tag}: {desc}")

    w("")
    w(f"T80 median, run A: {a['T80_h']['median'] if a['T80_h'] else 'not reached'} h; "
      f"run B: {b['T80_h']['median'] if b['T80_h'] else 'not reached'} h")
    w("")
    w(f"END OF QA REPORT -- v{version}")

    (OUT / "qa_report.txt").write_text("\n".join(lines) + "\n")
    PAPER.mkdir(exist_ok=True)
    (PAPER / "stats.json").write_text(json.dumps(stats, indent=2, default=str))
    return stats


if __name__ == "__main__":
    main()
