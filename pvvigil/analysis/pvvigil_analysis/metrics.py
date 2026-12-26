"""Degradation metrics.

The consensus statement is explicit that T80 is reported inconsistently: some
authors take it from the initial value, some from a post-burn-in value, and
some extrapolate a run that never reached 80 % without saying so. This module
computes all three and labels which is which, so a number cannot travel
without its definition attached.

  T80     time to 80 % of the initial performance metric
  Ts80    time to 80 % of the post-burn-in peak (the 's' for stabilised)
  T80*    extrapolated T80, only when the run did not reach the threshold,
          always flagged as an extrapolation with the model named

A metric that cannot be computed returns a reason string rather than None, so
a missing value in a report can always be traced to why.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict

import numpy as np

BURN_IN_SLOPE_FRACTION = 0.2   # burn-in ends when |dP/dt| falls below this
                               # fraction of its initial magnitude
MIN_POINTS = 8


@dataclass
class MetricResult:
    value_h: float | None
    definition: str
    extrapolated: bool = False
    model: str | None = None
    reason: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def _smooth(y: np.ndarray, window: int = 9) -> np.ndarray:
    if len(y) < window or window < 3:
        return y.astype(float)
    if window % 2 == 0:
        window += 1
    kernel = np.ones(window) / window
    pad = window // 2
    lead = np.full(pad, y[0])
    tail = np.full(pad, y[-1])
    padded = np.concatenate((lead, y, tail))
    return np.convolve(padded, kernel, mode="valid")


def find_burn_in(t_h: np.ndarray, p: np.ndarray) -> tuple[float | None, str]:
    """Locate the end of burn-in from where the decay rate flattens.

    Fitted, not eyeballed: the break point is the first time the smoothed
    derivative falls below a fixed fraction of its initial magnitude.
    """
    if len(t_h) < MIN_POINTS:
        return None, "too few points to locate a burn-in break"
    ps = _smooth(p)
    with np.errstate(invalid="ignore"):
        slope = np.gradient(ps, t_h)
    early = slope[: max(3, len(slope) // 20)]
    s0 = float(np.mean(np.abs(early)))
    if s0 <= 0 or not np.isfinite(s0):
        return None, "initial decay rate is zero or undefined"
    thresh = BURN_IN_SLOPE_FRACTION * s0
    horizon = 0.5 * float(t_h[-1])
    for k in range(len(slope)):
        if abs(slope[k]) < thresh:
            t_break = float(t_h[k])
            if t_break > horizon:
                return None, (
                    f"decay rate first flattened at {t_break:.0f} h, past half "
                    f"the {t_h[-1]:.0f} h run. This is long-term decay, not "
                    "burn-in. Burn-in in perovskite devices is an hours-scale "
                    "process; characterise more densely early (RunConfig."
                    "jv_schedule='tapered') or report Ts80 as unavailable."
                )
            n_early = int(np.sum(t_h <= t_break))
            if n_early < 4:
                return t_break, (
                    f"break at {t_break:.1f} h rests on only {n_early} points; "
                    "treat as indicative and characterise more densely early"
                )
            return t_break, "ok"
    return None, "decay rate never flattened; run may be entirely burn-in"


def _first_crossing(t_h: np.ndarray, p: np.ndarray, level: float) -> float | None:
    for k in range(len(p) - 1):
        if p[k] >= level > p[k + 1]:
            span = p[k] - p[k + 1]
            f = (p[k] - level) / span if span else 0.0
            return float(t_h[k] + f * (t_h[k + 1] - t_h[k]))
    return None


def _fit_stretched(t_h: np.ndarray, p: np.ndarray) -> tuple[float, float, float] | None:
    """Least-squares fit of P(t) = P0 exp(-(t/tau)^beta) on a log-log grid."""
    mask = (p > 0) & (t_h > 0)
    if mask.sum() < MIN_POINTS:
        return None
    t, y = t_h[mask], p[mask]
    p0 = float(y[0])
    ratio = y / p0
    ok = (ratio > 0) & (ratio < 1)
    if ok.sum() < MIN_POINTS:
        return None
    lhs = np.log(-np.log(ratio[ok]))
    rhs = np.log(t[ok])
    beta, intercept = np.polyfit(rhs, lhs, 1)
    if not np.isfinite(beta) or beta <= 0:
        return None
    tau = math.exp(-intercept / beta)
    if not np.isfinite(tau) or tau <= 0:
        return None
    return p0, tau, float(beta)


def compute_metrics(t_h, performance) -> dict:
    """All three lifetime metrics from one performance-vs-time series."""
    t_h = np.asarray(t_h, dtype=float)
    p = np.asarray(performance, dtype=float)
    order = np.argsort(t_h)
    t_h, p = t_h[order], p[order]

    out: dict = {}
    if len(t_h) < MIN_POINTS:
        reason = f"only {len(t_h)} points; need at least {MIN_POINTS}"
        for k in ("T80", "Ts80", "T80_extrapolated"):
            out[k] = MetricResult(None, k, reason=reason).as_dict()
        out["burn_in_h"] = None
        return out

    p0 = float(p[0])
    out["initial_performance"] = round(p0, 8)
    if not np.isfinite(p0) or p0 <= 0:
        reason = (
            f"initial performance is {p0:.3g}; lifetime metrics are undefined. "
            "For a dark-storage or electrical-bias protocol this usually means "
            "J-V sweeps were run without characterisation illumination -- set "
            "RunConfig.jv_illumination_W_m2."
        )
        for k in ("T80", "Ts80", "T80_extrapolated"):
            out[k] = MetricResult(None, k, reason=reason).as_dict()
        out["burn_in_h"] = None
        out["burn_in_reason"] = reason
        return out

    # --- T80 from the initial value ---
    crossing = _first_crossing(t_h, p, 0.8 * p0)
    out["T80"] = MetricResult(
        value_h=round(crossing, 3) if crossing is not None else None,
        definition="time to 80 % of the initial value",
        reason=None if crossing is not None else
        f"run ended at {t_h[-1]:.1f} h with {p[-1] / p0:.1%} of initial remaining",
    ).as_dict()

    # --- burn-in and Ts80 ---
    bi, bi_reason = find_burn_in(t_h, p)
    out["burn_in_h"] = round(bi, 3) if bi is not None else None
    out["burn_in_reason"] = bi_reason
    if bi is None:
        out["Ts80"] = MetricResult(
            None, "time to 80 % of the post-burn-in peak", reason=bi_reason
        ).as_dict()
    else:
        idx = int(np.searchsorted(t_h, bi))
        idx = min(idx, len(t_h) - 1)
        peak = float(np.max(p[idx:]))
        sub_t, sub_p = t_h[idx:], p[idx:]
        cross_s = _first_crossing(sub_t, sub_p, 0.8 * peak)
        out["post_burn_in_peak"] = round(peak, 8)
        out["Ts80"] = MetricResult(
            value_h=round(cross_s, 3) if cross_s is not None else None,
            definition="time to 80 % of the post-burn-in peak, measured from "
                       "the start of the run",
            reason=None if cross_s is not None else
            f"run ended with {sub_p[-1] / peak:.1%} of the post-burn-in peak",
        ).as_dict()

    # --- extrapolation, only if the run never reached 80 % ---
    if crossing is None:
        fit = _fit_stretched(t_h, p)
        if fit is None:
            out["T80_extrapolated"] = MetricResult(
                None, "extrapolated T80", extrapolated=True,
                reason="stretched-exponential fit did not converge",
            ).as_dict()
        else:
            _, tau, beta = fit
            t80x = tau * ((-math.log(0.8)) ** (1.0 / beta))
            span = float(t_h[-1])
            out["T80_extrapolated"] = MetricResult(
                value_h=round(t80x, 3),
                definition="extrapolated time to 80 % of initial",
                extrapolated=True,
                model=f"stretched exponential, tau={tau:.1f} h, beta={beta:.3f}",
                reason=(
                    f"EXTRAPOLATED {t80x / span:.1f}x beyond the {span:.0f} h "
                    "measured. Report as an extrapolation."
                    if t80x > span else None
                ),
            ).as_dict()
    else:
        out["T80_extrapolated"] = MetricResult(
            None, "extrapolated T80", extrapolated=True,
            reason="not needed; T80 was reached within the run",
        ).as_dict()

    out["final_fraction_of_initial"] = round(float(p[-1] / p0), 5)
    out["duration_h"] = round(float(t_h[-1]), 3)
    return out


def hysteresis_index(p_reverse: float, p_forward: float) -> float | None:
    """(P_rev - P_fwd) / max(P_rev, P_fwd). Sign convention stated in the docs."""
    denom = max(p_reverse, p_forward)
    return round((p_reverse - p_forward) / denom, 5) if denom > 0 else None
