# ENNEAD v5.3 — STRENGTHENING MAP (IMPLEMENTATION PLAN)

Task 5-a (ENGINE STRENGTHENING MAP). READ-ONLY deliverable: this file.
Base tree: `/home/z/my-project/ennead/` = v5.2 (`RELEASES/ennead-v5.2/`).
Rollback anchor for everything below: `RELEASES/ennead-v5.2/` (byte-identical restore + revert live.json keys).

---

## 0. LIVE EVIDENCE BASE (verified 2026-12-12, `ennead/live/state.json` + `runs/live/*/trades.jsonl`)

| fact | value | source |
|---|---|---|
| cumulative trades | 7 = 1W / 6L, net **-64.24**, fees **38.03 (59% of loss)** | `state.json.aggregate` |
| loss anatomy | 4 × `sl` (avg **-1.28R** — worse than the promised exactly-1R), 2 × `shock` (-0.43R, +0.01R), 1 × `thesis_decay` (-0.44R) | `runs/live/*/trades.jsonl` |
| forced brackets | **7/7 trades `forced=1.0`** | same ledger |
| current session | 360 bars (350 warmup + ~10 live), **0 proposals, 0 detections**, focus 0.00–0.04 | `state.json.per_symbol` |
| fovea blockers (per symbol, live) | `vrc_blocked_z` 91–182, `vrc_blocked_edge` 49–92, `vrc_blocked_cost` 8–23, `vrc_blocked_ic_dishonest` 8–17 (SOL/XRP); VRC candidates that passed all gates: ETH 3, SOL 1, XRP 2 — then the focus 0.20 crossing gate suppressed them all | `bot_metrics.fovea.vrc_blocked_*` |
| calibration state (raw `vrc_cal_ratio`@n) | BTC **-0.26**@179 (dead; was -3.34@76), ETH **+13.17**@132 (pinned at 2.0 ceiling, scale locked 5), SOL **+2.58**@229 (ceiling), XRP **+0.67**@240 (scale 25.5), DOGE **+9.55**@145 (ceiling, scale locked 5) | `bot_metrics.fovea` |
| scale rescales | 1 per symbol (`vrc_scale_rescales=1`), `vrc_scale_eff_bps=5` on BTC/ETH/SOL/DOGE | same |
| theta | `trigger.theta_hi` pinned at cadence floor **0.20**, `cadence_pinned=2` reviews, 0 adjustments | `bot_metrics.maestro` |
| assayer | all 5 symbols `verdict=warming, samples=0, probes_used=0` | `state.json.per_symbol.assayer` |
| syndromes | CoD-190 ×4 on ALL symbols; CoD-191 on BTC/SOL/XRP; 0 scribe anomalies raised | `per_symbol.ledger`, `bot_metrics.scribe` |
| **entry-reference bug (verified)** | SOLUSDT `pos-000770` (win2 C50 tape): `entry_price=62.04069` = `close[769]×(1-1.5bps)`; the detection bar `close[770]=61.91`. The SHORT was paper-filled **13 bps better than any achievable price** — at the close of the bar BEFORE the signal existed | `runs/v52-validation-win2/C50/SOLUSDT/engine-report.json` + `scripts/v4-validation-data/SOLUSDT_1m.jsonl` |

**Silence chain (live-verified):** fovea quality gates (z/edge) + focus crossing suppress ~100% of bars → 0 detections → assayer `samples=0` forever (`warming`) → probe (even when armed) lifts `max(1.0, 0.75)=1.0` = **no-op on a warming lens** → 0 desire → 0 proposals → theta pinned at floor is irrelevant (theta was never the blocker) → breath veto dormant (0 proposals) → CoD-190 certifies every 90 bars, immune escalates to human. A scalp engine with zero cadence has zero edge; the honest question v5.3 must answer is *which gate is the blocker, and can the measurement layer ever learn again*.

---

## 1. TIER RANKING (strict)

