# INTEGRATION.md — wiring VRC-SCALP into an existing engine (handoff)

This is the document for the agent that adds VRC to an existing trading
engine (e.g. the Bitunix stack the MRC spec targeted). It follows MRC-SCALP
v1.1 §15/§20-§47: inspect first, reuse the host's infra, safe defaults,
existing risk manager stays authoritative, phased rollout.

---

## 0. Non-negotiables (from the MRC spec, enforced by the code)

- **The host engine's risk manager is the final authority.** VRC proposes;
  `RiskManager.approve()`-style gates dispose. VRC can only *shrink*
  exposure relative to its caps.
- **VRC never places orders itself.** It emits decisions + audit records.
- **Safe defaults:** disabled, shadow mode, no live execution, single symbol
  per instance.
- **No duplicate market-data connections** if the host already has a
  Bitunix WS feed — adapt it (below), don't double-connect.
- **Do not change host strategy behaviour when VRC is disabled.**

## 1. What VRC needs from the host (data contract)

Per symbol, normalised to UTC, monotonic, one row per event:

```
trades:  ts, price, size, side   # side MUST be +1 buyer-initiated / -1 seller
quotes:  ts, bid, ask, bid_size, ask_size
l2:      ts, side, price, size   # optional; enables gap/resilience/PRI terms
```

If aggressor direction is missing or unreliable in the host feed, mark the
feature as uncertain and set `min_trades_dry_window` high — **do not invent
direction**; the whole edge model depends on that sign (MRC s.22.1).

`l2` optional: without it `gap_eff = 0` and the vacuum term stays silent
(documented, no silent guessing). `side` strings are `bid` / `ask`.

## 2. The two integration points (that's all)

**(a) Decision frame — call once per bar close (or per event-loop tick):**

```python
from vrc_scalp import EdgeConfig, RiskConfig, build_decision_frame

ec = EdgeConfig()          # everything tunable, frozen dataclass
rc = RiskConfig()          # mirror the host's caps here

frame = build_decision_frame(quotes_df, trades_df, l2_df, ec, tick=0.5)
```

The frame is a `pandas.DataFrame` indexed by bar time. Columns worth
surfacing on a dashboard (MRC s.32/40):

```
signal : raw_score, score_z, confidence, components c_*
context: beta_bps, beta_eff, beta_accel, resilience, gap_eff, liquidity_gap,
         pri_term, flow_norm, vpin, stretch_bps, momentum_bps, rv_bps
state  : state, state_stay_prob, state_utility_mult, data_valid, invalid_reason
utility: e_move_bps, u_long, u_short, lcb_long, lcb_short, hold_long,
         hold_short, cal_ratio, cv_cal, tail_bps, cal_n
odds   : p_stop, p_win, p_win_driftless, br_stop_bps, br_tp_bps   (v1.2.0)
```

**(b) Strategy lifecycle — `VRScalper.step()` is the one entry point:**

The old monolithic `run()` was refactored in v1.1.0 into `step(d, i)`
(advance exactly one bar) so the backtester and the live adapter drive the
IDENTICAL per-bar code path — parity by construction, not by imitation:

```python
from vrc_scalp import VRScalper
scalper = VRScalper(ec, rc)
equity = scalper.run(frame)          # backtest: loops scalper.step(d, i)
```

For live/paper use the bundled adapter (below) instead of hand-rolling the
fill/cancel/exit mirror — it IS that mirror, tested bar-for-bar against the
backtest (`test_live_parity_with_backtest`).

