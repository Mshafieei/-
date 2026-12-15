"""Decision-frame assembly: the one place the whole pipeline is wired.

Everything here is vectorised and causal; the only mutable state lives in
the strategy's event loop.  This module is shared by the live adapter, the
backtester and every research baseline, so all of them see *identical*
feature/gate/utility semantics (parity, MRC s.28).

Ablation switches on EdgeConfig are honoured here so validate.py can turn
components off without touching strategy code.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from .barrier import stop_hit_prob, race_win_prob
from .calibration import CalibrationModel
from .config import EdgeConfig
from .edge import EdgeEngine
from .features import FeatureEngine
from .pressure import PressureModel
from .regime import RegimeClassifier
from .state import MarketStateMachine, StateMachineConfig
from .utility import UtilityEngine
from .validity import validity_frame


def build_decision_frame(quotes: pd.DataFrame, trades: pd.DataFrame,
                         l2: pd.DataFrame | None, cfg: EdgeConfig,
                         tick: float = 0.01,
                         score_fn: Callable[[pd.DataFrame], pd.Series] | None = None,
                         cal_warm_history: list | None = None,
                         stop_floor_mult: float = 1.0
                         ) -> pd.DataFrame:
    """Assemble the full per-bar decision frame (features -> validity ->
    regime -> PRI -> state -> score -> calibration -> utility).

    v1.4.0: ``cal_warm_history`` — realized (pred, real) markout pairs from a
    previous session (LiveSignalEngine.export_state -> import_state) — seeds
    the calibrator's rolling windows so a restarted engine does not re-warm
    from the neutral prior (doctor F-07).  None (default) is bit-identical.

    v1.5.0: ``stop_floor_mult`` — live stop-statistics feedback (autopsy
    R-3, AUTOPSY_v150.md).  The host runner measures the trailing stop rate
    on actual closed trades; when the venue keeps stopping the bracket out
    the stop FLOOR widens geometrically (x1.15 steps, capped by
    ``stop_max_bps``), which drags the TP up with it (rr_target x stop), so
    the two-barrier race geometry stays sound instead of the stop sitting
    inside the microstructure noise band.  Clamped to [1.0, 4.0]; 1.0
    (default) is bit-identical to v1.4.0.  It can only ever WIDEN the floor
    above the validated default, never narrow below it.
    """
    b = cfg.bar_seconds

    # 1) base features (microprice, flow, absorption, beta, gap, resilience)
    feats = FeatureEngine(cfg, tick=tick).build(quotes, trades, l2).df

    # 2) data-integrity gate (MRC s.14)
    val = validity_frame(feats,
                         stale_quote_ms=cfg.stale_quote_ms,
                         min_trades_dry_window=cfg.min_trades_dry_window)
    feats = feats.join(val)

    # 3) soft regime (ER / vol / spread)
    reg = RegimeClassifier(window=cfg.regime_window).transform(feats, b)
    feats = feats.join(reg)

    # 4) pressure/resistance (MRC s.22.4)
    pri = PressureModel(window=cfg.persistence_window).transform(feats, b)
    feats = feats.join(pri)

    # 5) market-state machine with dwell + transitions (MRC s.7)
    sm_cfg = StateMachineConfig(
        flow_threshold=cfg.state_flow_threshold,
        flow_low=cfg.state_flow_low,
        beta_threshold=cfg.state_beta_threshold,
        absorb_threshold=cfg.state_absorb_threshold,
        stretch_bps=cfg.state_stretch_bps,
        fragile_depth_frac=cfg.state_fragile_depth_frac,
        min_dwell_bars=cfg.state_min_dwell_bars,
        transition_window=cfg.state_transition_window,
        stay_confidence_min=cfg.state_stay_confidence_min,
        apply_utility_mult=cfg.use_state)
    state = MarketStateMachine(sm_cfg).transform(feats)
    feats = feats.join(state)

    # 6) the edge score (or a baseline signal source for research)
    edge = EdgeEngine(cfg)
    feats["raw_score"] = score_fn(feats) if score_fn is not None \
        else edge.score_series(feats)
    feats = edge.add_score_stats(feats)

    # 6.5) adaptive bracket (v1.2.0): the stop/TP this bar's trades would
    #     actually carry.  stop = k * rv * sqrt(horizon)  (the noise over the
    #     trade horizon, clamped), TP = max(rr_target * stop, live round-trip
    #     cost + min net edge) (clamped) — a TP that cannot pay costs is not
    #     tradeable at any size and the strategy stands down on that bar
    #     (`bracket_below_cost`).  Causal by construction: rv_bps / spread_bps
    #     are current-bar features, e_move is calibration-lagged below.
    #     NaN rv / spread propagate to NaN columns (the gates fail closed).
    horizon = max(cfg.time_stop_seconds / max(b, 1e-9), 1.0)
    if cfg.adaptive_bracket:
        # v1.5.0 (autopsy R-3): live stop-statistics feedback — the stop
        # floor widens when the venue's realized stop rate says the bracket
        # sits inside the noise band.  Only ever >= 1.0 (never narrows below
        # the validated floor); TP = rr * stop grows with it so the race
        # odds stay geometrically honest.
        # v1.7.0 (AUTOPSY_v170 F2): the widened floor must never REACH the
        # cap — live (mult 2.5): floor 12*2.5 = 30 == stop_max_bps froze
        # every post-crash bracket at exactly 30/45 and TP fills became
        # structurally unreachable.  The floor freezes at a fraction of
        # the cap so the adaptive path stays alive.
        _m = 1.0 if stop_floor_mult is None else float(stop_floor_mult)
        _m = min(max(_m, 1.0), 4.0)
        _freeze = 1.0 if cfg.stop_floor_freeze_frac <= 0 \
            else float(cfg.stop_floor_freeze_frac)
        _stop_floor = min(cfg.stop_min_bps * _m,
                          _freeze * cfg.stop_max_bps)
        rv = feats["rv_bps"].astype(float)
        # v1.7.0 (AUTOPSY_v170 F1): compute the RAW horizon-noise stop
        # BEFORE clamping.  When the noise wants a stop BEYOND the cap the
        # bar is NOT tradeable (`vol_lockout`) — clipping it at the cap and
        # trading anyway put the stop INSIDE the expected noise (live:
        # 33 capped-stop trades, 21 stop-outs, holds 0.7-2.9 s).
        _s_raw = cfg.stop_vol_k * rv * np.sqrt(horizon)
        S = _s_raw.clip(_stop_floor, cfg.stop_max_bps)
        feats["br_stop_raw_bps"] = _s_raw
        feats["vol_lockout"] = np.isfinite(_s_raw) & (_s_raw > cfg.stop_max_bps)
        # v1.3.0: mode-aware cost floor (maker entry / taker stop)
        floor = (cfg.round_trip_cost_bps()
                 + feats["spread_bps"].astype(float) + cfg.min_net_edge_bps)
        T = np.maximum(cfg.rr_target * S, floor).clip(cfg.tp_min_bps,
                                                       cfg.tp_max_bps)
        feats["br_stop_bps"] = S
        feats["br_tp_bps"] = T
    else:
        feats["br_stop_bps"] = cfg.stop_loss_bps
        feats["br_tp_bps"] = cfg.take_profit_bps
        feats["br_stop_raw_bps"] = cfg.stop_loss_bps
        feats["vol_lockout"] = False

    # 7) markout calibration (MRC s.13)
    feats["score_scale_bps"] = cfg.score_scale_bps
    cal = CalibrationModel(
        horizon_bars=cfg.cal_horizon_bars, window=cfg.cal_window,
        min_samples=cfg.cal_min_samples, cal_min=cfg.cal_min,
        cal_max=cfg.cal_max,
        tail_min_score=cfg.tail_min_score_frac * cfg.min_edge,
        use_calibration=cfg.use_calibration,
        warm_history=cal_warm_history,
        stop_loss_bps=(feats["br_stop_bps"] if cfg.adaptive_bracket
                       else cfg.stop_loss_bps),
        take_profit_bps=(feats["br_tp_bps"] if cfg.adaptive_bracket
                         else cfg.take_profit_bps)).transform(feats)
    feats = feats.join(cal)

    # 8) action-conditioned utility (MRC s.24)
    util = UtilityEngine(
        score_scale_bps=cfg.score_scale_bps,
        taker_fee_bps=cfg.taker_fee_bps,
        maker_fee_bps=cfg.maker_fee_bps,
        entry_mode=cfg.entry_mode,
        slippage_bps=cfg.slippage_bps,
        z_confidence=cfg.z_confidence,
        lambda_tail=cfg.lambda_tail).transform(feats)
    feats = feats.join(util)

    # 9) barrier geometry + race odds (v1.2.0): ALWAYS computed, both causal,
    #    both side-symmetric by construction (e_move is |score|-scaled, the
    #    brackets are one column per bar).  The gates that read them live in
    #    the strategy (``use_barrier_gate`` / ``use_race_gate``), so the
    #    ablation rows share the identical frame; NaN fails closed at the
    #    gate.
    #      p_stop          P(touch the adverse stop inside the horizon)
    #                      (one-sided — still guards the time dimension)
    #      p_win           P(hit +TP before -STOP) — the two-barrier race
    #                      from the calibrated drift + realised vol
    #      p_win_driftless the driftless geometry stop/(tp+stop) the race
    #                      gate requires the edge to beat by a margin
    #    Drift semantics (deliberate conservatism, documented): e_move is
    #    the markout-calibrated expected move over the 30-bar calibration
    #    horizon, but it is spread over the full 60-bar trade horizon here
    #    (drift_per_bar = e_move / time_stop_bars).  Alpha decays
    #    (opportunity_half_life_s = 45 s): the expected move does NOT
    #    compound to 2x over 60 bars, so spreading it (instead of doubling
    #    it) understates p_win and overstates p_stop — both gates run
    #    STRICTER than the calibrated odds, never looser.
    drift_per_bar = feats["e_move_bps"] / horizon
    S = feats["br_stop_bps"]
    T = feats["br_tp_bps"]
    feats["p_stop"] = stop_hit_prob(drift_per_bar, feats["rv_bps"], S, horizon)
    feats["p_win"] = race_win_prob(drift_per_bar, feats["rv_bps"], T, S)
    feats["p_win_driftless"] = S / (S + T)

    return feats


# ------------------------------------------------------------- baselines ----
def momentum_score(d: pd.DataFrame):
    """Baseline: pure short-horizon continuation, same scale as the edge."""
    import numpy as np
    s = 1.5 * np.tanh(d["momentum_bps"].fillna(0.0) / 5.0)
    return s.clip(-3, 3)


def reversion_score(d: pd.DataFrame):
    """Baseline: pure stretch fading, same scale as the edge."""
    import numpy as np
    s = -1.5 * np.tanh(d["stretch_bps"].fillna(0.0) / 4.0)
    return s.clip(-3, 3)


def random_score(seed: int = 0):
    """Baseline: sign-flipping block noise — trades the same machinery on
    nothing.  If the full engine still makes money here, the *harness* is
    rewarding noise, not edge (sign-flip honesty check, G8)."""
    def fn(d: pd.DataFrame):
        import numpy as np
        rng = np.random.default_rng(seed)
        n = len(d)
        sign = np.zeros(n)
        cur = 1.0 if rng.random() < 0.5 else -1.0
        for i in range(n):
            if rng.random() < 0.02:            # slow sign process
                cur = -cur
            sign[i] = cur
        amp = 1.2 + 0.3 * rng.standard_normal(n)
        return (pd.Series(sign * amp, index=d.index)).clip(-3, 3)
    return fn
