# INDEPENDENT CODE REVIEW — v1.9.9 gates rebuild (2026-12-08)

Adversarial review pass by an isolated subagent (not the author) over the rebuilt
`paper_live.py` (v1.9.4 base + 4 gates) and `engine-watchdog/index.ts` v2.
Verbatim verdict with findings; all 4 findings were fixed immediately after.

---

## VERDICT: PASS-with-notes

Diff vs base v1.9.4: exactly 15 hunks, all expected (header changelog,
`HOST_GATES_DEFAULTS`, gates resolution, 5× version strings, `loss_state.post_exit_until`
init, `persist_trade` arming, G-1 block, G-2 veto branch, G-3/G-4 multipliers,
engine_enter fields, runner persistence). `py_compile` OK. The 7 `gates[...]` keys used
at runtime are exactly the 7 defined — no typo/KeyError risk; `gates` resolves before the
closures that use it.

- **G-1 math verified numerically for long+short**: `_unreal = side*(mark/px-1)*1e4`
  with `mark = mid − side*half` is negative on adverse for BOTH sides; `<= −3.0` fires
  only on ≥3 bps adverse. Placement: after bracket checks (stop priority preserved) and
  the maker-exit window, before the 30 s thesis scratch. One-shot flag `early_scratched`
  is separate from `scratched`. Taker fee, `eng.report_exit`, `persist_trade` all
  called. Position-restore path sets `entry_ts_dt` so restored positions compute age.
- **G-2**: armed on every close — all 7 exit paths route through `persist_trade`.
  Veto branch ordered after the existing cooldowns, calls `abandon_position`, logs
  `entry_skipped` with `why="post_exit_cooldown"`. Correctly NOT in
  `MARKOUT_JOURNAL_REASONS`.
- **G-3/G-4**: `time.gmtime().tm_hour` (true UTC), tuple membership (21,22,3),
  long-only side tax, multipliers applied multiplicatively at the single `size_usd`
  site — no double application. Neither profile overrides `gates` → defaults apply to
  both honest + exectest.
- **Watchdog v2**: `resolvePy` fallback; pre-flight before history push fixes the
  sync-ENOENT poisoning; `mirrorState` skips `.lock/.out/.tmp` so the engine's atomic
  tmp+`os.replace` writes can never be copied mid-write; passes serialized via
  `passChain`; git `spawnSync` failures are caught. engine-host / /tmp-mirror / live
  host were md5-identical at review time.

### Findings (all fixed in commit 3028f81)

1. **MINOR** `paper_live.py` — `post_exit_until` persisted but never restored
   ("survives reaps" comment was false). **FIXED**: restored from `saved_runner`
   when still in the future.
2. **MINOR** `index.ts` — an async spawn failure (interpreter vanishing between
   `resolvePy()` and `spawn()`) still recorded the spawn in history.
   **FIXED**: `childPid === null → return null` before the history push.
3. **MINOR** `index.ts` `ensureState` — single-file sentinel could trigger
   unconditional overwrite of ALL state (CSV row loss for a live engine whose
   sentinel sibling was crash-looping). **FIXED**: restore only MISSING files.
4. **MINOR** `index.ts` — the durable `engine-host/paper_live.py` was never re-synced
   from the live host (future host edits would silently revert on restore).
   **FIXED**: `mirrorState` now syncs `engine-host/` too.

### Accepted-as-is (nits, no action)

- G-1's adverse mark is the touch mark (mid − side·half): gate effectively requires
  3 bps + half-spread adverse — consistent with the ratchet/thesis-scratch marks,
  slightly more conservative than the sim's nominal "3 bps" on wide-spread symbols.
- `commitMirror` uses synchronous `spawnSync` (≤40 s event-loop stall every 30 min).
- Trades-CSV mirroring can catch a torn final row (append is not atomic); boot
  readers tolerate it.
- G-2 arming sits after the CSV append in `persist_trade`; a CSV-write failure would
  skip the cooldown arming (pre-existing failure shape for all closes).

### Recommendation carried forward

Re-evaluate the provisional gates after 1–2 weeks of fresh ledger; the `early_scratch`
reason bucket is already wired into `Weakness.by_reason` for that autopsy.
