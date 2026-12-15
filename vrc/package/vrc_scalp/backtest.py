"""Backtester + honest performance diagnostics.

Latency lives inside the strategy (pending orders), so the backtest runs the
exact same code path a live adapter would (parity, MRC s.28).  The backtester
itself only: runs the strategy, collects the equity curve and computes
diagnostics.

Diagnostics go beyond Sharpe: hit-rate, average win/loss, expectancy, MFE
capture, exposure time, decision/audit counts, and a t-stat that is only
reported when it is statistically meaningful (near-identical PnLs from
take-profit-exit runs make a naive t-stat explode — so we expose a
reliability flag and zero it otherwise).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class BacktestResult:
    equity: pd.Series
    trades: pd.DataFrame
    metrics: dict
    feature_frame: pd.DataFrame = field(default_factory=pd.DataFrame)
    decisions: pd.DataFrame = field(default_factory=pd.DataFrame)


class Backtester:
    def __init__(self, strategy):
        self.strategy = strategy

    def run(self, feats: pd.DataFrame) -> BacktestResult:
        frame = feats
        equity = self.strategy.run(frame)
        trades = pd.DataFrame(self.strategy.trades)
        decisions = pd.DataFrame(self.strategy.decisions)
        metrics = self._metrics(equity, trades)
        return BacktestResult(equity=equity, trades=trades, metrics=metrics,
                             feature_frame=frame, decisions=decisions)

    # ------------------------------------------------------------- metrics
    @staticmethod
    def _metrics(equity: pd.Series, trades: pd.DataFrame) -> dict:
        out: dict = {}
        if equity.empty or len(equity) < 2:
            return out
        ret = equity.pct_change().dropna()
        bars_per_year = 365 * 24 * 3600 / max((equity.index[1] - equity.index[0]).total_seconds(), 1e-9)
        ann = np.sqrt(bars_per_year)
        out["total_return_pct"] = (equity.iloc[-1] / equity.iloc[0] - 1) * 100
        out["sharpe"] = float(ret.mean() / (ret.std() + 1e-12) * ann) if len(ret) > 2 else 0.0
        downside = ret[ret < 0]
        out["sortino"] = float(ret.mean() / (downside.std() + 1e-12) * ann) if len(downside) > 2 else 0.0
        peak = equity.cummax()
        dd = (equity / peak - 1.0)
        out["max_drawdown_pct"] = float(dd.min() * 100)
        out["calmar"] = float(out["total_return_pct"] / abs(out["max_drawdown_pct"])) \
            if out["max_drawdown_pct"] != 0 else 0.0
        out["n_trades"] = int(len(trades))
        out.update({"hit_rate": 0.0, "avg_win_usd": 0.0, "avg_loss_usd": 0.0,
                    "expectancy_usd": 0.0, "profit_factor": 0.0,
                    "avg_net_bps": 0.0, "mfe_capture": 0.0,
                    "avg_bars_held": 0.0, "t_stat": 0.0,
                    "t_stat_reliable": False, "exposure_pct": 0.0})
        if len(trades):
            wins = trades[trades["pnl_usd"] > 0]
            losses = trades[trades["pnl_usd"] <= 0]
            out["hit_rate"] = float(len(wins) / len(trades))
            out["avg_win_usd"] = float(wins["pnl_usd"].mean()) if len(wins) else 0.0
            out["avg_loss_usd"] = float(losses["pnl_usd"].mean()) if len(losses) else 0.0
            out["expectancy_usd"] = float(trades["pnl_usd"].mean())
            out["profit_factor"] = float(wins["pnl_usd"].sum() / abs(losses["pnl_usd"].sum())) \
                if len(losses) and losses["pnl_usd"].sum() != 0 else float("inf")
            out["avg_net_bps"] = float(trades["net_bps"].mean())
            out["mfe_capture"] = float((trades["net_bps"] / trades["mfe_bps"].replace(0, np.nan)).median())
            out["avg_bars_held"] = float(trades["bars_held"].mean())
            out["exposure_pct"] = float(
                trades["bars_held"].sum() / max(len(equity), 1) * 100)
            pnl = trades["pnl_usd"].astype(float)
            sd = pnl.std()
            mean = pnl.mean()
            n = len(pnl)
            cv = abs(sd / mean) if mean != 0 else float("inf")
            reliable = bool(n >= 10 and np.isfinite(sd) and sd > 1e-9 and cv >= 0.15)
            out["t_stat_reliable"] = reliable
            out["t_stat"] = float(mean / (sd / np.sqrt(n))) if reliable else 0.0
        return out

    @staticmethod
    def report(res: BacktestResult) -> str:
        m = res.metrics
        lines = ["=== VRC-SCALP backtest (synthetic harness — NOT a profit claim) ==="]
        keys = ["total_return_pct", "sharpe", "sortino", "max_drawdown_pct", "calmar",
                "n_trades", "hit_rate", "expectancy_usd", "profit_factor",
                "avg_net_bps", "mfe_capture", "avg_bars_held", "exposure_pct",
                "t_stat", "t_stat_reliable"]
        for k in keys:
            if k in m:
                v = m[k]
                lines.append(f"{k:>20}: {v:,.4f}" if isinstance(v, float) else f"{k:>20}: {v}")
        if len(res.trades):
            lines.append("\nexit reasons:")
            for r, grp in res.trades.groupby("reason"):
                lines.append(f"  {r:>20}: {len(grp):3d}  avg net {grp['net_bps'].mean():6.2f} bps")
        return "\n".join(lines)
