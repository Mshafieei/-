"""Response-transfer engine (MRC s.5 / 22.5 made concrete and causal).

The MRC thesis: the *meaning* of aggressive flow depends on how much price
response a unit of pressure currently buys.  We estimate, per bar, the rolling
regression slope

    beta_t = Cov(x, y) / Var(x)

where the observation available at bar u pairs

    x_u = flow_norm[u - H]      (aggression observed H bars ago)
    y_u = mid-ret over [u-H, u] in bps   (the response it bought)

Both quantities are fully known at u, so the estimate is causal by
construction (it never peeks: y is the *realised past* response to *past*
pressure).

Outputs per bar:
    beta_bps   : raw slope (bps of price response per unit of flow, per H bars)
    beta_eff   : transmission efficiency = beta+ / rolling_median(beta+),
                 clipped to [0, beta_eff_max].  Normalising beta against its
                 own trailing median makes the conditioning *venue- and
                 regime-agnostic* (an absolute reference saturates on any
                 book whose flow-price coupling is stronger than the guess).
    beta_se    : standard error of the slope (uncertainty)
    beta_accel : beta_t - beta_{t-k} (response acceleration, MRC Pattern E/F)

beta_eff ~ 1 means transmission is at its own recent norm, ~0 means pressure
currently buys ~no price (absorption regime -> the absorption term takes
over; they are complementary by construction — no double counting).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class ResponseModel:
    window: float = 180.0        # seconds for the rolling regression
    horizon: float = 3.0         # seconds ahead the response is measured over
    beta_ref_bps: float = 2.0    # floor for the normalising median (bps)
    beta_eff_max: float = 2.0
    norm_window: int = 120       # bars for the adaptive beta normalisation

    def transform(self, feats: pd.DataFrame, bar_seconds: float = 1.0) -> pd.DataFrame:
        b = bar_seconds
        H = max(int(round(self.horizon / b)), 1)
        W = max(int(self.window / b), 30)

        # y_u = return over the last H bars, in bps (known at u).
        # x_u = flow_norm H bars ago (known at u).  Causal pairing.
        mid = feats["mid"].astype(float)
        y = (mid / mid.shift(H) - 1.0) * 1e4
        x = feats["flow_norm"].shift(H) if "flow_norm" in feats else pd.Series(
            np.nan, index=feats.index)

        out = pd.DataFrame(index=feats.index)
        valid = x.notna() & y.notna()
        xv = x.where(valid)
        yv = y.where(valid)

        mx = xv.rolling(W, min_periods=30).mean()
        my = yv.rolling(W, min_periods=30).mean()
        cov = ((xv - mx) * (yv - my)).rolling(W, min_periods=30).mean()
        var = ((xv - mx) ** 2).rolling(W, min_periods=30).mean()
        beta = cov / (var + 1e-12)
        # residual scale for the slope SE (uncertainty)
        fitted = mx + beta * (xv - mx)
        resid = (yv - fitted).rolling(W, min_periods=30).std()
        sxx = (var * W).clip(lower=1.0)
        beta_se = resid / np.sqrt(sxx)

        out["beta_bps"] = beta
        # adaptive transmission efficiency: beta+ over its own trailing
        # median (floored), so the term is scale-free across venues.
        beta_pos = beta.clip(lower=0.0)
        beta_med = beta_pos.rolling(
            max(int(self.norm_window), 30), min_periods=30).median()
        beta_med = beta_med.clip(lower=max(self.beta_ref_bps * 0.25, 0.25))
        out["beta_eff"] = (beta_pos / beta_med).clip(0.0, self.beta_eff_max)
        out["beta_se"] = beta_se
        k = max(int(30 / b), 5)   # acceleration lookback
        out["beta_accel"] = beta - beta.shift(k)
        out["ret_H_bps"] = y
        return out
