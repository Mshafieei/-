# VRC-SCALP — Vacuum Response Control

**v1.8.0 — FOURTH AUTOPSY edition:** all 101 closed trades of the v1.6.0/v1.7.0
live session (−$438.83, WR 18.8%, worst streak 14) were forensically autopsied
(`realdata/out/AUTOPSY_v180.md`), every fix was COUNTERFACTUALLY VALIDATED on
the same 101 trades before shipping (stacked: −$439 → −$99…−$180), and the
first live v1.8.0 trade already proved the headline mechanism (a would-be −24.8
bps stop-out converted into a −$0.0001 breakeven scratch by the ratchet):

- **E-1 tape-drift gate** (engine): block entries against a ≥12 bps/90 s drift
  (+$84.06 counterfactual; LONG-into-slide won 11.8% vs SHORT 26.0%).
- **E-2 cadence governor** (engine): min 100 s between executed entries
  (+$132.91; rapid re-entries averaged −5.52/trade vs −3.14).
- **E-3 flow-confluence gate** (engine): block entries when the smoothed
  signed-aggressor imbalance < −0.30 against (56% of stopped trades were never
  in profit — stepping in front of one-sided aggression).
- **E-4 escalating stand-down latch** (engine): 1/2/3/4/5+ consecutive REAL
  stops park the engine's entry path 60/120/300/600/900 s (`standdown_armed`);
  ratcheted/protected scratches are neutral.
- **E-5 p_stop admission gate** for the diagnostic profile too (0.55; the
  worst streak was admitted at the model's own p_stop 0.86).
- **X-1 breakeven ratchet** (runner, host bracket): MFE ≥ 10 bps → stop to
  entry+8 bps (+$34.39; a profit shown is never fully given back).
- **X-2 30 s thesis-dead scratch** (runner): not +2 bps by 30 s → taker exit
  (+$57.78; dead-on-arrival trades bled to full stops).
- **X-3 exit urgency** (runner): signal exits on a not-clearly-profitable
  position go taker immediately (maker-window fallbacks were 11 losers / 1
  winner — the window is adversely selected on losers).
- **B-1..B-3 hardening**: heartbeat audit every 60 s + reopen-on-error log
  writes; widened forensic metadata match (misses audited, never silent);
  rotation-aware EV-oracle seeding (a CSV header change no longer forgets the
  realized evidence); three new forensic CSV columns (`drift_bps_entry`,
  `flow_imb_entry`, `entry_gap_s`).

**v1.6.0 — SECOND AUTOPSY edition:** every closed live trade across the
v1.3.0–v1.5.0 sessions (66 trades, −550 bps net) was autopsied against
live-measured microstructure noise (`realdata/out/AUTOPSY_v160.md`).
Findings and fixes, each mapped to measured evidence:

- **The stop sat inside the noise band.** Live top-of-book measurement:
  BTC 60 s |mid move| p50 ≈ 14 bps / p90 ≈ 16–21 bps — the bracket traded
  STOP 8 / TP 14.4 (0.5σ of horizon noise). 12/12 stop-outs fired at
  exactly the 8 bps floor on pure noise. Fix: `stop_vol_k 0.5→0.9`,
  `stop_min_bps 8→12` (stop ≈ 1σ of horizon noise), `rr_target 1.8→1.5`,
  `tp_min 14→16` — an EV sweep on the measured noise distribution puts the
  new geometry on the optimum ridge (the old geometry models at −7..−8
  bps/trade; the live sessions delivered −8.33).
- **The trail converted near-wins into losses** (5 trail exits: +2.79 bps
  GROSS average, −4.71 NET). Fix: the arm scales with the position's TP
  (max(8, 0.55·TP)) and a FEE-BREAKEVEN FLOOR — once armed, the trail never
  realizes an exit below entry fee + taker fee gross.
- **BracketFeedback was too slow to matter** (v1.5.0 live: 4 stops in 8
  trades = 50% < the 55% trigger → zero adjustment while stops bled −16
  net each). Fix: min_n 10→6, hi 0.55→0.48, up ×1.15→×1.25.
- **Cost asymmetry** (loss leg 7.5–8 bps round trip vs win leg 4.0):
  signal exits (trail / edge_flip / utility_gone / opportunity_expired /
  time_stop) now go MAKER-FIRST — a resting exit at the touch for up to
  3 s (strict trade-through fill, maker fee) before the taker fallback.
  Protection (stop_loss) never waits.
- **Admission-time audit + forensic CSV**: `engine_enter` now logs the
  order's admission score/e_move (the fill-bar score made entries look
  anti-aligned with their own signal), and the durable trades CSV carries
  mfe_bps / e_move_entry / stop_bps / tp_bps / p_win_entry / p_stop_entry
  (the CSV rotates on header change — old eras preserved).