**(c) Live adapter — `LiveSignalEngine` (v1.1.0, merged from vacuum_edge
v0.5.0's adapter and rebuilt for VRC):**

```python
from vrc_scalp import EdgeConfig, RiskConfig, LiveSignalEngine

eng = LiveSignalEngine(EdgeConfig(), RiskConfig(), tick=0.1,
                       history_seconds=3600.0)

# feed the websocket streams (ts: epoch ms or pd.Timestamp, UTC)
eng.on_quote(ts, bid, ask, bid_size, ask_size)   # every book update
eng.on_trade(ts, price, size, side)               # every fill; side=+1 buy
eng.on_l2(ts, [("bid", px, sz), ("ask", px, sz), ...])  # optional levels

dec = eng.poll(ts)                               # ~1/s (each bar close)
if dec is None:                                   # nothing new completed
    ...
elif dec.action in ("enter_long", "enter_short"):
    ...  # host executor sends the market order, places the resting stop
    # at the reported stop level, then reports the REAL fill:
    eng.report_fill(ts, actual_fill_price)
elif dec.action == "exit":
    ...  # host flattens (or the resting stop already did):
    eng.report_exit(ts, actual_exit_price, "exchange_stop")

state = eng.state()     # dashboard dict: equity, position, buffers, calibration
```

Adapter guarantees:

- Only **completed** bars are evaluated (a partial bar would break parity
  with any replay).
- Latency is the SAME pending-order model as the backtest: a decision on
  bar t rests and fills at the then-prevailing prices of bar t+lag.
- `report_fill` replaces the theoretical entry with the actual fill;
  `report_exit` closes at an actual exchange-side fill (e.g. an intrabar
  stop) — the fix for the v0.5.0 weakness where an intrabar stop left a
  phantom position until bar close.
- `force_exit(ts, reason, fee_bps=None, slippage_bps=None)` is the operator
  kill switch; the optional overrides replace the exit-leg fee/slippage
  (carried over from vacuum_edge v0.5.0).
- The rolling buffer restarts the state machine/calibrator each rebuild:
  keep `history_seconds >=` the largest pipeline window + warm-up (3600 s
  default satisfies every default window). Frame rebuild cost is O(buffer)
  — budget ~0.2 s per poll per 1800-bar buffer on CPython.
- Late-arriving events (landing in an already-stepped bar) are a documented
  live-only hazard: the decision already made is not re-made.

For a first integration, the recommended shape is still **shadow-on-replay**
at the frame level, then **paper via the adapter** (identical code path),
then live — logging every Decision and `state()` snapshot.

## 3. Sizing, orders, and the host risk manager

- VRC sizes internally as `risk_usd / stop_bps`, vol-targeted, confidence-
  scaled, participation-capped (≤ 25% of visible touch depth at decision
  **and** at fill). Final quantity must still pass the host's risk manager
  before any real order (MRC s.26.1: rounding may only shrink, never grow).
- Orders implied by decisions: `place_entry` → IOC/marketable entry at the
  adverse side + slippage budget; `place_exit(reason=...)` → reduce-only
  market order after `fill_after_ts`; `stop` exits come from the resting
  stop the host should place at fill time.
- The decision audit list (`scalper.decisions`) has one record per
  placement/fill/cancel/reject with reasons — pipe it to the host's audit
  store (MRC s.39: append-only, never overwrite).

## 4. Configuration flags (host-side)

Map to the host's config system; these are the VRC-level switches:

```
VRC_ENABLED=false
VRC_MODE=shadow            # offline | replay | shadow | paper
VRC_LIVE_EXECUTION=false
VRC_NEW_ENTRIES_ENABLED=false
VRC_POSITION_MANAGEMENT_ENABLED=false   # invalidation/expiry exits first
VRC_KILL_SWITCH=false
```

Ablation switches (on `EdgeConfig`) let the host disable components in
production if a component degrades on venue data: `use_response`,
`use_resilience`, `use_pri`, `use_state`, `use_utility_gate`,
`use_calibration`, `use_invalidation_exit`, `use_barrier_gate`,
`use_race_gate`, and `adaptive_bracket` (v1.2.0: set `False` for the fixed
11/20 bps fallback bracket instead of the vol-scaled one).

## 4b. v1.2.0 integration notes

- **The bracket is per-position now.** `Decision.stop_bps` / `tp_bps` on
  enter/exit are the adaptive levels THIS trade carries (computed at the
  signal bar, carried through the pending order into the position). Place
  the resting stop at `entry_price * (1 - side*stop_bps/1e4)`; never assume
  the 11/20 config constants.
- **`Decision.p_win`** is the ADMISSION-time two-barrier race probability
  (P(TP before stop), from the calibrated drift + realised vol). Log it
  per trade; tune `min_race_edge_prob` per venue from its distribution.
- **Risk halts see mark-to-market equity** (open PnL counts). A
  consecutive-loss kill switch holds for the rest of the session and
  re-opens at HALF size at the next day boundary (or via `manual_reset()`);
  a max-drawdown halt is manual-reset only. `state()` exposes `halted`,
  `halt_reason`, `consecutive_losses`.
- **Trade records** now carry `stop_bps`, `tp_bps`, `p_win_entry`,
  `p_stop_entry`, `ts_decided` (the signal bar) — per-venue tuning
  telemetry.

## 5. Rollout gates (in order, no skipping)

1. **Replay** recorded venue data through `scripts/validate.py` (re-point
   `synthetic_feed` at your recordings). Gate: pooled t-stat > 0 on ≥ 300
   OOS trades, cost stress 1.5x still net-positive, sign-flip check passes.
2. **Ablation re-run on venue data** — every enabled component must earn
   its keep (its ablation row must not *improve* net expectancy). Disable
   the ones that don't (PRI ships disabled for exactly this reason).
3. **Shadow ≥ 2–4 weeks**: compare predicted `e_move_bps` vs realised
   markouts, `cal_ratio` stability, `beta_eff` distribution, state
   frequencies, invalidity rates.
4. **Paper trading** with the host's simulated fills; compare paper trades
   against backtest on identical windows (parity, MRC s.28).
5. **Controlled live validation** only after explicit user authorisation,
   with reduced caps, kill criteria below.

## 6. Kill criteria (turn VRC off when any fires)

- Pooled net expectancy over the trailing 100 paper/shadow trades < 0 after
  costs, t-stat < 0.
- `cal_ratio` pinned at a bound (`0.25` or `2.0`) for > 1 hour: the
  score→move mapping is out of regime.
- `data_valid` false-rate > 30% on a healthy feed: adapter problem, not a
  market problem — fix the adapter before blaming the model.
- Live/paper slippage > 1.5x the modeled `slippage_bps` on the median fill.
- Drawdown/vol-limit halts from the host risk manager (they are always
  authoritative anyway).

## 7. Known limitations (honest list)

- Synthetic-harness results are regression evidence, not profit evidence.
- `p_fill = 1` for market orders holds only under the participation cap; no
  maker path yet (slot exists in `UtilityEngine`).
- `E_move` is a capture-truncated markout expectation — an upper-bound-style
  filter, not an exact PnL forecast.
- Stops are modeled without decision latency (resting orders) with stop
  slippage; pending fills are marked at fill-bar close (bounded
  approximation, documented in ALGORITHM.md §16).
- PRI hurts on the synthetic harness and ships disabled; re-evaluate per
  venue.
- The barrier gate (`p_stop` first-passage veto) is per-trade NEUTRAL on the
  synthetic harness (see research/LOG.md): it neither adds nor removes net
  expectancy there, it trims ~10% of entries whose stop sits inside the
  noise. It ships ON as a risk rail at the coin-flip line (0.50); judge it
  on venue data where vol regimes actually explode, and tune the threshold
  from the reported `p_stop` distribution.
- The live adapter's per-poll cost is O(buffer); at 1 s bars with the 3600 s
  default buffer that is ~0.2 s/poll on CPython — fine for one symbol per
  instance (the documented deployment shape), not for hundreds of symbols.
