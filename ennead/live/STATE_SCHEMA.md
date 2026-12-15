# ENNEAD live state.json — dashboard contract (v2, engine v5.3)

Source of truth: `/home/z/my-project/ennead/live/state.json` (written atomically every ~2s by the dry-live supervisor). Schema additions are backward-compatible: every v1 key keeps its shape; new keys are marked (v5.x). All labels in the dashboard are Persian (fa, RTL). Numbers use Latin digits. Times render in `Asia/Tehran` (fa-IR locale).

## Top level

```jsonc
{
  "ts": 1796777174637,          // ms, state build time
  "mode": "dry-live",
  "pid": 12345,                 // supervisor pid
  "started_ts": 1796770000.0,   // secs (float) — supervisor start
  "uptime_secs": 3600,
  "interval": "1m",
  "symbols": ["BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","DOGEUSDT"],
  "engine_status": "running",   // "running" | "degraded" | "starting" | "stopped"
  "bots": [ /* 10 static bot cards, see below */ ],
  "aggregate": { ... },
  "per_symbol": { "BTCUSDT": { ... }, ... }
}
```

## aggregate

`initial_equity`, `equity`, `pnl`, `pnl_pct`, `open_positions`, `trades` (cumulative CLOSED trades across sessions), `trades_session`, `wins`, `losses` (cumulative), `win_rate` (null when no trades), `fees_total`, `symbols_alive`, `symbols_total`, `immune_alerts`, `last_bar_age_secs` (null before first bar).

## bots (static roster — render the 10 bot cards from this)

Each: `{ "id": ..., "fa": ..., "en": ..., "role": "…", "principle": "…" }`
ids in construction/wiring order: **scribe, fovea, assayer, trigger, breath, echo, gatekeeper, coroner, immune, maestro** (the Assayer is the tenth faculty, wired between Fovea and Trigger; Breath wires before Gatekeeper on `trigger.proposal` and before Echo on `candle`). Live values for the cards come from per_symbol (`bot_metrics`, bus_counts, gate state, health).

## per_symbol[SYM]

