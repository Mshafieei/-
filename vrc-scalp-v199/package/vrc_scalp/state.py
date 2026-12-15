"""Market-state machine (MRC s.7 made concrete, deterministic, auditable).

Ten states, each with a *written* interpretation — no learned labels:

    BUYER_CONTROL     heavy buy aggression transmitting into price (ride)
    SELLER_CONTROL    heavy sell aggression transmitting into price (ride)
    BUYER_ABSORPTION  buy aggression failing to move price (fade buyers)
    SELLER_ABSORPTION sell aggression failing to move price (fade sellers)
    BUYER_EXHAUSTION  stretched up, aggression drying up, move stalling
    SELLER_EXHAUSTION stretched down, aggression drying up, move stalling
    FRAGILE_LIQUIDITY depth collapsed vs its own baseline / book not refilling
    RECOVERY          book rebuilding after fragility
    BALANCED          nothing one-sided enough to say
    UNKNOWN           data invalid — the only state that hard-blocks trading

Two MRC-mandated properties:
  * dwell hysteresis (s.32.1): a candidate state must persist
    `min_dwell_bars` bars before it is adopted — no flip-flopping;
  * an empirical transition matrix P(next | current) from the trailing
    `transition_window` bars (Laplace-smoothed) — used for a stay-confidence
    haircut, never as a direction vote (s.31: layers are not voting systems).

The state never adds direction to the score.  It can only:
  * haircut the action utility (FRAGILE_LIQUIDITY / UNKNOWN / low stay-prob),
  * explain decisions on the dashboard.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np
import pandas as pd


class MarketState(str, Enum):
    BUYER_CONTROL = "BUYER_CONTROL"
    SELLER_CONTROL = "SELLER_CONTROL"
    BUYER_ABSORPTION = "BUYER_ABSORPTION"
    SELLER_ABSORPTION = "SELLER_ABSORPTION"
    BUYER_EXHAUSTION = "BUYER_EXHAUSTION"
    SELLER_EXHAUSTION = "SELLER_EXHAUSTION"
    FRAGILE_LIQUIDITY = "FRAGILE_LIQUIDITY"
    RECOVERY = "RECOVERY"
    BALANCED = "BALANCED"
    UNKNOWN = "UNKNOWN"


STATES = [s.value for s in MarketState]


@dataclass
class StateMachineConfig:
    flow_threshold: float = 0.35
    flow_low: float = 0.15
    beta_threshold: float = 0.80
    absorb_threshold: float = 0.30
    stretch_bps: float = 5.0
    fragile_depth_frac: float = 0.45
    min_dwell_bars: int = 5
    transition_window: int = 600
    stay_confidence_min: float = 0.40
    apply_utility_mult: bool = True      # ablation switch (use_state)


@dataclass
class _Machine:
    state: str = "BALANCED"
    pending: str = "BALANCED"
    pending_count: int = 0
    fragile_ever: bool = False


class MarketStateMachine:
    def __init__(self, cfg: StateMachineConfig | None = None):
        self.cfg = cfg or StateMachineConfig()

    # ------------------------------------------------------------------ rules
    def _candidate(self, row: pd.Series, prev: str) -> str:
        c = self.cfg
        if not bool(row.get("data_valid", False)):
            return "UNKNOWN"

        f = float(row.get("flow_norm", 0.0) or 0.0)
        beta = float(row.get("beta_eff", 0.0) or 0.0)
        absorb = float(row.get("absorption", 0.0) or 0.0)
        stretch = float(row.get("stretch_bps", 0.0) or 0.0)
        er = float(row.get("efficiency", 0.0) or 0.0)
        depth = float(row.get("depth_usd", 0.0) or 0.0)
        depth_med = float(row.get("depth_median", np.nan) or 0.0)

        # fragility is checked on the *book*, not on flow
        fragile = (np.isfinite(depth_med) and depth_med > 0
                   and depth < c.fragile_depth_frac * depth_med)

        if prev == "FRAGILE_LIQUIDITY" and not fragile:
            return "RECOVERY"
        if fragile:
            return "FRAGILE_LIQUIDITY"

        if f >= c.flow_threshold and beta >= c.beta_threshold and er > 0.30:
            return "BUYER_CONTROL"
        if f <= -c.flow_threshold and beta >= c.beta_threshold and er > 0.30:
            return "SELLER_CONTROL"
        if f >= c.flow_threshold and beta < c.beta_threshold * 0.5 \
                and absorb <= -c.absorb_threshold:
            return "BUYER_ABSORPTION"
        if f <= -c.flow_threshold and beta < c.beta_threshold * 0.5 \
                and absorb >= c.absorb_threshold:
            return "SELLER_ABSORPTION"
        if abs(f) < c.flow_low and abs(stretch) >= c.stretch_bps and er < 0.30:
            return "BUYER_EXHAUSTION" if stretch > 0 else "SELLER_EXHAUSTION"
        return "BALANCED"

    # ------------------------------------------------------------- transform
    def transform(self, feats: pd.DataFrame) -> pd.DataFrame:
        c = self.cfg
        n = len(feats)
        depth_med = feats["depth_usd"].rolling(
            max(int(c.transition_window), 60), min_periods=30).median() \
            if "depth_usd" in feats else pd.Series(np.nan, index=feats.index)
        work = feats.copy()
        work["depth_median"] = depth_med

        labels: list[str] = []
        machine = _Machine()
        for i in range(n):
            cand = self._candidate(work.iloc[i], machine.state)
            if cand == machine.state:
                machine.pending, machine.pending_count = machine.state, 0
            elif cand == machine.pending:
                machine.pending_count += 1
                if machine.pending_count >= c.min_dwell_bars:
                    machine.state = cand
                    machine.pending, machine.pending_count = cand, 0
            else:
                machine.pending, machine.pending_count = cand, 1
            labels.append(machine.state)
        # UNKNOWN overrides dwell: invalid data blocks *now*, not in 5 bars
        labels = [u if (not bool(work["data_valid"].iloc[i])) else s
                  for i, (s, u) in enumerate(zip(labels, ["UNKNOWN"] * n))]

        out = pd.DataFrame(index=feats.index)
        out["state"] = labels
        out["state_idx"] = pd.Categorical(out["state"], categories=STATES).codes

        # empirical transition matrix from trailing history (causal):
        # P(next|cur) estimated from transitions observed so far, Laplace +1.
        idx = out["state_idx"].to_numpy()
        K = len(STATES)
        counts = np.zeros((K, K), dtype=float)
        stay_prob = np.full(n, np.nan)
        for i in range(n):
            if i > 0 and idx[i - 1] >= 0 and idx[i] >= 0:
                counts[idx[i - 1], idx[i]] += 1.0
            row_sum = counts[idx[i]].sum() if idx[i] >= 0 else 0.0
            if idx[i] >= 0:
                stay_prob[i] = (counts[idx[i], idx[i]] + 1.0) / (row_sum + K)
        out["state_stay_prob"] = stay_prob
        out["state_utility_mult"] = np.ones(n)
        if not self.cfg.apply_utility_mult:
            return out    # ablation: state stays on the dashboard, never bites
        # utility haircuts (never direction votes):
        #   FRAGILE book -25% ; low stay-confidence -15% ; UNKNOWN = 0
        mult = np.ones(n)
        lab = out["state"].to_numpy()
        mult[lab == "FRAGILE_LIQUIDITY"] = 0.75
        mult[lab == "UNKNOWN"] = 0.0
        low_stay = (out["state_stay_prob"].fillna(0.5).to_numpy()
                    < self.cfg.stay_confidence_min)
        mult[low_stay] *= 0.85
        out["state_utility_mult"] = mult
        return out