**v1.5.0 — FIRST AUTOPSY edition:** every live loss of the v1.4.0 session
autopsied (`realdata/out/AUTOPSY_v150.md`): diagnostic halts OFF (a
diagnostic engine that halts collects no evidence — it now trades THROUGH
losing streaks, only the 20% absolute survival cap remains), position
restore across sandbox reaps (the old force-flat booked a fabricated
`session_end` taker exit), the bracket feedback controller (new
algorithm: trailing measured stop rate feeds back into the stop floor),
loss-escalating cooldowns + anti-martingale sizing + chop detector, the
`engine_pnl` TypeError that had killed EVERY engine signal-exit since
v1.4.0, and true-cost weakness analytics.

**v1.4.0 — LIVE-DOCTOR edition:** the paper-live engines ran on the real
Bybit feed and a forensic pass (16 findings, `realdata/out/LIVE_DOCTOR.md`)
plus a real-data mining pass (validated design, `realdata/out/V140_RESEARCH.md`)
rebuilt the live path. The big structural change: **the TP now rests as a
post-only limit** (strict trade-through fill, maker fee, zero slippage) —
the honest blended round trip drops from ~9.5 to ~6.1-6.4 bps on Bybit
fees and, combined with confirm-2 entries, flips measured EV positive on
BTC/SOL/DOGE (recorded-data validation: +0.73 / +3.25 / +2.85 bps per trade
vs −2.67 / −0.15 / −0.55 taker-exit). Anti-churn lifecycle (entry
confirmation, min-hold 10 s, confirmed flip exits, cooldown 12 s),
restart-safe engine state (halts, kill counters, calibration warm history
survive restarts), visible gate rejections (every stand-down reason is
audited — the dashboard histograms them), depth-EWMA participation, and a
persistent decision cursor (a live-found bug: on_quote maker fills were
invisible to poll) — all covered by the test suite (37 tests). Four live
engines: honest×{BTC,SOL,DOGE} + exectest×BTC, each a $10,000 paper
account, with weakness analytics (per-reason P&L attribution, cost drag,
hold buckets) on the live dashboard.

**v1.3.0 — REAL-VENUE edition:** the engine met real recorded venue data
(Binance USDT-M bookTicker + aggTrades archives, 2023-06 + 2024-04, five
symbols) and a live Bybit perp feed. Four real-data weaknesses found and
fixed (dead scale-dependent imbalance term, anti-edge reversion weight,
muted momentum, synthetic-scaled amplitude gates), a maker-entry execution
path added (honest adverse-selection fill model), and the honest economics
verdict is shipped in the box: **on majors, at REST-rate top-of-book data,
taker scalping cannot pay VIP0 costs — the cost gate standing down is the
engine working correctly** (see research/REALDATA.md). A $10,000 paper-live
runner with full TP/SL brackets runs on the live Bybit feed in two profiles
(production + execution-diagnostic), with a live dashboard.


A crypto-futures scalping research engine built by **merging two parents**:

- **Vacuum Edge** — a working, tested microstructure engine (six-pressure-term
  score, regime gating, cost-aware lifecycle, honest backtester);
- **MRC-SCALP v1.0–1.2** — a 3-version specification for an
  action-conditioned market-response controller (pressure/resistance,
  response transfer, liquidity resilience, state machine, fill/utility
  modelling, calibration, integrity gating) that existed only as prose.

**v1.1.0 merge:** `vacuum_edge_v0.5.0` (the evolved Vacuum Edge branch) is
now folded in too — its `barrier.py` (Brownian first-passage stop
probability, which shipped there as a dangling, unused file) is wired into
the pipeline and the entry gate, and its live-adapter concept is rebuilt
for VRC as `LiveSignalEngine` (with the v0.5.0 operator `force_exit`
fee/slippage overrides, plus a new `report_exit` that fixes the v0.5.0
weakness where an intrabar exchange stop left a phantom position).

**v1.2.0 — strengthened, subagent-tested release:** three upgrades:

1. **Adaptive bracket** (P3 of the user's evolved branch, finally
   VRC-native): the stop scales with the noise over the trade horizon
   (k·rv·√H, clamped) and the TP keeps a stable reward:risk floored at the
   live round-trip cost + minimum net edge — a TP that cannot pay costs is
   not tradeable at any size (the engine stands down instead). Sizing uses
   the stop that will actually be placed (never a stale config constant).
2. **Race-odds gate** (new): the closed-form two-barrier first-passage race
   P(hit TP before stop) from the calibrated drift + realised vol — an
   entry requires the edge to clear BOTH an absolute floor (0.40) AND a
   material margin (+0.05) over the driftless geometry stop/(tp+stop).
   Cross-checked against a 40k-path Monte-Carlo simulation (test-pinned).
