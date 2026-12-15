# ENNEAD v5.3 — «صداقتِ ورود» (Honest Fills)

Released 2026-12-12. Rollback anchor: `RELEASES/ennead-v5.2/` + restore
`ennead/configs/live.json.v52-backup`, restart.

## Summary

One always-on correctness fix (E1) + nine promoted keys, all A/B-passed on both
frozen windows (charter v43 + losses v4, 5 symbols, 60 child runs, 288s):

- **E1 (always-on, no key)**: the engine fed Fovea the candle BEFORE
  `bus.publish(CANDLE)` — every fill priced at the PREVIOUS close, a
  look-ahead-favorable ~13bps bias. Proven on a forced-trade plumbing replay:
  v5.2 filled 0/2 honestly (+9.57 net), v5.3 filled 2/2 at the detection-bar
  close (+4.29) — the $5.28 bias is gone. Paper PnL gets worse exactly as
  honesty demands.
- **G1** `gatekeeper.reject_forced_brackets=1` — the two-key rule now also
  rejects clamped/forced geometry (defense-in-depth under
  `breath.honesty_veto`; autopsy: 6/6 losses had forced brackets, −58.78).
- **G2** `gatekeeper.sl_overshoot_buffer=0.25` — sizing inflates effective SL
  distance so a stop-out costs ≤1R (live SL exits averaged −1.28R).
- **RS** `engine.seal_orphan_on_stop=1` — open positions at engine stop are
  settled mark-to-market into the durable ledger (`restart_seal`, flagged
  synthetic) — stops the phantom fee leak (−5.46 / 22.70 fees across restarts).
- **F1** `fovea.scale_persist=1` — ScaleLearner state chains across recycles.
  Chained A/B proof: honest scales converge (BTC 5→60, ETH 7.38→60,
  DOGE 6.38→60 bps; XRP 53.56 and SOL 12.44 already there) instead of dying
  at the 5bps floor every restart.
- **F2** `fovea.shadow_detections=1` — gate-blocked detections publish
  `fovea.shadow` (never a trigger proposal) so the Assayer's markout rings get
  labels: 8272/4124 shadows published, 8241/4090 matured on the two windows —
  the samples=0 measurement deadlock is broken.
- **C1** `coroner.toll_donation=1` (mult 2.0) — CoD-109 «عوارضِ غالب»:
  fees ≥ 2× the gross move (fees were 59% of the total loss, no code named it).
- **C2** `coroner.learn_syndrome_baselines=0` — synthetic (190/191/seal)
  records stop teaching the Poisson triage (it was adapting to the pathology).
- **C3** CoD-192 «بازیابیِ کالیبراسیون» — certificate when calibration
  returns ≥1.0 at n≥60 after a CoD-191 era (fired 5× in A/B; excluded from
  baselines). Also CoD-191 now sees BOTH pins (floor and ceiling).
- **I1/I2/M1** — `dominant_blocker` telemetry on engine_silent/cod_191 alerts
  + cadence-pinned lines (truth: blockers are `edge` and `z`, NEVER theta);
  `immune.persist_tallies=1` chains alert tallies across recycles.

## A/B verdict (all gates PASS)

| gate | result |
|-----|--------|
| G0 determinism | PASS |
| G1 B52 reproduces v5.2 A1 (10 runs) | PASS |
| G2 entry honesty (E1/O1/S2 opens) | PASS — 0 violations |
| G3 ic-honesty (no trade while cal_n≥60 & ratio<0.40) | PASS — 0 violations |
| G4 O1 loss non-regression vs B52 | PASS (both windows) |
| G5 bit-identity Z0==E1 (all keys off) | PASS |
| G5 chained scale convergence | PASS (see F1 numbers) |
| G6 observability (shadow/cod_109/cod_192/blockers) | PASS |

Honest silence was preserved on both windows (0 trades everywhere — the
engine refuses to trade while its prediction is dishonest; 465 ic-blocks).
Full numbers: `scripts/v53-validation-results.json` (mirrored to
`download/ENNEAD-v5.3-validation-results.json`). Harness:
`scripts/ennead_v53_validation.py`.

## The case (forensics, this session)

- 7 closed trades: 1W/6L, −64.24 net; fees 38.03 = 59.2% of the loss
  (22.70 leaked through restart churn); every loss CoD-103 with forced=1
  brackets (100% of 2168 live brackets clamped to the band floor while the
  real 1m breath sits ~0.12% vs floors 0.35–0.55%).
- E1 look-ahead-favorable fill bias (above) — paper results were ~13bps
  kinder than reality per fill.

## Rollback

1. `scripts/ennead-live-stop.sh`
2. restore `RELEASES/ennead-v5.2/` over the worktree
3. `cp ennead/configs/live.json.v52-backup ennead/configs/live.json`
4. `bash revive_stack.sh all`

## Layout

Identical to v5.2 (no new files): `engine.py` reorder, `bots/` + `ai/agents.py`
+ `tools/` extensions, `configs/live.json` +9 keys, `live/STATE_SCHEMA.md` v2,
`agents/*.md` unchanged. Package: `ennead/{__init__,engine,core,data,bots,
tools,ai,examples,configs,agents,README,RELEASE-NOTES}` — no `live/`, no
`runs/`, no state.
