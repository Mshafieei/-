# VRC-SCALP v1.9.9 — FULL AUDIT PACKAGE

> **خلاصهٔ فارسی**: این بستهٔ کاملِ موتور اسکالپ کاغذی (پیپرترید) فیوچرز/کریپتو است —
> کد موتور + پکیج سیگنال + زیرساخت نگهداری + داشبورد + کل تاریخچهٔ استیت و معاملات +
> گزارش‌های کالبدشکافی و مستندات حمله. برای ایجنت ممیزی ساخته شده تا ضعف‌ها و باگ‌ها را
> پیدا کند. **نتیجهٔ صادقانهٔ فعلی: سیگنالِ خودِ مدل لبه ندارد** — این بسته برای یافتن
> اینکه چرا، و بازطراحی سیگنال است. همهٔ اعداد با شواهد در `AUDIT-BRIEF.md` و
> `research/AUTOPSY-SUMMARY.md` هستند.

**Package version**: v1.9.9 (RESTORE-REBUILD, 2026-12-08)
**Engine lineage**: v1.0.0 → v1.9.9 (full changelog embedded in `engine/paper_live.py` docstring header)
**Stack**: Python 3.12 (numpy/pandas) engine + Bun/TypeScript watchdog + Next.js 16 dashboard
**Market data**: LIVE Bybit public REST v5 (no API keys, no real orders — paper trading only)

---

## 1. What this system IS

A 24/7 paper-trading scalp engine running 4 independent engine processes on Bybit USDT-M
perpetuals, each starting from a $10,000 paper account:

| Engine id | Profile | Symbol | Role |
|---|---|---|---|
| `honest_BTCUSDT` | honest | BTCUSDT | production-gated engine |
| `honest_SOLUSDT` | honest | SOLUSDT | production-gated engine |
| `honest_DOGEUSDT` | honest | DOGEUSDT | production-gated engine |
| `exectest_BTCUSDT` | exectest | BTCUSDT | execution diagnostic (denser gates, halts off) |

The engine is a **host + package** split:

- `engine/paper_live.py` (v1.9.9, ~2450 lines) — the RUNNER ("host"). Owns the paper book
  (venue-true fee model, maker/taker fills, bracket authority), all HOST-side gates
  (admission vetoes, scratch ladders, cooldowns, soft-gates), state persistence,
  forensic CSV columns, capped audit logs, markout counterfactual journal, L2 shadow poll.
  Its docstring header is the complete honest changelog of every version — READ IT FIRST.
- `package/vrc_scalp/` (23 modules) — the SIGNAL ENGINE. Feature engineering, edge
  scoring, barrier/probability models (stop-hit, race-win), calibration ring, the live
  decision state machine, risk config, honest-IC measurement, flow/hawkes tape features.
  See `docs/ALGORITHM.md` for the theory and `package/vrc_scalp/research/LEDGER.json`
  for the full experiment ledger.

## 2. Package map

```
VRC-SCALP-v1.9.9-FULL/
├── README.md                     ← you are here
├── AUDIT-BRIEF.md                ← THE ATTACK BRIEF — read this if you are the auditor
├── OPS_RUNBOOK.md                ← ops: watchdog, crons, restore incidents, recovery
├── engine/
│   ├── paper_live.py             ← engine host v1.9.9 (docstring = full changelog)
│   └── replay.py                 ← offline replay harness for a captured session
├── package/
│   ├── requirements.txt
│   └── vrc_scalp/                ← signal engine package (23 modules)
├── infra/
│   ├── engine-watchdog/          ← bun mini-service: keep-alive, self-heal, mirrors
│   │   ├── index.ts              ← watchdog v2 (restore-proofing)
│   │   └── package.json
│   ├── ensure_engines.sh         ← cron-friendly one-shot engine keeper (bash)
│   └── dashboard/                ← Next.js 16 dashboard (src/ subset + configs)
│       ├── src/app/page.tsx      ← live RTL dashboard (Persian)
│       ├── src/app/api/engine/   ← state/guardian/ensure API routes
│       ├── src/components/...     ← dashboard components
│       └── src/lib/engine-alive.ts
├── state/                        ← REAL engine state as of packaging (2026-12-08 ~22:30Z)
│   ├── {engine}.json             ← full state: equity, engine export, runner, gates
│   ├── {engine}_trades*.csv      ← ALL trade eras (v130, v150, v150_2..N) — the evidence
│   ├── {engine}_weakness.json    ← engine self-computed weakness analytics
│   ├── {engine}_log.jsonl        ← capped audit event streams (lifecycle forensics)
│   └── {engine}_markout.jsonl    ← veto counterfactual journal (mostly empty — see brief)
├── research/
│   ├── AUTOPSY-SUMMARY.md        ← the full numeric ledger of both autopsies + gate sim
│   ├── REVIEW-v199.md            ← independent adversarial code review of v1.9.9 (PASS)
│   ├── postmortem.py             ← offline post-mortem tooling
│   ├── autopsy_all.py            ← runs Weakness analytics over all engines
│   ├── counterfactual_v192.py    ← counterfactual replay of specific loss chains
│   ├── test_fs_stress.py         ← 29-case adversarial stress suite (all PASS at v1.9.4)
│   ├── e2e_revive_test.sh        ← end-to-end revive test
│   └── pkg-research/             ← HYPOTHESIS.md, LEDGER.json (73KB experiment ledger), LOG.md
└── docs/
    ├── ALGORITHM.md              ← signal/algorithm theory
    ├── INTEGRATION.md            ← host↔package integration contract
    └── QUICKSTART.fa.md          ← Persian quickstart
```