- `alive` bool, `error` string|null, `bars` int, `last_bar_ts` ms, `last_bar_age_secs` float|null, `last_close` float
- `candles`: last 240 rows, each `[ts_ms, open, high, low, close, volume, taker_buy, trades]` (1m closed bars, ascending)
- `account`: `{initial_equity, equity, session_pnl, realized, fees_total, slippage_total, open, closed_count, mark_equity, drawdown_pct}`
- `position`: `null` or `{side, qty, entry_price, entry_ref, mark, uPnL, uPnL_r, brackets:{sl,tp,sl_pct,tp_pct,side,entry,migrations,forced,entry_idx,bars_held}, opened_ts}`
- `gate`: `{state:"flat"|"open", position_id}`
- `halted`: null or the last maestro.halt payload
- `assayer` (v4): `{idx, value_multiplier [0.30..1.35], long_mult, short_mult, info_payback_bps, focus_slope_bps, trade_payback_r, cost_bps, samples, matured_total, verdict: warming|neutral|paying|fasting|probing, probe, probes_used, shadow_payback_bps|null (v5.3), shadow_samples (v5.3)}`
- `fovea`: `{ready, focus, coherence, clarity, side, focus_prev, events:{long,short}, pending:[ids], streams, leans, vrc, config, debug}` — **VRC stream keys (v5.1+): `xfer, absorb, mom, imb, rev`** (directional judges) **plus `vol, liq`** (regime judges); `vrc:{score, z, z_valid, cal_ratio (UNCLIPPED), cal_n, e_move_bps, scale_eff_bps, round_trip_bps, beta_bps, beta_eff, wfrac, payoff}`. The legacy v1 keys (`micro/vol/flow/liq/xtf`) are GONE — render from the keys above.
- `desire` (Trigger): `{long, short, ammunition:{long:[ids],short:[]}, refractory:{...}}`
- `echo`: `{armed, position_id, side, entry_idx, bars_held, thesis, last_streams, stale_bars, support_now, proposed, proposed_reason, total_below, consecutive_below, config}`
- `ledger` (Coroner): `{"cod_101":n, ...}` — full code table below
- `certificates`: last 8 `{position_id, primary, secondary[], codes[], pnl, pnl_r, exit_reason, bars_held, synthetic? (v5.x: engine-syndrome certificates)}`
- `health` (Immune): `{patrols, alerts:{pathogen:count}, inoculation_log:[], heartbeat_ages:{bot:{idx,age_bars,status,ts}}}`
- `signals`: last 40 `{seq, ts, topic, body}` — topics: `fovea.detection`, `fovea.conflict`, **`fovea.shadow` (v5.3)**, `assayer.lens`, `trigger.proposal`, `echo.proposal`, `breath.brackets`, `breath.hit`, `breath.alarm`, `gate.opened`, `gate.closed`, `gate.rejected`, `coroner.cod`, `coroner.alert`, `immune.alert`, `immune.antibody`, `scribe.anomaly` (v5.1), `maestro.halt`, `maestro.resume`, `maestro.patch`
- `trades`: last 14 closed PositionRecords of the CURRENT session (synthetic rows excluded from the display list) — exit_reason fa map: `thesis_decay→میرایش تز`, `opposing_focus→تمرکز مخالف`, `silence_timeout→اتمام سکوت`, `sl→حد ضرر`, `tp→حد سود`, `shock→شوک`, `maestro_force→بستن اجباری`, `restart_settlement→تسویه‌ی ری‌استارت`, **`restart_seal→مهر ری‌استارت` (v5.3)**; rows with `"synthetic": true` are mark-to-market bookkeeping, never strategy outcomes
- `trades_session` / `trades_total` / `wins_total` / `losses_total` / `win_rate_total`
- `persist`: `{cash, peak, fees_total, slippage_total, realized, closed_count, trades_total, cum_trades, cum_wins, cum_losses, position, position_side, last_close, last_bar_idx, maestro:{consec, tilt_halts, halted, halt_reason, resume_idx, halted_daily, patches[]}, fovea|null (v5.3 F1: ScaleLearner state, only while `fovea.scale_persist` is armed), immune|null (v5.3 I2: cumulative alert/triage tallies, only while `immune.persist_tallies` is armed)}`
- `scribe`: `{journal_lines, by_topic, path, session_stamp}`
- `bot_metrics` (v5.1): per-bot live metrics dict — the agent-state trove the dashboards must render:
  - `fovea`: `vrc_cal_ratio` (unclipped), `vrc_cal_n`, `vrc_scale_eff_bps`, `vrc_scale_rescales`, `vrc_blocked_{z,edge,cost,direction,z_warmup,ic_dishonest,total}`, `vrc_candidates`, `scale_learner {samples, ewma_scale, rescales, ready}`, `judge_payoff_ewma`, `shadow_published`/`shadow_blocked_*` (v5.3), `scale_learner_restored` (v5.3)
  - `breath`: `bracket_learner {adverse_p88_ewma, favorable_p80_ewma, shock_on_favorable_rate, shock_mult_suggested}`, `forced_brackets`, `breath_vetoes`, `sl_hits`, `tp_hits`
  - `echo`: `horizon_learner {multiplier, labels, reason}`, `counterfactual_pending`
  - `gatekeeper`: `rejected_<reason>` counters (incl. `rejected_forced_bracket` v5.3 G1), `entry_ref_bar_age` (v5.3 E1 — 0 = honest same-bar fill), `value_mult_applied`, `risk_multiplier`, `sl_overshoot_buffer` (v5.3 G2, present when armed)
  - `coroner`: `cod_<code>_count`, `alerts_cod_<code>`, `triage_baselines` (learned Poisson baselines)
  - `immune`: `pathogen_triage {recipe: {applied, worked, failed, verdict}}`, `engine_silent_alerts`, `health_restored` (v5.3)
  - `maestro`: `patch_memory {patches[]}`, `patch_memory_alert`, `cadence_pinned`, `cadence_pinned_blocker` (v5.3 M1 — the dominant actual rejection source: `z|edge|cost|ic_dishonest|cadence|gate:<reason>|unknown`)
  - `scribe`: `anomaly_watcher`, `anomalies_raised`
  - `assayer`: `value_multiplier`, `shadows_seen`, `shadow_matured` (v5.3)
- `bus_counts`, `feed`, `session_dir`: as v1.

## CoD ledger codes (coroner)

