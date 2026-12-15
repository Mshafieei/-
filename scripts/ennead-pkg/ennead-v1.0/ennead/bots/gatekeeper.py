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
usable bracket is refused. Sizing then converts the bracket's stop distance
into a quantity that risks exactly ``risk_per_trade_pct`` of cash, floored at
``min_qty`` and capped at ``max_notional_x`` of cash.

Qualified exits (first arriving match wins; closes are idempotent per
position id):
  breath.hit      -> close at the hit price, reason is the hit kind ("sl"/"tp")
  breath.alarm    -> close at last close with reason "shock"
  echo.proposal   -> close at last close with the proposal's reason
  maestro_force   -> close at last close when Maestro halts with force_close

All tunables are HOT-READ at use time via ``self.config.get("gatekeeper.*")``
so Maestro's mid-session patches take effect immediately. PAPER ONLY: the
account applies slippage and taker fees; no exchange, no network, no live
orders, no RNG.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Dict, Optional

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import PositionRecord, now_ms
from ..data.account import PaperAccount
from .base import BotBase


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

    def __init__(self, bus: Bus, config: Config, account: PaperAccount) -> None:
        super().__init__(bus, config)
        self.account: PaperAccount = account

        # Market cache: the last CLOSED bar only (strict no-lookahead).
        self._idx: int = -1
        self._last_close: Optional[float] = None

        # Lifecycle state.
        self._open: Optional[PositionRecord] = None
        self._halted: bool = False
        self._halt_force_close: bool = False

        # Key-2 store: latest Brackets payload per position_id (LRU-bounded;
        # "latest" wins because Breath may re-publish ratcheted brackets).
        self._brackets: OrderedDict[str, Any] = OrderedDict()
        # Idempotency bookkeeping: position ids already minted and closed.
        self._closed_ids: OrderedDict[str, None] = OrderedDict()

        # Wiring (within each topic, handlers run in subscription order).
        self.subscribe(TOPICS.CANDLE, self._on_candle)
        self.subscribe(TOPICS.TRIGGER_PROPOSAL, self._on_trigger_proposal)
        self.subscribe(TOPICS.ECHO_PROPOSAL, self._on_echo_proposal)
        self.subscribe(TOPICS.BREATH_BRACKETS, self._on_breath_brackets)
        self.subscribe(TOPICS.BREATH_HIT, self._on_breath_hit)
        self.subscribe(TOPICS.BREATH_ALARM, self._on_breath_alarm)
        self.subscribe(TOPICS.MAESTRO_HALT, self._on_maestro_halt)
        self.subscribe(TOPICS.MAESTRO_RESUME, self._on_maestro_resume)

        # Spec-mandated string-valued metric ("flat" | "open").
        self.record_metric("state", "flat")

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
        risk_pct = float(self.config.get("gatekeeper.risk_per_trade_pct", 0.75))
        risk_amount = cash * risk_pct / 100.0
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
        qty = risk_amount / sl_distance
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
        self._close_position(self._last_close, "shock", self._event_idx(payload))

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
        self._close_position(
            self._last_close, reason, self._event_idx(payload),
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
        # Arm the guard, then announce. Order matters for nested publishes.
        self._mark_closed(record.id)
        self._open = None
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

    def _event_idx(self, payload: Any) -> int:
        """Bar index carried by an exit event, falling back to the cached
        candle index when the event does not carry one."""
        raw = _get(payload, "idx", None)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return self._idx
        return int(raw)
