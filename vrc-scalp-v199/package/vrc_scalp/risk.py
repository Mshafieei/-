"""Risk manager — the authoritative layer (MRC s.31: VRC proposes, risk disposes).

Kept intentionally close to Vacuum Edge's proven implementation, with the
addition of an explicit approve() answer surface (MRC s.37: APPROVED /
REJECTED with a reason).  This module can only *shrink* exposure relative to
the caps; the strategy applies the book-participation cap on top.

v1.2.0 — the mark-to-market equity model is ported from the user's evolved
vacuum_edge branch (P4 there; it never reached VRC until now):

  * drawdown is a *risk carried* measure, so it must see open PnL: the
    strategy feeds ``mark_equity()`` the mark-to-market equity every bar and
    the drawdown / daily-loss gates measure THAT, not only booked equity —
    an open position can otherwise bleed far past the limit before any
    close is booked;
  * ``maybe_rearm()``: a *consecutive-loss* kill switch may re-arm once the
    MTM equity has recovered to the level where it halted — and then only at
    half size, gradually restored by winners (``size_mult``).  A
    max-drawdown halt is structural and never clears itself; only the
    operator's ``manual_reset()`` (or a new day, for a daily-loss halt) can.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import RiskConfig


@dataclass
class RiskState:
    equity: float                     # realised equity (booked closes only)
    day_start_equity: float
    peak_equity: float
    consecutive_losses: int = 0
    trades_this_hour: int = 0
    halted: bool = False
    halt_reason: str = ""
    # P4 (v1.2.0): mark-to-market equity and the level at which a soft halt
    # fired.  Drawdown is measured on MTM equity (realised + open PnL).
    equity_mtm: float = 0.0
    halt_equity: float = 0.0
    # v1.2.0 review fix: the equity level BEFORE the current losing streak —
    # the re-arm reference for the kill switch.  (Recording the level at the
    # moment the halt fires made the switch self-clear on the very next
    # mark: can_trade only runs while flat, where equity_mtm == equity, so
    # the "recovery" condition was trivially true.  Found by adversarial
    # review; the parent branch had the same bug.)
    streak_start_equity: float = 0.0
    # reduced size multiplier while re-arming after a soft halt
    size_mult: float = 1.0


class RiskManager:
    def __init__(self, cfg: RiskConfig):
        self.cfg = cfg
        self.state = RiskState(
            equity=cfg.equity_usd,
            day_start_equity=cfg.equity_usd,
            peak_equity=cfg.equity_usd,
            equity_mtm=cfg.equity_usd,
            streak_start_equity=cfg.equity_usd,
        )

    # ------------------------------------------------------------- sizing
    def size_usd(self, stop_bps: float, rv_bps: float, confidence: float) -> float:
        c = self.cfg
        if self.state.halted or stop_bps <= 0:
            return 0.0
        risk_usd = self.state.equity * c.risk_per_trade_bps / 1e4
        # position such that a stop-out loses risk_usd
        size = risk_usd / (stop_bps / 1e4)
        # volatility targeting: shrink when realised vol exceeds target
        vol_mult = np.clip(c.vol_target_bps / max(rv_bps, 1e-9), c.min_size_mult, c.max_size_mult)
        conf_mult = np.clip(confidence, 0.25, 1.0)
        size *= vol_mult * conf_mult * self.state.size_mult
        # hard caps
        size = min(size, c.max_position_usd, self.state.equity * c.max_leverage)
        return max(size, 0.0)

    # ------------------------------------------------------------- gates
    def mark_equity(self, mtm_equity: float):
        """Feed the current mark-to-market equity (realised + open PnL).

        P4: drawdown is a risk-carried measure, so the gates must see open
        PnL.  Called once per bar by ``VRScalper.step()`` (both the backtest
        and the live adapter drive the identical call — parity by
        construction).
        """
        s = self.state
        s.equity_mtm = float(mtm_equity)
        s.peak_equity = max(s.peak_equity, s.equity_mtm)

    def can_trade(self) -> tuple[bool, str]:
        c, s = self.cfg, self.state
        if s.halted:
            return False, s.halt_reason
        if s.equity_mtm <= 0:
            return False, "no_equity"
        dd = (s.peak_equity - s.equity_mtm) / max(s.peak_equity, 1e-9) * 100
        if dd >= c.max_drawdown_pct:
            s.halted, s.halt_reason = True, f"max_drawdown_{dd:.1f}%"
            s.halt_equity = s.equity_mtm
            return False, s.halt_reason
        day_pnl = (s.equity_mtm - s.day_start_equity) / max(s.day_start_equity, 1e-9) * 100
        if day_pnl <= -c.max_daily_loss_pct:
            s.halted, s.halt_reason = True, f"daily_loss_{day_pnl:.1f}%"
            return False, s.halt_reason
        if s.consecutive_losses >= c.kill_switch_consecutive_losses:
            s.halted, s.halt_reason = True, "consecutive_losses"
            s.halt_equity = s.equity_mtm
            return False, s.halt_reason
        if s.trades_this_hour >= c.max_trades_per_hour:
            return False, "trade_rate_limit"
        return True, "ok"

    def approve(self, size_usd: float, stop_bps: float) -> tuple[bool, str, float]:
        """MRC s.37-style authorization: never widens, only approves/shrinks."""
        ok, reason = self.can_trade()
        if not ok:
            return False, reason, 0.0
        max_size = self.size_usd(stop_bps, 1.0, 1.0)
        if size_usd > max_size:
            return True, "approved_with_reduced_size", max_size
        return True, "approved", size_usd

    # ------------------------------------------------------------- bookkeeping
    def on_fill(self):
        self.state.trades_this_hour += 1

    def on_trade_close(self, pnl_usd: float):
        s = self.state
        prev_losses = s.consecutive_losses
        pre_equity = s.equity
        s.equity += pnl_usd
        s.equity_mtm = s.equity
        s.peak_equity = max(s.peak_equity, s.equity)
        if pnl_usd < 0:
            if prev_losses == 0:
                # start of a losing streak: remember the PRE-streak equity —
                # the genuine-recovery reference for the kill switch
                s.streak_start_equity = pre_equity
            s.consecutive_losses += 1
        else:
            s.consecutive_losses = 0
            # gradually restore size after a soft re-arm
            s.size_mult = min(1.0, s.size_mult + 0.1)

    # ------------------------------------------------------------- re-arm
    def maybe_rearm(self) -> bool:
        """P4: clear a *soft* halt only on genuine recovery.

        A consecutive-loss kill switch re-arms only once the MTM equity has
        recovered to the PRE-STREAK level (the whole losing streak is
        repaid) — and then only at half size, gradually restored by winners.
        While flat and halted, equity cannot move, so the switch genuinely
        holds until the day boundary re-opens it at half size (new_day) or
        the operator resets it (manual_reset).  A max-drawdown halt is
        structural and requires an explicit ``manual_reset()`` — never
        self-clears.
        """
        s = self.state
        if not s.halted:
            return False
        if s.halt_reason.startswith("consecutive_losses"):
            if s.equity_mtm >= s.streak_start_equity and s.equity_mtm > 0:
                s.halted = False
                s.halt_reason = ""
                s.consecutive_losses = 0
                s.size_mult = 0.5
                return True
        return False

    def manual_reset(self):
        """Operator override: clear any halt and restart at reduced size.

        The peak AND the day baseline restart from the CURRENT mark: without
        the day reset, a daily-loss gate would re-halt on the very next check
        (equity still below the old day start), making the operator's reset
        a silent no-op — the operator said "restart", so we restart.
        """
        s = self.state
        s.halted = False
        s.halt_reason = ""
        s.consecutive_losses = 0
        s.size_mult = 0.5
        s.peak_equity = s.equity_mtm
        s.day_start_equity = s.equity_mtm

    def new_hour(self):
        self.state.trades_this_hour = 0

    def new_day(self):
        self.state.day_start_equity = self.state.equity
        # Only *session* halts may clear at the day boundary.  A daily-loss
        # halt clears at full size; a consecutive-loss kill switch holds for
        # the REST of the session it fired in, then re-opens at HALF size —
        # a fresh session is a fresh start, never a same-bar self-clear.
        # A max-drawdown halt is structural and must survive (manual only).
        if self.state.halt_reason.startswith("daily_loss"):
            self.state.halted = False
            self.state.halt_reason = ""
            self.state.size_mult = 1.0
        elif self.state.halt_reason.startswith("consecutive_losses"):
            self.state.halted = False
            self.state.halt_reason = ""
            self.state.consecutive_losses = 0
            self.state.size_mult = 0.5