| code | label (en) | fa | class |
|---|---|---|---|
| 101 | stale_detection | تشخیصِ کهنه | trade |
| 102 | chop_conflict | برخوردِ رنج | trade |
| 103 | breath_forced | نفسِ مصنوعی | trade |
| 104 | shock_death | مرگِ شوکی | trade |
| 105 | silence_timeout | اتمامِ سکوت | trade |
| 106 | echo_lag | تأخیرِ پژواک | trade |
| 107 | whipsaw_reentry | بازگشتِ شلاقی | trade |
| 108 | stop_death | مرگِ استاپ | trade (v5.0) |
| **109** | **toll_donation** | **هدیهٔ عوارض** | trade (v5.3 C1 — fees+slippage ≥ `coroner.toll_donation_fee_mult` × \|gross move\|) |
| 190 | zero_cadence | سکوتِ کادنس | engine syndrome (synthetic; no corpse) |
| 191 | calibration_death | مرگِ کالیبراسیون | engine syndrome (synthetic) |
| **192** | **calibration_recovery** | **بهبودِ کالیبراسیون** | engine syndrome (v5.3 C3 — cal ratio back ≥1.0 with cal_n≥60 after a 191 era; synthetic, excluded from learned Poisson baselines) |
| 199 | idiopathic | بی‌علت | trade |

## The fovea.shadow signal topic (v5.3 F2)

`{"idx", "side", "score", "focus", "blocked_by": "z|edge|cost|ic_dishonest", "z", "e_move_bps", "cal_ratio", "cal_n", "ts"}` — a candidate fovea blocked at its own gates, published ONLY while `fovea.shadow_detections` is armed (default 0: topic absent). Measurement, never money: Trigger does not subscribe; the Assayer matures these into its markout rings (`shadow_payback_bps`, `shadow_samples` on the lens).

## v5.3 config keys (all default-off / default-current; live.json promotes only after A/B)

| key | default | effect when armed |
|---|---|---|
| `gatekeeper.entry_ref_audit` | 0 | warn-level audit log at every open: entry_ref vs close[entry_idx] |
| `gatekeeper.reject_forced_brackets` | 0 | G1: gate rejects clamped (forced) brackets — "forced_bracket" |
| `gatekeeper.sl_overshoot_buffer` | 0.0 | G2: effective SL distance for sizing ×(1+buffer) — stop-outs ≤ 1R |
| `engine.seal_orphan_on_stop` | 0 | RS: settle an open position mark-to-market at engine stop (synthetic `restart_seal` row) |
| `fovea.scale_persist` | 0 | F1: ScaleLearner state rides the persist block; restored after the warm-up replay |
| `fovea.shadow_detections` | 0 | F2: publish `fovea.shadow` records for gate-blocked candidates |
| `coroner.toll_donation` | 0 | C1: enable CoD-109 classification |
| `coroner.toll_donation_fee_mult` | 2.0 | C1: toll ≥ mult × \|gross move\| certifies 109 |
| `coroner.learn_syndrome_baselines` | 1 | C2: 1 = v5.2 (syndromes teach the learned baselines); 0 = synthetic records never teach the alarm |
| `immune.persist_tallies` | 0 | I2: cumulative alert/triage tallies ride the persist block |

E1 (entry-reference honesty) is a code fix, not a key: the candle is published to the bus BEFORE fovea processes the bar, so `gate.opened.entry_ref == close[entry_idx]` on every fill (`entry_ref_bar_age == 0`).

## Dashboard requirements

- Poll `/api/state` every ~2.5s; the API route reads the JSON file server-side (no-store).
- Candlestick charts: lightweight-charts **pinned @4.2.3**. time = ts/1000. Volume histogram on a separate pane/overlay. Price lines: entry / SL / TP from `position.brackets`. Markers at gate.opened/gate.closed (match by idx→time).
- Handle ALL nulls gracefully (`position: null`, `win_rate: null`, `halted: null`, empty candles, `shadow_payback_bps: null`, absent `persist.fovea`/`persist.immune`).
- New v5.3 cards worth rendering: dominant blocker (`bot_metrics.maestro.cadence_pinned_blocker`), shadow stream health (`bot_metrics.fovea.shadow_published`, `assayer.lens.shadow_samples`), ledger codes 109/192, `gatekeeper.entry_ref_bar_age`.
