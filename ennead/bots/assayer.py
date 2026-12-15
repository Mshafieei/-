"""ENNEAD Assayer — the tenth faculty: information payback (beyond "edge").

Philosophy
----------
"Edge" answers: «did this setup win, on average, in the past?» — a static,
backward-looking prior. VRC's response transfer improved on it by asking
«what does a unit of aggression BUY right now?» — a live, market-wide
regression of flow onto response. The Assayer closes the last loop: it
asks «what did the market recently PAY for OUR information — net of
costs — whether we traded it or not?» and prices every new detection with
that posterior BEFORE the vault spends money on it.

Three measuring loops no static edge can have (all computed on the
engine's OWN information flow, all cost-net, all perishable):

  1. LEVEL — ``info_payback_bps``: mean signed markout of the last K
     matured Fovea detections (TRADED OR NOT — the engine prices the
     opportunities it declined too), minus the round-trip cost. Positive:
     the market currently pays for our kind of information.
  2. SLOPE — ``focus_slope_bps``: rolling OLS slope of markout on focus.
     Positive: higher-focus detections pay MORE (the detection core is
     calibrated); ~zero: focus does not discriminate and volume should
     not follow it blindly. This is the VRC response-transfer idea lifted
     from «flow → price» to «evidence-quality → payoff».
  3. CLOSED LOOP — ``trade_payback_r`` (mean realized pnl_r of recent
     closed trades) plus per-side payback (``long_mult`` / ``short_mult``)
     and a unanimity split (all three directional judges agreeing vs mixed).

The lens — published on ``assayer.lens`` every ``lens_every`` bars and
immediately after every gate.closed:

  value_multiplier = clip(1 + w_level*tanh(level/scale_level)
                            + w_slope*tanh(slope/scale_slope)
                            + w_trade*tanh(trade_r/scale_trade), 0.30, 1.35)
  long_mult = short_mult = clip(1 + 0.4*tanh(side_payback/12), 0.5, 1.3)

Default weights (v4.1, calibrated on the 2026-12-10 five-symbol replay):
  w_trade  = 0.55 — the realized R of the engine's OWN closed trades is the
             ground truth and dominates; it is the term that correctly
             fasted BTC/XRP (avg R −0.50) while letting DOGE feast (+0.38R).
  w_slope  = 0.30 — payback conditional on focus (the calibration signal).
  w_level  = 0.25 — unconditional detection markout, a weak leading hint
             (on 1m data the mean detection markout is negative almost
             everywhere; weighting it heavily throttles profitable symbols).
Neutral (1.0) until ``min_samples`` detections have matured — no opinion,
no interference with the pre-assayer behaviour.

v5.1 (AI A1): the three loop weights are no longer one global guess. Each
engine instance (per symbol in the dry-live supervisor) runs a LensBandit
that learns per-loop multipliers from the outcomes of its own closed
trades — a loop whose value agreed with the realized pnl_r earns weight,
an opposed loop loses it. Cold bandit = multipliers 1.0 and normalized
weights, so the exact config mix ratio is reproduced while cold; the mix
only moves once trades close and label the loops (min_obs per loop).

Trigger consumes the lens at CREDIT time (hot-read from bus history):

  desire += focus * w_fresh * clip(value_multiplier * side_mult, 0.25, 1.6)

Feast: when information has been paying, desire is amplified. Fast: when
it has been leaking, desire is throttled below every threshold — without
touching a single threshold and with ZERO lookahead: the lens a detection
is priced with was published on a strictly earlier bar chain (the Assayer
subscribes to ``candle`` before Trigger's fire path can run, and never
publishes synchronously inside a detection publish).

v4.2 (SILENCE-FIX E2) — THE PROBE: fasting has a structural failure mode
the v4.1 calibration could not see: on 1m data the mean detection markout
net of the 13 bps round-trip is negative almost everywhere, so with ZERO
trades the trade-R loop is empty, the level loop drags the multiplier to
~0.6, a single detection (focus 0.40-0.45) credits desire 0.14-0.31 <
theta_hi 0.38, no proposal ever fires, no trade ever pays — the fast never
lifts. Silence feeding silence: a deadlock. The probe is the epsilon-greedy
escape: when the lens has been fasting AND no position opened for
``probe.after_bars`` bars, the lens lifts to neutral (``probe.lift`` for
value_multiplier AND both side multipliers — effective credit lift^2, 1.0
by default so one honest detection can fire) for ``probe.duration_bars``
bars, at most ``probe.max_per_session`` times per session. A probe is
consumed by the very ``gate.opened`` it enables. Bounded cost, unbounded
learning: fasting can starve, but it can never silence the engine again.

v5.1 (FORENSIC A2 — THE PROBE HOLE): the arming guard used to exclude the
exact state the engine was actually in. A WARMING lens publishes 1.0
(which is NOT "fasting"), so ``mult >= below_mult`` rejected the probe
while 452 bars x 5 symbols sat at samples=0, detections=0, probes=0 in
total silence — the deadlock-breaker never met the deadlock. Now the
warming deadlock counts as fasting for probe purposes: with ZERO matured
samples, ZERO detections ever seen and ``after_bars`` of live quiet, the
probe may arm even though the mult estimate sits at 1.0 (reason
"warming_deadlock", metric ``probes_armed_warming``, ``probe_reason`` on
the lens payload). samples > 0 keeps the ORIGINAL rule untouched.

Determinism: bounded deques, stdlib only, every tunable hot-read at use
time, no RNG, no network, no files.
"""
from __future__ import annotations

