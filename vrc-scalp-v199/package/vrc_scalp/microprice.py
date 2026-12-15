"""Microprice / queue-imbalance model (unchanged core from Vacuum Edge).

Why microprice instead of mid?
    mid = (bid+ask)/2 ignores *how much* is resting on each side.
    A bid-heavy book (large bid_size, small ask_size) means the next trade is
    more likely to lift the ask; the fair price is therefore above mid.
    microprice = (bid*ask_size + ask*bid_size) / (bid_size + ask_size)
This is the single most robust short-horizon predictor in L1 crypto books, and
it is *not* a lagging indicator — it uses only the current book.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class MicropriceModel:
    half_life: float = 2.0

    def transform(self, quotes: pd.DataFrame, bar_seconds: float = 1.0) -> pd.DataFrame:
        q = quotes.copy()
        bs = q["bid_size"].clip(lower=1e-9)
        as_ = q["ask_size"].clip(lower=1e-9)
        q["mid"] = (q["bid"] + q["ask"]) / 2.0
        q["spread"] = q["ask"] - q["bid"]
        q["microprice"] = (q["bid"] * as_ + q["ask"] * bs) / (bs + as_)
        # imbalance in [-1, 1]; positive = bid-heavy = upward pressure
        q["imbalance"] = (bs - as_) / (bs + as_)
        # microprice drift in bps, EWMA-smoothed to kill quote flicker
        q["micro_drift_bps"] = (q["microprice"] / q["mid"] - 1.0) * 1e4
        alpha = 1.0 - np.exp(-np.log(2.0) / max(self.half_life, 1e-6))
        q["micro_drift_smooth"] = q["micro_drift_bps"].ewm(alpha=alpha, adjust=False).mean()
        # v1.3.0 (W1 fix): SCALE-FREE queue-pressure signal.  micro_drift is
        # denominated in bps, so its magnitude is set by the venue's spread:
        # on a real tight book (BTCUSDT ~0.02 bps spread) micro_drift is
        # ~0.004 bps and tanh(drift/1.5) zeroed the engine's single best real
        # predictor (imbalance IC +0.10..+0.21 on recorded Binance data).
        # The raw size imbalance in [-1, 1] carries the same information with
        # no venue-dependent scale, so the edge term uses this column now.
        q["imbalance_smooth"] = q["imbalance"].ewm(alpha=alpha, adjust=False).mean()
        # crossed / locked book detection (validity, MRC s.14): a crossed book
        # (bid >= ask) is invalid data, never a free lunch.
        q["crossed"] = (q["bid"] >= q["ask"]).astype(int)
        q["_qts"] = q["ts"]

        # resample to the feature bar, last value per bar (no look-ahead)
        g = q.set_index("ts").resample(f"{bar_seconds}s", closed="right", label="right")
        out = pd.DataFrame({
            "mid": g["mid"].last(),
            "microprice": g["microprice"].last(),
            "spread": g["spread"].mean(),
            "imbalance": g["imbalance"].mean(),
            "imbalance_smooth": g["imbalance_smooth"].last(),
            "micro_drift_smooth": g["micro_drift_smooth"].last(),
            "bid_size": g["bid_size"].last(),
            "ask_size": g["ask_size"].last(),
            "high": g["mid"].max(),
            "low": g["mid"].min(),
            "n_quotes": g["_qts"].count(),
            "n_crossed": g["crossed"].sum(),
        }).dropna(subset=["mid"])

        # ---- reindex to a CONTINUOUS bar grid ------------------------------
        # A missing quote must become an *invalid bar*, not a silently missing
        # row: mid/spread/sizes are forward-filled for MARKING only, and the
        # validity gate (n_quotes == 0 -> no_quotes, rising quote_age_ms ->
        # stale_quote) refuses to trade on them.  Without this, a quote gap
        # would just shorten the frame and hide the outage.
        full_idx = pd.date_range(out.index[0], out.index[-1],
                                 freq=f"{bar_seconds}s")
        out = out.reindex(full_idx)
        for col in ("mid", "microprice", "spread", "micro_drift_smooth",
                    "imbalance_smooth", "bid_size", "ask_size", "high", "low"):
            out[col] = out[col].ffill()
        out["imbalance"] = out["imbalance"].ffill()
        out["n_quotes"] = out["n_quotes"].fillna(0).astype(int)
        out["n_crossed"] = out["n_crossed"].fillna(0).astype(int)
        out["spread_bps"] = out["spread"] / out["mid"] * 1e4
        # bars since the last real quote, in ms (0 on bars that have one)
        have = (out["n_quotes"] > 0).astype(int)
        grp = have.cumsum()
        age_bars = out.groupby(grp).cumcount()
        out["quote_age_ms"] = age_bars * float(bar_seconds) * 1000.0
        return out
