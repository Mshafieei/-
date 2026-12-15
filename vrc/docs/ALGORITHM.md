# VRC-SCALP — Algorithm & Formula Reference

VRC = **Vacuum Response Control** — the merge of *Vacuum Edge* (six-term
microstructure score + honest backtester) and *MRC-SCALP v1.0–1.2*
(action-conditioned utility, pressure/resistance, response transfer,
liquidity resilience, state machine, calibration, data-integrity gating).

Every formula below is implemented literally in the file named in the
section header. All quantities are **causal**: a value at bar `t` uses only
data with timestamp `<= t`. Notation:

- `b` = bar length in seconds (`EdgeConfig.bar_seconds`, default 1 s).
- Bars are right-closed, right-labelled: bar `t` contains events in `(t-b, t]`.
- `bps` = basis points = `1e-4` relative. `mid = (bid+ask)/2`.
- Windows given in seconds become bars via `w = seconds / b`.

---

## 1. Microprice, imbalance, bar grid, integrity — `microprice.py`

```
microprice = (bid*ask_size + ask*bid_size) / (bid_size + ask_size)
imbalance  = (bid_size - ask_size) / (bid_size + ask_size)        ∈ [-1,1]
micro_drift_bps = (microprice / mid - 1) * 1e4
```

EWMA smoothing, half-life `H = microprice_half_life` (2 s):

```
alpha = 1 - exp(-ln2 / H)
micro_drift_smooth_t = alpha*x_t + (1-alpha)*micro_drift_smooth_{t-1}
```

Per bar: `mid` = last, `spread` = mean, `imbalance` = mean,
`micro_drift_smooth` = last, `high/low` = max/min of mid, `n_quotes` = count,
`n_crossed` = bars with bid >= ask.

**Continuous bar grid (integrity).** The frame is reindexed to a continuous
1-second grid. Missing quotes do NOT drop bars: mid/spread/sizes are
forward-filled **for marking only**, `n_quotes=0`, and `quote_age_ms` counts
bars since the last real quote:

```
quote_age_ms_t = (bars since last bar with n_quotes>0) * b * 1000
```

A quote outage therefore becomes an *invalid bar* (see §10), not a silently
missing row.

---

## 2. Flow, VPIN, volume-weighted anchor — `features.py`

Per bar, from taker trades (`side=+1` buyer-initiated, `-1` seller):

```
buy_vol, sell_vol = Σ notional by aggressor side
signed  = Σ sign(side) * notional
```

Over the trade window `w = trade_window / b` (10 bars):

```
flow      = Σ signed
gross_w   = Σ (buy_vol + sell_vol)
flow_norm = clip(flow / (gross_w + ε), -1, 1)     # signed aggression
vpin      = clip(Σ|buy_vol - sell_vol| / (gross_w + ε), 0, 1)
```

**Anchor (fixed vs Vacuum Edge).** The old anchor was count-weighted
bar-last-price (misnamed VWAP). VRC uses the true volume-weighted anchor:

```
anchor_t = Σ_{t-w+1..t} (trade_px * notional) / Σ notional
         (mid fallback while the tape has nothing to say)
stretch_bps = (mid / anchor - 1) * 1e4
momentum_bps = (mid_t / mid_{t-5s/b} - 1) * 1e4
```

---

## 3. Response transfer — `response.py` (MRC s.5 / 22.5)

The pairing at bar `u` uses only fully-realised past outcomes:

```
x_u = flow_norm[u - H]                    (aggression H bars ago)
y_u = (mid_u / mid_{u-H} - 1) * 1e4       (the response it bought)
```

Rolling OLS slope over `W = response_window / b` (180 bars):

```
beta_bps = Cov(x,y) / Var(x)         [bps per unit flow, per H bars]
beta_se  = resid_std / sqrt(Σ(x-x̄)²)  (slope standard error)
```

**Adaptive transmission efficiency** (venue- and scale-free):

```
beta_eff = clip( beta+ / max(rolling_median(beta+, 120), 0.25),
                 0, beta_eff_max )          with beta+ = max(beta, 0)
beta_accel = beta_t - beta_{t-30/b}
```

`beta_eff ≈ 1` = transmission at its own recent norm; `≈ 0` = pressure buys
no price (the absorption regime). This is what makes flow and absorption
*complementary instead of double-counted* (§5).

---