import math
from collections import OrderedDict, deque
from typing import Any, Deque, Dict, List, Optional

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import LONG, SHORT, now_ms
from .base import BotBase

__all__ = ["AssayerBot"]

# Directional stream keys mirrored from Fovea (never imported — vocabulary only).
# v2 (VRC core) streams: xfer/absorb/mom/imb. The v1 "classic" keys are kept in
# the union so an A/B session (fovea.core == "classic") prices identically.
_DIRECTIONAL_KEYS = ("xfer", "absorb", "mom", "imb", "micro", "flow", "xtf")

# Bounded-memory bookkeeping (implementation bounds, NOT trading tunables).
_PRICE_STORE_MAX = 1024      # idx -> close
_TRACKED_MAX = 320           # in-flight detections awaiting maturity
_MARKOUTS_MAX = 160          # matured (net_bps, focus, side, n_agree) tuples
_TRADE_R_MAX = 32            # realized pnl_r of recent closed trades


def _num(value: Any, default: float) -> float:
    """Coerce `value` to float, falling back to `default` on garbage."""
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int) -> int:
    """Coerce `value` to int, falling back to `default` on garbage."""
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _field(payload: Any, name: str, default: Any = None) -> Any:
    """Read a field from a dict payload OR a dataclass payload."""
    if isinstance(payload, dict):
        return payload.get(name, default)
    return getattr(payload, name, default)


class _Tracked:
    """One in-flight detection awaiting its markout verdict."""

    __slots__ = ("id", "idx", "side", "focus", "n_agree", "done", "shadow")

    def __init__(self, det_id: str, idx: int, side: str, focus: float,
                 n_agree: int, shadow: bool = False) -> None:
        self.id = det_id
        self.idx = idx
        self.side = side
        self.focus = focus
        self.n_agree = n_agree
        self.done = False
        # v5.3 (F2): True for fovea.shadow records — matured into the SAME
        # markout ring (evidence for the pooled lens) but tallied separately
        # so the dashboard can split shadow payback from fired payback.
        self.shadow = bool(shadow)


