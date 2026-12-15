# Debug Session 2026-12-14 (~03:00-04:30 UTC) — dashboard freeze, measurement bugs R1-R4, 8-arm A/B

TL;DR (فارسی): فریز داشبورد = فریز/ری‌سایکل سندباکس ساعت ~01:15 UTC (همهٔ پروسه‌ها مردند، آینهٔ عمومی ~۲۵ ساعت کهنه شد) → احیای کامل. چهار باگ اندازه‌گیری (R1-R4) در کد فیکس شد. A/B هشت‌دسته‌ای روی ۸۳ ساعت دادهٔ واقعی: با عوارض ۱۳bps هیچ شلی از گیت‌ها معامله تولید نمی‌کند؛ گلوگاه هندسهٔ براکت تنفس است (کف SL 0.38٪ در برابر P88 واقعی 0.10-0.14٪ → همهٔ براکت‌ها forced → وتوی صداقت). تنها BR2 (گیت‌های آزمایشی + باند SL 0.12-0.35٪/TP 0.10-0.30٪ + میکر ۴bps) معامله می‌دهد → روی موتور آزمایشی اعمال شد (live-experiment.json v5). موتور لایو دست‌نخورده و صادق می‌ماند.

## 1. Dashboard freeze — root cause
- Sandbox froze ~01:15 UTC (last pusher ok 01:15:32; state last write ~01:15:10); hard recycle ~03:06:51 UTC killed everything; public mirror (ennead-engine-stdz.zai-ai.site) went ~25h stale (user screenshot).
- Fix: `revive_stack.sh all` at 03:09 UTC — engine, pusher, watchdog, VRC engines, exp engine, dashboard all up; mirror age 1s, dash 200. Keepers (300s cron + dashboard stack-reviver + revive_stack) cover engine/pusher/dash; a FROZEN sandbox is unfixable from inside (cron dispatcher cannot fire).

## 2. Measurement bug fixes applied (v5.3.2 R1-R4) — code fixes, NOT gate loosening
- R1 `bots/fovea.py::_ring_payoffs`: ring maturity now counts INFORMATIVE samples only (|t|*|r|>0). Was: 60 zero samples declared maturity and 1-3 real samples published +/-1.0 exactly (BTC xfer pinned -1.0 for 224 windows, starving the only fleet-positive-IC judge).
- R2 `ai/adaptive.py::RingSignificance.floor_for`: removed horizon double-count (se = sigma*sqrt(2h/n), not sigma*sqrt(2h/(n/h))). Was: floor pinned at 1.0 forever → wfrac collapsed for every honest judge.
- R3 `ai/agents.py::ScaleLearner.suggest`: v<=0 (anti-predictive) returns current — no more fabricated "honest" 5bps scale from clip(v,5,60); the ic_dishonest block now stands honestly.
- R4 `ai/agents.py::ScaleLearner.observe`: rescale cooldown advances per matured sample (~1/bar). Was: counted in suggest() which fires only on ~5-8% of bars → ladder frozen for days (ETH learner estimated honest scale 43-129bps but could not re-adopt).
- Backups: `ennead/backup-v54-measurement-fixes/`. Live.json UNCHANGED (A1 rejected — see 4).

## 3. Autopsy (7 record trades: 1W/6L; state -64.24 vs journals -58.78)
- All 6 losses carry primary CoD-103; SL exits average -1.995R (2x nominal bracket); the only win +0.01R; expectancy -0.84R.
- Friction: record-era cost 20.58 = 35% of net loss; all-time fees = 65.9% of |PnL|.
- ACCOUNTING BUG (follow-up): state aggregate pnl -64.24 / fees 38.03 vs journal-derived -58.78 / 15.83 (+22.20 fees unexplained). Audit `data/account.py` vs `runs/live/*/trades.jsonl`.
- ORPHANS (follow-up): 20 gate.opened never closed; 5 closed trades exceeded max_hold 12 without a max_hold exit; SL fills up to 28.3bps beyond bracket (pessimistic fill, up to 78% of SL distance).
- 6 synthetic harness sessions (1970 epochs) quarantined to `runs/live/_quarantine-synthetic/`.

## 4. A/B verdict — 8 arms, 83.3h real Binance 1m tape (2026-12-10 16:01 → 12-14 03:20 UTC), artifacts: `RELEASES/runs/ab-gates-20261214/`
- A0 baseline 13bps: 0 trades. A1 taker-relaxed (z1.2/edge.08/cgate1.15/focus.18/theta.22): 0 trades. A2 maker-relaxed 4bps: 0 trades. A3 live-gates+maker: 0.
- Root blocker = breath geometry: SL floor 0.38% vs measured P88 adverse 0.10-0.14% → every bracket clamped → forced → v5.2 honesty veto → `missing_brackets` on 100% of proposals (EXP arm: 59 proposals, 0 trades).
- BR2 (EXP gates + SL 0.12-0.35% / TP 0.10-0.30% + 4bps maker): 3 trades / 83h, avgR -0.084, maxDD 0.08% — the only tradeable combo → applied to the EXPERIMENT engine only (`live-experiment.json` v5).
- LIVE conclusion: 13bps taker toll cannot pay in this regime (measured info payback ~3.7bps; blocked-shadow markouts confirm the cost gate blocks correctly). Live silence is HONEST unless volatility returns (P88 >= ~0.38%) or execution moves to maker (realdata research: 181/181 maker fills, passive +$110 vs taker -$696).

## 5. Follow-ups (next sessions)
1. Audit account fee/pnl aggregation (state vs trades.jsonl discrepancy).
2. Orphan-position settlement on session end + enforce max_hold_bars.
3. Maker-execution research for a future live profile (BR2-style: honest band + 4bps).
4. Monitor exp engine (BR2) trades for lifecycle bugs; report each trade.
5. Watch live scale re-adoption post R3/R4 (ETH/XRP learners estimate 43-129bps; expect possible `scale rescaled` stderr lines within ~3h + honest e_move at cost-gate scale).
