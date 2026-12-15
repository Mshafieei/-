"""ENNEAD Fovea — the detection core (the edge-replacement).

Philosophy
----------
"Edge" is a time-averaged, backward-looking statistical prior. Fovea replaces
it with INSTANTANEOUS INFORMATION FOCUS: "the market is maximally informative
RIGHT NOW". Fovea never trades, never sizes, never exits. It only DETECTS and
publishes PERISHABLE detection events on the Bus — perishability forbids late
entries chasing old information.

Five evidence streams (each computed from CLOSED bars only; each returns a
strength E in [0, 1] — 0.5 = neutral — plus a signed lean in {-1, 0, +1}):

  micro  EMA(fast) vs EMA(slow). lean = sign(fast-slow) when
         |fast-slow|/slow > 0.0004 else 0; strength = 0.5 + 0.5*tanh(1200 *
         |fast-slow|/slow). The rolling VWAP (vwap_window) is kept as the
         stream's volume-weighted third reference and is exposed via
         snapshot(); the exact lean/strength math above uses the EMA pair
         only, exactly as specified.
  vol    ATR(atr_len) percentile suitability: E = 1 - |pct - ideal|/ideal
         clipped to [0, 1] (peak at ideal_vol_pct); lean = 0.
  flow   EMA(flow_ema) of the per-bar taker-buy share (bars with volume <= 0
         are skipped). share > 0.52 -> lean +1; share < 0.48 -> lean -1; else
         lean 0; strength = 0.5 + 0.5*tanh(20 * |share - 0.5|).
  liq    Range-proxy (|high-low|/close) percentile suitability, mapped
         exactly like vol (same ideal); lean = 0.
  xtf    Cross-timeframe agreement. 1m read = sign(EMA fast - EMA slow) on
         closed 1m bars; 5m read = the same EMAs on complete xtf_bars
         resamples (close of each group's last bar; group k is closed only
         when bar idx >= xtf_bars*k + xtf_bars - 1). Both reads agree and
         are nonzero -> E = 0.9 with that lean; otherwise E = 0.35, lean = 0.

Scores (exact):
  coherence C = geometric mean of the five E_i (all judges count for strength).
  clarity   L = 1 - (sum_{i in directional} H_b(p_i)) / 3 over the three
             DIRECTIONAL judges only (micro, flow, xtf), p_i = (1 + lean_i*E_i)/2,
             H_b(p) = -p*log2(p) - (1-p)*log2(1-p), 0*log0 = 0.
             Suitability judges (vol, liq) carry no direction, so they never
             hedge a vote; they weigh in through coherence only.
  focus     S = C * L.  side = sign(sum_i lean_i * E_i) (weighted vote);
             side == 0 -> no event.

Event gates, in this order (every tunable read at USE time):
  1. crossing — fire only when S >= focus_threshold AND S_prev <
     focus_threshold (crossing from below) AND side != 0;
  2. conflict — if the opposite side fired within conflict_gap_bars, publish
     ONE dict on fovea.conflict instead; neither side fires this bar;
  3. cooldown — no new same-side event within cooldown_bars of that side's
     last event.

Wasted focus: a detection that expires (idx > expires_idx) without ever
appearing in any trigger.proposal record of the bus history increments
wasted_focus.

Determinism / HOT-READ: every tunable is read at use time from config
"fovea.*" (never cached) and every statistic is recomputed from the stored
closed-bar history on each bar — a Maestro patch therefore takes effect
immediately and the module stays replay-identical.

Design note (orchestrator amendment, v1.1): in the original v1.0 formula the
clarity entropy averaged all five judges; the two suitability judges (vol,
liq) always carry lean = 0, so their p_i = 0.5 and their binary entropy is
1 bit each, capping clarity at 0.6 and focus below the default threshold —
Fovea could never fire. Fixed by measuring hedging over the DIRECTIONAL
judges only (3 judges); suitability judges still count in coherence. The
default focus_threshold was then calibrated on the synthetic feed.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import LONG, SHORT, Candle, Detection, now_ms
from .base import BotBase

# Canonical evidence-stream keys (fixed order for the streams/leans dicts).
STREAM_KEYS: Tuple[str, ...] = ("micro", "vol", "flow", "liq", "xtf")

# Judges that carry a DIRECTION (can stop hedging). The other two (vol, liq)
# are suitability judges: strength only, no vote, clarity never sees them.
DIRECTIONAL_KEYS: Tuple[str, ...] = ("micro", "flow", "xtf")


class _Pending(NamedTuple):
    """A fired detection awaiting its wasted-focus verdict."""

    id: str
    expires_idx: int


def _ema(series: Sequence[float], span: int) -> float:
    """Recursive EMA over `series`: alpha = 2/(span+1), seed = first value.

    Span is defensively clamped to >= 1; an empty series yields 0.0 (the
    caller treats that as "no read")."""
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
    the fraction of window values strictly below `current`. Ties are
    conservative — an exact tie is not "below"."""
    n = len(window)
    if n <= 0:
        return 0.5  # defensive: no data -> no opinion
    below = 0
    for v in window:
        if v < current:
            below += 1
    return below / n


