"""Export the ISOS reporting checklist for a run, in Markdown or JSON.

Fields the instrument knows are filled in from the run metadata. Fields only
the operator can supply (device architecture, encapsulation, light source) are
marked NOT_SUPPLIED so a half-filled checklist is obvious at a glance rather
than looking complete.

The sentinel is deliberately not a bracketed tag: publication gates scan for
bracketed draft markers, and a runtime value that trips a release gate every
time the instrument runs is a defect, not a safeguard.
"""
from __future__ import annotations

import json

import numpy as np

UNFILLED = "NOT_SUPPLIED"


def summarise(per_channel: dict, perf=None, hysteresis=None,
              area_cm2: float | None = None,
              irradiance_W_m2: float | None = None) -> dict:
    """Checklist values computed across every channel of a run.

    `per_channel` maps channel -> compute_metrics() output; `perf` and
    `hysteresis` are io.jv_performance() and io.hysteresis_series() tables.
    Lifetime metrics and initial parameters are reported as the median over
    channels, and the statistic is named, because one channel standing in for
    eight is a different claim.
    """
    def med(vals):
        vals = [float(v) for v in vals if v is not None and v == v]
        return round(float(np.median(vals)), 4) if vals else None

    out: dict = {}
    n = len(per_channel)
    for src, dst in (("T80", "t80_h"), ("Ts80", "ts80_h")):
        vals = [(m.get(src) or {}).get("value_h") for m in per_channel.values()]
        got = [v for v in vals if v is not None]
        if got:
            out[dst] = med(got) if len(got) == n else (
                f"{med(got)} (median of the {len(got)} of {n} channels that reached it)")
        else:
            reasons = {(m.get(src) or {}).get("reason") for m in per_channel.values()}
            out[dst] = "not reached: " + "; ".join(sorted(r for r in reasons if r))[:300]
    bis = [m.get("burn_in_h") for m in per_channel.values()]
    if any(b is not None for b in bis):
        out["burn_in_h"] = med(bis)
    else:
        reasons = {m.get("burn_in_reason") for m in per_channel.values()}
        out["burn_in_h"] = "none found: " + "; ".join(sorted(r for r in reasons if r))[:300]

    if perf is not None and len(perf):
        first = perf.sort_values("elapsed_h").groupby("channel").head(1)
        out["initial_voc_V"] = med(first["voc_V"])
        out["initial_ff"] = med(first["fill_factor"])
        if area_cm2 and irradiance_W_m2:
            pce = 100.0 * first["pmax_W"] / (irradiance_W_m2 * area_cm2 * 1e-4)
            out["initial_pce_pct"] = med(pce)
    if hysteresis is not None and len(hysteresis):
        first_h = hysteresis.sort_values("elapsed_h").groupby("channel").head(1)
        out["hysteresis_index"] = med(first_h["hysteresis_index"])
    out["reporting_statistic"] = f"median across {n} channels"
    return out


def build(metadata: dict, metrics: dict | None = None,
          summary: dict | None = None) -> dict:
    """The run's checklist, with instrument-derived values filled in.

    `summary` (from summarise()) is preferred. `metrics` takes a single
    compute_metrics() result, as in v1.0.
    """
    cl = dict(metadata.get("reporting_checklist", {}))
    if summary:
        cl.update(summary)
    elif metrics:
        for src, dst in (("T80", "t80_h"), ("Ts80", "ts80_h")):
            m = metrics.get(src) or {}
            cl[dst] = m.get("value_h") if m.get("value_h") is not None else (
                f"not reached: {m.get('reason')}"
            )
        if metrics.get("burn_in_h") is not None:
            cl["burn_in_h"] = metrics["burn_in_h"]
    cl["declared_protocol"] = metadata["protocol"]["declared"]
    cl["achieved_protocol"] = metadata["conformance"]["achieved_protocol"]
    cl["conformant"] = metadata["conformance"]["conformant"]
    cl["data_origin"] = ("SIMULATED - not a measurement"
                         if metadata.get("simulated") else "measured")
    return cl


def completeness(checklist: dict) -> dict:
    total = len(checklist)
    missing = [k for k, v in checklist.items() if isinstance(v, str) and v == UNFILLED]
    return {
        "fields_total": total,
        "fields_filled": total - len(missing),
        "fields_missing": len(missing),
        "missing_fields": sorted(missing),
        "completeness_pct": round(100.0 * (total - len(missing)) / total, 1) if total else 0.0,
    }


def to_markdown(checklist: dict, title: str = "ISOS reporting checklist") -> str:
    c = completeness(checklist)
    lines = [
        f"# {title}", "",
        f"**Fields supplied:** {c['fields_filled']} of {c['fields_total']} "
        f"({c['completeness_pct']} %)", "",
        "| Field | Value |", "| --- | --- |",
    ]
    for k in sorted(checklist):
        v = checklist[k]
        v = json.dumps(v) if isinstance(v, (list, dict)) else v
        lines.append(f"| `{k}` | {v} |")
    if c["missing_fields"]:
        lines += ["", "## Fields the operator must still supply", ""]
        lines += [f"- `{k}`" for k in c["missing_fields"]]
    return "\n".join(lines) + "\n"
