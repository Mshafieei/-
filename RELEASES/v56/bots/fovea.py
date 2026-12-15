"""ENNEAD Fovea v2.1 — the VRC signal core, adaptively weighted (VRC-CORE).

Philosophy
----------
v1 replaced the statistical "edge" with INSTANTANEOUS INFORMATION FOCUS
(naive witnesses: EMA cross, ATR percentile, taker-share, range percentile,
1m/5m agreement). v2 (VRC-CORE) swaps the witnesses for the VRC-SCALP
microstructure signal — response-transfer beta, absorption, continuation,
queue pressure, stretch reversion — ported from the `vrc_scalp` package
(response.py / features.py / calibration.py) to this 1-minute
OHLCV+taker-buy feed: stdlib-only, deterministic, HOT-READ.

The 2000-bar/symbol calibration probe (runs/vrc/probe2_results.json) taught
three lessons that shaped v2.1:

  L1  FIXED weights are wrong: fleet IC of the composite was NEGATIVE at
      every horizon (-0.015..-0.038) and per-term IC flips by symbol and
      regime (xfer +0.09 on BTC, -0.10 on SOL). -> ADAPTIVE per-term
      weights driven by each term's own trailing PAYOFF RING: a witness
      is only weighed while the market is measurably paying it; a leaking
      witness decays to zero weight by itself. (This implements the
      roadmap item "reverse-scoring the judges" with VRC's markout-ring
      math, per term.)
  L2  The 1m round-trip toll (13 bps) exceeds the gross markout of almost
      every candidate moment (fleet event net -7..-12 bps). -> the COST
      GATE stays authoritative: e_move (markout-calibrated expected move)
      must cover the toll or the bar cannot fire. Silence in a dead
      regime is the engine being RIGHT, not broken.
  L3  The 8-bar horizon was too short for the signal to express itself
      (H30 markouts were the least negative). -> calibration horizon 15
      bars, matching the engine's actual holding range (echo max_hold
      30, breath TP floor 1.15%).

Seven evidence streams (E in [0, 1] — 0.5 neutral; lean in {-1,0,+1}).
The five DIRECTIONAL judges are the VRC terms, each shown to the focus
geometry ADAPTED (term x wfrac — a zeroed judge is a neutral judge):

  xfer    TRANSMISSION (H1): windowed signed taker aggression
          F = sum(buy-sell)/sum(buy+sell) over `flow_window` bars,
          spoken only through the measured response-transfer beta:
          flow_eff = clip(F * beta_eff, -1, 1).
          beta = Cov(x,y)/Var(x) over the trailing `resp_window` pairs
          (x_u = flow[u-H], y_u = close ret over [u-H,u] in bps — both
          realised at u, causal); beta_eff = clip(beta+/trailing-median,
          0, beta_eff_max). Flow speaks only when pressure currently
          BUYS price movement; otherwise the same flow is routed to...
  absorb  ABSORPTION (H2): aggression that failed to move price, faded.
          M = window ret bps; expected = |beta|*|F|*(w/H)+floor;
          damp = clip(1-|M|/expected, 0, 1); absorption = -F*damp.
  mom     CONTINUATION: tanh(momentum_bps / mom_scale_bps) over
          `mom_lookback` bars (VRC v1.3.0 W3: positive IC on real tapes;
          un-gated — the ring decides).
  imb     QUEUE-PRESSURE PROXY: candle-body position
          2*(close-low)/(high-low)-1, EWMA over `imb_ema` bars (OHLCV
          stand-in for the microprice imbalance term — the L2 book is
          not on this feed).
  rev     STRETCH REVERSION: -tanh(stretch_bps / rev_scale_bps) vs the
          rolling VWAP anchor (`fovea.vwap_window`). VRC shipped this at
          weight 0 (stretch CONTINUES on 1s tapes) — but on 1m bars the
          ring is allowed to disagree; it starts at half credit and must
          EARN its weight like every other judge.
  vol     ATR percentile suitability (regime judge, lean 0) — from v1.
  liq     Range-proxy percentile suitability (regime judge, lean 0).

Adaptive weights (the strengthening):
  every bar records its term vector; H_cal bars later each term folds
  (term, fwd_ret_bps) into its own ring (window `ring_window`). The
  term's payoff = sum(t*r)/sum(|t|*|r|) in [-1, 1] — a bounded
  co-movement. wfrac = clip(payoff/payoff_ref, 0, wfrac_max) once the
  ring holds `ring_min_samples` samples (before that: `wfrac_start`,
  honest half-credit). weight_eff = w_base * wfrac; the composite
  score = sum(weight_eff * term). A judge that leaks decays to zero
  weight AND to a neutral stream (it cannot fire events, cannot inflate
  coherence), so the geometry and the score always agree.

Scores (same geometry as v1 — Trigger/Assayer/Echo contracts untouched):
  coherence = geometric mean of the seven E_i
  clarity   = 1 - mean binary entropy of p=(1+lean*E)/2 over the five
              directional judges
  focus     = coherence * clarity;  side = sign(sum lean*E)

VRC gates (before the classic crossing gate; all HOT-READ):
  G-edge  |score| >= vrc.min_edge
  G-z     |z| >= vrc.min_z (z = score vs its own trailing z_window
          distribution, valid after z_min_periods)
  G-cost  e_move_bps = cal_ratio * scale_eff * |score| >=
          cost_gate_mult * round_trip (2*(fee+slip) from account.*).
          cal_ratio = sum(pred*real)/sum(pred^2) over the capture-
          truncated markout ring (clip [-capture_sl, +capture_tp]),
          neutral 1.0 until cal_min_samples.

v5.1 honesty layer (FOVEA-W1/W2, the D1/D2/D3 cures — measurement
honesty only, NO gate thresholds touched):
  * ScaleLearner (ai.agents): the calibration ring's predictions are
    built with an EFFECTIVE scale (bps per unit |score|) — exactly the
    config value while the learner is cold, re-learned when the ring
    pins at its clip floor. The ic_dishonest block first tries SCALE
    RECOVERY: adopt the learner's honest scale (>= 20% different, warm
    learner, cooldown 200, session cap 6), RESET the ring, re-measure;
    only when the scale cannot be trusted either does the honest block
    stand (silence is correct when the model is genuinely worthless).
  * JudgeCurator (ai.agents): stable rings earn wfrac = payoff /
    significance_floor (RingSignificance SE over ring_window samples
    sharing cal_horizon_bars of overlap — the fixed payoff_ref=0.05
    cliff is gone); unstable rings get a sign-aware fallback (0.5, or
    0.25 when their payoff is negative — a leaking judge must not keep
    half credit). Without the AI layer both fall back to v5.0 values.

Orientation watch: when every mature ring payoff is <= 0 the engine
logs `orientation_suspect` (metric + warn). No gate hardening — the
adaptive weights already starve an inverted/dead signal to silence
(the 144-trade VRC autopsy disease is structurally impossible here:
an inverted term cannot keep its weight).

Event gates, in order (unchanged): VRC gates -> threshold crossing ->
conflict -> same-side cooldown. Wasted-focus bookkeeping unchanged.

Determinism / HOT-READ: all tunables read at use time. Derived series
are append-only pure functions of the closed candles; a structural
signature (windows/lookbacks/scales) forces a full deterministic REPLAY
rebuild on patch, so replay stays bit-identical. `fovea.core` = "vrc"
(default) or "classic" (v1 witnesses, for A/B and rollback).

v5.3: ScaleLearner persistence across supervisor recycles (F1,
``fovea.scale_persist`` — export/load of the honest-scale ladder state)
and shadow detections (F2, ``fovea.shadow_detections`` — blocked
candidates published on ``fovea.shadow`` for the assayer's markout
rings; measurement, never money). Both default-off.
"""
from __future__ import annotations

import math
import sys
from collections import deque
from typing import Any, Deque, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import LONG, SHORT, Candle, Detection, now_ms
from .base import BotBase

# v5.1: fovea's two AI agents live in the OPTIONAL AI layer —
#   ScaleLearner  honest measurement scale (cures the D1 deadlock: the
#                 calibration ring pinned at its 0.25 clip floor because
#                 pred = score * score_scale_bps was ~4x oversized);
#   JudgeCurator  honest judge credit (D2/D3: significance floor instead
#                 of the fixed payoff_ref cliff, sign-aware unstable
#                 fallback instead of the blind 0.5 half-credit).
# If the layer is missing or broken the names become None and every
# wiring point below skips — fovea falls back to pure config semantics
# and can never die because of its own learners.
try:
    from ..ai.agents import JudgeCurator, ScaleLearner
    from ..ai.adaptive import safe_call
except Exception:  # pragma: no cover — absent/broken AI layer
    ScaleLearner = None  # type: ignore[assignment,misc]
    JudgeCurator = None  # type: ignore[assignment,misc]
    safe_call = None  # type: ignore[assignment,misc]

# Canonical evidence-stream keys (fixed order for the streams/leans dicts).
# v2.1 (VRC core): xfer/absorb/mom/imb/rev are the five DIRECTIONAL VRC
# terms; vol/liq are the two regime (suitability) judges carried from v1.
STREAM_KEYS: Tuple[str, ...] = ("xfer", "absorb", "mom", "imb", "rev", "vol", "liq")

