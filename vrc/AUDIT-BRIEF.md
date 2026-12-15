# AUDIT BRIEF — VRC-SCALP v1.9.9

**Mission**: find the weaknesses and bugs this system's own autopsies could NOT find, and
falsify or confirm the four provisional gates. You are attacking a LIVE-TESTED paper
engine with a fully instrumented negative ledger — every claim below is backed by data
in `state/` and `research/`. Nothing here is theoretical.

---

## 0. System map for auditors (attack surface)

| Layer | File(s) | What lives there | Primary attack vectors |
|---|---|---|---|
| Host runner | `engine/paper_live.py` | paper book, fee/fill model, bracket authority, host gates, state persistence, audit streams | fill realism, gate logic, state races, cooldown interactions |
| Signal engine | `package/vrc_scalp/*.py` (esp. `live.py`, `strategy.py`, `risk.py`, `calibration.py`, `edge.py`, `fs_merge.py`, `utility.py`) | decision state machine, p_win/p_stop models, barrier math, IC measurement | look-ahead bias, probability calibration, barrier math errors |
| Watchdog | `infra/engine-watchdog/index.ts` | liveness, hang recovery, crash-loop cooldown, self-heal, mirrors | spawn races, cooldown poisoning, mirror corruption |
| Keeper script | `infra/ensure_engines.sh` | cron one-shot ensure + redeploy | redeploy races, stale-code deployment |
| Dashboard/API | `infra/dashboard/src/app/api/engine/*` | state reads, guardian, ensure spawns | duplicate spawns, stale reads |
| Evidence | `state/*_trades*.csv`, `*_log.jsonl`, `*_weakness.json` | the ground truth | — |

## 1. CONFIRMED weaknesses (proven with data — do not re-litigate, build on these)

From the two autopsies (full numbers in `research/AUTOPSY-SUMMARY.md`), over
**144 unique v150-era trades, net −$602.60, WR 20.8%, PF 0.26, expectancy −$4.18**:

1. **The signal has no edge — it is the disease.** p_win at admission claimed ~54%,
   realized win rate 17.2%. Composite score AUC 0.424 (inverted — the score is
   anti-predictive). The calibrator is unstable (coefficient swung 0.40→1.29 within
   7 minutes). e_move at admission relates INVERTED to outcome (less pre-entry
   movement → better outcome).
2. **Fees are 68.7% of the net loss.** Total fee bill $413.67 across the ledger.
   exectest alone: fees $13.62 on a −$47.72 net = cost drag 7.23 bps/trade.
3. **TP is structurally unreachable**: mean TP distance 35.1 bps vs mean realized
   MFE 8.05 bps (4.4×). TP was reached on only 19.8% of trades; stop_loss exits are
   47% of trades and carry 98.5% of the net losses.
4. **Time-of-day**: UTC 21–23 held −$391.03 = 64.9% of all net losses (n=84).
5. **Side asymmetry**: long WR 13% vs short WR 28%.
6. **Exit-mode asymmetry**: taker exits −$709.87 (n=96) vs maker exits +$114.46 (n=47).
7. **Dead-on-arrival entries**: 40 trades with whole-trade MFE < 3 bps lost −$320;
   37 never reached 1 bps of favorable excursion.
8. **Flip exits** (signal side-flip): 23 trades, 22 losers, −$116.
9. **Holding time bucket 10–30 s** on exectest = −$55.01 of its −$47.72 total
   (worst streak 11 consecutive losses; 13 trades, WR 7.7%).

## 2. The four provisional gates (v1.9.8 spec, re-applied in v1.9.9) — FALSIFY THESE

Implemented in `engine/paper_live.py` as `HOST_GATES_DEFAULTS` (profile-overridable
via `PROFILES[x]["gates"]`). All were selected by an OFFLINE IN-SAMPLE simulation over
the v150 ledger — in-sample selection bias is acknowledged; they need out-of-sample
validation on fresh ledger.

