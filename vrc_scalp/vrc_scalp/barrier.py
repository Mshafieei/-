"""First-passage barrier probabilities (merged from vacuum_edge v0.5.0's
``barrier.py``, which shipped as a dangling, unused file — wired here).

Two views of the same mathematics:

  * ``hitting_prob(drift, vol, distance, horizon)`` — the scalar Brownian
    first-passage probability

        P( max_{t<=T} X(t) >= d ),   X(t) = mu*t + sigma*W(t)

    evaluated in log space on the exponential term so nothing overflows.

  * ``stop_hit_prob(drift_bps, vol_bps, stop_bps, horizon_bars)`` — the
    vectorised *stop-geometry* probability the strategy gates entries on:
    modelling the open-position PnL as a Brownian motion with the calibrated
    expected drift (in the trade's favour, bps per bar) and the realised
    per-bar vol, it is the probability that PnL touches the adverse stop
    (-S bps) at least once inside the trade horizon:

        P( min_{t<=T} (mu*t + sigma*W(t)) <= -S )
      = Phi((-mu*T - S)/(sigma*sqrt(T))) + exp(-2*mu*S/sigma^2)
                                       * Phi((mu*T - S)/(sigma*sqrt(T)))

    This is the honest answer to "is my stop inside the noise?" — a stop
    that sits well inside one horizon-sigma of the current volatility regime
    is not a risk level, it is a random exit.  The pipeline computes this
    per bar (``p_stop``) and ``strategy.maybe_place_entry`` refuses entries
    whose stop-hit probability exceeds ``max_stop_hit_prob``.

    Deliberately one-sided and conservative: it does NOT assume the
    take-profit saves the trade; it only asks whether the *adverse* excursion
    alone reaches the stop inside the horizon.

  * ``race_win_prob(drift_bps, vol_bps, tp_bps, stop_bps)`` — the v1.2.0
    two-sided companion: the closed-form probability that the *take-profit
    barrier is hit before the stop barrier* (the two-barrier race), from the
    same calibrated drift and realised vol the one-sided gate uses:

        P( tau_{+a} < tau_{-b} ),   X(t) = mu*t + sigma*W(t)
          = (1 - e^{-|theta|*b}) / (1 - e^{-|theta|*(a+b)})     for mu >= 0
          = e^{-|theta|*a} * (same ratio)                        for mu < 0
        theta = 2*mu / sigma^2,   driftless limit  ->  b/(a+b)

    All exponentials are of negative arguments, so the evaluation is
    overflow-free by construction (no log-space gymnastics needed).
    The strategy's race gate (v1.2.0) requires this probability to clear
    BOTH an absolute floor and a margin *above the driftless geometry*
    b/(a+b) — i.e. the calibrated edge must materially tilt the bracket's
    race odds before an entry is allowed.  The one-sided ``p_stop`` gate
    stays active alongside it: the race ranks the barriers, the one-sided
    view still guards the time dimension (a race that ends in the time stop
    at neither barrier is not modelled by the race formula — documented,
    guarded by ``p_stop``).

Edge cases are handled explicitly (fail-closed on nonsense):
    S <= 0          -> already at/through the barrier  -> 1.0
    T <= 0          -> cannot reach it in no time     -> 0.0
    sigma == 0      -> deterministic drift            -> 1.0 iff mu*T <= -S
    non-finite in   -> NaN out (the strategy gate rejects NaN)
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

try:                                   # fast vectorised erfc when scipy exists
    from scipy.special import erfc as _erfc
except Exception:                      # no scipy: math.erfc element-wise
    _erfc = np.vectorize(math.erfc, otypes=[float])


def hitting_prob(drift: float, vol: float, distance: float,
                 time_horizon: float) -> float:
    """Probability that X(t)=drift*t+vol*W(t) reaches ``distance`` by T.

    ``vol`` is the standard deviation per sqrt-time-unit (per bar if T is in
    bars).  Nonpositive distance means already at the barrier; nonpositive
    horizon cannot reach it.  (Same formula as vacuum_edge v0.5.0, with an
    explicit finite-input guard.)
    """
    d, t = float(distance), float(time_horizon)
    mu, s = float(drift), abs(float(vol))
    if not all(math.isfinite(x) for x in (d, t, mu, s)):
        return float("nan")
    if d <= 0:
        return 1.0
    if t <= 0:
        return 0.0
    if s == 0:
        return 1.0 if mu > 0 and mu * t >= d else 0.0
    root = s * math.sqrt(t)
    a = (mu * t - d) / root
    b = (-mu * t - d) / root
    phi_a = 0.5 * math.erfc(-a / math.sqrt(2.0))
    # exp(2*mu*d/s^2)*Phi(b) evaluated in log space to avoid overflow
    log_term = (2.0 * mu * d / (s * s)
                + math.log(max(0.5 * math.erfc(-b / math.sqrt(2.0)), 1e-323)))
    if log_term > 709.0:                      # exp would overflow
        term = 1.0
    else:
        term = math.exp(log_term) if log_term < 0 else min(math.exp(log_term), 1.0)
    return min(1.0, max(0.0, phi_a + term))


def stop_hit_prob(drift_bps, vol_bps, stop_bps, horizon_bars: float):
    """Vectorised P(PnL touches the adverse stop within the horizon).

    Parameters are per-bar quantities in bps: ``drift_bps`` = expected PnL
    drift per bar (favourable, >= 0), ``vol_bps`` = per-bar realised vol.
    ``stop_bps`` = adverse distance to the stop (scalar or array-like; since
    v1.2.0 it is the *adaptive per-bar* stop, so it broadcasts against the
    other inputs), ``horizon_bars`` = maximum trade lifetime.  NaN inputs
    propagate to NaN (fail-closed downstream).

    Accepts pandas Series (returns a Series named ``p_stop``) or array-likes
    (returns an ndarray).
    """
    mu = np.asarray(drift_bps, dtype=float)
    s = np.asarray(vol_bps, dtype=float)
    S = np.asarray(stop_bps, dtype=float)
    T = float(horizon_bars)
    try:
        mu, s, S = np.broadcast_arrays(mu, s, S)
    except ValueError:
        raise ValueError("drift_bps, vol_bps and stop_bps must broadcast")

    out = np.full(mu.shape, np.nan, dtype=float)
    ok = np.isfinite(mu) & np.isfinite(s) & np.isfinite(S) & np.isfinite(T) \
        & (S > 0) & (T > 0)
    if ok.any():
        m = mu[ok]
        v = s[ok]
        root = v * np.sqrt(T)
        degenerate = root <= 1e-12            # zero-vol rows: deterministic
        safe_root = np.where(degenerate, 1.0, root)
        a = (-m * T - S) / safe_root
        b = (m * T - S) / safe_root
        phi_a = 0.5 * _erfc(-a / math.sqrt(2.0))
        phi_b = 0.5 * _erfc(-b / math.sqrt(2.0))
        var = np.where(degenerate, 1.0, v * v)
        # exponent -2*mu*S/sigma^2, clipped inside exp()'s safe range
        expo = np.clip(-2.0 * m * S / var, -745.0, 709.0)
        p = phi_a + np.exp(expo) * phi_b
        # deterministic rows: the stop is touched iff the *total* expected
        # move is adverse (mu*T <= -S); a favourable drift never touches it.
        p = np.where(degenerate, (m * T <= -S).astype(float), np.clip(p, 0.0, 1.0))
        out[ok] = p
    if isinstance(drift_bps, pd.Series):
        return pd.Series(out, index=drift_bps.index, name="p_stop")
    return out


def race_win_prob(drift_bps, vol_bps, tp_bps, stop_bps):
    """Vectorised closed-form two-barrier race probability (v1.2.0).

    P(open-trade PnL hits +TP before it hits -STOP), modelling PnL as
    X(t) = mu*t + sigma*W(t) with the calibrated favourable drift ``mu``
    (bps per bar) and the realised per-bar vol ``sigma``:

        theta  = 2*mu / sigma^2
        ratio  = (1 - exp(-|theta|*stop)) / (1 - exp(-|theta|*(tp+stop)))
        P_win  = ratio                          if mu >= 0
        P_win  = exp(-|theta|*tp) * ratio        if mu < 0
        driftless limit (theta -> 0):  P_win = stop / (tp + stop)

    Every exponential is of a nonpositive argument, so nothing overflows.
    Edge cases (fail-closed on nonsense):
        tp <= 0 or stop <= 0 or non-finite in  ->  NaN out
        sigma == 0 (deterministic)             ->  1.0 iff mu > 0,
                                                   0.0 iff mu < 0,
                                                   NaN iff mu == 0
    Accepts pandas Series (returns a Series named ``p_win``) or array-likes
    (returns an ndarray); ``tp_bps``/``stop_bps`` may be scalars or
    array-likes and broadcast against the drift/vol inputs.
    """
    mu = np.asarray(drift_bps, dtype=float)
    s = np.asarray(vol_bps, dtype=float)
    a = np.asarray(tp_bps, dtype=float)
    b = np.asarray(stop_bps, dtype=float)
    try:
        mu, s, a, b = np.broadcast_arrays(mu, s, a, b)
    except ValueError:
        raise ValueError("race_win_prob inputs must broadcast")

    out = np.full(mu.shape, np.nan, dtype=float)
    ok = np.isfinite(mu) & np.isfinite(s) & np.isfinite(a) & np.isfinite(b) \
        & (a > 0) & (b > 0)
    if ok.any():
        m, v, A, B = mu[ok], s[ok], a[ok], b[ok]
        degenerate = v <= 1e-12               # zero-vol rows: drift decides
        safe_var = np.where(degenerate, 1.0, v * v)
        theta = 2.0 * m / safe_var
        abs_theta = np.abs(theta)
        # 1 - e^{-|theta|*stop} and 1 - e^{-|theta|*(tp+stop)}: never overflow
        u = -np.expm1(-abs_theta * B)
        w = -np.expm1(-abs_theta * (A + B))
        with np.errstate(invalid="ignore", divide="ignore"):
            p = u / w          # theta -> 0 rows give 0/0; replaced below
        # theta -> 0: gambler's-ruin geometry  stop/(tp+stop)
        small = abs_theta * (A + B) < 1e-12
        p = np.where(small, B / (A + B), p)
        # adverse drift: discount by the probability of surviving to +tp
        p = np.where(theta < 0, np.exp(-abs_theta * A) * p, p)
        p = np.clip(p, 0.0, 1.0)
        # deterministic rows: favourable drift wins the race, adverse loses,
        # zero drift never reaches either barrier (time stop ends it)
        p = np.where(degenerate,
                     np.where(m > 0, 1.0, np.where(m < 0, 0.0, np.nan)),
                     p)
        out[ok] = p
    if isinstance(drift_bps, pd.Series):
        return pd.Series(out, index=drift_bps.index, name="p_win")
    return out
