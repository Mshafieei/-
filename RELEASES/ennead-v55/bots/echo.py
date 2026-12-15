"""ENNEAD Echo bot — the exit engine: leave when the REASON is gone.

"Exit when the REASON is gone, not when a NUMBER is hit."

Entry makes a sound; Echo exits when the echo of the entry thesis dies.
Price levels are Breath's job (SL/TP brackets); Echo exits on INFORMATION:

  * support   — cosine similarity between the freshest Fovea evidence
                streams and the thesis snapshot taken at entry, computed
                over the union of stream keys (a key missing on either
                side counts as 0.5). Vectors are non-negative by design,
                so the cosine is clamped into [0, 1]; a zero-norm side
                yields 0.0.
  * staleness — a thesis nobody refreshes is dying by default: on every
                bar without a fresh detection, the support computed from
                the LAST known streams is multiplied by `stale_decay`
                once per bar since the last fresh evidence.
  * reversal  — a fresh detection facing the OPPOSITE side of the armed
                position kills the thesis immediately (support := 0.0).
  * decay     — support below `exit_support` for `eval_period` consecutive
                bars -> one ExitProposal("thesis_decay").
  * silence   — `max_hold_bars` bars alive without a qualified exit ->
                one ExitProposal("silence_timeout").
  * counterfactual (v5.1) — after every echo-owned exit ("thesis_decay" /
                "opposing_focus") the bot keeps watching for `horizon`
                (6) more bars: would HOLDING have paid? Those markouts (not
                the exited trade's pnl_r) label the HorizonLearner that
                owns the stale_decay multiplier (band [0.85, 1.20]; cold =
                1.0 = the config value unchanged).

Exactly ONE proposal per position (the `proposed` latch — no repeats);
Gatekeeper consumes the first proposal, closes the position, and the
matching `gate.closed` disarms Echo.

Contract compliance:
  * HOT-READ RULE — every tunable is read at USE time via
    self.config.get("echo.<key>", default); nothing is cached in __init__,
    so a mid-session Maestro patch takes effect on the very next bar.
  * STRICT no-lookahead — evaluation runs on closed candles only and only
    detections with idx <= the current bar are ever used.
  * Bus-only communication, stdlib only, no RNG, no print (log/metrics).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import LONG, SHORT, Candle, ExitProposal, now_ms
from .base import BotBase

try:  # v5.1 (B5): the AI layer's blast-radius cap — a broken AI import
    from ..ai import safe_call  # must never take the bot down with it.
except Exception:  # pragma: no cover — local stand-in, same contract
    def safe_call(fn, fallback):  # type: ignore[misc]
        """Minimal stand-in for ennead.ai.safe_call (never raises)."""
        try:
            out = fn()
            if out is None:
                return fallback
            return float(out)
        except Exception:
            return fallback

__all__ = ["EchoBot"]

# Exit-proposal reason labels (shared vocabulary; see core.types.ExitProposal).
REASON_DECAY: str = "thesis_decay"
REASON_REVERSAL: str = "opposing_focus"
REASON_SILENCE: str = "silence_timeout"

# Value substituted for a stream key missing from either evidence vector.
MISSING_STREAM_DEFAULT: float = 0.5

# v5.1 (B5, E2): bounded memory for pending counterfactual evaluations
# (an implementation bound, NOT a trading tunable).
PENDING_CF_MAX: int = 16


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


def _streams(raw: Any) -> Dict[str, float]:
    """Normalize an evidence-streams mapping into a clean Dict[str, float]."""
    if not isinstance(raw, dict):
        return {}
    clean: Dict[str, float] = {}
    for key, value in raw.items():
        clean[str(key)] = _num(value, MISSING_STREAM_DEFAULT)
    return clean


class EchoBot(BotBase):
    """Exit-on-information-decay engine (see the module docstring)."""

    name = "echo"

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)
        # Armed position state (None while idle). Contract keys:
        #   position_id, side, entry_idx, thesis, proposed,
        #   total_below, consecutive_below
        # Echo bookkeeping extensions:
        #   last_streams, last_fresh_idx, last_support, was_below,
        #   proposed_reason, last_eval_idx
        self._armed: Optional[Dict[str, Any]] = None
        # Newest closed bar index seen (fallback clock for malformed events).
        self._last_idx: int = -1
        self._last_close: float = 0.0   # v3.0 (AUDIT-4a F5)
        # Seed the full metric schema so every heartbeat carries it.
        self.record_metric("armed", 0.0)
        self.record_metric("support_now", 0.0)
        self.record_metric("exits_proposed", 0.0)
        self.record_metric("decay_exits", 0.0)
        self.record_metric("reversal_exits", 0.0)
        self.record_metric("timeout_exits", 0.0)
        # v5.1 (B5, E1+E2): the decay half-life learner moved to the AI
        # agents layer AND changed its labels. The v5.0 AdaptiveBand was
        # fed the exited trade's pnl_r sign — at ~1 decay exit per 2
        # sessions it needed weeks to warm, inside a [0.90, 1.10] band too
        # narrow to matter. The HorizonLearner is fed COUNTERFACTUAL
        # markouts instead: after every echo-owned exit the bot watches
        # `horizon` (6) more bars; if holding would have clearly paid, the
        # exit was premature (label -1 → multiplier DOWN → more patience);
        # if it would have clearly bled, the exit saved us (label +1 →
        # multiplier UP → faster decay). Band [0.85, 1.20], cold (8 obs)
        # = 1.0 = behavior unchanged. The learner is the SINGLE source of
        # decay labels — the old pnl_r-sign observe path is gone (no
        # double learning).
        self._pending_cf: List[Dict[str, Any]] = []
        try:
            from ..ai.agents import HorizonLearner
            self._horizon = HorizonLearner()
        except Exception:
            self._horizon = None
        self.record_metric("decay_learn_mult", 1.0)
        self.record_metric("horizon_learner", self._horizon_state())
        self.record_metric("counterfactual_pending", 0.0)
        # Wiring. Subscribing here keeps the bus subscription order equal to
        # the engine construction order (Scribe, Fovea, Trigger, Echo, ...).
        self.subscribe(TOPICS.GATE_OPENED, self._on_gate_opened)
        self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)
        self.subscribe(TOPICS.CANDLE, self._on_candle)
        self.subscribe(TOPICS.FOVEA_DETECTION, self._on_detection)

    # ------------------------------------------------------------------ #
    # public API
    # ------------------------------------------------------------------ #

    @staticmethod
    def cosine_similarity(a: dict, b: dict) -> float:
        """Cosine similarity of two evidence dicts over the UNION of their
        keys (sorted for determinism). A key missing from either dict
        contributes MISSING_STREAM_DEFAULT (0.5) to that side's vector.
        Vectors are non-negative by construction, so the cosine is clamped
        into [0, 1]; if either vector has zero norm the support is 0.0.
        """
        dot = 0.0
        norm_a = 0.0
        norm_b = 0.0
        for key in sorted(set(a.keys()) | set(b.keys())):
            x = _num(a.get(key), MISSING_STREAM_DEFAULT)
            y = _num(b.get(key), MISSING_STREAM_DEFAULT)
            dot += x * y
            norm_a += x * x
            norm_b += y * y
        if norm_a <= 0.0 or norm_b <= 0.0:
            return 0.0
        cos = dot / (math.sqrt(norm_a) * math.sqrt(norm_b))
        if cos <= 0.0:
            return 0.0
        if cos >= 1.0:
            return 1.0
        return cos

    def echo_snapshot(self) -> dict:
        """JSON-safe snapshot of the armed exit state — for Maestro/Immune
        diagnostics and Coroner forensics. Read-only; mutates nothing."""
        st = self._armed
        cfg = self._effective_config()
        if st is None:
            return {
                "armed": False,
                "position_id": None,
                "side": None,
                "entry_idx": None,
                "bars_held": None,
                "thesis": {},
                "last_streams": {},
                "last_fresh_idx": None,
                "stale_bars": None,
                "support_now": 0.0,
                "proposed": False,
                "proposed_reason": None,
                "total_below": 0,
                "consecutive_below": 0,
                "last_eval_idx": None,
                "config": cfg,
            }
        last_fresh_idx = int(st["last_fresh_idx"])
        entry_idx = int(st["entry_idx"])
        return {
            "armed": True,
            "position_id": st["position_id"],
            "side": st["side"],
            "entry_idx": entry_idx,
            "bars_held": (self._last_idx - entry_idx) if self._last_idx >= 0 else None,
            "thesis": dict(st["thesis"]),
            "last_streams": dict(st["last_streams"]),
            "last_fresh_idx": last_fresh_idx,
            "stale_bars": max(0, self._last_idx - last_fresh_idx) if self._last_idx >= 0 else None,
            "support_now": float(st["last_support"]),
            "proposed": bool(st["proposed"]),
            "proposed_reason": st["proposed_reason"],
            "total_below": int(st["total_below"]),
            "consecutive_below": int(st["consecutive_below"]),
            "last_eval_idx": int(st["last_eval_idx"]),
            "config": cfg,
        }

    # ------------------------------------------------------------------ #
    # engine-direct hook (in addition to the bus subscription)
    # ------------------------------------------------------------------ #

    def on_candle(self, candle: Candle) -> None:
        """Engine-direct candle hook — same path as the bus subscription.
        The per-position `last_eval_idx` guard makes double delivery
        (bus publish AND a direct call) idempotent."""
        self._on_candle(candle, {"seq": -1, "ts": candle.ts, "topic": TOPICS.CANDLE})

    # ------------------------------------------------------------------ #
    # bus handlers
    # ------------------------------------------------------------------ #

    def _on_gate_opened(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Arm: adopt the freshly opened position and its thesis snapshot."""
        position_id = self._field(payload, "position_id", None)
        if position_id is None:
            # Defensive fallback: a PositionRecord-shaped payload uses "id".
            position_id = self._field(payload, "id", None)
        side = str(self._field(payload, "side", "") or "")
        entry_idx = self._field(payload, "entry_idx", None)
        if entry_idx is None:
            # Malformed event: assume the newest closed bar.
            entry_idx = self._last_idx
            self.log("gate.opened without entry_idx; assuming idx=%d" % entry_idx,
                     "warning")
        entry_idx = _int(entry_idx, self._last_idx)
        thesis_raw = self._field(payload, "thesis_snapshot", None)
        if thesis_raw is None:
            thesis_raw = self._field(payload, "thesis", None)
        if thesis_raw is None:
            self.log("gate.opened without thesis_snapshot; decay-only guard",
                     "warning")
            thesis_raw = {}
        thesis = _streams(thesis_raw)
        if self._armed is not None and self._armed.get("position_id") != position_id:
            self.log("re-arm while position %s still armed; replaced"
                     % (self._armed.get("position_id"),), "warning")
        # The last evidence KNOWN at entry is the entry evidence itself:
        # seed the refresh clock with the thesis at entry_idx.
        self._armed = {
            "position_id": position_id,
            "side": side,
            "entry_idx": entry_idx,
            "thesis": thesis,
            "proposed": False,
            "total_below": 0,
            "consecutive_below": 0,
            "last_streams": dict(thesis),
            "last_fresh_idx": entry_idx,
            "last_support": 1.0,
            "was_below": False,
            "proposed_reason": None,
            "last_eval_idx": -1,
        }
        self.record_metric("armed", 1.0)
        self.record_metric("support_now", 1.0)
        self.log("armed: position=%s side=%s entry_idx=%d streams=%d"
                 % (position_id, side, entry_idx, len(thesis)))

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Disarm on gate.closed — but only when the position_id matches.

        v5.1 (B5, E1+E2): an ECHO-OWNED exit (exit_reason "thesis_decay"
        or "opposing_focus") no longer labels the decay band with the
        realized pnl_r sign — that signal arrived once per two sessions.
        The close now enqueues a COUNTERFACTUAL evaluation (see
        _enqueue_counterfactual / _resolve_counterfactuals); the
        HorizonLearner it feeds is the single source of the stale_decay
        multiplier. A settlement/synthetic close never queues anything."""
        st = self._armed
        exit_reason_now = str(self._field(payload, "exit_reason", "") or "")
        echo_owned = exit_reason_now in (REASON_DECAY, REASON_REVERSAL)
        # Disarm FIRST (the position is gone regardless of the label).
        if st is None:
            # Not armed (missed gate.opened / already disarmed): an
            # echo-owned exit can still teach the counterfactual learner —
            # the evaluation needs only the record's own fields.
            if echo_owned:
                self._enqueue_counterfactual(payload)
            return
        closed_id = self._field(payload, "position_id", None)
        if closed_id is None:
            closed_id = self._field(payload, "id", None)
        if closed_id is not None and closed_id != st["position_id"]:
            # A different position closed; keep guarding ours.
            return
        if echo_owned:
            self._enqueue_counterfactual(payload)
        self._armed = None
        self.record_metric("armed", 0.0)
        self.record_metric("support_now", 0.0)
        self.log("disarmed: position=%s closed (proposed=%s)"
                 % (st["position_id"], st["proposed"]))

    def _on_candle(self, payload: Any, meta: Dict[str, Any]) -> None:
        """On every closed candle: evaluate the armed thesis."""
        idx = _int(self._field(payload, "idx", None), -1)
        if idx < 0:
            return
        self._last_idx = idx
        # v3.0 (AUDIT-4a F5): remember the CURRENT bar's close so the exit
        # proposal can carry it (Gatekeeper priced echo exits at the STALE
        # previous close — 8bps of random fill error on 94% of them).
        self._last_close = _num(self._field(payload, "close", None), 0.0)
        # v5.1 (B5, E2): mature pending counterfactuals even while idle —
        # the "what if we had held it?" question needs no live position.
        self._resolve_counterfactuals(idx)
        if self._armed is None:
            return
        self._evaluate(idx)

    def _on_detection(self, payload: Any, meta: Dict[str, Any]) -> None:
        """While armed: refresh the evidence and watch for an opposing focus.

        v5.0 (AI-E3): an OPPOSING detection never refreshes the evidence —
        the old code stored its streams first, so a suppressed reversal
        (proposed latch already set) left opposite-side streams feeding the
        support math of the NEXT evaluation."""
        st = self._armed
        if st is None:
            return
        det_idx = _int(self._field(payload, "idx", None), -1)
        if det_idx < 0:
            return
        # Only the NEWEST evidence may refresh or kill the thesis: ignore
        # out-of-order (older) detections.
        if det_idx < int(st["last_fresh_idx"]):
            return
        side = str(self._field(payload, "side", "") or "")
        # Reversal watch FIRST: a fresh detection facing the other way is
        # the loudest possible death of the entry thesis — propose at once
        # and never let its streams masquerade as refreshed evidence.
        if not st["proposed"] and self._is_opposite(side, str(st["side"])):
            self._propose_exit(det_idx, REASON_REVERSAL, 0.0)
            return
        streams = _streams(self._field(payload, "streams", None))
        st["last_streams"] = streams
        st["last_fresh_idx"] = det_idx

    # ------------------------------------------------------------------ #
    # evaluation core
    # ------------------------------------------------------------------ #

    def _evaluate(self, idx: int) -> None:
        """Run one bar of thesis surveillance for the armed position."""
        st = self._armed
        if st is None:
            return
        # Evaluate every closed bar exactly once (makes double candle
        # delivery — bus publish plus an engine on_candle call — idempotent).
        if idx <= int(st["last_eval_idx"]):
            return
        st["last_eval_idx"] = idx

        # HOT-READ RULE: tunables are read at USE time, never cached.
        exit_support = _num(self.config.get("echo.exit_support", 0.55), 0.55)
        eval_period = _int(self.config.get("echo.eval_period", 3), 3)
        max_hold_bars = _int(self.config.get("echo.max_hold_bars", 90), 90)
        freshness_bars = _int(self.config.get("echo.freshness_bars", 5), 5)
        stale_decay = _num(self.config.get("echo.stale_decay", 0.9), 0.9)
        # v5.1 (B5, E1): the multiplier now comes from the counterfactual
        # HorizonLearner (band [0.85, 1.20]; cold = 1.0 = the config value
        # unchanged). safe_call keeps an AI-layer failure from ever
        # touching the exit engine; the absolute stale_decay stays clamped
        # to the operator's [0.70, 0.95] trust band.
        if self._horizon is not None:
            mult = safe_call(lambda: self._horizon.multiplier(), 1.0)
            self.record_metric("decay_learn_mult", round(mult, 3))
            try:
                stale_decay = max(0.70, min(0.95, stale_decay * mult))
            except Exception:
                pass

        # -- 1) fresh evidence -------------------------------------------- #
        det = self._latest_fresh_detection(
            idx, freshness_bars, int(st["entry_idx"]))
        fresh = det is not None
        if fresh:
            st["last_streams"] = _streams(det.get("streams"))
            st["last_fresh_idx"] = _int(det.get("idx"), idx)

        # -- 2) thesis support --------------------------------------------- #
        support = self.cosine_similarity(st["last_streams"], st["thesis"])
        if not fresh:
            # Information decay: nobody refreshed the thesis, so it loses
            # `stale_decay` of its remaining support for EVERY bar since
            # the last fresh evidence ("a thesis nobody refreshes is dying
            # by default").
            stale_bars = idx - int(st["last_fresh_idx"])
            if stale_bars > 0:
                support *= stale_decay ** stale_bars
        if support < 0.0:
            support = 0.0
        elif support > 1.0:
            support = 1.0
        st["last_support"] = support
        self.record_metric("support_now", support)
        self.record_metric("armed", 1.0)

        # -- 3) reversal watch ---------------------------------------------- #
        if fresh and not st["proposed"]:
            det_side = str(det.get("side", "") or "")
            if self._is_opposite(det_side, str(st["side"])):
                self._propose_exit(idx, REASON_REVERSAL, 0.0)
                return  # armed state may be gone (nested gate.closed)

        # -- 4) thesis decay ------------------------------------------------- #
        below = support < exit_support
        if below:
            st["total_below"] = int(st["total_below"]) + 1
            st["consecutive_below"] = int(st["consecutive_below"]) + 1
        else:
            st["consecutive_below"] = 0
        if below != bool(st["was_below"]):
            self.log("support=%.4f is %s exit_support=%.2f (consecutive_below=%d)"
                     % (support, "below" if below else "back above",
                        exit_support, int(st["consecutive_below"])))
        st["was_below"] = below
        if int(st["consecutive_below"]) >= eval_period and not st["proposed"]:
            self._propose_exit(idx, REASON_DECAY, round(support, 4))
            return  # armed state may be gone (nested gate.closed)

        # -- 5) silence timeout (v5.0 AI-E2: support-aware) -------------- #
        # The old timeout cut the highest-support positions first (its
        # exits averaged +0.44R in the v4.3 arm). Now the timeout only
        # fires when support itself has faded below ``silence_support_floor``;
        # a still-supported thesis may ride up to a hard 2x cap (the
        # physical ceiling of a 1m scalp).
        held = idx - int(st["entry_idx"])
        if held >= max_hold_bars and not st["proposed"]:
            silence_floor = _num(
                self.config.get("echo.silence_support_floor", 0.55), 0.55)
            hard_cap = 2 * max(1, max_hold_bars)
            if support < silence_floor or held >= hard_cap:
                self._propose_exit(idx, REASON_SILENCE, round(support, 4))
                # armed state may be gone (nested gate.closed)

    def _propose_exit(self, idx: int, reason: str, support: float) -> None:
        """Publish — at most once per position — an ExitProposal on the bus."""
        st = self._armed
        if st is None or st["proposed"]:
            return
        # Snapshot everything the proposal needs BEFORE publishing: the
        # nested gate.closed handler may clear the armed state mid-publish.
        position_id = st["position_id"]
        bars_below = int(st["total_below"])
        st["proposed"] = True
        st["proposed_reason"] = reason
        self.inc_metric("exits_proposed")
        if reason == REASON_DECAY:
            self.inc_metric("decay_exits")
        elif reason == REASON_REVERSAL:
            self.inc_metric("reversal_exits")
        elif reason == REASON_SILENCE:
            self.inc_metric("timeout_exits")
        self.log("exit proposal: reason=%s position=%s idx=%d support=%.4f "
                 "bars_below=%d" % (reason, position_id, idx, support, bars_below))
        proposal = ExitProposal(
            ts=now_ms(),
            idx=idx,
            position_id=position_id,
            reason=reason,
            support=support,
            bars_below=bars_below,
            close=(self._last_close if self._last_close > 0.0 else None),
        )
        self.bus.publish(TOPICS.ECHO_PROPOSAL, proposal)

    # ------------------------------------------------------------------ #
    # v5.1 (B5): counterfactual exit learning (HorizonLearner)
    # ------------------------------------------------------------------ #

    def _horizon_state(self) -> Dict[str, Any]:
        """JSON-safe learner state for the heartbeat (multiplier / labels
        / reason); a stub when the AI layer is unavailable."""
        if self._horizon is None:
            return {"multiplier": 1.0, "labels": 0, "reason": "ai_unavailable"}
        try:
            return dict(self._horizon.state())
        except Exception:
            return {"multiplier": 1.0, "labels": 0, "reason": "state_error"}

    def _enqueue_counterfactual(self, payload: Any) -> None:
        """Queue a what-if-held evaluation for a just-closed echo-owned
        exit (exit_reason "thesis_decay" or "opposing_focus")."""
        if self._horizon is None:
            return
        exit_idx = _int(self._field(payload, "exit_idx", None), self._last_idx)
        exit_price = _num(self._field(payload, "exit_price", None), 0.0)
        if exit_price <= 0.0:
            # Fallback: the close cache holds the exit bar's close.
            exit_price = self._last_close
        side_raw = str(self._field(payload, "side", "") or "").strip().lower()
        if side_raw == LONG:
            side = 1
        elif side_raw == SHORT:
            side = -1
        else:
            return  # undecidable direction — no honest label exists
        if exit_idx < 0 or exit_price <= 0.0:
            return
        item: Dict[str, Any] = {
            "position_id": (self._field(payload, "position_id", None)
                            or self._field(payload, "id", None)),
            "exit_idx": exit_idx,
            "exit_price": exit_price,
            "side": side,
        }
        self._pending_cf.append(item)
        # Bounded memory: keep the NEWEST PENDING_CF_MAX evaluations.
        if len(self._pending_cf) > PENDING_CF_MAX:
            del self._pending_cf[: len(self._pending_cf) - PENDING_CF_MAX]
        self.record_metric("counterfactual_pending", float(len(self._pending_cf)))
        self.log("counterfactual queued: position=%s exit_idx=%d side=%+d "
                 "exit_price=%.6f" % (item["position_id"], exit_idx, side,
                                      exit_price))

    def _resolve_counterfactuals(self, idx: int) -> None:
        """Mature pending evaluations: `horizon` bars after an echo-owned
        exit, compare the CURRENT close with the exit price and let the
        HorizonLearner label the exit (+1 saved us / -1 premature / 0
        neutral), then observe the label. Idempotent per bar — matured
        items are removed, so the dual candle delivery (bus publish plus
        the engine's direct on_candle call) never double-labels."""
        if self._horizon is None:
            return
        try:
            if self._pending_cf:
                horizon = int(self._horizon.horizon)
                later_close = self._last_close
                still_pending: List[Dict[str, Any]] = []
                for item in self._pending_cf:
                    if later_close > 0.0 and idx >= int(item["exit_idx"]) + horizon:
                        price = float(item["exit_price"])
                        side = int(item["side"])
                        try:
                            label = int(self._horizon.label_for(
                                price, side, later_close))
                            self._horizon.observe(label)
                        except Exception:
                            label = 0
                        markout_bps = ((later_close - price) / price * 1e4 * side
                                       if price > 0.0 else 0.0)
                        self.log("counterfactual label: position=%s "
                                 "markout=%+.2fbps label=%+d"
                                 % (item.get("position_id"), markout_bps, label))
                    else:
                        still_pending.append(item)
                self._pending_cf = still_pending
                self.record_metric("counterfactual_pending",
                                   float(len(self._pending_cf)))
            # Heartbeat visibility: the learner state rides every bar.
            self.record_metric("horizon_learner", self._horizon_state())
        except Exception:
            pass  # the learner must never kill the exit engine

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #

    def _latest_fresh_detection(
        self, idx: int, freshness_bars: int, st_entry_idx: int = -1
    ) -> Optional[Dict[str, Any]]:
        """Newest fovea.detection in bus history that is still fresh.

        Fresh means detection.idx >= idx - freshness_bars. As a strict
        no-lookahead guard, detections with idx > the current closed bar
        are never usable. Returns the history payload dict, or None when
        the information has gone stale.
        """
        threshold = idx - freshness_bars
        # v3.0 (AUDIT-4a F12): only POST-ENTRY detections may refresh the
        # thesis — pre-entry detections used to hold support at 1.0 for the
        # first ~2 bars, stretching the decay clock.
        # v5.0 (AI-E1): the entry's OWN detection (det_idx == entry_idx) is
        # the thesis itself, not a confirmation of it — the refresh floor is
        # now strictly greater than the entry bar. This is what turned
        # thesis_decay into a pure 0.8^n clock (median exit at exactly 6
        # bars, support@exit 0.357 on ALL of them).
        entry_floor = int(st_entry_idx) if st_entry_idx is not None else -1
        for record in reversed(self.bus.history(TOPICS.FOVEA_DETECTION)):
            payload = record[3]
            if not isinstance(payload, dict):
                continue
            det_idx = _int(payload.get("idx"), -1)
            if det_idx < 0:
                continue
            if det_idx > idx:
                continue  # future bar — never usable (no-lookahead)
            if det_idx <= entry_floor:
                continue  # the entry's own or older — the thesis, not evidence FOR it
            if det_idx >= threshold:
                return payload
        return None

    def _effective_config(self) -> Dict[str, Any]:
        """Hot-read the live tunables (never cached) — for snapshots/logs."""
        return {
            "exit_support": _num(self.config.get("echo.exit_support", 0.55), 0.55),
            "eval_period": _int(self.config.get("echo.eval_period", 3), 3),
            "max_hold_bars": _int(self.config.get("echo.max_hold_bars", 90), 90),
            "freshness_bars": _int(self.config.get("echo.freshness_bars", 5), 5),
            "stale_decay": _num(self.config.get("echo.stale_decay", 0.9), 0.9),
        }

    @staticmethod
    def _is_opposite(detection_side: str, position_side: str) -> bool:
        """True only for the canonical long<->short confrontation."""
        det = detection_side.strip().lower()
        pos = position_side.strip().lower()
        return (pos == LONG and det == SHORT) or (pos == SHORT and det == LONG)

    @staticmethod
    def _field(payload: Any, name: str, default: Any = None) -> Any:
        """Read a field from a dict payload OR a dataclass payload."""
        if isinstance(payload, dict):
            return payload.get(name, default)
        return getattr(payload, name, default)
