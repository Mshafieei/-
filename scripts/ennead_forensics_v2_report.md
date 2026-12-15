# Ennead v2 (flow-scalper) session forensics — `session-20261209T025324Z`

- Journal read at 2026-12-09 03:58:01Z — the session was **still live** (counts grow as the engine trades).
- Symbols: BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT · bars/symbol 414–414 · market window 2026-12-08 21:03Z → 03:56Z (6.88 h, 1m candles)
- Closed trades: **143** (+5 open at read) · cadence **20.8/h total = 4.2/h/symbol** (config target: 10/h/symbol)
- Open at read: BTCUSDT pos-000413 long @47408.6; ETHUSDT pos-000413 long @1421.41; SOLUSDT pos-000412 long @59.5189; XRPUSDT pos-000412 long @0.787318; DOGEUSDT pos-000412 long @0.0482172
- **state.json vs journals**: state aggregate reports 70 trades / -1,604.31 net — that is a *capped last-14-per-symbol ledger view* (5×14=70), not the session total. Per-symbol `account.session_pnl`/`fees_total` match the journal sums exactly (journals: 143 closed, net -1,604.31, fees 1,108.15). **Journals are the ground truth; use them, not state.json, for session-level KPIs.**

## S1 · Trade census per symbol
| symbol | n | wins | losses | WR | gross $ (pre-fee, fills) | fees $ | slip $ (embedded) | net $ | net $/trade | avg risk $ |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 26 | 5 | 21 | 19.2% | -59.96 | 194.43 | 58.33 | -254.39 | -9.78 | 9.85 |
| ETHUSDT | 31 | 9 | 22 | 29.0% | -51.55 | 235.52 | 70.66 | -287.08 | -9.26 | 9.83 |
| SOLUSDT | 26 | 3 | 23 | 11.5% | -134.95 | 204.50 | 61.35 | -339.45 | -13.06 | 9.82 |
| XRPUSDT | 29 | 7 | 22 | 24.1% | -129.12 | 227.56 | 68.27 | -356.68 | -12.30 | 9.81 |
| DOGEUSDT | 31 | 6 | 25 | 19.4% | -120.59 | 246.13 | 73.84 | -366.72 | -11.83 | 9.83 |
| **TOTAL** | **143** | **30** | **113** | **21.0%** | **-496.17** | **1,108.15** | **332.44** | **-1,604.31** | **-11.22** | **9.83** |

Net -1,604.31 = gross -496.17 − fees 1,108.15. Equity impact -3.21% of the 5×10k book. Even with **zero fees** the session loses -496.17 — the gross edge is negative before costs; costs then triple it (3.23×).

## S2 · Exit-reason breakdown — which reason bleeds most?
| exit_reason | n | share | WR | net $ | net $/trade | avg pnl_r | avg bars | med sl_pct@open |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 67 | 46.9% | 0.0% | -1,329.65 | -19.85 | -2.02 | 3.2 | p25 0.120% |
| thesis_decay | 39 | 27.3% | 12.8% | -294.92 | -7.56 | -0.77 | 6.2 | p25 0.120% |
| opposing_focus | 4 | 2.8% | 0.0% | -58.08 | -14.52 | -1.47 | 3.5 | p25 0.120% |
| silence_timeout | 7 | 4.9% | 28.6% | -39.98 | -5.71 | -0.57 | 8.0 | p25 0.120% |
| shock | 3 | 2.1% | 0.0% | -39.54 | -13.18 | -1.36 | 2.3 | p25 0.121% |
| tp | 23 | 16.1% | 100.0% | 157.85 | 6.86 | +0.70 | 3.3 | p25 0.120% |

Coroner primary CODs (issued on losses):
| cod | n | share | pnl $ of those trades | $/trade |
|:---|---:|---:|---:|---:|
| cod 101 (primary) | 34 | 30.1% | -306.37 | -9.01 |
| cod 103 (primary) | 67 | 59.3% | -1,265.56 | -18.89 |
| cod 107 (primary) | 12 | 10.6% | -209.35 | -17.45 |

