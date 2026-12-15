"""Liquidity map: where is the path of least resistance — and does it refill?

Two upgrades over Vacuum Edge (both are MRC ideas made concrete):

1. Vectorised L2 aggregation (the old groupby-per-timestamp loop could not
   survive a real tick rate).
2. *Resilience*: a thin book is only a real vacuum if it stays thin.  We
   measure the replenishment rate after consumption events (how fast touch
   depth climbs from its recent trough back toward its rolling median) and
   discount the vacuum gap when the book refills quickly (MRC Pattern D,
   "false recovery").

    gap_raw  = (behind_usd - ahead_usd) / (behind_usd + ahead_usd + eps)
    replenish r_t   = (D_t - min D) / (median D - min D + eps)  over window m
    resilience     = EWMA(r) in [0, 1]
    gap_eff        = gap_raw * (1 - replenish_discount * resilience)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class LiquidityMap:
    levels: int = 5
    tick: float = 0.5
    replenish_window: float = 12.0     # seconds for the replenishment measure
    replenish_discount: float = 0.7
    resilience_half_life: float = 5.0  # seconds EWMA

    # ------------------------------------------------------------- L2 depth
    def from_l2(self, l2: pd.DataFrame, bar_seconds: float = 1.0) -> pd.DataFrame:
        """l2 columns: ts, side ('bid'/'ask'), price, size (multiple rows/ts).

        Fully vectorised: best bid/ask per timestamp via groupby agg, band
        notional via a filtered groupby sum.  No per-timestamp Python loop.
        """
        if l2 is None or l2.empty:
            return pd.DataFrame()
        l2 = l2.copy()
        l2["ts"] = pd.to_datetime(l2["ts"], utc=True)
        l2["notional"] = l2["price"] * l2["size"]

        bids = l2[l2["side"] == "bid"]
        asks = l2[l2["side"] == "ask"]
        if bids.empty or asks.empty:
            return pd.DataFrame()
        best_bid = bids.groupby("ts")["price"].max().rename("best_bid")
        best_ask = asks.groupby("ts")["price"].min().rename("best_ask")
        book = pd.concat([best_bid, best_ask], axis=1).dropna()
        if book.empty:
            return pd.DataFrame()

        banded = l2.join(book, on="ts", how="inner")
        in_band = (
            ((banded["side"] == "bid")
             & (banded["price"] >= banded["best_bid"] - self.levels * self.tick))
            | ((banded["side"] == "ask")
               & (banded["price"] <= banded["best_ask"] + self.levels * self.tick))
        )
        band = banded.loc[in_band].groupby(["ts", "side"])["notional"].sum().unstack("side")
        band = band.reindex(columns=["bid", "ask"]).fillna(0.0)
        band.columns = ["bid_wall", "ask_wall"]
        band["mid"] = (book["best_bid"] + book["best_ask"]) / 2.0

        wall_eps = 1e-9
        band["liquidity_gap"] = ((band["bid_wall"] - band["ask_wall"])
                                 / (band["bid_wall"] + band["ask_wall"] + wall_eps)).clip(-1, 1)
        band = band[["mid", "bid_wall", "ask_wall", "liquidity_gap"]]
        out = band.resample(f"{bar_seconds}s", closed="right", label="right").last()
        return out.dropna(subset=["mid"])

    # ----------------------------------------------------------- resilience
    @staticmethod
    def resilience_from_touch(feats: pd.DataFrame, window: int = 12,
                              half_life: float = 5.0) -> pd.Series:
        """Replenishment rate of touch depth, from L1 sizes (works book-less L2).

        D_t = bid_size + ask_size at the touch.
        r_t = (D_t - min D) / (median D - min D + eps) over the trailing window
        -> 1 when depth is back at its usual level, ~0 right after consumption.
        EWMA-smoothed; exposed as `resilience` in [0, 1].
        """
        d = (feats["bid_size"] + feats["ask_size"]).astype(float)
        roll_min = d.rolling(window, min_periods=2).min()
        roll_med = d.rolling(window, min_periods=2).median()
        r = ((d - roll_min) / (roll_med - roll_min + 1e-9)).clip(0.0, 1.0)
        alpha = 1.0 - np.exp(-np.log(2.0) / max(half_life, 1e-6))
        return r.ewm(alpha=alpha, adjust=False).mean().fillna(0.0)

    # -------------------------------------------------------- effective gap
    def effective_gap(self, gap: pd.Series, resilience: pd.Series) -> pd.Series:
        """A vacuum that refills fast is not a vacuum — discount it."""
        return (gap * (1.0 - self.replenish_discount * resilience)).clip(-1, 1)