# v1 stream keys (the "classic" core) — kept for rollback/A-B.
CLASSIC_STREAM_KEYS: Tuple[str, ...] = ("micro", "vol", "flow", "liq", "xtf")
CLASSIC_DIRECTIONAL_KEYS: Tuple[str, ...] = ("micro", "flow", "xtf")

# Judges that carry a DIRECTION (can stop hedging). The other two (vol, liq)
# are suitability judges: strength only, no vote, clarity never sees them.
DIRECTIONAL_KEYS: Tuple[str, ...] = ("xfer", "absorb", "mom", "imb", "rev")

# The five VRC terms that carry adaptive weights + payoff rings.
TERM_KEYS: Tuple[str, ...] = ("xfer", "absorb", "mom", "imb", "rev")

# Structural tunables: patching any of these forces a deterministic replay
# rebuild of the derived series (keeps HOT-READ fully honest).
_STRUCTURAL_VRC_KEYS: Tuple[str, ...] = (
    "flow_window", "resp_window", "resp_horizon", "norm_window",
    "mom_lookback", "mom_scale_bps", "imb_ema", "rev_scale_bps",
)

# v5.1 (W1): hard per-session cap on learner-driven scale rescales, on top
# of the ScaleLearner's own cooldown (200 suggest() calls) rate limit.
_SCALE_RESCALES_CAP: int = 6

# v5.1 (D1-symmetry): the CEILING pin. The calibration ratio is clipped to
# [cal_min, cal_max] (default [0.25, 2.0]); a ratio at >= 1.9 means the ring
# is pinned at the ceiling — predictions are materially UNDER-sized (e.g.
# after an over-shrunk floor rescale). Recovery must engage from BOTH pins.
_CAL_CEILING_PIN: float = 1.9


class _Pending(NamedTuple):
    """A fired detection awaiting its wasted-focus verdict."""

    id: str
    idx: int
    expires_idx: int


def _ema(series: Sequence[float], span: int) -> float:
    """Recursive EMA over `series`: alpha = 2/(span+1), seed = first value."""
    if not series:
        return 0.0
    n = span if span >= 1 else 1
    alpha = 2.0 / (n + 1.0)
    ema = float(series[0])
    for v in series[1:]:
        ema = alpha * float(v) + (1.0 - alpha) * ema
    return ema


def _binary_entropy(p: float) -> float:
    """H_b(p) = -p*log2(p) - (1-p)*log2(1-p), with 0*log0 = 0."""
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -p * math.log2(p) - (1.0 - p) * math.log2(1.0 - p)


def _percentile_rank(window: Sequence[float], current: float) -> float:
    """Percentile of `current` inside `window` (the window CONTAINS current):
    the fraction of window values strictly below `current`."""
    n = len(window)
    if n <= 0:
        return 0.5
    below = 0
    for v in window:
        if v < current:
            below += 1
    return below / n


def _suitability(percentile: float, ideal: float) -> float:
    """Peak-at-ideal suitability: 1 - |pct - ideal| / ideal, clipped [0, 1]."""
    if ideal <= 0.0:
        return 0.5
    e = 1.0 - abs(percentile - ideal) / ideal
    if e < 0.0:
        return 0.0
    if e > 1.0:
        return 1.0
    return e


def _median(values: Sequence[float]) -> float:
    """Median of a non-empty sequence (average of the middle two on even n)."""
    n = len(values)
    if n <= 0:
        return 0.0
    s = sorted(values)
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return 0.5 * (s[mid - 1] + s[mid])


def _mean_std(values: Sequence[float]) -> Tuple[float, float]:
    """Population mean / std of a sequence (std 0.0 for fewer than 2 points)."""
    n = len(values)
    if n <= 0:
        return 0.0, 0.0
    mu = sum(values) / n
    if n < 2:
        return mu, 0.0
    var = sum((v - mu) * (v - mu) for v in values) / n
    return mu, math.sqrt(max(var, 0.0))