## 4. Windowed absorption — `features.py` (MRC Pattern B)

Aggression over the flow window that failed to move price over the same
window:

```
F = flow_norm (window w)                      ∈ [-1,1]
M = (mid_t / mid_{t-w} - 1) * 1e4             (net move over the window)
expected = |beta_bps| * |F| * (w / H) + absorb_min_expected_bps
damp     = clip(1 - |M| / expected, 0, 1)
absorption = clip(-F * damp, -1, 1)
```

Sign convention: `absorption > 0` = *sell* pressure was absorbed (bullish).
`damp → 1` when aggression bought ~no move (full absorption), `→ 0` when the
move matches the beta-implied expectation (that is transmission, the flow
term's job). Replaces the single-bar `tanh(|ret|/3)` damping of Vacuum Edge,
which was noise-dominated (W3).

---

## 5. Liquidity gap + resilience — `liquidity.py` (MRC s.6 / 22.6)

L2 depth bands (vectorised): within `l2_levels` ticks of the touch,

```
gap_raw = (bid_wall - ask_wall) / (bid_wall + ask_wall + ε)   ∈ [-1,1]
```

**Resilience** (replenishment after consumption, from L1 touch depth):

```
D_t = bid_size + ask_size
r_t = clip( (D_t - min_m D) / (median_m D - min_m D + ε), 0, 1 )
resilience = EWMA(r, half-life 5 s)                           ∈ [0,1]
```

**Effective (resilience-conditioned) vacuum** — a thin book that refills
fast is a false vacuum (MRC Pattern D):

```
gap_eff = clip( gap_raw * (1 - replenish_discount * resilience), -1, 1 )
```

L1 fallback: `gap_raw = 0` (no L2 → the term stays silent rather than
guessing).

---

## 6. Pressure–Resistance Index — `pressure.py` (MRC s.4 / 22.4)

Descriptive feature, **not** a probability (spec is explicit). Per side:

```
pressure_buy  = EWMA(buy_vol / gross)          ∈ [0,1]
pressure_sell = EWMA(sell_vol / gross)          ∈ [0,1]
resistance_side = (depth_side / rolling_median(depth_side)) * persistence
persistence = 1 - cv(depth_side)                 (flicker discount)
PRI_buy  = pressure_buy  / (resistance_ask + ε)
PRI_sell = pressure_sell / (resistance_bid + ε)
pri_term = tanh(PRI_buy - PRI_sell)              ∈ [-1,1]
```

Ablation on the synthetic harness showed this term **hurts** net expectancy
there (W-pri in research/LOG.md), so it ships with `w_pri = 0.00`. The module
is kept for per-venue research; re-run the ablation row on recorded data
before enabling.

---

## 7. Regime + market states — `regime.py`, `state.py` (MRC s.7)

Regime (soft, from Vacuum Edge):

```
ER        = |mid_t - mid_{t-n}| / Σ|Δmid|          (Kaufman efficiency)
vol_ratio = rv / rolling_median(rv)
trend_score = ER ∈ [0,1]                          (0 chop, 1 clean trend)
```

Market states (10): BUYER_CONTROL, SELLER_CONTROL, BUYER_ABSORPTION,
SELLER_ABSORPTION, BUYER_EXHAUSTION, SELLER_EXHAUSTION, FRAGILE_LIQUIDITY,
RECOVERY, BALANCED, UNKNOWN. Deterministic rules over
(`flow_norm`, `beta_eff`, `absorption`, `stretch_bps`, `efficiency`,
`depth_usd / rolling_median`). Two MRC-mandated properties:

- **Dwell hysteresis** (s.32.1): a candidate state must persist
  `state_min_dwell_bars` (5) before adoption — no flip-flopping.
- **Empirical transition matrix** `P(next|current)` over the trailing
  `transition_window` (600 bars, Laplace +1) → `state_stay_prob`.

States **never vote on direction** (MRC s.31). They can only haircut utility:
FRAGILE book ×0.75, low stay-probability ×0.85, UNKNOWN ×0, and explain
decisions on the dashboard.

---

## 8. The edge score v2 — `edge.py`

```
imb    = tanh(micro_drift_smooth / 1.5)
flow_eff = clip(flow_norm * beta_eff, -1, 1)      ← response-conditioned
absorb = clip(absorption, -1, 1)
gap    = clip(gap_eff, -1, 1)                      ← resilience-conditioned
pri    = clip(pri_term, -1, 1)                     (w_pri = 0 by default)
stretch= tanh(stretch_bps / 4)
mom    = tanh(momentum_bps / 5)
rev_term  = -stretch * (1 - trend_score)           # fade stretch in chop
mom_term  =  mom * trend_score                     # ride trend

raw_score = w_imbalance*imb + w_flow*flow_eff + w_absorption*absorb
          + w_liquidity_gap*gap + w_pri*pri
          + w_mean_reversion*rev_term + w_momentum*mom_term
score_z = clip((raw_score - mean_300) / (std_300 + ε), -6, 6)
confidence = clip(|Σ sign(c_i)|/4 * (1 - 0.5*vpin), 0, 1)
```

---

## 9. Markout calibration — `calibration.py` (MRC s.13)

Every decision bar records a (prediction, outcome) pair; the outcome is only
*available* `H = cal_horizon_bars` (30) later, so at bar `u` only samples
with `s <= u - H` are used:

```
pred_s = score_scale_bps * |score_s|
raw_markout_s = sign(score_s) * (mid_{s+H} / mid_s - 1) * 1e4
real_s = clip(raw_markout_s, -stop_loss_bps, +take_profit_bps)
         ↑ capture-truncated: calibrating against raw 30 s moves would
           inflate E_move for a bracket-exited scalper (found in validation)
```

Least-squares scale through the origin over the trailing `cal_window` (300)
samples (stable where a naive real/pred ratio explodes):

```
cal_ratio = clip( Σ pred*real / Σ pred² , cal_min, cal_max )    (needs ≥30)
cal_se    = resid_std / sqrt(Σ pred²)
cv_cal    = clip(cal_se / cal_ratio, 0, 0.5)
tail_q05  = 5th percentile of real among candidates (|score| ≥ 0.6*min_edge)
tail_bps  = max(0, -tail_q05)
```

With too few samples: `cal_ratio = 1` (neutral prior), `cv_cal = 0.25`.

---

## 10. Data integrity — `validity.py` (MRC s.14)

Per-bar observable facts, fail-closed:

```
data_valid = NOT(stale quote) AND NOT(no quotes) AND NOT(crossed book)
             AND NOT(dry tape) AND NOT(dead book)
dry tape   = rolling_sum(n_trades, 30) < min_trades_dry_window
```

Invalid data → `state = UNKNOWN` → state multiplier 0 → no entry. Exits
(stops) keep working on marked data — safety never sleeps.

---

## 11. Action-conditioned robust utility — `utility.py` (MRC s.24 / 36.1)

WAIT carries utility 0 (the no-trade baseline *is* the alternative —
opportunity cost is never double-counted). For LONG (SHORT symmetric):

```
E_move = cal_ratio * score_scale_bps * max(score, 0)
adverse= cal_ratio * score_scale_bps * max(-score, 0)   (opposing signal)
costs  = 2*taker_fee + 2*slippage
unc    = z_confidence * E_move * cv_cal
tail   = lambda_tail * tail_bps
U_long  = p_fill*(E_move - costs) - adverse - unc - tail
LCB_long= U_long - unc                       (one more SE of margin)
```

All multiplied by `state_utility_mult` (§7). **Entry requires
`LCB >= min_utility_margin_bps > 0`** — a positive conservative lower bound
after costs, uncertainty and tail penalties (the MRC requirement; replaces
Vacuum Edge's `min_edge`-only gate and its vacuous cost gate, W1).

`p_fill = 1` for market orders is a *documented* assumption backed by the
participation cap (§13) — sizes never exceed 25% of visible touch depth, at
decision time and again at fill time.

Continuation (holding) utility for the invalidation exit — entry costs are
sunk for an open position, so they are not re-charged (MRC 28.2):

```
hold_long = p_fill*E_move - adverse - unc - tail
```

---

## 12. Entry / exits, latency as pending orders — `strategy.py`

**Entry chain (all must pass):** warm-up → cooldown → risk approval →
data validity → tradeable snapshot (spread ≤ 4 bps, depth ≥ $5k, quote fresh,
|score| ≥ min_edge, |z| ≥ 1, not toxic-one-sided, `E_move ≥ costs`) →
**utility gate** (`LCB ≥ margin`) → sizing with participation cap.

**Latency is pending orders, not column shifting.** A signal computed on bar
`t` becomes an order resting until `t + ceil(latency_ms/1000/b)` and fills at
the *then-prevailing* executable price:

```
entry_px = mid ± (half_spread + mid*slippage_bps/1e4)     (adverse fill)
```

(Vacuum Edge shifted execution columns *backwards*, which made its latency
stress nearly free — W15. Here latency bites entries and exits, honestly.)

Pending entries are cancelled if: expired (> 3 bars), risk halted, data
invalid, or the signal flipped hard (|score| ≥ min_edge against), or the
book thinned (fill-time participation cap).

**Exit priority is fixed and cannot be skipped by a later condition:**

```
stop > trailing > take-profit > utility-invalidation >
opportunity-expiry > time-stop > edge-flip
```

- **Stops are resting orders**: they trigger intrabar on the executable side
  (`low - half_spread - slip` for longs) and fill at the stop level with
  stop slippage — no decision latency on protective exits.
- Decided exits (trail/TP/...) are evaluated on bar close and fill one
  latency-step later at the executable side.
- **Utility invalidation** (MRC 32.2): `hold < -3 bps` for 3 consecutive
  bars → exit `utility_gone`.
- **Opportunity expiry**: past `opportunity_half_life_s` (45 s) the trade
  must have captured ≥ 25% of `E_move`, else exit `opportunity_expired`.

PnL accounting:

```
gross_bps = side*(exit_px/entry_px - 1)*1e4
net_bps   = gross_bps - 2*taker_fee
pnl_usd   = size_usd * net_bps / 1e4
```

---

## 13. Sizing + risk — `risk.py` (authoritative layer)

```
risk_usd = equity * risk_per_trade_bps / 1e4
size     = risk_usd / (stop_bps / 1e4)
size    *= clip(vol_target_bps / rv_bps, 0.25, 1.5) * clip(confidence, 0.25, 1)
size     = min(size, max_position_usd, equity * max_leverage)
size     = min(size, depth_usd * participation_cap)     ← never more than
                                                          25% of the book
```

Kill switches: daily loss 2% (clears at day boundary), max drawdown 8%
(structural, survives), consecutive losses 5 (structural), trade rate
40/hour. Halts are the only state that survives `new_day()` unless they are
daily-loss halts.

---

## 14. Metrics — `backtest.py`

Standard: total return, Sharpe/Sortino (annualised by bar count), max DD,
Calmar, hit rate, expectancy, profit factor, `mfe_capture`,
`exposure_pct`. Trade-level t-stat is reported only when meaningful
(`n ≥ 10`, `cv ≥ 0.15`); the statistically meaningful pooled t-stat across
all OOS trades is computed by `scripts/validate.py` (per-seed t's explode on
near-identical TP exits).

---

## 15. Defaults (`config.py`) — quick map

| group | key values |
|---|---|
| windows | bar 1 s; microprice HL 2 s; flow 10 s; vol 120 s; regime 300 s; response 180 s / H 3 s; replenish 12 s; cal horizon 30 bars |
| weights | imb 1.00 / flow 0.80 / absorption 0.90 / gap 0.70 / pri 0.00 / reversion 0.50 / momentum 0.40 |
| gates | min_edge 0.90; min_edge_z 1.00; max_spread 4 bps; min_depth $5k; stale 750 ms; dry-tape 3 trades/30 bars |
| utility | score_scale 22 bps; cal [0.25, 2.0] ≥30 samples; z 1.645; λ_tail 0.25; margin 0.5 bps |
| exits | TP 20 / SL 11 / stop-slip 0.5 / trail 8→5 / time 60 s; invalidation −3 bps × 3 bars; half-life 45 s |
| execution | taker 4.5 / maker 1.5 / slip 1.0 bps; latency 120 ms; participation cap 0.25 |
| risk | $10k equity; 25 bps/trade; $20k max pos; 5x; daily 2%; DD 8%; 40 trades/h; 5-loss kill; vol target 8 bps |

---

## 16. Barrier geometry (first-passage stop probability) — `barrier.py`

Merged from vacuum_edge v0.5.0 (whose `barrier.py` shipped dangling and
unused — here it is actually wired in: `pipeline.py` computes the column,
`strategy.py` gates entries on it).

Modelling open-trade PnL as a Brownian motion with the calibrated expected
drift μ (in the trade's favour, bps per bar, `e_move_bps / horizon`) and the
realised per-bar vol σ (`rv_bps`), the probability that PnL touches the
adverse stop (−S bps) at least once inside the trade horizon T (bars,
`time_stop_seconds / bar_seconds`) is the one-sided first passage:

```
p_stop = Φ((−μT − S)/(σ√T)) + exp(−2μS/σ²) · Φ((μT − S)/(σ√T))
```

evaluated in log space on the exponential term (no overflow), clipped to
[0, 1].  Deliberately one-sided and conservative: it does NOT assume the
take-profit saves the trade; it only asks whether the adverse excursion
alone reaches the stop inside the horizon.  Edge cases fail closed: S ≤ 0
→ 1, T ≤ 0 → 0, σ = 0 → deterministic, NaN in → NaN out (the gate rejects).

The entry gate (in `strategy.maybe_place_entry`, after the utility gate):

```
p_stop <= max_stop_hit_prob     (default 0.50 — the coin-flip line)
```

i.e. the engine refuses entries whose stop-out probability inside the
horizon is at least 50/50 — the geometric reading of "this stop sits inside
the noise".  Side-symmetric by construction (one stop distance, e_move is
|score|-scaled), so a single `p_stop` column serves both directions.

Measured verdict on the synthetic harness (research/LOG.md v1.1.0): per-trade
NEUTRAL (+0.01 bps ablation delta) — it trims ~10% of entries whose
geometry is noise-dominated without changing per-trade expectancy.  It ships
ON as a risk rail; the synthetic feed never produces the vol explosions
where the gate's value is protective.  Judge it on venue data from the
reported `p_stop` distribution.

`hitting_prob` (scalar) and `stop_hit_prob` (vectorised, `Series` in /
`Series` out) cross-check each other exactly (test-pinned); erfc is taken
from scipy when present, else `math.erfc` element-wise (numpy has no erfc).

---

## 17. Adaptive bracket — `pipeline.py` block 6.5, `strategy.py` (v1.2.0)

The stop/TP are no longer fixed constants. Per bar, from current-bar
features (causal; NaN rv/spread propagate to NaN columns and every gate
fails closed on NaN):

```
horizon  = time_stop_seconds / bar_seconds                       [bars]
stop     = clip( stop_vol_k * rv_bps * sqrt(horizon),             [bps]
                 stop_min_bps, stop_max_bps )
floor    = 2*taker_fee + 2*slippage + spread_bps + min_net_edge    [bps]
tp       = clip( max( rr_target * stop, floor ), tp_min_bps, tp_max_bps )
```

- **stop** scales with the NOISE OVER THE TRADE HORIZON (k·rv·√H), so the
  bracket survives volatility regimes a fixed bracket cannot. Defaults
  reproduce the shipped v1.1.0 bracket at the harness' typical realised
  vol (k=0.5, rv≈2.8, H=60 → stop ≈ 10.9 bps vs the old fixed 11) —
  continuity by construction, adaptivity by design.
- **tp** keeps a stable reward:risk (`rr_target`) AND is floored at the
  *live* round-trip cost + minimum net edge: a TP that cannot pay fees +
  slippage + the spread is not tradeable at any size — the strategy stands
  down with reason `bracket_below_cost` instead of trading a negative-EV
  bracket.
- The bracket is decided at the SIGNAL bar, carried through the pending
  order into the Position (`stop_bps`/`tp_bps` are per-position now), and
  sizing uses THAT stop (the P3 lesson from the user's evolved branch:
  never size off a stale config constant — `strategy.size_usd(stop_bps, ...)`).
- The capture-truncated calibrator clips markouts to the same per-bar
  bracket (`calibration.py` receives the `br_stop/br_tp` Series as clip
  bounds), so `e_move` stays consistent with the bracket actually traded.

---

## 18. Race odds (two-barrier first-passage) — `barrier.py::race_win_prob` (v1.2.0)

The two-sided companion of `p_stop`: the probability that the open-trade
PnL hits **+TP before −STOP** — the two-barrier race — from the same
calibrated drift μ (bps/bar) and realised per-bar vol σ:

```
theta  = 2*mu / sigma^2
ratio  = (1 - exp(-|theta|*stop)) / (1 - exp(-|theta|*(tp+stop)))
p_win  = ratio                    if mu >= 0
p_win  = exp(-|theta|*tp) * ratio  if mu < 0
driftless limit (theta -> 0):  p_win = stop / (tp + stop)
```

All exponentials are of nonpositive arguments (overflow-free by
construction); `expm1` keeps the small-|theta| rows accurate.  Cross-checks
(test-pinned): the driftless limit b/(a+b), the mirror identity
`P(mu; a, b) = 1 - P(-mu; b, a)`, monotonicity in drift/tp/stop, and a
40k-path Monte-Carlo simulation (agreement < 0.002).

**Entry gate** (in `strategy.maybe_place_entry`, after utility + barrier):

```
p_win >= max( min_race_win_prob,                       (default 0.40)
              p_win_driftless + min_race_edge_prob )    (default +0.05)
```

i.e. the calibrated edge must clear BOTH an absolute floor on the race
odds AND a material margin over the driftless geometry stop/(tp+stop) —
"an edge that does not tilt the bracket's race odds is not an edge for
THIS bracket".  NaN fails closed.  Thresholds are first-principles, not
tuned; the ablation row is the honest judge per venue.

**Drift semantics (deliberate conservatism, documented):** `e_move` is the
markout-calibrated expected move over the 30-bar calibration horizon, but
it is spread over the full 60-bar trade horizon (`drift = e_move /
time_stop_bars`).  Alpha decays (`opportunity_half_life_s = 45 s`): the
expected move does NOT compound to 2× over 60 bars, so spreading it
instead of doubling it understates `p_win` and overstates `p_stop` — both
gates run STRICTER than the calibrated odds, never looser.

**Measured verdict on the synthetic harness** (research/LOG.md, v1.2.0):
NEUTRAL — the gate rejects zero trades there (the calibrated drift tilts
the race odds well past the floor on this harness).  It ships ON as a
risk rail, exactly like the barrier gate before it: rails are judged by
robustness under regimes the harness doesn't contain.  Tune
`min_race_edge_prob` per venue from the logged `p_win` distribution.

---

## 19. Mark-to-market risk + soft re-arm — `risk.py` (v1.2.0)

P4 of the user's evolved vacuum_edge branch, ported (it never reached VRC
before) plus one critical review fix:

- **Drawdown sees open PnL:** `VRScalper.step()` feeds the risk manager
  the mark-to-market equity (`realised + open PnL`, worse side of the
  book + slippage) every bar; the drawdown and daily-loss gates measure
  THAT — an open position can no longer bleed far past the limit before
  any close is booked.
- **Consecutive-loss kill switch:** re-arms only on GENUINE recovery —
  equity back to the PRE-STREAK level (`streak_start_equity`, snapshotted
  when the streak starts).  (Review finding: recording the level at the
  moment the halt fires made the switch self-clear on the very next
  mark — `can_trade()` only runs while flat, where equity_mtm == equity,
  so "recovery" was trivially true; the parent branch had the same bug.
  Fixed + test-pinned.)  While flat and halted, equity cannot move, so
  the switch genuinely holds for the REST of the session; `new_day()`
  re-opens it at HALF size (`size_mult = 0.5`), restored by +0.1 per
  winning close.
- **max-drawdown halt stays structural:** it never self-clears — not at
  the day boundary, not via recovery; only `manual_reset()` clears it
  (which also restarts the day baseline, else the daily-loss gate would
  re-halt immediately and the reset would be a silent no-op).
- Daily-loss halts clear at the day boundary (as before), also restoring
  `size_mult = 1.0`.

---

## 20. Honest limitations (read before wiring this anywhere)

1. **All validation numbers come from a synthetic generator built to contain
   the regimes the model trades.** Strong synthetic results are expected and
   are NOT a profit claim. The harness is a regression/robustness tool.
2. Before any capital: replay recorded L2 + trades from the target venue with
   the real fee tier and measured latency, re-run `scripts/validate.py`
   against them, and re-check the ablation table — components that are
   load-bearing here (calibration, utility gate) must re-earn their keep
   there; components that hurt here (PRI) may earn it there.
3. `p_fill = 1` for market orders holds only under the participation cap;
   no maker path is implemented (the `p_fill` slot exists for it).
4. The utility's `E_move` is the *captured-move* expectation at the markout
   horizon; TP/SL truncation makes it an upper-bound-style filter, not an
   exact PnL forecast.
5. Stops are modeled with stop-slippage but without decision latency, and
   the pending-fill bar is marked at its close — a bounded approximation
   documented here rather than hidden in code.
