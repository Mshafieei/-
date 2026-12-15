"""End-to-end demo: build the decision frame, run the scalper, report.

Usage:
    python -m vrc_scalp.demo                        # synthetic harness
    python -m vrc_scalp.demo --csv dir               # dir/{quotes,trades,l2}.*
    python -m vrc_scalp.demo --seconds 7200 --seed 7
"""
from __future__ import annotations

import argparse
import os

import pandas as pd

from .backtest import Backtester, BacktestResult
from .config import EdgeConfig, RiskConfig
from .data import load_l2, load_quotes, load_trades, synthetic_feed
from .pipeline import build_decision_frame
from .strategy import VRScalper


def run(quotes: pd.DataFrame, trades: pd.DataFrame, l2: pd.DataFrame | None = None,
        edge_cfg: EdgeConfig | None = None, risk_cfg: RiskConfig | None = None,
        tick: float = 0.01, frame: pd.DataFrame | None = None
        ) -> tuple[BacktestResult, pd.DataFrame]:
    ec = edge_cfg or EdgeConfig()
    rc = risk_cfg or RiskConfig()
    if frame is None:
        frame = build_decision_frame(quotes, trades, l2, ec, tick=tick)
    strat = VRScalper(ec, rc)
    res = Backtester(strat).run(frame)
    return res, frame


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=None, help="directory with quotes/trades[/l2] files")
    ap.add_argument("--seconds", type=int, default=3600)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    if args.csv:
        def _find(name):
            for ext in (".parquet", ".csv"):
                p = os.path.join(args.csv, name + ext)
                if os.path.exists(p):
                    return p
            if name == "l2":
                return None
            raise FileNotFoundError(name)
        quotes = load_quotes(_find("quotes"))
        trades = load_trades(_find("trades"))
        l2p = _find("l2")
        l2 = load_l2(l2p) if l2p else None
    else:
        quotes, trades, l2 = synthetic_feed(n_seconds=args.seconds, seed=args.seed)

    res, frame = run(quotes, trades, l2)
    print(Backtester.report(res))
    if len(res.decisions):
        print("\ndecision audit (last 10):")
        cols = [c for c in ("ts", "action", "side", "reason", "score", "u", "lcb", "state")
                if c in res.decisions.columns]
        print(res.decisions[cols].tail(10).to_string(index=False))
    if not res.trades.empty:
        print("\nlast trades:")
        print(res.trades.tail(8).to_string(index=False))


if __name__ == "__main__":
    main()