3. **Mark-to-market risk** (P4 of the user's branch, ported + one critical
   review fix): drawdown/daily-loss gates see open PnL every bar; the
   consecutive-loss kill switch re-arms only on genuine pre-streak recovery
   (the parent branch's same-bar self-clear bug — found by adversarial
   subagent review — is fixed and test-pinned) and re-opens at half size
   at the day boundary.

VRC takes Vacuum Edge's proven backbone and installs MRC's brain — every idea
made concrete, causal, lightweight and testable. Dependency-light (numpy +
pandas; scipy optional, used only for a faster erfc), no exchange keys, no
order routing, no live execution.

```
vrc_scalp/
  config.py        all thresholds, fees, gates (frozen dataclasses)
  data.py          loaders + adversarial synthetic feed v2 (L2 book with
                   consumption + replenishment, dry tapes, quote gaps)
  validity.py      data-integrity gate (stale/crossed/dry -> NO_TRADE)
  microprice.py    microprice / imbalance / continuous bar grid
  features.py      volume-weighted anchor, windowed absorption, intensity
  response.py      response-transfer beta (rolling causal regression + SE)
  liquidity.py     vectorised L2 bands + replenishment resilience + gap_eff
  pressure.py      PRI pressure/resistance index (ships disabled, see LOG)
  regime.py        Kaufman-ER / vol / spread soft classifier
  state.py         10-state machine, dwell hysteresis, transition matrix
  edge.py          edge score v2 (response- and resilience-conditioned)
  calibration.py   markout calibration loop (capture-truncated, causal,
                   clipped to the adaptive bracket since v1.2.0)
  utility.py       action-conditioned robust utility (LCB > margin gate)
  barrier.py       first-passage stop probability p_stop + the v1.2.0
                   two-barrier race probability p_win (closed form + MC
                   cross-check); wired into pipeline + entry gates
  risk.py          authoritative sizing + MTM kill switches (v1.2.0:
                   drawdown sees open PnL; genuine-recovery re-arm)
  strategy.py      lifecycle with latency-as-pending-orders, exit priority
                   stop > trail > TP > utility-invalidation > expiry > time;
                   v1.2.0: adaptive per-position bracket + race gate;
                   step(d, i) is THE per-bar decision step (backtest + live)
  backtest.py      event-driven backtest + honest metrics
  baselines.py     momentum / reversion / random / no-trade (same machinery)
  live.py          LiveSignalEngine: event-feed adapter with poll /
                   report_fill / report_exit / force_exit / state — books the
                   identical trades as the backtest (parity test-pinned)
  pipeline.py      one wiring point for the whole decision frame (v1.2.0:
                   + adaptive bracket columns, race-odds columns)
  demo.py          end-to-end runner with decision audit trail
scripts/validate.py   multi-seed OOS + cost/latency stress + sensitivity +
                      ablation + baselines + sign-flip + trial ledger
tests/test_invariants.py   33 tests: causality, safety, validity, caps,
                           barrier/race math + MC cross-check, race +
                           bracket gates, adaptive-bracket P3 regression,
                           MTM risk/re-arm, LIVE PARITY, operator api
research/LOG.md          the audit that drove every merge decision
research/HYPOTHESIS.md   falsifiable edge statement + architecture
research/LEDGER.json     trial ledger (multiple-testing honesty)
research/v120_final_*.log  the shipped v1.2.0 gauntlet run (OOS seeds 2000+)
ALGORITHM.md             every formula, with the file implementing it
INTEGRATION.md           handoff: wiring this into your existing engine
QUICKSTART.fa.md         راهنمای فارسی شروع سریع (نسخه ۱.۲.۰)
```

## What the merge actually changed (one screen)

