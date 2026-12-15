"""Markout calibration loop (MRC s.13, made causal and vectorised).

Every decision bar records a (prediction, outcome) pair:

    pred_s = score_scale_bps * |score_s|                  (expected move, bps)
    real_s = sign(score_s) * (mid_{s+H} / mid_s - 1) * 1e4 (realised markout)

The outcome only becomes *available* H bars later, so the calibrator at bar
u may only use samples with s <= u - H.  From the trailing window it computes
the least-squares scale factor through the origin

    cal_ratio = sum(pred * real) / sum(pred^2)     clipped to [cal_min, cal_max]

which is stable where a plain real/pred ratio is not (tiny markouts).
`cal_se` is the standard error of the calibration mean; `cv_cal` its
coefficient of variation (drives the uncertainty penalty in the utility
engine).  `tail_q05` is the 5th percentile of recent candidate markouts (only
real candidates count) — the honest tail-risk number.

With too few samples the calibrator returns the neutral prior (1.0) — it
never invents confidence (MRC: "If the model is poorly calibrated ... return
NO_TRADE", which the utility layer enforces via the widened LCB).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class CalibrationModel:
    horizon_bars: int = 30
    window: int = 300
    min_samples: int = 30
    cal_min: float = 0.25
    cal_max: float = 2.00
    tail_min_score: float = 0.54          # min |score| for tail samples
    tail_window: int = 200
    use_calibration: bool = True
    stop_loss_bps: float | pd.Series = 11.0   # capture bracket: the markout is
    take_profit_bps: float | pd.Series = 20.0  # clipped to what the strategy can
                                              # actually capture (TP caps, stop
                                              # truncates) — calibrating against
                                              # raw 30 s moves would inflate E_move
                                              # for a bracket-exited scalper.
                                              # v1.2.0: these may be per-bar
                                              # Series (the adaptive bracket
                                              # columns) — pandas clip accepts
                                              # Series bounds and aligns them.
    # v1.4.0 (doctor F-07, restart warmup): realized (pred, real) markout pairs
    # recorded BEFORE the current buffer started (exported via
    # LiveSignalEngine.export_state, re-imported via import_state).  They are
    # prepended to the rolling windows as already-available samples, so a
    # restarted engine does not re-warm the calibrator from the neutral prior.
    # Strictly additive: None (default) is bit-identical to v1.3.0.
    warm_history: list | None = None

    def transform(self, d: pd.DataFrame) -> pd.DataFrame:
        H = int(self.horizon_bars)
        out = pd.DataFrame(index=d.index)
        if not self.use_calibration:
            # ablation: pure prior, no adaptation, no tail penalty
            out["cal_ratio"] = 1.0
            out["cal_n"] = 0
            out["cv_cal"] = 0.0
            out["cal_se_ratio"] = 0.0
            out["tail_q05"] = np.nan
            out["tail_bps"] = 0.0
            return out

        mid = d["mid"].astype(float)
        score = d["raw_score"]
        pred = (self.cal_prior(d) * score.abs())
        raw_markout = np.sign(score) * (mid / mid.shift(H) - 1.0) * 1e4
        # capture-truncated markout: what a bracket-exited scalper keeps
        real = raw_markout.clip(-self.stop_loss_bps, self.take_profit_bps)

        # availability: sample from s is usable only at u = s + H
        pred_avail = pred.shift(H)
        real_avail = real.shift(H)
        valid = d["data_valid"] if "data_valid" in d else pd.Series(True, index=d.index)
        valid_avail = (valid.astype(float).shift(H) == 1.0).reindex(d.index)

        p = pred_avail.where(valid_avail)
        r = real_avail.where(valid_avail)

        # v1.4.0 (F-07): prepend the imported markout ring as leading rows —
        # they are realized, already-validated samples from before the
        # current buffer started, so they count as available from bar 0 and
        # roll out of the window as fresh samples accumulate (never
        # double-counted: the current buffer cannot reproduce bars it no
        # longer holds).
        n_warm = 0
        if self.warm_history:
            wp = np.asarray([float(a) for a, _ in self.warm_history], dtype=float)
            wr = np.asarray([float(b) for _, b in self.warm_history], dtype=float)
            okw = np.isfinite(wp) & np.isfinite(wr)
            wp, wr = wp[okw], wr[okw]
            n_warm = len(wp)
            if n_warm:
                p = pd.concat([pd.Series(wp), p], ignore_index=True)
                r = pd.concat([pd.Series(wr), r], ignore_index=True)

        num = (p * r).rolling(self.window, min_periods=1).sum()
        den = (p * p).rolling(self.window, min_periods=1).sum()
        n = p.rolling(self.window, min_periods=1).count()

        ratio = num / (den + 1e-12)
        ratio = ratio.where(n >= self.min_samples, 1.0)
        cal_ratio = ratio.clip(self.cal_min, self.cal_max).fillna(1.0)

        # SE of the LS scale estimate -> SE of an E_move of size pred
        resid = (r - ratio * p)
        resid_std = resid.rolling(self.window, min_periods=10).std()
        cal_se_unit = resid_std / np.sqrt(den.clip(lower=1.0))     # SE of ratio
        # per-bps-of-prediction uncertainty: cv of the scale estimate
        cv_cal = (cal_se_unit / ratio.clip(lower=1e-6)).clip(0.0, 0.5)

        if n_warm:
            # trim the warm rows back off; results align to d's own bars
            cal_ratio = cal_ratio.iloc[n_warm:]
            cal_ratio.index = d.index
            n = n.iloc[n_warm:]
            n.index = d.index
            cv_cal = cv_cal.iloc[n_warm:]
            cv_cal.index = d.index
            cal_se_unit = cal_se_unit.iloc[n_warm:]
            cal_se_unit.index = d.index
        out["cal_ratio"] = cal_ratio
        out["cal_n"] = n
        out["cv_cal"] = cv_cal.fillna(0.25)
        out["cal_se_ratio"] = cal_se_unit.fillna(np.nan)

        # tail: 5th percentile of realised markouts among real candidates
        pred_for_cand = pred_avail.fillna(0.0)
        if n_warm:
            pred_for_cand = pd.concat(
                [pd.Series(wp), pred_for_cand], ignore_index=True)
        cand = r.where(pred_for_cand.abs() >= self.tail_min_score)
        tail_q05 = cand.rolling(self.tail_window, min_periods=20).quantile(0.05)
        if n_warm:
            tail_q05 = tail_q05.iloc[n_warm:]
            tail_q05.index = d.index
        out["tail_q05"] = tail_q05
        out["tail_bps"] = (-out["tail_q05"]).clip(lower=0.0).fillna(0.0)
        return out

    def cal_prior(self, d: pd.DataFrame) -> float:
        # score_scale lives on the config; injected by the caller as
        # `score_scale_bps` in the frame, defaulting to 22 bps.
        v = d["score_scale_bps"].iloc[0] if "score_scale_bps" in d else 22.0
        return float(v)
