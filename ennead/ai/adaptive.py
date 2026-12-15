"""ENNEAD AI layer (v5.0) — a compact, honest online-learning core.

Every bot can consult this layer instead of a hardcoded constant. Three
primitives, all pure stdlib, all deterministic (no RNG):

  EWMA            — exponentially weighted moving average with a real
                    confidence gate (only updates after min_obs).
  AdaptiveBand    — learns a multiplier inside [floor, cap] from outcome
                    labels (win=+1 / loss=-1 / scratch=0). Moves by
                    ``step`` per label toward whichever side of the band
                    the evidence supports; stays exactly at ``start``
                    until ``min_obs`` labels arrive. This is a lazy
                    1-D learner — it can only push a tunable UP or DOWN
                    within the band the operator already trusts.

  RingSignificance — for fovea's payoff rings: the standard error of a
                    mean over ``n`` OVERLAPPING windows is ~ sigma *
                    sqrt(2*tau/n) with tau the window length; this turns
                    "payoff 0.14 on a ring of 16 effective samples" into
                    an honest significance floor instead of the fixed
                    payoff_ref=0.05 cliff.

Design rules (the ENNEAD constitution applies here too):
  * learning NEVER silently changes behavior before it has evidence
    (min_obs gates every primitive);
  * every learned value is publishable through record_metric so the
    dashboard can show WHAT the engine learned;
  * failure of the AI layer can never kill a bot — bots wrap calls in
    try/except and fall back to the config constant.
"""
from __future__ import annotations

import math
from typing import Callable, Iterable, List, Optional


__all__ = ["EWMA", "AdaptiveBand", "RingSignificance", "safe_call"]


class EWMA:
    """Exponentially weighted tracker with a confidence gate.

    ``value`` returns None until ``n >= min_obs`` — callers fall back to
    their config constant, so a cold learner is invisible by design.
    """

    __slots__ = ("alpha", "min_obs", "_v", "_s", "_n")

    def __init__(self, alpha: float, min_obs: int) -> None:
        self.alpha = float(alpha)
        self.min_obs = int(min_obs)
        self._v: Optional[float] = None
        self._s = 0.0
        self._n = 0

    def update(self, x: float) -> None:
        if x is None or not math.isfinite(x):
            return
        self._n += 1
        if self._v is None:
            self._v = float(x)
        else:
            self._v = self.alpha * float(x) + (1.0 - self.alpha) * self._v
        d = float(x) - self._v
        self._s += d * d

    @property
    def n(self) -> int:
        return self._n

    @property
    def value(self) -> Optional[float]:
        return self._v if self._n >= self.min_obs else None

    @property
    def spread(self) -> Optional[float]:
        """Population std estimate, None until warmed."""
        if self._n < self.min_obs or self._v is None:
            return None
        return math.sqrt(self._s / max(1, self._n))


class AdaptiveBand:
    """A 1-D online learner for one tunable inside an operator-owned band.

    Labels are win/loss/scratch (+1/-1/0). The learned multiplier walks by
    ``step`` per label, but only after ``min_obs`` labels, and only while
    the recent label EWMA says the evidence is not a coin flip
    (|mean label| >= ``min_bias``).

    ``multiplier`` is what callers apply to their base value; it is
    exactly 1.0 until evidence exists, so a cold band never changes
    behavior.
    """

    __slots__ = (
        "floor", "cap", "step", "min_obs", "min_bias", "label_alpha",
        "_m", "_labels", "_n", "_last_reason",
    )

    def __init__(
        self,
        floor: float,
        cap: float,
        step: float,
        min_obs: int,
        min_bias: float = 0.15,
        label_alpha: float = 0.25,
    ) -> None:
        self.floor = float(min(floor, cap))
        self.cap = float(max(floor, cap))
        self.step = float(step)
        self.min_obs = int(min_obs)
        self.min_bias = float(min_bias)
        self.label_alpha = float(label_alpha)
        self._m = 1.0
        self._labels: Optional[float] = None
        self._n = 0
        self._last_reason = "cold"

    def observe(self, label: int) -> None:
        """label: +1 win, -1 loss, 0 scratch. Drives the multiplier."""
        if label not in (-1, 0, 1):
            return
        self._n += 1
        if self._labels is None:
            self._labels = float(label)
        else:
            self._labels = self.label_alpha * float(label) \
                + (1.0 - self.label_alpha) * self._labels
        if self._n < self.min_obs:
            self._last_reason = f"warming({self._n}/{self.min_obs})"
            return
        if abs(float(self._labels)) < self.min_bias:
            self._last_reason = "no-bias"
            return
        direction = 1 if self._labels > 0 else -1
        candidate = self._m + direction * self.step
        if candidate != self._m and self.floor <= candidate <= self.cap:
            self._m = candidate
            self._last_reason = f"{'up' if direction > 0 else 'down'}->{self._m:.3f}"
        else:
            self._last_reason = "banded"

    @property
    def multiplier(self) -> float:
        return self._m

    @property
    def n(self) -> int:
        return self._n

    @property
    def reason(self) -> str:
        return self._last_reason


class RingSignificance:
    """Honest significance floors for overlapping-window payoff rings.

    fovea keeps payoff rings of ``ring_window`` bars sampled every bar
    with a forward horizon of ``horizon`` bars. Consecutive samples share
    ``horizon`` bars, so the effective sample count is roughly
    ``ring_window / horizon``; the SE of the mean payoff scales like
    ``sigma * sqrt(2 * horizon / n_eff)``. This class turns that into the
    minimum |payoff| that should count as real, replacing the fixed
    payoff_ref=0.05 cliff (which let a 0.14 payoff on ~16 effective
    samples buy maximum witness credit).
    """

    def __init__(self) -> None:
        self._history: List[float] = []

    def floor_for(self, payoffs: Iterable[float], horizon: int) -> float:
        """Significance floor for THIS ring snapshot (never below 0.10).

        v5.3.2 (BUGFIX R2 — horizon double-count): the old code divided by
        n_eff = n // horizon AND multiplied by sqrt(2*horizon), counting the
        horizon factor twice: se = sigma*sqrt(2h/(n/h)) = sigma*sqrt(2h^2/n).
        For ring 240 / horizon 15 that is sigma*1.37 — the floor pinned at
        1.0 forever, so no stable judge could ever clear it and wfrac
        collapsed for every honest judge. The overlapping-sample SE of the
        mean payoff is sigma * sqrt(2 * horizon / n) over the n raw
        samples (ring 240 / h 15 -> sigma*0.354)."""
        vals = [float(p) for p in payoffs if p is not None and math.isfinite(p)]
        n = len(vals)
        if n < 8:
            return 0.50  # cold ring: demand strong evidence
        horizon = max(1, int(horizon))
        mean = sum(vals) / n
        var = sum((v - mean) ** 2 for v in vals) / n
        sigma = math.sqrt(max(var, 1e-12))
        se = sigma * math.sqrt(2.0 * horizon / max(1, n))
        self._history.append(se)
        self._history = self._history[-64:]
        return max(0.10, min(1.0, se))

    @property
    def last_se(self) -> Optional[float]:
        return self._history[-1] if self._history else None


def safe_call(fn: Callable[[], float], fallback: float) -> float:
    """AI layer must never kill a bot: fall back to the config constant."""
    try:
        out = fn()
        if out is None or not math.isfinite(out):
            return fallback
        return float(out)
    except Exception:
        return fallback
