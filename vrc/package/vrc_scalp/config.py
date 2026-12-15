"""VRC-SCALP configuration.

Every threshold, weight, fee and window lives here so the engine stays auditable
and reproducible.  Nothing else in the package hard-codes an exchange constant.

VRC = Vacuum Response Control — the merge of:

  * Vacuum Edge  (six-term microstructure score, regime gating, cost-aware
                 lifecycle, honest backtester)
  * MRC-SCALP   (action-conditioned utility, pressure/resistance, response
                 transfer, liquidity resilience, state machine, calibration,
                 data-integrity gating)
  * v1.2.0      (adaptive bracket + race-odds gate + MTM risk)
  * v1.3.0      (REAL-VENUE calibration: fixes four weaknesses found by
                 replaying recorded Binance bookTicker/aggTrades through
                 the engine — see research/REALDATA.md.  (W1) the imbalance
                 term is now scale-free (was normalised by a synthetic-
                 harness bps constant that zeroed it on real tight books);
                 (W2) mean-reversion default weight 0 (it was an anti-edge
                 on real 1s BTC — stretch CONTINUES, it does not revert);
                 (W3) momentum no longer gated by the slow 300s ER trend
                 score; (W4) score_scale_bps re-anchored to measured real
                 markouts; plus an entry_mode maker path and a cost-gate
                 multiplier for diagnostics)
  * v1.4.0      (LIVE-DOCTOR edition, from the 16 live findings in
                 realdata/out/LIVE_DOCTOR.md + the validated numbers in
                 realdata/out/v140_scripts/: maker-TP passive exits, entry
                 confirmation, min-hold anti-churn, blended race-probability
                 cost gate, restart-safe engine state, gate-rejection
                 audit, depth-EWMA participation — see the v1.4.0 notes on
                 each field below)

Groups are commented with the MRC spec section they implement.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EdgeConfig:
    # ---- sampling / windows (seconds; bars = seconds / bar_seconds) --------
    bar_seconds: float = 1.0            # feature bar length
    microprice_half_life: float = 2.0    # EWMA memory of queue-imbalance drift
    trade_window: float = 10.0           # signed-flow / VPIN / absorption window
    vol_window: float = 120.0            # realised-vol baseline window
    regime_window: float = 300.0         # Kaufman ER / vol-regime window
    response_window: float = 180.0       # response-transfer regression window
    response_horizon: float = 3.0        # forward horizon of the response model
    replenish_window: float = 12.0       # liquidity-replenishment lookback
    dry_window: float = 30.0             # "no trades seen" invalidity window

    # ---- edge weights (small, explainable; score terms live in [-1, 1]) ----
    w_imbalance: float = 1.00            # microprice drift vs mid (queue pressure)
    w_flow: float = 0.80                 # signed aggression, response-conditioned
    w_absorption: float = 0.90           # windowed failed aggression (fade)
    w_liquidity_gap: float = 0.70        # resilience-conditioned vacuum gap
    # PRI: pressure/resistance tilt.  Ablation on the synthetic harness says
    # this term HURTS net expectancy there (see research/LOG.md), so it ships
    # DISABLED by default.  The module is kept: replay recorded venue data,
    # re-run the ablation row, and enable per-venue only if it earns its
    # keep there.
    w_pri: float = 0.00
    # v1.3.0 W2: on recorded Binance data (2023-06-05..07, 2024-04-01, BTC &
    # ETH & SOL) stretch CONTINUES at 30-300s horizons (IC +0.02..+0.05), so
    # fading it was an anti-edge (-0.9 bps top-decile spread).  Default 0;
    # the term is kept for venues/regimes where it measures positive.
    w_mean_reversion: float = 0.00       # stretch vs anchor (chop only)
    # v1.3.0 W3: momentum IC is positive on real 1s data (+0.03..+0.06) at
    # every horizon; the 300s Kaufman-ER gate (trend_score p90 = 0.31 on
    # real 1s bars) muted it to ~0.  Un-gated, it keeps its 0.4 weight.
    w_momentum: float = 0.40             # continuation

    # ---- response transfer (MRC s.5 / 22.5) --------------------------------
    beta_ref_bps: float = 2.0            # beta normalisation: bps per unit flow
    beta_eff_max: float = 2.0             # clip for beta/beta_ref
    absorb_min_expected_bps: float = 1.0  # noise floor in the absorption damper

    # ---- liquidity resilience (MRC s.6 / 22.6) ------------------------------
    l2_levels: int = 5                    # depth band: ticks beyond the touch
    l2_tick: float = 0.5                 # price tick for the band
    replenish_discount: float = 0.7       # vacuum discount when book refills fast
    persistence_window: float = 60.0      # depth-persistence (PRI resistance) win

    # ---- signal gates (basic; utility gate lives in utility.py) ------------
    # v1.3.0 W4: with the scale-free imbalance term alive, real-data |score|
    # p50 ~= 0.55, p90 ~= 0.95; 0.90 (the synthetic-harness constant) passed
    # only 2 of 24,402 real bars.  0.65 ~= the p75 of the real distribution
    # on the IS day (2023-06-05); the z/cost/LCB gates remain the real filter.
    min_edge: float = 0.65               # |score| needed to arm a candidate
    min_edge_z: float = 1.00             # score must beat its own rolling z
    max_spread_bps: float = 4.0          # never scalp a wide book
    min_depth_usd: float = 5_000.0       # minimum top-of-book notional
    max_book_pressure: float = 3.0       # |imbalance| beyond this = one-sided
    # v1.4.0 (doctor F-04): 3 s was a churn invitation — the exectest live
    # run booked 19.5% of re-entries inside 5 s of an exit, each paying the
    # full round trip.  12 s scales the lockout to the cost of a decision.
    cooldown_seconds: float = 12.0       # no re-entry right after an exit
    stale_quote_ms: float = 750.0        # quotes older than this are invalid
    min_trades_dry_window: int = 3       # trades needed in dry_window (validity)

    # ---- action utility (MRC s.24 / 36.1) -----------------------------------
    # v1.3.0 W4: 22 bps/unit was the synthetic-harness markout.  On real
    # BTCUSDT 1s bars the measured markout is ~2-4 bps per unit |score|
    # (top-decile fixed-composite forward 30s: +0.4..+2.2 bps).  The
    # runtime calibrator adapts above this prior when the venue's markouts
    # are stronger; this anchor only stops it INVENTING amplitude.
    score_scale_bps: float = 4.0          # prior: expected bps of move per unit
                                         # |score| (markout-calibrated at runtime)
    cal_horizon_bars: int = 30            # markout horizon for the calibrator
    cal_min_samples: int = 30            # samples before calibration activates
    cal_window: int = 300                # trailing samples in the calibrator
    cal_min: float = 0.25                # bounded calibration ratio
    # v1.3.0: with the real-venue anchor (score_scale_bps=4.0, measured on
    # recorded BTCUSDT), venues/windows with genuinely stronger markouts
    # (the adversarial harness measures ~22 bps/unit = 5.5x the anchor;
    # DOGE-class pump regimes measure higher too) must be expressible by the
    # runtime calibrator — otherwise it clips e_move BELOW the honest value
    # and the engine silently stands down exactly where signals are best.
    cal_max: float = 5.50
    z_confidence: float = 1.645          # one-sided 95% z for the lower bound
    lambda_tail: float = 0.25            # weight on 5th-percentile markout tail
    tail_min_score_frac: float = 0.60    # markouts counted only for real candidates
    min_utility_margin_bps: float = 0.50 # LCB must clear this *above* zero

    # ---- barrier geometry (first-passage stop probability) --------------------
    # Brownian first-passage: P(open-trade PnL touches the adverse stop inside
    # the trade horizon), from the calibrated expected drift and realised
    # per-bar vol (merged from vacuum_edge v0.5.0's barrier.py — that file
    # shipped dangling and unused; here it is actually wired in, pipeline ->
    # strategy gate).  Default = the coin-flip line: refuse entries whose
    # stop-out probability is at least 50/50 inside the trade horizon (the
    # one-sided, conservative reading of "the stop sits inside the noise").
    # The ablation row in scripts/validate.py is the honest judge of whether
    # this gate earns its keep on your venue data; tune per-venue from the
    # reported p_stop distribution, not from the synthetic harness.
    use_barrier_gate: bool = True       # ablation switch (see research/LOG.md)
    max_stop_hit_prob: float = 0.50    # refuse entries whose stop-out prob
                                       # inside the horizon is > this

    # ---- race gate (v1.2.0 innovation: two-barrier first-passage race) ------
    # Closed-form P(open-trade PnL hits +TP before it hits -STOP) from the
    # calibrated drift + realised vol (barrier.py::race_win_prob).  An entry
    # requires this probability to clear BOTH an absolute floor AND a margin
    # above the driftless geometry stop/(tp+stop) — i.e. the calibrated edge
    # must materially tilt the race odds before an entry is allowed.  The
    # thresholds are first-principles ("the edge must move the odds"), not
    # tuned on out-of-sample data; the ablation row in scripts/validate.py is
    # the honest judge on your venue data.
    min_race_win_prob: float = 0.40     # absolute floor on P(TP before stop)
    min_race_edge_prob: float = 0.05    # edge must add >= this over the
                                        # driftless stop/(tp+stop) baseline

    # ---- adaptive bracket (v1.2.0: P3 of the user's evolved vacuum_edge ----
    #      branch, now VRC-native and calibrated) ----------------------------
    # The stop scales with the NOISE OVER THE TRADE HORIZON (k * rv * sqrt(H))
    # instead of being a fixed constant, so the bracket survives volatility
    # regimes a fixed bracket cannot; the TP keeps a stable reward:risk and
    # is floored at the *live* round-trip cost + minimum net edge — a bracket
    # whose TP cannot pay fees + slippage + spread is not tradeable at any
    # size (the strategy stands down instead: reason `bracket_below_cost`).
    # Defaults reproduce the shipped v1.1.0 bracket at the harness' typical
    # realised vol (k=0.5, rv~2.8, H=60 -> stop ~10.9 bps vs the old fixed 11)
    # so the upgrade is continuity by construction, adaptivity by design.
    adaptive_bracket: bool = True
    # v1.6.0 (AUTOPSY_v160 A-1 + EV sweep §3): the stop must sit at ~1σ of
    # the horizon noise, not inside the band.  Live-measured (130-quote
    # sample): 60 s |move| p50 ≈ 14 / p90 ≈ 16-21 bps — the v1.5.0 bracket
    # (k=0.5 floored at 8) put the stop at 0.5σ and every stop-out fired at
    # exactly the 8 bps floor on noise (12/12 stops at -8.50 gross).  k=0.9
    # with a 12 bps floor lands S ≈ 22-24 in the live quiet regime — the
    # sweep's EV optimum ridge — and 30 (cap) in active regimes.
    stop_vol_k: float = 0.90             # stop = k * rv_bps * sqrt(horizon)
    stop_min_bps: float = 12.0
    stop_max_bps: float = 30.0
    # v1.6.0: rr 1.8 -> 1.5 — with the stop now outside the noise band the
    # sweep optimum is rr 1.2-1.5; 1.5 keeps the TP at a level that pays
    # (net win ≈ TP - 4 bps) without demanding a >2σ move inside the horizon.
    rr_target: float = 1.5               # TP = max(rr * stop, cost floor)
    tp_min_bps: float = 16.0
    tp_max_bps: float = 55.0
    min_net_edge_bps: float = 1.0        # TP must clear costs + this

    # ---- state machine (MRC s.7 / 32.1) --------------------------------------
    state_flow_threshold: float = 0.35       # |flow_norm| = active aggression
    state_flow_low: float = 0.15             # below = balanced / drying up
    state_beta_threshold: float = 0.80       # beta_eff above = transmitting
    state_absorb_threshold: float = 0.30     # |absorption| = absorption episode
    state_stretch_bps: float = 5.0           # stretch that marks exhaustion
    state_fragile_depth_frac: float = 0.45   # depth < frac of median = fragile
    state_min_dwell_bars: int = 5            # anti flip-flop dwell
    state_transition_window: int = 600       # bars for the empirical matrix
    state_stay_confidence_min: float = 0.40  # P(stay) below -> mild haircut

    # ---- exits ----------------------------------------------------------------
    # NOTE (v1.2.0): when ``adaptive_bracket`` is on, the per-bar bracket the
    # strategy actually trades is br_stop_bps / br_tp_bps from the pipeline;
    # these two remain the fixed fallback (and the calibration capture
    # bracket when the adaptive bracket is switched off).
    take_profit_bps: float = 20.0   # fixed fallback when adaptive_bracket=False
    stop_loss_bps: float = 11.0    # (the live bracket is br_stop/br_tp_bps)
    stop_slippage_bps: float = 0.5       # stops fill slightly through the level
    # v1.6.0 (AUTOPSY_v160 A-3): the trail arms only NEAR the TP this
    # position actually carries (max(arm, 0.55*TP_bps)) and — the live
    # killer fix — a FEE-BREAKEVEN FLOOR: once armed, the trail never
    # realizes an exit below entry_fee + taker fee GROSS.  Live evidence:
    # 5 trail exits averaged +2.79 GROSS but -4.71 NET — the old arm(8)/
    # gap(5) geometry converted near-TP excursions into guaranteed net
    # losses (noise retraces of 5 bps = p50 5-second move).  Floored, the
    # worst a trail can book is a ~0 scratch; the bracket decides the rest.
    trailing_arm_bps: float = 8.0
    trailing_arm_frac_tp: float = 0.55    # arm = max(arm_bps, frac * TP_bps)
    trailing_gap_bps: float = 5.0
    trailing_breakeven_floor: bool = True
    time_stop_seconds: float = 60.0
    # v1.4.0 (doctor F-04, inverted hysteresis): the exit trigger used to
    # sit 2-2.6x WEAKER than the entry trigger (min_edge 0.65 vs 0.25), so
    # any score wobble closed the trade.  -0.45 is symmetric-ish hysteresis
    # vs the entry threshold, and edge_flip now additionally needs
    # edge_flip_confirm_bars consecutive confirm bars.
    edge_flip_exit: float = -0.45       # raw score crossing against position
    # utility-invalidation exit (MRC 32.2): the reason you entered is gone
    invalidation_threshold_bps: float = -3.0   # U(side) below this ...
    # v1.4.0 (doctor F-04): 3 bars = 3 s at 1 s bars — hold_* utility goes
    # negative the moment the score decays, so 3 s confirmed nothing.  8
    # bars demands a genuine, persistent collapse of the entry thesis.
    invalidation_confirm_bars: int = 8           # ... for this many bars -> exit
    # opportunity expiry: after half-life, trade must be on its way
    opportunity_half_life_s: float = 45.0
    expiry_min_capture: float = 0.25     # need pnl >= capture * E_move by then
    # ---- v1.4.0 anti-churn / confirmation ----------------------------------
    # entry candidate must persist: same-side score >= min_edge for this
    # many CONSECUTIVE completed bars before an entry order may be placed;
    # the z/cost gates are evaluated on the LAST confirmed bar.  A failing
    # bar resets the confirm counter (logged as gate rejection
    # "confirm_reset").  Validated on real data (q5b_confirm2_ev.json:
    # confirm-2 BTC markout +4.07 bps vs 1-bar -0.34 bps — single-bar
    # candidates are noise, persisted ones carry the edge).
    entry_confirm_bars: int = 2
    # signal exits (edge_flip, utility_gone, opportunity_expired, time_stop)
    # are SUPPRESSED until the position is at least this old (seconds).
    # stop_loss, trailing and take_profit are NEVER suppressed — protection
    # and profit-taking stay live from the first bar.  Doctor F-04: the
    # exectest churn machine had median hold 6.97 s with 83% of exits
    # discretionary; min-hold 10 s + confirm bars kills the wobble exits.
    min_hold_s: float = 10.0
    # flip exit needs this many consecutive confirm bars (same hysteresis
    # logic as entry confirmation — one bad bar must not close the trade)
    edge_flip_confirm_bars: int = 2

    # ---- execution model --------------------------------------------------------
    # v1.3.0: venue-true Binance USDT-M VIP0 tier (5.0 taker / 2.0 maker);
    # 4.5/1.5 = the BNB-discount tier — set them per venue, never guess.
    taker_fee_bps: float = 5.0           # per side (Binance USDT-M VIP0)
    maker_fee_bps: float = 2.0           # per side (Binance USDT-M VIP0)
    slippage_bps: float = 1.0           # base slippage per side
    latency_ms: float = 120.0            # decision -> exchange
    fill_ratio: float = 0.85             # conservative passive fill assumption
    fill_depth_mult: float = 8.0          # size must be <= book/this for p_fill=1

    # ---- v1.3.0 entry mode + cost gate -----------------------------------------
    # entry_mode "taker": market entry after latency (original path).
    # entry_mode "maker": post-only limit at the touch; fills only when the
    #   bar's adverse extreme trades THROUGH the level (honest adverse
    #   selection: passive fills happen exactly when flow hits you), with a
    #   fill_ratio queue discount; cancels on expiry / signal flip / risk.
    #   Exits stay taker (stops protect).  This halves the honest round-trip
    #   cost and is how a real scalping desk trades.
    entry_mode: str = "taker"            # "taker" | "maker"
    maker_fill_window_s: float = 20.0     # how long a post-only rests
    maker_chase_bps: float = 3.0         # re-place if mid runs away > this
    # cost-gate multiplier: e_move must clear cost_gate_mult * round-trip
    # cost.  1.0 = honest viability (default).  < 1.0 RELAXES the gate —
    # legitimate ONLY for execution-diagnostic profiles (observe brackets,
    # stops, trailing on real data); never for an edge claim.
    cost_gate_mult: float = 1.0

    # ---- v1.4.0 exit execution model ---------------------------------------
    # "maker": the take-profit rests as a POST-ONLY limit; it fills only
    #   when price trades STRICTLY THROUGH it (tp_strict_through) — maker
    #   fee, zero slippage.  The stop path is ALWAYS taker +
    #   stop_slippage_bps (stops protect, they do not rest passively).
    # "taker": the old behaviour (bar-close decided TP, filled one latency
    #   step later at the executable mark, taker fee).
    # Validated (q5e_final_ev.json): the honest Bybit round trip drops from
    # 9.5 bps to ~6.1-6.4 bps expected, flipping EV positive on BTC/SOL/DOGE
    # confirm-2 entries (BTC c2 ev_passive +0.73 bps vs taker-exit -2.67).
    exit_tp_mode: str = "maker"
    # TP maker fill requires strictly-beyond touch: bid > tp_px for a long
    # / ask < tp_px for a short (a mere touch is a queue coin-flip — only a
    # trade-through guarantees our resting order was filled).
    tp_strict_through: bool = True
    # participation cap uses an EWMA of the SAME touch metric v1.3.0 capped
    # against (depth_usd = (bid_size + ask_size) * mid) — SMOOTHED so a
    # whale-flicker single snapshot cannot set the cap (doctor F-13); the
    # metric itself is unchanged from v1.3.0 (a min-side basis measured as
    # low as $82 on the synthetic harness and nuked every entry).
    depth_ewma_halflife_s: float = 30.0

    # ---- v1.7.0: vol lockout (AUTOPSY_v170 F1 — the flash-crash killer) ----
    # Live evidence (exectest_BTCUSDT, 23:04-00:15 UTC): when the horizon
    # noise 0.9*rv*sqrt(H) wanted a stop BEYOND stop_max_bps the pipeline
    # CLIPPED it at the cap and traded anyway — 33 trades entered with the
    # stop pinned at exactly 30 bps while e_move (expected move) ran 13-30,
    # i.e. the stop sat INSIDE the expected noise; 21 stop-outs, -$78.4,
    # holds as short as 0.7-2.9 s (price moving 30 bps/sec), the worst
    # losing streak of the session (14).  v1.7.0: such bars are NOT
    # tradeable (`vol_lockout`) — the strategy stands down and latches a
    # post-lockout cooldown so re-entry waits for the tape to normalize.
    use_vol_lockout: bool = True
    vol_lockout_cooldown_s: float = 45.0   # post-lockout entry cooldown

    # ---- v1.7.0: the EV oracle (AUTOPSY_v170 F3 — the master weakness) ----
    # Live evidence: the race model admitted trades with p_win ~0.55 on
    # average while the REALIZED TP-first rate was 5/45 = 11% of
    # bracket-resolved closes — a ~5x optimism gap NOTHING in the engine
    # checked.  The oracle closes that loop: a trailing ring of
    # bracket-resolved closes (stop / take-profit only; soft exits are
    # not race outcomes) yields
    #     realized_p  = TP_n / ring_n
    #     correction  = clamp(realized_p / mean(model p_win), floor, 1.0)
    # (never > 1.0 — the oracle can only HONEST the model, never hype it),
    # and the entry gate prices THIS bar's bracket with the corrected odds:
    #     EV = p_eff * (TP - win_cost) - (1-p_eff) * (S + lose_cost)
    # Entries require EV >= min_ev_bps.  Staleness decay: as the newest
    # ring record ages, the correction relaxes linearly toward 1.0 over
    # ev_relax_s so a proven-bad regime pauses trading WITHOUT permanently
    # wedging the engine flat (the ring only updates on closes; a gate
    # that blocks all entries must eventually forgive or it wedges).
    use_ev_gate: bool = True
    min_ev_bps: float = 1.0             # entry needs EV >= this (net bps)
    ev_window: int = 25                 # trailing bracket-resolved closes
    ev_min_n: int = 8                    # closes before the oracle opines
    ev_correction_floor: float = 0.25    # hardest honesty haircut
    ev_relax_s: float = 3600.0          # stale evidence relaxes to 1.0

    # ---- v1.7.0: per-side realized-EV brake (AUTOPSY_v170 F6) ----
    # Live evidence: in a falling tape LONG trades won 13.0% (n=46) vs
    # SHORT 23.8% (n=42) — the engine kept flipping longs into the fall.
    # When a side's trailing realized net EV is deeply negative, SIZE on
    # that side is cut (never blocked — the oracle F3 judges direction
    # quality, this only limits the collateral damage of a wrong side).
    side_brake_window: int = 15          # trailing closes per side
    side_brake_min_n: int = 5            # closes before the brake opines
    side_brake_ev_bps: float = -5.0      # side net EV below this ...
    side_brake_mult: float = 0.6         # ... -> size x this

    # ---- v1.8.0: tape-drift alignment filter (AUTOPSY_v180 E-1) ----------
    # Live evidence (exectest_BTCUSDT, 101 closed trades): LONG into the
    # falling tape won 11.8% (n=51, -$284) vs SHORT 26.0% — 5 of 8 losing
    # streaks >= 5 ran on a falling tape with LONG the majority side, and
    # the worst streaks were counter-drift chains.  Counterfactual on the
    # same session (blocking entries against the trailing 90 s drift at
    # 12 bps): +$84.06 saved (16 blocked, 3 of them winners +$14.01);
    # direction-robust at 8/12/20 bps thresholds.  The filter blocks an
    # entry only when the tape has ALREADY moved >= drift_block_bps against
    # it over drift_window_s — momentum-scalping into an established slide
    # is not an edge, it is a donation.
    drift_window_s: float = 90.0
    drift_block_bps: float = 12.0

    # ---- v1.8.0: entry cadence governor (AUTOPSY_v180 E-2) ----------------
    # Live evidence: 101 trades in 252 min (one per 2.5 min) in the
    # 21:00-22:59 chop = 77% of the session's loss; rapid re-entries
    # (gap < 100 s) averaged -5.52/trade vs -3.14 for slower entries.
    # Counterfactual (min 100 s between executed entries): +$132.91.
    # A scalper's edge decays after the signal bar; re-entering seconds
    # later re-pays full costs on a stale thesis.
    min_entry_gap_s: float = 100.0

    # ---- v1.8.0: flow-confluence gate (AUTOPSY_v180 E-3) -------------------
    # Live evidence: 56% of stopped trades were NEVER in profit (median
    # MFE 0.0 bps) — immediate adverse selection at entry, the signature
    # of stepping in front of one-sided aggression.  The score already
    # weights flow linearly; this HARD gate refuses an entry when the
    # smoothed signed-aggressor imbalance is strongly against it.  Only
    # extreme counter-flow blocks (threshold -0.30 of a [-1, 1] term).
    flow_confluence_window: int = 10      # bars smoothed for the gate
    flow_against_block: float = 0.30

    # ---- v1.8.0: 30 s thesis-dead scratch (AUTOPSY_v180 X-2) ----------------
    # Live evidence: 11 losers (8 stop-outs, 3 opportunity_expired) held
    # > 30 s with whole-trade MFE < 2 bps — dead-on-arrival trades that
    # bled to full stops.  Counterfactual (scratch at ~0 at 30 s):
    # -$81.82 -> -$24.04 = +$57.78 saved, false-positive cost bounded
    # at +$13.71 (2 slow winners).  If the thesis has not paid >= 2 bps
    # by 30 s, the entry bar's edge is gone — scratch it.
    scratch_age_s: float = 30.0
    scratch_min_profit_bps: float = 2.0

    # ---- v1.8.0: breakeven ratchet (AUTOPSY_v180 X-1) ------------------------
    # Live evidence: 6-7 stop-outs had MFE >= 10-12 bps first (avg giveback
    # 22.9 bps, -$34 recoverable; bounded upper estimate +$96 with the
    # unreliable-mfe rows included).  Once MFE >= ratchet_mfe_bps, the
    # host bracket's stop ratchets to entry + ratchet_stop_bps (covers
    # the ~7.5 bps round-trip fees) — a trade that showed a real profit
    # never gives it ALL back to a full stop.
    ratchet_mfe_bps: float = 10.0
    ratchet_stop_bps: float = 8.0

    # ---- ablation switches (validate.py turns these off one at a time) ------
    # Every merged component must earn its keep: the ablation table in
    # scripts/validate.py reports what removing each one costs.  A component
    # whose removal does NOT reduce out-of-sample net expectancy is flagged
    # as removable complexity in the report.
    use_response: bool = True           # beta-conditioned flow + absorption
    use_resilience: bool = True          # replenishment-conditioned vacuum
    use_pri: bool = True                 # pressure/resistance tilt
    use_state: bool = True               # state-machine utility haircuts
    use_utility_gate: bool = True        # LCB>margin entry gate (else min_edge)
    use_barrier_gate: bool = True        # one-sided p_stop gate (v0.5.0 merge)
    use_race_gate: bool = True           # two-sided race-odds gate (v1.2.0)
    use_calibration: bool = True          # markout-calibrated E_move
    use_invalidation_exit: bool = True   # utility_gone + opportunity_expired
    # v1.7.0 (AUTOPSY_v170 F2): the bracket-feedback stop floor must never
    # reach the cap — at mult 2.5 the floor 12*2.5 = 30 EQUALLED
    # stop_max_bps and the bracket FROZE at exactly 30/45 for every trade
    # after 23:04 (a 45 bps TP needs >2 sigma in a quiet regime; TP fills
    # became structurally unreachable).  The floor freezes at this
    # fraction of the cap so the adaptive path stays alive.
    stop_floor_freeze_frac: float = 0.8

    # ---- v1.3.0 helpers -------------------------------------------------------
    def entry_fee_bps(self) -> float:
        """Fee charged on the entry leg under the active entry_mode."""
        return self.maker_fee_bps if self.entry_mode == "maker" else self.taker_fee_bps

    def round_trip_cost_bps(self) -> float:
        """Honest round-trip cost in bps for the active entry mode.

        Entry leg: maker fee in maker mode (passive), taker otherwise.
        Exit leg: always taker (stops and decided exits are aggressive).
        Plus slippage on both legs.
        """
        return self.entry_fee_bps() + self.taker_fee_bps + 2.0 * self.slippage_bps

    def expected_round_trip_bps(self, p_tp: float) -> float:
        """v1.4.0 blended EXPECTED round-trip cost (bps) for maker-TP exits.

        With ``exit_tp_mode == "maker"`` the TP rests as a post-only limit
        and fills at the MAKER fee with probability ``p_tp`` (the
        two-barrier race win probability, ``barrier.race_win_prob`` —
        reuse it); with probability ``1 - p_tp`` the trade exits on the
        stop / a decided exit and pays taker + stop slippage.  Entry leg
        pays the fee of the active ``entry_mode``.  ``p_tp`` is clipped to
        [0, 1].

        Bybit honest example (maker entry 2.0 / maker 2.0 / taker 5.5 /
        stop-slip 0.5): p_tp=0.5 -> 6.0 bps vs the 9.5 bps taker round
        trip — the gate stays honest because it now prices the exit the
        bracket actually trades.  When ``exit_tp_mode == "taker"`` this
        method is NOT used — ``round_trip_cost_bps()`` remains the gate.
        """
        p = min(max(float(p_tp), 0.0), 1.0)
        return (self.entry_fee_bps()
                + p * self.maker_fee_bps
                + (1.0 - p) * (self.taker_fee_bps + self.stop_slippage_bps))


@dataclass(frozen=True)
class RiskConfig:
    """The existing engine's risk manager stays AUTHORITATIVE (MRC s.31).

    VRC proposes; this module disposes.  It can only shrink exposure, never
    grow it beyond these caps.
    """
    equity_usd: float = 10_000.0
    risk_per_trade_bps: float = 25.0    # 0.25% of equity at stop
    max_position_usd: float = 20_000.0
    max_leverage: float = 5.0
    max_daily_loss_pct: float = 2.0
    max_drawdown_pct: float = 8.0
    max_concurrent: int = 1
    max_trades_per_hour: int = 40
    kill_switch_consecutive_losses: int = 5
    # volatility targeting: scale size down when realised vol spikes
    vol_target_bps: float = 8.0
    min_size_mult: float = 0.25
    max_size_mult: float = 1.50
    # participation cap (MRC s.35.1: never assume the touch fills the whole
    # order): position notional is capped at this fraction of visible
    # top-of-book depth — the utility engine treats fills within this cap as
    # p_fill = 1 for market orders (documented assumption).
    participation_cap: float = 0.25
