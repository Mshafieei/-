"""Edge engine v2 — the transparent pressure score, now response-conditioned.

Terms (each normalised to ~[-1, 1] before weighting):

    c_imbalance    microprice drift vs mid (queue pressure)          [always]
    c_flow         signed aggression x response-transmission beta    [always]
    c_absorption   windowed aggression that failed to move price     [always]
    c_gap          resilience-conditioned vacuum gap (L2)           [always]
    c_pri          pressure/resistance index tilt                    [always]
    c_reversion    stretch vs anchor                                 [chop only]
    c_momentum     short-horizon continuation                        [trend only]

The two MRC-driven upgrades that make this *not* a naive indicator sum:

  A) Flow and absorption are now complementary through the *measured*
     response-transfer beta: flow speaks loudly only when pressure currently
     buys price movement (beta_eff ~ 1+); when beta_eff ~ 0 the same flow is
     routed to the absorption term (fade the aggressor).  They cannot
     double-count: the absorption damper shrinks exactly as the realized move
     grows toward the beta-implied expectation.

  B) The vacuum gap is conditioned on *resilience*: a thin book that refills
     fast is a false vacuum (MRC Pattern D) and is discounted.

  C) Regime gating is kept: reversion and momentum stay mutually exclusive.

The output is an EdgeSnapshot with a signed score, rolling z, confidence and
a `tradeable` flag that still refuses to fire on warm-up, stale/crossed
data, dry tape, wide spread, thin depth, toxic one-sidedness or a cost gate
based on the *calibrated* expected move.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import EdgeConfig


@dataclass
class EdgeSnapshot:
    ts: pd.Timestamp
    score: float
    z: float
    confidence: float
    direction: int          # +1 long, -1 short, 0 flat
    tradeable: bool
    reason: str
    components: dict
    state: str = "UNKNOWN"
    data_valid: bool = False


class EdgeEngine:
    def __init__(self, cfg: EdgeConfig):
        self.cfg = cfg

    # ------------------------------------------------------------------ terms
    def score_series(self, d: pd.DataFrame) -> pd.Series:
        """Compute term components + `raw_score` into d, return the score."""
        c = self.cfg
        beta_eff = d["beta_eff"].fillna(0.0) if "beta_eff" in d else pd.Series(0.0, index=d.index)
        gap_eff = d["gap_eff"].fillna(0.0) if "gap_eff" in d else pd.Series(0.0, index=d.index)
        pri = d["pri_term"].fillna(0.0) if "pri_term" in d else pd.Series(0.0, index=d.index)
        trend_score = d["trend_score"].fillna(0.0) if "trend_score" in d else pd.Series(0.0, index=d.index)

        imb = d["imbalance_smooth"].fillna(0.0) if "imbalance_smooth" in d \
            else d["imbalance"].fillna(0.0)
        # v1.3.0 (W1): the old tanh(micro_drift_smooth / 1.5) normalisation was
        # a synthetic-harness scale: on a real tight book (BTCUSDT spread
        # ~0.02 bps) micro_drift is ~0.004 bps, tanh ~0.003, and the engine's
        # single best real predictor contributed nothing.  The scale-free
        # smoothed size imbalance in [-1, 1] carries the same queue-pressure
        # information with no venue-dependent magnitude.
        # response-conditioned flow: aggression only counts when it transmits
        flow_eff = (d["flow_norm"].fillna(0.0) * beta_eff).clip(-1, 1)
        absorb = d["absorption"].fillna(0.0).clip(-1, 1)
        gap = gap_eff.clip(-1, 1)
        stretch = np.tanh(d["stretch_bps"].fillna(0.0) / 4.0)   # + = above anchor
        mom = np.tanh(d["momentum_bps"].fillna(0.0) / 5.0)

        rev_term = -stretch * (1.0 - trend_score)     # fade stretch in chop
        # v1.3.0 (W3): momentum is no longer scaled by trend_score.  The 300s
        # Kaufman-ER gate is too slow for 1s bars on real venues (p90
        # trend_score = 0.31 on recorded BTCUSDT), which muted a term whose IC
        # is positive at every horizon (+0.03..+0.06).  Regime discipline now
        # rests on the w_momentum weight and the state-machine haircuts.
        mom_term = mom                            # ride continuation

        d["c_imbalance"] = c.w_imbalance * imb
        d["c_flow"] = c.w_flow * flow_eff
        d["c_absorption"] = c.w_absorption * absorb
        d["c_gap"] = c.w_liquidity_gap * gap
        d["c_pri"] = c.w_pri * pri.clip(-1, 1) if c.use_pri else 0.0 * pri
        d["c_reversion"] = c.w_mean_reversion * rev_term
        d["c_momentum"] = c.w_momentum * mom_term

        return (d["c_imbalance"] + d["c_flow"] + d["c_absorption"]
                + d["c_gap"] + d["c_pri"] + d["c_reversion"] + d["c_momentum"])

    # ------------------------------------------------------------------ stats
    def add_score_stats(self, d: pd.DataFrame) -> pd.DataFrame:
        """Rolling z-score + term-agreement confidence (causal, shared by
        every signal source — including the research baselines, which may not
        define term columns at all)."""
        n = max(int(300 / max(float(d["bar_seconds"].iloc[0])
                              if "bar_seconds" in d else 1.0, 1e-9)), 30)
        mu = d["raw_score"].rolling(n, min_periods=30).mean()
        sd = d["raw_score"].rolling(n, min_periods=30).std()
        d["score_z"] = ((d["raw_score"] - mu) / (sd + 1e-9)).clip(-6, 6)

        term_cols = [c for c in ("c_imbalance", "c_flow", "c_absorption",
                                 "c_gap", "c_pri") if c in d.columns]
        vpin = d["vpin"].fillna(0.0) if "vpin" in d else pd.Series(0.0, index=d.index)
        if term_cols:
            terms = d[term_cols]
            agree = (np.sign(terms).sum(axis=1).abs() / 4.0)
        else:
            # baseline sources without term columns: neutral agreement
            agree = pd.Series(0.75, index=d.index)
        d["confidence"] = (agree * (1.0 - 0.5 * vpin)).clip(0, 1)
        return d

    # ----------------------------------------------------------------- legacy
    def score_frame(self, feats: pd.DataFrame, regime: pd.DataFrame) -> pd.DataFrame:
        missing = [col for col in regime.columns if col not in feats.columns]
        d = feats.join(regime[missing], how="left") if missing else feats.copy()
        d["raw_score"] = self.score_series(d)
        return self.add_score_stats(d)

    # --------------------------------------------------------------- snapshot
    def snapshot(self, d: pd.DataFrame, i: int, age_ms: float = 0.0) -> EdgeSnapshot:
        c = self.cfg
        row = d.iloc[i]
        score = float(row["raw_score"])
        z = float(row["score_z"]) if np.isfinite(row["score_z"]) else 0.0
        direction = int(np.sign(score)) if abs(score) >= c.min_edge else 0
        reasons: list[str] = []

        if not np.isfinite(score) or not np.isfinite(z):
            reasons.append("warmup")
        if not bool(row.get("data_valid", False)):
            reasons.append("invalid_data:" + str(row.get("invalid_reason", "") or "unknown"))
        if age_ms > c.stale_quote_ms:
            reasons.append("stale")
        if row["spread_bps"] > c.max_spread_bps:
            reasons.append("wide_spread")
        if row["depth_usd"] < c.min_depth_usd:
            reasons.append("thin_depth")
        if abs(row["imbalance"]) > c.max_book_pressure and row["vpin"] > 0.9:
            reasons.append("toxic_one_sided")
        if abs(score) < c.min_edge:
            reasons.append("edge_below_min")
        if abs(z) < c.min_edge_z:
            reasons.append("z_below_min")
        # cost gate on the calibrated expected move (this one bites honestly
        # now: the expected move is markout-calibrated, not TP-by-construction)
        e_move = float(row["e_move_bps"]) if "e_move_bps" in row else float("nan")
        # v1.3.0: mode-aware round-trip cost (maker entry / taker stop) and
        # the cost_gate_mult diagnostic knob; 1.0 = honest viability.
        # v1.4.0 (doctor F-01, blended cost gate): in maker-TP mode the
        # honest expected round trip is BLENDED over the exit outcomes —
        # maker fee with probability p_win (the resting TP fills; the
        # race probability from barrier.py is already computed per bar —
        # reuse it), taker + stop slippage otherwise.  NaN p_win fails
        # CLOSED to the full taker round trip (the stricter gate).
        if c.exit_tp_mode == "maker":
            p_win = float(row["p_win"]) if "p_win" in row else float("nan")
            base_cost = (c.expected_round_trip_bps(p_win)
                         if np.isfinite(p_win)
                         else c.round_trip_cost_bps())
        else:
            base_cost = c.round_trip_cost_bps()
        cost = base_cost * c.cost_gate_mult
        if not np.isfinite(e_move):
            reasons.append("no_calibration")
        elif e_move < cost:
            reasons.append("edge_below_cost")

        tradeable = len(reasons) == 0 and direction != 0
        return EdgeSnapshot(
            ts=row.name, score=score, z=z,
            confidence=float(row.get("confidence", 0.0)),
            direction=direction if tradeable else 0,
            tradeable=tradeable,
            reason="ok" if tradeable else ",".join(reasons) or "no_direction",
            components={k: float(row[k]) for k in
                        ("c_imbalance", "c_flow", "c_absorption", "c_gap",
                         "c_pri", "c_reversion", "c_momentum") if k in row},
            state=str(row.get("state", "UNKNOWN")),
            data_valid=bool(row.get("data_valid", False)),
        )
