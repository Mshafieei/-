# ENNEAD v5.1 — «هوشِ اختصاصی» (Dedicated Intelligence)

Released 2026-12-11. Rollback anchor: `RELEASES/ennead-v5.0/` (byte-identical
snapshot of the previous live tree — restore it and restart to revert).

## Summary

Every bot now has its own dedicated AI micro-agent — **11 agents** in
`ennead/ai/agents.py`, built on the v5.0 primitives (`EWMA`, `AdaptiveBand`,
`RingSignificance`) and honoring the unchanged constitution: a cold learner is
exactly the config constant, every learned value is published through
`record_metric` / `state()`, and an agent failure can never kill its bot.
The **fovea** measurement scale became honest (least-squares scale learner
replacing the statistically wrong ratio-EWMA, with dual-pin floor/ceiling
recovery so a mismeasured scale is re-learned from **both** clip pins);
**judge credit** uses real significance floors instead of a fixed payoff
cliff; the **assayer's** warming-deadlock probe hole is closed. The
**trigger** gained a quality floor (total focus >= 1.2×theta_eff — one
marginal detection can no longer spend live ammunition alone) and an
outcome-learned theta multiplier. The **breath** shock multiplier now adapts
from favorable-candle shock exits. The **gatekeeper** sizes risk by the
assayer lens and the recent outcome stream. The **echo** learns from
counterfactual post-exit markouts (what would the thesis have paid had we
stayed). The **coroner** learns CoD baselines, gained **CoD-190
(zero_cadence)** and **CoD-191 (calibration_death)** engine syndromes, and a
scaled `min_signal`. The **immune** gained the **engine_silent** pathogen and
recipe efficacy tracking (retry / escalate / abandon). The **maestro's**
patches now survive restarts and escalate a pinned cadence instead of
re-walking the ladder forever. The **scribe** gained an anomaly watcher,
fsync'd ledger writes, and normalized session stamps.

## Persistence & restart fixes

- **Consec recomputed from the ledger tail on restore** — the persisted
  loss-streak counter drifted across restarts (live forensics: DOGE restored
  `consec=5` while its ledger holds 2); the restore now recomputes it from
  the durable ledger tail and logs
  `[live:SYM] consec recomputed from ledger: N (persisted said M)`.
- **Restart settlements pay into `fees_total`** and append a synthetic
  ledger row (`synthetic: true`, `exit_reason: "restart_settlement"`) — the
  restart tax is now visible instead of silently leaking equity.
- **Patch replay across restarts** — maestro's live `Config.set` patches are
  persisted in state and re-recorded + replayed onto the fresh config at
  boot (`[live:SYM] patches replayed: N (paths)`).
- **Session-stamp normalization** kills the double-append risk in journal
  and ledger paths.
- **`engine.py` log_tag crash-guard fixed** — the v5.0 crash guards printed
  `[self.log_tag]` but only `_log_tag_value` existed: the guard itself
  raised `AttributeError`.

## Validation (constitution-mandated A/B on the real v43/v4 tapes)

Same 5×1m tapes, same warmup, `live.json` params **untouched** — only the
code tree differs between arms:

| arm | trades | W/L | net | fees | notes |
|-----|--------|-----|-----|------|-------|
| v5.0 (A0) | 3 | 2/1 | **-0.33** | 5.88 | negative expectancy — fees eat the edge |
| v5.1 (B0) | 0 | — | 0.00 | 0.00 | honestly silent, full instrumentation |

v5.1 refused to trade where the evidence bar was unmet — with the new
instrumentation saying **why**: `engine_silent` alerts, CoD-190/191
certificates, and LS scale rescales (5 in the original Step-C run) instead
of v5.0's silent fee donation. Replay determinism verified (B0 twice:
identical engine reports after wall-clock normalization).

**Deploy-day symmetry fix (D1):** the validation agent found the scale
recovery engaged only from the dishonest-FLOOR pin — after a floor rescale
(e.g. 35→5) an under-sized scale pinned the calibration at the cal_max=2.0
**ceiling** and the engine locked there forever. The recovery now engages
symmetrically from both pins (same discipline: warm learner, >=20% material
difference, 200-call cooldown, session cap 6). Unit-verified (lock released,
floor path unchanged) and re-validated: B0 re-run on the same tapes — no
exceptions, no regression (still honestly silent, identical z/edge blocks,
engine_silent 15, CoD-190 110), rescales 5→9 with every symbol now ending at
a learner-adapted scale instead of the locked 5.0 (XRP: 35→5 floor, then
5→53.56 from the ceiling pin).

**Params unchanged — the evidence bar was unmet in both directions.**
Constitution honored: no gate loosened, ever.

## Rollback

`RELEASES/ennead-v5.0/` is the byte-identical rollback anchor: stop the
engine (`scripts/ennead-live-stop.sh`), restore the v5.0 tree, restart
(`scripts/ennead-live-start.sh`). The state/journal formats are
backward-compatible (v5.1 restore paths guard every v5.1-only field).

## Layout

Identical to v5.0 plus `ai/agents.py` (the 11 agents). Package contents:
`ennead/{__init__,engine,core,data,bots,tools,ai,examples,configs,agents,
README}` — no `live/`, no `runs/`, no state.