## 3. How to RUN it

### 3a. Minimal: one engine, no infrastructure

```bash
cd engine && mkdir -p state
python3 paper_live.py --symbol BTCUSDT --profile honest --venue bybit --equity 10000
# add --reset-halt to clear a persisted risk halt
# add --max-hours 2 for a bounded session
```
Requirements: Python 3.12+, numpy, pandas (`package/requirements.txt`). The engine
self-creates `state/` next to itself, single-instance flocks its `state/{profile}_{symbol}.lock`,
resumes equity/engine-state/open-position from `state/{base}.json` if present.

### 3b. Full stack (as it runs in production)

1. Watchdog: `cd infra/engine-watchdog && bun install && bun run start`
   (port 3011; `/healthz`, `/` status, `/ensure` one-shot ensure pass)
2. Dashboard: standard Next.js dev server (`src/app` routes) — reads
   `realdata/state/{base}.json` every 3 s via `/api/engine/state`.
3. Engine layout expected by infra: `realdata/paper_live.py` + `realdata/state/`,
   package importable at `../vrc_scalp` relative to the host file.

> The infrastructure assumes the production directory layout
> (`/home/z/my-project/...`). Adapt the absolute path constants at the top of
> `infra/engine-watchdog/index.ts` and `infra/ensure_engines.sh` when running elsewhere.

### 3c. Offline replay / analysis (no network)

`engine/replay.py` replays a captured session; `research/postmortem.py`,
`research/autopsy_all.py`, `research/counterfactual_v192.py` analyze the durable CSVs.
All trade-history evidence for every conclusion is in `state/*_trades*.csv`.

## 4. The 4 provisional weakness-hunting gates (v1.9.8, re-applied in v1.9.9)

Born from the 144-trade offline gate-sim (see `research/AUTOPSY-SUMMARY.md`), all
config-driven (`HOST_GATES_DEFAULTS` + per-profile `gates` override), all instrumented:

| Gate | Rule | Sim evidence |
|---|---|---|
| **G-1 early_scratch** | adverse ≥3 bps for ≥2 s while runner MFE <1 bps → immediate taker scratch, bypasses min_hold_s | +$222 across ledger; 40 trades with MFE<3bps bled −$320 |
| **G-2 post_exit_cooldown** | 60 s no-entry window after ANY close | removes −$413.59 of immediate re-entry churn |
| **G-3 hour soft-gate** | entries at UTC 21/22/23 get size ×0.5 | 21–23 UTC held −$391.03 = 64.9% of all net losses (n=84) |
| **G-4 long soft-gate** | longs get size ×0.5 | long WR 13% vs short 28% |

## 5. Honest status (what the auditor must know up front)

- The engine runs 24/7 and is crash-loop-protected, restore-proofed (2 sandbox-restore
  wipes survived on 2026-12-08) and fully instrumented.
- **The ledger is negative**: 144 unique v150-era trades, net −$602.60, WR 20.8%,
  PF 0.26, expectancy −$4.18/trade. No simulated gate combination turned it positive.
- The autopsies converged on: **the signal itself is the disease** — p_win has no
  predictive power (claimed 54% vs realized 17.2%; composite AUC 0.424 — inverted),
  fees are 68.7% of net losses, TP is set ~4.4× beyond realized MFE.
- v1.9.9 state rolled back to the 2026-12-08 00:08 UTC snapshot (a restore-wipe lost the
  07:00–21:13 UTC session telemetry; equity values above are from the verified snapshot).

**Start here**: `AUDIT-BRIEF.md`.
