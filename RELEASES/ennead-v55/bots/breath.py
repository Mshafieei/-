"""ENNEAD Breath bot — SL/TP brackets cut from the market's own breathing.

"The market inhales (adverse excursion) and exhales (favorable reach).
Brackets are cut from its OWN recent breathing — never from round numbers —
then only ever tighten (ratchet), never widen."

Breath is the risk-geometry organ of the nine-bot engine. It never decides
WHEN to enter (Trigger's job) or HOW MUCH (Gatekeeper's job); it answers a
single question: at which prices does this position die or take profit,
given how far this market has actually been reaching on its recent bars?

Respiratory math (per candidate, at ref = last close, over the last
``window`` CLOSED bars; with fewer than _MIN_BARS bars the min/max band
defaults are used and the record is marked forced):

  LONG (a reach below the close is adverse, above it favorable):
      adverse_i   = (close_i - low_i)  / close_i * 100
      favorable_i = (high_i  - close_i) / close_i * 100
      sl_pct = percentile(adverse,   adverse_p)   * adverse_pad
      tp_pct = percentile(favorable, favorable_p) * favorable_trim
  SHORT mirrors: sl_pct from (high_i - close_i), tp_pct from
  (close_i - low_i). Both percentages are clamped into their [min, max]
  bands; a clamp that actually changed a value marks the record forced.

Lifecycle of a bracket record:
  * ``trigger.proposal`` -> a PROVISIONAL ``Brackets`` record (position id
    ``pos-{idx:06d}``) is published on ``breath.brackets`` BEFORE the
    Gatekeeper sizes the position (bus subscription order guarantees that
    this bot's handler runs first), cached by position id, and expires
    after _PROVISIONAL_TTL_BARS bars (cleanup on candle). It never
    activates anything on its own.
  * ``gate.opened`` -> the cached provisional is BOUND (or recomputed from
    the reference price when the cache misses) and monitoring goes live;
    the bound record is re-published for the journal.
  * every candle while ACTIVE, strictly in this order and nothing after a
    hit or an alarm:
      1. hit check, PESSIMISTIC (inside one bar the stop wins first);
      2. shock check — the current bar's true range (high - low) versus
         shock_mult * ATR over the prior closed bars: the breath itself
         broke, the bracket's premise is dead (``breath.alarm``);
      3. ratchet migration every ``migrate_every`` bars of holding —
         recompute from the CURRENT window, then only ever TIGHTEN
         (long: SL only up, TP only up; short: SL only down, TP only
         down). NEVER widens.

The entry bar itself is never hit-checked: its high/low predate the fill
(the position opens at that bar's close, inside the same publish chain),
so brackets apply from the next bar onward — the same causality rule the
migration guard (``idx > entry_idx``) makes explicit.

Contract compliance:
  * HOT-READ RULE — every tunable is read at USE time via
    ``self.config.get("breath.<key>", default)``; nothing is cached in
    ``__init__``, so a mid-session Maestro patch takes effect immediately.
  * STRICT no-lookahead — statistics use only stored candles with idx <=
    the bar being processed; the shock ATR baseline excludes the current
    bar; history self-heal never absorbs a candle beyond the event's idx.
  * Bus-only communication, stdlib only, no RNG, no print (log/metrics).

v5.1 AI LAYER (BR1/BR2): a dedicated BracketLearner agent
(``ennead.ai.agents``, one per engine instance) observes the RAW pre-clamp
percentiles of every bracket cut — so the dashboard can finally see when
the hand-set bands fight the market (the 'forced' flag, BR1: 7/7 durable
trades had clamped brackets) — and makes the shock multiplier adaptive:
it rises toward [3.0, 5.0] only after the learner observes repeated
FAVOURABLE-candle shock exits (BR2: the winner-scratching events). While
cold the agent is invisible (shock multiplier == the config constant);
band values, the ratchet, tp_lock_frac and migration are UNTOUCHED. The
agent is optional — a failed import degrades to the exact pre-v5.1
behaviour.
"""
from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import replace
from typing import Any, Dict, List, Optional

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import (
    LONG,
    SHORT,
    Brackets,
    BracketHit,
    Candle,
    now_ms,
)
from .base import BotBase

# v5.1 AI layer (optional by constitution): the market's excursion memory.
# A failed import degrades to the pre-v5.1 behaviour (learner None -> every
# wiring site below is skipped).
try:
    from ..ai.agents import BracketLearner as _BracketLearner
    from ..ai.adaptive import safe_call as _ai_safe_call
except Exception:  # pragma: no cover — the AI layer must be optional
    _BracketLearner = None
    _ai_safe_call = None


def _safe_call(fn, fallback: float) -> float:
    """safe_call when the AI layer is importable; an equivalent local
    fallback otherwise (an agent failure can never kill this bot)."""
    if _ai_safe_call is not None:
        return _ai_safe_call(fn, fallback)
    try:
        out = fn()
        if out is None or not math.isfinite(out):
            return fallback
        return float(out)
    except Exception:
        return fallback


