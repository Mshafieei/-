"""Pressure–Resistance Index (MRC s.4 / 22.4 made concrete).

PRI is a *descriptive feature*, not a probability and not a standalone signal
(the spec is explicit about this).  Per side:

    pressure_buy  = EWMA(buy notional share of gross flow)        in [0, 1]
    resistance_ask = ask-side band notional / its rolling median
                     * persistence (1 - depth coefficient of variation)

    PRI_buy  = pressure_buy  / (resistance_ask + eps)
    PRI_sell = pressure_sell / (resistance_bid  + eps)

The edge uses only the bounded tilt  tanh(PRI_buy - PRI_sell)  so the term
cannot explode, and the config weight on it is deliberately small (0.30).
Displayed liquidity is never assumed to be genuine resting liquidity: the
persistence factor discounts depth that flickers.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class PressureModel:
    window: float = 60.0           # persistence / resistance window (seconds)
    half_life: float = 10.0         # EWMA memory for the pressure shares

    def transform(self, feats: pd.DataFrame, bar_seconds: float = 1.0) -> pd.DataFrame:
        b = bar_seconds
        w = max(int(self.window / b), 10)
        out = pd.DataFrame(index=feats.index)

        gross = feats["gross"].astype(float) if "gross" in feats else None
        if gross is None:
            out["pri_term"] = 0.0
            return out

        alpha = 1.0 - np.exp(-np.log(2.0) / max(self.half_life / b, 1e-6))
        p_buy = (feats["buy_vol"] / (gross + 1e-9)).ewm(alpha=alpha, adjust=False).mean()
        p_sell = (feats["sell_vol"] / (gross + 1e-9)).ewm(alpha=alpha, adjust=False).mean()

        # resistance from the L2 band walls when present, else touch sizes.
        if {"bid_wall", "ask_wall"}.issubset(feats.columns):
            d_bid = feats["bid_wall"].astype(float)
            d_ask = feats["ask_wall"].astype(float)
        else:
            d_bid = feats["bid_size"].astype(float)
            d_ask = feats["ask_size"].astype(float)

        def _resistance(depth: pd.Series) -> pd.Series:
            med = depth.rolling(w, min_periods=10).median()
            cv = depth.rolling(w, min_periods=10).std() / (med + 1e-9)
            persistence = (1.0 - cv.clip(0, 1))          # flicker discount
            norm = (depth / (med + 1e-9)).clip(0.0, 3.0)
            return norm * persistence

        r_ask = _resistance(d_ask)   # what a buyer must push through
        r_bid = _resistance(d_bid)   # what a seller must push through

        pri_buy = p_buy / (r_ask + 1e-3)
        pri_sell = p_sell / (r_bid + 1e-3)
        out["pri_term"] = np.tanh(pri_buy - pri_sell)
        out["pressure_buy"] = p_buy.clip(0, 1)
        out["pressure_sell"] = p_sell.clip(0, 1)
        out["resistance_ask"] = r_ask
        out["resistance_bid"] = r_bid
        return out