| weakness in a parent (from research/LOG.md) | VRC fix |
|---|---|
| Vacuum Edge's "cost gate inside the edge" was vacuous (`E_move = TP` by construction, W1) | action utility gate: enter only if `LCB = U - z·SE > margin > 0` after costs, uncertainty, tail |
| flow term static — ignores whether pressure currently transmits (W4) | response-transfer beta conditions it; absorption takes over exactly when beta dies (complementary by construction) |
| absorption damped by a single noisy bar (W3) | windowed absorption: aggression over `w` vs move over `w`, damped by the beta-implied expectation |
| vacuum gap is a snapshot; a fast-refilling hole is a trap (W5) | resilience score (replenishment rate) discounts the gap — MRC "false recovery" |
| regime flip-flops, no states, no persistence (W7) | 10-state machine with dwell hysteresis + empirical transition matrix (used only for haircuts/explanations — never direction votes) |
| zero-trade windows silently produce flow=0 / absorption=0 (W9) | data-integrity gate: dry tape / stale quote / crossed book / dead book -> NO_TRADE, with reasons |
| E_move never calibrated (W8) | markout calibration loop, capture-truncated, causal, bounded [0.25, 2.0] |
| no invalidation exits (W12) | `utility_gone` (hold utility < −3 bps × 3 bars) + `opportunity_expired` (half-life underperformance) |
| latency modeled by shifting prices backwards — stress test didn't bite (W15) | latency is pending orders; fills happen at the *then-prevailing* price on both legs |
| validation had no baselines/ablation (W11) | validate.py: momentum/reversion/random/no-trade + 8 ablation rows + sign-flip + pooled t-stat + trial ledger |
| L2 path never exercised (W14) | synthetic feed v2 emits an L2 book with consumption + regime-dependent replenishment so the new machinery is actually tested |
| **v0.5.0 branch: `barrier.py` shipped dangling — math present, never called** | wired: `p_stop` per bar in the pipeline, entry gate `p_stop <= 0.50` (coin-flip line), ablation row + tests |
| **v0.5.0 branch: no way to report an intrabar exchange stop** | `report_exit(ts, price, reason)` closes at the real fill; no phantom positions |
| **VRC v1.0.0: no live adapter — hosts had to mirror the loop by hand** | `LiveSignalEngine`: feed events, poll decisions, report fills; books the identical trades as the backtest (parity test-pinned) |
| **evolved branch P3 (never reached VRC): fixed 11/20 bracket regardless of vol regime; sizing off a stale config stop** | adaptive bracket: stop = k·rv·√horizon clamped, TP = max(rr·stop, live cost floor) clamped; sized off the stop that will actually be placed; `bracket_below_cost` stands down when the TP cannot pay costs |
| **one-sided barrier only — never asks whether the edge tilts the odds toward the target** | v1.2.0 race gate: closed-form two-barrier first-passage `p_win`; entry requires clearing BOTH the 0.40 floor AND +0.05 over the driftless stop/(tp+stop) geometry; MC-cross-checked formula |
| **evolved branch P4 (never reached VRC): drawdown saw booked equity only — an open position could bleed past the limits unnoticed; kill switch re-armable against a self-referential level** | MTM risk: `mark_equity` every bar (open PnL counts), `maybe_rearm` only on PRE-STREAK recovery (parent's same-bar self-clear bug found by subagent review, fixed + test-pinned), day-boundary re-open at half size, structural max-drawdown halt stays manual |

## Run

```bash
pip install numpy pandas          # only dependencies (scipy optional, faster erfc)
python -m vrc_scalp.demo                    # synthetic harness run
python -m vrc_scalp.demo --seconds 7200 --seed 7
python tests/test_invariants.py            # 33 invariant tests (~3 min)
python scripts/validate.py --seeds 8        # full gauntlet (phases chunkable:
                                            # --phase base|friction|sens|
                                            # ablation|baselines|signflip)
python scripts/validate.py --quick          # faster rows
```

Live-adapter smoke test (no exchange needed — replay the synthetic feed
through the adapter and watch it book the same trades as the backtest):

```python
from vrc_scalp import (EdgeConfig, RiskConfig, LiveSignalEngine,
                        synthetic_feed)
eng = LiveSignalEngine(EdgeConfig(), RiskConfig(), tick=0.01)
q, t, l2 = synthetic_feed(600, seed=7)
for r in q.itertuples(): eng.on_quote(r.ts, r.bid, r.ask, r.bid_size, r.ask_size)
dec = eng.poll(q["ts"].iloc[-1] + pd.Timedelta(seconds=5))
```

Real data contract (one row per event, UTC, monotonic ts):

```
trades:  ts, price, size, side     # side: +1 buyer-initiated, -1 seller
quotes:  ts, bid, ask, bid_size, ask_size
l2:      ts, side, price, size    # optional but recommended
```

## What validation shows (and does not)

Representative full-gauntlet output (synthetic harness, OOS seeds 1000+):

- base + cost/latency stress + sensitivity plateau + ablation verdicts +
  baselines + sign-flip check — see `research/validation_run.log` for the
  actual numbers of the shipped config.

**Stated plainly:** all of it is a *regression harness*, not a profit claim.
The generator contains the regimes the model trades, so strong results here
are expected and prove only that the machinery is causal, robust to
friction, and honest about what each component adds. Before risking capital:
replay recorded venue data through `scripts/validate.py` and require the
ablation table to re-earn every component (PRI hurts here and ships
disabled; it may earn its keep on your venue).

## Deployment posture (from the MRC spec, kept verbatim in spirit)

```
VRC_ENABLED=false            # safe defaults; nothing trades by itself
VRC_MODE=shadow              # shadow -> paper -> controlled live
VRC_LIVE_EXECUTION=false
```

The engine never places orders. Your risk manager stays authoritative — see
`INTEGRATION.md` for the exact wiring (decision frame per bar, one call per
event loop step, dashboard payload, kill criteria).