__all__ = ["BreathBot"]

# Minimum closed bars before breathing statistics are trusted; below this
# the min/max band defaults are used and the record is marked forced.
_MIN_BARS: int = 10
# Provisional brackets expire after this many bars (cleanup on candle).
# Aligned with gatekeeper.max_proposal_age_bars=3: the provisional lives
# exactly as long as the proposal that minted it is still consumable.
_PROVISIONAL_TTL_BARS: int = 3
# Bounded candle store (implementation bound, NOT a trading tunable).
_CANDLE_STORE_MAX: int = 1024
# Provisional cache bound (implementation bound, NOT a trading tunable).
_PROVISIONAL_MAX: int = 512


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Field access accepting both dataclass payloads and plain dicts."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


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


class BreathBot(BotBase):
    """Respiratory bracket engine (see the module docstring)."""

    name = "breath"

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)

        # Closed-bar store: idx -> Candle. Insertion order is chronological
        # (the feed is ordered and history self-heal only appends candles
        # newer than everything stored); bounded FIFO eviction.
        self._store: "OrderedDict[int, Candle]" = OrderedDict()
        # Newest stored candle idx (maintained by _store_candle).
        self._newest_idx: int = -1
        # Exactly-once per-bar guard for the candle pipeline.
        self._last_processed_idx: int = -1

        # Provisional brackets awaiting a gate: position_id -> Brackets.
        self._provisional: "OrderedDict[str, Brackets]" = OrderedDict()

        # Active monitoring state (None while idle). Keys:
        #   position_id, side, entry_idx, brackets (Brackets record)
        self._active: Optional[Dict[str, Any]] = None

        # v5.1 (BR1/BR2): the market's own excursion memory — one
        # BracketLearner per engine instance. Observes the RAW pre-clamp
        # percentiles of every bracket cut (BR1 visibility) and adapts the
        # shock multiplier after repeated favourable-candle shock exits
        # (BR2). None when the AI layer is unavailable: every wiring site
        # below is then skipped and behaviour is exactly pre-v5.1.
        self._bracket_learner = None
        if _BracketLearner is not None:
            try:
                self._bracket_learner = _BracketLearner()
            except Exception:
                self._bracket_learner = None

        # Seed the full metric schema so every heartbeat carries it.
        # brackets_live is a 0/1 gauge; forced_brackets / migrations /
        # sl_hits / tp_hits / shocks are cumulative counters;
        # provisional_count is a live gauge of cached provisionals;
        # bracket_learner (state dict) and shock_mult_eff are v5.1 gauges;
        # breath_vetoes (v5.2 BV1) counts forced provisionals refused
        # publication by the honesty-of-breath veto.
        for key in (
            "brackets_live",
            "forced_brackets",
            "migrations",
            "sl_hits",
            "tp_hits",
            "shocks",
            "favorable_shocks",
            "profit_locks",
            "provisional_count",
            "breath_vetoes",
        ):
            self.record_metric(key, 0.0)
        self.record_metric("bracket_learner", self._learner_state())
        self.record_metric("shock_mult_eff", 0.0)

        # Wiring. Subscribing here (not in start()) keeps the documented
        # construction-order semantics of the bus: this bot's
        # trigger.proposal handler runs BEFORE Gatekeeper's, so the
        # provisional bracket already exists when the position is sized.
        self.subscribe(TOPICS.TRIGGER_PROPOSAL, self._on_trigger_proposal)
        self.subscribe(TOPICS.GATE_OPENED, self._on_gate_opened)
        self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)
        self.subscribe(TOPICS.CANDLE, self._on_candle_event)

    # ------------------------------------------------------------------ #
    # lifecycle + public API
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        super().start()
        self.log("breath online: brackets cut from the market's own breathing")

    def on_candle(self, candle: Candle) -> None:
        """Engine-direct candle hook — same path as the bus subscription.
        The per-bar guard in _ingest makes double delivery (bus publish AND
        a direct call) idempotent."""
        self._ingest(candle)

    def bracket_snapshot(self) -> Dict[str, Any]:
        """JSON-safe snapshot for Maestro/Immune diagnostics and Coroner
        forensics: the live bound brackets (if any) plus the number of
        provisional brackets still awaiting a gate. Read-only."""
        active: Optional[Dict[str, Any]] = None
        if self._active is not None:
            record: Brackets = self._active["brackets"]
            active = record.as_dict()
            entry_idx = int(self._active["entry_idx"])
            active["entry_idx"] = entry_idx
            active["bars_held"] = max(0, self._newest_idx - entry_idx)
        return {
            "active": active,
            "provisional_count": len(self._provisional),
        }

    def summary(self) -> Dict[str, Any]:
        out = super().summary()
        out["brackets"] = self.bracket_snapshot()
        return out

    # ------------------------------------------------------------------ #
    # bus handlers
    # ------------------------------------------------------------------ #

    def _on_candle_event(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Candle path via the bus (the engine may ALSO call on_candle
        directly; both paths are exactly-once per bar index)."""
        candle = self._as_candle(payload)
        if candle is not None:
            self._ingest(candle)

    def _on_trigger_proposal(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Pre-position brackets: cut a provisional bracket for the
        candidate BEFORE Gatekeeper sizes it (subscription order)."""
        idx = _int(_get(payload, "idx", None), -1)
        side = str(_get(payload, "side", "") or "").strip().lower()
        if idx < 0:
            self.log("trigger proposal without idx — no brackets", "warning")
            return
        if side not in (LONG, SHORT):
            self.log(
                f"trigger proposal with unknown side {side!r} — no brackets",
                "warning",
            )
            return
        # The proposal's own candle may not have reached this bot's candle
        # handler yet (Trigger runs earlier in the candle chain): self-heal
        # the store from the bus history so the reference close is the
        # CURRENT bar's close whenever the bus carries it.
        self._absorb_history(idx)
        ref = self._close_at_or_before(idx)
        if ref is None or ref <= 0.0:
            self.log(
                f"no reference close for proposal at idx={idx} — no brackets",
                "warning",
            )
            return
        pid = f"pos-{idx:06d}"
        record = self._compute_brackets(side, ref, idx, pid)
        # v5.2 candidate (BV1 — honesty-of-breath veto): a bracket the band
        # had to CLAMP is not this market's breath — publishing it would hand
        # Gatekeeper a geometry the market itself never offered (forensics:
        # 7/7 durable trades had forced brackets; 6 losses, tp_hits=0; the
        # band floor is the cost gate restated as geometry, so a clamp is a
        # confession that the real breath cannot pay the toll). When the
        # veto is enabled, a forced record is neither cached nor published;
        # Gatekeeper's two-key rule then rejects the proposal
        # (missing_brackets) — honest silence instead of clamped geometry.
        # Default OFF (0): behaviour is byte-identical until the A/B
        # constitution promotes it.
        if record.forced and bool(self._cfg_int("breath.honesty_veto", 0)):
            self.inc_metric("breath_vetoes")
            self.log(
                f"breath veto: {pid} {side} raw breath clamped by band "
                f"(sl {record.sl_pct:.3f}% tp {record.tp_pct:.3f}%) — "
                f"no provisional published; gate will reject missing_brackets"
            )
            return
        self._provisional[pid] = record
        self._provisional.move_to_end(pid)
        while len(self._provisional) > _PROVISIONAL_MAX:
            self._provisional.popitem(last=False)
        self.record_metric("provisional_count", float(len(self._provisional)))
        if record.forced:
            self.inc_metric("forced_brackets")
        self.bus.publish(TOPICS.BREATH_BRACKETS, record)
        self.log(
            f"provisional brackets: {pid} {side} entry={record.entry:.2f} "
            f"sl={record.sl:.2f} ({record.sl_pct:.3f}%) "
            f"tp={record.tp:.2f} ({record.tp_pct:.3f}%) "
            f"forced={record.forced}"
        )

    def _on_gate_opened(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Bind + activate: a position exists, its brackets go live."""
        pid = _get(payload, "position_id", None)
        if pid is None:
            # Defensive fallback: a PositionRecord-shaped payload uses "id".
            pid = _get(payload, "id", None)
        if not isinstance(pid, str) or not pid:
            self.log("gate.opened without position_id — ignored", "warning")
            return
        entry_idx = _int(_get(payload, "entry_idx", None), -1)
        if entry_idx < 0:
            entry_idx = self._newest_idx
            self.log(
                f"gate.opened without entry_idx; assuming idx={entry_idx}",
                "warning",
            )
        # Self-heal (same rationale as the proposal path), then bind.
        self._absorb_history(entry_idx)
        entry_ref = _num(_get(payload, "entry_ref", None), 0.0)

        cached = self._provisional.pop(pid, None)
        if cached is not None:
            # Bind the provisional as-is: active monitoring starts with the
            # very brackets the position was sized against.
            record = cached
            self.record_metric(
                "provisional_count", float(len(self._provisional))
            )
        else:
            # No cache hit (foreign position / expired provisional):
            # recompute from the reference price (fallback: last close).
            side = str(_get(payload, "side", "") or "").strip().lower()
            ref = entry_ref if entry_ref > 0.0 else self._close_at_or_before(
                entry_idx
            )
            if side not in (LONG, SHORT) or ref is None or ref <= 0.0:
                self.log(
                    f"cannot build brackets for {pid} — not monitored",
                    "warning",
                )
                return
            record = self._compute_brackets(side, ref, entry_idx, pid)
            if record.forced:
                self.inc_metric("forced_brackets")

        if self._active is not None and self._active.get("position_id") != pid:
            self.log(
                "re-bind while position %s still monitored; replaced"
                % (self._active.get("position_id"),),
                "warning",
            )
        self._active = {
            "position_id": pid,
            "side": record.side,
            "entry_idx": entry_idx,
            "brackets": record,
            # v4.5 (AUTOPSY-V45 FIX-3): the ORIGINAL fill reference and TP —
            # the anchors the breakeven profit-lock trail measures progress
            # from. Migration records re-anchor `entry` to the current close,
            # so without these the trail would forget where the trade began.
            "entry_price": (entry_ref if entry_ref > 0.0 else record.entry),
            "orig_tp": record.tp,
        }
        self.record_metric("brackets_live", 1.0)
        # The position-bound record for the journal (fresh ts, same geometry).
        bound = replace(record, ts=now_ms())
        self.bus.publish(TOPICS.BREATH_BRACKETS, bound)
        self.log(
            f"bound: {pid} {record.side} entry_idx={entry_idx} "
            f"sl={record.sl:.2f} tp={record.tp:.2f} "
            f"migrations={record.migrations}"
        )

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Deactivate monitoring — but only when the position_id matches."""
        st = self._active
        if st is None:
            return
        closed_id = _get(payload, "position_id", None)
        if closed_id is None:
            closed_id = _get(payload, "id", None)
        if closed_id is not None and closed_id != st["position_id"]:
            # A different position closed; keep watching ours.
            return
        self._deactivate("gate_closed")

    # ------------------------------------------------------------------ #
    # candle pipeline
    # ------------------------------------------------------------------ #

    def _ingest(self, candle: Candle) -> None:
        """Exactly-once per closed bar: store, expire stale provisionals,
        then run live monitoring (hit -> shock -> migration)."""
        if candle.idx <= self._last_processed_idx:
            return  # already processed this bar (dual wiring / replay)
        self._last_processed_idx = candle.idx
        self._store_candle(candle)
        self._expire_provisionals(candle.idx)
        self._record_ai_gauges()  # v5.1: heartbeat gauges, fresh every bar
        self._monitor(candle)

    def _monitor(self, candle: Candle) -> None:
        """Live surveillance of the active bracket: hit, shock, migration —
        in that order, and nothing after a hit or an alarm."""
        st = self._active
        if st is None:
            return
        # The entry bar's range predates the fill: brackets apply from the
        # NEXT bar onward (same causality rule the migration guard uses).
        if candle.idx <= int(st["entry_idx"]):
            return
        record: Brackets = st["brackets"]
        side = str(st["side"])
        idx = candle.idx
        pid = str(st["position_id"])

        # 1) hit check — PESSIMISTIC: inside one bar the stop wins first.
        # v4.5 (AUTOPSY-V45 FIX-4): gap-through honesty on the stop — a bar
        # that OPENS beyond the stop fills at the open (the market's actual
        # price), never at the friendlier bracket level. TP fills stay at
        # the bracket (conservative pairing: worst-case loss, no best-case
        # gift on the win side).
        pessimistic_sl = bool(self._cfg_int("breath.pessimistic_sl_fill", 1))
        hit_kind: Optional[str] = None
        hit_price = 0.0
        if side == LONG:
            if candle.low <= record.sl:
                fill = min(candle.open, record.sl) if pessimistic_sl else record.sl
                hit_kind, hit_price = "sl", fill
            elif candle.high >= record.tp:
                hit_kind, hit_price = "tp", record.tp
        else:  # SHORT
            if candle.high >= record.sl:
                fill = max(candle.open, record.sl) if pessimistic_sl else record.sl
                hit_kind, hit_price = "sl", fill
            elif candle.low <= record.tp:
                hit_kind, hit_price = "tp", record.tp
        if hit_kind is not None:
            # Settle the state BEFORE publishing: the nested gate.closed
            # handler (Gatekeeper closes on our hit) must find us idle.
            self._deactivate(hit_kind)
            self.inc_metric("sl_hits" if hit_kind == "sl" else "tp_hits")
            self.bus.publish(
                TOPICS.BREATH_HIT,
                BracketHit(
                    ts=now_ms(),
                    idx=idx,
                    position_id=pid,
                    kind=hit_kind,
                    price=hit_price,
                ),
            )
            self.log(f"hit: {pid} {hit_kind} at {hit_price:.2f} (bar {idx})")
            return  # never touch brackets after a hit

        # 2) shock — the breath itself broke; the bracket's premise is dead.
        # HOT-READ at use time.
        shock_mult = self._cfg_float("breath.shock_mult", 2.5)
        atr_len = self._cfg_int("breath.atr_len", 14)
        atr = self._atr(idx, atr_len)
        if shock_mult > 0.0 and atr is not None and atr > 0.0:
            # v5.1 (BR2): the multiplier is ADAPTIVE — the config value
            # while the learner is cold, raised toward [3.0, 5.0] only
            # after repeated favourable-candle shock exits (the winner-
            # scratching events the forensics found). The enable/disable
            # guard stays on the CONFIG value: a disabled shock check (0)
            # can never be re-enabled by the learner.
            shock_mult_eff = self._shock_mult_eff(shock_mult)
            tr = candle.high - candle.low
            if tr > shock_mult_eff * atr:
                # v4.5 (AUTOPSY-V45 FIX-2): direction-aware shock. The v4.4
                # exit was direction-blind: it closed the SOL short on a
                # 4.7x-ATR bar that moved IN OUR FAVOUR for +0.01R, and 7/7
                # historical shock exits fired on favourable bars (forensic
                # evidence: wins were being converted to scratches). Only an
                # ADVERSE shock (bar closes against the position) kills the
                # premise; a FAVOURABLE shock is a gift — lock it in with a
                # forced ratchet migration instead of paying the spread to
                # exit the best bar of the trade.
                direction_aware = bool(
                    self._cfg_int("breath.shock_direction_aware", 1)
                )
                adverse = (
                    candle.close < candle.open
                    if side == LONG
                    else candle.close > candle.open
                )
                if not direction_aware or adverse:
                    # v5.1 (BR2): feed the learner — a shock EXIT on a
                    # candle that moved in the position's favour
                    # (``not adverse``) is a winner-scratching event;
                    # repeated ones raise the effective multiplier so the
                    # next gift survives its own breath.
                    if self._bracket_learner is not None:
                        try:
                            self._bracket_learner.observe_shock_exit(
                                not adverse
                            )
                        except Exception:
                            pass
                        self._record_ai_gauges()
                    self._deactivate("shock")
                    self.inc_metric("shocks")
                    self.bus.publish(
                        TOPICS.BREATH_ALARM,
                        {
                            "idx": idx,
                            "tr": tr,
                            "atr": atr,
                            "multiple": tr / atr,
                            "position_id": pid,
                            "close": float(candle.close),
                        },
                    )
                    self.log(
                        f"shock: {pid} tr={tr:.2f} > {shock_mult_eff:.2f} x "
                        f"atr={atr:.2f} (multiple={tr / atr:.2f}) — premise dead"
                    )
                    return  # never touch brackets after an alarm
                # favourable shock — protect the gift immediately
                self.inc_metric("favorable_shocks")
                self.log(
                    f"favourable shock: {pid} tr={tr:.2f} > {shock_mult_eff:.2f} x "
                    f"atr={atr:.2f} — ratcheting instead of exiting"
                )
                self._migrate(candle, force=True)
                return  # brackets were touched — done for this bar

        # 3) ratchet migration — only ever tighter, never wider.
        #    v4.5: forced EVERY bar while the profit-lock zone is active —
        #    a gift must be locked the moment it appears, not on the next
        #    migrate_every boundary (spikes reverse within 1-2 bars).
        self._migrate(candle, force=self._lock_reached(candle))

    def _migrate(self, candle: Candle, force: bool = False) -> None:
        """Every ``migrate_every`` bars of holding: recompute from the
        CURRENT window and ratchet — SL may only TIGHTEN (long: only raise;
        short: only lower), TP may only move in the favorable direction
        (long: only raise; short: only lower). NEVER widens. The caller
        guarantees we are still active (no hit, no alarm on this bar).
        v4.5: ``force=True`` bypasses the cadence gate (profit-lock zone /
        favourable shock) so protection is applied THIS bar."""
        st = self._active
        if st is None:
            return
        idx = candle.idx
        entry_idx = int(st["entry_idx"])
        if idx <= entry_idx:
            return
        # HOT-READ at use time.
        migrate_every = self._cfg_int("breath.migrate_every", 8)
        if migrate_every <= 0 or (
            (idx - entry_idx) % migrate_every != 0 and not force
        ):
            return
        ref = candle.close
        if ref is None or ref <= 0.0:
            return
        pid = str(st["position_id"])
        side = str(st["side"])
        old: Brackets = st["brackets"]
        # Candidate cut from the CURRENT breathing (percentiles + bands).
        cand = self._compute_brackets(side, ref, idx, pid)
        if side == LONG:
            new_sl = old.sl if cand.sl <= old.sl else cand.sl  # only raise
            new_tp = old.tp if cand.tp <= old.tp else cand.tp  # only raise
        else:  # SHORT
            new_sl = old.sl if cand.sl >= old.sl else cand.sl  # only lower
            new_tp = old.tp if cand.tp >= old.tp else cand.tp  # only lower

        # v4.5 (AUTOPSY-V45 FIX-3): breakeven-floored trail. Once progress
        # from the ORIGINAL entry towards the ORIGINAL TP has reached
        # tp_lock_frac, the SL is floored at the cost-inclusive breakeven
        # price — a trade that was half-won must never be allowed to become
        # a full loss. The floor is capped 5bps INSIDE the current close so
        # a very tight TP can never place the stop beyond the market.
        lock_frac = self._cfg_float("breath.tp_lock_frac", 0.45)
        if lock_frac > 0.0:
            entry_px = float(st.get("entry_price") or 0.0)
            orig_tp = float(st.get("orig_tp") or 0.0)
            if entry_px > 0.0 and orig_tp > 0.0:
                rt = self._round_trip_rate()
                if side == LONG:
                    progress = (candle.close - entry_px) / max(
                        1e-12, abs(orig_tp - entry_px))
                    be = min(
                        entry_px * (1.0 + rt),
                        candle.close * (1.0 - 0.0005),
                    )
                    if progress >= lock_frac and be > new_sl:
                        new_sl = be
                        self.inc_metric("profit_locks")
                else:
                    progress = (entry_px - candle.close) / max(
                        1e-12, abs(entry_px - orig_tp))
                    be = max(
                        entry_px * (1.0 - rt),
                        candle.close * (1.0 + 0.0005),
                    )
                    if progress >= lock_frac and be < new_sl:
                        new_sl = be
                        self.inc_metric("profit_locks")

        if new_sl == old.sl and new_tp == old.tp:
            # Nothing tightened — the ratchet holds the old geometry; no
            # migration happened and nothing is published.
            return
        # Percentages describe the FINAL (ratcheted) prices vs the new ref,
        # so the published record is internally consistent.
        sl_pct = abs(ref - new_sl) / ref * 100.0
        tp_pct = abs(new_tp - ref) / ref * 100.0
        record = Brackets(
            ts=now_ms(),
            idx=idx,
            position_id=pid,
            side=side,
            entry=ref,
            sl=new_sl,
            tp=new_tp,
            sl_pct=sl_pct,
            tp_pct=tp_pct,
            forced=cand.forced,
            migrations=old.migrations + 1,
        )
        st["brackets"] = record
        self.inc_metric("migrations")
        if record.forced:
            self.inc_metric("forced_brackets")
        self.bus.publish(TOPICS.BREATH_BRACKETS, record)
        self.log(
            f"migration #{record.migrations}: {pid} {side} "
            f"sl {old.sl:.2f}->{new_sl:.2f} tp {old.tp:.2f}->{new_tp:.2f} "
            f"(ref {ref:.2f})"
        )

    # ------------------------------------------------------------------ #
    # v4.5 profit-lock helpers
    # ------------------------------------------------------------------ #

    def _round_trip_rate(self) -> float:
        """Round-trip cost rate (fees + slippage, BOTH fills) as a fraction
        of price — the same toll model Gatekeeper sizes against, so the
        breakeven floor is cost-inclusive by construction."""
        fee_bps = self._cfg_float("account.fee_bps", 5.0)
        slip_bps = self._cfg_float("account.slippage_bps", 3.0)
        return 2.0 * (fee_bps + slip_bps) / 10_000.0

    def _lock_reached(self, candle: Candle) -> bool:
        """v4.5 (AUTOPSY-V45 FIX-3): has the position travelled far enough
        into profit (progress from the ORIGINAL entry towards the ORIGINAL
        TP >= tp_lock_frac) that the breakeven floor must be applied THIS
        bar? Cheap (two comparisons) so it can run every bar."""
        st = self._active
        if st is None:
            return False
        frac = self._cfg_float("breath.tp_lock_frac", 0.45)
        if frac <= 0.0:
            return False
        entry_px = float(st.get("entry_price") or 0.0)
        orig_tp = float(st.get("orig_tp") or 0.0)
        if entry_px <= 0.0 or orig_tp <= 0.0:
            return False
        span = abs(orig_tp - entry_px)
        if span <= 1e-12:
            return False
        if str(st["side"]) == LONG:
            return (candle.close - entry_px) / span >= frac
        return (entry_px - candle.close) / span >= frac

    # ------------------------------------------------------------------ #
    # v5.1 AI layer helpers (BR1/BR2)
    # ------------------------------------------------------------------ #

    def _learner_state(self):
        """The bracket learner's publishable state (0.0 when the AI layer
        is absent) — rides every heartbeat as the ``bracket_learner``
        metric."""
        if self._bracket_learner is None:
            return 0.0
        try:
            return self._bracket_learner.state()
        except Exception:
            return 0.0

    def _shock_mult_eff(self, config_shock_mult: float) -> float:
        """v5.1 (BR2): the effective shock multiplier — exactly the config
        value while the learner is cold (or absent); the learner raises it
        toward [3.0, 5.0] only after it has observed repeated favourable-
        candle shock exits (the winner-scratching events). Bounded and
        cold-safe: any learner failure falls back to the config value."""
        if self._bracket_learner is None:
            return config_shock_mult
        return _safe_call(
            lambda: self._bracket_learner.suggested_shock_mult(
                config_shock_mult
            ),
            config_shock_mult,
        )

    def _record_ai_gauges(self) -> None:
        """v5.1: heartbeat gauges — the learner's state and the effective
        shock multiplier. Refreshed on every closed bar (and after every
        learner observation) so every heartbeat carries current values
        even while no position is being monitored."""
        self.record_metric("bracket_learner", self._learner_state())
        self.record_metric(
            "shock_mult_eff",
            self._shock_mult_eff(self._cfg_float("breath.shock_mult", 2.5)),
        )

    # ------------------------------------------------------------------ #
    # respiratory math
    # ------------------------------------------------------------------ #

    def _compute_brackets(
        self, side: str, ref: float, ref_idx: int, position_id: str
    ) -> Brackets:
        """Cut one bracket from the market's own breathing over the last
        ``window`` closed bars with idx <= ref_idx. Every tunable is
        HOT-READ here, at use time (never cached)."""
        # HOT-READ the whole tuning block at use time.
        window = self._cfg_int("breath.window", 40)
        adverse_p = self._cfg_float("breath.adverse_p", 97.0)
        favorable_p = self._cfg_float("breath.favorable_p", 80.0)
        adverse_pad = self._cfg_float("breath.adverse_pad", 1.05)
        favorable_trim = self._cfg_float("breath.favorable_trim", 0.95)
        # Band bounds are normalized (floored at 0, min <= max) so one bad
        # patch can never invert a band or mint a negative distance.
        min_sl = max(0.0, self._cfg_float("breath.min_sl_pct", 0.15))
        max_sl = max(min_sl, self._cfg_float("breath.max_sl_pct", 1.2))
        min_tp = max(0.0, self._cfg_float("breath.min_tp_pct", 0.25))
        max_tp = max(min_tp, self._cfg_float("breath.max_tp_pct", 3.0))

        sl_pct = min_sl
        tp_pct = min_tp
        forced = True
        bars = self._window_bars(ref_idx, window)
        usable = [c for c in bars if c.close > 0.0]
        if len(usable) >= _MIN_BARS:
            adverse: List[float] = []
            favorable: List[float] = []
            for c in usable:
                if side == SHORT:
                    # Mirrored: pain is ABOVE the close, profit BELOW it.
                    adverse.append((c.high - c.close) / c.close * 100.0)
                    favorable.append((c.close - c.low) / c.close * 100.0)
                else:
                    # LONG: pain is BELOW the close, profit ABOVE it.
                    adverse.append((c.close - c.low) / c.close * 100.0)
                    favorable.append((c.high - c.close) / c.close * 100.0)
            raw_sl = self._percentile(adverse, adverse_p) * adverse_pad
            raw_tp = self._percentile(favorable, favorable_p) * favorable_trim
            # v5.1 (BR1): feed the RAW (pre-clamp) percentiles — percent
            # units, the same as the bands — to the bracket learner so the
            # dashboard can see when the hand-set bands fight the market
            # (the 'forced' flag) before anyone touches a band value.
            if self._bracket_learner is not None:
                try:
                    self._bracket_learner.observe_percentiles(raw_sl, raw_tp)
                except Exception:
                    pass
                self.record_metric(
                    "bracket_learner", self._learner_state()
                )
            # Clamp into the bands; a clamp that actually changed a value
            # marks the whole record as forced.
            clamped_sl = min(max(raw_sl, min_sl), max_sl)
            clamped_tp = min(max(raw_tp, min_tp), max_tp)
            forced = (clamped_sl != raw_sl) or (clamped_tp != raw_tp)
            sl_pct = clamped_sl
            tp_pct = clamped_tp
        # else: fewer than _MIN_BARS closed bars — the market has not
        # breathed long enough to be measured; fall back to the min/max
        # band defaults (forced=True by definition: nothing was measured).

        if side == SHORT:
            sl = ref * (1.0 + sl_pct / 100.0)
            tp = ref * (1.0 - tp_pct / 100.0)
        else:
            sl = ref * (1.0 - sl_pct / 100.0)
            tp = ref * (1.0 + tp_pct / 100.0)
        return Brackets(
            ts=now_ms(),
            idx=ref_idx,
            position_id=position_id,
            side=side,
            entry=ref,
            sl=sl,
            tp=tp,
            sl_pct=sl_pct,
            tp_pct=tp_pct,
            forced=forced,
            migrations=0,
        )

    @staticmethod
    def _percentile(values: List[float], p: float) -> float:
        """Linear-interpolation percentile of `values` (on a sorted copy;
        `p` in 0..100). Empty input yields 0.0 (callers guard with
        _MIN_BARS before relying on the result)."""
        if not values:
            return 0.0
        data = sorted(values)
        if len(data) == 1:
            return data[0]
        if p <= 0.0:
            return data[0]
        if p >= 100.0:
            return data[-1]
        rank = (len(data) - 1) * (p / 100.0)
        lo = int(math.floor(rank))
        hi = int(math.ceil(rank))
        if lo == hi:
            return data[lo]
        return data[lo] + (data[hi] - data[lo]) * (rank - lo)

    # ------------------------------------------------------------------ #
    # store helpers (the only source of breathing statistics)
    # ------------------------------------------------------------------ #

    def _window_bars(self, ref_idx: int, window: int) -> List[Candle]:
        """The last `window` stored closed bars with idx <= ref_idx
        (explicitly sorted by idx — strict no-lookahead)."""
        if window <= 0:
            return []
        bars = [c for c in self._store.values() if c.idx <= ref_idx]
        bars.sort(key=lambda c: c.idx)
        return bars[-window:]

    def _atr(self, idx: int, length: int) -> Optional[float]:
        """Mean true range (high - low) over the last `length` closed bars
        STRICTLY BEFORE `idx` — the current bar is measured against a
        baseline that cannot include itself. None when the baseline is too
        short or the length is degenerate."""
        if length <= 0:
            return None
        bars = [c for c in self._store.values() if c.idx < idx]
        bars.sort(key=lambda c: c.idx)
        if len(bars) < length:
            return None
        total = 0.0
        for c in bars[-length:]:
            total += c.high - c.low
        return total / length

    def _close_at_or_before(self, idx: int) -> Optional[float]:
        """Close of the newest stored candle with candle.idx <= idx (the
        freshest CLOSED price known at bar `idx`)."""
        best: Optional[Candle] = None
        for c in self._store.values():
            if c.idx <= idx and (best is None or c.idx > best.idx):
                best = c
        return best.close if best is not None else None

    def _store_candle(self, candle: Candle) -> None:
        """Idempotent store insert (keyed by idx) with bounded FIFO
        eviction; insertion order stays chronological."""
        if candle.idx in self._store:
            return
        self._store[candle.idx] = candle
        if candle.idx > self._newest_idx:
            self._newest_idx = candle.idx
        while len(self._store) > _CANDLE_STORE_MAX:
            self._store.popitem(last=False)

    def _absorb_history(self, upto_idx: int) -> None:
        """Self-heal: when an event names a bar this bot's candle handler
        has not processed yet (Trigger runs earlier in the candle chain),
        fill the store from the bus history — never beyond `upto_idx`
        (strict no-lookahead). No-op when the store is already current."""
        if upto_idx < 0:
            return
        newest = self._newest_idx
        gap: List[Candle] = []
        for record in reversed(self.bus.history(TOPICS.CANDLE)):
            candle = self._as_candle(record[3])
            if candle is None:
                continue
            if candle.idx > upto_idx:
                continue  # future bar — never usable
            if newest >= 0 and candle.idx <= newest:
                break  # everything older is already stored
            gap.append(candle)
        for candle in reversed(gap):
            self._store_candle(candle)  # oldest first: keep order causal

    def _expire_provisionals(self, idx: int) -> None:
        """Drop provisional brackets older than the TTL (cleanup on
        candle); a provisional never activates anything on its own."""
        expired = [
            pid
            for pid, record in self._provisional.items()
            if idx - record.idx > _PROVISIONAL_TTL_BARS
        ]
        for pid in expired:
            del self._provisional[pid]
        if expired:
            self.record_metric(
                "provisional_count", float(len(self._provisional))
            )
            self.log(f"provisional brackets expired at bar {idx}: {expired}")

    def _deactivate(self, reason: str) -> None:
        """Stop monitoring the active position (idempotent)."""
        st = self._active
        if st is None:
            return
        self._active = None
        self.record_metric("brackets_live", 0.0)
        self.log(
            f"monitoring off: position={st['position_id']} reason={reason}"
        )

    # ------------------------------------------------------------------ #
    # small helpers
    # ------------------------------------------------------------------ #

    def _cfg_float(self, path: str, default: float) -> float:
        """Hot-read a float tunable; fall back to the default on a bad
        patch so one malformed value cannot crash the engine."""
        raw = self.config.get(path, default)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return default

    def _cfg_int(self, path: str, default: int) -> int:
        """Hot-read an int tunable with the same defensive fallback."""
        raw = self.config.get(path, default)
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _as_candle(payload: Any) -> Optional[Candle]:
        """Normalize a Candle dataclass (or its dict form) into a Candle;
        None when the payload is not candle-shaped."""
        if isinstance(payload, Candle):
            return payload
        if not isinstance(payload, dict):
            return None
        raw_idx = payload.get("idx")
        if isinstance(raw_idx, bool) or not isinstance(raw_idx, int):
            return None
        try:
            op = float(payload["open"])
            hi = float(payload["high"])
            lo = float(payload["low"])
            cl = float(payload["close"])
        except (KeyError, TypeError, ValueError):
            return None
        return Candle(
            idx=raw_idx,
            ts=_int(payload.get("ts", 0), 0),
            open=op,
            high=hi,
            low=lo,
            close=cl,
            volume=_num(payload.get("volume", 0.0), 0.0),
            taker_buy=_num(payload.get("taker_buy", 0.0), 0.0),
            trades=_int(payload.get("trades", 0), 0),
        )
