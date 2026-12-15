# VRC-SCALP Research Log

VRC = Vacuum Response Control — merge of **Vacuum Edge** (working implementation)
and **MRC-SCALP v1.0/v1.1/v1.2** (specification document). Target: a *stronger,
honester* futures-scalping edge the user's agent can bolt onto their engine
(Bitunix, shadow -> paper first).

## 2025-12-01 — Stage 0: artifact audit

### Artifact A: vacuum_edge (Python, numpy+pandas, tested, runs on synthetic feed)
Strengths:
- Six economically distinct, normalized pressure terms; regime gating makes
  reversion/momentum mutually exclusive (kills buy-breakout-sell-same-bar bug).
- Cost gate *concept* lives inside the edge; adverse fills both legs; intrabar
  stop checks on executable side; latency shift on ALL execution columns;
  mark-to-market equity; kill switches (daily loss / max DD / consecutive
  losses); one position at a time; fixed exit priority.
- Causality test (truncate future -> past unchanged); t-stat reliability flag.

Real bugs / weaknesses found (each is addressed in VRC):
- W1 `expected_bps = |score| * tp / min_edge` makes the "cost gate" nearly
  vacuous: any tradeable score implies expected == TP >= cost by construction.
  A fixed threshold dressed up as a utility decision.
- W2 Anchor is *count*-weighted bar-last-price, not volume-weighted (misnamed
  VWAP). Weakens stretch/reversion quality.
- W3 Absorption uses a single-bar return to damp flow -> noisy; the correct
  notion is "aggression over a window that failed to move price over the same
  window" (MRC Pattern B). Also no uncertainty attached.