| Gate | Implementation (verify exact code) | Sim claim | How to falsify |
|---|---|---|---|
| G-1 `early_scratch` | adverse ≥ `early_scratch_bps`(3.0) for ≥ `early_scratch_min_elapse_s`(2.0s), runner MFE < `early_scratch_max_mfe_bps`(1.0) → taker exit, bypasses min_hold_s | +$222 | count G-1 fires on fresh ledger, measure net effect incl. fees; check MFE definition (touch-mark, includes half-spread) |
| G-2 `post_exit_cooldown` | `post_exit_cooldown_s`(60) armed on EVERY close; survives restarts (restored from runner state) | removes −$413.59 churn | measure whether the entries it blocks would have been winners (markout the blocked entries at +30/+150 s — journal infrastructure exists) |
| G-3 hour soft-gate | UTC hour in (21,22,23) → size × `soft_gate_hour_size_mult`(0.5) | 64.9% of losses were in those hours | is hour-of-day stable across weeks or one regime? is ×0.5 the right tax vs full veto? |
| G-4 long soft-gate | side>0 → size × `long_size_mult`(0.5) | long WR 13% vs short 28% | is the asymmetry persistent or era-specific? does halving size just halve a negative expectancy instead of fixing it? |

**Interaction risks to audit**: G-1 (taker scratch) + G-2 (cooldown) + the scratch ladder
(`consec_any` escalation) can chain: one early_scratch arms a 60s cooldown AND feeds the
ladder; 3 in a row → scratch stand-down. Is the combined downtime excessive? Does
early_scratch double-count with the existing 30s `scratch_not_paying` thesis-dead scratch?
(They use separate one-shot flags — verify no path double-exits.)

## 3. KNOWN OPEN BUGS / SUSPICIONS (unfixed — verify and fix)

1. **`os.replace` state-file error** (v1.8.1-era note): occasional `FileNotFoundError`/
   `PermissionError` on the atomic state swap under load — observed in past logs, root
   cause never confirmed (platform fs quirk vs concurrent reader). Reproduce, diagnose, fix.
2. **Guardian race window** (v1.9.5 note): the guardian spawn-poll previously had a
   ~2 s per-engine window with a 6.2 s total pass; whether the fixed version fully
   closes the double-spawn window is UNCONFIRMED (dup-guard flock should be the
   backstop — verify the flock actually holds across two different spawners).
3. **Torn CSV rows**: trades CSVs are append-mode without fsync; a crash mid-append can
   leave a partial row (readers tolerate it — verify, and check no analytics tool breaks).
4. **Watchdog `commitMirror` runs synchronous `spawnSync` git commands** (up to ~40 s
   stall of the event loop every 30 min) — benign today but can delay a tick; consider async.
5. **`ensureState` sentinel** is a single file (`honest_BTCUSDT.json`); partial wipes
   restore only missing files now (fixed in v2) — verify the fix.
6. **Stale `__pycache__` replant**: two engine generations died in Dec 5–8 crash-loops
   to `TypeError: UtilityEngine.__init__() got an unexpected keyword argument
   'maker_fee_bps'` running CORRECT source through ANCIENT cached bytecode. The pyc-canary
   (`_pyc_canary()` in the host) + `PYTHONDONTWRITEBYTECODE=1` + watchdog purge are the
   defense — audit for remaining holes (canary checks only a fixed field subset).
7. **exectest v150.csv era** has 23 rows missing signal-forensic columns (14-col legacy
   header) — analytics must dedupe eras by (exit_ts, side, entry_price, pnl, reason).

## 4. The OFFLINE gate-sim verdicts (already REFUTED — do not re-propose)

Refuted with simulation on the same ledger (numbers in `research/AUTOPSY-SUMMARY.md`):
- **TP restructure** (any tested variant): −$722..−$941 worse.
- **p_win admission gate**: no threshold turns the ledger positive.
- **e_move gates, BOTH directions**: the relation is inverted (less pre-entry
  movement → better outcome), so both "block high e_move" and "block low e_move" failed.
- **Flip-only cooldown**: negligible.
- **TP fee floor**: negligible.
- **No combination turned the ledger positive.** Best combos: −$1.56 (n=25) and
  −$37.61 (n=33, PF 0.71). The honest conclusion: PATCHING admission cannot save a
  signal with zero edge — the signal needs redesign or retraining.

## 5. AUDIT CHECKLIST (the systematic pass)

**A. Look-ahead / causality (package + host)**
- Every feature uses only completed bars / realized prints (check `live.py` bar
  closing, `flow.py` wall-second grid, `hawkes.py` decay windows).
- `dec.price` is the engine's RESTING limit at decision time, never the next print.
- The host's `runner_mfe_bps` ratchet and MFE are computed from quotes that existed
  at the time (no retroactive marks).