def _suitability(percentile: float, ideal: float) -> float:
    """Peak-at-ideal suitability: 1 - |pct - ideal| / ideal, clipped to [0, 1].

    A non-positive `ideal` is a broken patch: the stream abstains at 0.5
    (fail-safe — focus collapses and no event can fire)."""
    if ideal <= 0.0:
        return 0.5
    e = 1.0 - abs(percentile - ideal) / ideal
    if e < 0.0:
        return 0.0
    if e > 1.0:
        return 1.0
    return e


class FoveaBot(BotBase):
    """The detection core. Detects information focus; never trades.

    Per-closed-candle pipeline (exact math in the module docstring):
      1. audit expired pending detections (wasted-focus bookkeeping),
      2. append the candle to the closed-bar history,
      3. warm-up guard (`window`): below it -> neutral evidence, no event,
      4. the five evidence streams (closed bars only),
      5. coherence / clarity / focus + weighted-vote side,
      6. gates in order: threshold crossing -> conflict -> same-side cooldown,
      7. publish the Detection (or the single fovea.conflict dict),
      8. metrics + snapshot state.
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

    # -- main pipeline ---------------------------------------------------------

    def on_candle(self, candle: Candle) -> None:
        """Process one closed bar: audit, evidence, scores, gates, publish."""
        # 1. wasted-focus audit for detections whose TTL already lapsed.
        #    Running at the TOP of this candle covers each detection's whole
        #    legitimate life (bars fire_idx .. expires_idx inclusive) because
        #    every proposal published up to the end of the previous bar's
        #    dispatch is already in the bus history by now.
        self._audit_pending(candle.idx)

        # 2. record the closed bar (the only source of truth; CLOSED bars only).
        self._candles.append(candle)
        idx: int = candle.idx
        n: int = len(self._candles)

        # 3. HOT-READ: every tunable is read at use time, never cached.
        window = max(1, int(self.config.get("fovea.window", 60)))
        ema_fast = max(1, int(self.config.get("fovea.ema_fast", 9)))
        ema_slow = max(1, int(self.config.get("fovea.ema_slow", 21)))
        vwap_window = max(1, int(self.config.get("fovea.vwap_window", 60)))
        atr_len = max(1, int(self.config.get("fovea.atr_len", 14)))
        pct_window = max(1, int(self.config.get("fovea.pct_window", 200)))
        flow_ema = max(1, int(self.config.get("fovea.flow_ema", 10)))
        ideal = float(self.config.get("fovea.ideal_vol_pct", 0.55))
        xtf_bars = max(1, int(self.config.get("fovea.xtf_bars", 5)))

        # 4. warm-up guard: neutral evidence until `window` closed bars exist.
        ready = n >= window
        if ready:
            streams, leans, debug = self._evidence(
                ema_fast, ema_slow, vwap_window, atr_len,
                pct_window, flow_ema, ideal, xtf_bars,
            )
            if not self._warmup_logged:
                self._warmup_logged = True
                self.log(f"warm-up complete at bar {idx}: {n} closed bars, evidence live")
        else:
            streams = {k: 0.5 for k in STREAM_KEYS}   # neutral: no opinion
            leans = {k: 0 for k in STREAM_KEYS}
            debug: Dict[str, Any] = {}
        self._ready = ready

        # 5. scores (exact math) + weighted-vote side.
        coherence = self._coherence_of(streams)
        clarity = self._clarity_of(streams, leans)
        focus = coherence * clarity
        vote = 0.0
        for k in STREAM_KEYS:
            vote += leans[k] * streams[k]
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
        """Current streams / leans / scores for debugging and future skills."""
        return {
            "idx": self._last_idx,
            "ready": self._ready,
            "streams": dict(self._streams),
            "leans": dict(self._leans),
            "coherence": self._coherence,
            "clarity": self._clarity,
            "focus": self._focus,
            "side": self._side,
            "focus_prev": self._s_prev,
            "events": {
                LONG: self._last_event_idx[LONG],
                SHORT: self._last_event_idx[SHORT],
            },
            "pending": [p.id for p in self._pending],
            "debug": dict(self._debug),
        }

    # -- evidence --------------------------------------------------------------

    def _evidence(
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
        """All five evidence streams from the stored closed-bar history."""
        candles = self._candles
        n = len(candles)
        closes = [c.close for c in candles]

        # -- micro: EMA(fast) vs EMA(slow); rolling VWAP is the third,
        #    volume-weighted reference (exposed via snapshot/debug only —
        #    the exact lean/strength formulas use the EMA pair, as specified).
        fast = _ema(closes, ema_fast)
        slow = _ema(closes, ema_slow)
        vwap = self._rolling_vwap(vwap_window)
        if slow > 0.0:
            ema_gap = (fast - slow) / slow
        else:
            ema_gap = 0.0  # defensive: degenerate prices -> no EMA opinion
        if ema_gap > 0.0004:
            micro_lean = 1
        elif ema_gap < -0.0004:
            micro_lean = -1
        else:
            micro_lean = 0
        micro_e = 0.5 + 0.5 * math.tanh(1200.0 * abs(ema_gap))

        # -- vol: ATR percentile suitability (lean 0 — volatility has no direction).
        trs = self._true_ranges()

        def _atr(i: int) -> float:
            lo = i - atr_len + 1
            if lo < 0:
                lo = 0
            seg = trs[lo:i + 1]
            return sum(seg) / len(seg)

        atr_window = [_atr(i) for i in range(max(0, n - pct_window), n)]
        atr_now = atr_window[-1]
        vol_pct = _percentile_rank(atr_window, atr_now)
        vol_e = _suitability(vol_pct, ideal)

        # -- flow: smoothed taker-buy share (skip bars with volume <= 0).
        shares = [c.taker_buy / c.volume for c in candles if c.volume > 0.0]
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
            share = None  # type: Optional[float]
            flow_lean = 0
            flow_e = 0.5

        # -- liq: range-proxy percentile suitability (lean 0).
        def _rp(c: Candle) -> float:
            if c.close > 0.0:
                return abs(c.high - c.low) / c.close
            return 0.0  # defensive: degenerate close

        rp_window = [_rp(c) for c in candles[max(0, n - pct_window):]]
        rp_now = rp_window[-1]
        liq_pct = _percentile_rank(rp_window, rp_now)
        liq_e = _suitability(liq_pct, ideal)

        # -- xtf: 1m read vs 5m (xtf_bars) resampled read.
        read_1m = 1 if fast > slow else (-1 if fast < slow else 0)
        g = xtf_bars
        k_last = (n - g) // g  # highest COMPLETE group index (groups of g bars)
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
            "atr_now": atr_now,
            "xtf_1m": read_1m,
            "xtf_5m": read_5m,
        }
        return streams, leans, debug

    def _rolling_vwap(self, vwap_window: int) -> Optional[float]:
        """Rolling volume-weighted typical price over the last `vwap_window`
        closed bars. Falls back to the simple mean of typical prices when the
        window carries no volume at all."""
        candles = self._candles[-vwap_window:]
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
        """True range per closed bar: TR[0] = high-low (no previous close),
        later bars use max(high-low, |high-prev_close|, |low-prev_close|)."""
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
        """Geometric mean of the five evidence strengths."""
        prod = 1.0
        for k in STREAM_KEYS:
            prod *= streams[k]
        return prod ** (1.0 / len(STREAM_KEYS))

    def _clarity_of(self, streams: Dict[str, float], leans: Dict[str, int]) -> float:
        """1 - mean binary entropy of p_i = (1 + lean_i * E_i) / 2, over the
        DIRECTIONAL judges only (orchestrator amendment v1.1)."""
        total = 0.0
        for k in DIRECTIONAL_KEYS:
            p = (1.0 + leans[k] * streams[k]) / 2.0
            total += _binary_entropy(p)
        return 1.0 - total / len(DIRECTIONAL_KEYS)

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
        """Event gates in spec order: crossing -> conflict -> cooldown.

        Gate tunables are read at use time (the fire moment), so a Maestro
        patch changes gate behaviour on the very next bar."""
        if side == 0:
            return  # no weighted-vote direction: nothing to say
        threshold = float(self.config.get("fovea.focus_threshold", 0.62))
        ttl = max(0, int(self.config.get("fovea.ttl_bars", 20)))
        cooldown = max(0, int(self.config.get("fovea.cooldown_bars", 10)))
        gap = max(0, int(self.config.get("fovea.conflict_gap_bars", 5)))

        # -- gate 1: must CROSS the threshold from below on this bar.
        if not (s >= threshold and self._s_prev < threshold):
            return

        candidate = LONG if side > 0 else SHORT
        other = SHORT if candidate == LONG else LONG

        # -- gate 2: conflict. Checked BEFORE the same-side cooldown (a met
        #    crossing that opposes a recent opposite-side event is a conflict
        #    even if the candidate's own cooldown would also block it).
        #    "within N bars" == distance <= N.
        other_last = self._last_event_idx[other]
        if other_last is not None and (idx - other_last) <= gap:
            # The current candidate side contributes S_now; the earlier
            # conflicting side contributes the focus at which it fired.
            # sides = [earlier scream, current scream].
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

        # -- gate 3: same-side cooldown. "within cooldown_bars" == distance
        #    <= cooldown_bars, i.e. at least cooldown_bars silent bars between
        #    same-side events.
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
        self._pending.append(_Pending(det.id, det.expires_idx))
        self.log(
            f"detection {det.id}: focus={s:.3f} C={coherence:.3f} L={clarity:.3f} "
            f"expires@{det.expires_idx}"
        )

    # -- wasted-focus bookkeeping ---------------------------------------------

    def _audit_pending(self, now_idx: int) -> None:
        """Wasted-focus verdicts for pending detections with lapsed TTL.

        A detection that expires (now_idx > expires_idx) without ever
        appearing in any trigger.proposal record of the bus history counts
        as wasted focus. The verdict is final at the first audit bar past
        expiry — a reference published after expiry cannot rescue it."""
        expired = [p for p in self._pending if now_idx > p.expires_idx]
        if not expired:
            return
        used: set[str] = set()
        for _seq, _ts, _topic, payload in self.bus.history(TOPICS.TRIGGER_PROPOSAL):
            ids = payload.get("detection_ids")
            if ids:
                for det_id in ids:
                    used.add(det_id)
        for p in expired:
            self._pending.remove(p)
            if p.id in used:
                continue  # consumed by Trigger: the focus was not wasted
            self.inc_metric("wasted_focus")
            self.log(
                f"wasted focus: {p.id} expired unused (idx>{p.expires_idx})",
                level="warn",
            )
