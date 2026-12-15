# VRC-SCALP — Merged Hypothesis & Design (Stage 1)

## The falsifiable edge statement (G1: mechanism — who pays?)

Three micro-structure mechanisms pay the scalper, each with a named loser:

H1 — **Transmission (informed aggression).** When aggressive taker flow moves
price, the followers (momentum chasers who cross the spread late) pay. Signal:
signed flow * conditionally on measured response-transfer beta being high.
If beta is low the same flow is NOT tradeable (see H2).

H2 — **Absorption (failed aggression).** When heavy aggression fails to move
price over a window, late aggressors pay (their market orders are absorbed by
a patient counterparty and price reverts). Signal: high |windowed flow| with
low realized response over the same window, faded.

H3 — **Vacuum with no replenishment (liquidity migration).** When the book
ahead is thin *and stays thin* (low replenishment rate), price travels through
the hole; stop-outs on the wrong side pay. A thin book that replenishes fast
is a false vacuum (MRC Pattern D) and must NOT be traded.

All three require: costs (2x taker + 2x slip + spread) < conservative expected
move, measured in the SAME units, with uncertainty penalty — else NO_TRADE.

Failure conditions (how the hypothesis dies): if the ablation shows removing
the response-beta conditioning, the resilience conditioning, or the utility
gate does not reduce OOS net expectancy, the merge added complexity without
edge and the simple vacuum_edge score is preferable. If sign-flipped scores
still profit, the synthetic harness is rewarding noise (harness failure).

## Architecture (logical responsibilities, one module each)

```
vrc_scalp/
  config.py        all thresholds (frozen dataclasses) — single source of truth
  data.py          loaders + adversarial synthetic feed (regimes, replenishment,
                   stale quotes, crossed books, dry trade windows, blow-outs)
  validity.py      data-integrity gate: stale / crossed / dry / gap -> data_valid
  microprice.py    microprice, imbalance, EWMA drift (unchanged core)
  features.py      volume-weighted anchor, windowed absorption, intensity, OFI-lite
  response.py      response-transfer beta: rolling causal regression of next-window
                   displacement on signed flow (+ SE, acceleration)
  liquidity.py     vectorized L2 depth bands + replenishment/resilience score +
                   effective (resilience-conditioned) vacuum gap
  pressure.py      PRI: normalized pressure / normalized resistance, per side
  regime.py        Kaufman ER + vol/spread ratios (soft trend score)
  state.py         market-state machine (10 states) with dwell hysteresis +
                   empirical transition matrix (Laplace-smoothed, causal)
  edge.py          edge score v2 (terms conditioned on beta/resilience/PRI/state)
  calibration.py   markout recorder at 5/15/60 s + rolling calibration ratio
  utility.py       action-conditioned robust utility (LONG/SHORT/NO_TRADE),
                   fill probability, uncertainty + tail penalties, LCB > 0
  risk.py          sizing, vol targeting, kill switches (authoritative)
  strategy.py      lifecycle: entry needs utility>margin & LCB>0; exits priority
                   stop > trail > TP > utility-invalidation > time > edge-flip
  backtest.py      event-driven, latency shift on execution columns, metrics
  baselines.py     momentum-only / reversion-only / random / no-trade (same risk)
  demo.py          end-to-end run with decision explanations
  validate.py      multi-seed OOS, cost/latency stress, sensitivity, ablation,
                   baselines, sign-flip permutation test
  tests/           causality + invariants (port of vacuum_edge + new ones)
```

## Key math (new vs vacuum_edge)

1. Response transfer beta (MRC 22.5 made concrete, causal):
   per bar t: x_t = flow_norm_t in [-1,1], y_t = fwd displacement
   ret_bps(t, t+H). Rolling window W: beta_hat = Cov(x,y)/Var(x) (EWMA or
   rolling), beta_eff = clip(beta/beta_ref, 0, 2); SE from regression resid.
   Flow term becomes flow * beta_eff / beta_ref-normalized, so flow speaks
   loudly only when the market currently pays for aggression with price.
   beta_eff < threshold && |flow| high && |ret over window| low -> absorption
   episode term strengthens (H2). Both use the SAME beta — no double counting:
   transmission term and absorption term are complementary by construction
   (absorption = flow * (1 - beta_eff_norm) * no-move damping).

2. Resilience (MRC 22.6 made concrete):
   track depth at touch D_t and its rolling median D*; after a consumption
   event (drop > c within k bars), replenishment rate r = (D_now - D_min)/
   (D_pre - D_min + eps) over the next m bars; resilience = EWMA(r) in [0,1].
   effective_gap = gap * (1 - resilience * gap_positive_part) — a positive
   (upward) vacuum survives only if the hole does not refill.

3. PRI (MRC 22.4): pressure_side = EWMA(|signed flow| side-split) normalized
   by rolling gross; resistance_side = opposing effective depth * persistence.
   PRI in [-.. ] used ONLY as a bounded term w_pri * tanh(PRI_buy - PRI_sell).

4. State machine (MRC s.7): deterministic rules over (flow, beta, absorption,
   resilience, ER, vol_ratio), dwell >= min_bars before leaving a state;
   transition matrix from trailing counts (last N bars, Laplace +1);
   UNKNOWN when data_valid=False. States modulate:
   - reversion/momentum gating (replaces bare trend_score flip),
   - utility modifier (e.g. FRAGILE_LIQUIDITY -> utility haircut 25%),
   - dashboard explanation string.

5. Robust utility (MRC s.24 concrete): for action a in {LONG, SHORT}:
   E_move_bps = cal_ratio * score_scale * |score|, where score_scale is the
   config prior (median MFE per score unit) and cal_ratio is the bounded
   causal markout calibration (clip [0.25, 2.0], EWMA half-life ~30 trades,
   decays toward 1.0 without samples).
   costs_bps = 2*taker + 2*slip (+ stop slippage allowance).
   p_fill = clip(depth_usd / (size_usd * impact_mult), 0.55, 1.0) — honest for
   small-vs-book sizes; sizes are risk-derived so this stays ~1 unless the
   book is thin (then data gates fire first anyway).
   U(a) = p_fill * (E_move - costs) - (1-p_fill)*miss_cost
          - lambda_u * SE_move - lambda_t * tail_bps
   LCB(a) = U(a) - z95 * SE_total.  Enter iff LCB > utility_margin (>0).

6. Utility-invalidation exit (MRC 32.2): while in position, recompute U for
   the position side each bar; if U < invalidation_threshold for
   `invalidation_confirm` consecutive bars -> exit "opportunity_gone".
   Cannot trigger before stop/trail (fixed priority preserved).

## Cost model locked (pre-backtest)
taker 4.5 / maker 1.5 / slip 1.0 bps per side, latency 120 ms, fill_ratio
0.85 (passive). Stress: 1.5x costs, +1 bar latency (G9). Trial ledger: every
validate.py variant recorded in research/LOG.md with seed counts.

## Gates for this build (from scalp-research-orchestrator)
G1 mechanism above; G2 E_move >= 2x cost at entry by construction;
G3 >= 300 OOS trades across seeds (aggregate); G5-G9 via validate.py; G10
causality/parity via tests. Honest reporting: synthetic numbers are
regression-harness results, NOT profit claims (printed on every report).
