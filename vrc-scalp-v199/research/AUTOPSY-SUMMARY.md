# AUTOPSY SUMMARY — the numeric evidence ledger

All numbers from the two-subagent autopsy (A1 quant + A2 forensics, 2026-12-08) and the
offline gate simulation (B1), run over the durable trade CSVs in `state/`.
Dedup rule: unique by (exit_ts, side, entry_price, exit_ts); rotated-era copies collapsed.
Methodology caveat: **the gate sim is IN-SAMPLE** (gates selected on the same ledger they
are evaluated on) — that is why the implemented gates are marked provisional and need
1–2 weeks of fresh out-of-sample ledger before their parameters are re-evaluated.

---

## 1. The ledger (v150 era — the modern engine, all 4 engines combined)

| Metric | Value |
|---|---|
| Unique trades | **144** (137 on exectest_BTCUSDT) |
| Net PnL | **−$602.60** |
| Win rate | **20.8%** |
| Profit factor | **0.26** |
| Expectancy | **−$4.18 / trade** |
| Worst losing streak | **14** |
| Total fees paid | **$413.67** = **68.7% of net losses** |

Old era (v130, pre-restructure): 42 trades, WR 4.8%, −$343, worst streak 24 — the modern
era is better but still structurally negative.

## 2. Execution-quality decomposition

| Cut | Numbers | Reading |
|---|---|---|
| Exit mode | taker exits **−$709.87** (n=96) vs maker exits **+$114.46** (n=47) | every forced-urgency exit is a fee-donor; maker legs are the only profitable ones |
| Holding time (exectest) | 10–30 s bucket = **−$55.01** of its −$47.72 total net | the fastest churn is the deepest bleed |
| exectest profile | 13 trades, WR 7.7%, fees $13.62, cost drag **7.23 bps/trade**, worst streak 11 | the diagnostic donates through fees, not bad luck |
| Flip exits (signal side-flip) | 23 trades, **22 losers**, −$116 | the engine contradicts itself across consecutive bars |
| Time-of-day | UTC 21–23 = **−$391.03 = 64.9%** of all net losses (n=84) | regime, not noise (see G-3) |
| Side | long WR **13%** vs short WR **28%** | persistent asymmetry (see G-4) |

## 3. Bracket geometry vs reality

- Mean TP distance: **35.1 bps**. Mean realized MFE: **8.05 bps** → TP set **4.4×**
  beyond what trades ever reach.
- TP reached on **19.8%** of trades; stop_loss = **47%** of exits and carries
  **98.5% of the net losses**.
- Dead-on-arrival entries: **40 trades with whole-trade MFE < 3 bps lost −$320**;
  **37 never reached 1 bps** of favorable excursion (→ G-1 early_scratch).

## 4. The signal itself (the core finding)

- **p_win at admission claimed ~54%; realized win rate 17.2%.** The probability model
  is not miscalibrated — it is uninformative-to-inverted.
- Composite score **AUC 0.424** (an AUC < 0.5 means the score ranks trades BACKWARDS).
- The calibrator coefficient swung **0.40 → 1.29 within 7 minutes** — the environment
  moves faster than the ring can learn.
- **e_move relation is INVERTED**: quintile of pre-entry movement, low → high, nets
  **−10.17 → −19.70** bps (monotonic worsening). Both directions of an e_move
  admission gate were tested and REFUTED by simulation.
- Honest conclusion: **patching admission cannot save a signal with zero edge.**

## 5. Gate simulation results (B1)

Evaluated on the deduped 144-trade ledger; a gate/config kept ≥25 trades to count as
credible (below that, survivorship noise dominates).

| Candidate | Result | Verdict |
|---|---|---|
| **G-1 early_scratch** (≥3bps adverse ≥2s, MFE<1bps → taker scratch) | **+$222** across ledger | IMPLEMENTED (v1.9.8/v1.9.9) |
| **G-2 post_exit_cooldown 60 s** | removes **−$413.59** of immediate re-entry churn | IMPLEMENTED |
| **G-3 hour soft-gate 21–23 UTC ×0.5** | taxes the 64.9%-loss window | IMPLEMENTED |
| **G-4 long size ×0.5** | taxes the 13%-WR side | IMPLEMENTED |
| TP restructure (all tested variants) | −$722 … −$941 (WORSE) | REFUTED |
| p_win admission gate (any threshold) | no threshold turns positive | REFUTED |
| e_move gate, high side | no improvement | REFUTED |
| e_move gate, low side | no improvement | REFUTED |
| Flip-only cooldown | negligible | REFUTED |
| TP fee floor | negligible | REFUTED |
| **Best combination of survivors** | **−$1.56 (n=25)** and **−$37.61 (n=33, PF 0.71)** | **No combination turned the ledger positive** |

## 6. The 2026-12-08 restore incidents (why v1.9.9 exists)

- **~07:00 UTC wipe**: sandbox restore deleted `realdata/` (engine host + state).
  v1.9.5–v1.9.8 host code was lost (never committed anywhere); the 07:07 /tmp snapshot
  held v1.9.4 + pyc-canary, which became the rebuild base.
- **21:13 UTC wipe**: second restore deleted `realdata/` again AND the venv python3
  binary; `vrc_scalp/fs_merge.py` was absent from git HEAD (a `.gitignore` casualty)
  → first respawn generation died to `ModuleNotFoundError`. All three root causes are
  now fixed (watchdog v2 pre-flight + fallback, `fs_merge.py` force-committed,
  `engine-host/` git-tracked durable host, /tmp + git state mirrors).
- **State rollback**: the 07:00–21:13 UTC session telemetry was lost; state re-seeded
  from the last surviving snapshot (2026-12-08 00:08 UTC) — equity preserved exactly:
  honest_BTC **$10,003.08** / honest_SOL **$9,991.85** / honest_DOGE **$9,994.88** /
  exectest **$9,414.78**.

## 7. What to re-derive independently (auditor's reproduction targets)

1. Dedupe + recount the ledger from `state/*_trades*.csv` (all eras, header-rotated
   copies included) — do you get 144 / −$602.60 / 20.8%?
2. Recompute MFE/TP geometry and the p_win calibration gap from the forensic columns.
3. Re-run the gate sim (the original scripts were lost in the wipe; the spec above is
   complete enough to rebuild them — treat a mismatch as a finding, not an error).
4. Watch the post-v1.9.9 ledger: `entry_skipped: post_exit_cooldown`, `early_scratch`
   exit rows, `hour_gate_mult` / `side_gate_mult` on `engine_enter` events in the logs
   are the live instrumentation of the four gates.
