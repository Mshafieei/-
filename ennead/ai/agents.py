"""ENNEAD AI agents (v5.1) — one dedicated micro-agent per bot.

v5.0 shipped the learning PRIMITIVES (EWMA, AdaptiveBand, RingSignificance)
but wired only one of them (Echo's decay band). v5.1 gives every bot its own
dedicated agent built on those primitives. Constitution (unchanged):
  * learning NEVER silently changes behavior before it has evidence
    (every agent falls back to the config constant while cold);
  * every learned value is publishable through record_metric / state();
  * failure of an agent can never kill its bot — callers wrap in safe_call.
All agents are per-engine-instance (= per-symbol in the dry-live supervisor,
which runs one EnneadEngine per symbol), so "per-symbol learning" needs no
extra keying.

v5.3: ScaleLearner/PathogenTriage gained export_state/load_state so the
honest scale and the recipe-efficacy memory survive supervisor recycles
(persist-block round-trip, default-off until the A/B arms it).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .adaptive import EWMA, AdaptiveBand, RingSignificance, safe_call

__all__ = [
    "ScaleLearner", "JudgeCurator", "LensBandit", "DesireOptimizer",
    "HorizonLearner", "BracketLearner", "RiskSizer",
    "LeakTriage", "PathogenTriage", "PatchMemory", "AnomalyWatcher",
]


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


class ScaleLearner:
    """FOVEA's agent — honest measurement scale (least-squares, v5.1 fix).

    fovea predicts |move_bps| ~= score_scale_bps * |score|. The v5.0
    estimator (EWMA of |realized| / |score|) was statistically wrong: a
    per-sample RATIO gives small-|score| samples the same weight as large
    ones while their ratio explodes (a |score|=0.2 detection realizing
    20bps contributes a ratio of 100), so the EWMA was dominated by
    small-|score| samples (ratios in the 1000s on real tapes), pegged at
    the [lo, hi] clamp cap, and even suggested UP (35 -> 60) while the
    calibration ring said predictions were ~4x OVERSIZED (honest scale
    ~10).

    The statistically correct estimator is the least-squares scale
    through the origin, tracked here as TWO EWMAs:

        honest_scale = E[realized_dir * |score|] / E[|score|^2]
                     = cal_ratio_unclipped * current_scale   (same samples)

    Every sample's num contribution is weighted by its |score| and its
    den contribution by |score|^2, so small-|score| samples can no
    longer dominate. Samples where the market moved AGAINST the
    detection contribute a NEGATIVE num (they must shrink the honest
    scale) — the v5.0 |realized| could never express that.

    Wiring contract (fovea's calibration fold calls observe at maturity):
        realized_bps  the forward move in bps, SIGNED IN THE DETECTION'S
                      DIRECTION, capture-truncated. The fold computes it
                      as side * (close[rec+H] / close[rec] - 1) * 1e4 —
                      the orientation transform realized_in_direction =
                      raw_move * side is applied BY THE FOLD, exactly as
                      for the calibration ring's `real` sample.
        score         |score| — the raw score magnitude behind the
                      ring's pred = scale * |score| sample.
        side          +1 / -1 detection direction (0 = unknown). The
                      signed score is |score| * side; sign(score * side)
                      vs sign(realized_bps) is the same-sign co-movement
                      check. The math consumes the already-oriented
                      realized_bps, so side is a recorded contract field,
                      not a second orientation.
    """

    def __init__(self, alpha: float = 0.05, min_obs: int = 60,
                 shrink_ratio: float = 0.80, grow_ratio: float = 1.25,
                 cooldown: int = 200, lo: float = 5.0, hi: float = 60.0) -> None:
        self._num = EWMA(alpha, min_obs)   # E[realized_dir * |score|]
        self._den = EWMA(alpha, min_obs)   # E[|score|^2]
        self.lo, self.hi = float(lo), float(hi)
        self.shrink_ratio = float(shrink_ratio)
        self.grow_ratio = float(grow_ratio)
        self.cooldown = int(cooldown)
        self._since_last = 10 ** 9
        self.rescales = 0
        self._last_side = 0

    def observe(self, realized_bps: float, score: float, side: int = 0) -> None:
        """Fold one matured detection into the least-squares scale estimate."""
        if realized_bps is None or not math.isfinite(realized_bps):
            return
        s = abs(float(score)) if score is not None else 0.0
        if s < 1e-6:
            return
        try:
            self._last_side = int(side)
        except (TypeError, ValueError):
            self._last_side = 0
        real_dir = float(realized_bps)  # already signed in the detection's direction
        self._num.update(real_dir * s)
        self._den.update(s * s)
        # v5.3.2 (BUGFIX R4 — cooldown unit): the rescale cooldown advances
        # per matured sample (~1/bar). Counting it in suggest() froze the
        # ladder for days — suggest() only fires on the ~5-8% of bars that
        # reach the ic gate (live forensics: ETH sat ~177 ic-events from
        # re-adopting an honest scale its learner already estimated).
        self._since_last += 1

    def suggest(self, current: float) -> float:
        """Possibly-corrected scale; equals current while cold or on cooldown.

        v5.3.2 (BUGFIX R3 — no fabricated scale): a least-squares v <= 0
        (anti-predictive: realized moves OPPOSITE the prediction) used to be
        clipped into a positive scale (clip(v,5,60) -> 5 bps), adopting a
        fabricated "honest" scale, lifting the ic block and mathematically
        sealing the cost gate at a scale the model never earned. A
        non-positive estimate means there is NO honest positive scale:
        return current so the ic_dishonest block stands.
        (R4): the cooldown counter now advances in observe() — see there."""
        num, den = self._num.value, self._den.value
        if num is None or den is None or den <= 1e-12:
            return current  # cold — min_obs not yet met on either stream
        if self._since_last < self.cooldown:
            return current
        v = num / den
        if v <= 0.0:
            return current  # anti-predictive: no honest positive scale exists
        ratio = v / max(current, 1e-9)
        if ratio <= self.shrink_ratio or ratio >= self.grow_ratio:
            new = _clip(v, self.lo, self.hi)
            if abs(new - current) > 1e-9:
                self._since_last = 0
                self.rescales += 1
                return new
        return current

    def state(self) -> Dict[str, object]:
        """Same 4-key shape as v5.0 (dashboards keep working); the value
        under the legacy `ewma_scale` key is now the least-squares scale."""
        num, den = self._num.value, self._den.value
        v = None
        if num is not None and den is not None and den > 1e-12:
            v = num / den
        return {"samples": self._num.n,
                "ewma_scale": None if v is None else round(v, 2),
                "rescales": self.rescales, "ready": v is not None}

    # v5.3 (F1 — scale persistence across supervisor recycles): the honest
    # scale used to die at every ~15-min recycle (a fresh learner starts
    # cold and the 200-call cooldown never elapses again in a 10-25-live-
    # bar session), locking 4/5 live symbols at scale 5 bps with cal ratios
    # pinned at the 2.0 ceiling. export/load round-trips the learner's
    # full internal state so the NEXT session resumes the ladder instead
    # of re-walking it. Both methods are tolerant of garbage (a corrupt or
    # foreign persist block degrades to the fresh learner, never raises).
    def export_state(self) -> Dict[str, object]:
        """Full learner state for the persist block (num/den EWMA internals,
        cooldown counter, rescale count)."""
        return {
            "num": {"v": self._num._v, "s": self._num._s, "n": self._num._n},
            "den": {"v": self._den._v, "s": self._den._s, "n": self._den._n},
            "since_last": self._since_last,
            "rescales": self.rescales,
            "last_side": self._last_side,
        }

    def load_state(self, st: Dict[str, object]) -> bool:
        """Restore from a persist block. Returns True when the state was
        materially restored; False (and NO mutation) on garbage."""
        try:
            if not isinstance(st, dict):
                return False
            num = st.get("num")
            den = st.get("den")
            if not isinstance(num, dict) or not isinstance(den, dict):
                return False
            num_v, num_n = num.get("v"), num.get("n")
            den_v, den_n = den.get("v"), den.get("n")
            if not isinstance(num_n, int) or not isinstance(den_n, int):
                return False
            if num_n < 0 or den_n < 0 or num_n != den_n:
                return False  # the two EWMAs fold the SAME samples
            if num_n == 0:
                return False  # nothing learned — keep the fresh learner
            self._num._v = float(num_v) if isinstance(num_v, (int, float)) else None
            self._num._s = float(num.get("s", 0.0) or 0.0)
            self._num._n = int(num_n)
            self._den._v = float(den_v) if isinstance(den_v, (int, float)) else None
            self._den._s = float(den.get("s", 0.0) or 0.0)
            self._den._n = int(den_n)
            since = st.get("since_last")
            self._since_last = int(since) if isinstance(since, (int, float)) \
                else self._since_last
            rescales = st.get("rescales")
            if isinstance(rescales, (int, float)) and int(rescales) >= 0:
                self.rescales = int(rescales)
            side = st.get("last_side")
            if isinstance(side, (int, float)):
                self._last_side = int(side)
            return True
        except Exception:
            return False


class JudgeCurator:
    """FOVEA's agent — honest judge credit.

    Replaces the fixed payoff_ref=0.05 cliff with RingSignificance, and
    makes the unstable-ring fallback sign-aware: a ring whose recent half
    flipped while its payoff is negative gets 0.25 credit, not the blind
    0.5 half-credit (a leaking judge must not keep full half-credit).
    """

    def __init__(self) -> None:
        self._sig = RingSignificance()
        self._payoffs: Dict[str, EWMA] = {}

    def payoff_ewma(self, judge: str) -> EWMA:
        if judge not in self._payoffs:
            self._payoffs[judge] = EWMA(0.10, 40)
        return self._payoffs[judge]

    def observe(self, judge: str, payoff: float) -> None:
        if payoff is not None and math.isfinite(payoff):
            self.payoff_ewma(judge).update(payoff)

    def significance_floor(self, payoffs: List[float], horizon: int) -> float:
        """Honest |payoff| floor for this ring snapshot (>= 0.10)."""
        return self._sig.floor_for(payoffs, horizon)

    def unstable_fallback(self, payoff: Optional[float]) -> float:
        """wfrac for a ring that failed the stability test."""
        if payoff is None or not math.isfinite(payoff):
            return 0.5
        return 0.5 if payoff >= 0.0 else 0.25

    def state(self) -> Dict[str, object]:
        return {j: (None if e.value is None else round(e.value, 3))
                for j, e in self._payoffs.items()}


class LensBandit:
    """ASSAYER's agent — per-symbol lens weights.

    The config mixes the three loops with fixed weights (level/slope/
    trade). This agent learns a per-loop multiplier from outcome labels:
    whenever a trade closes, each loop gets a label (+1 if that loop's
    value had the same sign as the realized pnl_r, -1 if opposed, 0 if
    either is near zero). Cold = 1.0 multipliers = the config mix.
    """

    def __init__(self, base: Tuple[float, float, float] = (0.25, 0.30, 0.55),
                 floor: float = 0.4, cap: float = 1.6, step: float = 0.05,
                 min_obs: int = 10) -> None:
        self.base = tuple(float(x) for x in base)
        self._bands = [AdaptiveBand(floor, cap, step, min_obs) for _ in range(3)]

    def observe(self, loop_values: Tuple[Optional[float], Optional[float], Optional[float]],
                realized_r: float) -> None:
        if realized_r is None or not math.isfinite(realized_r) or abs(realized_r) < 1e-9:
            return
        r_sign = 1 if realized_r > 0 else -1
        for i in range(3):
            v = loop_values[i] if i < len(loop_values) else None
            if v is None or not math.isfinite(v) or abs(v) < 1e-9:
                continue
            self._bands[i].observe(1 if (v > 0) == (r_sign > 0) else -1)

    def weights(self) -> Tuple[float, float, float]:
        m = [b.multiplier for b in self._bands]
        w = [self.base[i] * m[i] for i in range(3)]
        s = sum(w) or 1.0
        return (w[0] / s, w[1] / s, w[2] / s)

    def state(self) -> Dict[str, object]:
        return {"multipliers": [round(b.multiplier, 3) for b in self._bands],
                "labels": [b.n for b in self._bands],
                "weights": [round(x, 3) for x in self.weights()]}


class DesireOptimizer:
    """TRIGGER's agent — self-calibrating theta.

    Learns a multiplier on theta_hi in [0.8, 1.25] from the outcomes of the
    trades its proposals became. Cold = 1.0 (config theta unchanged).
    """

    def __init__(self, floor: float = 0.80, cap: float = 1.25, step: float = 0.03,
                 min_obs: int = 12) -> None:
        self._band = AdaptiveBand(floor, cap, step, min_obs)

    def observe(self, label: int) -> None:
        self._band.observe(label)

    def multiplier(self) -> float:
        return self._band.multiplier

    def state(self) -> Dict[str, object]:
        return {"multiplier": round(self._band.multiplier, 3),
                "labels": self._band.n, "reason": self._band.reason}


class HorizonLearner:
    """ECHO's agent — counterfactual exit labels.

    Existing echo labels its decay band by the exited trade's pnl_r sign
    (a slow signal). v5.1 adds the counterfactual: after a decay exit, look
    `horizon` bars later; if the position would have clearly improved, the
    exit was premature (label -1: want MORE patience -> decay multiplier
    down); if it would have clearly worsened, the exit saved us (+1).
    """

    def __init__(self, horizon: int = 6, bps_threshold: float = 2.0,
                 floor: float = 0.85, cap: float = 1.20, step: float = 0.03,
                 min_obs: int = 8) -> None:
        self.horizon = int(horizon)
        self.bps_threshold = float(bps_threshold)
        self._band = AdaptiveBand(floor, cap, step, min_obs)

    def label_for(self, exit_price: float, side: int, later_close: Optional[float]) -> int:
        """side: +1 long / -1 short. Returns label or 0 if undecidable."""
        if later_close is None or exit_price is None or side not in (1, -1):
            return 0
        if exit_price <= 0 or later_close <= 0:
            return 0
        markout_bps = (later_close - exit_price) / exit_price * 1e4 * side
        if markout_bps > self.bps_threshold:
            return -1  # exit was premature (price kept paying the thesis)
        if markout_bps < -self.bps_threshold:
            return 1   # exit saved us (price kept going against)
        return 0

    def observe(self, label: int) -> None:
        self._band.observe(label)

    def multiplier(self) -> float:
        return self._band.multiplier

    def state(self) -> Dict[str, object]:
        return {"multiplier": round(self._band.multiplier, 3),
                "labels": self._band.n, "reason": self._band.reason}


class BracketLearner:
    """BREATH's agent — the market's own excursion memory.

    Tracks EWMA of the RAW (pre-clamp) adverse p88 / favorable p80
    percentiles so the dashboard can see when the hand-set bands fight the
    market (the 'forced' flag), and learns a shock-exit multiplier
    suggestion: when shock exits repeatedly fire on FAVORABLE candles
    (scratching winners), suggest a higher shock_mult, clamped [3.0, 5.0].
    Band suggestions stay METRIC-ONLY in v5.1 (no live.json change without
    A/B proof — the engine constitution).
    """

    def __init__(self, alpha: float = 0.10, min_obs: int = 80,
                 shock_floor: float = 3.0, shock_cap: float = 5.0,
                 trigger_rate: float = 0.30, step: float = 0.5) -> None:
        self._adverse = EWMA(alpha, min_obs)
        self._favorable = EWMA(alpha, min_obs)
        self._shock_on_favorable = EWMA(0.20, 6)
        self._shock_floor, self._shock_cap = shock_floor, shock_cap
        self._trigger_rate, self._step = trigger_rate, step
        self._suggested_shock_mult = 3.0

    def observe_percentiles(self, adverse_pct: Optional[float],
                            favorable_pct: Optional[float]) -> None:
        if adverse_pct is not None and math.isfinite(adverse_pct):
            self._adverse.update(adverse_pct)
        if favorable_pct is not None and math.isfinite(favorable_pct):
            self._favorable.update(favorable_pct)

    def observe_shock_exit(self, was_favorable_candle: bool) -> None:
        self._shock_on_favorable.update(1.0 if was_favorable_candle else 0.0)
        rate = self._shock_on_favorable.value
        if rate is None:
            return
        if rate > self._trigger_rate:
            self._suggested_shock_mult = _clip(
                self._suggested_shock_mult + self._step, self._shock_floor, self._shock_cap)
        elif rate < 0.10:
            self._suggested_shock_mult = _clip(
                self._suggested_shock_mult - self._step, self._shock_floor, self._shock_cap)

    def suggested_shock_mult(self, current: float) -> float:
        """Applied by breath as the live shock multiplier (bounded, cold-safe)."""
        return _clip(max(self._suggested_shock_mult, current), self._shock_floor, self._shock_cap)

    def state(self) -> Dict[str, object]:
        a, f = self._adverse.value, self._favorable.value
        return {"adverse_p88_ewma": None if a is None else round(a, 3),
                "favorable_p80_ewma": None if f is None else round(f, 3),
                "shock_on_favorable_rate": None if self._shock_on_favorable.value is None
                else round(self._shock_on_favorable.value, 3),
                "shock_mult_suggested": round(self._suggested_shock_mult, 2)}


class RiskSizer:
    """GATEKEEPER's agent — risk from the recent stream.

    Learns a multiplier in [0.5, 1.5] on the trade-risk stream (win/loss
    labels). The assayer's value_multiplier is applied as a second factor
    (it is 1.0 while its lens is warming, so a cold stack changes nothing).
    """

    def __init__(self, floor: float = 0.5, cap: float = 1.5, step: float = 0.05,
                 min_obs: int = 10) -> None:
        self._band = AdaptiveBand(floor, cap, step, min_obs)

    def observe(self, label: int) -> None:
        self._band.observe(label)

    def multiplier(self) -> float:
        return self._band.multiplier

    def effective_risk_pct(self, base_pct: float, value_multiplier: float) -> float:
        vm = _clip(float(value_multiplier if value_multiplier is not None else 1.0), 0.30, 1.35)
        return float(base_pct) * self._band.multiplier * vm

    def state(self) -> Dict[str, object]:
        return {"multiplier": round(self._band.multiplier, 3),
                "labels": self._band.n, "reason": self._band.reason}


class LeakTriage:
    """CORONER's agent — learned CoD baselines.

    Static config baselines (0.06 default / 0.25 / 0.20) are guesses. This
    agent replaces them with per-CoD EWMA once enough history exists.
    Cold -> the config value.
    """

    def __init__(self, alpha: float = 0.10, min_obs: int = 30) -> None:
        self._baselines: Dict[str, EWMA] = {}
        self._alpha, self._min_obs = alpha, min_obs

    def observe(self, cod: str, count_window: int) -> None:
        if cod not in self._baselines:
            self._baselines[cod] = EWMA(self._alpha, self._min_obs)
        self._baselines[cod].update(count_window)

    def baseline(self, cod: str, config_value: float) -> float:
        e = self._baselines.get(cod)
        v = e.value if e is not None else None
        return float(config_value) if v is None else float(v)

    def state(self) -> Dict[str, object]:
        return {cod: (None if e.value is None else round(e.value, 3))
                for cod, e in self._baselines.items()}


class PathogenTriage:
    """IMMUNE's agent — recipe efficacy memory.

    v4.5 applied the same no-op antibody 7 times without escalating. This
    agent decides retry / escalate / abandon per recipe from outcomes.
    """

    def __init__(self, escalate_after: int = 2, abandon_after: int = 3) -> None:
        self._applied: Dict[str, int] = {}
        self._worked: Dict[str, int] = {}
        self._failed: Dict[str, int] = {}
        self._escalate_after, self._abandon_after = escalate_after, abandon_after

    def record_apply(self, recipe_id: str) -> None:
        self._applied[recipe_id] = self._applied.get(recipe_id, 0) + 1

    def record_outcome(self, recipe_id: str, worked: bool) -> None:
        if worked:
            self._worked[recipe_id] = self._worked.get(recipe_id, 0) + 1
        else:
            self._failed[recipe_id] = self._failed.get(recipe_id, 0) + 1

    def verdict(self, recipe_id: str) -> str:
        fail = self._failed.get(recipe_id, 0)
        applied = self._applied.get(recipe_id, 0)
        if fail >= self._abandon_after:
            return "abandon"
        if fail >= self._escalate_after or applied >= self._escalate_after + 1:
            return "escalate"
        return "retry"

    def state(self) -> Dict[str, object]:
        return {rid: {"applied": self._applied.get(rid, 0),
                      "worked": self._worked.get(rid, 0),
                      "failed": self._failed.get(rid, 0),
                      "verdict": self.verdict(rid)}
                for rid in sorted(set(self._applied) | set(self._failed))}

    # v5.3 (I2 — tallies that survive the recycle): immune's alert/triage
    # memory used to reset at every supervisor restart (live: aggregate
    # immune_alerts showed 0 while the session history held alerts).
    def load_state(self, st: Dict[str, object]) -> bool:
        """Restore recipe-efficacy counters from a persist block. MERGES
        into the current counts (the warm-up replay may already have
        re-recorded some). Tolerant of garbage: returns False untouched."""
        try:
            if not isinstance(st, dict):
                return False
            changed = False
            for rid, entry in st.items():
                if not isinstance(rid, str) or not isinstance(entry, dict):
                    continue
                for bucket, target in (("applied", self._applied),
                                       ("worked", self._worked),
                                       ("failed", self._failed)):
                    val = entry.get(bucket)
                    if isinstance(val, (int, float)) and not isinstance(val, bool) \
                            and int(val) > 0:
                        target[rid] = max(target.get(rid, 0), int(val))
                        changed = True
            return changed
        except Exception:
            return False


class PatchMemory:
    """MAESTRO's agent — patches that survive restarts.

    v5.0 patches are in-memory only (Config.set), so every restart replays
    the whole cadence walk. This agent snapshots applied patches for the
    state persist block and replays them on restore. It NEVER auto-loosens
    gates (the constitution forbids guess-loosening); when the cadence
    governor stays pinned at floor for many reviews it only RAISES a
    requires_human flag for immune to publish.
    """

    def __init__(self, pinned_alert_after: int = 12) -> None:
        self.patches: List[Dict[str, object]] = []
        self._pinned_reviews = 0
        self._pinned_alert_after = int(pinned_alert_after)

    def record(self, path: str, value: object, reason: str) -> None:
        self.patches.append({"path": path, "value": value, "reason": reason})
        self.patches = self.patches[-64:]

    def observe_cadence(self, pinned: bool) -> Optional[str]:
        self._pinned_reviews = self._pinned_reviews + 1 if pinned else 0
        if self._pinned_reviews >= self._pinned_alert_after:
            self._pinned_reviews = 0
            return "cadence_pinned_requires_human"
        return None

    def replay(self, config) -> List[str]:
        out: List[str] = []
        for p in self.patches:
            try:
                config.set(str(p["path"]), p["value"])
                out.append(str(p["path"]))
            except Exception:
                continue
        return out

    def state(self) -> Dict[str, object]:
        return {"patches": self.patches, "pinned_reviews": self._pinned_reviews}


class AnomalyWatcher:
    """SCRIBE's agent — the early-warning organ.

    Scribe taps the bus before anyone else. This agent tracks an EWMA per
    (symbol-agnostic) topic key of the per-bar event rate and raises a
    reason string when a topic goes silent (rate 0 while the EWMA says it
    was alive) or bursts (> ewma + 4*spread).
    """

    def __init__(self, alpha: float = 0.10, min_obs: int = 40,
                 silent_ratio: float = 0.5, burst_sigma: float = 4.0) -> None:
        self._rates: Dict[str, EWMA] = {}
        self._alpha, self._min_obs = alpha, min_obs
        self._silent_ratio = float(silent_ratio)
        self._burst_sigma = float(burst_sigma)

    def check(self, topic_key: str, count_last_window: int, window_bars: int) -> Optional[str]:
        window_bars = max(1, int(window_bars))
        rate = float(count_last_window) / window_bars
        if topic_key not in self._rates:
            self._rates[topic_key] = EWMA(self._alpha, self._min_obs)
            self._rates[topic_key].update(rate)
            return None
        e = self._rates[topic_key]
        e.update(rate)
        v, sp = e.value, e.spread
        if v is not None and v >= self._silent_ratio and rate <= 1e-9:
            return f"{topic_key}:went_silent"
        if v is not None and sp is not None and rate > v + self._burst_sigma * sp:
            return f"{topic_key}:burst"
        return None

    def state(self) -> Dict[str, object]:
        return {k: (None if e.value is None else round(e.value, 4))
                for k, e in self._rates.items()}
