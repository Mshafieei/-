"""ENNEAD paper account — the only place money is touched.

PAPER ONLY. There is no exchange adapter and never a live order in ENNEAD.
Fills pay taker fees (both ways) and adverse slippage (bps), because a
scalping environment that ignores costs is a toy, not a lab.

Contract used by Gatekeeper:
    fill = account.open_position(side, qty, ref_price)   -> dict
    fill = account.close_position(ref_price)             -> dict
    account.mark(price); account.equity(); account.drawdown_pct()
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from ..core.config import Config


class PaperAccount:
    """Single-position paper account (scalping engine: max 1 concurrent)."""

    def __init__(self, config: Config) -> None:
        self._cfg = config
        self.initial_equity = float(config.get("account.initial_equity", 10_000.0))
        self.fee_bps = float(config.get("account.fee_bps", 5.0))          # taker, per fill
        self.slippage_bps = float(config.get("account.slippage_bps", 3.0))
        self.cash = self.initial_equity
        self.realized = 0.0
        self.fees_total = 0.0
        self.slippage_total = 0.0
        self.fills: list = []
        # v3.0 (AUDIT-4a F13): persistent equity high-water mark —
        # drawdown_pct used to recompute the peak per call, understating
        # risk after any HWM (10,000 → 10,500 → 9,800 reported 2% dd
        # instead of 6.7%).
        self.peak: float = self.initial_equity
        # live single position
        self.position: Optional[Dict[str, Any]] = None
        self.closed_positions: list = []

    # -- helpers ---------------------------------------------------------------

    def _fee(self, price: float, qty: float) -> float:
        return abs(price * qty) * self.fee_bps / 10_000.0

    def _slip(self, price: float) -> float:
        return price * self.slippage_bps / 10_000.0

    # -- lifecycle ---------------------------------------------------------------

    def open_position(self, side: str, qty: float, ref_price: float, ts: int) -> Dict[str, Any]:
        """Fill at ref_price adjusted ADVERSELY by slippage. Taker fee on notional."""
        if self.position is not None:
            raise RuntimeError("account already holds an open position")
        slip = self._slip(ref_price)
        fill_price = ref_price + slip if side == "long" else ref_price - slip
        fee = self._fee(fill_price, qty)
        self.fees_total += fee
        slip_cost = abs(fill_price - ref_price) * qty
        self.slippage_total += slip_cost
        self.position = {
            "side": side, "qty": qty, "entry_price": fill_price,
            "entry_ref": ref_price, "fee": fee,
            "slippage_cost": slip_cost,
        }
        fill = dict(self.position)
        fill["ts"] = ts
        self.fills.append({"kind": "open", **fill})
        return fill

    def close_position(self, ref_price: float, ts: int) -> Dict[str, Any]:
        """Close the held position. Returns full economics of the round trip."""
        pos = self.position
        if pos is None:
            raise RuntimeError("no open position to close")
        slip = self._slip(ref_price)
        exit_price = ref_price - slip if pos["side"] == "long" else ref_price + slip
        fee = self._fee(exit_price, pos["qty"])
        self.fees_total += fee
        slip_cost = abs(exit_price - ref_price) * pos["qty"]
        self.slippage_total += slip_cost
        direction = 1.0 if pos["side"] == "long" else -1.0
        gross = (exit_price - pos["entry_price"]) * pos["qty"] * direction
        pnl = gross - fee - pos["fee"]
        realized = pnl
        self.realized += realized
        self.cash += realized
        self.peak = max(self.peak, self.cash)   # v3.0 (AUDIT-4a F13)
        record = {
            "side": pos["side"], "qty": pos["qty"],
            "entry_price": pos["entry_price"], "exit_price": exit_price,
            "fees": fee + pos["fee"], "slippage_cost": pos["slippage_cost"] + slip_cost,
            "gross": gross, "pnl": pnl, "ts": ts,
        }
        self.closed_positions.append(record)
        self.position = None
        self.fills.append({"kind": "close", **record})
        return record

    # -- marks -----------------------------------------------------------------

    def mark(self, price: float) -> float:
        """Current equity (cash + mark of the held position)."""
        if self.position is None:
            return self.cash
        pos = self.position
        direction = 1.0 if pos["side"] == "long" else -1.0
        return self.cash + (price - pos["entry_price"]) * pos["qty"] * direction

    def equity(self) -> float:
        return self.cash

    def drawdown_pct(self, mark_price: Optional[float] = None) -> float:
        # v3.0 (AUDIT-4a F13): the HWM is persistent — never recomputed from
        # initial_equity alone again.
        eq = self.cash
        if self.position is not None and mark_price is not None:
            eq = self.mark(mark_price)
        self.peak = max(self.peak, eq)
        peak = self.peak
        if peak <= 0:
            return 0.0
        return max(0.0, (peak - eq) / peak * 100.0)

    def session_pnl(self) -> float:
        return self.cash - self.initial_equity

    # -- reporting ----------------------------------------------------------------

    def stats(self) -> Dict[str, Any]:
        return {
            "initial_equity": self.initial_equity,
            "equity": round(self.cash, 4),
            "session_pnl": round(self.session_pnl(), 4),
            "realized": round(self.realized, 4),
            "fees_total": round(self.fees_total, 4),
            "slippage_total": round(self.slippage_total, 4),
            "open": self.position is not None,
            "closed_count": len(self.closed_positions),
        }
