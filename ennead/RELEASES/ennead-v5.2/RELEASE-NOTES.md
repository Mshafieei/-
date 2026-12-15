# ENNEAD v5.2 — «وتوی صداقتِ نفس» (Honesty-of-Breath Veto)

Released 2026-12-12. Rollback anchor: `RELEASES/ennead-v5.1/` (byte-identical
snapshot of the previous live tree — restore it, revert the one live.json key,
restart).

## Summary

One change, one flag. `breath.honesty_veto` (now 1 in live.json): a
provisional bracket the band had to CLAMP (`forced`) is no longer published —
Breath refuses to hand Gatekeeper a geometry the market itself never offered,
Gatekeeper's two-key rule rejects the proposal (`missing_brackets`), and the
engine stays honestly silent instead of trading clamped geometry. New metric
`breath_vetoes`; new log line `breath veto:`. Migrations on LIVE positions
are untouched (a held position always keeps its ratchet). Code default is 0
(off) — the live.json key is the only thing that arms it.

## The case (why)

- Live forensics (Dec 10-11 ledger): 7/7 durable trades had forced brackets;
  6 losses, tp_hits=0, net -58.78 USD with 38.03 fees. CoD-103 (band fight)
  rode 6/7 corpses; primary CoD-108 stop-death x4.
- Band vs breath on BOTH real windows: the market's raw breath (p88 adverse
  x1.05 / p80 favorable x0.95 over 40 bars) sits at median ~0.12% / ~0.10% —
  99-100% of it BELOW the band floor [0.38, 0.70] / [0.50, 0.85]. The floor
  is not arbitrary: it is the cost gate restated as geometry (13 bps
  round-trip / 0.35 max cost share = ~0.37% minimum payable stop). So on
  these windows "forced" means precisely: the real breath cannot pay the
  toll — and the only honest answer to that is silence, not a clamp.
- v5.1 already enforces this honesty at the ENTRY layer (ic_dishonest); the
  veto is its twin at the GEOMETRY layer. No entry gate, threshold, cost
  param, or IC param was touched.

## A/B (constitution: real tapes, params on /tmp copies, harness never touches live.json)

4 arms x 5 symbols x 2 windows (charter v43 + losses v4). Arms A1/V1 run the
v5.1 worktree (veto off/on); arms C50/CV0 run a byte-copy of the frozen v5.0
release spliced with the same veto (the only tree that trades on these
tapes), via `/tmp/v52val/roots/v50v` — the frozen release itself untouched.

| arm | code        | veto | charter: tr / net | losses: tr / net | forced | vetoes | rejMiss |
|-----|-------------|------|------------------|------------------|--------|--------|---------|
| A1  | v5.1        | off  | 0 / 0.00         | 0 / 0.00         | 0      | 0      | 0       |
| V1  | v5.1        | ON   | 0 / 0.00         | 0 / 0.00         | 0      | 0      | 0       |
| C50 | v5.0 splice | off  | 3 / -0.33        | 3 / -0.33        | 10/7   | 0      | 0       |
| CV0 | v5.0 splice | ON   | 0 / +0.00        | 0 / +0.00        | 0      | 11/5   | 10/5    |

- Safety: V1 == A1 exactly on both windows (the veto is dormant while breath
  is not consulted — v5.1's silence is upstream: 0 trigger proposals).
- Splice integrity: C50 reproduced yesterday's frozen-v5.0 A0 numbers on all
  10 runs — the splice changed nothing but the dormant flag.
- Efficacy: every trade the veto removed (3 + 3) had a forced bracket, and
  every removed set was net-negative (-0.33 -> 0.00 on both windows, fees
  5.88 -> 0.00).
- Live counterfactual: the veto would have refused all 7 forced entries of
  the Dec 10-11 ledger — net -58.78 -> 0.00, fees 38.03 -> 0.00.

Verdict: PASS — promoted to live with `breath.honesty_veto=1`.
Full numbers: `scripts/v52-validation-results.json`; harness:
`scripts/ennead_v52_validation.py`; splice: `scripts/v52_splice_v50.py`;
evidence pack: `scripts/evidence_v52.py`.

## CoD-191 SOL adjudication (the parallel decision of this session)

SOL's calibration is tape-reproducibly dead: live `vrc_cal_ratio` -2.23 with
`cal_n=240`, pinned 271 consecutive bars, 4 certificates, 2 immune alerts;
v5.1 replay on the charter tape: 14 certificates, 0 detections, 114
IC-blocks. A NEGATIVE calibration is anti-correlated prediction — no scale
rescale can fix a sign (SOL's learner: rescales=0, ready, ewma_scale -80.75).
Decision: **acknowledge honest silence**; no patch (CoD-191 is
investigative-only by constitution, empty patches by design); SOL stays
listed and self-silences through the ic_dishonest gate; revisit when the
regime changes. Full record:
`download/ENNEAD-cod191-sol-adjudication.json`.

## Rollback

1. `scripts/ennead-live-stop.sh`
2. restore `RELEASES/ennead-v5.1/` over the worktree
3. set `breath.honesty_veto` back to 0 (or remove the key) in
   `ennead/configs/live.json`
4. `scripts/ennead-live-start.sh`

## Layout

Identical to v5.1 — no new files; `bots/breath.py` +~20 lines (veto branch +
seeded metric), `configs/live.json` +1 key. Package contents:
`ennead/{__init__,engine,core,data,bots,tools,ai,examples,configs,agents,
README}` — no `live/`, no `runs/`, no state.