- W4 Flow term is static: ignores whether pressure currently *transmits* into
  price (MRC's core thesis: pressure-to-price response transfer, beta).
- W5 Liquidity gap is a snapshot: a thin book that replenishes in 200 ms is not
  a vacuum (MRC Pattern D "false recovery"); no replenishment/resilience model.
- W6 No pressure-vs-resistance structure: PRI (MRC 22.4) missing.
- W7 Regime is instantaneous with no persistence/dwell -> flip-flop risk; no
  state machine (absorption/exhaustion/control), no transition probabilities.
- W8 Confidence = naive sign agreement; never calibrated against outcomes.
- W9 No data-validity gating mid-stream: zero-trade windows silently give
  flow=0, absorption=0 (valid-looking numbers from invalid data). MRC 14:
  "No feature may silently return a valid-looking numerical value when its
  input data is invalid."
- W10 `from_l2` is a Python groupby loop per L2 timestamp — unusable at real
  tick rates.
- W11 No baselines (random / momentum-only / no-trade), no ablation, no
  sign-flip test; validation cannot say what each component adds.
- W12 Fixed TP/SL independent of realized conditions; no opportunity-expiry /
  utility-invalidation exit (MRC 28.2, 32.2).
- W13 Stop fills exactly at stop level (no stop slippage) — mildly optimistic.

### Artifact B: MRC-SCALP v1.0-1.2 (spec only, 2966 lines, no implementation)
Strengths (ideas to adopt):
- Core thesis: optimize *action-conditioned net utility*, not directional
  accuracy; NO_TRADE always valid (v1.0 s.1).
- Pressure/Resistance Index (s.4/22.4); response-transfer coefficient with
  acceleration/deceleration (s.5/22.5); liquidity resilience = replenishment
  after consumption (s.6/22.6); market-state machine + transition probs (s.7);
  fill probability, conditional return, adverse selection, uncertainty kept
  separate (s.23); robust utility with uncertainty + tail penalties and a
  positive *conservative lower bound* requirement (s.24/36.1); decision
  hysteresis + opportunity expiration (s.32.1/32.2); markout-based learning
  and calibration (s.13); data-integrity gating -> NO_TRADE (s.14); baselines
  + ablation + multiple-testing honesty (s.29/34); shadow->paper rollout,
  existing risk manager stays authoritative (s.30/31).
Weaknesses (why it cannot ship as-is):
- No code, no formulas for half the components (PRI normalization, resilience
  score, utility constants all unspecified) — spec theater; 50+ modules is
  months of work with huge overfit/latency risk; contradicts its own "keep it
  simple" rules (Hawkes/HMM/GBM proposals vs "lightweight deterministic
  models first").

### Merge strategy (what VRC-SCALP is)
Backbone = vacuum_edge (proven event pipeline, backtester, risk stack).
Brain upgrade = MRC ideas made concrete and lightweight:
1. Response transfer beta (rolling causal regression, uncertainty) conditions
   the flow term (W4) — "flow counts only when it moves price".
2. Windowed absorption replaces single-bar damping (W3) — MRC Pattern B.
3. Liquidity resilience conditions the vacuum gap (W5) — false-recovery trap.
4. PRI as an extra explainable term (W6).
5. State machine with dwell + empirical transition matrix (W7) replaces bare
   regime flags as the gate for reversion/momentum and utility modifiers.
6. Action-conditioned robust utility replaces min_edge + fake cost gate (W1):
   enter only if p_fill * (calibrated E[move] - costs) - penalties > margin AND
   lower confidence bound > 0. E[move] is markout-calibrated (W8) with bounded
   causal adaptation.
7. Data-validity gating -> NO_TRADE (W9), vectorized L2 (W10).
8. Baselines + ablation + sign-flip in validate.py (W11).
9. Utility-invalidation + opportunity-expiry exits (W12); stop slippage (W13).

Cost model (locked before any backtest): taker 4.5 bps/side, maker 1.5,
slippage 1.0 bps/side, latency 120 ms, conservative fill_ratio 0.85 for
passive fills; stress at 1.5x costs (G9) and +1 bar latency. Trial ledger:
every variant run is logged below (count needed for deflated-Sharpe honesty).
Holdout: validation seeds 1000-1019 (disjoint from any tuning seeds <1000).
Synthetic feed is a REGRESSION harness, not a profit claim (stated in report).

Decision after audit: build VRC-SCALP as one dependency-light package; every
new component must earn its place via ablation or it is flagged removable.

## 2025-12-01 — Stages 2-4: build + gauntlet (all numbers below are
## SYNTHETIC-HARNESS regression results, NOT profit claims)

Build loop (bugs found and fixed during construction, each with its test):
- beta_eff saturated at the absolute beta_ref (harness coupling stronger than
  the guess) -> adaptive normalisation vs rolling median of beta+ (venue-free).
- cal_ratio pinned at its 2.0 ceiling: raw 30 s markouts (~55 bps) inflate
  E_move for a bracket-exited scalper -> capture-truncated markout
  (clip to [-stop, +tp]) as the calibration target.
- u_long = -inf on any score<=0 made utility_gone exits fire on noise ->
  smooth adverse-move term + separate hold_long/hold_short (entry costs are
  sunk for an open position; MRC 28.2).
- stale-quote injection did not create *gaps in quote arrivals* (only stale
  prices) so the validity gate never fired -> real gaps: quote rows dropped,
  continuous bar grid with age-from-last-real-quote; dry windows lengthened
  (35-60 s) so the dry-tape check actually triggers.
- participation cap was only checked at decision time -> re-checked at fill
  (book may thin between decision and fill).
- validate.py verdict logic was inverted (fixed: ablated-minus-base semantics).

Final gauntlet (seeds 1000-1029 = untouched OOS holdout; every trial logged
in LEDGER.json, 33 trials):

base (30 seeds x 3600 s): mean +0.19%/h, median +0.20%, worst -0.19%,
  80% positive, ~13 trades/seed, pooled 376 trades, +9.91 bps/trade,
  pooled t = 20.87.  [G3 PASS: >= 300 OOS trades]
friction: net/trade 9.66 -> 9.30 bps at 3 bps slippage; 4.28 at 7.5 bps
  taker fees; 9.4-11.0 across 120 ms - 2.4 s latency (pending-entry cancel
  on signal flip turns latency into a confirmation filter — honest effect);
  costs x1.5 -> +5.17 bps still positive.  [G9 PASS]
sensitivity: min_edge x0.85-x1.30 -> 9.1-10.9 bps; tp/sl x0.9-x1.4 ->
  8.4-15.0 bps. Smooth plateau, no cliff.  [G6 PASS]
ablation (net/trade vs base):
  - calibration: -8.02 bps  -> EARNS KEEP (most load-bearing component)
  - resilience conditioning: -3.61 bps -> EARNS KEEP
  - utility gate: -0.41 bps -> EARNS KEEP
  - response-beta: -0.09 bps -> weakly EARNS KEEP (also halves trade count:
    it is a quality-over-quantity filter)
  - state haircuts: +0.01 -> neutral on this harness (depth gate binds before
    the haircut does); kept for observability + real-book fragility
  - PRI: +0.00 (already disabled, w_pri = 0.00 — earlier ablation at w_pri
    0.30 showed +2.68 = HURTS -> disabled; module kept for per-venue research)
  - invalidation exits: +0.24 bps -> slightly negative on this harness; kept
    deliberately as tail insurance (MRC 32.2) — worst seed degrades from
    -0.19% to -0.26% without it; documented, disable via flag.
baselines (same machinery, same risk budget):
  momentum-only +0.44 bps (t 0.3), reversion-only 0 trades (blocked by the
  machinery), random -16.10 bps (t -3.7), no-trade flat.
  VRC +9.91 bps vs those = the merged signal carries the edge.
  [G8 PASS: sign-flipped score -> 0 trades, does not profit; random baseline
  covers the noise-loses case with t -3.66]

Decision: package as v1.0.0 for shadow-mode handoff. Honest caveats printed
on every report: synthetic harness, not a profit claim; replay recorded
venue data and re-run the same gauntlet before any capital decision.

## 2025-12-01 — Stage 5: error-proofing
All 16 invariant tests green (tests/test_invariants.py):
causality (features + calibration), determinism, boundedness, utility sanity,
cost gate, stop bound, participation cap (decision + fill), kill switches,
halt persistence across day boundary, one position, stale/dry data blocks
trading, UNKNOWN state on invalid data, dwell hysteresis, calibration
causality. Parity: backtest and shadow use the same code path (frame +
VRScalper.run); the latency model lives in the strategy, not the backtester.

## 2025-12-03 — v1.1.0 merge: vacuum_edge v0.5.0 folded in

### What v0.5.0 actually was (byte-level audit first)

`vacuum_edge_v0.5.0.zip` was diffed tree-by-tree against the unified
vacuum_edge v0.2.0 package this engine's ancestor shipped as. Exactly two
changes, nothing else:

1. **NEW FILE `vacuum_edge/barrier.py`** (22 lines) — Brownian one-sided
   first-passage probability `hitting_prob(drift, vol, distance, T)`, log-space
   evaluation of the exponential term. Audit result: **the file was never
   imported anywhere** — no reference in strategy/edge/backtest/live/pipeline
   (grep-verified). It shipped as a dangling, unused module: math present,
   decision effect zero.
2. **`live.py::force_exit`** — signature extended with optional operator
   `fee_bps` / `slippage_bps` overrides (entry leg keeps the configured taker
   fee, exit leg takes the override). Audit result: correct and useful; the
   `p` reference in the diff was in scope (`p = s.pos`); NaN-guards present.

Everything else in the v0.5.0 tree is byte-identical to v0.2.0 (docs, tests,
research artifacts included). The version bump was the dangling file + the
force_exit signature.

### Merge decisions

- **barrier.py: WIRE IT IN, don't just carry the file.** Carrying a dangling
  module would have reproduced the exact weakness being merged. Integration:
  `stop_hit_prob` (vectorised, Series in/out, scipy-erfc fast path with a
  numpy+pandas-only fallback) computes `p_stop` = P(open-trade PnL touches
  the adverse stop inside the trade horizon) from the calibrated drift
  (`e_move_bps / horizon`) and realised per-bar vol (`rv_bps`), side-symmetric
  by construction. `pipeline.build_decision_frame` emits the column;
  `strategy.maybe_place_entry` gates on `p_stop <= max_stop_hit_prob` AFTER
  the utility gate, fail-closed on NaN. Threshold: the coin-flip line (0.50)
  chosen from first principles ("refuse stops that are at least 50/50 inside
  the horizon"), NOT tuned on OOS; the ablation row is the honest judge.
- **force_exit overrides: PORT** to the VRC live adapter with identical
  semantics (operator exit-leg fee/slippage overrides, entry leg = config).
- **Live adapter: BUILD IT FOR VRC.** VRC v1.0.0 had no live adapter at all
  (INTEGRATION.md told hosts to "mirror strategy.run's logic" — exactly the
  parity hazard class). The v0.5.0 adapter could not be reused as-is (it is
  coupled to Vacuum Edge's VacuumScalper interface and 1-bar shift latency),
  so `vrc_scalp/live.py` was written against VRC's pending-order latency
  model. Enabler refactor: `VRScalper.run()` split into `step(d, i)` (the old
  loop body, verbatim order of operations) so backtest and live drive the
  IDENTICAL per-bar code path — parity by construction.
- **NEW `report_exit(ts, price, reason)`** — the v0.5.0 adapter (and every
  ancestor) had no way to tell the engine an exchange stop filled intrabar;
  the internal position would linger until bar close (phantom position,
  wrong cooldown bookkeeping). Fixed: closes at the actual fill, fees still
  charged (real), slippage not (already inside the fill price).
- **NaN size guard** added in `maybe_place_entry` (P8 bug class: a non-finite
  size must never become a phantom position; frame dropna makes it
  unreachable today, the guard makes it stay unreachable).

### Bugs found and fixed during the merge (this session)

| id | finding | fix |
|---|---|---|
| V1 | `self._frame` method/attribute name collision in the first live.py draft (attribute init shadowed the method -> TypeError on first poll) | cache renamed `_cached_frame` |
| V2 | first poll() mapping returned only the FIRST exit of a multi-bar catch-up, hiding a re-entry from the host | last actionable event wins (exit/fill tracked in decision order, trades paired by index) |
| V3 | `Position.confidence` attribute used in a poll branch (does not exist on VRC's Position) | read `confidence` from the frame row |
| V4 | `report_exit` read `stop_bps`/`tp_bps` keys from the trade record (VRC records do not carry them) | read from config, like every other Decision |
| V5 | tests initially asserted barrier rejections on a specific seed — but the utility gate fires first there (order-dependent expectation) | the gate is tested directly: threshold pinned to 0 rejects every candidate, 0 trades, reason logged; default run unchanged |
| V6 | per-event polling in the parity test made it O(events x buffer) = minutes; the rebuild is O(buffer) | tests poll on a coarse cadence (same bars, same order, same data -> exact parity preserved, 1/N cost); documented in the test helper |

### Validation (v1.1.0, OOS seeds 1000-1019 / 1000-1007, same cost model)

- base, 20 seeds: 225 trades, pooled net +9.93 bps, t 16.62, 80% seeds
  positive, hit 0.73 (vs v1.0.0's 30-seed +9.91: per-trade expectancy
  unchanged).
- friction (8 seeds): slippage 1/2/3 -> +9.65/+8.66/+9.30 bps; taker fee
  4.5/6.0/7.5 -> +9.65/+7.10/+4.28; latency 120/600/1200/2400 ms ->
  +9.65/+9.65/+9.36/+10.97 (pending-order latency bites via trade count,
  net stays positive); costs x1.5 -> +5.17. All rows net-positive.
- sensitivity: min_edge x0.85-1.30 -> +9.37..+10.93; tp/sl x0.9-1.4 ->
  +8.32..+15.02. Plateau, no cliff.
- ablation (8 seeds): resilience -2.75 -> EARNS KEEP; calibration -8.00 ->
  EARNS KEEP; utility gate -0.41 -> EARNS KEEP; **barrier gate +0.01 ->
  NEUTRAL** (per-trade expectancy unchanged, ~10% fewer entries — the vetoed
  trades are noise-dominated but near-average on this harness); state
  haircuts +0.01 neutral (kept for real-book fragility observability);
  response-beta +0.29 / invalidation +0.24 on 8 noisy seeds (v1.0.0's 30-seed
  rows showed -0.09 / +0.24; both kept: response-beta is quality-over-
  quantity, invalidation is documented tail insurance).
- baselines (8 seeds): momentum +0.60 (t 0.4 = noise), reversion 0 trades,
  random -16.10 (t -3.7), no-trade flat. [G8 PASS] sign-flip: does not profit.

### Barrier ship decision (honest)

The synthetic harness cannot exercise the gate's protective value (its vol
regimes never explode beyond ~3.5 bps/s; the stop at 11 bps over a 60 s
horizon is borderline-noise by construction, so the gate trims near-average
trades rather than disasters). Verdict: NEUTRAL per-trade -> kept ON at the
coin-flip line as a risk rail (risk rails are judged by robustness under
regimes the harness doesn't contain, not by expectancy on regimes it does).
Flag `use_barrier_gate=False` disables it in one line; tune
`max_stop_hit_prob` per venue from the logged `p_stop` distribution.

### Tests

24 green (16 inherited re-verified after the run->step refactor + 8 new:
barrier boundedness/monotonicity/closed-form cross-check, barrier gate veto,
barrier causality, LIVE PARITY (bar-for-bar identical trades vs backtest),
poll semantics, report_fill/report_exit, force_exit operator overrides,
force_exit defaults). Parity now has two pins: the shared `step()` code path
(by construction) and a permanent regression test (by enforcement).

## 2026-12-03 — v1.2.0: strengthen + subagent test + final release

### Audit: what the user's uploads still had that VRC lacked
Byte-level re-audit of the full upload tree against shipped VRC v1.1.0:

- `strategy 2.py` + `vacuum_edge 2.zip` (the evolved branch) were merged into
  the UNIFIED branch (v0.2.0, MERGE_REPORT.md there). Of that branch's P-fix
  set, v1.1.0 had already absorbed P2 (intrabar OHLC stop checks) via its
  own rewrite — but two fixes NEVER reached VRC:
  **P3 adaptive bracket** (stop scaled to realised vol, TP floored at live
  round-trip costs + min net edge, sizing off the stop that will actually
  be placed) and **P4 mark-to-market risk** (drawdown/daily-loss gates must
  see open PnL; soft kill-switch re-arm on genuine recovery). The unified
  branch's risk.py carries both; VRC v1.1.0's risk.py carried neither.
- `vacuum_edge_v0.5.0.zip` (barrier.py + force_exit + live adapter): fully
  merged in v1.1.0.
- Therefore v1.2.0 = close the P3/P4 gap from the user's own lineage, plus
  one new innovation of ours (the race-odds gate) that the merged barrier
  machinery made possible:
  1. **adaptive bracket** (P3 ported, now calibrated: the capture-truncated
     calibrator clips to the per-bar bracket; sizing uses the bracket's own
     stop at decision AND fill),
  2. **race-odds gate** (closed-form two-barrier first-passage `p_win`;
     entry requires the calibrated edge to clear BOTH an absolute floor and
     a margin over the driftless stop/(tp+stop) geometry),
  3. **MTM risk + genuine-recovery re-arm** (P4 ported, plus the critical
     same-bar self-clear bug found by review — see bugs below).

### Design decisions (each first-principles, not tuning; the ablation row judges)

1. **Adaptive bracket, continuity by construction**: stop = scaled to the NOISE
   over the trade horizon, `k*rv*sqrt(H)` with k=0.5, At the harness'
   typical rv~2.8, H=60 -> stop ~10.9 bps vs the old fixed 11 — so default
   reproduces v1.1.0's bracket, adaptivity by design. TP = max(rr*stop,
   [bps], live round-trip cost + min net edge) clamped — the fixed constants
   never pay. a TP that cannot pay costs. is rejected (`bracket_below_cost`).
   Sizing uses the bracket's own stop (P3 lesson) at decision AND fill.
2. **Race gate**: closed-form two-barrier first-passage `race_win_prob`
   (theta = 2*mu/sigma^2; expm1 of nonpositive args only -> overflow-free;
   driftless limit b/(a+b); mirror identity test-pinned; 40k-path MC
   cross-check agreement < 0.002). Entry requires p_win >= max(0.40,
   p_win_driftless + 0.05) — "the edge must move the odds for THIS
   bracket". Thresholds are first-principles, NOT tuned on OOS.
   Drift semantics documented as deliberate conservatism: the 30-bar
   calibrated e_move is spread over the 60-bar trade horizon (alpha decays,
   it does not compound) -> p_win understated, p_stop overstated, both
   gates run STRICTER, never looser.
3. **MTM risk (P4 port)**: mark_equity every bar; drawdown/daily-loss see
   open PnL; consecutive-loss kill switch re-arms only on PRE-STREAK
   recovery (see bugs below), re-opens at half size at the day boundary;
   max-drawdown halt stays manual-only.

### Bugs found and fixed during this build (each with its test)

| id | finding | fix |
|---|---|---|
| U1 | v1.1.0's test_barrier_gate_is_causal compared `full` against `full` (self-comparison tautology — the causality proof was vacuous) | now genuinely compares full vs truncated frame; extended to p_win/br_* columns |
| U2 | manual_reset did not reset the day baseline -> the daily-loss gate re-halted on the next check (operator reset was a silent no-op) | manual_reset restarts peak AND day baseline from the current mark |
| U3 | [subagent review, CRITICAL] maybe_rearm compared against halt_equity captured while flat (equity_mtm == equity there) -> the consecutive-loss kill switch self-cleared on the very next mark; observed 0/200 bars halted — a bug the parent branch shipped too | streak_start_equity snapshotted at the streak's first loss; re-arm requires full pre-streak recovery; holds for the rest of the session, new_day re-opens at half size; test-pinned both directions |
| U4 | [subagent review] live poll() reported fill-bar p_stop/p_win as "entry odds" (admission used the decision bar) | Decision reports the position's admission-time p_win_entry/p_stop_entry |
| U5 | [subagent review] force_exit's Decision omitted stop_bps/tp_bps | returns the per-position bracket |
| U6 | [subagent review] validate.py treated time_stop_seconds/min_edge as strategy-only while v1.2.0 makes them frame-affecting (latent stale-frame cache -> fake flat plateaus) | removed from _STRATEGY_ONLY_FIELDS |
| U7 | race u/w divide emitted a RuntimeWarning on theta->0 rows (0/0 replaced by where) | wrapped in np.errstate |

### Validation (v1.2.0 FINAL, post-fix, fresh OOS holdout seeds 2000+ —
### never used in any prior session; logs: research/v120_final_*.log)

- base, 30 seeds x 3600 s: mean +0.09%/h, median +0.07%, worst -0.30%,
  73% seeds positive, ~12 trades/seed, pooled 364 OOS trades,
  +5.36 bps/trade, pooled t = 13.08.  [G3 PASS]
- friction (8x1800): slippage 1/2/3 -> +8.40/+9.55/+8.96 bps; taker
  4.5/6.0/7.5 -> +8.40/+6.66/+5.66; latency 120ms-2.4s -> +8.40..+10.82;
  costs x1.5 -> +7.22.  [G9 PASS]
- sensitivity: min_edge x0.85-1.30 -> 8.66-8.70; stop_vol_k x0.75-1.50 ->
  7.30-10.83; rr_target 1.4-2.2 -> 6.88-10.89; race margin 0.02-0.10 ->
  flat (gate never binds here). Plateau, no cliff.
- ablation (8x1800): calibration -6.36, utility gate -0.89, resilience
  -0.58 -> EARN KEEP; response-beta -0.01, PRI 0, state 0, barrier 0,
  race 0 -> neutral rails (race rejects 0 trades on this harness —
  the calibrated drift tilts the odds well past the floor); invalidation
  +0.31 (kept: documented tail insurance, worst seed degrades without it);
  **adaptive bracket +3.53** — see the honest discussion below.
- baselines: momentum +2.37 (t 1.32, noise), reversion 0 trades, random
  -5.83 (t -2.24), no-trade flat. Sign-flip: 0 trades, does not profit.
- trials logged: 137+ (research/LEDGER.json).

### Adaptive-bracket ship decision (honest)

The ablation says the FIXED 11/20 constants beat the adaptive bracket on
per-trade net on this harness (+11.92 vs +8.40 bps). Read in context:

- the fixed constants were themselves CHOSEN on this harness' vol level
  in earlier sessions — a harness-tuned constant beating adaptivity ON
  THE SAME HARNESS is expected, not evidence against adaptivity;
- the bracket buys consistency: 100% vs 88% positive seeds, hit 0.98 vs
  0.91, worst +0.01% vs -0.01%, smaller drawdowns — exactly what an
  autonomous scalper wants in vol regimes this generator does not emit;
- real venues have genuine vol regime shifts; a fixed 11 bps stop cannot
  survive a 3x vol spike without either instant stop-outs or stale risk.

Decision: adaptive bracket ships ON. `adaptive_bracket=False` restores
the fixed fallback in one line. Judge on venue replay, re-run the
ablation row there — that is the whole point of the row.

Decision: package as v1.2.0 FINAL for the user's scalping engine (shadow
-> paper first; backtest success never guarantees live profit).

## 2026-12-03 — v1.3.0 REAL-DATA session (weakness hunt on real venues)

- Replayed recorded Binance USDT-M archives (bookTicker + aggTrades) through
  the exact backtest code path: 4 BTC days (2023-06-05/06/07 + 2024-04-01),
  ETH/SOL/DOGE/1000PEPE 2024-04-01, 250ms quote density (= REST polling rate).
  Full report: research/REALDATA.md.  Bugs found on real data and fixed:
  W1 dead imbalance term (synthetic-scale tanh zeroed the best real predictor,
  IC +0.10..+0.21); W2 mean-reversion was an anti-edge (real stretch IC
  positive, composite score IC NEGATIVE on real data); W3 momentum muted by
  the slow ER gate; W4 amplitude constants synthetic-scaled (score_scale 22→4,
  min_edge 0.90→0.65, cal_max 2→5.5); W5 verdict: taker scalping cannot pay
  VIP0 costs on majors at REST-rate L1 data (best moments +0.4..+4.4 bps vs
  10 bps round trip) → shipped entry_mode=maker with an honest
  adverse-selection fill model; W6 Binance aggTrades weight-20 IP ban
  (live runner now respects it; live feed = Bybit v5 linear); W7 kill switch
  verified on real data (halts after exactly 5 straight losses).
- Tests: 36 passing (3 updated for the honest fee model, 3 new: scale-free
  imbalance, maker fill model, taker+maker determinism).
- Paper-live shipped and running: $10k paper, Bybit BTCUSDT perp, honest +
  exectest profiles, self-healing, full TP/SL bracket lifecycle, live
  dashboard (equity, positions, gate rejections, calibration, trades).
- Honest position: the engine now stands down correctly on real majors
  unless the venue's economics (fees/feed/dislocation) clear the measured
  bar. Paper-shadow continues; backtest success never guarantees live profit.

## 2026-12-04 — v1.6.0 SECOND AUTOPSY session (all live losses, re-measured)

- Autopsied ALL 66 closed live trades across the v1.3.0-v1.5.0 sessions
  (-550 bps net, -$449) against a live-measured noise distribution (75 s
  top-of-book sample, 130 quotes). Full report: AUTOPSY_v160.md.
- Live-measured microstructure noise (the smoking gun): BTC 60 s |mid
  move| p50 ~14 / p90 16-21 bps vs the traded bracket STOP 8 / TP 14.4
  (0.5σ of horizon noise). 12/12 stop-outs fired at exactly the 8 bps
  floor on pure noise; trail exits averaged +2.79 GROSS but -4.71 NET
  (sub-breakeven trail floor); the loss leg paid 2x the win leg (7.5-8 vs
  4.0 bps round trip).
- Fixes shipped (each mapped to a measured finding): stop_vol_k 0.5->0.9
  + stop_min 8->12 + rr 1.8->1.5 + tp_min 14->16 (EV sweep on the measured
  noise puts the new geometry on the optimum ridge; the old models at
  -7..-8 bps/trade and the live sessions delivered -8.33); trail arms at
  max(8, 0.55*TP) with a FEE-BREAKEVEN FLOOR; BracketFeedback min_n 10->6
  / hi 0.55->0.48 / up x1.25 (the v1.5.0 controller never fired: 4 stops
  in 8 trades = 50% < 55%); MAKER-FIRST signal exits (3 s window, strict
  trade-through, taker fallback; stop_loss never waits); admission-time
  engine_enter audit (the fill-bar score made entries look anti-aligned);
  forensic CSV columns (mfe/e_move/bracket/race odds; CSV rotates on
  header change, old eras preserved).
- Verified live: 4 engines restarted on v1.6.0; first trades carry the
  new bracket (stop 19.6 / TP 29.4 live) and the forensic columns; the
  first maker-first exit filled as maker at the touch (net -7.54 vs
  -12.3 taker-equivalent). The honest profile still stands down when
  e_move < cost — in the current ultra-quiet regime the sweep says NO
  geometry is positive at e_move~5, which is exactly what the honest
  gates encode.
