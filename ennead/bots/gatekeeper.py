"""ENNEAD Gatekeeper — the position lifecycle state machine (the vault).

The Gatekeeper is the ONLY bot in the engine that touches money. It owns at
most one paper position at a time and walks it FLAT -> OPEN -> CLOSED; there
is never a cross-bar pending state — a position is opened and closed inside
event publish chains.

THE TWO-KEY RULE (money never moves on a single officer's order):
  key 1 — a FRESH entry desire: a TriggerProposal whose bar age is within
          ``gatekeeper.max_proposal_age_bars`` and whose prospective position
          id has never been minted before.
  key 2 — an EXISTING risk plan: a Brackets record from Breath keyed to the
          very same prospective position id ``pos-{idx:06d}``. Breath
          subscribes to ``trigger.proposal`` BEFORE this bot, so the
          provisional bracket is already stored when the proposal arrives.

A stale desire with a perfect bracket is refused; a fresh desire with no
usable bracket is refused. Sizing then converts the bracket's stop distance — PLUS the venue's
round-trip cost (taker fee + slippage on both fills) — into a quantity
whose worst-case stop-out loss, costs included, is exactly
``risk_per_trade_pct`` of cash (v4.3 cost-aware sizing; sizing on price
distance alone made every stop-out cost ~2R when the bracket was ~13 bps
wide on a 13 bps round-trip venue). A bracket whose cost share exceeds
``gatekeeper.max_cost_frac_of_risk`` of the stop distance is vetoed
(``cost_dominant_bracket``): no geometry that thin can pay the toll.
Floored at ``min_qty`` and capped at ``max_notional_x`` of cash.

Qualified exits (first arriving match wins; closes are idempotent per
position id):
  breath.hit      -> close at the hit price, reason is the hit kind ("sl"/"tp")
  breath.alarm    -> close at last close with reason "shock"
  echo.proposal   -> close at last close with the proposal's reason
  maestro_force   -> close at last close when Maestro halts with force_close

v5.1 AI LAYER (GK1/GK2): sizing is now value-aware and stream-aware. The
vault subscribes to the assayer's lens (``assayer.lens``) and keeps its
``value_multiplier`` (staleness-guarded: silent for > 60 bars reverts to
neutral 1.0), and a RiskSizer agent learns a multiplier in [0.5, 1.5]
from the recent win/loss stream (labels from gate.closed outcomes;
|pnl_r| < 0.05 = scratch). At open:

    risk_pct_eff = base_pct x sizer_mult x value_mult   (cold = 1.0 x 1.0)

so a fresh stack sizes EXACTLY as before, every veto (cost_dominant_
bracket, max_notional_x, min_qty) and the two-key rule are untouched,
and a failed AI import degrades to the flat pre-v5.1 risk.

All tunables are HOT-READ at use time via ``self.config.get("gatekeeper.*")``
so Maestro's mid-session patches take effect immediately. PAPER ONLY: the
account applies slippage and taker fees; no exchange, no network, no live
orders, no RNG.

v5.3: entry-reference honesty (E1 audit metric/log), the forced-bracket
lock (G1, ``gatekeeper.reject_forced_brackets``) and SL-overshoot-aware
sizing (G2, ``gatekeeper.sl_overshoot_buffer``) — all default-off except
the audit metric, which is pure observability.
"""
from __future__ import annotations

import math
from collections import OrderedDict
from typing import Any, Dict, Optional

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import PositionRecord, now_ms
from ..data.account import PaperAccount
from .base import BotBase

# v5.1 AI layer (optional by constitution): the vault's RiskSizer. A failed
# import degrades to the pre-v5.1 flat-risk behaviour (sizer None -> skipped).
try:
    from ..ai.agents import RiskSizer as _RiskSizer
    from ..ai.adaptive import safe_call as _ai_safe_call
except Exception:  # pragma: no cover — the AI layer must be optional
    _RiskSizer = None
    _ai_safe_call = None