class AssayerBot(BotBase):
    """The value lens — prices information before money follows it.

    Listens: ``candle`` (price store + maturity + lens cadence),
    ``fovea.detection`` (track), ``fovea.shadow`` (v5.3 F2: track blocked
    candidates as measurement-only samples — trigger never sees them),
    ``gate.opened`` (probe consumption), ``gate.closed`` (realized payback).
    Publishes: ``assayer.lens`` (the value lens). Never trades, never
    sizes, never exits — it only PRICES.

    v5.3: shadow-detection pricing (F2, rides fovea.shadow_detections —
    inert while fovea stays silent) and restart_seal closes are excluded
    from the trade ring (mark-to-market bookkeeping, not strategy R).
    """

    name = "assayer"

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)
        # idx -> close of every closed bar seen (bounded FIFO).
        self._prices: "OrderedDict[int, float]" = OrderedDict()
        # In-flight detections awaiting maturity.
        self._tracked: Deque[_Tracked] = deque()
        # Matured samples: (net_bps, focus, side, n_agree).
        self._markouts: Deque[tuple] = deque()
        # v5.3 (F2): net_bps of matured SHADOW samples only (the split the
        # dashboard wants; the pooled _markouts ring feeds the lens itself).
        self._shadow_markouts: Deque[float] = deque()
        # Realized pnl_r of recent closed trades.
        self._trade_rs: Deque[float] = deque()
        # Newest closed bar index seen.
        self._last_idx: int = -1
        # Lens publish bookkeeping.
        self._lenses: int = 0
        # v4.2 (SILENCE-FIX E2) probe state: last bar a position opened,
        # the bar a live probe expires at (-1 = none), and the session's
        # probe budget spent.
        self._last_open_idx: int = -1
        self._probe_until_idx: int = -1
        self._probes_used: int = 0
        # v5.1 (FORENSIC A2): why the current probe window was armed
        # ("fasting" | "warming_deadlock") — carried on the lens payload so
        # the journal can audit which breaker fired. "" = no live window.
        self._probe_reason: str = ""
        # v5.1 (AI A1): the per-symbol lens bandit. The fixed global mix
        # (level/slope/trade) becomes a learned mix: every closed trade
        # labels each loop (+1 if the loop's value agreed with the realized
        # pnl_r, -1 if opposed). Cold multipliers are 1.0 and the weights
        # are normalized, so a cold bandit reproduces the config ratio
        # exactly; failure of the AI layer falls back to the raw config
        # weights (constitution: the AI layer is never load-bearing).
        self._lens_bandit = None
        try:
            from ..ai.agents import LensBandit  # lazy — never load-bearing
            self._lens_bandit = LensBandit(base=(
                _num(self.config.get("assayer.mult_w_level", 0.25), 0.25),
                _num(self.config.get("assayer.mult_w_slope", 0.30), 0.30),
                _num(self.config.get("assayer.mult_w_trade", 0.55), 0.55),
            ))
        except Exception:
            self._lens_bandit = None
        # Seed the metric schema so heartbeats carry it from bar one.
        for key in (
            "value_multiplier", "info_payback_bps", "focus_slope_bps",
            "trade_payback_r", "detections_seen", "detections_matured",
            "lenses", "verdict_code", "probes_used", "probe_active",
            "probes_armed_warming", "shadows_seen", "shadow_matured",
        ):
            self.record_metric(key, 0.0)
        # v5.1: the bandit state rides every heartbeat as a dict-valued
        # metric (immune's NaN patrol only inspects floats — patrol-safe).
        try:
            self.record_metric(
                "lens_weights",
                self._lens_bandit.state() if self._lens_bandit is not None else 0.0,
            )
        except Exception:
            self.record_metric("lens_weights", 0.0)
        # Wiring order: the candle subscription must run BEFORE Trigger's
        # candle handler so the freshest lens precedes any fire decision.
        self.subscribe(TOPICS.CANDLE, self._on_candle)
        self.subscribe(TOPICS.FOVEA_DETECTION, self._on_detection)
        # v5.3 (F2): shadow detections — the measurement stream fovea
        # publishes for blocked candidates while fovea.shadow_detections is
        # armed. Inert while fovea stays silent (no records arrive); the
        # handler itself never publishes, so no reentrancy is possible.
        self.subscribe(TOPICS.FOVEA_SHADOW, self._on_shadow)
        self.subscribe(TOPICS.GATE_OPENED, self._on_gate_opened)
        self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)

    # ------------------------------------------------------------------ #
    # public surface
    # ------------------------------------------------------------------ #

    def lens_snapshot(self) -> Dict[str, Any]:
        """JSON-safe view of the current lens (dashboard/forensics)."""
        return dict(self._build_lens(self._last_idx))

    def summary(self) -> Dict[str, Any]:
        out = super().summary()
        out["lens"] = self.lens_snapshot()
        return out

    # ------------------------------------------------------------------ #
    # bus handlers
    # ------------------------------------------------------------------ #

    def _on_candle(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Store the close, mature whatever reached the horizon, maybe arm
        a probe, publish the lens on cadence. Runs inside the candle chain."""
        idx = _int(_field(payload, "idx", None), -1)
        if idx < 0:
            return
        close = _num(_field(payload, "close", None), 0.0)
        if close > 0.0:
            self._prices[idx] = close
            while len(self._prices) > _PRICE_STORE_MAX:
                self._prices.popitem(last=False)
        if idx <= self._last_idx:
            return  # replay/dual delivery — maturity already ran for this bar
        self._last_idx = idx
        self._mature(idx)
        self._maybe_arm_probe(idx)
        lens_every = max(1, _int(self.config.get("assayer.lens_every", 5), 5))
        if idx > 0 and idx % lens_every == 0:
            self._publish_lens(idx)

    # ------------------------------------------------------------------ #
    # v4.2 probe — the fasting deadlock breaker (SILENCE-FIX E2)
    # ------------------------------------------------------------------ #

    def _probe_cfg(self, key: str, default: float) -> float:
        return _num(self.config.get(f"assayer.probe.{key}", default), default)

    def _maybe_arm_probe(self, idx: int) -> None:
        """Arm the epsilon-greedy probe when fasting has gone quiet AND the
        governor is exhausted.

        v4.2.1 tightened arming after the honest A/B on real candles (the
        first cut probed 4x everywhere and lost money in symbols the lens
        was CORRECTLY fasting — XRP 0% WR with probes vs 50% without):
          * quiet is measured in LIVE bars only (the warm-up replay must not
                       count toward the silence window),
          * the cadence governor must already be pinned at its floor —
            trigger.theta_hi <= cadence floor + eps. If the governor can
            still loosen the threshold, IT should act first; the probe is
            the last resort, not the first.
        Conditions (all hot-read): probe enabled, past warm-up, multiplier
        in the fasting zone (< probe.below_mult), no position opened for
        probe.after_bars LIVE bars, no live probe window, budget remaining,
        and theta_hi at the cadence floor. Arming is logged once.
        """
        if not bool(self.config.get("assayer.probe.enabled", True)):
            return
        if self._probe_until_idx >= idx:
            return  # a probe window is already live
        if self._probes_used >= max(0, int(self._probe_cfg("max_per_session", 4))):
            return  # budget spent — fasting may starve the rest of the session
        warmup = max(0, _int(self.config.get("engine.warmup_bars", 0), 0))
        if idx < warmup:
            return  # gate rejects everything in warm-up — probes would be wasted
        # v4.2.1: the governor must be exhausted before the probe overrides
        # the lens. theta_hi at/below the cadence floor (+eps) means the
        # Maestro has already done everything it can — the engine is truly
        # stuck, not merely quiet.
        # v54-final (NOTES-v55 pending #2, task 2-c): a DISABLED governor can
        # never exhaust itself. With maestro.cadence.enabled=false this
        # precondition waited on a mechanism that does not exist — any
        # theta_hi above the (inert) cadence floor silently starved the
        # probe forever (the probes_used=0 trap). The check now binds ONLY
        # when the governor is actually running; no threshold is touched.
        cadence_on = bool(self.config.get("maestro.cadence.enabled", True))
        theta_hi = _num(self.config.get("trigger.theta_hi", 0.75), 0.75)
        theta_floor = _num(self.config.get("maestro.cadence.theta_floor", 0.30), 0.30)
        if cadence_on and theta_hi > theta_floor + 0.005:
            return  # the governor still has room — let it act first
        # v4.2.2: do not override a CONFIDENT fast. When BOTH side payback
        # loops are strongly negative the lens has fresh, two-sided evidence
        # that our information leaks on every side — a probe there just pays
        # to relearn what the market already told us (BTC/SOL in the v4.2
        # A/B: 8 probes, all losers). Probe only when the fast might be
        # STALE: weak, one-sided or absent side evidence — regimes change,
        # and a starving lens must be able to re-sample a changed market.
        lens_est = self._lens_estimate()
        confident_bps = -abs(self._probe_cfg("confident_bps", 25.0))
        lp = lens_est.get("long_payback_bps")
        sp = lens_est.get("short_payback_bps")
        if (isinstance(lp, (int, float)) and isinstance(sp, (int, float))
                and lp <= confident_bps and sp <= confident_bps):
            return  # confident fast — the probe would only buy bad news
        after_bars = max(1, int(self._probe_cfg("after_bars", 30)))
        # v4.2.1: quiet in LIVE bars — a never-opened engine counts from the
        # end of warm-up, not from bar 0 (the warm-up replay is near-instant
        # and was arming probes seconds into the live session).
        quiet_anchor = warmup if self._last_open_idx < warmup else self._last_open_idx
        quiet_for = idx - quiet_anchor
        if quiet_for < after_bars:
            return  # a recent entry (or session start) already re-sampled
        below_mult = self._probe_cfg("below_mult", 0.95)
        # v5.1 (FORENSIC A2 — THE PROBE HOLE): a WARMING lens publishes 1.0
        # (no loop can speak yet), so the classic "not fasting" early-return
        # excluded the exact state the engine was actually in: 452 bars x
        # 5 symbols at samples=0, detections=0, probes=0, total silence.
        # The warming deadlock now counts as fasting for probe purposes:
        # zero matured samples, zero detections ever seen, and after_bars of
        # live quiet may arm even though the mult estimate sits at 1.0.
        # samples > 0 (or any detection ever seen) keeps the ORIGINAL rule.
        samples_now = _int(lens_est.get("samples", -1), -1)
        dets_seen = _num(self.metrics().get("detections_seen", 0.0), 0.0)
        warming_deadlock = (
            samples_now == 0 and dets_seen <= 0.0 and quiet_for >= after_bars
        )
        if not warming_deadlock and self._current_mult_estimate() >= below_mult:
            return  # not fasting — the lens can fire on its own
        duration = max(1, int(self._probe_cfg("duration_bars", 8)))
        self._probe_until_idx = idx + duration
        self._probes_used += 1
        self._probe_reason = "warming_deadlock" if warming_deadlock else "fasting"
        if warming_deadlock:
            self.inc_metric("probes_armed_warming")
        self.record_metric("probes_used", float(self._probes_used))
        self.log(
            f"PROBE armed @{idx} reason={self._probe_reason}: "
            f"mult={self._current_mult_estimate():.3f} samples={samples_now} "
            f"detections={int(dets_seen)} quiet_for={quiet_for} live bars, "
            f"theta pinned at {theta_hi:.2f} "
            f"-> lens lifted to neutral for {duration} bars "
            f"(probe {self._probes_used}/{int(self._probe_cfg('max_per_session', 4))})"
        )
        # Publish AT ONCE: Trigger prices the next detection with
        # bus.last(assayer.lens) — waiting for the 5-bar cadence would waste
        # most of an 8-bar probe window.
        self._publish_lens(idx)

    def _current_mult_estimate(self) -> float:
        """The multiplier the NEXT lens would publish (probe not applied)."""
        try:
            return float(self._build_lens(self._last_idx)["value_multiplier"])
        except Exception:
            return 1.0

    def _lens_estimate(self) -> Dict[str, Any]:
        """The full lens the NEXT publish would carry (probe not applied)."""
        try:
            return self._build_lens(self._last_idx)
        except Exception:
            return {}

    def _on_gate_opened(self, payload: Any, meta: Dict[str, Any]) -> None:
        """An entry re-samples the market: remember the bar and consume any
        live probe — the probe did its job by enabling this very entry."""
        # The Gatekeeper's opened payload carries ``entry_idx`` (``idx`` is
        # accepted defensively for replayed/foreign records).
        idx = _int(_field(payload, "entry_idx", None), -1)
        if idx < 0:
            idx = _int(_field(payload, "idx", None), self._last_idx)
        if isinstance(idx, int) and idx >= 0:
            self._last_open_idx = idx
        if self._probe_until_idx >= self._last_idx:
            self._probe_until_idx = -1
            self._probe_reason = ""
            self.log(
                f"PROBE consumed by gate.opened @{self._last_idx} — the market "
                "is paying for evidence again"
            )
            # Re-publish the un-lifted lens at once so the very next desire
            # credit is priced with the honest (fasting) multiplier again.
            self._publish_lens(self._last_idx)

    def _on_detection(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Track a fresh detection — it will be priced at maturity. Never
        publishes (no reentrancy on the detection chain)."""
        idx = _int(_field(payload, "idx", None), -1)
        if idx < 0:
            return
        side = str(_field(payload, "side", "") or "")
        if side not in (LONG, SHORT):
            return
        det_id = str(_field(payload, "id", "") or f"fov-{idx:06d}-{side}")
        focus = _num(_field(payload, "focus", None), 0.0)
        leans = _field(payload, "leans", None)
        dir_sign = 1 if side == LONG else -1
        n_agree = 0
        if isinstance(leans, dict):
            for key in _DIRECTIONAL_KEYS:
                if _int(leans.get(key), 0) == dir_sign:
                    n_agree += 1
        self._tracked.append(_Tracked(det_id, idx, side, focus, n_agree))
        while len(self._tracked) > _TRACKED_MAX:
            self._tracked.popleft()
        self.inc_metric("detections_seen")

    def _on_shadow(self, payload: Any, meta: Dict[str, Any]) -> None:
        """v5.3 (F2): track a SHADOW detection — a candidate fovea blocked
        at its own quality/cost/honesty gates. Same tracking and same H-bar
        markout math as a fired detection (the market's payback for our
        information is measurable without spending money on it); the sample
        is flagged ``shadow=True`` so the lens can split the streams. Never
        publishes; Trigger does not even subscribe to the topic."""
        idx = _int(_field(payload, "idx", None), -1)
        if idx < 0:
            return
        side = str(_field(payload, "side", "") or "")
        if side not in (LONG, SHORT):
            return
        focus = _num(_field(payload, "focus", None), 0.0)
        det_id = str(_field(payload, "id", "") or f"shadow-{idx:06d}-{side}")
        self._tracked.append(_Tracked(det_id, idx, side, focus, 0, shadow=True))
        while len(self._tracked) > _TRACKED_MAX:
            self._tracked.popleft()
        self.inc_metric("shadows_seen")

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """A closed trade is the loudest payback datum — fold it in and
        publish the lens at once so the very next desire credit knows.

        v5.1 (AI A1): the same close also grades the three loops through
        the lens bandit. The loop values are read BEFORE the just-closed
        trade is folded into the trade deque — the trade loop must be
        labeled on the PRIOR mean (the state that priced the entry), not
        on a mean that already contains its own outcome (that label
        would be tautological)."""
        # v5.3 (RS): a restart seal is a mark-to-market bookkeeping close
        # forced by the supervisor at engine stop — an arbitrary exit time,
        # not a strategy outcome; it must never label the trade ring.
        if str(_field(payload, "exit_reason", "") or "") == "restart_seal":
            self.inc_metric("settlements_seen")
            return
        pnl_r = _field(payload, "pnl_r", None)
        realized: Optional[float] = (
            float(pnl_r) if isinstance(pnl_r, (int, float))
            and not isinstance(pnl_r, bool) else None
        )
        if realized is not None and self._lens_bandit is not None:
            try:
                loops = self._lens_estimate()
                self._lens_bandit.observe(
                    (loops.get("info_payback_bps"),   # level loop (mean net bps)
                     loops.get("focus_slope_bps"),   # slope loop (bps per focus)
                     loops.get("trade_payback_r")),  # trade loop (mean pnl_r)
                    realized,
                )
                self.record_metric("lens_weights", self._lens_bandit.state())
            except Exception:
                pass  # the AI layer never breaks the payback path
        if realized is not None:
            self._trade_rs.append(realized)
            while len(self._trade_rs) > _TRADE_R_MAX:
                self._trade_rs.popleft()
        idx = _int(_field(payload, "exit_idx", None), self._last_idx)
        self._publish_lens(idx)

    # ------------------------------------------------------------------ #
    # markout machinery
    # ------------------------------------------------------------------ #

    def _mature(self, now_idx: int) -> None:
        """Price every tracked detection whose horizon elapsed. The markout
        uses the close at (or first close after) idx + horizon — causal and
        deterministic even across exchange gaps."""
        horizon = max(1, _int(self.config.get("assayer.horizon_bars", 8), 8))
        if not self._tracked:
            return
        still_tracked: List[_Tracked] = []
        for tr in self._tracked:
            if tr.done or now_idx < tr.idx + horizon:
                still_tracked.append(tr)
                continue
            base = self._prices.get(tr.idx)
            # First stored close at or after the maturity bar (gap-safe).
            mark_close: Optional[float] = None
            for probe in range(tr.idx + horizon, min(now_idx, tr.idx + horizon + 12) + 1):
                if probe in self._prices:
                    mark_close = self._prices[probe]
                    break
            if base is None or base <= 0.0 or mark_close is None or mark_close <= 0.0:
                # The price history already rotated past this detection —
                # no honest markout is possible; drop it (rare, bounded).
                continue
            direction = 1.0 if tr.side == LONG else -1.0
            gross_bps = (mark_close / base - 1.0) * 1e4 * direction
            net_bps = gross_bps - self._round_trip_cost_bps()
            self._markouts.append((net_bps, tr.focus, tr.side, tr.n_agree))
            self.inc_metric("detections_matured")
            # v5.3 (F2): the shadow split — same ring, separate tally, so
            # ``shadow_payback_bps`` can be read next to the pooled mean.
            if tr.shadow:
                self.inc_metric("shadow_matured")
                self._shadow_markouts.append(net_bps)
                while len(self._shadow_markouts) > _MARKOUTS_MAX:
                    self._shadow_markouts.popleft()
        self._tracked.clear()
        self._tracked.extend(still_tracked)
        while len(self._markouts) > _MARKOUTS_MAX:
            self._markouts.popleft()

    def _round_trip_cost_bps(self) -> float:
        """Honest round-trip cost: taker fee + slippage, both ways (hot-read)."""
        fee = max(0.0, _num(self.config.get("account.fee_bps", 5.0), 5.0))
        slip = max(0.0, _num(self.config.get("account.slippage_bps", 1.5), 1.5))
        return 2.0 * (fee + slip)

    # ------------------------------------------------------------------ #
    # the lens
    # ------------------------------------------------------------------ #

    def _build_lens(self, idx: int) -> Dict[str, Any]:
        """Compute the full lens from the current sample book. Pure read —
        mutates nothing, so lens_snapshot() is safe from any thread that
        can see a consistent bot state (the engine thread)."""
        max_samples = max(8, _int(self.config.get("assayer.max_samples", 64), 64))
        side_samples = max(4, _int(self.config.get("assayer.side_samples", 32), 32))
        min_samples = max(3, _int(self.config.get("assayer.min_samples", 8), 8))
        w_level = _num(self.config.get("assayer.mult_w_level", 0.25), 0.25)
        w_slope = _num(self.config.get("assayer.mult_w_slope", 0.30), 0.30)
        # v4.1: realized trade R is the ground truth and carries the most
        # weight — detection markouts lead, trades decide.
        w_trade = _num(self.config.get("assayer.mult_w_trade", 0.55), 0.55)
        # v5.1 (AI A1): the fixed global mix becomes a learned per-symbol
        # mix. The bandit's cold multipliers are 1.0 and its weights are
        # normalized, so a cold bandit reproduces the config ratio exactly
        # (0.25/0.30/0.55 under the default config); once closed trades
        # label the loops, the mix tilts toward whichever loops actually
        # paid. AI-layer failure keeps the raw config weights above.
        if self._lens_bandit is not None:
            try:
                bw = self._lens_bandit.weights()
                if bw is not None and len(bw) == 3:
                    w_level, w_slope, w_trade = (
                        float(bw[0]), float(bw[1]), float(bw[2]))
            except Exception:
                pass  # keep the config weights
        scale_level = max(1.0, _num(self.config.get("assayer.level_scale_bps", 15.0), 15.0))
        scale_slope = max(1.0, _num(self.config.get("assayer.slope_scale_bps", 40.0), 40.0))
        scale_trade = max(0.01, _num(self.config.get("assayer.trade_scale_r", 0.25), 0.25))

        samples = list(self._markouts)[-max_samples:]
        n = len(samples)
        cost = self._round_trip_cost_bps()

        level: Optional[float] = None
        slope: Optional[float] = None
        long_net: Optional[float] = None
        short_net: Optional[float] = None
        unan_net: Optional[float] = None
        mixed_net: Optional[float] = None
        if n >= min_samples:
            level = sum(s[0] for s in samples) / n
            var = sum((s[1] - sum(t[1] for t in samples) / n) ** 2 for s in samples)
            if var > 1e-12:
                mean_f = sum(t[1] for t in samples) / n
                cov = sum((s[1] - mean_f) * (s[0] - level) for s in samples)
                slope = cov / var
            else:
                slope = 0.0
            longs = [s[0] for s in samples if s[2] == LONG][-side_samples:]
            shorts = [s[0] for s in samples if s[2] == SHORT][-side_samples:]
            if len(longs) >= max(3, min_samples // 2):
                long_net = sum(longs) / len(longs)
            if len(shorts) >= max(3, min_samples // 2):
                short_net = sum(shorts) / len(shorts)
            unan = [s[0] for s in samples if s[3] >= 3]
            mixed = [s[0] for s in samples if s[3] < 3]
            if len(unan) >= 3:
                unan_net = sum(unan) / len(unan)
            if len(mixed) >= 3:
                mixed_net = sum(mixed) / len(mixed)

        trade_r: Optional[float] = None
        if self._trade_rs:
            trade_r = sum(self._trade_rs) / len(self._trade_rs)

        # v5.3 (F2): the shadow split — mean net bps of matured SHADOW
        # samples (the pooled ring above keeps feeding value_multiplier;
        # this key is observability for the measurement-restoration A/B).
        shadow_payback: Optional[float] = None
        if self._shadow_markouts:
            shadow_tail = list(self._shadow_markouts)[-max_samples:]
            shadow_payback = sum(shadow_tail) / len(shadow_tail)

        # Multiplier: neutral until the book can speak.
        mult = 1.0
        if level is not None:
            mult += w_level * math.tanh(level / scale_level)
        if slope is not None:
            mult += w_slope * math.tanh(slope / scale_slope)
        if trade_r is not None:
            mult += w_trade * math.tanh(trade_r / scale_trade)
        mult = min(1.35, max(0.30, mult))
        long_mult = 1.0 if long_net is None else min(1.3, max(0.5, 1.0 + 0.4 * math.tanh(long_net / 12.0)))
        short_mult = 1.0 if short_net is None else min(1.3, max(0.5, 1.0 + 0.4 * math.tanh(short_net / 12.0)))

        # v4.2 (SILENCE-FIX E2): the probe lifts the whole lens toward
        # neutral while its window is live. lift applies to value_multiplier
        # AND to the side multipliers — Trigger consumes vm * side_mult, so
        # the effective credit lift is lift^2 (1.0 default => exactly neutral).
        # v4.2.2: a CONFIDENTLY LEAKING SIDE keeps its honest multiplier —
        # the probe re-samples the side the market might still pay for, it
        # does not pay to relearn that a proven-leaking side still leaks.
        probe_active = self._probe_until_idx >= idx >= 0
        if probe_active:
            lift = self._probe_cfg("lift", 1.0)
            mult = max(mult, lift)
            confident_bps = -abs(self._probe_cfg("confident_bps", 25.0))
            long_mult = lift if long_net is None or long_net > confident_bps else max(long_mult, 0.0)
            short_mult = lift if short_net is None or short_net > confident_bps else max(short_mult, 0.0)

        # v4.1: the verdict reflects the FINAL multiplier (what Trigger
        # actually consumes), not the raw level — DOGE showed level="fasting"
        # while the trade-payback term feasted it to x1.16.
        if probe_active:
            verdict = "probing"
        elif n < min_samples and trade_r is None:
            verdict = "warming"
        elif mult >= 1.05:
            verdict = "paying"
        elif mult <= 0.7:
            verdict = "fasting"
        else:
            verdict = "neutral"

        return {
            "idx": idx,
            "ts": now_ms(),
            "probe": probe_active,
            "probe_reason": self._probe_reason if probe_active else "",
            "probes_used": self._probes_used,
            "value_multiplier": round(mult, 4),
            "long_mult": round(long_mult, 4),
            "short_mult": round(short_mult, 4),
            "info_payback_bps": None if level is None else round(level, 3),
            "focus_slope_bps": None if slope is None else round(slope, 3),
            "long_payback_bps": None if long_net is None else round(long_net, 3),
            "short_payback_bps": None if short_net is None else round(short_net, 3),
            "unanimity_net_bps": None if unan_net is None else round(unan_net, 3),
            "mixed_net_bps": None if mixed_net is None else round(mixed_net, 3),
            "trade_payback_r": None if trade_r is None else round(trade_r, 4),
            "shadow_payback_bps": None if shadow_payback is None
            else round(shadow_payback, 3),
            "shadow_samples": len(self._shadow_markouts),
            "cost_bps": round(cost, 2),
            "samples": n,
            "matured_total": int(self.metrics().get("detections_matured", 0.0)),
            "verdict": verdict,
        }

    def _publish_lens(self, idx: int) -> None:
        """Record metrics, publish the lens on the bus, count it."""
        lens = self._build_lens(idx)
        self.record_metric("value_multiplier", float(lens["value_multiplier"]))
        if lens["info_payback_bps"] is not None:
            self.record_metric("info_payback_bps", float(lens["info_payback_bps"]))
        if lens["focus_slope_bps"] is not None:
            self.record_metric("focus_slope_bps", float(lens["focus_slope_bps"]))
        if lens["trade_payback_r"] is not None:
            self.record_metric("trade_payback_r", float(lens["trade_payback_r"]))
        code = {"warming": 0.0, "neutral": 1.0, "paying": 2.0, "fasting": 3.0, "probing": 4.0}[lens["verdict"]]
        self.record_metric("probe_active", 1.0 if lens.get("probe") else 0.0)
        self.record_metric("verdict_code", code)
        self._lenses += 1
        self.inc_metric("lenses")
        self.bus.publish(TOPICS.ASSAYER_LENS, lens)
        self.log(
            f"lens @{idx}: mult={lens['value_multiplier']:.3f} "
            f"payback={lens['info_payback_bps']}bps slope={lens['focus_slope_bps']} "
            f"trade_r={lens['trade_payback_r']} verdict={lens['verdict']}"
            f"{' [PROBE]' if lens.get('probe') else ''} n={lens['samples']}"
        )
