"""Regime classifier (from Vacuum Edge, kept as the soft layer).

A scalp model must know whether it is in a trend, a chop, or a vacuum, because
the *same* imbalance signal means opposite things in different regimes.
The output feeds (a) the reversion/momentum gating in the edge score and
(b) the market-state machine in `state.py`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class RegimeClassifier:
    window: float = 300.0
    trend_threshold: float = 0.45
    vol_threshold: float = 1.4

    def transform(self, feats: pd.DataFrame, bar_seconds: float = 1.0) -> pd.DataFrame:
        n = max(int(self.window / bar_seconds), 10)
        out = pd.DataFrame(index=feats.index)

        ret = feats["mid"].pct_change().fillna(0.0)
        # Kaufman efficiency ratio: |net move| / path length, scale-free.
        dmid = feats["mid"].diff()
        net = feats["mid"].diff(n)
        path = dmid.abs().rolling(n, min_periods=max(5, n // 5)).sum()
        out["efficiency"] = (net.abs() / (path + 1e-9)).clip(0, 1)

        # realised vol vs its own slow baseline -> vol regime
        rv = ret.rolling(max(10, n // 10), min_periods=5).std()
        base = rv.rolling(n, min_periods=max(10, n // 5)).median()
        out["vol_ratio"] = (rv / (base + 1e-12)).clip(0, 5)

        # spread regime
        out["spread_ratio"] = (feats["spread_bps"] /
                               (feats["spread_bps"].rolling(n, min_periods=10).median() + 1e-9)).clip(0, 5)

        trend = (out["efficiency"] > self.trend_threshold)
        high_vol = (out["vol_ratio"] > self.vol_threshold)
        out["is_trend"] = trend.astype(float)
        out["is_chop"] = (~trend & ~high_vol).astype(float)
        out["is_vacuum"] = (high_vol & (out["spread_ratio"] > 1.2)).astype(float)
        # soft "trendiness" for gating: 0 = pure chop, 1 = clean trend
        out["trend_score"] = out["efficiency"].clip(0, 1)
        return out