## S3 · TP reachability — bracket geometry vs realized excursions
- Open geometry: sl_pct min 0.120% · p25 0.120% · med 0.120% · p75 0.132% · max 0.174% (n=143) → **80/143 at the 0.12% floor**; tp_pct min 0.220% · p25 0.220% · med 0.220% · p75 0.220% · max 0.220% (n=143) → **143/143 at the 0.22% floor** (TP *never* opened above the floor this session).
- Nominal RR at open: med 1.83 (min 1.26, max 1.83) — but see S4: after 13bps RT costs the *realized* payoff is ~0.35.
- Ratchet engagement: **32/143** trades had ≥1 bracket migration (migrate_every=5). SL moved toward entry (loss-reducing) by med 8bps of ref when it engaged — but SL exits die at avg 3.2 bars, *before* the first migration at bar 5, so the ratchet almost never saves an SL trade.

| outcome | n | rate | avg bars | avg MFE % | avg MFE/tp_pct (med) |
|:---|---:|---:|---:|---:|---:|
| TP hit | 23 | 16.1% | 3.3 | 0.296 | 1.24 |
| SL hit | 67 | 46.9% | 3.2 | 0.045 | 0.17 |
| echo/shock exit | 53 | 37.1% | 6.0 | 0.137 | 0.56 |

- MFE (max favorable excursion, entry→exit): min 0.000% · p25 0.033% · med 0.089% · p75 0.193% · max 0.489% (n=143).
- MAE (max adverse): min 0.000% · p25 0.053% · med 0.126% · p75 0.165% · max 0.318% (n=143).
- Fraction of TP actually reached before echo gave up: med 0.56× — **the median echo exit saw price travel only 0.124% against a 0.22% TP**; TP is unreachable at this volatility within echo's 8-bar horizon.
- Echo-exited trades that got ≥75% of the way to TP: 19/53; that touched TP *before* the echo exit (ordering check): 1 (expect ~0 — brackets fire first).
- Echo-exited trades whose MAE never reached the SL level: 47/53 — echo usually fires before the bracket would have; see S11 for whether that helped.

## S4 · Breakeven math at the observed geometry
- Actual: **WR 21.0%** · avg win **+5.90** (+0.60R) · avg loss **−15.76** (-1.60R).
- Required WR for breakeven at this payoff: **72.8%** → gap **+51.8%**.
- Realized expectancy: **-11.22/trade** = **-14.3bps of notional** (mean notional 7,748.62).

- floor geometry (sl≤0.12 & tp=0.22): n=80, WR 16.2%, avg win +6.29 / avg loss −17.05 → required WR **73.1%**, gap +56.8%.
- wider-than-floor SL: n=63, WR 27.0%, avg win +5.60 / avg loss −13.89 → required WR **71.3%**, gap +44.3%.

| cohort | avg win $ | avg loss $ | realized RR | required WR |
|:---|---:|---:|---:|---:|
| all trades | 5.90 | 15.76 | 0.37 | 72.8% |
| tp-exit vs sl-exit | 6.86 | 19.85 | 0.35 | 74.3% |

**Why realized RR is 0.35 when nominal RR is 1.83**: at the floor geometry the stop distance is 12bps but round-trip costs are 13bps — a TP win nets 0.22%−0.13% = 9bps (+0.7R) while an SL loss costs 12+3bps = 15bps gross + 10bps fees ≈ 25bps (**−2.0R**). The nominal RR 1.83 collapses to 0.35 after costs.

## S5 · Fee drag
- Fees: **1,108.15** = 69.1% of the net loss (123.4% of gross losses -898.25).
- Embedded slippage: 332.44 → full round-trip drag **1,440.59 = 90% of the net loss**.
- Zero-fee hypothetical: net -496.17 (still negative). Zero-fee *and* zero-slippage: gross at reference prices — see S11/S12 counterfactuals.

| symbol | fees $ | share of total fees | net $ | fees bps of notional (RT) |
|:---|---:|---:|---:|---:|
| BTCUSDT | 194.43 | 17.5% | -254.39 | 10.0 |
| ETHUSDT | 235.52 | 21.3% | -287.08 | 10.0 |
| SOLUSDT | 204.50 | 18.5% | -339.45 | 10.0 |
| XRPUSDT | 227.56 | 20.5% | -356.68 | 10.0 |
| DOGEUSDT | 246.13 | 22.2% | -366.72 | 10.0 |

