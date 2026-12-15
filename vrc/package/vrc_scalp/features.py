"""Feature engine: turn raw events into a causal, bar-aligned feature frame.

Design rules (the anti-bug rules, now with MRC s.14 teeth):
  1. Every feature at time t uses only data with timestamp <= t.
  2. Aggregation is done on a fixed clock so features are aligned.
  3. No feature may silently produce a valid-looking number from invalid data:
     the frame carries observable integrity columns (n_quotes, n_trades,
     n_crossed, quote_age_ms) and `validity.validity_frame` turns them into a
     data_valid gate that blocks trading (dry tape -> NO_TRADE).
  4. Units are explicit: prices in quote units, everything else in bps or
     [-1, 1].

Upgrades over Vacuum Edge:
  * true volume-weighted anchor (the old one was count-weighted bar-last
    price — misnamed "VWAP", and noisy),
  * windowed absorption uses the *response* model's transmission estimate
    (MRC Pattern B) instead of a single-bar damping,
  * buys/sells per bar are kept so the PRI model can split pressure by side.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import EdgeConfig
from .liquidity import LiquidityMap
from .microprice import MicropriceModel
from .response import ResponseModel


@dataclass
class FeatureFrame:
    df: pd.DataFrame
    bar_seconds: float

    def __getitem__(self, key):
        return self.df[key]


class FeatureEngine:
    def __init__(self, cfg: EdgeConfig, tick: float = 0.01):
        self.cfg = cfg
        self.tick = tick
        self.micro = MicropriceModel(cfg.microprice_half_life)
        self.liquidity = LiquidityMap(
            levels=cfg.l2_levels, tick=tick or cfg.l2_tick,
            replenish_window=cfg.replenish_window,
            replenish_discount=cfg.replenish_discount)
        self.response = ResponseModel(
            window=cfg.response_window, horizon=cfg.response_horizon,
            beta_ref_bps=cfg.beta_ref_bps, beta_eff_max=cfg.beta_eff_max)

    def build(self, quotes: pd.DataFrame, trades: pd.DataFrame,
              l2: pd.DataFrame | None = None) -> FeatureFrame:
        b = self.cfg.bar_seconds
        c = self.cfg
        mp = self.micro.transform(quotes, b)

        # ---- signed taker flow, VPIN-ish toxicity, per-side pressure -------
        tr = trades.copy()
        tr["notional"] = tr["price"] * tr["size"]
        tr["signed"] = tr["notional"] * np.sign(tr["side"])
        tr = tr.set_index("ts")
        agg = pd.DataFrame({
            "buy_vol": tr.loc[tr["side"] > 0, "notional"].resample(
                f"{b}s", closed="right", label="right").sum(),
            "sell_vol": tr.loc[tr["side"] < 0, "notional"].resample(
                f"{b}s", closed="right", label="right").sum(),
            "n_trades": tr["side"].resample(
                f"{b}s", closed="right", label="right").count(),
            "trade_px": tr["price"].resample(
                f"{b}s", closed="right", label="right").last(),
            "signed": tr["signed"].resample(
                f"{b}s", closed="right", label="right").sum(),
        }).fillna(0.0)

        w = max(int(c.trade_window / b), 1)
        agg["flow"] = agg["signed"].rolling(w, min_periods=1).sum()
        agg["gross"] = (agg["buy_vol"] + agg["sell_vol"]).rolling(w, min_periods=1).sum()
        agg["flow_norm"] = (agg["flow"] / (agg["gross"] + 1e-9)).clip(-1, 1)
        agg["vpin"] = ((agg["buy_vol"] - agg["sell_vol"]).abs()
                       .rolling(w, min_periods=1).sum() / (agg["gross"] + 1e-9)).clip(0, 1)

        df = mp.join(agg, how="left")
        for col in ("buy_vol", "sell_vol", "n_trades", "trade_count",
                    "signed", "flow", "gross"):
            if col in df:
                df[col] = df[col].fillna(0.0)
        df["flow_norm"] = df["flow_norm"].fillna(0.0)
        df["vpin"] = df["vpin"].fillna(0.0)

        # ---- price action ---------------------------------------------------
        df["ret_bps"] = df["mid"].pct_change().fillna(0.0) * 1e4
        # TRUE volume-weighted anchor: sum(price*notional)/sum(notional) over
        # the trade window, using per-bar traded notional as the weight.
        px = df["trade_px"].fillna(df["mid"])
        notional_bar = (df["buy_vol"] + df["sell_vol"]).fillna(0.0)
        wnum = (px * notional_bar).rolling(w, min_periods=1).sum()
        wden = notional_bar.rolling(w, min_periods=1).sum()
        anchor = (wnum / (wden + 1e-9))
        # fall back to mid until the tape has anything to say
        df["anchor"] = anchor.where(wden > 1e-9, np.nan).ffill().fillna(df["mid"])
        df["stretch_bps"] = (df["mid"] / df["anchor"] - 1.0) * 1e4
        m = max(int(5.0 / b), 1)
        df["momentum_bps"] = (df["mid"] / df["mid"].shift(m) - 1.0) * 1e4

        # ---- response transfer beta (MRC s.5) — needs flow_norm + mid -----
        resp = self.response.transform(df, b)
        df = df.join(resp, how="left")
        if not c.use_response:      # ablation: neutral transmission
            df["beta_eff"] = 1.0
            df["beta_bps"] = c.beta_ref_bps
            df["beta_se"] = 0.0
            df["beta_accel"] = 0.0

        # ---- windowed absorption (MRC Pattern B) -----------------------------
        # F  = windowed signed aggression; M = net move over the same window.
        # expected move under current transmission: |beta| * |F| * w / H
        # damp = 1 - |M| / (expected + noise floor), clipped to [0, 1]:
        # full absorption when aggression bought ~no move, zero when it moved.
        F = df["flow_norm"]
        M = (df["mid"] / df["mid"].shift(w) - 1.0) * 1e4
        H_bars = max(int(round(c.response_horizon / b)), 1)
        beta_for_absorb = df["beta_bps"].abs() if c.use_response \
            else pd.Series(c.beta_ref_bps, index=df.index)
        expected_move = (beta_for_absorb * F.abs() * (w / H_bars)
                         + c.absorb_min_expected_bps)
        damp = (1.0 - M.abs() / expected_move).clip(0.0, 1.0)
        df["absorption"] = (-F * damp).clip(-1, 1)
        df["absorption"] = df["absorption"].fillna(0.0)

        # ---- liquidity gap + resilience (L2-aware, L1 fallback) -----------
        if l2 is not None and not l2.empty:
            lq = self.liquidity.from_l2(l2, b)
            if not lq.empty:
                df = df.join(lq[["bid_wall", "ask_wall", "liquidity_gap"]],
                             how="left")
        if "liquidity_gap" not in df:
            df["liquidity_gap"] = 0.0
        df["liquidity_gap"] = df["liquidity_gap"].fillna(0.0).clip(-1, 1)
        rw = max(int(c.replenish_window / b), 2)
        res = self.liquidity.resilience_from_touch(
            df.fillna({"bid_size": np.nan, "ask_size": np.nan}),
            window=rw, half_life=self.liquidity.resilience_half_life)
        df["resilience"] = res
        if c.use_resilience:
            df["gap_eff"] = self.liquidity.effective_gap(df["liquidity_gap"], res)
        else:
            df["gap_eff"] = df["liquidity_gap"]  # ablation: raw snapshot gap

        # ---- depth / spread sanity -----------------------------------------
        df["depth_usd"] = (df["bid_size"] + df["ask_size"]) * df["mid"]
        vw2 = max(int(c.vol_window / b), 10)
        df["rv_bps"] = df["ret_bps"].rolling(vw2, min_periods=10).std()

        df = df.dropna(subset=["mid", "spread_bps", "rv_bps"]).copy()
        df["bar_seconds"] = b
        return FeatureFrame(df=df, bar_seconds=b)