**B. Fee & fill realism (host `PaperBook`)**
- Bybit linear non-VIP: taker 5.5 bps, maker 2.0 bps per side (VENUE_FEES) — verify
  against current Bybit tiers (they may have changed).
- Maker-TP fills require STRICT trade-through (`bid > tp_px` for longs) — is that
  realistic for a resting limit? (A real resting order fills on touch; strict
  trade-through is CONSERVATIVE — quantify the fill-miss cost).
- Stop path: taker + `stop_slippage_bps` — audit the slippage constant vs realized.
- Entry fills book at the ENGINE's resting limit — but nothing models QUEUE POSITION
  or partial fills. How much edge does that fabricate?

**C. State machine & persistence**
- `write_state` uses PID-unique tmp + `os.replace` (atomic) — find the remaining race.
- Open-position re-attach across restarts (`position_restored`): stop/TP levels
  restored unchanged; ratchet/scratch flags (`ratcheted`, `scratched`,
  `early_scratched`) do NOT survive — a restart mid-trade resets those one-shots.
  Consequence? Quantify.
- `engine_ledger_rebased` / `engine_streak_rebased` re-basing logic: engine's internal
  counters re-based to the venue-true CSV — check for drift bugs after era rotation
  and dedup.

**D. Concurrency & infra**
- Single-instance flock: verify a second engine with a DIFFERENT spawner (dashboard
  ensure vs watchdog) actually exits clean.
- Watchdog hang-recovery (`HANG_RECOVERED`): after SIGKILL it respawns in the SAME
  tick — verify no overlap window where two processes hold the state file.
- Crash-loop cooldown: a systematically failing spawn (missing module) must not
  poison the detector (v2 pre-flight fix) — try to break it.

**E. Analytics integrity (research/)**
- Re-run `research/autopsy_all.py` and `postmortem.py` on `state/*_trades*.csv` —
  do you reproduce the numbers in `research/AUTOPSY-SUMMARY.md`? Any dedupe or
  era-merge discrepancy changes every conclusion.

**F. The markout journal is EMPTY (`*_markout.jsonl`)**
- Designed to record every SIGNAL-QUALITY veto and mark it out at +30/+150 s.
- It has ~zero rows because vetoes rarely fired in the surviving telemetry era
  (and one restore-wipe lost the 07:00–21:13 UTC window). The infrastructure is
  UNTESTED in production — audit `journal_vetoed_entry` / `service_markouts` for
  correctness (t0 base, mid marks, pending-overflow eviction) BEFORE trusting its
  future output.

## 6. Suggested experiments (highest information per hour)

1. **Reproduce the ledger stats** from raw CSVs (A-E above) — establishes your
   analysis pipeline is sound.
2. **Counterfactual replay** with `engine/replay.py` + the v150 trades: does
   re-simulating with the 4 gates ACTIVE reproduce the sim's +$222 / churn-removal
   claims out-of-sample on the post-2026-12-08 ledger as it accumulates?
3. **p_win retrain feasibility audit**: the calibrator's ring + admission-time
   forensics (p_win_entry, p_stop_entry, ic_*, flow z's, l2_imb_z now logged on
   every trade) — is there ANY feature subset with real out-of-sample IC > 0?
   (Honest hypothesis: no — then the engine should stand down honestly rather
   than donate fees.)
4. **Fee-floor math**: with blended RT ~6.1 bps and realized MFE 8.05 bps, the
   entire tradeable edge band is ~2 bps wide — model what TP/stop geometry would
   even be viable AT ALL under these costs (answer may be "none at these
   horizons" — that is a valid, valuable result).
5. **Kill-list validation**: each PROFILES note documents why a gate exists
   (e.g. exectest `min_entry_gap_s=60`, `min_ev_bps=0.0`, `cost_gate_mult=0.5`).
   Try to construct a data-driven case for removing each one.

## 7. What "done" looks like for this audit

- A verdict per gate (keep / retune / remove) with out-of-sample numbers.
- A list of confirmed bugs with reproductions and minimal patches.
- A honest go/no-go on the signal: if no feature subset shows out-of-sample edge,
   the correct recommendation is to re-purpose this infrastructure (it is
   battle-tested) around a different signal family — not to keep tuning a dead one.