class FoveaBot(BotBase):
    """The detection core, v2.1 — adaptive VRC signal engine. Never trades.

    Per-closed-candle pipeline:
      1. audit expired pending detections (wasted-focus bookkeeping),
      2. append the candle, guard the structural signature (replay rebuild
         on patch),
      3. warm-up guard (`window`): below it -> neutral evidence, no event,
      4. VRC step for the new bar (flow -> beta -> terms -> rings ->
         adaptive weights -> score -> z -> calibration),
      5. streams/leans (adapted terms) -> coherence/clarity/focus/side,
      6. gates: VRC (edge/z/cost) -> crossing -> conflict -> cooldown,
      7. publish the Detection (or fovea.conflict),
      8. metrics + snapshot.
    """

    name = "fovea"

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)
        # -- data + bookkeeping state only (never tunables) ----------------
        self._candles: List[Candle] = []            # closed-bar history
        self._pending: List[_Pending] = []          # awaiting wasted-focus verdict
        self._last_event_idx: Dict[str, Optional[int]] = {LONG: None, SHORT: None}
        self._last_event_focus: Dict[str, float] = {LONG: 0.0, SHORT: 0.0}
        self._s_prev: float = 0.0                   # previous bar's focus
        self._warmup_logged: bool = False
        # -- v2.1 VRC derived series (append-only; pure functions of candles)
        self._flow: List[float] = []                # windowed signed aggression
        self._vpin: List[float] = []                # flow toxicity in [0, 1]
        self._beta: List[Optional[float]] = []      # response-transfer slope (bps)
        self._beta_eff: List[float] = []            # normalised transmission
        self._beta_pos: List[float] = []             # append-only positive betas
        self._terms: List[Optional[Dict[str, float]]] = []   # raw term values
        self._score: List[Optional[float]] = []     # adaptive composite score
        # per-term payoff rings: term -> deque[(term, fwd_ret_bps)]
        self._ring: Dict[str, Deque[Tuple[float, float]]] = {k: deque() for k in TERM_KEYS}
        # in-flight term vectors awaiting maturity: (idx, terms)
        self._ring_pending: Deque[Tuple[int, Dict[str, float]]] = deque()
        # composite calibration ring: (pred, real) capture-truncated
        self._cal_ring: Deque[Tuple[float, float]] = deque()
        # v5.1 (W1): the 4th field is |score| — the quantity that produced
        # the prediction, so the ScaleLearner can observe realized-vs-score
        # even across a scale rescale (its estimate is scale-independent).
        self._cal_pending: Deque[Tuple[int, float, float, float]] = deque()  # (idx, pred, side, |score|)
        self._orientation_warned: bool = False
        self._struct_sig: Tuple[Any, ...] = ()
        # -- last-bar snapshot state (neutral until the first candle) ------
        self._last_idx: Optional[int] = None
        self._ready: bool = False
        self._streams: Dict[str, float] = {k: 0.5 for k in STREAM_KEYS}
        self._leans: Dict[str, int] = {k: 0 for k in STREAM_KEYS}
        self._coherence: float = 0.5
        self._clarity: float = 0.0
        self._focus: float = 0.0
        self._side: int = 0
        self._debug: Dict[str, Any] = {}
        self._vrc_now: Dict[str, Any] = {}
        # -- v5.1 AI agents (W1/W2); None => pure config semantics -----
        self._scale_learner: Optional["ScaleLearner"] = None
        self._judge_curator: Optional["JudgeCurator"] = None
        if ScaleLearner is not None:
            try:
                self._scale_learner = ScaleLearner()
            except Exception:
                self._scale_learner = None
        if JudgeCurator is not None:
            try:
                self._judge_curator = JudgeCurator()
            except Exception:
                self._judge_curator = None
        # W1: the ADOPTED effective prediction scale (bps per unit |score|);
        # None => the HOT-READ config value until the ic_dishonest recovery
        # adopts a re-learned scale (_scale_recovery).
        self._scale_eff_bps: Optional[float] = None
        # W1: learner-driven rescales this session (hard cap above).
        self._scale_rescales: int = 0
        self.record_metric("vrc_scale_rescales", 0.0)
        # v5.3.1: the coroner's CoD-192 calibration_recovery certificate is
        # the one event that proves the CURRENT adopted scale measures
        # healthy again — subscribe so the W1 rescale budget can be re-armed
        # there (evidence-backed; see _on_coroner_cod). Inert unless
        # fovea.scale_reset_on_recovery is set (default 0 = v5.3 behaviour).
        self.subscribe(TOPICS.CORONER_COD, self._on_coroner_cod)

    # ------------------------------------------------------------------ helpers

    def _vrc_cfg(self, key: str, default: float) -> float:
        """HOT-READ a fovea.vrc.* tunable as float."""
        try:
            return float(self.config.get(f"fovea.vrc.{key}", default))
        except (TypeError, ValueError):
            return default

    def _round_trip_bps(self) -> float:
        """Account round-trip toll: 2 x (taker fee + slippage), HOT-READ."""
        fee = float(self.config.get("account.fee_bps", 5.0))
        slip = float(self.config.get("account.slippage_bps", 1.5))
        return 2.0 * (max(fee, 0.0) + max(slip, 0.0))

    def _structural_signature(self) -> Tuple[Any, ...]:
        """Current values of every structural (series-shaping) tunable."""
        vals = [self._vrc_cfg(k, 0.0) for k in _STRUCTURAL_VRC_KEYS]
        vals.append(float(self.config.get("fovea.vwap_window", 60)))
        return tuple(vals)

    # -- main pipeline ---------------------------------------------------------

    def on_candle(self, candle: Candle) -> None:
        """Process one closed bar: audit, evidence, scores, gates, publish."""
        # 1. wasted-focus audit for detections whose TTL already lapsed.
        self._audit_pending(candle.idx)

        # 2. record the closed bar (the only source of truth; CLOSED bars only).
        self._candles.append(candle)
        idx: int = candle.idx
        n: int = len(self._candles)

        # 3. HOT-READ + structural guard: a patch that reshapes the series
        #    triggers a deterministic replay rebuild from the stored history.
        window = max(1, int(self.config.get("fovea.window", 60)))
        core = str(self.config.get("fovea.core", "vrc")).lower()
        if core == "vrc":
            sig = self._structural_signature()
            if sig != self._struct_sig:
                if self._struct_sig:  # not the first build
                    self.log(
                        f"structural patch detected -> replaying VRC series "
                        f"over {n} closed bars",
                        level="warn",
                    )
                self._rebuild_vrc()
                self._struct_sig = sig

        # 4. warm-up guard: neutral evidence until `window` closed bars exist.
        ready = n >= window
        if ready:
            if core == "vrc":
                streams, leans, debug = self._evidence_vrc(n)
            else:
                streams, leans, debug = self._evidence_classic(
                    max(1, int(self.config.get("fovea.ema_fast", 9))),
                    max(1, int(self.config.get("fovea.ema_slow", 21))),
                    max(1, int(self.config.get("fovea.vwap_window", 60))),
                    max(1, int(self.config.get("fovea.atr_len", 14))),
                    max(1, int(self.config.get("fovea.pct_window", 200))),
                    max(1, int(self.config.get("fovea.flow_ema", 10))),
                    float(self.config.get("fovea.ideal_vol_pct", 0.55)),
                    max(1, int(self.config.get("fovea.xtf_bars", 5))),
                )
            if not self._warmup_logged:
                self._warmup_logged = True
                self.log(f"warm-up complete at bar {idx}: {n} closed bars, "
                         f"core={core}, evidence live")
        else:
            streams = {k: 0.5 for k in STREAM_KEYS}
            leans = {k: 0 for k in STREAM_KEYS}
            debug: Dict[str, Any] = {}
        self._ready = ready

        # 5. scores + weighted-vote side.
        coherence = self._coherence_of(streams)
        clarity = self._clarity_of(streams, leans)
        focus = coherence * clarity
        vote = 0.0
        for k in streams:
            vote += leans.get(k, 0) * streams[k]
        side = 1 if vote > 0.0 else (-1 if vote < 0.0 else 0)

        # 6. gauges (they ride the heartbeat so Immune can patrol them).
        self.record_metric("focus_now", focus)
        self.record_metric("coherence_now", coherence)
        self.record_metric("clarity_now", clarity)

        # 7. event gates (only once the guard has lifted).
        if ready:
            self._gates(idx, focus, side, coherence, clarity, streams, leans)

        # 8. carry the bar's state forward (crossing test + snapshot).
        self._s_prev = focus
        self._last_idx = idx
        self._streams = streams
        self._leans = leans
        self._coherence = coherence
        self._clarity = clarity
        self._focus = focus
        self._side = side
        self._debug = debug

    # -- public observability --------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        """Current streams / leans / scores / VRC diagnostics."""
        return {
            "idx": self._last_idx,
            "ready": self._ready,
            "core": str(self.config.get("fovea.core", "vrc")).lower(),
            "streams": dict(self._streams),
            "leans": dict(self._leans),
            "coherence": self._coherence,
            "clarity": self._clarity,
            "focus": self._focus,
            "side": self._side,
            "focus_prev": self._s_prev,
            "vrc": dict(self._vrc_now),
            "events": {
                LONG: self._last_event_idx[LONG],
                SHORT: self._last_event_idx[SHORT],
            },
            "pending": [p.id for p in self._pending],
            "config": {
                "focus_threshold": float(
                    self.config.get("fovea.focus_threshold", 0.4)
                ),
                "cooldown_bars": int(
                    self.config.get("fovea.cooldown_bars", 10)
                ),
                "ttl_bars": int(self.config.get("fovea.ttl_bars", 20)),
            },
            "debug": dict(self._debug),
        }

    # ------------------------------------------------------------------ VRC core

    def _flow_at(self, i: int) -> Tuple[float, float]:
        """Windowed signed aggression + VPIN for bar index i."""
        w = max(1, int(self._vrc_cfg("flow_window", 10)))
        lo = max(0, i - w + 1)
        buy = 0.0
        sell = 0.0
        for c in self._candles[lo:i + 1]:
            b = c.taker_buy if c.taker_buy > 0.0 else 0.0
            s = c.volume - c.taker_buy if c.volume > c.taker_buy else 0.0
            buy += b
            sell += s
        gross = buy + sell
        if gross > 1e-12:
            return (max(-1.0, min(1.0, (buy - sell) / gross)),
                    max(0.0, min(1.0, abs(buy - sell) / gross)))
        return 0.0, 0.0  # dry tape: no opinion

    def _beta_at(self, i: int) -> Tuple[Optional[float], float]:
        """Response-transfer beta + beta_eff for bar i (causal regression).

        Pairs, for u in the trailing resp_window bars: x_u = flow[u-H]
        (aggression observed H bars before u), y_u = close return over
        [u-H, u] in bps. Both sides of every pair are realised at u."""
        W = max(30, int(self._vrc_cfg("resp_window", 120)))
        H = max(1, int(self._vrc_cfg("resp_horizon", 3)))
        if i < H:
            # v5.0 (AI-F6): beta_eff 0.0 while warming — the old 1.0 default
            # donated full transmission credit for ~75 bars on every restart
            # and re-donated it to inverted terms before the ring starved.
            return None, 0.0
        lo = max(H, i - W + 1)
        xs: List[float] = []
        ys: List[float] = []
        for u in range(lo, i + 1):
            x = self._flow[u - H]
            c_now = self._candles[u].close
            c_past = self._candles[u - H].close
            if c_past > 0.0:
                xs.append(x)
                ys.append((c_now / c_past - 1.0) * 1e4)
        if len(xs) < 30:
            return None, 0.0  # v5.0 (AI-F6): no credit until the regression is real
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        cov = 0.0
        var = 0.0
        for x, y in zip(xs, ys):
            dx = x - mx
            cov += dx * (y - my)
            var += dx * dx
        beta = cov / (var + 1e-12) if var > 1e-12 else 0.0
        # adaptive transmission: beta+ over its own trailing median (floored).
        # _beta_pos is the append-only mirror of the positive betas — O(1)
        # here instead of an O(n) scan per bar.
        norm_w = max(30, int(self._vrc_cfg("norm_window", 120)))
        med = _median(self._beta_pos[-norm_w:]) if self._beta_pos else 0.0
        ref = max(float(self._vrc_cfg("beta_ref_bps", 2.0)) * 0.25, 0.25)
        med = max(med, ref)
        beta_eff = 0.0 if beta <= 0.0 else min(beta / med, float(self._vrc_cfg("beta_eff_max", 2.0)))
        return beta, beta_eff

    def _terms_at(self, i: int) -> Optional[Dict[str, float]]:
        """The five raw VRC term values for bar i (None while beta warms)."""
        beta_i = self._beta[i] if i < len(self._beta) else None
        if beta_i is None or i >= len(self._flow):
            return None
        flow_i = self._flow[i]

        # xfer: response-conditioned aggression (H1)
        flow_eff = max(-1.0, min(1.0, flow_i * self._beta_eff[i]))

        # absorb: failed aggression, faded (H2)
        w = max(1, int(self._vrc_cfg("flow_window", 10)))
        H = max(1, int(self._vrc_cfg("resp_horizon", 3)))
        M = 0.0
        if i - w >= 0 and self._candles[i - w].close > 0.0:
            M = (self._candles[i].close / self._candles[i - w].close - 1.0) * 1e4
        expected = abs(beta_i) * abs(flow_i) * (w / H) \
            + max(0.0, self._vrc_cfg("absorb_floor_bps", 1.0))
        damp = 1.0 - abs(M) / expected if expected > 1e-12 else 0.0
        damp = max(0.0, min(1.0, damp))
        absorption = max(-1.0, min(1.0, -flow_i * damp))

        # mom: continuation
        m_lb = max(1, int(self._vrc_cfg("mom_lookback", 5)))
        mom_scale = max(0.5, self._vrc_cfg("mom_scale_bps", 5.0))
        mom = 0.0
        if i - m_lb >= 0 and self._candles[i - m_lb].close > 0.0:
            mom_bps = (self._candles[i].close / self._candles[i - m_lb].close - 1.0) * 1e4
            mom = math.tanh(mom_bps / mom_scale)

        # imb: candle-body queue-pressure proxy, EWMA-smoothed
        imb_span = max(1, int(self._vrc_cfg("imb_ema", 5)))
        bodies: List[float] = []
        for c in self._candles[max(0, i - imb_span * 4 + 1):i + 1]:
            rng = c.high - c.low
            if rng > 0.0 and c.close > 0.0:
                bodies.append(max(-1.0, min(1.0, 2.0 * (c.close - c.low) / rng - 1.0)))
            else:
                bodies.append(0.0)
        imb = _ema(bodies, imb_span) if bodies else 0.0

        # rev: stretch reversion vs the rolling VWAP anchor
        vw_w = max(1, int(self.config.get("fovea.vwap_window", 60)))
        anchor = self._rolling_vwap(vw_w, i)
        rev = 0.0
        if anchor is not None and anchor > 0.0 and self._candles[i].close > 0.0:
            stretch = (self._candles[i].close / anchor - 1.0) * 1e4
            rev_scale = max(1.0, self._vrc_cfg("rev_scale_bps", 10.0))
            rev = -math.tanh(stretch / rev_scale)

        return {"xfer": flow_eff, "absorb": absorption, "mom": mom,
                "imb": imb, "rev": rev}

    def _ring_payoffs(self) -> Dict[str, Optional[float]]:
        """Per-term bounded co-movement payoff over each ring, or None while
        immature: payoff = sum(t*r)/sum(|t|*|r|) in [-1, 1].

        v5.3.2 (BUGFIX R1 — informative maturity): zero-information samples
        (term==0: xfer while beta<=0, absorb/rev on quiet tape) used to count
        toward the ring_min_samples maturity gate while contributing 0/0 to
        num/den — 60 zero samples declared "maturity" and 1-3 real samples
        then published +/-1.0 EXACTLY (live forensics: BTC xfer sat at -1.0
        for 224 consecutive windows, starving the only fleet-positive-IC
        judge via the curator). Maturity is now counted in INFORMATIVE
        samples only."""
        min_n = max(10, int(self._vrc_cfg("ring_min_samples", 60)))
        out: Dict[str, Optional[float]] = {}
        for k in TERM_KEYS:
            ring = self._ring[k]
            num = 0.0
            den = 0.0
            n_info = 0
            for t, r in ring:
                w = abs(t) * abs(r)
                if w > 1e-12:
                    n_info += 1
                    num += t * r
                    den += w
            if n_info < min_n or den <= 1e-12:
                out[k] = None
                continue
            out[k] = num / den
        return out

    def _ring_stable(self, k: str, payoff: float) -> bool:
        """v5.0 (AI-F3): half-split stability test for one payoff ring.

        The ring payoff is a normalised co-movement in [-1, 1] over up to
        ring_window samples; the old fixed payoff_ref=0.05 let a 0.14
        payoff on ~16 effective samples buy maximum (1.5x) witness credit.
        Now the ring is split into an older and a RECENT half: a term earns
        full credit only when the recent half agrees in sign and carries
        at least half the full-ring magnitude — i.e. the payoff is not a
        fossil of a regime that already ended."""
        ring = self._ring.get(k)
        min_n = max(10, int(self._vrc_cfg("ring_min_samples", 60)))
        if not ring or len(ring) < 2 * max(8, min_n // 2):
            return False  # not enough history to split — keep start credit
        half = len(ring) // 2

        def _pf(seq) -> float:
            num = den = 0.0
            for t, r in seq:
                num += t * r
                den += abs(t) * abs(r)
            return num / den if den > 1e-12 else 0.0

        items = list(ring)
        p_recent = _pf(items[half:])
        same_sign = (p_recent * payoff) > 0.0
        strong_enough = abs(p_recent) >= 0.5 * abs(payoff)
        return same_sign and strong_enough

    def _ring_payoff_samples(self, k: str) -> List[float]:
        """v5.1 (W2): one term's ring as per-sample co-movement payoffs.

        Each folded sample contributes +1 (term and forward move agreed)
        or -1 (opposed); zero-term / zero-move samples are skipped — the
        same samples the ring's aggregate payoff (sum(t*r)/sum(|t|*|r|))
        ignores. This is the sample stream whose overlapping-window
        standard error (ring_window samples sharing cal_horizon_bars of
        overlap) RingSignificance turns into the honest significance
        floor."""
        out: List[float] = []
        for t, r in self._ring.get(k, ()):
            if abs(t) * abs(r) > 1e-12:
                out.append(1.0 if (t * r) > 0.0 else -1.0)
        return out

    def _wfracs(self) -> Dict[str, Tuple[float, Optional[float]]]:
        """Adaptive weight fraction per term -> (wfrac, payoff).

        v5.0 (AI-F3): full payoff/ref credit is granted only to
        half-split-stable rings; unstable terms fall back to ``start``
        (half credit) — the engine keeps scalping, but noise judges can
        no longer carry the whole composite.
        v5.1 (W2, JudgeCurator): the fixed payoff_ref=0.05 cliff is
        replaced — when the AI layer is present — by the ring's honest
        significance floor (SE of the mean payoff over ~ring_window /
        cal_horizon_bars effective samples: a 0.14 payoff on ~16 effective
        samples no longer buys 1.5x credit), and the unstable fallback
        becomes sign-aware: a leaking (negative-payoff) unstable ring
        keeps 0.25, not the blind 0.5 half-credit. Without the AI layer
        both paths fall back to the exact v5.0 config values."""
        payoff_ref = max(0.01, self._vrc_cfg("payoff_ref", 0.05))
        wfrac_max = max(0.5, self._vrc_cfg("wfrac_max", 1.5))
        start = min(1.0, max(0.0, self._vrc_cfg("wfrac_start", 0.5)))
        H = max(1, int(self._vrc_cfg("cal_horizon_bars", 15)))
        out: Dict[str, Tuple[float, Optional[float]]] = {}
        for k, payoff in self._ring_payoffs().items():
            if payoff is None:
                out[k] = (start, None)
                continue
            stable = False
            try:
                stable = self._ring_stable(k, payoff)
            except Exception:
                stable = False
            if not stable:
                if self._judge_curator is None or safe_call is None:
                    wfrac = start  # AI layer absent: v5.0 semantics
                else:
                    # sign-aware: negative-payoff unstable rings get 0.25
                    wfrac = safe_call(
                        lambda p=payoff: self._judge_curator.unstable_fallback(p),
                        start,
                    )
                out[k] = (wfrac, payoff)
            else:
                floor = payoff_ref
                if self._judge_curator is not None and safe_call is not None:
                    floor = safe_call(
                        lambda key=k: self._judge_curator.significance_floor(
                            self._ring_payoff_samples(key), H),
                        payoff_ref,
                    )
                out[k] = (max(0.0, min(wfrac_max, payoff / max(floor, 1e-9))), payoff)
        return out

    def _step_vrc(self, i: int) -> None:
        """Advance every derived series to bar i (requires candles[0..i])."""
        flow_i, vpin_i = self._flow_at(i)
        self._flow.append(flow_i)
        self._vpin.append(vpin_i)
        beta_i, beta_eff_i = self._beta_at(i)
        self._beta.append(beta_i)
        self._beta_eff.append(beta_eff_i)
        if beta_i is not None and beta_i > 0.0:
            self._beta_pos.append(beta_i)

        # mature pending term vectors + calibration samples (H bars later).
        # (direct indexing — no per-bar list allocation; the pending queues
        # are bounded by the horizon, so this is O(H) per bar.)
        H = max(1, int(self._vrc_cfg("cal_horizon_bars", 15)))
        ring_w = max(30, int(self._vrc_cfg("ring_window", 240)))
        sl_cap = max(1.0, self._vrc_cfg("capture_sl_bps", 55.0))
        tp_cap = max(1.0, self._vrc_cfg("capture_tp_bps", 115.0))
        still: Deque[Tuple[int, Dict[str, float]]] = deque()
        for rec_idx, terms in self._ring_pending:
            j = rec_idx + H
            if j <= i:
                base = self._candles[rec_idx].close
                if base > 0.0:
                    fwd = (self._candles[j].close / base - 1.0) * 1e4
                    for k, t in terms.items():
                        self._ring[k].append((t, fwd))
                        while len(self._ring[k]) > ring_w:
                            self._ring[k].popleft()
                        # v5.1 (W2): the curator observes every fold's
                        # co-movement payoff (+1 agreed / -1 opposed — the
                        # same samples the aggregate payoff ignores when
                        # either side is zero).
                        if self._judge_curator is not None \
                                and abs(t) * abs(fwd) > 1e-12:
                            try:
                                self._judge_curator.observe(
                                    k, 1.0 if (t * fwd) > 0.0 else -1.0)
                            except Exception:
                                pass
            else:
                still.append((rec_idx, terms))
        self._ring_pending = still

        cal_still: Deque[Tuple[int, float, float, float]] = deque()
        for rec_idx, pred, side, score_abs in self._cal_pending:
            j = rec_idx + H
            if j <= i:
                base = self._candles[rec_idx].close
                if base > 0.0:
                    real = side * (self._candles[j].close / base - 1.0) * 1e4
                    real = max(-sl_cap, min(tp_cap, real))
                    self._cal_ring.append((pred, real))
                    while len(self._cal_ring) > ring_w:
                        self._cal_ring.popleft()
                    # v5.1 (W1, C0-fix): the ScaleLearner observes the
                    # realized forward move against the score that
                    # produced the prediction. `real` is already SIGNED
                    # IN THE DETECTION'S DIRECTION (the fold computes
                    # side * fwd) and capture-truncated — the exact
                    # (pred, real) pair the calibration ring folds, so
                    # the learner's least-squares scale is identical to
                    # cal_ratio_unclipped * current_scale on the same
                    # samples. `side` rides along as the direction
                    # record (the wiring contract: the signed score is
                    # |score| * side).
                    if self._scale_learner is not None:
                        try:
                            self._scale_learner.observe(real, score_abs, side)
                        except Exception:
                            pass
            elif j > i:
                cal_still.append((rec_idx, pred, side, score_abs))
            # source bar price unavailable -> drop (bounded memory)
        self._cal_pending = cal_still

        # terms + adaptive score for bar i
        terms = self._terms_at(i)
        self._terms.append(terms)
        if terms is None:
            self._score.append(None)
        else:
            wf = self._wfracs()
            score = 0.0
            for k in TERM_KEYS:
                w_base = self._vrc_cfg(f"w_{k}", _W_DEFAULTS.get(k, 0.0))
                score += w_base * wf[k][0] * terms[k]
            self._score.append(max(-6.0, min(6.0, score)))
            self._ring_pending.append((i, dict(terms)))
            s = self._score[i]
            if s is not None:
                # v5.1 (W1): ring predictions are built with the EFFECTIVE
                # (honest) scale — the HOT-READ config value until the
                # ScaleLearner re-learns it (ic_dishonest recovery), so the
                # ring's inputs and the cost gate's e_move always share one
                # scale. The |score| rides along for the learner's fold.
                scale = self._scale_eff()
                self._cal_pending.append(
                    (i, scale * abs(s), 0.0 if s == 0 else (1.0 if s > 0 else -1.0),
                     abs(s)))

    def _rebuild_vrc(self) -> None:
        """Deterministic full replay of the derived series from candle 0.

        Rings evolve exactly as they would have live, so the rebuild is
        bit-identical to an uninterrupted session over the same candles.
        v5.1: the AI agents are series-shaped state too — they are reset
        and re-fed by the replay (every fold observed exactly once), so
        the rebuild promise extends to the learners. The ADOPTED scale
        and the session rescale counter are session state and survive."""
        self._flow = []
        self._vpin = []
        self._beta = []
        self._beta_eff = []
        self._beta_pos = []
        self._terms = []
        self._score = []
        self._ring = {k: deque() for k in TERM_KEYS}
        self._ring_pending = deque()
        self._cal_ring = deque()
        self._cal_pending = deque()
        # Reset + replay the agents too — but never RESURRECT a disabled
        # one (None means "AI layer absent/disabled": the constitution's
        # cold/fallback semantics must survive a rebuild).
        had_learner = self._scale_learner is not None
        had_curator = self._judge_curator is not None
        self._scale_learner = None
        self._judge_curator = None
        if had_learner and ScaleLearner is not None:
            try:
                self._scale_learner = ScaleLearner()
            except Exception:
                self._scale_learner = None
        if had_curator and JudgeCurator is not None:
            try:
                self._judge_curator = JudgeCurator()
            except Exception:
                self._judge_curator = None
        for i in range(len(self._candles)):
            self._step_vrc(i)

    def _cal_ratio(self) -> Tuple[float, int, Optional[float]]:
        """Least-squares markout scale through the origin, clipped; neutral
        1.0 with fewer than cal_min_samples mature samples.

        v5.1 (W1): also returns the UNCLIPPED ratio (None while neutral) —
        the heartbeat metric publishes it so the coroner can see how deep
        below the clip floor a ring actually is. The clipped value (first
        element) keeps feeding the gates with exact v5.0 semantics."""
        min_n = max(1, int(self._vrc_cfg("cal_min_samples", 60)))
        lo = max(0.05, self._vrc_cfg("cal_min", 0.25))
        hi = max(lo, self._vrc_cfg("cal_max", 2.0))
        n = len(self._cal_ring)
        if n < min_n:
            return 1.0, n, None
        num = 0.0
        den = 0.0
        for p, r in self._cal_ring:
            num += p * r
            den += p * p
        if den <= 1e-12:
            return 1.0, n, None
        raw = num / den
        return max(lo, min(hi, raw)), n, raw

    def _scale_eff(self) -> float:
        """The EFFECTIVE prediction scale (bps per unit |score|) — v5.1 (W1).

        Used everywhere the prediction scale is applied — building the
        calibration ring's ``pred`` samples and the cost gate's e_move —
        so the ring's inputs and its consumer always share one scale.
        While the ScaleLearner is cold (or the AI layer is absent) this is
        EXACTLY the HOT-READ config value (fovea.vrc.score_scale_bps): a
        cold learner is invisible by design. After an ic_dishonest
        recovery (_scale_recovery) it is the learner's re-learned scale;
        scale changes only ever happen there, so each one travels with
        its calibration-ring reset (no mixed-scale ring, no measurement
        left un-reset)."""
        if self._scale_eff_bps is not None:
            return self._scale_eff_bps
        return max(0.5, self._vrc_cfg("score_scale_bps", 35.0))

    def _scale_recovery(self, pin: str = "floor") -> bool:
        """v5.1 (W1): the D1 deadlock cure — SCALE HONESTY, not gate-loosening.

        v5.1 (D1-symmetry): engages from BOTH clip pins. The original floor
        side fires where the ic_dishonest hard block is about to engage
        (cal_n >= cal_min_samples and cal_ratio < ic_block_ratio) — a ratio
        pinned at the clip floor usually means the predictor's scale is
        mismeasured (~4x oversized: pred = |score| * score_scale_bps with
        a hand-set scale), not that the model is worthless. The CEILING
        side (pin="ceiling", cal_ratio >= _CAL_CEILING_PIN) is the mirror:
        after a floor rescale the ring re-measures with the new scale, and
        if that scale is UNDER-sized the LS ratio drifts up and pins at
        cal_max — from which the floor side can never re-fire, so without
        the ceiling engagement the learner's suggest() is never called
        again and the engine locks at a wrong scale forever.

        Same discipline from either pin: if the ScaleLearner is warm and
        proposes a materially different scale (>= 20%), then adopt the
        honest scale, reset the calibration ring (and its in-flight
        old-scale preds) so it re-measures, and count the rescale — the
        learner's cooldown (200 suggest() calls) rate-limits and the
        session cap (_SCALE_RESCALES_CAP) bounds it. Returns False — the
        floor caller engages the honest ic block — when the scale cannot
        be trusted either (learner cold / on cooldown / inside its
        shrink-grow bands / capped): silence is correct when the model is
        genuinely worthless, but a mismeasured scale must be re-learned."""
        learner = self._scale_learner
        if learner is None or safe_call is None:
            return False
        try:
            ready = bool(learner.state().get("ready"))
        except Exception:
            return False
        if not ready:
            return False
        current = self._scale_eff()
        suggested = safe_call(lambda: learner.suggest(current), current)
        if abs(suggested - current) <= 1e-9:
            return False  # learner on cooldown / within its shrink-grow bands
        if abs(suggested - current) < 0.20 * max(current, 1e-9):
            return False  # not material — keep the honest block
        if self._scale_rescales >= _SCALE_RESCALES_CAP:
            return False  # session hard cap
        old = current
        # (a) adopt the honest scale + (b) reset the ring for re-measurement
        # (the in-flight preds are old-scale by construction — drop them).
        self._scale_eff_bps = float(suggested)
        self._cal_ring.clear()
        self._cal_pending.clear()
        # (c) count (the learner's own cooldown rate-limits on top of this).
        self._scale_rescales += 1
        # (d) say it once, loudly — the exact stderr line from the v5.1
        # interface contract (self.log at info: the engine sink only
        # mirrors warn/error to stderr, so stderr sees this line once).
        # v5.1 (D1-symmetry): the pin rides the line (floor / ceiling).
        print(
            f"fovea: scale rescaled {old:g}\u2192{suggested:g} bps "
            f"(cal pinned at {pin}); calibration ring reset for re-measurement",
            file=sys.stderr,
        )
        self.log(
            f"scale rescaled {old:g}\u2192{suggested:g} bps (cal pinned at "
            f"{pin}); calibration ring reset for re-measurement "
            f"(rescale #{self._scale_rescales}/{_SCALE_RESCALES_CAP})",
            level="info",
        )
        # (e) publish.
        self.record_metric("vrc_scale_rescales", float(self._scale_rescales))
        return True

    def _scale_reset_on_recovery(self) -> bool:
        """v5.3.1: fovea.scale_reset_on_recovery (default 0 = v5.3
        behaviour). HOT-READ at event time, mirroring the other fovea
        feature keys, so a maestro patch applies without a restart."""
        try:
            return bool(int(self.config.get("fovea.scale_reset_on_recovery", 0) or 0))
        except (TypeError, ValueError):
            return False

    def _on_coroner_cod(self, payload: Any, meta: Dict[str, Any]) -> None:
        """v5.3.1 — re-arm the W1 scale-rescale budget on CoD-192.

        The W1 session cap (_SCALE_RESCALES_CAP) bounds the rescale ladder
        and F1 chains its counter across recycles — but nothing anywhere
        reset it, so one full death->recovery cycle permanently exhausts
        the ladder: a SECOND mismeasurement era could never re-learn its
        honest scale and the ic_dishonest block would stand forever
        (honest, but needlessly deaf — the exact lock the v5.1 D1 cure
        existed to break). The coroner's CoD-192 certificate is the one
        event that proves the CURRENT adopted scale measures healthy again
        (unclipped ratio >= 1.0 on a mature ring, n >= 60): the budget it
        refills is evidence-backed, and every later rescale still pays the
        same W1 discipline (materiality >= 20%, learner cooldown, the same
        hard cap). Pure state repair — no gate loosened, no threshold
        touched; inert unless fovea.scale_reset_on_recovery is set."""
        try:
            if not self._scale_reset_on_recovery():
                return
            if not isinstance(payload, dict):
                return
            primary = payload.get("primary")
            codes = payload.get("codes")
            if primary != 192 and not (isinstance(codes, list) and 192 in codes):
                return
            if self._scale_rescales <= 0:
                return  # budget already full — nothing to re-arm
            self._scale_rescales = 0
            self.record_metric("vrc_scale_rescales", 0.0)
            self.inc_metric("scale_budget_rearmed")
            self.log(
                "scale rescale budget re-armed by CoD-192 calibration "
                "recovery — the adopted scale measured healthy (unclipped "
                "ratio >= 1.0 on a mature ring)",
                level="info",
            )
        except Exception:
            pass  # observability-only handler: never disturb the bus

    # ------------------------------------------------------------------ #
    # v5.3 (F1 — ScaleLearner persistence across supervisor recycles)
    # ------------------------------------------------------------------ #

    def scale_learner_export(self) -> Optional[Dict[str, Any]]:
        """The full scale-learning state for the per-symbol persist block:
        the learner's internals (num/den EWMAs, cooldown counter, rescale
        count) PLUS the ADOPTED effective scale and this session's rescale
        counter, so the next session resumes the ladder instead of
        re-walking 35->5 and locking. Returns None when the AI layer is
        absent; NEVER raises (the snapshot path calls this every ~2s)."""
        try:
            learner = self._scale_learner
            if learner is None:
                return None
            st = None
            if hasattr(learner, "export_state"):
                st = learner.export_state()
            if not isinstance(st, dict):
                return None
            out: Dict[str, Any] = {"learner": st}
            out["scale_eff_bps"] = (
                float(self._scale_eff_bps)
                if self._scale_eff_bps is not None else None
            )
            out["scale_rescales"] = int(self._scale_rescales)
            return out
        except Exception:
            return None

    def scale_learner_load(self, st: Any) -> bool:
        """Restore the scale-learning state AFTER the warm-up replay (the
        replay rebuilds a fresh learner; this then overwrites its internals
        and re-adopts the persisted effective scale, replaying the ring
        reset exactly once — the same adopt+reset discipline as
        _scale_recovery). Mirrors the live call-site contract: never
        raises, returns False untouched on garbage."""
        try:
            if not isinstance(st, dict):
                return False
            learner = self._scale_learner
            if learner is None or not hasattr(learner, "load_state"):
                return False
            loaded = bool(learner.load_state(st.get("learner")))
            eff = st.get("scale_eff_bps")
            if isinstance(eff, (int, float)) and not isinstance(eff, bool) \
                    and float(eff) > 0.0 and math.isfinite(float(eff)):
                eff = float(eff)
                # Re-adopt the persisted scale + reset the calibration ring
                # for re-measurement (its warm-up preds were cut with the
                # config scale; a mixed-scale ring would be dishonest).
                if abs(eff - self._scale_eff()) > 1e-9:
                    self._scale_eff_bps = eff
                    self._cal_ring.clear()
                    self._cal_pending.clear()
                    self.log(
                        f"scale learner restored: adopted scale {eff:g} bps "
                        "(calibration ring reset for re-measurement)",
                        level="info",
                    )
            rescales = st.get("scale_rescales")
            if isinstance(rescales, (int, float)) and not isinstance(rescales, bool) \
                    and int(rescales) >= 0:
                self._scale_rescales = int(rescales)
                self.record_metric(
                    "vrc_scale_rescales", float(self._scale_rescales))
            if loaded:
                self.inc_metric("scale_learner_restored")
            return loaded or self._scale_eff_bps is not None
        except Exception:
            return False

    def _shadow_enabled(self) -> bool:
        """v5.3 (F2): fovea.shadow_detections (default 0 = v5.2 silence)."""
        try:
            return bool(int(self.config.get("fovea.shadow_detections", 0) or 0))
        except (TypeError, ValueError):
            return False

    def _publish_shadow(self, idx: int, side: int, s: float,
                        reason: str) -> None:
        """v5.3 (F2 — shadow detection): a blocked candidate as a
        MEASUREMENT record. The assayer matures these into its markout
        rings (the only honest way to break its samples=0 deadlock without
        spending money); Trigger does NOT subscribe — no desire, no
        bracket, no money. Lightweight by design: idx/side/score/focus +
        the blocking reason and the gate inputs the assayer may split on."""
        v = self._vrc_now
        self.inc_metric("shadow_published")
        self.inc_metric(f"shadow_blocked_{reason}")
        self.bus.publish(TOPICS.FOVEA_SHADOW, {
            "idx": idx,
            "side": LONG if side > 0 else SHORT,
            "score": v.get("score"),
            "focus": float(s),
            "blocked_by": reason,
            "z": v.get("z"),
            "e_move_bps": v.get("e_move_bps"),
            "cal_ratio": v.get("cal_ratio"),
            "cal_n": v.get("cal_n"),
            "ts": now_ms(),
        })

    def _evidence_vrc(
        self, n: int
    ) -> Tuple[Dict[str, float], Dict[str, int], Dict[str, Any]]:
        """The seven VRC witnesses for the newest bar (index n-1)."""
        # 1. advance the derived series by exactly this bar
        while len(self._flow) < n:
            self._step_vrc(len(self._flow))
        i = n - 1

        terms = self._terms[i] or {}
        wf = self._wfracs()
        score = self._score[i]

        # 2. adapted stream terms: a zeroed judge is a neutral judge
        dead = max(0.0, self._vrc_cfg("term_deadband", 0.08))
        streams_dir: Dict[str, Tuple[float, int]] = {}
        for k in TERM_KEYS:
            t = terms.get(k, 0.0)
            wfrac = min(1.0, wf[k][0])   # streams cap at full credit
            st = t * wfrac
            e = 0.5 + 0.5 * min(1.0, abs(st))
            lean = 1 if st > dead else (-1 if st < -dead else 0)
            streams_dir[k] = (e, lean)

        # 3. regime judges (from v1): ATR + range percentile suitability
        atr_len = max(1, int(self.config.get("fovea.atr_len", 14)))
        pct_window = max(1, int(self.config.get("fovea.pct_window", 200)))
        ideal = float(self.config.get("fovea.ideal_vol_pct", 0.55))
        trs = self._true_ranges()

        def _atr(k: int) -> float:
            lo = k - atr_len + 1
            if lo < 0:
                lo = 0
            seg = trs[lo:k + 1]
            return sum(seg) / len(seg)

        atr_window = [_atr(k) for k in range(max(0, n - pct_window), n)]
        vol_pct = _percentile_rank(atr_window, atr_window[-1])
        vol_e = _suitability(vol_pct, ideal)

        def _rp(c: Candle) -> float:
            if c.close > 0.0:
                return abs(c.high - c.low) / c.close
            return 0.0

        rp_window = [_rp(c) for c in self._candles[max(0, n - pct_window):]]
        liq_pct = _percentile_rank(rp_window, rp_window[-1])
        liq_e = _suitability(liq_pct, ideal)

        streams = {
            "xfer": streams_dir["xfer"][0], "absorb": streams_dir["absorb"][0],
            "mom": streams_dir["mom"][0], "imb": streams_dir["imb"][0],
            "rev": streams_dir["rev"][0], "vol": vol_e, "liq": liq_e,
        }
        leans = {
            "xfer": streams_dir["xfer"][1], "absorb": streams_dir["absorb"][1],
            "mom": streams_dir["mom"][1], "imb": streams_dir["imb"][1],
            "rev": streams_dir["rev"][1], "vol": 0, "liq": 0,
        }

        # 4. z-score of the adaptive score
        z = 0.0
        z_valid = False
        if score is not None:
            z_w = max(30, int(self._vrc_cfg("z_window", 300)))
            z_min = max(10, int(self._vrc_cfg("z_min_periods", 60)))
            hist = [s for s in self._score[-z_w:] if s is not None]
            if len(hist) >= z_min:
                mu, sd = _mean_std(hist)
                if sd > 1e-9:
                    z = (score - mu) / sd
                    z_valid = True

        cal_ratio, cal_n, cal_raw = self._cal_ratio()
        # v5.1 (W1): e_move shares the ring's EFFECTIVE scale, so the cost
        # gate measures the same prediction the calibration ring scored.
        e_move = cal_ratio * self._scale_eff() * abs(score or 0.0)

        # orientation watch: every mature ring leaking at once -> say it once
        payoffs = {k: wf[k][1] for k in TERM_KEYS}
        mature = [p for p in payoffs.values() if p is not None]
        if len(mature) == len(TERM_KEYS) and all(p <= 0.0 for p in mature):
            if not self._orientation_warned:
                self._orientation_warned = True
                self.record_metric("orientation_suspect", 1.0)
                self.log(
                    "orientation suspect: every mature judge ring payoff <= 0 "
                    f"({ {k: round(p, 3) for k, p in payoffs.items()} }) — "
                    "adaptive weights starved them; engine standing aside",
                    level="warn",
                )
        else:
            self._orientation_warned = False

        self._vrc_now = {
            "score": score,
            "z": z,
            "z_valid": z_valid,
            "flow_norm": self._flow[i],
            "beta_bps": self._beta[i],
            "beta_eff": self._beta_eff[i],
            "terms": dict(terms),
            "wfrac": {k: round(wf[k][0], 3) for k in TERM_KEYS},
            "payoff": {k: (round(p, 4) if p is not None else None)
                       for k, p in payoffs.items()},
            "vpin": self._vpin[i],
            "cal_ratio": cal_ratio,
            "cal_n": cal_n,
            "scale_eff_bps": self._scale_eff(),
            "e_move_bps": e_move,
            "round_trip_bps": self._round_trip_bps(),
        }
        self.record_metric("vrc_score_now", float(score or 0.0))
        self.record_metric("vrc_z_now", float(z))
        self.record_metric("vrc_beta_eff", float(self._beta_eff[i]))
        # v5.1 (W1): UNCLIPPED calibration ratio whenever the ring can
        # measure (else the clipped/neutral value) — this is the coroner's
        # CoD-191 interface; the gates keep the clipped value.
        self.record_metric(
            "vrc_cal_ratio", float(cal_raw if cal_raw is not None else cal_ratio))
        self.record_metric("vrc_cal_n", float(cal_n))
        self.record_metric("vrc_e_move_bps", float(e_move))
        # v5.1 (W1/W3): the effective scale + agent state ride the
        # heartbeat (scale_learner / judge_payoff_ewma are small state
        # dicts; non-float metric values are established here — cf.
        # gatekeeper's "state" and scribe's "journal_path").
        self.record_metric("vrc_scale_eff_bps", float(self._scale_eff()))
        try:
            if self._scale_learner is not None:
                self.record_metric("scale_learner", self._scale_learner.state())
            if self._judge_curator is not None:
                self.record_metric(
                    "judge_payoff_ewma", self._judge_curator.state())
        except Exception:
            pass  # agent observability must never kill the bar

        debug: Dict[str, Any] = {
            "flow_norm": self._flow[i],
            "beta_bps": self._beta[i],
            "beta_eff": self._beta_eff[i],
            "score": score,
            "z": z,
            "cal_ratio": cal_ratio,
            "cal_n": cal_n,
            "e_move_bps": e_move,
            "wfrac": self._vrc_now["wfrac"],
            "payoff": self._vrc_now["payoff"],
            "vol_pct": vol_pct,
            "liq_pct": liq_pct,
            "atr_now": atr_window[-1],
        }
        return streams, leans, debug

    def _vrc_gates_ok(self, side: int = 0) -> Tuple[bool, str]:
        """The VRC strengthening gates: direction / edge / signed-z /
        honesty-IC / cost.

        v5.0 (AI-F1/F2): every gate is now SIGNED. The old abs() checks
        let a composite fire LONG while its own score was bearish — the
        live state showed score -0.076 with a LONG vote. A candidate now
        needs its own score, z and edge on the SAME side as the vote.

        Returns (ok, reason); the blocking reason is counted as a metric so
        the dashboard and Immune can see WHICH gate is vetoing."""
        v = self._vrc_now
        score = v.get("score") or 0.0
        sgn = 1 if side >= 0 else -1  # side==0 keeps legacy abs() behaviour
        min_edge = max(0.0, self._vrc_cfg("min_edge", 0.10))
        if sgn != 0 and (score * sgn) <= 0.0:
            return False, "direction"
        if abs(score) < min_edge:
            return False, "edge"
        if not v.get("z_valid", False):
            return False, "z_warmup"
        z_now = float(v.get("z", 0.0))
        min_z = max(0.0, self._vrc_cfg("min_z", 1.5))
        if sgn != 0:
            # v5.0 (AI-F1): a LONG needs an unusually STRONG bullish z, not
            # merely an |z| outlier (a weak-mean regime made z=-1.6 pass).
            if z_now * sgn < min_z:
                return False, "z"
        elif abs(z_now) < min_z:
            return False, "z"
        # v4.5 (AUTOPSY-V45 FIX-5): honest-IC hard block. v4.4 inherited the
        # original VRC stack's honesty discipline only as a WARN
        # (orientation_suspect) — the port dropped the honest-IC stand-down.
        # Live forensics: vrc_cal_ratio sat at its 0.25 clip floor on all 5
        # symbols (realized moves <= 25% of the model's prediction) while
        # the engine kept trading and donating the 13bps toll. When the
        # calibration ring — with enough samples — says realization is below
        # ic_block_ratio of prediction, every entry from this core is a
        # donation: stand down (block detections) until calibration
        # recovers. ic_block_ratio = 0 disables (A/B rollback switch).
        # v5.1 (W1): before standing down, try SCALE HONESTY (not
        # gate-loosening): a pinned ratio with a warm ScaleLearner
        # proposing a materially different scale is a MEASUREMENT error,
        # not a worthless model — adopt the honest scale, reset the ring,
        # re-measure (learner cooldown=200 + session cap 6 rate-limit).
        # If the scale cannot be trusted either, the honest block stands:
        # silence is correct when the model is genuinely worthless.
        ic_block = max(0.0, self._vrc_cfg("ic_block_ratio", 0.40))
        # v56 (R6): the calibration snapshot is hoisted out of the ic_block
        # branch — the CEILING-pin scale recovery below must stay armed even
        # when ic_block_ratio = 0 (the A/B rollback switch must not disable
        # SCALE HONESTY: with ic_block off, a ratio pinned at cal_max could
        # never re-learn and e_move would stay overstated up to 8x).
        cal_n = int(v.get("cal_n", 0) or 0)
        cal_min_n = max(10, int(self._vrc_cfg("cal_min_samples", 60)))
        cal_ratio_now = float(v.get("cal_ratio", 1.0) or 0.0)
        if ic_block > 0.0 and cal_n >= cal_min_n and cal_ratio_now < ic_block:
            if not self._scale_recovery():
                return False, "ic_dishonest"
            # recovered: the remaining gates for THIS bar run on the
            # reset (neutral) calibration with the honest scale.
            v["cal_ratio"] = 1.0
            v["cal_n"] = 0
            v["e_move_bps"] = self._scale_eff() * abs(score)
        # v5.1 (D1-symmetry): the CEILING pin — cal_ratio clipped at
        # cal_max (>= _CAL_CEILING_PIN) with a mature ring means the
        # predictions are materially UNDER-sized (the mirror of the
        # floor pin: typically the ring re-measuring after an
        # over-shrunk floor rescale). The floor branch above can never
        # re-fire from up there, so without this the learner's
        # suggest() is never called again and the engine locks at a
        # wrong scale. Same recovery discipline, same rate limits; NO
        # ic-block on this side — an oversized ratio is not a donation
        # signal (predictions under-promise), so the cost gate keeps
        # its authority and only the scale honesty is repaired.
        elif cal_n >= cal_min_n and cal_ratio_now >= _CAL_CEILING_PIN:
            if self._scale_recovery(pin="ceiling"):
                # rescaled: this bar's gates run on the reset
                # (neutral) calibration with the honest scale.
                v["cal_ratio"] = 1.0
                v["cal_n"] = 0
                v["e_move_bps"] = self._scale_eff() * abs(score)
        cost_mult = max(0.5, self._vrc_cfg("cost_gate_mult", 1.0))
        toll = self._round_trip_bps() * cost_mult
        if float(v.get("e_move_bps", 0.0)) < toll:
            return False, "cost"
        return True, "ok"

    # -- classic (v1) evidence ---------------------------------------------------

    def _evidence_classic(
        self,
        ema_fast: int,
        ema_slow: int,
        vwap_window: int,
        atr_len: int,
        pct_window: int,
        flow_ema: int,
        ideal: float,
        xtf_bars: int,
    ) -> Tuple[Dict[str, float], Dict[str, int], Dict[str, Any]]:
        """The five v1 witnesses (fovea.core == "classic" — A/B + rollback)."""
        candles = self._candles
        n = len(candles)
        closes = [c.close for c in candles]

        fast = _ema(closes, ema_fast)
        slow = _ema(closes, ema_slow)
        vwap = self._rolling_vwap(vwap_window, n - 1)
        if slow > 0.0:
            ema_gap = (fast - slow) / slow
        else:
            ema_gap = 0.0
        if ema_gap > 0.0004:
            micro_lean = 1
        elif ema_gap < -0.0004:
            micro_lean = -1
        else:
            micro_lean = 0
        micro_e = 0.5 + 0.5 * math.tanh(1200.0 * abs(ema_gap))

        trs = self._true_ranges()

        def _atr(k: int) -> float:
            lo = k - atr_len + 1
            if lo < 0:
                lo = 0
            seg = trs[lo:k + 1]
            return sum(seg) / len(seg)

        atr_window = [_atr(k) for k in range(max(0, n - pct_window), n)]
        vol_pct = _percentile_rank(atr_window, atr_window[-1])
        vol_e = _suitability(vol_pct, ideal)

        shares = [c.taker_buy / c.volume for c in candles
                  if c.volume > 0.0 and c.taker_buy > 0.0]
        if shares:
            share = _ema(shares, flow_ema)
            if share > 0.52:
                flow_lean = 1
            elif share < 0.48:
                flow_lean = -1
            else:
                flow_lean = 0
            flow_e = 0.5 + 0.5 * math.tanh(20.0 * abs(share - 0.5))
        else:
            share = None
            flow_lean = 0
            flow_e = 0.5

        def _rp(c: Candle) -> float:
            if c.close > 0.0:
                return abs(c.high - c.low) / c.close
            return 0.0

        rp_window = [_rp(c) for c in candles[max(0, n - pct_window):]]
        liq_pct = _percentile_rank(rp_window, rp_window[-1])
        liq_e = _suitability(liq_pct, ideal)

        read_1m = 1 if fast > slow else (-1 if fast < slow else 0)
        g = xtf_bars
        k_last = (n - g) // g
        resampled: List[float] = []
        if k_last >= 0:
            resampled = [candles[g * k + (g - 1)].close for k in range(k_last + 1)]
        if resampled:
            f5 = _ema(resampled, ema_fast)
            s5 = _ema(resampled, ema_slow)
            read_5m = 1 if f5 > s5 else (-1 if f5 < s5 else 0)
        else:
            read_5m = 0
        if read_1m != 0 and read_5m != 0 and read_1m == read_5m:
            xtf_e, xtf_lean = 0.9, read_1m
        else:
            xtf_e, xtf_lean = 0.35, 0

        streams = {"micro": micro_e, "vol": vol_e, "flow": flow_e, "liq": liq_e, "xtf": xtf_e}
        leans = {"micro": micro_lean, "vol": 0, "flow": flow_lean, "liq": 0, "xtf": xtf_lean}
        debug: Dict[str, Any] = {
            "vwap": vwap,
            "ema_fast_1m": fast,
            "ema_slow_1m": slow,
            "flow_share": share,
            "vol_pct": vol_pct,
            "liq_pct": liq_pct,
            "atr_now": atr_window[-1],
            "xtf_1m": read_1m,
            "xtf_5m": read_5m,
        }
        return streams, leans, debug

    def _rolling_vwap(self, vwap_window: int, upto: Optional[int] = None) -> Optional[float]:
        """Rolling volume-weighted typical price over the last `vwap_window`
        closed bars ending at index `upto` (default: newest)."""
        if upto is None:
            upto = len(self._candles) - 1
        lo = max(0, upto - vwap_window + 1)
        candles = self._candles[lo:upto + 1]
        if not candles:
            return None
        num = 0.0
        den = 0.0
        plain: List[float] = []
        for c in candles:
            typical = (c.high + c.low + c.close) / 3.0
            num += typical * c.volume
            den += c.volume
            plain.append(typical)
        if den > 0.0:
            return num / den
        return sum(plain) / len(plain)

    def _true_ranges(self) -> List[float]:
        """True range per closed bar."""
        out: List[float] = []
        prev_close = 0.0
        for i, c in enumerate(self._candles):
            if i == 0:
                tr = c.high - c.low
            else:
                tr = max(c.high - c.low, abs(c.high - prev_close), abs(c.low - prev_close))
            out.append(tr)
            prev_close = c.close
        return out

    # -- scores ----------------------------------------------------------------

    def _coherence_of(self, streams: Dict[str, float]) -> float:
        """Geometric mean of the evidence strengths."""
        prod = 1.0
        for k in streams:
            prod *= max(1e-9, streams[k])
        return prod ** (1.0 / len(streams))

    def _clarity_of(self, streams: Dict[str, float], leans: Dict[str, int]) -> float:
        """1 - mean binary entropy of p_i = (1 + lean_i * E_i) / 2, over the
        DIRECTIONAL judges only."""
        keys = DIRECTIONAL_KEYS if "xfer" in streams else CLASSIC_DIRECTIONAL_KEYS
        total = 0.0
        for k in keys:
            p = (1.0 + leans.get(k, 0) * streams.get(k, 0.5)) / 2.0
            total += _binary_entropy(p)
        return 1.0 - total / len(keys)

    # -- event gates -------------------------------------------------------------

    def _gates(
        self,
        idx: int,
        s: float,
        side: int,
        coherence: float,
        clarity: float,
        streams: Dict[str, float],
        leans: Dict[str, int],
    ) -> None:
        """Event gates in spec order: VRC gates -> crossing -> conflict ->
        cooldown."""
        if side == 0:
            return

        # -- gate 0 (VRC core only): edge / z / cost strengthening gates.
        if str(self.config.get("fovea.core", "vrc")).lower() != "classic":
            ok, reason = self._vrc_gates_ok(side)
            if not ok:
                self.inc_metric(f"vrc_blocked_{reason}")
                self.inc_metric("vrc_blocked_total")
                # v5.3 (F2 — shadow detections): a quality/cost/honesty
                # gate block is still a MEASUREMENT opportunity. Publishing
                # the blocked candidate as fovea.shadow lets the assayer's
                # markout rings get labels during a detection drought (the
                # live deadlock: samples=0 forever, lens warming, probe a
                # provable no-op). Trigger does NOT subscribe; when the key
                # is off (default) nothing is published — v5.2 silence.
                if self._shadow_enabled() \
                        and reason in ("z", "edge", "cost", "ic_dishonest"):
                    self._publish_shadow(idx, side, s, reason)
                return
            self.inc_metric("vrc_candidates")

        threshold = float(self.config.get("fovea.focus_threshold", 0.4))
        ttl = max(0, int(self.config.get("fovea.ttl_bars", 20)))
        cooldown = max(0, int(self.config.get("fovea.cooldown_bars", 10)))
        gap = max(0, int(self.config.get("fovea.conflict_gap_bars", 5)))

        # -- gate 1: must CROSS the threshold from below on this bar.
        if not (s >= threshold and self._s_prev < threshold):
            return

        candidate = LONG if side > 0 else SHORT
        other = SHORT if candidate == LONG else LONG

        # -- gate 2: conflict.
        other_last = self._last_event_idx[other]
        if other_last is not None and (idx - other_last) <= gap:
            focus_long = s if candidate == LONG else self._last_event_focus[LONG]
            focus_short = s if candidate == SHORT else self._last_event_focus[SHORT]
            self.bus.publish(TOPICS.FOVEA_CONFLICT, {
                "idx": idx,
                "sides": [other, candidate],
                "focus_long": focus_long,
                "focus_short": focus_short,
            })
            self.inc_metric("conflicts")
            self.log(
                f"conflict @{idx}: {other} fired @{other_last} vs {candidate} now "
                f"(focus_long={focus_long:.3f}, focus_short={focus_short:.3f}); no fire"
            )
            return

        # -- gate 3: same-side cooldown.
        cand_last = self._last_event_idx[candidate]
        if cand_last is not None and (idx - cand_last) <= cooldown:
            return  # silently suppressed

        # -- fire: publish the perishable detection.
        det = Detection(
            id=f"fov-{idx:06d}-{candidate}",
            ts=now_ms(),
            idx=idx,
            side=candidate,
            focus=s,
            coherence=coherence,
            clarity=clarity,
            streams=dict(streams),
            leans=dict(leans),
            expires_idx=idx + ttl,
        )
        self.bus.publish(TOPICS.FOVEA_DETECTION, det)
        self.inc_metric(f"events_{candidate}")
        self._last_event_idx[candidate] = idx
        self._last_event_focus[candidate] = s
        self._pending.append(_Pending(det.id, det.idx, det.expires_idx))
        vnow = self._vrc_now
        self.log(
            f"detection {det.id}: focus={s:.3f} C={coherence:.3f} L={clarity:.3f} "
            f"score={vnow.get('score')} z={vnow.get('z', 0):.2f} "
            f"cal={vnow.get('cal_ratio', 1.0):.2f} e_move={vnow.get('e_move_bps', 0):.1f}bps "
            f"wfrac={vnow.get('wfrac')} expires@{det.expires_idx}"
        )

    # -- wasted-focus bookkeeping ---------------------------------------------

    def _audit_pending(self, now_idx: int) -> None:
        """Wasted-focus verdicts for pending detections with lapsed TTL."""
        expired = [p for p in self._pending if now_idx > p.expires_idx]
        if not expired:
            return
        used: set = set()
        for _seq, _ts, _topic, payload in self.bus.history(TOPICS.TRIGGER_PROPOSAL):
            ids = payload.get("detection_ids")
            if ids:
                for det_id in ids:
                    used.add(det_id)
        for p in expired:
            self._pending.remove(p)
            if p.id in used:
                continue
            self.inc_metric("wasted_focus")
            warmup_bars = max(0, int(self.config.get("engine.warmup_bars", 0)))
            level = "debug" if p.idx < warmup_bars else "warn"
            self.log(
                f"wasted focus: {p.id} expired unused (idx>{p.expires_idx})",
                level=level,
            )


# Base weights for the five VRC terms (fovea.vrc.w_<term> overrides these).
# xfer gets the largest base: it carried the only positive fleet IC at the
# 30-bar horizon (+0.019); the rings adapt every weight to the live regime.
_W_DEFAULTS: Dict[str, float] = {
    "xfer": 1.0,
    "absorb": 0.9,
    "mom": 0.4,
    "imb": 0.6,
    "rev": 0.5,
}