## S6 · Cadence and churn — is Coroner cooldown_bars=2 too short?
- Inter-entry gap: min 2.0 · p25 7.0 · med 10.0 · p75 16.0 · max 50.0 (n=138) bars → 4.2 trades/h/symbol (target 10).
- Re-entry gap (entry − prev exit) distribution: 0:12, 1:12, 2:12, 3:10, 4:11, 5:11, 6:3, 7:8, 8:5, 9:6, 10:5, 11:7, 12:7 … — **cooldown_bars=2 does not gate entries at all**: 24 re-entries landed within 0–1 bars of the prior exit (it is the Coroner's *pathogen window*, not a Gatekeeper rule).
| re-entry bucket (entry − prev exit, bars) | n | share | WR | net $ | $/trade |
|:---|---:|---:|---:|---:|---:|
| ≤3 bars (task's churn definition) | 46 | 33.3% | 21.7% | -505.77 | -11.00 |
|   · gap 0–1 (same/next bar!) | 24 | 17.4% | 29.2% | -232.18 | -9.67 |
|   · gap 4–5 | 22 | 15.9% | 27.3% | -204.84 | -9.31 |
| >6 bars (unaffected) | 67 | 48.6% | 20.9% | -779.18 | -11.63 |

- **Entry-cooldown counterfactual (first-order)**: blocking every re-entry within ≤5 bars of the prior exit would have skipped **68 trades worth -710.61** (assumes no replacement signals — a lower bound on the benefit; skipped losers are not replaced at today's negative edge).
- Same-side re-entry ≤6 bars after an SL loss: n=19, net -222.24 — revenge re-entries into the same direction.
- gate.rejected: {'position_open': 34, 'halted': 9} — no 'cooldown' rejection reason exists in the journal; 'halted' counts proposals suppressed during tilt halts.

## S7 · Side asymmetry
| side | n | WR | net $ | avg pnl_r | TP rate | SL rate |
|:---|---:|---:|---:|---:|---:|---:|
| long | 53 | 22.6% | -575.19 | -1.10 | 18.9% | 43.4% |
| short | 90 | 20.0% | -1,029.13 | -1.16 | 14.4% | 48.9% |

## S8 · Consecutive-loss streaks and Maestro tilt-halts
| symbol | max loss streak | tilt halts | consec @ first resume | proposals rejected while halted |
|:---|---:|---:|---:|---:|
| BTCUSDT | 9 | 0 | — | 0 |
| ETHUSDT | 11 | 2 | 10 | 2 |
| SOLUSDT | 17 | 8 | 10 | 6 |
| XRPUSDT | 5 | 0 | — | 0 |
| DOGEUSDT | 10 | 1 | 10 | 1 |
- Total tilt halts: **11** — each fired exactly on the 10th consecutive loss; no position was ever force-closed by a halt (the 10th loss was itself a normal exit; all trades close in ≤8 bars). tilt_cooldown_bars=8 then re-opens the same regime.
- PnL of trades entered after each resume (does the halt fix anything?):
| symbol | resume idx | n after | net after |
|:---|---:|---:|---:|
| ETHUSDT | 195 | 17 | -92.18 |
| ETHUSDT | 223 | 16 | -71.75 |
| SOLUSDT | 183 | 16 | -193.60 |
| SOLUSDT | 196 | 15 | -173.06 |
| SOLUSDT | 217 | 14 | -170.67 |
| SOLUSDT | 239 | 13 | -150.41 |
| SOLUSDT | 253 | 12 | -129.98 |
| SOLUSDT | 275 | 11 | -118.27 |
| SOLUSDT | 290 | 10 | -98.14 |
| SOLUSDT | 305 | 9 | -78.05 |
| DOGEUSDT | 313 | 7 | -76.29 |

## S9 · Slippage & fee verification (journal fills vs brackets)
| metric (adverse bps, + = costs the trade) | min | med | max | n |
|:---|---:|---:|---:|---:|
| entry vs bar close | 1.50 | 1.50 | 1.50 | 143 |
| bracket exit vs trigger | 1.50 | 1.50 | 1.50 | 90 |
| echo/shock exit vs prior-bar close | -8.58 | 1.50 | 9.61 | 53 |
| fees, bps of notional (round trip) | 9.99 | 10.00 | 10.01 | 143 |
- All entries and all bracket exits fill at **exactly 1.5bps adverse** vs their reference. Echo/shock exits reference the *prior bar's close* (they execute on the bar boundary); deviations: 4 trades (all `opposing_focus`, ±9bps — those exit intrabar on an opposing detection).
- **No fill ever beats its reference**: the TP 'limit' is priced as a market order 1.5bps *worse* than the trigger — there is no maker/limit benefit anywhere in the loop. Round-trip drag = 10bps fees + 2×1.5bps slippage = **13bps, identical on every trade** (1,440.59 total).

## S10 · v2-era comparison (0231Z→now): stable, improving or degrading?
| session | closed | WR | avg risk $ | net $ | net R | $/trade | TP rate | SL rate | trades/h |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20261209T023132Z | 100 | 14.0% | 49.36 | -6,401.10 | -130R | -64.01 | 9.0% | 54.0% | 17.1 |
| 20261209T023216Z | 99 | 17.2% | 9.88 | -1,163.09 | -118R | -11.75 | 13.1% | 42.4% | 16.7 |
| 20261209T023843Z | 87 | 13.8% | 9.89 | -1,070.15 | -108R | -12.30 | 10.3% | 49.4% | 14.9 |
| 20261209T024034Z | 120 | 25.8% | 9.86 | -1,265.49 | -128R | -10.55 | 18.3% | 45.8% | 19.9 |
| 20261209T025324Z | 143 | 21.0% | 9.83 | -1,604.31 | -163R | -11.22 | 16.1% | 46.9% | 20.8 |

Era read: WR oscillates 14→17→14→26→**21.0%** with no trend, and every session loses **1.1–1.3R per trade** (avg pnl_r) — the current session is *not* degrading, it is **stable and structurally negative**. The 023132Z run simply used 5x the risk ($49/trade vs $10) on the same -2R-per-SL structure. Nothing in the 0231→0253 era changed the sign or the slope of the bleed.

## S11 · Counterfactual A — echo exits held to the bracket instead
- Echo/shock cohort: n=53, actual net **-432.52**.
- Same trades held to their final (ratcheted) brackets from the echo-exit boundary (actual qty kept, first-touch, 30-bar cap, timeout at close): counterfactual net **-401.41** (outcomes: {'sl': 35, 'tp': 18}).
- **Delta = 31.10** (18 trades would have been better, 35 worse) — a wash: echo-exit vs hold-to-bracket differs by only 0.59/trade. Echo is NOT the leak; neither max_hold nor exit_support is worth tuning.

## S12 · Counterfactual B — bracket-geometry grid search on the actual entries
(Same entries, same risk 0.1%/trade, pure first-touch brackets — no echo exits, 30-bar cap, timeout at close. SL wins same-bar ties. Costs: 5bps/side fees + 1.5bps/side slippage on every fill. Caveat: entries are conditioned on today's config, so this optimizes *exits only*.)
- As-traded (echo + brackets + ratchet): **-11.22**/trade.
- Own open geometry, pure bracket, no echo: **-10.98/trade** — bracket-only beats the as-traded loop by 0.23/trade; echo+ratchet is a wash.

Top 8 geometries by net $/trade (risk fixed at 0.1% = $10):
| geometry | nominal RR | net $/trade | TP-hit WR | req WR for BE | worst trade |
|:---|---:|---:|---:|---:|---:|
| SL 0.800% / TP 0.20% | RR 0.25 | -1.84 | 59% | 87% | -11.42 |
| SL 0.775% / TP 0.20% | RR 0.26 | -1.88 | 59% | 87% | -11.48 |
| SL 0.800% / TP 0.25% | RR 0.31 | -1.88 | 50% | 79% | -11.42 |
| SL 0.775% / TP 0.25% | RR 0.32 | -1.92 | 50% | 78% | -11.48 |
| SL 0.750% / TP 0.20% | RR 0.27 | -1.94 | 59% | 87% | -11.53 |
| SL 0.800% / TP 0.15% | RR 0.19 | -1.94 | 66% | 96% | -11.42 |
| SL 0.725% / TP 0.20% | RR 0.28 | -1.98 | 59% | 87% | -11.59 |
| SL 0.800% / TP 0.30% | RR 0.37 | -1.98 | 45% | 72% | -11.42 |

- Best cell **SL 0.800% / TP 0.20%** → **-1.84/trade** vs as-traded -11.22 → Δ **9.38**/trade × 143 trades ≈ **1,340.72/session** at this cadence.
- Positive-expectancy geometries found: **0/638** cells — ZERO. Even the best exit geometry cannot rescue these entries - the negative edge is in the ENTRIES, not the exits.
- The best cells all sit at the tested SL ceiling (0.80%) with TP at the floor: the optimizer is *minimizing exposure* (notional shrinks with the stop: RT fees fall from $7.8 to $1.25/trade), not finding edge. Follow that direction to its limit and you reach 'not trading' - the only guaranteed breakeven.

## Diagnosis — top weaknesses, ranked by dollar impact

| # | weakness | dollars this session | mechanism |
|:---|---:|---:|---:|
| 1 | SL-bleed at the 0.12% floor (cost > stop distance) | -1,329.65 | 67 SL exits x avg −19.85 (−2.0R): 13bps RT cost vs 12bps stop → every stop-out pays ~2R |
| 2 | Fee+slippage drag on 143 round trips | 1,440.59 | 10bps fees + 3bps slippage on every trade; zero-fee net is still -496.17 (negative edge underneath) |
| 3 | Churn: re-entries ≤5 bars after an exit | -710.61 | 68 fast re-entries (nothing gates them: 24 at gap 0–1); SOL tilt-halt cycle (11 halts, 8-bar resume) never leaves the regime |
| 4 | Symbol bleed concentration (DOGEUSDT) | -366.72 | worst symbol of five; DOGE+XRP together -723.40 |

Echo exits (-432.52) rank below all four on purpose: S11's counterfactual puts hold-to-bracket within 31.10 of echo — echo is a wash, not a lever. The four above are where the money actually went.

## Recommendations (each tied to a number computed above)

1. **Widen the SL floor — `breath.min_sl_pct` 0.12 → 0.30–0.40%** (or delete the floor and let P90-adverse set it): today 80/143 trades open at 0.12%, where the 13bps RT cost *exceeds the 12bps stop distance*; each stop-out pays −2.0R (SL cohort -1,329.65). The wider-than-floor cohort already doubles WR (27.0% vs 16.2% at the floor). Grid best cell (S12): SL 0.800% / TP 0.20% → -1.84/trade vs -11.22 as-traded — an 85% smaller bleed, still not positive.
2. **Cut round-trips — cadence, not just cost**: fees+slip 1,440.59 = 90% of the net loss at 4.2 trades/h/symbol. Every skipped trade saves ~$10 in drag; with negative gross edge (-496.17), fewer trades = strictly less bleed. Raise `trigger.theta_hi` — the maestro cadence target of 10/h/symbol is ~2.4x what any edge here supports.
3. **Add a real entry cooldown in the Gatekeeper, and widen `coroner.cooldown_bars` 2 → 6**: today *nothing* blocks re-entries — 24 landed 0–1 bars after the prior exit; the task's churn cohort (≤3 bars) is 46 trades worth -505.77; a 6-bar cooldown would have skipped 68 trades worth -710.61 (first-order, S6). Same-side re-entry after an SL loss alone: 19 trades, -222.24.
4. **`maestro.tilt_cooldown_bars` 8 → 60+ (or halt the session for the day)**: 11 tilt halts, every post-resume window negative (S8). Unique trades entered after each symbol's first resume: 40 trades, -362.07 — the 8-bar resume re-opens straight into the same losing regime (SOL alone: 8 halts, -339.45 net).
5. **Leave echo alone** (max_hold/exit_support): counterfactual S11 — hold-to-bracket instead of echo changes the cohort's net by only 31.10 (0.59/trade). Echo's −0.77R average loss is the *smallest* per-trade bleed in S2; there is no money to recover here.
6. **TP floor 0.22% is unreachable at this volatility** (S3): median favorable excursion 0.089% vs TP 0.22% — only 16.1% of trades ever tag TP (bracket-hit rates: 16.1% TP / 46.9% SL / 37.1% echo). Re-set TP only together with the SL change (S12 grid), never in isolation.
7. **Entry edge is the root cause — fix fovea/trigger, not exits**: zero-cost net is -496.17 (S1/S5); required WR 72.8% vs actual 21.0% (S4). The grid proves exits cannot fix it: 0/638 geometries positive; the best cell only trims the bleed from -11.22 to -1.84/trade (≈ 1,340.72/session). Raise `fovea.focus_threshold` / `trigger.theta_hi` until the *gross* edge is positive on replay, then re-tune exits around it.
