"""Degradation metrics.

The consensus statement is explicit that T80 is reported inconsistently: some
authors take it from the initial value, some from a post-burn-in value, and
some extrapolate a run that never reached 80 % without saying so. This module
computes all three and labels which is which, so a number cannot travel
without its definition attached.

  T80     time to 80 % of the initial performance metric
  Ts80    time to 80 % of the post-burn-in peak (the 's' for stabilised)
  T80*    extrapolated T80, only when the run did not reach the threshold,
          always flagged as an extrapolation with the model named, and
          reported with a range from two models fitted to the post-burn-in
          decay, because one model's value alone overstates the certainty

A metric that cannot be computed returns a reason string rather than None, so
a missing value in a report can always be traced to why.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict

import numpy as np

BURN_IN_SLOPE_RATIO = 4.0      # burn-in must decay at least this many times
                               # faster than the decay that follows it
BURN_IN_MIN_LOSS = 0.01        # and lose at least 1 % of initial performance
BURN_IN_END_TAUS = 3.0         # burn-in ends after 3 time constants (95 %)
MIN_POINTS = 8
# These are pvvigil defaults, not values from the consensus statement.


@dataclass
class MetricResult:
    value_h: float | None
    definition: str
    extrapolated: bool = False
    model: str | None = None
    reason: str | None = None
    range_h: list[float] | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def _fit_burn_in(t_h: np.ndarray, y: np.ndarray) -> tuple[float, np.ndarray, float] | None:
    """Least-squares fit of y = c0 + c1 t + c2 exp(-t / tau).

    Linear in (c0, c1, c2) for a given tau, so tau is found by a search over
    a log-spaced grid. Returns (tau, coefficients, sse).
    """
    pos = np.diff(t_h)
    pos = pos[pos > 0]
    if not len(pos):
        return None
    tau_lo = max(float(pos.min()) / 4.0, 1e-3)
    tau_hi = float(t_h[-1]) / 3.0
    if tau_hi <= tau_lo:
        return None
    best = None
    ones = np.ones_like(t_h)
    for tau in np.geomspace(tau_lo, tau_hi, 240):
        X = np.column_stack((ones, t_h, np.exp(-t_h / tau)))
        c, *_ = np.linalg.lstsq(X, y, rcond=None)
        sse = float(np.sum((X @ c - y) ** 2))
        if best is None or sse < best[2]:
            best = (float(tau), c, sse)
    return best


def find_burn_in(t_h: np.ndarray, p: np.ndarray) -> tuple[float | None, str]:
    """Locate the end of burn-in by fitting it, not by eyeballing.

    The first half of the run is fitted with an exponential burn-in on top of
    a linear long-term decay. Burn-in is accepted only if it is a real loss
    of at least BURN_IN_MIN_LOSS that decays at least BURN_IN_SLOPE_RATIO
    times faster than what follows. Its end is BURN_IN_END_TAUS time
    constants, so the estimate is continuous in time rather than snapped to
    the J-V schedule. A curve with no distinct burn-in returns None.
    """
    t_h = np.asarray(t_h, dtype=float)
    p = np.asarray(p, dtype=float)
    if len(t_h) < MIN_POINTS:
        return None, "too few points to locate a burn-in break"
    if not np.isfinite(p[0]) or p[0] <= 0:
        return None, "initial performance is zero or undefined"
    y = p / p[0]
    horizon = 0.5 * float(t_h[-1])
    window = t_h <= horizon
    if window.sum() < MIN_POINTS:
        window = np.ones_like(t_h, dtype=bool)
    fit = _fit_burn_in(t_h[window], y[window])
    if fit is None:
        return None, "burn-in fit did not converge"
    tau, c, _ = fit
    loss, late_slope = float(c[2]), abs(float(c[1]))
    early_slope = loss / tau
    if loss < BURN_IN_MIN_LOSS:
        return None, (
            f"no distinct burn-in: the fitted early loss is {loss:.1%} of "
            f"initial, below the {BURN_IN_MIN_LOSS:.0%} threshold"
        )
    if early_slope < BURN_IN_SLOPE_RATIO * late_slope:
        return None, (
            "no distinct burn-in: the early decay is only "
            f"{early_slope / max(late_slope, 1e-15):.1f}x faster than the "
            f"decay after it (threshold {BURN_IN_SLOPE_RATIO:.0f}x)"
        )
    t_break = BURN_IN_END_TAUS * tau
    if t_break > horizon:
        return None, (
            f"the fitted burn-in would end at {t_break:.0f} h, past half the "
            f"{t_h[-1]:.0f} h run. This is long-term decay, not burn-in; report "
            "Ts80 as unavailable."
        )
    n_early = int(np.sum(t_h <= t_break))
    if n_early < 4:
        return t_break, (
            f"burn-in end at {t_break:.1f} h rests on only {n_early} points; "
            "treat as indicative and characterise more densely early"
        )
    return t_break, "ok"


def _first_crossing(t_h: np.ndarray, p: np.ndarray, level: float) -> float | None:
    for k in range(len(p) - 1):
        if p[k] >= level > p[k + 1]:
            span = p[k] - p[k + 1]
            f = (p[k] - level) / span if span else 0.0
            return float(t_h[k] + f * (t_h[k + 1] - t_h[k]))
    return None


def _fit_stretched(t_h: np.ndarray, p: np.ndarray) -> tuple[float, float, float] | None:
    """Least-squares fit of P(t) = A exp(-(t/tau)^beta), A free.

    A is solved in closed form for each (tau, beta) on a grid. Fitting A
    rather than pinning it to the first point keeps a burn-in from being read
    as the start of the long-term decay.
    """
    mask = np.isfinite(p) & (t_h >= 0)
    if mask.sum() < MIN_POINTS:
        return None
    t, y = t_h[mask], p[mask]
    span = float(t[-1])
    if span <= 0:
        return None
    best = None
    for beta in np.linspace(0.3, 1.6, 53):
        for tau in np.geomspace(span * 0.05, span * 500.0, 150):
            f = np.exp(-((t / tau) ** beta))
            a = float(f @ y / (f @ f))
            sse = float(np.sum((a * f - y) ** 2))
            if best is None or sse < best[0]:
                best = (sse, a, float(tau), float(beta))
    _, a, tau, beta = best
    if a <= 0:
        return None
    return a, tau, beta


def _extrapolate_t80(t_h: np.ndarray, p: np.ndarray, p0: float,
                     burn_in_h: float | None) -> dict:
    """Extrapolated T80 from the post-burn-in decay, with a model range."""
    use = t_h >= (burn_in_h or 0.0)
    if use.sum() < MIN_POINTS:
        use = np.ones_like(t_h, dtype=bool)
    t, y = t_h[use], p[use]
    target = 0.8 * p0
    span = float(t_h[-1])

    stretched = None
    fit = _fit_stretched(t, y)
    if fit is not None:
        a, tau, beta = fit
        if a > target:
            stretched = tau * (math.log(a / target)) ** (1.0 / beta)
    linear = None
    slope, icpt = np.polyfit(t, y, 1)
    if slope < 0:
        linear = (target - icpt) / slope

    if stretched is None:
        return MetricResult(
            None, "extrapolated T80", extrapolated=True,
            reason="stretched-exponential fit did not converge",
        ).as_dict()
    bounds = sorted(x for x in (stretched, linear) if x is not None)
    rng = [round(bounds[0], 1), round(bounds[-1], 1)]
    value = bounds[0]    # report the conservative end: an extrapolated
                         # lifetime should not overstate
    lin_txt = (f"linear {linear:.0f} h" if linear is not None
               else "linear fit not decaying")
    return MetricResult(
        value_h=round(value, 3),
        definition="extrapolated time to 80 % of initial (conservative end "
                   "of the model range)",
        extrapolated=True,
        model=(f"fits to the decay after {burn_in_h or 0:.0f} h: {lin_txt}; "
               f"stretched exponential A exp(-(t/tau)^beta), tau={tau:.1f} h, "
               f"beta={beta:.3f}, {stretched:.0f} h"),
        reason=(
            f"EXTRAPOLATED {value / span:.1f}x beyond the {span:.0f} h "
            f"measured; the two models span {rng[0]:.0f}-{rng[1]:.0f} h. "
            "Report as an extrapolation, with the retained fraction at the "
            "end of the run."
        ),
        range_h=rng,
    ).as_dict()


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
        out["T80_extrapolated"] = _extrapolate_t80(t_h, p, p0, bi)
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
