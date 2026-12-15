# ENNEAD v5.3.1 — «بازچرخشِ نردبانِ مقیاس» (Ladder Re-arm)

Released 2026-12-13. Rollback anchor: `RELEASES/ennead-v5.2/` + restore
`ennead/configs/live.json.v53-backup` (the pre-v5.3.1 live config), restart.

## Summary

One key, one handler, zero gate changes. v5.3 shipped the W1 rescale cap
(`_SCALE_RESCALES_CAP = 6`) and the F1 persistence that chains the
ScaleLearner state across recycles — but the counter had NO reset path
anywhere: one full death->recovery cycle (CoD-191 -> CoD-192) permanently
exhausted the ladder, so a SECOND mismeasurement era could never re-learn
its honest scale and the `ic_dishonest` block would stand forever (honest,
but needlessly deaf — the exact lock the v5.1 D1 cure existed to break).

- **v5.3.1** `fovea.scale_reset_on_recovery=1` — the coroner's CoD-192
  `calibration_recovery` certificate (unclipped ratio >= 1.0 on a mature
  ring, n >= 60) is the one event that PROVES the currently adopted scale
  measures healthy again; it re-arms the W1 budget to 0. Evidence-backed
  by construction, and every later rescale still pays the full W1
  discipline (materiality >= 20%, learner cooldown 200, the same hard cap).
  Pure state repair: no gate loosened, no threshold touched. Default 0 =
  bit-identical v5.3 behaviour (proven, see below).

## Engineering review context (the two live leftovers)

1. **The "endless rescale loop" (SOL/BTC)** — verified CONTAINED by v5.3:
   0 live-bar rescales in the current 70-min session; journals record zero
   live rescale events ever (all engine.log churn is warmup-replay stderr,
   bounded <= 6/symbol and overwritten by the F1 restore).
2. **BTC calibration death (CoD-191)** — machinery verified intact: honest
   quarantine while the ring re-measures at the persisted 60 bps scale,
   CoD-192 recovery certificate armed. The block is CORRECT (realized 1m
   moves do not pay the 13 bps toll; unclipped ratio was -0.08). This
   release closes the remaining lifecycle gap so a recovered BTC can fall
   ill and heal again without human code surgery.

## A/B verdict (all gates PASS)

| gate | result |
|-----|--------|
| unit handler (inert-off / ignores non-192 / re-arms on 192) | PASS 3/3 |
| full harness rerun, key absent (G0 determinism) | PASS |
| G1 B52 reproduces v5.2 A1 (10 runs) | PASS |
| G2 entry honesty | PASS |
| G3 ic honesty (hard) | PASS — 0 violations |
| G4 loss non-regression vs B52 | PASS |
| G5 bit-identity Z0==E1 (patch inert with key absent) | PASS |
| G6 observability (shadow/cod keys/blockers) | PASS |
| R1 arm (key ON, both frozen windows, 10 runs) | decision paths IDENTICAL 10/10 — 0 trades, 0 proposals, same scales, same ic-blocks; the only delta is the re-arm counter itself, with 7 certified CoD-192 re-arms and 4 post-recovery re-learn rescales exercised on the real tapes |

Harness: `scripts/ennead_v53_validation.py` (archived pre-patch results at
`scripts/v53-validation-results.archive-pre-v531.json`), R1 arm:
`scripts/v531_r1_validation.py`, unit: `scripts/test_scale_reset_v531.py`.

## Rollback

1. `scripts/ennead-live-stop.sh`
2. restore `RELEASES/ennead-v5.2/` over the worktree
3. `cp ennead/configs/live.json.v53-backup ennead/configs/live.json`
4. `bash revive_stack.sh all`

## Layout

Identical to v5.3 (no new files): `bots/fovea.py` +1 subscription, +2
methods; `configs/live.json` +1 key. Package:
`ennead/{__init__,engine,core,data,bots,tools,ai,examples,configs,agents,
README,RELEASE-NOTES}` — no `live/`, no `runs/`, no state.