**Tier-1 — loss reduction** (do first; all default-off until A/B):
1. **T1.1 Entry-reference honesty** (engine.py order bug; paper fills are systematically favorable by ~1 bar's directional move). Sites: `engine.py:125-145`, `breath.py:269-329`, `gatekeeper.py:309-496`.
2. **T1.2 SL-overshoot-aware sizing** (stop-outs realize -1.28R vs the promised -1R; gap fills are modeled but not reserved). Site: `gatekeeper.py:417-459`, `gatekeeper.py:572-642`.
3. **T1.3 CoD-109 `toll_donation`** (make fee-dominated exits visible to Poisson/immune; fees are 59% of the loss and no CoD class names them). Site: `coroner.py:101-135, 554-608`.
4. **T1.4 Breath bind-fallback veto consistency** (a cache-miss `gate.opened` can still activate a FORCED bracket with `honesty_veto=1`). Site: `breath.py:351-374`.

**Tier-2 — silence-breaking WITHOUT dishonesty** (no gate threshold is ever lowered; every patch either fixes a *measurement* deadlock or makes the blocker *visible*):
1. **T2.1 ScaleLearner convergence**: persist learner state across supervisor recycles + count the cooldown in observed folds (not suggest() calls). Live evidence: ETH/DOGE/SOL honest scales ≈ 66/48/13 bps locked at 5 because the 200-call cooldown never elapses in a ~10-25-live-bar session. Sites: `ai/agents.py:32-129`, `fovea.py:891-959`, `tools/run_live.py` persist block, `tools/live_state.py`.
2. **T2.2 Shadow detections**: publish cost-gate/quality-gate survivors as `fovea.shadow` (assayer prices them, trigger ignores them) — the only honest way to break the assayer's samples=0 measurement deadlock without spending money. Sites: `core/events.py`, `fovea.py:_gates`, `assayer.py:_on_detection/_mature`.
3. **T2.3 Blocker telemetry**: maestro cadence-pinned alert + immune engine_silent alert carry the DOMINANT blocker (from `vrc_blocked_*` / `gate.rejected_*` metrics); coroner CoD-192 `calibration_recovery` certificate; AnomalyWatcher `never_alive` reason. Sites: `maestro.py:_cadence_govern`, `immune.py:_check_engine_silence`, `coroner.py:_on_heartbeat`, `ai/agents.py:AnomalyWatcher`.
4. **T2.4 (candidate, separate A/B)** maker-entry toll model (`account.entry_mode="maker"`): honest round trip 13 → 8.5 bps. Only if T2.1+T2.2 still leave e_move < toll on a majority of qualifying bars.

**Tier-3 — win increase** (after Tier-1/2 land): echo counterfactual for all exits + scratch-grace (careful), BracketLearner `tp_lock_frac` suggestion, RiskSizer magnitude labels, DesireOptimizer counterfactual labels.

---

## 2. PER-BOT MAP

### 2.1 FOVEa — detection core (`bots/fovea.py`)

**(a) Weaknesses**
- **W-F1 (feeds T1.1):** fovea's direct `on_candle` (engine.py:125-131) publishes `fovea.detection` BEFORE `bus.publish(CANDLE)` (engine.py:133). The whole fire chain (trigger `_fire` → breath `_on_trigger_proposal` → gatekeeper `_on_trigger_proposal`) therefore runs with the bus candle history topped at bar N-1: breath's `_absorb_history(idx)` (fovea chain: `breath.py:287`, `_absorb_history:896-915`) cannot find bar N, and gatekeeper's `_last_close` (`gatekeeper.py:210-215`) is N-1's close. Verified consequence: every paper entry is filled at the close of the bar BEFORE the detection bar — a look-ahead-favorable fill of ~e_move (2–15 bps) per trade. The engine's already-poor -64.24 is *optimistic*.
- **W-F2 (silence):** `_vrc_gates_ok` (fovea.py:1115-1197) blocks silently and correctly, but nothing downstream can ever learn from the blocked bars: the calibration/markout rings only see fired detections... correction: `_cal_pending` is fed for EVERY bar with a score (fovea.py:806-808) — fovea's own rings do measure continuously; the *assayer's* rings (detection markouts) see nothing because zero detections are published. The measurement asymmetry is: fovea self-measures, the value lens starves.
- **W-F3 (scale lock):** `_scale_recovery` (fovea.py:891-959) + `ScaleLearner` (`ai/agents.py:32-129`): the learner's `cooldown=200` is decremented once per `suggest()` call, and `suggest()` is only called when a pin fires. After the first rescale (35→5, which every symbol does at warmup end), the ring re-matures in ~60 bars and pins at the CEILING (`_CAL_CEILING_PIN=1.9`, fovea.py:185) — but with ~10-25 live bars per supervisor recycle (run_live re-warms 350 bars each ~15 min) the 200-call cooldown NEVER elapses again. Live result: ETH raw 13.17, DOGE 9.55, SOL 2.58 all pinned at the 2.0 clip with `scale_eff=5` — the honest scales (≈66/48/13 bps per unit |score|) are locked out in every session. This is a *convergence* bug, not a gate issue: adopting the LS scale is measurement honesty (the ic-block still arbitrates).
- **W-F4 (minor):** `JudgeCurator.payoff_ewma` (agents.py:145-166) is observed every fold (fovea.py:742-748) but never consumed by any decision — the ring payoff and significance floor duplicate its information. Either use it as the cold-ring prior or drop the calls.

**(b) Agent wiring — ScaleLearner + JudgeCurator: WIRED**
- `ScaleLearner`: instantiated fovea.py:325-329; observed every cal fold (fovea.py:775-779); consulted via `_scale_recovery` (fovea.py:926-927); rebuilt deterministically on structural patches (fovea.py:833-846). Real decision power (adopts the effective scale). Strengthening = persistence + fold-counted cooldown (T2.1) + narrower clip band honesty (`lo=5` forces BTC's negative LS to 5; acceptable, document).
- `JudgeCurator`: instantiated fovea.py:330-334; `significance_floor` used in `_wfracs` (fovea.py:699-706); `unstable_fallback` sign-aware (fovea.py:692-697). Wired. Strengthening = consume the payoff EWMAs as the cold-ring wfrac prior (config `fovea.vrc.curator_prior`, default 0 = off) so a rebuilt ring does not restart at blind 0.5 half-credit.

**(c) v5.3 patches**
- **F-P1 (T2.1) — ScaleLearner persistence + fold-counted cooldown.**
  - Site: `ai/agents.py:74-118` (`ScaleLearner.__init__/observe/suggest`), `fovea.py:891-959`, `tools/live_state.py` (persist block), `tools/run_live.py:_restore_state`.
  - Sketch (agents.py):
    ```python
    class ScaleLearner:
        def __init__(self, alpha=0.05, min_obs=60, shrink_ratio=0.80, grow_ratio=1.25,
                     cooldown=200, lo=5.0, hi=60.0) -> None:
            ...
            self.cooldown_folds = int(cooldown)      # T2.1: cooldown counts FOLDS now
        def observe(self, realized_bps, score, side=0):
            ...  # existing body, plus:
            self._since_last += 1                     # aged by evidence, not by suggest()
        def suggest(self, current):
            self._since_last_suggest += 1             # (diagnostics only)
            if self._since_last < self.cooldown_folds: return current
            ...  # unchanged adoption logic
        def export_state(self) -> Dict[str, object]:   # new
            return {"num_v": ..., "den_v": ..., "n": self._num.n,
                    "since_last": self._since_last, "rescales": self.rescales}
        def load_state(self, st: Dict[str, object]) -> None:  # new; tolerant of garbage
    ```
    fovea exposes `scale_learner_export()` on `summary()`; `live_state.symbol_snapshot` adds it to the persist block (`"fovea": {...}`); `run_live._restore_state` re-injects it AFTER the warmup replay (the replay rebuilds the learner; restore then overwrites num/den/since_last and re-adopts `scale_eff_bps`, replaying the ring reset exactly once).
  - Config: `fovea.vrc.scale_persist` (default **0** = off; live.json arms it), `fovea.vrc.scale_cooldown_folds` (default 200; the fold-counted reinterpretation only when > 0).
  - Evidence that arms it: live ceiling-pinned raws (ETH 13.17, DOGE 9.55, SOL 2.58 @ scale 5, rescales=1) + XRP (the one symbol whose tape let a second rescale happen: scale 25.5, raw 0.67 — the ladder works when it is allowed to run).
  - A/B: arm **S2** (§5): chained two-session replay (run window → save persist → rerun with `prev_persist`); PASS if ETH/DOGE/SOL end with `scale_eff ≥ 2× the non-persisted arm` AND the honesty gate (§5 G3) holds (no entry while `cal_n≥60 & cal_ratio<ic_block_ratio`).
- **F-P2 (T2.2) — shadow detections (measurement without money).**
  - Site: `core/events.py` (new `TOPICS.FOVEA_SHADOW = "fovea.shadow"`), `fovea.py:_gates` (1357-1440) and `_vrc_gates_ok` return path, `assayer.py` wiring (`__init__` subscribe, `_on_detection` accept-shadow flag).
  - Sketch (fovea.py `_gates`, after each blocking return):
    ```python
    if not ok and self._shadow_enabled() and reason in ("cost", "z", "edge"):
        # z/edge-blocked bars keep their score; cost-blocked keep e_move
        self.inc_metric("shadow_published")
        self.bus.publish(TOPICS.FOVEA_SHADOW, {
            "idx": idx, "side": candidate_side(side), "focus": s,
            "score": vnow.get("score"), "z": vnow.get("z"),
            "blocked_by": reason, "e_move_bps": vnow.get("e_move_bps"),
            "streams": dict(streams), "lean": leans})
        return
    ```
    Assayer `_on_detection` subscribes to BOTH topics; shadow records are tracked and matured into the SAME `_markouts` ring (they carry `shadow=True` in `_Tracked` so the lens can split `shadow_payback_bps` as a metric, while `value_multiplier` keeps consuming the pooled mean — the shadow stream is evidence, not money). Trigger does NOT subscribe (no desire credit, ever).
  - Config: `fovea.shadow_detections` (default **0**).
  - Evidence: all 5 symbols at assayer `samples=0` with `vrc_blocked_cost` 8-23 + z/edge blocks per bar — the market's payback for our information is currently unmeasurable, so the lens can never turn `paying` and the probe is a provable no-op.
  - A/B: arm **S2**; PASS if `detections_matured > 0` on every symbol-window and trigger metrics (desire/proposals) are bit-identical to the shadows-off arm on the same tree (shadows must not leak into decisions — assert `trigger.proposals_*` unchanged).
- **F-P3 (T2.3, minor) — blocked-reason heartbeat rollup:** publish `vrc_blocked_dominant` (argmax of the `vrc_blocked_*` counters over the last heartbeat window) from `_evidence_vrc`; consumed by maestro M-P1 / immune I-P1. No config; observability only.

### 2.2 ASSAYER — information payback (`bots/assayer.py`)

**(a) Weaknesses**
- **W-A1 (deadlock):** the lens can only measure PUBLISHED detections (`_on_detection` 407-428, `_mature` 468-499). With fovea silent (W-F2), `samples=0` forever → `value_multiplier=1.0` warming → the probe's `lift` is `max(1.0, 0.75)=1.0` (**no-op**, assayer.py:596-602). The probe was built to break a fasting deadlock, not a detection drought; it is structurally unable to break this silence.
- **W-A2 (probe arming conditions under-recycle):** `_maybe_arm_probe` (279-370) needs 50 live quiet bars; sessions live ~10-25 live bars → probes rarely arm at all (live: `probes_used=0` everywhere). Not a bug per se, but the probe as-is cannot be the silence-breaker.
- **W-A3 (LensBandit starvation):** the bandit only receives labels on `gate.closed` (`_on_gate_closed` 445-456). With 0 trades it can never learn; even with trades, ~1 label/session at `min_obs=10` needs 10 sessions.
- **W-A4 (toll coupling):** `_round_trip_cost_bps` (501-505) duplicates the taker-toll computation that fovea (`_round_trip_bps`), breath (`_round_trip_rate`) and gatekeeper (inline, 424-427) each re-implement. Four copies of the same number; if T2.4 (maker entry) lands they MUST share one source or the lens and the gates diverge.

**(b) Agent wiring — LensBandit: WIRED (but starved)**
- `_lens_bandit` built at assayer.py:201-210 from config weights; `weights()` consumed in `_build_lens` (529-536); `observe` on every close (445-456); state on heartbeat (454). Fully wired; the problem is the label stream, not the wiring.
- Strengthening: label from *matured markouts* (per-maturity agreement: level-loop sign vs realized `net_bps` sign; slope-loop predicted direction vs realized), not only closed trades — converges at detection cadence, not trade cadence. Config `assayer.bandit_markout_labels` (default 0 = trades-only, current).

**(c) v5.3 patches**
- **A-P1 (T2.2 consumer) — price shadow detections.** Site: `assayer.py:__init__` (subscribe `fovea.shadow`), `_on_detection` (accept `shadow` payload flag), `_Tracked` (add `shadow: bool`), `_mature` (unchanged math; count `shadow_matured` metric). Sketch:
  ```python
  self.subscribe(TOPICS.FOVEA_SHADOW, self._on_shadow)   # same handler body as
  # _on_detection but _Tracked(..., shadow=True); _build_lens adds
  # "shadow_payback_bps": mean(net of shadow samples)  (metric/split only)
  ```
  Config: rides `fovea.shadow_detections` (single switch). Evidence/A-B: as F-P2.
- **A-P2 (T2.3) — probe honesty: report the no-op.** In `_maybe_arm_probe`, when `warming_deadlock` is the reason AND `detections_seen==0`, log `"probe armed but fovea published no detections — blocker is the detection gate, not the lens"` + metric `probe_noop_expected=1`. When T2.2 is armed, the probe additionally counts shadow samples as its "entry re-sample" trigger for budget accounting. Site: assayer.py:345-370. Config: none (log-only).
- **A-P3 (Tier-3) — markout-labeled LensBandit.** Site: `assayer.py:_mature` (after `self._markouts.append(...)`), `ai/agents.py:LensBandit.observe`. Sketch:
  ```python
  if self._lens_bandit is not None and self._cfg_flag("assayer.bandit_markout_labels"):
      lvl = self._lens_estimate().get("info_payback_bps")
      self._lens_bandit.observe_markout(lvl, net_bps)   # sign-agreement label, level loop only
  ```
  Config: `assayer.bandit_markout_labels` (default 0). A/B: arm **W3** (Tier-3 window): PASS if bandit labels ≥ 30 per symbol-window and lens verdict timeline unchanged while cold (constitution check).

### 2.3 TRIGGER — entry desire (`bots/trigger.py`)

**(a) Weaknesses**
- **W-T1 (feeds T1.1):** `_fire` (498-549) publishes the proposal inside fovea's direct-call chain (before bar N is on the bus). After the engine reorder (T1.1) the per-bar sequence becomes decay→expire→credit→fire (currently credit→fire→decay) — the A/B must re-baseline; document that the reorder is a semantic change, not just a fill change.
- **W-T2 (undocumented defaults):** `trigger.quality_floor_ratio` (default 1.2, read at trigger.py:416) and `trigger.min_ammo_to_fire` (default 1, trigger.py:409) are NOT in live.json — they are live behavior with no operator-visible knob. Not a bug; a documentation/config gap.
- **W-T3 (DesireOptimizer starvation):** labels only from `gate.closed` (586-616). 0 trades → multiplier pinned cold at 1.0. Same starvation pattern as W-A3.
- **W-T4 (minor):** `_spam_blocked`/`_spent_ids`/`_consumed_proposal_idxs` rescan bus history on every update (453-496); fine at 2000-record deques, noted for the record.

**(b) Agent wiring — DesireOptimizer: WIRED (starved)**
- Built at trigger.py:144-149; `_theta_eff` (553-572) multiplies `theta_hi` (clamped [0.8, 1.25]); the SAME theta_eff is spent post-fire (536-537). Correct and honest. Strengthening: counterfactual labels — on every proposal, enqueue `exit_price := close[proposal_idx + H]` (H = `trigger.counterfactual_horizon`, default 15 = fovea's cal horizon); label +1 if `side * (close[idx+H]/close[idx] - 1) * 1e4 - toll > +2bps`, -1 if < -2bps. Theta then learns from *proposals* (including rejected ones) at proposal cadence. Config `trigger.theta_counterfactual` (default 0).

**(c) v5.3 patches**
- **T-P1 (Tier-3) — counterfactual theta labels.** Site: `trigger.py:_fire` (append to `self._pending_cf`), `_process_bar` (resolve), `ai/agents.py:DesireOptimizer`. Sketch:
  ```python
  # in _fire, after publish:
  self._cf_pending.append({"idx": idx, "side": side, "price": self._close_at(idx)})
  # in _process_bar(idx): if idx >= item["idx"] + H: label from close; optimizer.observe(label)
  ```
  Trigger has no candle store — read the close from `bus.history(TOPICS.CANDLE)` (already its only clock). Config: `trigger.theta_counterfactual` (default 0), `trigger.counterfactual_horizon` (default 15), `trigger.counterfactual_bps` (default 2.0). A/B: arm **W3**; PASS if optimizer labels > 20/500 bars and cold-path proposals are byte-identical with the switch off.
- **T-P2 (hygiene) — surface the hidden knobs.** Add `"quality_floor_ratio"` and `"min_ammo_to_fire"` to `live.json.trigger` with their current default values (behavior-identical; the digest changes, so land it in the same release as the A/B re-baseline). No A/B of its own.
- **T-P3 (Tier-1 adjacency) — post-reorder fire-order regression test.** A unit test (examples/ or scripts/) that replays one detection bar and asserts: desire decayed for bar N happens BEFORE the detection credit, and the published proposal's `idx == detection.idx`. Guards T1.1 against regression.

### 2.4 BREATH — respiratory brackets (`bots/breath.py`)

**(a) Weaknesses**
- **W-B1 (T1.4):** the honesty veto only guards the PROVISIONAL path (`_on_trigger_proposal` 308-315). The `gate.opened` bind-fallback (351-374) recomputes brackets on a cache miss and activates a FORCED bracket with no veto and no `breath_veto_late` trace — inconsistent with v5.2's contract ("a forced geometry is never handed to the vault"). Rare (provisional TTL 3 == max proposal age 3) but real (foreign/replayed opens).
- **W-B2 (T1.2 adjacency):** the pessimistic SL fill (453-467) is correct honesty; the loss overshoot it produces (live: -1.28R avg on SL exits vs the sizing's promised -1R) is absorbed by equity instead of being reserved by sizing. Breath should REPORT the realized overshoot ratio per SL exit (metric `sl_overshoot_ratio = |fill-entry_ref| / sl_pct_distance`) so Gatekeeper's buffer (G-P2) has a data source.
- **W-B3 (Tier-3):** `_shock_mult_eff` (715-728) can only RAISE the multiplier above config (`BracketLearner.suggested_shock_mult` floors at 3.0 = live config; `max(suggested, current)`), so the "adaptive" shock is a one-way ratchet up. Also `observe_percentiles` EWMA (adverse/favorable raw) is metric-only — the natural consumer (tp_lock_frac suggestion) is unwired.
- **W-B4 (minor):** `_window_bars`/`_atr` sort the whole store per call (851-874) — O(1024 log) per bracket cut; fine, noted.

**(b) Agent wiring — BracketLearner: WIRED (half-used)**
- Built at breath.py:184-189; `observe_percentiles` fed from every cut (787-794); `observe_shock_exit` fed on every shock (524-531); `suggested_shock_mult` consumed at 498/715-728. Wired for shock; the percentile memory is publish-only. Strengthening: (i) two-way shock learner (allow the suggestion to fall to `shock_floor_adaptive`, e.g. [2.5, 5.0], still cold-safe); (ii) `suggest_tp_lock_frac()` in [0.30, 0.60] from the favorable-percentile EWMA — METRIC-ONLY in v5.3 (constitution: no band change without A/B).

**(c) v5.3 patches**
- **B-P1 (T1.4) — bind-fallback veto trace.** Site: `breath.py:359-374`. Sketch:
  ```python
  record = self._compute_brackets(side, ref, entry_idx, pid)
  if record.forced:
      self.inc_metric("forced_brackets")
      if bool(self._cfg_int("breath.honesty_veto", 0)):
          self.inc_metric("breath_veto_late")   # the veto was bypassed by a late bind
          self.log(f"breath veto bypassed at bind: {pid} forced geometry monitored "
                   f"(unmonitored live position is worse); CoD-103 will certify", "warn")
  ```
  (Monitoring MUST stay on — an unwatched live position is strictly worse; the patch makes the bypass visible and countable.) Config: rides `breath.honesty_veto`. A/B: arm **E1**; PASS if `breath_veto_late==0` on both windows (expected) and the metric exists in the schema.
- **B-P2 (T1.2 data source) — publish SL overshoot.** In the hit branch (468-484):
  ```python
  if hit_kind == "sl":
      planned = abs(record.entry - record.sl)
      actual  = abs(hit_price - record.entry)
      self.record_metric("sl_overshoot_ratio", actual / planned if planned > 0 else 1.0)
  ```
  Consumed by G-P2. Config: none. A/B: measured, not gated.
- **B-P3 (Tier-3) — BracketLearner two-way shock + lock-frac suggestion (metric-only).** Site: `ai/agents.py:BracketLearner` (271-322) + `breath.py:_record_ai_gauges`. Sketch:
  ```python
  # agents.py: floor the suggestion at 2.5 (not the config value), keep cap 5.0;
  # suggested_tp_lock_frac(): 0.30 + 0.30 * clip((fav_ewma_pct - 0.30) / 0.40, 0, 1)
  # breath: record_metric("tp_lock_frac_suggested", ...) — NEVER applied in v5.3
  ```
  Config: `breath.shock_floor_adaptive` (default 3.0 = current one-way behavior). A/B: arm **W3**; PASS if the suggested values stay inside bands and are present in heartbeats; promotion to behavior is a v5.4 question.

### 2.5 GATEKEEPER — the vault (`bots/gatekeeper.py`)

**(a) Weaknesses**
- **W-G1 (T1.1 — the money side of the entry bug):** `_on_trigger_proposal` prices the fill with `self._last_close` (377-386, cached in `_on_candle` 210-215) — at proposal time that is close[N-1] (bar N not yet on the bus). The account then fills at that stale price with slippage. Every live/validation trade verified to fill at the pre-detection close. The bracket geometry (from breath, same stale ref) is self-consistent, but both are one bar behind the signal.
- **W-G2 (T1.2):** sizing (417-449) reserves `sl_distance + cost_per_unit` for the worst case — i.e., exactly -1R — but the pessimistic gap fill can realize much worse (live SL exits: -1.37, -1.37, -1.37, -0.91 R). Nothing learns the overshoot; the RiskSizer labels wins/losses, not magnitude.
- **W-G3 (staleness guard is one-sided):** `_effective_value_mult` (231-240) reverts to 1.0 when the lens is stale (>60 bars). With the assayer permanently warming at 1.0 this is harmless today, but a *fasting* lens that goes silent (assayer crash) also reverts to NEUTRAL 1.0 — a fasting signal should arguably revert to its last known verdict or a conservative floor, not neutral. (Design note; patch only with evidence.)
- **W-G4 (minor):** `max_notional_x=1.2` with `min_qty=0.001` — for BTC at high prices min_qty dominates; sizing metrics (`sizing_capped`) exist. No action in v5.3.

**(b) Agent wiring — RiskSizer: WIRED**
- Built at gatekeeper.py:155-160; `effective_risk_pct` applied at 394-405 (product with the assayer's value mult, staleness-guarded); labels fed in `_close_position` (604-611). Wired. Strengthening: magnitude labels — add `observe_r(pnl_r)` using a signed-magnitude EWMA (the ScaleLearner pattern) so one -1.37R loss moves the sizer more than one -0.05R scratch; keep the ±1 band semantics. Config `gatekeeper.sizer_magnitude_labels` (default 0).

**(c) v5.3 patches**
- **G-P1 (T1.1 — the fix lands here + engine):**
  - Engine reorder (see §4.1): publish CANDLE to the bus BEFORE fovea's direct call. After the reorder, when the fire chain runs inside fovea's `on_candle`, gatekeeper's `_last_close` and breath's store already hold bar N.
  - Gatekeeper adds the regression assert as a metric: on open, `self.record_metric("entry_ref_bar_age", self._idx - p_idx)` — must be 0 (or ≤ `max_proposal_age_bars`, but 0 for same-bar proposals). Add a hard log when `entry_ref_bar_age > 0`.
  - Config: none (code fix; rollback = restore v5.2 tree). A/B: arm **E1** vs **B52**; PASS if every `gate.opened.entry_ref == close[entry_idx]` in the journal (new harness assertion) and net_pnl on the trading reference arms (C50-splice) does not IMPROVE — an improvement would be a red flag that the old fills were favorable (expected: paper PnL gets WORSE, which is the honesty we want; the gate is correctness, not profit).
- **G-P2 (T1.2) — overshoot-aware sizing.**
  - Site: `gatekeeper.py:442-449` (qty computation) + `_close_position` (record realized overshoot).
  - Sketch:
    ```python
    # _close_position, on "sl" exits:
    planned = abs(record.brackets.get("sl", 0.0) - record.entry_price) or 1e-12
    realized = abs(record.exit_price - record.entry_price)
    self._sl_overshoot.update(min(3.0, realized / planned))     # EWMA(0.2, min_obs=5)
    # _on_trigger_proposal:
    over = self._cfg_float("gatekeeper.sl_overshoot_buffer", 0.0)   # e.g. 0.25
    eff_mult = 1.0 + over * (self._sl_overshoot.value or 1.0)
    qty = risk_amount / (sl_distance * eff_mult + cost_per_unit)
    ```
  - Config: `gatekeeper.sl_overshoot_buffer` (default **0.0** = exact current math).
  - Evidence: 4/4 live SL exits overshot (avg ratio ≈ 1.28); the buffer at 0.25 would have cut those losses ~20% each.
  - A/B: arm **O1** (§5): on the C50-splice reference (the only arm that trades), PASS if `min(pnl)` (worst loss) improves and net does not regress; FAIL if net worsens.
- **G-P3 (Tier-3) — RiskSizer magnitude labels.** Site: `ai/agents.py:RiskSizer` + `gatekeeper.py:604-611`. Sketch: `observe_r(pnl_r)` keeps a signed-magnitude EWMA; `multiplier()` walks by `step × |ewma|` while `|ewma| ≥ min_bias` (cold = 1.0). Config `gatekeeper.sizer_magnitude_labels` (default 0). A/B: **W3**.

### 2.6 ECHO — exit on thesis decay (`bots/echo.py`)

**(a) Weaknesses**
- **W-E1 (Tier-1 fee leak):** echo exits pay the full round trip regardless of how close price is to entry. Live: the SOL shock exit banked +0.01R while paying 1.47 in fees; DOGE's decay exit -0.44R was ~1/3 toll. Nothing in `_evaluate`/`_propose_exit` knows the toll.
- **W-E2 (learner starvation):** `HorizonLearner` labels only echo-owned exits (`_on_gate_closed` 296-329; `_enqueue_counterfactual` 519-552) — silence_timeout exits are excluded, and with ~1 exit/session the [0.85, 1.20] band never warms across recycles (no persistence).
- **W-E3 (minor):** `silence_support_floor` (467-469, default 0.55) is not in live.json (live echo.exit_support=0.40) — same undocumented-knob class as W-T2.

**(b) Agent wiring — HorizonLearner: WIRED (starved)**
- Built at echo.py:145-149; multiplier consumed in `_evaluate` (402-408, clamped [0.70, 0.95] on the absolute); counterfactuals resolved every bar (554-591). Correct. Strengthening: (i) include `silence_timeout` in the counterfactual set; (ii) if T2.2 shadows land, do NOT feed shadows here (exits are about held positions only).

**(c) v5.3 patches**
- **E-P1 (Tier-3, risk-flagged) — scratch-grace on decay exits.**
  - Site: `echo.py:_evaluate` step 4 (443-457).
  - Sketch:
    ```python
    if int(st["consecutive_below"]) >= eval_period and not st["proposed"]:
        grace = _int(self.config.get("echo.scratch_grace_bars", 0), 0)
        if grace > 0 and not self._is_scratch(idx):
            pass                                   # defer one grace period
        elif grace > 0 and self._is_scratch(idx) and st["grace_used"] < grace:
            st["grace_used"] += 1                  # inside the toll band — hold once
        else:
            self._propose_exit(idx, REASON_DECAY, round(support, 4)); return
    # _is_scratch: |close - entry_price| / entry_price * 1e4 < round_trip_bps
    #   (needs entry_price on the armed state — add from gate.opened payload)
    ```
  - Config: `echo.scratch_grace_bars` (default **0** = current). Documented risk: grace can turn a scratch into a full stop-out; this is why it is Tier-3, default-off, and must beat the baseline on BOTH windows in `O1`-style A/B (metric: net + worst-loss) before promotion.
- **E-P2 — counterfactual for silence_timeout exits.** Site: `echo.py:308` (`echo_owned` tuple). Config: `echo.counterfactual_all_exits` (default 0). A/B: **W3**; PASS = more labels, cold path identical.
- **E-P3 (hygiene) — document `echo.silence_support_floor` in live.json (value 0.55, current default).** No behavior change.

### 2.7 CORONER — forensics (`bots/coroner.py`)

**(a) Weaknesses**
- **W-C1 (T1.3):** no CoD class names the engine's #1 leak class by dollar share — exits where the toll exceeded the move (fees 59% of the net loss). 199-idiopathic and 104-shock absorb them invisibly; the Poisson layer and immune therefore cannot see fee dominance as a structural pattern.
- **W-C2 (T2.3):** the learned baselines adapt to the pathology: `_poisson_scan` (720-736) folds EVERY window record — including synthetic CoD-190/191 certificates — into `triage.observe(...)`. In a silent session the window is mostly syndrome records, so the learned baseline for cod_190 drifts toward the observed rate and the alarm can never surprise again (the alarm goes blind exactly when the disease is chronic).
- **W-C3 (T2.3):** CoD-191 watches only the FLOOR pin (`CAL_FLOOR_RATIO=0.26`, `_on_heartbeat` 412-435). The CEILING pin (ratio clipped at 2.0, predictions under-sized — the exact state ETH/SOL/DOGE are in RIGHT NOW with raws 13.17/2.58/9.55) is invisible to the coroner; only fovea's rate-limited recovery sees it. And recovery in the other direction (SOL -2.23 → +1.05) is also invisible — no CoD-192.
- **W-C4 (minor):** CoD-191's streak samples fovea heartbeats every `heartbeat_every=25` bars — the pinned-since timestamp can lag up to 25 bars. Acceptable; documented.

**(b) Agent wiring — LeakTriage: WIRED**
- Built at coroner.py:220-224; `observe`+`baseline` in `_poisson_scan` (731-736); state on heartbeats (769-773). Wired. Strengthening: exclude synthetic records from the LEARNING stream (keep them in observed counts) — C-P2; and add per-code sample counts to `state()` for dashboard honesty.

**(c) v5.3 patches**
- **C-P1 (T1.3) — CoD-109 `toll_donation`.**
  - Site: `coroner.py:101-135` (priority + labels), `_classify` (554-608), `_normalize` (carry `fees` — currently dropped; add `fees = _num(_get(payload, "fees", 0.0), 0.0)`).
  - Sketch:
    ```python
    CODE_LABELS[109] = "toll_donation"; CODE_LABELS_FA[109] = "هدیهٔ عوارض"
    COD_PRIORITY = (101, 107, 106, 102, 103, 108, 109, 104, 105, 199, 190, 191, 192)
    # _classify, after 108:
    if rec["pnl"] < 0.0 and rec["fees"] > 0.0 and abs(rec["pnl"]) < rec["fees"] * 2:
        codes.append(109)      # the round trip cost >= 50% of the loss
    ```
    (Threshold as `coroner.toll_donation_fee_mult`, default 2.0; 0 disables.)
  - Config: `coroner.toll_donation_fee_mult` (default **2.0** — visible immediately, classification-only, no behavior). A/B: arm **E1**; verify on the C50 splice that the 3 toll-dominated live-trade clones (shock +0.01R, decay -0.44R, shock -0.43R) certify 109.
- **C-P2 (T2.3) — syndrome-excluded baseline learning.** Site: `_poisson_scan` 720-736. Sketch: `if not rec.get("synthetic"): self._triage.observe(...)` (observed counts unchanged). Config: `coroner.learn_syndrome_baselines` (default **1** = current; 0 excludes — live.json arms 0). A/B: **S2**; PASS if learned cod_190 baseline stays ≤ config 0.25 while syndromes accumulate.
- **C-P3 (T2.3) — CoD-191 ceiling variant + CoD-192 recovery.**
  - Site: `coroner.py:152-153` (add `CAL_CEILING_RATIO=1.9`), `_on_heartbeat` (412-435), `_check_calibration_death` (455-469).
  - Sketch:
    ```python
    # _on_heartbeat: pin when ratio <= 0.26 OR (ratio >= 1.9)  [ceiling sickness]
    # detail carries "pin": "floor" | "ceiling"
    # recovery: if a 191 streak >= CAL_DEATH_BARS existed and ratio now in (0.4, 1.9)
    #           for >= 30 bars -> certify syndrome 192 calibration_recovery (synthetic,
    #           detail {"was_pinned_bars": N, "raw_ratio": r}) — informational only
    ```
  - Config: none (fixed thresholds, same convention as 190/191). immune catalog gains `cod_192: {severity 3, requires_human False, patches {}}` (alert-only). A/B: **S2**; PASS if ETH/SOL/DOGE certify the ceiling variant on the charter window within 60 bars of the pin and SOL (if it crosses 0.4) certifies 192.

### 2.8 IMMUNE — health patrol (`bots/immune.py`)

**(a) Weaknesses**
- **W-I1:** `engine_silent` alerts (and the R9 recipe) say "signal regime suspect" without saying WHAT is blocking. All the data exists on heartbeats (`fovea.vrc_blocked_*`, `gate.rejected_*`) — the alert payload does not carry it. Operator cycle-time to diagnosis was hours; it should be one alert.
- **W-I2:** the cumulative alert tally resets every recycle (in-memory `_alert_counts`); `state.json.aggregate.immune_alerts` showed 0 while the session history holds alerts (the task's live reality: "2 immune alerts calibration_death" vs aggregate 0). Cumulative alert counts belong in the persist block next to `cum_trades`.
- **W-I3 (minor):** `heartbeat_max_age_bars=30` vs `heartbeat_every=25` — a 5-bar margin; one slow beat trips `bot_silent`. A margin of `max(30, 2×heartbeat_every)` is safer.

**(b) Agent wiring — PathogenTriage: WIRED**
- Built at immune.py:254; `verdict()` consulted before every re-application (646-668 for engine_silent; 800+ for catalog recipes); `record_apply/record_outcome` on the outcome watches. The v4.5 no-op-×7 disease is genuinely fixed. Strengthening: carry the verdict state into the persist block with W-I2 (triage memory survives recycles).

**(c) v5.3 patches**
- **I-P1 (T2.3) — blocker telemetry on engine_silent.** Site: `immune.py:_check_engine_silence` step (d) (636-655). Sketch:
  ```python
  blockers = {}
  hb = self._latest_heartbeat("fovea")
  if hb and isinstance(hb.get("metrics"), dict):
      blockers = {k.replace("vrc_blocked_", ""): int(v) for k, v in hb["metrics"].items()
                  if k.startswith("vrc_blocked_") and isinstance(v, (int, float))}
  top = max(blockers, key=blockers.get) if blockers else "unknown"
  self._emit_alert(idx, "engine_silent", severity,
                   {..., "dominant_blocker": top, "blockers": blockers})
  ```
  Config: none. A/B: **S2** (assert the payload key exists).
- **I-P2 (persistence) — cumulative alerts + triage state in the persist block.** Site: `immune.py` (expose `health_persist()`), `tools/live_state.py` (persist block), `tools/run_live.py:_restore_state`. Config: none (additive state). A/B: **S2** chained mode; PASS if aggregate alerts survive a synthetic recycle.
- **I-P3 (hygiene) — heartbeat margin.** `age > max(max_age, 2 * heartbeat_every)` in `_check_liveness` (432-449). Config: `immune.heartbeat_margin_bars` (default 0 = current). Low priority.

### 2.9 MAESTRO — session policy (`bots/maestro.py`)

**(a) Weaknesses**
- **W-M1 (T2.3):** the cadence governor's only actuator is `trigger.theta_hi` — which is NOT the current blocker (theta pinned at 0.20 with 0 proposals; live `cadence_pinned=2`, 0 adjustments). The governor logs "pinned at floor" and PatchMemory raises `cadence_pinned_requires_human` — without saying what actually blocks. This is the policy-layer twin of W-I1.
- **W-M2:** `theta_cap=0.26` equals the calibrated base theta; harmless today, but if T2.1 makes the score distribution honest at a different scale, the cap/floor pair (0.20/0.26) is a very narrow corridor — the governor has ~3 steps of authority. Note for v5.4.
- **W-M3 (allowlist asymmetry, documented decision):** live allowlist includes `assayer.` but gatekeeper sizing keys are not patchable (only `max_proposal_age_bars`) — the RiskSizer agent is the only sizing actuator, by design. Keep; document.

**(b) Agent wiring — PatchMemory: WIRED**
- `patch_memory` built at maestro.py:214-218 area; `record` at every allowlisted `Config.set` (in `_on_immune_antibody` 495+ and `_cadence_govern`); `replay` on restore via run_live:419+; `observe_cadence` raises the requires-human flag (agents.py:438-443). Fully wired, persists across restarts. Strengthening: extend `observe_cadence(pinned, blocker)` to carry the dominant blocker (from I-P1's metric source) into the `patch_memory_alert` payload and the `maestro.patch` record.

**(c) v5.3 patches**
- **M-P1 (T2.3) — pinned-cadence blocker report.** Site: `maestro.py:_cadence_govern` pinned branch (~780-830) + `ai/agents.py:PatchMemory.observe_cadence`. Sketch:
  ```python
  # in the pinned branch, before observe_cadence:
  hb = {...read fovea/gatekeeper blocked metrics from bus heartbeat history...}
  blocker = max(hb, key=hb.get) if hb else "unknown"
  alert = self.patch_memory.observe_cadence(pinned=True, blocker=blocker)
  self.record_metric("cadence_pinned_blocker", blocker)   # string metric
  ```
  Config: none. A/B: **S2**; PASS if the metric reads e.g. `z` on the charter window (expected dominant blocker) and appears in state.json.
- **M-P2 (hygiene) — document the corridor.** Add `_doc` note in live.json cadence block: cap/floor must be re-derived if the honest scale (T2.1) changes the score distribution. No code.
- **M-P3 (Tier-3, optional) — patch-memory alert as an immune alert.** The `patch_memory_alert` currently only logs + metric; publish it as an `immune.alert`-visible record (or a maestro canary) so the dashboard sees it without polling metrics. Default-off key `maestro.patch_alert_on_bus` (default 0). Low priority.

### 2.10 SCRIBE — the journal (`bots/scribe.py`)

**(a) Weaknesses**
- **W-S1 (dashboard contract rot — the "all-zero cards" root):** `live/STATE_SCHEMA.md` documents a **9**-bot roster (10 exist), fovea streams as v1 keys `micro/vol/flow/liq/xtf` (live fovea publishes `xfer/absorb/mom/imb/rev/vol/liq`), the CoD ledger as 101–199 only (live data carries `cod_190/cod_191` — verified in state.json), and no mention of the v5.1 `bot_metrics` block that actually carries `vrc_cal_ratio`, `scale_learner`, `theta_multiplier`, `risk_multiplier`, `bracket_learner`, `horizon_learner`, `pathogen_triage`, `anomaly_watcher`. A dashboard built to the schema renders zeros/NaNs for exactly the cards that matter.
- **W-S2 (cold-start blindness):** `AnomalyWatcher.check` (agents.py:475-489) can only flag `went_silent` for a topic whose EWMA was alive (`v >= silent_ratio`). `fovea.detection` has been at rate 0 from bar one on every symbol — the watcher is cold-locked and `anomalies_raised=0` (verified live). A stream that was NEVER alive after N bars is itself the anomaly.
- **W-S3 (minor):** journal line volume is dominated by per-bar `assayer.lens`/heartbeat records; fine at 1m cadence. No action.

**(b) Agent wiring — AnomalyWatcher: WIRED (cold-locked)**
- Built at scribe.py:191-198; window fed per bar (`on_bar_end` 423-449); `scribe.anomaly` published on reason. Wired. Strengthening: add the `never_alive` reason (S-P2) and watch `fovea.shadow` too when T2.2 is armed (the shadow rate is the direct health signal of the measurement layer).

**(c) v5.3 patches**
- **S-P1 (T2.3) — STATE_SCHEMA v2.** Rewrite `live/STATE_SCHEMA.md`: 10 bots; VRC stream keys; ledger codes 101–199 + 109/190/191/192; document the `bot_metrics` per-bot block (v5.1 DEPLOY-D3) with the agent-state dict metrics; document `breath_vetoes`, `vrc_blocked_*`, `cadence_pinned_blocker`, `sl_overshoot_ratio`, `shadow_matured`, `breath_veto_late`. No engine code; the dashboard consumer is outside the tree — the schema doc is the contract. A/B: manual review gate in the release checklist.
- **S-P2 — `never_alive` anomaly reason.** Site: `ai/agents.py:AnomalyWatcher.check` + `scribe.py:on_bar_end`. Sketch:
  ```python
  # after the silent check:
  if v is not None and rate <= 1e-9 and e.n >= self._min_obs * 3 and v < self._silent_ratio:
      return f"{topic_key}:never_alive"     # cold-locked at zero — the drought itself
  ```
  Config: `scribe.anomaly_never_alive` (default 0). A/B: **S2**; PASS if `fovea:never_alive` fires once per symbol on the charter window (expected: detections are ~0 there too) and does NOT fire for `assayer.lens` (alive).
- **S-P3 (hygiene) — shadow topic in the journal key set.** Add `TOPICS.FOVEA_SHADOW` to `ANOMALY_TOPIC_KEYS` when armed (config-gated). Rides `fovea.shadow_detections`.

---

## 3. TIER-1 PATCH LIST — RANKED BY EXPECTED LOSS-PREVENTION

| rank | patch | config key (default = current) | expected loss-prevention mechanism |
|---|---|---|---|
| 1 | **G-P1/B/E entry-reference honesty** (engine.py reorder + `entry_ref_bar_age` metric + journal assert) | none (code fix; rollback = v5.2 tree) | removes the systematic look-ahead-favorable fill (verified 13 bps on pos-000770); every future paper loss/gain becomes achievable-in-reality; the -64.24 baseline becomes honest (worse), which is prerequisite for every other decision |
| 2 | **G-P2 overshoot-aware sizing** | `gatekeeper.sl_overshoot_buffer` (0.0) | reserves the empirically-realized SL gap overshoot (live ratios ≈1.28 on 4/4 SL exits) → cuts the dominant loss class ~20%/trade at buffer 0.25 |
| 3 | **C-P1 CoD-109 toll_donation** | `coroner.toll_donation_fee_mult` (2.0) | makes fee-dominated exits (59% of the net loss) a Poisson-visible class → immune/maestro finally see the #1 dollar leak as a pattern instead of 199-noise |
| 4 | **B-P1 bind-fallback veto trace** | rides `breath.honesty_veto` (1, live) | closes the last path where forced geometry reaches a live position un-vetoed (rare, but it is the exact v5.2 contract) |
| 5 | **E-P1 scratch-grace (default-off, Tier-3 flagged)** | `echo.scratch_grace_bars` (0) | potential saver on toll-dominated decay exits (+0.01R win paying 1.47 fees); MUST beat baseline on both windows before arming |

## 4. TOP-3 SILENCE-BREAKING PROPOSALS (honest)

1. **T2.1 ScaleLearner convergence (F-P1).** The single biggest honest unlock: ETH/DOGE/SOL are locked at `scale_eff=5` with honest scales ≈66/48/13 bps (raw cal ratios 13.17/9.55/2.58 pinned at the 2.0 ceiling). The 200-suggest() cooldown + state loss on every ~15-min recycle makes the ceiling recovery unreachable in any session. Persist the learner (persist block, like maestro patches) and count the cooldown in observed folds. No gate threshold moves: adopting the least-squares scale is measurement honesty, and the ic-block still arbitrates every entry. Expected effect: e_move on qualifying bars rises 2–10×; ETH/DOGE bars start passing the cost gate on strong signals; XRP already demonstrates the ladder works when allowed (scale 25.5, raw 0.67).
2. **T2.2 Shadow detections (F-P2/A-P1).** The assayer's measurement deadlock (samples=0 forever, lens warming, probe provably no-op) is unbreakable without detections to price. Publish the gate-blocked survivors as `fovea.shadow`: the assayer matures them into the SAME payback rings (level/slope), trigger never sees them. The lens becomes able to say "the market pays for our information again" — which is the only honest signal that could ever justify re-arming cadence.
3. **T2.3 Blocker telemetry (M-P1/I-P1/C-P3/S-P2).** theta pinned at floor + CoD-190 every 90 bars + engine_silent alerts that never say WHY cost hours of operator time. One-line payload additions make every layer state its dominant blocker (`cadence_pinned_blocker`, `dominant_blocker` on engine_silent, CoD-191 ceiling variant + CoD-192 recovery, `never_alive` anomaly). This does not trade more — it makes the silence diagnosable, which is what allowed the SOL/DOGE recovery adjudications to happen at all.

**(Conditional T2.4)** maker-entry toll model — only if, after T2.1+T2.2 on the A/B tapes, the median qualifying bar still has `e_move < 1.3 × 13 bps`. Single-source the toll in one helper consumed by fovea/assayer/breath/gatekeeper (W-A4) as part of the change.

---

## 5. (e) v5.3 A/B PROTOCOL

**Harness:** `scripts/ennead_v53_validation.py`, cloning the v52 pattern (`scripts/ennead_v52_validation.py`): one child process per (arm, symbol, window), `PYTHONPATH` pinned per arm, `/tmp` config copies (live.json NEVER touched), journals under `runs/v53-validation*/`. NEW: a **chained mode** for persistence arms — run window once, capture the persist block, re-run with `prev_persist` injected (two-session simulation of a supervisor recycle).

**Tapes (frozen, same as v5.2):** `scripts/v43-validation-data` (charter) + `scripts/v4-validation-data` (losses window — the one where the 7-trade/6-loss all-forced ledger lived). 5 symbols × warmup 350.

**Arms:**

| arm | code | deltas vs live v5.2 | measures |
|---|---|---|---|
| **B52** | v5.2 tree, live.json as-is | none | reference; must reproduce v5.2's A1/V1 (0 trades, full instrumentation) — splice/repro check |
| **E1** | v5.3 tree, all new keys default/off, EXCEPT the engine reorder (code, not config) | T1.1 + CoD-109 + veto trace + overshoot metric (no buffer) | entry-honesty; expected 0 trades on both windows (the reorder alone does not create signals) — the PASS evidence is the journal assertion, not PnL |
| **O1** | E1 + `gatekeeper.sl_overshoot_buffer=0.25` + (optional) `echo.scratch_grace_bars=1` | Tier-1 loss knobs ON | requires a TRADING reference to measure: pair with the **C50-splice** root (byte-copy of frozen v5.0 + v5.3 engine/coroner/gatekeeper splices, the v5.2 `scripts/v52_splice_v50.py` pattern) — the only tree that trades on these tapes |
| **S2** | E1 + `fovea.vrc.scale_persist=1` + `fovea.shadow_detections=1` + `coroner.learn_syndrome_baselines=0` + blocker telemetry | Tier-2 measurement layer ON | silence-breaking: shadow maturity, scale convergence (chained mode), syndrome baselines, blocker payloads |

**Gates (PASS/FAIL, evaluated per arm on BOTH windows, all 5 symbols):**
- **G0 determinism:** every arm run twice → identical engine reports modulo wall-clock fields. FAIL = any diff.
- **G1 repro:** B52 must equal the archived v5.2 A1 numbers (0 trades, 0 proposals, same CoD-190 counts ±1). FAIL = the tree is not byte-comparable → fix before anything else.
- **G2 entry honesty (E1/O1/S2):** every `gate.opened` record in the journal satisfies `entry_ref == candles[entry_idx].close` AND `entry_ref_bar_age == 0`. FAIL = any violation. (B52 is expected to FAIL this gate — that is the documented baseline bug, quantified in the report.)
- **G3 ic honesty (all arms, absolute):** zero trades opened while `fovea.vrc_cal_n >= 60 and vrc_cal_ratio < fovea.vrc.ic_block_ratio` at the entry bar (assert from journal heartbeats). FAIL = any violation — no patch may ever buy a trade with a dishonest calibration.
- **G4 loss-reduction (O1 vs C50-splice baseline):** `net >= baseline net` AND `min(trade pnl) > baseline min` AND `fees ≤ baseline fees` on both windows. Borderline (±0.10 USD net with 3-6 trades): judge on worst-loss and CoD-109 count, not net.
- **G5 silence-breaking (S2):** `shadow_detections matured > 0` on all 5 symbol-windows AND trigger desire/proposal metrics identical to E1 (shadows must not touch decisions) AND chained-mode scale convergence: ETH/DOGE/SOL end `scale_eff ≥ 2×` the E1 arm's value with G3 intact. Trades unlocked by honest scale recovery are judged under G4 metrics but are NOT required for PASS.
- **G6 observability (S2):** `cadence_pinned_blocker`, `dominant_blocker`, CoD-191 ceiling detail, CoD-192 (if a recovery occurs), `never_alive` (if armed) all present in state/journal payloads.

**Rollback anchor:** `RELEASES/ennead-v5.2/` — restore tree, revert the v5.3 live.json keys (all default-off; the engine reorder reverts with the tree), restart via `scripts/ennead-live-stop.sh` / `ennead-live-start.sh`. State/journal formats are backward-compatible additions only (persist block gains keys; restore paths must guard every new field — same discipline as v5.1).

**Release blocking order:** G0+G1 first (nothing else is meaningful) → E1 (G2, code fix, ships even with 0 trades) → O1 knobs only on G4 pass → S2 on G5+G6 pass. Any G3 violation anywhere = hard stop + post-mortem, per constitution.

---

## 6. (d) CROSS-BOT ISSUES (engine-level)

1. **Entry-reference staleness (T1.1)** — `engine.py:116-153`: fovea's direct `on_candle` runs BEFORE `bus.publish(CANDLE)`, so the entire fire→bracket→fill chain executes with bar N-1 references (breath `_absorb_history` cannot self-heal what the bus does not yet carry; gatekeeper `_last_close` is stale). Verified: SOLUSDT pos-000770 filled at close[769]×(1-1.5bps) vs detection-bar close[770]. Fix = publish-first ordering (§5 E1); N2's original concern (consumers acting on unseen evidence) is re-checked per consumer in §2.3/§2.4.
2. **Wiring-order documentation rot** — `core/events.py:11-16` documents "Scribe, Fovea, Trigger, Echo, Breath, Gatekeeper, Coroner, Immune, Maestro"; the engine constructs `scribe, fovea, assayer, trigger, breath, echo, gatekeeper, coroner, immune, maestro` (`engine.py:68-82`). Echo/Breath are swapped and the assayer is missing in the doc. Fix the docstring in v5.3 (subscription order is a contract; future A/B reasoning depends on it being true).
3. **Heartbeat cadence vs syndrome clocks** — heartbeats publish every 25 bars AFTER `on_bar_end` (`engine.py:149-153`), so coroner's CoD-191 streak (`_on_heartbeat`) lags up to 25 bars, and immune's `heartbeat_max_age_bars=30` leaves a 5-bar margin over `heartbeat_every=25`. Document + I-P3 margin.
4. **Dashboard/state schema rot** — `live/STATE_SCHEMA.md`: 9-bot roster (10 exist), v1 fovea stream keys vs live VRC keys, ledger documented as 101–199 while the data carries 190/191, `bot_metrics` (the v5.1 agent-state trove) undocumented → the "all-zero cards" symptom. Fix = S-P1 schema v2.
5. **Persist-block learning gaps** — only maestro patches persist. The ScaleLearner (fovea), PathogenTriage (immune), and cumulative alert tallies reset every ~15-min recycle; the scale ladder re-walks from 35→5 every session and locks (live: 4/5 symbols at scale 5, ceiling-pinned). Fix = F-P1 + I-P2.
6. **Assayer probe is a no-op against detection drought** — `assayer.py:596-602` `mult = max(mult, lift)` with a warming lens at 1.0 → lift 0.75 changes nothing; and the probe cannot create detections. Re-aim = A-P2; real fix = F-P2 shadows.
7. **Toll model has four independent implementations** — `fovea._round_trip_bps`, `assayer._round_trip_cost_bps`, `breath._round_trip_rate`, gatekeeper inline (`gatekeeper.py:424-427`). They agree today; any T2.4 maker-entry change MUST unify them or the gates and the lens diverge silently.
8. **CoD-191 is floor-only** — the ceiling pin (ratio ≥1.9, under-sized predictions — the current ETH/SOL/DOGE state) and recoveries are invisible to the coroner; only fovea's rate-limited recovery sees them. Fix = C-P3.
9. **Learned Poisson baselines adapt to syndrome records** — `coroner.py:720-736` folds synthetic 190/191 records into the baseline EWMA; chronic silence becomes "normal" and the alarm goes blind. Fix = C-P2.
10. **Bus history bounds** — 2000 records/topic: breath's `_absorb_history` and trigger's spam/consumed scans rely on it; at 1m cadence the candle deque spans ~33h, immune's stuck-position scan relies on GATE_OPENED/CLOSED retention (~2000 events). Safe at current cadence; document the bound in events.py.

---

## 7. IMPLEMENTATION ORDER (suggested)

1. Docs-first (zero risk): events.py wiring docstring, STATE_SCHEMA v2, live.json knob documentation (T-P2/E-P3) — one commit.
2. **E1 branch**: engine reorder + `entry_ref_bar_age` + journal assertion + CoD-109 + B-P1 veto trace + B-P2 overshoot metric + C-P1 classification. Run §5 protocol G0-G3. Ship as v5.3-core.
3. **S2 branch**: F-P1 persistence + F-P2/A-P1 shadows + C-P2 + C-P3 + I-P1/I-P2 + M-P1 + S-P2. Run G5/G6 (chained mode). Ship as v5.3 if green.
4. **O1 knobs** (overshoot buffer, scratch grace): only on G4 pass; default-off keys in live.json.
5. **W3 Tier-3** (counterfactual theta, markout-labeled bandit, magnitude sizer, lock-frac suggestion): land code default-off; promote individually in v5.4 with the same harness.

*Every patch above is default-off (or classification/observability-only) until its A/B gate passes; nothing lowers a quality threshold; the constitution holds.*
