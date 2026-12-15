"""Baselines for honest comparison (MRC s.29: identical risk budgets and
execution assumptions).

All baselines run through the SAME decision machinery (gates, utility,
risk, latency, exits) — only the signal source differs.  That is the only
fair way to answer "does the merged signal add anything?"

  * momentum-only : 1.5*tanh(mom/5)
  * reversion-only: -1.5*tanh(stretch/4)
  * random        : slow sign-flipping block noise (harness sanity check)
  * no-trade      : equity flat by construction (utility of WAIT = 0)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import Backtester, BacktestResult
from .config import EdgeConfig, RiskConfig
from .pipeline import (build_decision_frame, momentum_score, random_score,
                       reversion_score)
from .strategy import VRScalper


def run_baseline(name: str, quotes: pd.DataFrame, trades: pd.DataFrame,
                 l2: pd.DataFrame | None, edge_cfg: EdgeConfig,
                 risk_cfg: RiskConfig, tick: float = 0.01,
                 seed: int = 0) -> BacktestResult:
    if name == "no_trade":
        frame = build_decision_frame(quotes, trades, l2, edge_cfg, tick)
        equity = pd.Series(risk_cfg.equity_usd, index=frame.index, name="equity")
        return BacktestResult(equity=equity, trades=pd.DataFrame(),
                              metrics={"n_trades": 0, "total_return_pct": 0.0},
                              feature_frame=frame, decisions=pd.DataFrame())
    if name == "momentum":
        score_fn = momentum_score
    elif name == "reversion":
        score_fn = reversion_score
    elif name == "random":
        score_fn = random_score(seed=seed)
    else:
        raise ValueError(f"unknown baseline: {name}")
    frame = build_decision_frame(quotes, trades, l2, edge_cfg, tick,
                                 score_fn=score_fn)
    # fairness: baselines are single-term signals, so give them a confidence
    # from their own signal strength (the edge's multi-term agreement would
    # otherwise shrink baseline sizing and bias the comparison).
    import numpy as _np
    vpin = frame["vpin"].fillna(0.0)
    frame["confidence"] = (frame["raw_score"].abs().clip(0.0, 1.5) / 1.5
                           * (1.0 - 0.5 * vpin)).clip(0.25, 1.0)
    strat = VRScalper(edge_cfg, risk_cfg)
    res = Backtester(strat).run(frame)
    return res
