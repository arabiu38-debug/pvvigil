#!/usr/bin/env python3
"""04 -- Figures.

Figures build in released form by default. Pass --provisional to overlay a
provisional watermark when regenerating figures for work that has not yet
passed the verification gate. Every number annotated on a figure comes from
paper/stats.json, never typed in.

  fig1  analog front end: simulated J-V and the compliance clamp
  fig2  degradation of the three campaigns, with T80 and burn-in marked
  fig3  conformance: the drifting chamber and the automatic downgrade
  fig4  checklist completeness by protocol
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt          # noqa: E402
import numpy as np                        # noqa: E402
import pandas as pd                       # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "analysis")]
import pvvigil_analysis as pva            # noqa: E402

FIGS = ROOT / "paper" / "figures"
OUT = ROOT / "data" / "processed"
STATS = json.loads((ROOT / "paper" / "stats.json").read_text())

plt.rcParams.update({
    "figure.dpi": 160, "savefig.dpi": 160, "font.size": 9,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
    "legend.frameon": False, "figure.constrained_layout.use": True,
})
VIRIDIS = plt.get_cmap("viridis")


def stamp(fig, provisional: bool) -> None:
    if not provisional:
        return
    fig.text(0.5, 0.5, "PROVISIONAL", fontsize=52, color="0.85", alpha=0.5,
             ha="center", va="center", rotation=30, zorder=-10)


def sim_note(ax) -> None:
    ax.text(0.99, 0.02, "SIMULATED — not measured", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=6.5, color="0.35", style="italic")


# ------------------------------------------------------------------ fig1 --
def fig_frontend(provisional: bool) -> None:
    fv = STATS["frontend"]
    jv = np.loadtxt(ROOT / "hardware" / "spice" / "jv_simulated.csv",
                    delimiter=",", skiprows=1)
    v, i_mA, p_mW = jv[:, 0], jv[:, 1], jv[:, 2]

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 3.0))

    a1.plot(v, i_mA, color=VIRIDIS(0.25), lw=1.6)
    a1.axhline(0, color="0.6", lw=0.6)
    a1.axvline(0, color="0.6", lw=0.6)
    a1.axhline(-fv["C4_hardware_clamp_mA"], color=VIRIDIS(0.75), ls="--", lw=1.1)
    a1.annotate(f"compliance clamp\n{fv['C4_hardware_clamp_mA']:.0f} mA",
                xy=(v[-1], -fv["C4_hardware_clamp_mA"]),
                xytext=(0.42, 0.16), textcoords="axes fraction",
                fontsize=7.5, color=VIRIDIS(0.75),
                arrowprops=dict(arrowstyle="->", color=VIRIDIS(0.75), lw=0.8))
    a1.annotate(f"MPP {fv['mpp_P_mW']:.0f} mW",
                xy=(fv["mpp_V"], fv["mpp_I_mA"]),
                xytext=(0.06, 0.30), textcoords="axes fraction", fontsize=7.5,
                arrowprops=dict(arrowstyle="->", color="0.3", lw=0.8))
    a1.set_xlabel("Device voltage (V)")
    a1.set_ylabel("Current (mA)")
    a1.set_title("a  Front end sweeping a minimodule", loc="left", fontsize=9)
    a1.set_ylim(-fv["C4_hardware_clamp_mA"] * 1.25, fv["isc_mA"] * 1.6)
    sim_note(a1)

    gen = p_mW > 0
    a2.plot(v[gen], p_mW[gen], color=VIRIDIS(0.45), lw=1.6)
    a2.axvline(fv["mpp_V"], color="0.5", ls=":", lw=0.9)
    a2.set_xlabel("Device voltage (V)")
    a2.set_ylabel("Power (mW)")
    a2.set_title("b  Generated power, quadrant IV", loc="left", fontsize=9)
    a2.text(0.03, 0.92,
            f"Voc {fv['voc_V']:.2f} V\nIsc {fv['isc_mA']:.1f} mA\n"
            f"Kelvin sensing removes {fv['two_wire_error_at_mpp_mV']:.1f} mV\n"
            f"of lead error at MPP",
            transform=a2.transAxes, va="top", fontsize=7.2)
    sim_note(a2)

    fig.suptitle("Fig. 1  Per-channel SMU front end (ngspice)", fontsize=10)
    stamp(fig, provisional)
    fig.savefig(FIGS / "fig1_frontend.png")
    plt.close(fig)


# ------------------------------------------------------------------ fig2 --
def fig_degradation(provisional: bool) -> None:
    runs = ["runA_isos_l3_in_tolerance", "runB_isos_l3_chamber_drift",
            "runC_isos_d2_dark_65C"]
    labels = ["Run A — ISOS-L-3, in tolerance",
              "Run B — ISOS-L-3 declared, chamber drifted",
              "Run C — ISOS-D-2, dark storage"]
    fig, axes = plt.subplots(1, 3, figsize=(9.4, 3.1), sharey=True)

    for ax, rid, lab in zip(axes, runs, labels):
        jv = pd.read_csv(OUT / f"{rid}_jv.csv")
        perf = pva.jv_performance(jv, "reverse")
        chans = sorted(perf["channel"].unique())
        for k, ch in enumerate(chans):
            g = perf[perf["channel"] == ch]
            p0 = g["pmax_W"].iloc[0]
            ax.plot(g["elapsed_h"], 100 * g["pmax_W"] / p0,
                    color=VIRIDIS(0.12 + 0.72 * k / max(len(chans) - 1, 1)),
                    lw=1.0, alpha=0.9)
        ax.axhline(80, color="0.45", ls="--", lw=0.8)
        s = STATS["runs"][rid]
        if s["T80_h"]:
            ax.axvline(s["T80_h"]["median"], color="0.45", ls=":", lw=0.9)
            ax.annotate(f"T80 {s['T80_h']['median']:.0f} h",
                        xy=(s["T80_h"]["median"], 80), xytext=(6, 14),
                        textcoords="offset points", fontsize=7.2, color="0.25")
        if s["burn_in_h"]:
            ax.axvspan(0, s["burn_in_h"]["median"], color=VIRIDIS(0.9), alpha=0.12)
            ax.annotate(f"burn-in\n{s['burn_in_h']['median']:.0f} h",
                        xy=(s["burn_in_h"]["median"], 101),
                        xytext=(4, 0), textcoords="offset points", fontsize=6.8,
                        color="0.35", va="top")
        ax.set_title(lab, loc="left", fontsize=8.2)
        ax.set_xlabel("Elapsed time (h)")
        sim_note(ax)
    axes[0].set_ylabel("P$_{max}$, % of initial")
    axes[0].set_ylim(55, 105)
    fig.suptitle("Fig. 2  Simulated degradation, 8 channels per run "
                 "(reverse-scan P$_{max}$)", fontsize=10)
    stamp(fig, provisional)
    fig.savefig(FIGS / "fig2_degradation.png")
    plt.close(fig)


# ------------------------------------------------------------------ fig3 --
def fig_conformance(provisional: bool) -> None:
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 4.2), sharex=True,
                                 height_ratios=[1.25, 1])
    for rid, lab, c in [
        ("runA_isos_l3_in_tolerance", "Run A — holds ISOS-L-3", VIRIDIS(0.25)),
        ("runB_isos_l3_chamber_drift", "Run B — downgraded to ISOS-L-2", VIRIDIS(0.72)),
    ]:
        ts = pd.read_csv(OUT / f"{rid}_timeseries.csv")
        g = ts[ts["channel"] == 0]
        a1.plot(g["elapsed_h"], g["relative_humidity_pct"], color=c, lw=1.0, label=lab)
        a2.plot(g["elapsed_h"], g["temperature_device_C"], color=c, lw=1.0)

    a1.axhspan(40, 60, color="0.5", alpha=0.12)
    a1.text(20, 61, "ISOS-L-3 humidity band, 50 ± 10 %", fontsize=7, color="0.35")
    a1.set_ylabel("Relative humidity (%)")
    a1.legend(fontsize=7.5, loc="lower left")

    b = STATS["runs"]["runB_isos_l3_chamber_drift"]
    a1.annotate("chamber loses humidity control",
                xy=(320, 49), xytext=(0.36, 0.62), textcoords="axes fraction",
                fontsize=7.5, arrowprops=dict(arrowstyle="->", color="0.35", lw=0.8))
    a1.text(0.985, 0.06,
            "declared ISOS-L-3 → achieved "
            f"{b['achieved_protocol']}\n{b['failures'][0]}",
            transform=a1.transAxes, ha="right", va="bottom", fontsize=7,
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="0.7", lw=0.6))

    a2.axhspan(63, 67, color="0.5", alpha=0.12)
    a2.text(20, 67.3, "temperature band, 65 ± 2 °C", fontsize=7, color="0.35")
    a2.set_ylabel("Device temperature (°C)")
    a2.set_xlabel("Elapsed time (h)")
    sim_note(a2)

    fig.suptitle("Fig. 3  The conformance engine downgrades a drifting run "
                 "rather than reporting it as declared", fontsize=10)
    stamp(fig, provisional)
    fig.savefig(FIGS / "fig3_conformance.png")
    plt.close(fig)


# ------------------------------------------------------------------ fig4 --
def fig_checklist(provisional: bool) -> None:
    rows = [(rid.replace("_", " "), STATS["runs"][rid]["checklist_completeness_pct"])
            for rid in STATS["runs"]]
    fig, ax = plt.subplots(figsize=(6.4, 2.5))
    names = [r[0] for r in rows]
    vals = [r[1] for r in rows]
    y = np.arange(len(rows))
    ax.barh(y, vals, color=[VIRIDIS(0.25 + 0.25 * k) for k in range(len(rows))],
            height=0.55)
    ax.barh(y, [100 - v for v in vals], left=vals, color="0.88", height=0.55)
    for k, v in enumerate(vals):
        ax.text(v + 1.5, k, f"{v:.0f} % auto-filled", va="center", fontsize=7.5)
    ax.set_yticks(y, names, fontsize=7.5)
    ax.set_xlim(0, 128)
    ax.set_xlabel("ISOS reporting checklist fields supplied by the instrument (%)")
    ax.set_title("Fig. 4  What the logger fills in by itself; the remainder "
                 "is flagged for the operator", loc="left", fontsize=9)
    ax.grid(axis="y", visible=False)
    stamp(fig, provisional)
    fig.savefig(FIGS / "fig4_checklist.png")
    plt.close(fig)


def main(provisional: bool = False) -> None:
    FIGS.mkdir(parents=True, exist_ok=True)
    fig_frontend(provisional)
    fig_degradation(provisional)
    fig_conformance(provisional)
    fig_checklist(provisional)
    print(f"figures written to {FIGS} (provisional={provisional})")
    for f in sorted(FIGS.glob("*.png")):
        print(f"  {f.name}  {f.stat().st_size // 1024} kB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--provisional", action="store_true",
                    help="overlay a provisional watermark on unverified work")
    ap.add_argument("--final", action="store_true",
                    help="build in released form (the default; accepted so the "
                         "command in docs/VERIFICATION_RECORD.md works)")
    main(ap.parse_args().provisional)
