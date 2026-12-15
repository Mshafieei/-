"""Action-conditioned utility engine (MRC s.8 / 10 / 24 / 36.1 — the core idea).

For each action a in {LONG_MARKET, SHORT_MARKET} (WAIT carries utility 0 by
construction — the no-trade baseline *is* the alternative, so opportunity
cost is never double-counted; MRC s.24):

    E_move(a)   = cal_ratio * score_scale_bps * score_in_favour_of_a   [bps]
                  (markout-calibrated; score_in_favour = max(±score, 0))
    adverse(a)  = cal_ratio * score_scale_bps * score_against_a        [bps]
                  (holding through an opposing signal costs this much)
    costs(a)    = 2 * taker_fee + 2 * slippage                        [bps]
    unc(a)      = z_confidence * E_move * cv_cal                       [SE-scaled]
    tail(a)     = lambda_tail * tail_bps                               [adverse q05]
    U(a)        = p_fill * (E_move - costs) - adverse - unc - tail
    LCB(a)      = U(a) - unc                                           [lower bound]

The engine enters nothing on its own: it exposes u_long / lcb_long /
u_short / lcb_short per bar and the strategy requires

    LCB(a) >= min_utility_margin_bps  (> 0)

i.e. a *positive conservative lower bound after costs, uncertainty and tail
penalties* — the MRC requirement, with NO_TRADE always available.  Utilities
are smooth (never +-inf): a small score against the position produces a
small negative drift, a strong opposing score produces a large one — which
is exactly the *utility-invalidation* signal the strategy exits on.

Fill probability: market orders are only ever sized up to the risk layer's
participation cap (<= 25% of visible touch depth), within which p_fill = 1
is the documented, honest assumption; the p_fill slot stays in the formula
so a maker path can be added without touching callers.

The state machine's utility multiplier (fragile-book haircut, low
stay-confidence haircut, UNKNOWN = 0) is applied here — states never vote on
direction (MRC s.31: layers are not voting systems).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class UtilityEngine:
    score_scale_bps: float = 22.0
    taker_fee_bps: float = 4.5
    maker_fee_bps: float = 2.0        # v1.3.0: entry leg fee in maker mode
    entry_mode: str = "taker"         # v1.3.0: "taker" | "maker"
    slippage_bps: float = 1.0
    z_confidence: float = 1.645
    lambda_tail: float = 0.25
    p_fill: float = 1.0

    def transform(self, d: pd.DataFrame) -> pd.DataFrame:
        out = pd.DataFrame(index=d.index)
        score = d["raw_score"]
        cal = d["cal_ratio"].fillna(1.0) if "cal_ratio" in d else pd.Series(1.0, index=d.index)
        cv = d["cv_cal"].fillna(0.25) if "cv_cal" in d else pd.Series(0.25, index=d.index)
        tail = d["tail_bps"].fillna(0.0) if "tail_bps" in d else pd.Series(0.0, index=d.index)
        state_mult = d["state_utility_mult"].fillna(1.0) if "state_utility_mult" in d \
            else pd.Series(1.0, index=d.index)

        # v1.3.0: mode-aware honest round-trip cost — the entry leg pays the
        # maker fee when entries are passive, the exit leg is always taker
        # (stops protect), slippage on both legs.
        entry_fee = self.maker_fee_bps if self.entry_mode == "maker" \
            else self.taker_fee_bps
        costs = entry_fee + self.taker_fee_bps + 2.0 * self.slippage_bps
        scale = cal * self.score_scale_bps
        # score pointing for / against each action
        s_long = score.clip(lower=0.0)          # >0 supports LONG
        s_short = (-score).clip(lower=0.0)      # <0 supports SHORT
        e_long = scale * s_long
        e_short = scale * s_short

        unc_long = self.z_confidence * e_long * cv
        unc_short = self.z_confidence * e_short * cv
        tail_pen = self.lambda_tail * tail

        u_long = (self.p_fill * (e_long - costs) - e_short - unc_long - tail_pen)
        u_short = (self.p_fill * (e_short - costs) - e_long - unc_short - tail_pen)
        lcb_long = u_long - unc_long
        lcb_short = u_short - unc_short

        out["e_move_bps"] = scale * score.abs()
        out["e_favor_long"] = e_long
        out["e_favor_short"] = e_short
        out["costs_bps"] = costs
        out["uncertainty_bps"] = (unc_long + unc_short) / 2.0
        out["tail_penalty_bps"] = tail_pen
        out["u_long"] = (u_long * state_mult).fillna(-costs)
        out["u_short"] = (u_short * state_mult).fillna(-costs)
        out["lcb_long"] = (lcb_long * state_mult).fillna(-costs)
        out["lcb_short"] = (lcb_short * state_mult).fillna(-costs)
        # continuation (holding) utility: entry costs are sunk for an open
        # position, so the invalidation exit judges the *remaining* value of
        # holding — without re-charging entry costs (MRC 28.2).
        hold_long = self.p_fill * e_long - e_short - unc_long - tail_pen
        hold_short = self.p_fill * e_short - e_long - unc_short - tail_pen
        out["hold_long"] = (hold_long * state_mult).fillna(0.0)
        out["hold_short"] = (hold_short * state_mult).fillna(0.0)
        return out