def _safe_call(fn, fallback: float) -> float:
    """safe_call when the AI layer is importable; an equivalent local
    fallback otherwise (an agent failure can never kill the vault)."""
    if _ai_safe_call is not None:
        return _ai_safe_call(fn, fallback)
    try:
        out = fn()
        if out is None or not math.isfinite(out):
            return fallback
        return float(out)
    except Exception:
        return fallback


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Field access accepting both dataclass payloads and plain dict payloads."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _num(value: Any, default: float) -> float:
    """Strict numeric coercion: bools and non-numbers fall back to ``default``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value)


class GatekeeperBot(BotBase):
    """Position lifecycle gate for the ENNEAD paper engine.

    States: FLAT -> OPEN -> CLOSED (pending exists only inside one publish
    chain; never across bars). Money moves only when BOTH keys turn: a fresh
    TriggerProposal (key 1) AND a stored Brackets risk plan for the same
    prospective position id (key 2). The Gatekeeper is the only bot that is
    handed a live ``PaperAccount`` by the engine.
    """

    name = "gatekeeper"

    # Bounded-memory housekeeping (implementation bounds, NOT trading
    # tunables, therefore class constants rather than config keys).
    _BRACKETS_CACHE_MAX = 4096   # latest breath.brackets record per position_id
    _CLOSED_IDS_MAX = 1024       # recently minted-and-closed position ids
    # v5.1 (GK1): a value lens silent for more than this many bars is
    # stale — sizing reverts to neutral (1.0) until a fresh lens arrives.
    _LENS_STALE_BARS = 60

    def __init__(self, bus: Bus, config: Config, account: PaperAccount) -> None:
        super().__init__(bus, config)
        self.account: PaperAccount = account

        # Market cache: the last CLOSED bar only (strict no-lookahead).
        self._idx: int = -1
        self._last_close: Optional[float] = None
        # v3.0 (AUDIT-4a F3/F7): a real per-symbol post-exit entry cooldown —
        # re-entries used to land 0-1 bars after an exit (nothing gated them;
        # the ≤5-bar churn cohort alone was worth −$710 of the session).
        self._entry_cooldown_until_idx: Optional[int] = None

        # Lifecycle state.
        self._open: Optional[PositionRecord] = None
        self._halted: bool = False
        self._halt_force_close: bool = False

        # Key-2 store: latest Brackets payload per position_id (LRU-bounded;
        # "latest" wins because Breath may re-publish ratcheted brackets).
        self._brackets: OrderedDict[str, Any] = OrderedDict()
        # Idempotency bookkeeping: position ids already minted and closed.
        self._closed_ids: OrderedDict[str, None] = OrderedDict()

        # v5.1 (GK1): the assayer's value lens — the vault sizes a "paying"
        # lens differently from a "warming" one. _value_mult mirrors the
        # latest lens (1.0 = neutral default); _value_mult_idx is the bar it
        # was minted at (the staleness guard's clock).
        self._value_mult: float = 1.0
        self._value_mult_idx: Optional[int] = None
        # v5.1 (GK2): the risk sizer — a multiplier in [0.5, 1.5] learned
        # from the recent win/loss stream. None when the AI layer is
        # unavailable: sizing is then exactly the pre-v5.1 flat risk.
        self._risk_sizer = None
        if _RiskSizer is not None:
            try:
                self._risk_sizer = _RiskSizer()
            except Exception:
                self._risk_sizer = None

        # Wiring (within each topic, handlers run in subscription order).
        self.subscribe(TOPICS.CANDLE, self._on_candle)
        self.subscribe(TOPICS.TRIGGER_PROPOSAL, self._on_trigger_proposal)
        self.subscribe(TOPICS.ECHO_PROPOSAL, self._on_echo_proposal)
        self.subscribe(TOPICS.BREATH_BRACKETS, self._on_breath_brackets)
        self.subscribe(TOPICS.BREATH_HIT, self._on_breath_hit)
        self.subscribe(TOPICS.BREATH_ALARM, self._on_breath_alarm)
        self.subscribe(TOPICS.MAESTRO_HALT, self._on_maestro_halt)
        self.subscribe(TOPICS.MAESTRO_RESUME, self._on_maestro_resume)
        # v5.1 (GK1): the assayer's lens — hot from the bus (the assayer
        # publishes on the candle chain and after every gate.closed).
        self.subscribe(TOPICS.ASSAYER_LENS, self._on_assayer_lens)

        # Spec-mandated string-valued metric ("flat" | "open").
        self.record_metric("state", "flat")
        # v5.1 gauges: the sizer's state (multiplier / labels / reason) and
        # the lens multiplier actually applied at the last sizing decision
        # (1.0 = neutral or cold).
        self.record_metric("risk_multiplier", self._sizer_state())
        self.record_metric("value_mult_applied", 1.0)

    # -- lifecycle hooks --------------------------------------------------------

    def start(self) -> None:
        super().start()
        self.log("vault sealed — two-key rule armed (flat)")

    def stop(self) -> None:
        if self._open is not None:
            # No unsolicited closes: only qualified exits move money out.
            self.log(f"stop with open position {self._open.id} — left open")
        self.log("vault closed")

    def summary(self) -> Dict[str, Any]:
        out = super().summary()
        out["state"] = self.state()
        return out

    def state(self) -> Dict[str, Any]:
        """Public lifecycle probe for the engine: {"state", "position_id"}."""
        record = self._open
        return {
            "state": "open" if record is not None else "flat",
            "position_id": record.id if record is not None else None,
        }

    # -- market cache -------------------------------------------------------------

    def _on_candle(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Cache the index and the close of the just-closed bar."""
        self._idx = int(_get(payload, "idx", self._idx))
        close = _get(payload, "close", None)
        if close is not None:
            self._last_close = float(close)

    # -- v5.1 value lens + risk sizer (GK1/GK2) ------------------------------------

    def _on_assayer_lens(self, payload: Any, meta: Dict[str, Any]) -> None:
        """The assayer's value lens, hot from the bus. Keep the latest
        value_multiplier and the bar it was minted at; a malformed payload
        is ignored (the previous lens stands until it goes stale)."""
        vm = _num(_get(payload, "value_multiplier", None), 0.0)
        if vm <= 0.0:
            return  # not a usable opinion
        self._value_mult = float(vm)
        self._value_mult_idx = int(
            _num(_get(payload, "idx", None), float(self._idx))
        )

    def _effective_value_mult(self) -> float:
        """The value multiplier in force for sizing RIGHT NOW: the latest
        lens while fresh, neutral 1.0 when no lens was ever seen or the
        assayer has been silent for > _LENS_STALE_BARS bars (a dead lens
        must not silently steer the vault)."""
        if self._value_mult_idx is None or self._value_mult_idx < 0:
            return 1.0
        if self._idx - self._value_mult_idx > self._LENS_STALE_BARS:
            return 1.0
        return self._value_mult

    def _sizer_state(self):
        """The risk sizer's publishable state (0.0 when the AI layer is
        absent) — rides every heartbeat as the ``risk_multiplier`` metric."""
        if self._risk_sizer is None:
            return 0.0
        try:
            return self._risk_sizer.state()
        except Exception:
            return 0.0

    # -- key-2 store ----------------------------------------------------------------

    def _on_breath_brackets(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Store the latest bracket record per position_id (Breath publishes
        the provisional bracket for a candidate before our proposal handler
        runs, and ratchet migrations for an open position afterwards)."""
        pid = _get(payload, "position_id", None)
        if not isinstance(pid, str) or not pid:
            return
        self._brackets[pid] = payload
        self._brackets.move_to_end(pid)
        while len(self._brackets) > self._BRACKETS_CACHE_MAX:
            self._brackets.popitem(last=False)

    @staticmethod
    def _bracket_fields(record: Any) -> Optional[Dict[str, float]]:
        """Normalize a stored Brackets payload into the flat dict carried on
        the PositionRecord. Returns None when the record is unusable."""
        sl = _get(record, "sl", None)
        tp = _get(record, "tp", None)
        sl_pct = _get(record, "sl_pct", None)
        tp_pct = _get(record, "tp_pct", None)
        if sl is None or tp is None or sl_pct is None or tp_pct is None:
            return None
        return {
            "sl": float(sl),
            "tp": float(tp),
            "sl_pct": float(sl_pct),
            "tp_pct": float(tp_pct),
            "forced": 1.0 if _get(record, "forced", False) else 0.0,
        }

    # -- maestro policy ----------------------------------------------------------------

    def _on_maestro_halt(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Lock the gate (no opens). If Maestro demands force_close and a
        position is open, close it NOW at the last close."""
        self._halted = True
        self._halt_force_close = bool(_get(payload, "force_close", False))
        self.log(f"HALT by maestro (force_close={self._halt_force_close})")
        if self._halt_force_close and self._open is not None:
            if self._last_close is None:
                # Unreachable with a priced open position; refuse to guess.
                self.log("force_close requested but no reference price — skipped")
                return
            self._close_position(
                self._last_close, "maestro_force", self._event_idx(payload)
            )

    def _on_maestro_resume(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Unlock the gate; the remembered force flag dies with the halt."""
        self._halted = False
        self._halt_force_close = False
        self.log("RESUME by maestro — gate re-armed")

    # -- key 1: the entry gate -------------------------------------------------------------

    def _on_trigger_proposal(self, payload: Any, meta: Dict[str, Any]) -> None:
        """The two-key rule lives here: an ordered reject ladder, then sizing,
        then the single money-leaving open path."""
        p_idx = int(_get(payload, "idx", -1))
        if p_idx < 0:
            # Malformed desire (no bar identity): it cannot even name a
            # position, so there is nothing to arbitrate. Journal and ignore.
            self.log("ignored malformed trigger proposal (no idx)")
            return
        now_idx = self._idx if self._idx >= 0 else p_idx

        # Reject ladder — reasons checked in spec order.
        if self._halted:
            self._reject(now_idx, "halted", {"maestro": True})
            return
        # v3.0 (AUDIT-4a F2): the warm-up history burst is NOT live data.
        # Opening positions on replayed bars made 85% of "live" trades a
        # backtest the dashboard presented as live performance.
        warmup_bars = int(self.config.get("engine.warmup_bars", 0) or 0)
        if warmup_bars > 0 and now_idx < warmup_bars:
            self._reject(now_idx, "warmup", {"warmup_bars": warmup_bars})
            return
        # v3.0 (AUDIT-4a F7): post-exit entry cooldown.
        if self._entry_cooldown_until_idx is not None \
                and now_idx < int(self._entry_cooldown_until_idx):
            self._reject(now_idx, "entry_cooldown", {
                "until_idx": int(self._entry_cooldown_until_idx),
                "left_bars": int(self._entry_cooldown_until_idx) - now_idx,
            })
            return
        if self._open is not None:
            self._reject(now_idx, "position_open", {"position_id": self._open.id})
            return
        if self.account.position is not None:
            # Defensive: the account holds a position this bot did not open
            # (state desync). Refuse rather than let the account raise.
            self._reject(now_idx, "position_open", {"account_position": True})
            return
        max_age = int(self.config.get("gatekeeper.max_proposal_age_bars", 3))
        age = (self._idx - p_idx) if self._idx >= 0 else 0
        if age > max_age:
            self._reject(
                now_idx, "aged_proposal",
                {"proposal_idx": p_idx, "age_bars": age, "max_age_bars": max_age},
            )
            return
        pid = f"pos-{p_idx:06d}"
        if pid in self._closed_ids:
            # This exact desire was already minted into a position and closed;
            # the gate never mints the same position id twice.
            self._reject(
                now_idx, "aged_proposal",
                {"proposal_idx": p_idx, "consumed": True},
            )
            return
        bracket_record = self._brackets.get(pid)
        if bracket_record is None:
            self._reject(now_idx, "missing_brackets", {"position_id": pid})
            return
        fields = self._bracket_fields(bracket_record)
        if fields is None:
            self._reject(
                now_idx, "missing_brackets",
                {"position_id": pid, "malformed": True},
            )
            return
        # v5.3 (G1 — forced-bracket lock, defense-in-depth): a bracket the
        # band had to CLAMP is not this market's breath. breath.honesty_veto
        # already refuses to PUBLISH forced provisionals; this second layer
        # refuses to SPEND MONEY on one even if it was published anyway
        # (a foreign/replayed record, a veto config flip mid-chain). The
        # v5.2 A/B proved the class: 7/7 durable trades had forced=1.0
        # (6 losses, -58.78); the lock converts that cohort to honest
        # silence (gate rejects "forced_bracket" instead of donating).
        # Default 0 = exact v5.2 behaviour; live.json arms it only after
        # the v5.3 A/B.
        if fields.get("forced", 0.0) \
                and bool(int(self.config.get(
                    "gatekeeper.reject_forced_brackets", 0) or 0)):
            self._reject(now_idx, "forced_bracket", {
                "position_id": pid,
                "sl_pct": fields["sl_pct"],
                "tp_pct": fields["tp_pct"],
            })
            return

        # Sizing — the vault decides how much money is at risk.
        last_close = self._last_close
        if last_close is None or last_close <= 0.0:
            # No usable reference price: the risk distance is undefined, so
            # the risk plan cannot be executed -> key 2 fails.
            self._reject(
                now_idx, "missing_brackets",
                {"position_id": pid, "no_reference_price": True},
            )
            return
        cash = self.account.cash
        # v5.1 (GK1/GK2): risk per trade is now a PRODUCT —
        #   base_pct (config, hot-read) x sizer multiplier (learned from the
        #   recent win/loss stream; cold = 1.0) x the assayer's value
        #   multiplier (warming lens = 1.0; staleness-guarded to 1.0).
        # A fresh stack therefore sizes EXACTLY as before; every veto
        # below (cost_dominant_bracket, max_notional_x, min_qty) and the
        # two-key rule are untouched.
        base_pct = float(self.config.get("gatekeeper.risk_per_trade_pct", 0.75))
        value_mult = self._effective_value_mult()
        # v56 (W7 — 2026-12-14 autopsy): a WARMING lens must not overshoot
        # risk — the fleet's only live win was sized at 1.3054x on an
        # immature lens. Hot-read cap; 0 (or absent) = uncapped legacy.
        _max_vm = _num(self.config.get("gatekeeper.max_value_mult", 0), 0.0)
        if _max_vm > 0.0 and value_mult > _max_vm:
            value_mult = _max_vm
        if self._risk_sizer is not None:
            risk_pct_eff = _safe_call(
                lambda: self._risk_sizer.effective_risk_pct(
                    base_pct, value_mult
                ),
                base_pct,
            )
        else:
            risk_pct_eff = base_pct
        self.record_metric("value_mult_applied", float(value_mult))
        risk_amount = cash * risk_pct_eff / 100.0
        sl_distance = abs(last_close - fields["sl"])
        if sl_distance <= 0.0:
            # Degenerate bracket (SL pinned to the reference price would be a
            # division by zero): a bracket that cannot define a finite risk
            # distance is not a risk plan.
            self._reject(
                now_idx, "missing_brackets",
                {"position_id": pid, "sl_distance": sl_distance},
            )
            return
        # v4.3 (AUTOPSY-C1) cost-aware sizing + cost-dominance veto.
        # The autopsy of 564 closed trades showed: (a) costs (fees+slip,
        # both fills) averaged 103.6% of the intended risk because sizing
        # ignored them entirely -> stop-outs lost ~2R, not 1R; (b) 417 of
        # 457 losses were cost-dominated. Fix: fold the round-trip cost
        # into the risk distance so a stop-out including costs == 1R, and
        # veto brackets whose cost share is structurally too large.
        fee_bps = float(self.config.get("account.fee_bps", 5.0))
        slip_bps = float(self.config.get("account.slippage_bps", 3.0))
        round_trip_rate = 2.0 * (fee_bps + slip_bps) / 10_000.0
        cost_per_unit = round_trip_rate * last_close  # $/unit qty, both fills
        max_cost_frac = float(self.config.get(
            "gatekeeper.max_cost_frac_of_risk", 0.35))
        cost_frac = cost_per_unit / sl_distance
        if cost_frac > max_cost_frac > 0.0:
            # The venue toll eats more of the stop distance than the
            # engine is willing to subsidise: this bracket geometry is
            # unwinnable regardless of direction quality.
            self._reject(now_idx, "cost_dominant_bracket", {
                "position_id": pid,
                "cost_frac": round(cost_frac, 4),
                "max_cost_frac": round(max_cost_frac, 4),
                "round_trip_bps": round(round_trip_rate * 10_000.0, 2),
            })
            return
        # Worst-case stop-out loss = qty*(sl_distance + cost_per_unit)
        # == risk_amount exactly (costs included in the 1R budget).
        # v5.3 (G2 — SL-overshoot-aware sizing): the pessimistic gap fill
        # makes live SL exits realize WORSE than the promised -1R (live
        # average -1.28R on 4/4 SL exits): slippage through the stop is
        # absorbed by equity instead of being reserved by sizing. The
        # buffer inflates the effective SL distance used for qty so a
        # stop-out costs <= 1R again. Default 0.0 = exact v5.2 math;
        # range [0, 1] (0.25 ~= a 20% cut of the historical overshoot).
        try:
            overshoot_buf = float(self.config.get(
                "gatekeeper.sl_overshoot_buffer", 0.0))
        except (TypeError, ValueError):
            overshoot_buf = 0.0
        if not (overshoot_buf > 0.0) \
                or math.isnan(overshoot_buf) or math.isinf(overshoot_buf):
            overshoot_buf = 0.0
        overshoot_buf = min(1.0, max(0.0, overshoot_buf))
        if overshoot_buf > 0.0:
            self.record_metric("sl_overshoot_buffer", overshoot_buf)
        sl_distance_eff = sl_distance * (1.0 + overshoot_buf)
        qty = risk_amount / (sl_distance_eff + cost_per_unit)
        min_qty = float(self.config.get("gatekeeper.min_qty", 0.001))
        if qty < min_qty:
            qty = min_qty
        max_notional_x = float(self.config.get("gatekeeper.max_notional_x", 5.0))
        notional_cap = cash * max_notional_x
        if qty * last_close > notional_cap:
            qty = notional_cap / last_close
            self.inc_metric("sizing_capped")
        if qty <= 0.0:
            # Unfundable size (e.g. a blown account): no money, no gate.
            self._reject(
                now_idx, "missing_brackets",
                {"position_id": pid, "unfundable": True},
            )
            return

        # Open — the only place in the engine where money leaves the vault.
        # `side` is passed through verbatim per the shared vocabulary contract.
        side = str(_get(payload, "side", ""))
        ts = now_ms()
        fill = self.account.open_position(side, qty, last_close, ts)
        record = PositionRecord(
            id=pid,
            side=side,
            entry_idx=p_idx,
            entry_price=float(fill["entry_price"]),
            qty=float(qty),
            opened_ts=int(fill["ts"]),
            risk_amount=float(risk_amount),
            thesis_snapshot=dict(_get(payload, "evidence_snapshot", {}) or {}),
            brackets=fields,
        )
        self._open = record
        self.inc_metric("opens")
        # v5.3 (E1 — entry-reference honesty audit): the bar age between the
        # fill reference and the desire's own bar. 0 = same-bar honest fill
        # (the v5.3 engine reorder guarantees it); > 0 = the fill was priced
        # at an OLDER close — a look-ahead-favourable fill under the v5.2
        # ordering. Pure observability: the metric rides every heartbeat so
        # the A/B (harness gate G2) can assert honesty from the journals.
        self.record_metric("entry_ref_bar_age", float(self._idx - p_idx))
        self.record_metric("state", "open")
        self.bus.publish(TOPICS.GATE_OPENED, {
            "position_id": record.id,
            "side": record.side,
            "entry_idx": record.entry_idx,
            "entry_price": record.entry_price,
            "qty": record.qty,
            "risk_amount": record.risk_amount,
            "thesis_snapshot": record.thesis_snapshot,
            "brackets": record.brackets,
            "entry_ref": last_close,
        })
        self.log(
            f"OPEN {record.id} {record.side} qty={record.qty:.6f} "
            f"entry={record.entry_price:.2f} (ref {last_close:.2f}) "
            f"risk={record.risk_amount:.2f} sl={fields['sl']:.2f} "
            f"tp={fields['tp']:.2f}"
        )
        # v5.3 (E1 — entry-reference audit log): a cheap assertion (warning
        # log line, NEVER an exception) that the fill reference equals the
        # DETECTION bar's close — the A/B asserts entry_ref == close[entry_idx]
        # (harness gate G2). Gated by gatekeeper.entry_ref_audit (default 0
        # = silent, exact v5.2 logging behaviour); armed only for the A/B
        # arms and by the maintainer when auditing fills.
        if bool(int(self.config.get("gatekeeper.entry_ref_audit", 0) or 0)):
            det_close = self._close_at_idx(p_idx)
            if det_close is not None and abs(det_close - last_close) > 1e-9:
                self.log(
                    f"ENTRY-REF AUDIT {record.id}: entry_ref={last_close:.6f} "
                    f"!= close[{p_idx}]={det_close:.6f} "
                    f"(bar_age={self._idx - p_idx}) — fill NOT at the "
                    f"detection bar close",
                    "warning",
                )
            else:
                self.log(
                    f"entry-ref audit {record.id}: entry_ref == "
                    f"close[{p_idx}] ({last_close:.6f}) — honest fill",
                    "info",
                )

    def _close_at_idx(self, idx: int) -> Optional[float]:
        """v5.3 (E1): the close of bar `idx` from the bus candle history
        (newest-first scan; None when the bar has rotated out). Read-only
        and audit-only — never used by any trading decision."""
        try:
            for _seq, _ts, _topic, payload in reversed(
                self.bus.history(TOPICS.CANDLE)
            ):
                if not isinstance(payload, dict):
                    continue
                if _num(payload.get("idx", None), -1.0) == float(idx):
                    close = _num(payload.get("close", None), 0.0)
                    return close if close > 0.0 else None
        except Exception:
            return None
        return None

    def _reject(self, idx: int, reason: str, detail: Dict[str, Any]) -> None:
        """Uniform rejection: metric, bus event, journal line."""
        self.inc_metric("rejected_" + reason)
        self.bus.publish(
            TOPICS.GATE_REJECTED, {"idx": idx, "reason": reason, "detail": detail}
        )
        self.log(f"REJECT {reason} at bar {idx} detail={detail}")

    # -- qualified exits -------------------------------------------------------------------

    def _on_breath_hit(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Exit priority 1: a bracket was hit. Close at the hit price with
        the hit kind as the reason ("sl" | "tp")."""
        record = self._open
        if record is None:
            return
        pid = _get(payload, "position_id", None)
        if pid != record.id:
            # Unknown, stale or already-closed position id: ignored. This is
            # the double-close guard — a closed id never matches again.
            return
        price = _num(_get(payload, "price", None), 0.0)
        if price <= 0.0:
            return  # unusable fill price
        kind = str(_get(payload, "kind", "sl"))
        self._close_position(price, kind, self._event_idx(payload))

    def _on_breath_alarm(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Exit priority 2: market shock. Close at the last close with
        reason "shock". (Alarm payloads are plain dicts; if Breath tags the
        alarm with a foreign position_id — e.g. a candidate bracket — it is
        ignored.)"""
        record = self._open
        if record is None:
            return
        pid = _get(payload, "position_id", None)
        if pid is not None and pid != record.id:
            return
        if self._last_close is None:
            return  # cannot price the exit (unreachable with an open position)
        # v3.0 (AUDIT-4a F5): price the shock exit at the DECIDING bar's
        # close when the alarm carries it (never the stale cached one).
        ref = _num(_get(payload, "close", None), 0.0)
        if ref <= 0.0:
            ref = self._last_close
        self._close_position(ref, "shock", self._event_idx(payload))

    def _on_echo_proposal(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Exit priority 3: thesis decay. Close at the last close with the
        proposal's reason, merging Echo's decay evidence into exit_detail."""
        record = self._open
        if record is None:
            return
        pid = _get(payload, "position_id", None)
        if pid != record.id:
            return  # double-close guard (see _on_breath_hit)
        if self._last_close is None:
            return  # cannot price the exit (unreachable with an open position)
        reason = str(_get(payload, "reason", "thesis_decay"))
        # v3.0 (AUDIT-4a F5): price the thesis exit at the DECIDING bar's
        # close when the proposal carries it (never the stale cached one).
        ref = _num(_get(payload, "close", None), 0.0)
        if ref <= 0.0:
            ref = self._last_close
        self._close_position(
            ref, reason, self._event_idx(payload),
            extra_detail={
                "bars_below": int(_num(_get(payload, "bars_below", None), 0.0)),
                "support_at_exit": _num(_get(payload, "support", None), 0.0),
            },
        )

    # -- the single close path -----------------------------------------------------------------

    def _close_position(
        self,
        ref_price: float,
        reason: str,
        exit_idx: int,
        extra_detail: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Close the currently open position exactly once. Callers guarantee
        a matching open record; the account settles the money first, then the
        idempotency guard is armed BEFORE gate.closed is published (so nested
        events in the same chain can never double-close)."""
        record = self._open
        if record is None:
            return
        fill = self.account.close_position(ref_price, now_ms())
        record.exit_idx = int(exit_idx)
        record.exit_price = float(fill["exit_price"])
        record.fees = float(fill["fees"])
        record.slippage_cost = float(fill["slippage_cost"])
        record.pnl = float(fill["pnl"])
        record.pnl_r = (
            record.pnl / record.risk_amount if record.risk_amount > 0 else 0.0
        )
        record.exit_reason = reason
        record.closed_ts = now_ms()
        detail: Dict[str, Any] = {"bars_held": record.exit_idx - record.entry_idx}
        if extra_detail:
            detail.update(extra_detail)
        record.exit_detail = detail
        # v6.0 (AUDIT-A1): the close record must carry the FINAL bracket —
        # the one actually in force at exit time. Breath ratchets SL/TP as
        # the position travels, but the record used to keep the OPENING
        # bracket, so a ratcheted SL exit masqueraded as an adverse
        # overshoot (the "28.3bps beyond bracket" autopsy artefact: the
        # ratchet had migrated the SL 28bps while the record still reported
        # the opening one). Best-effort and labelled: when Breath never
        # bound this pid the opening bracket stays (v5.2 behaviour).
        final_br = self._final_brackets_for(record.id)
        if final_br is not None:
            try:
                record.brackets = final_br
                record.brackets_final = True
            except Exception:
                pass
        # v5.1 (GK2): feed the risk sizer with this outcome — label +1 win
        # / -1 loss / 0 scratch (|pnl_r| < 0.05). A cold sizer ignores the
        # stream: the multiplier stays exactly 1.0 until min_obs labels.
        if self._risk_sizer is not None:
            pnl_r = float(record.pnl_r or 0.0)
            label = 0 if abs(pnl_r) < 0.05 else (1 if pnl_r > 0.0 else -1)
            try:
                self._risk_sizer.observe(label)
            except Exception:
                pass
            self.record_metric("risk_multiplier", self._sizer_state())
        # Arm the guard, then announce. Order matters for nested publishes.
        self._mark_closed(record.id)
        self._open = None
        # v3.0 (AUDIT-4a F7): arm the post-exit entry cooldown from the
        # exit bar — a real pause, unlike coroner.cooldown_bars which only
        # widens a pathogen window.
        # v4.3 (AUTOPSY-C3 whipsaw): a LOSS arms the longer cooldown
        # (``loss_entry_cooldown_bars``, default 8 = the coroner's CoD-107
        # window). The autopsy showed 97 whipsaw re-entries after same-side
        # losses inside 8 bars, worth -$3,044; winners keep the short pause.
        if record.pnl <= 0.0:
            entry_cd = int(self.config.get(
                "gatekeeper.loss_entry_cooldown_bars", 0) or 0)
            base_cd = int(self.config.get(
                "gatekeeper.entry_cooldown_bars", 0) or 0)
            entry_cd = max(entry_cd, base_cd)
        else:
            entry_cd = int(self.config.get(
                "gatekeeper.entry_cooldown_bars", 0) or 0)
        if entry_cd > 0:
            self._entry_cooldown_until_idx = int(exit_idx) + entry_cd
        self.bus.publish(TOPICS.GATE_CLOSED, record)
        self.inc_metric("closes")
        self.record_metric("last_pnl", record.pnl)
        self.record_metric("pnl_r_last", record.pnl_r)
        self.record_metric("state", "flat")
        self.log(
            f"CLOSE {record.id} {reason} exit={record.exit_price:.2f} "
            f"pnl={record.pnl:.2f} ({record.pnl_r:.2f}R) "
            f"fees={record.fees:.2f} bars_held={detail['bars_held']}"
        )

    def _mark_closed(self, pid: str) -> None:
        """Remember a minted-and-closed position id (bounded FIFO)."""
        self._closed_ids[pid] = None
        while len(self._closed_ids) > self._CLOSED_IDS_MAX:
            self._closed_ids.popitem(last=False)

    # -- small helpers ---------------------------------------------------------------------------

    def _final_brackets_for(self, pid: str) -> Optional[Dict[str, Any]]:
        """v6.0 (AUDIT-A1): the latest Breath bracket record for this
        position — the migrated SL/TP in force at close time (Breath
        publishes one per bind and every migration). Best-effort: None when
        Breath never bound this pid."""
        try:
            hist = self.bus.history(TOPICS.BREATH_BRACKETS, 200) or []
        except Exception:
            return None
        for _rec in reversed(hist):
            pl = _rec[3] if isinstance(_rec, (tuple, list)) and len(_rec) >= 4 else None
            if not isinstance(pl, dict):
                continue
            cand = pl
            if "position_id" not in cand and isinstance(cand.get("record"), dict):
                cand = cand["record"]
            if cand.get("position_id") != pid:
                continue
            sl = cand.get("sl")
            tp = cand.get("tp")
            if sl is None or tp is None:
                continue
            out = dict(cand)
            out.pop("ts", None)
            return out
        return None

    def _event_idx(self, payload: Any) -> int:
        """Bar index carried by an exit event, falling back to the cached
        candle index when the event does not carry one."""
        raw = _get(payload, "idx", None)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return self._idx
        return int(raw)
