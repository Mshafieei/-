#!/usr/bin/env python3
"""PAPER-LIVE runner — VRC-SCALP v1.9.9 on the LIVE Bybit USDT-M perp feed.

v1.9.9 (RESTORE-REBUILD — re-applied 2026-12-08 after the SECOND sandbox
restore WIPED realdata/ at 21:13 UTC; the first wipe ~07:00 UTC had taken
v1.9.5-v1.9.8 with it — only git-tracked files and /tmp/my-project survive
restores, and the /tmp snapshot held v1.9.4 + the pyc-canary.  This build
re-applies the lost v1.9.8 evidence-backed HOST GATES, born from the
A1/A2 autopsy + offline gate-sim over the 144-trade v150 ledger —
no combination turned the ledger positive, but these four gates were
the only ones the sim could not refute):

  G-1  EARLY-SCRATCH (sim: +$222 across the ledger; autopsy: 40 trades
       with MFE < 3 bps bled -$320, 37 never reached 1 bps): adverse
       >= 3 bps for >= 2 s with runner MFE < 1 bps -> immediate TAKER
       scratch ("early_scratch"), deliberately BYPASSING min_hold_s.
  G-2  POST-EXIT COOLDOWN (sim: removes -$413.59 of re-entry churn):
       no new entries for 60 s after ANY close.
  G-3  HOUR SOFT-GATE (autopsy: 21-23 UTC held -$391.03 = 64.9% of all
       net losses, n=84): entries in 21/22/23 UTC get size x 0.5 — a
       soft tax, not a ban.
  G-4  SIDE SOFT-GATE (autopsy: long WR 13% vs short 28%): longs get
       size x 0.5.

  All four are config-driven (HOST_GATES_DEFAULTS + the profile's
  "gates" dict), fully instrumented (early_scratch exit rows,
  entry_skipped: post_exit_cooldown, hour_gate_mult / side_gate_mult on
  engine_enter) and PROVISIONAL — re-evaluate after 1-2 weeks of fresh
  ledger.  pyc-canary + PYTHONDONTWRITEBYTECODE (v1.9.5, anti stale-
  bytecode crash-loop) are already in this base.

v1.9.4 (SUBAGENT-REVIEW — the user's "test with your subagents, debug and
strengthen" pass: one adversarial code-review agent + one stress-test agent
ran against the v1.9.3 integration; every finding is fixed at its root and
double-checked):

  H-1  IC/CAILBRATION HARVEST DOUBLE-COUNT: _harvest_ic and
       _harvest_cal_history used an INCLUSIVE low cursor (searchsorted
       side="left") and landed the cursor ON the boundary bar — every bar
       except the first was scheduled TWICE (verified by the review agent
       on the real class).  pairs counted 2x -> the ic_block trigger
       (min_pairs 30) fired on half the real evidence; n_eff doubled ->
       t-stat inflated sqrt(2) -> the armed evidence multiplier reached
       full size at a true |t| ~1.42 instead of 2.0.  The low cursor is
       now EXCLUSIVE (side="right"), with a 1-us back-step on the first
       seed so bar 0 is still harvested exactly once.
  H-2  fs_admission FORENSICS WERE DEAD CODE: persist_trade read the
       admission-time honesty snapshot from book.pos AFTER on_exit had
       already set pos = None — the 9 v1.9.3 CSV columns
       (ic_state_entry / ti5_z_entry / ...) shipped empty on every row.
       on_exit now pops the snapshot onto the EXIT RECORD before the
       position clears; persist_trade reads it from the record.
  M-1  STALE-FEED FALSE GREEN: the guard reset last_quote_ts WITHOUT a
       fresh quote, so a dead feed flipped feed.ok true every ~30 s and
       the log filled with identical STALE_FEED noise.  One-shot per
       episode; feed.ok stays false until a real quote lands.
  M-2  REST STALL FROZE PROTECTION: 4 retries x 8 s timeout let one API
       hang freeze the loop ~40-90 s WITH A POSITION OPEN (bracket fills,
       ratchet, thesis-dead scratch, stale kill all behind the fetch).
       Now 2 retries x 3 s (~8 s worst per call) and the loop runs the
       protective bracket/maker-exit/scratch checks BEFORE the 1 Hz
       tape/L2 fetches.
  L-1  true_costs FEES: venue-true fees are passed in (binance taker 5.0
       was still charged 5.5) and the exit leg reads the row's exit_mode
       first (maker-window signal exits on non-TP reasons were charged
       taker — true_net understated 3.5 bps on every such row).
  L-2  MARKOUT JOURNAL DILUTION: only signal-quality vetoes (ic_block /
       flow_extreme_* / arrival_chaos) are journaled; routine
       cooldown/warmup vetoes no longer evict the evidence the journal
       exists for; the +30 s markout records its capture age.
  L-3  OUT-OF-ORDER TAPE GUARD (FlowTape.add): a late print no longer
       resets the wall-second grid backwards (lost maxq samples and
       double-counted decay gaps).
  L-4  HAWKES COLD-START SPIKE: the first quiet reads after a boot read
       burst_z ~ 11-14 at ANY feed rate (base_var init 1e-6 absorbs
       almost nothing over a short dt).  base_var is now floored at the
       mu scale (the irreducible Poisson-baseline fluctuation): quiet
       reads |z| < 2, a REAL arrival explosion still reads z >> 8.
  L-5  ERA-ROW SORT: mixed ISO/space timestamp eras are parsed, not
       string-sorted (' ' < 'T' misordered same-date rows).
  #9   WARMUP IndexError: a sparse frame made add_score_stats read
       bar_seconds.iloc[0] on an EMPTY resample -> poll() raised every
       second until ~8 bars completed (stress test #9: 212 raises).
       Empty-frame guard + IndexError joined _frame's fail-soft set.

Stress suite (subagent-built, scripts/test_fs_stress.py): 29/29 PASS.
Invariants: 23/23 PASS.

v1.9.3 (FS-MERGE — the user's fs-engine bundle merged where the EVIDENCE
says it strengthens this engine; every port carries its upstream proof):
  F-1  HONEST-IC STACK (fs util/stats.py + engine._edge_evidence): the
       composite score is measured against realized forward returns
       (sigma-of-horizon units, 30-bar horizon, 15 s cadence, predictor-side
       selection, cold-sigma guard, overlap-adjusted n_eff t-stat).
       r <= 0 with >= 30 pairs => the HOST BLOCKS entries (ic_block): the
       signal is measured anti-predictive on the live tape — the fs gate
       that correctly refused to trade while its ensemble held IC -0.19 on
       real BTC.  Size scales with evidence when armed (0.25 + 0.75 *
       min(|t|/2, 1); fs EVIDENCE_FLOOR).  Survives restarts (fs_ic pairs).
  F-2  TAKER-FLOW FAMILY (fs features/flow.py v8): ti_z / ti5_z / run_z /
       maxq_z on a closed-wall-second grid, z over trailing 300 s.  fs
       real-tape mining: IC +34/+25/+20 x1e-3 at 15/30/60 s, 7/7 days same
       sign — the strongest real-tape numbers in that repo.  Host veto
       (flow_extreme): a SUSTAINED extreme against the entry side
       (side*ti5_z <= -2.5 or side*run_z <= -2.5 or side*maxq_z <= -3.0).
  F-3  HAWKES ARRIVAL INTENSITY (fs features/hawkes.py): bivariate
       exp-kernel per side; signed = buy-vs-sell aggression clustering,
       burst_z = arrival explosion vs own baseline (fs: hawkes_signed IC
       100% sign-consistent 7/7 days).  Host veto (arrival_chaos):
       burst_z > 8 blocks BOTH sides (the vol-lockout's microstructure
       cousin); hawkes_signed is logged as admission forensics.
  F-4  FEE-INCLUSIVE SIZING (fs live profile): size = risk / (stop + fee)
       — the loss AT THE STOP including the blended round trip equals the
       risk budget.  Before: a "25 bps at stop" trade really risked
       stop + ~6 bps of fees = ~1.4x the budget (every loss ~40% larger
       than sized).  Engine-side (risk.size_usd fee_rt_bps), both profiles.
  F-5  STOP COST-SUBMERSION GUARD (fs agents/risk.py): stop_bps must clear
       the blended round trip + this bar's spread (stop_below_cost) — a
       stop inside the fee+spread band is noise-stopped by construction.
  F-6  CAPPED STATE STREAMS (fs v20 CappedJsonlWriter): *_log.jsonl
       in-place truncates at 32 MB with a session marker re-emitted (fs
       measured 73 MB in 2.7 h live); in-memory audit list bounded at 4000.
  F-7  MARKOUT COUNTERFACTUAL JOURNAL (fs mrc.py): every HOST-VETOED
       engine entry is journaled to {base}_markout.jsonl and marked out at
       +30 s / +150 s — "evidence collection on trades you never took",
       the cheapest way to measure whether a veto helps.
  F-8  L2 SHADOW POLL: 1 Hz orderbook?limit=25 -> 25-level imbalance z +
       wall distance, logged to state + trade forensics.  OBSERVABILITY
       ONLY (the 0.70-weight gap term has never run on live data — score
       authority only after its own IC is measured; fs discipline).
  NOT ported (fs audit verdict — anti-predictive on real data): the 5
  sim-native decoders, Hurst confidence gating, VPIN flow_z veto, the full
  bandit committee.  Measurement discipline over machinery.

v1.9.2 (AUTOPSY_v192 — the FULL-LEDGER post-mortem the user demanded after
"it's all losses": every trade file of every engine reconciled to the
equity ledger, then the surviving root cause fixed):
  P-1  EXECTEST DONATION VALVE CLOSED: the -585.22 ledger (98% of all four
       engines' losses) traced to the diagnostic profile's RELAXED COST/EV
       gates — cost_gate_mult 0.1 admitted brackets with e_move 0.8-3.5 bps
       (below the ~6 bps blended round trip) and min_ev_bps -8 admitted a
       KNOWN-negative EV band (realized non-win mean -10.6 bps).  5 of the
       13 v1.9.1-session trades died as utility_gone/edge_flip churn at
       true_net ~-10.6 bps each; the 23:34-00:16 chain lost -$31.9 in 5
       marginal admissions.  The diagnostic has surfaced its execution
       weaknesses (E-1/E-2/E-3, ratchet, oracle); admitting known-negative
       EV is donation, not diagnostics.  cost_gate_mult 0.1 -> 0.5,
       min_ev_bps -8 -> 0, hard drawdown cap 20% -> 10%.
  P-2  RECONCILIATION PROOF: equity ledger (book-authoritative) reconciles
       EXACTLY with the archived trade files (v150 -98.67 + v150_2 -438.83
       + current -47.72 = -585.22); no missing money, no ledger bug.  The
       CSV engine_pnl_usd empty-cell rows are bracket-resolved exits (the
       host books the fill) — not a writer bug; earlier autopsy misread
       the column alignment.
  P-3  STALE-PYC GUARD: the 18:55 UTC crash-loop
       (TypeError: UtilityEngine.__init__() got an unexpected keyword
       argument 'maker_fee_bps') was a stale __pycache__ against updated
       sources; the restart procedure now clears the package cache.

v1.9.1 = the SIXTH AUTOPSY edition (REGIME-HONEST ORACLE +
ANTI-CHOP ADMISSION), every fix maps to a measured root cause in the
live v1.9.0 sessions — evidence in realdata/state/*_log.jsonl):

v1.9.1 changes (per AUTOPSY_v191 findings — evidence -> fix):
  G-1  DRIFT-EXHAUSTION CAP: the v1.8.0 drift gate blocked COUNTER-drift
       entries but let WITH-drift chases through.  Every entry admitted
       with |drift| >= 24 bps over the last 90 s finished <= 0 net (two
       BE-scratches, then -9.9 / -14.6 / -19.3 bps — chasing a move the
       tape already spent); the only winner entered at drift +5.4.
       |drift| >= 30 bps now blocks BOTH directions until the window
       normalizes.  (config: drift_exhaust_bps)
  G-2  FLOW-STABILITY (CHOP) GATE: 08:14-08:19 — four entries in five
       minutes with the smoothed aggressor flow flipping sign every
       minute, every one dead on arrival (MFE 0-3.4 bps, -$16.43).  The
       flow-LEVEL gate cannot see sign instability; the new gate demands
       the flow's sign to have agreed with its current sign for >= 60% of
       the last 15 bars.  (config: chop_window_bars / chop_min_agree)
  O-1  SOFT-LOSS ORACLE LEARNING: six straight utility_gone / edge_flip
       net losses never entered the EV oracle's race ring (bracket-
       resolved closes only) — the realized TP-first rate stayed frozen
       while the engine kept admitting marginal trades against a tape
       that had already refuted them.  Soft exits with net <= -0.5 bps
       now enter the ring as non-wins.  (oracle_soft_losses)
  O-2  REALIZED LOSE-NET PRICING: with soft losses in the ring the non-TP
       branch of the EV is priced with the trailing MEAN NET of non-win
       closes (a history of -10 bps utility_gone exits must not be
       priced as -31 bps full stops) — the honest loss branch.
  O-3  STALENESS CAP (the 23:34 hole): a 14.7 h old ring fully relaxed
       the oracle's correction to 1.0 -> p_eff jumped 0.24 -> 0.52 ->
       two marginal brackets passed and died within seconds (-$16.97).
       SILENCE IS NOT EVIDENCE OF RECOVERY — the relax can now only climb
       to the correction the FULL ring supports.  (ev_stale_allring_cap)
  S-1  SIDE-EV ADMISSION BLOCK: the ring's realized per-side net EV ran
       long -23.8 / short -5.1 bps while longs kept being admitted (the
       v1.7.0 side brake only cut SIZE — paying full fees to bleed
       slower).  A side at/below the brake line over enough closes is now
       REFUSED entirely until a fresh close refutes the evidence.
  F-D  TRUE MFE FORENSICS: a +36 bps TP exit recorded mfe 4.9 — the
       engine's bar-close conservative mark lags the intrabar run while
       the host's quote-frequency runner_mfe was discarded.  The durable
       row now carries max(engine mfe, runner mfe).
  F-E  TP-RATE BRACKET FEEDBACK: the stop-rate controller pinned the
       floor mult at 2.5 (stop 30 bps, TP 45 bps) while the realized
       TP-first rate collapsed to 0.2-0.24 — the TPs became structurally
       unreachable.  The controller now also narrows the bracket when the
       trailing TP rate starves (< 15%).

v1.9.0 = the FIFTH AUTOPSY edition (LEDGER TRUTH + REGIME-DEFENSE,
every fix maps to a measured root cause in the live v1.8.0 sessions —
evidence in realdata/state/*_log.jsonl):

v1.9.0 changes (per AUTOPSY_v190 findings — evidence -> fix):
  L-1  PROTECTED-SCRATCH NEUTRALITY (engine risk counter): a stop-reason
       exit with gross >= 0 (the breakeven ratchet held) is NEUTRAL for
       the consecutive-loss kill switch.  Evidence: a +7.5 bps gross BE-stop
       (-$0.0002 net) counted as loss #5 and tripped a 5-loss kill switch
       on a literally-protected scratch.
  L-2  HOST-AUTHORITY ENTRY VETO (eng.abandon_position): every host-side
       entry veto now ABANDONS the engine's internal position/pending
       order — it never lived its own bracket life again.  Evidence: the
       engine ledger drifted to $8,777 against the venue-true paper book's
       $9,453 (-$676 of phantom trades the host never executed), polluting
       sizing (equity-scaled), kill switch, EV ring and the dashboard.
  L-1b ENGINE-LEDGER RE-BASE ON RESUME: the engine's risk equity re-bases
       to the paper book's booked equity at every resume — the venue-true
       paper book is the ONLY ledger (same root cause as L-2).
  L-1c ENGINE-STREAK RE-BASE ON RESUME: the engine's consecutive-loss
       counter re-bases to the durable CSV's true trailing streak (L-1
       rule) — SOL's counter said 4 while its true last close was a win.
  L-3  BOOT TAPE WARM-UP: no entries for the first 120 s after a boot — the
       tape gates (drift over 90 s, flow confluence) return NaN — i.e.
       PASS — while their windows fill.  Evidence: 5 entries in the 6 min
       after a restart, ALL losers (MFE 0-3 bps, dead on arrival, -$16.4).
  L-4  SCRATCH LADDER (runner-level): 3+ consecutive NET-loss closes (any
       reason, protected scratches neutral) -> escalating 60/120/300 s
       stand-down + size x0.85 per scratch (floor 0.4x) + 1.5x min_edge
       entry requirement; a win resets it.  Evidence: 4 utility_gone
       scratches in 4.5 min (-$16.4) while the stop ladder saw "nothing"
       and sizes stayed at full.
  Plus: the flock single-instance lock + PID-unique tmp writes (the
  02:59 double-spawn left 8 processes racing the same state files).

v1.8.0 = the FOURTH AUTOPSY edition (all 101 closed trades of the
v1.6.0/v1.7.0 live sessions autopsied against the recorded decision trail —
every fix maps to a measured root cause in realdata/out/AUTOPSY_v180.md,
and every NEW filter was COUNTERFACTUALLY VALIDATED on the same 101
trades before shipping):

Engine set (each an independent $10,000 paper account):
  honest   x BTCUSDT / SOLUSDT / DOGEUSDT  — PRODUCTION gates + v1.8.0
             tape-alignment admission gates.
  exectest x BTCUSDT — EXECUTION DIAGNOSTIC: signal gates relaxed BY DESIGN
             so the full lifecycle exercises on live data, but now WITH the
             p_stop admission gate (0.55) + the v1.8.0 gates + the v1.9.2
             honest EV/cost gates (min_ev 0, cost_mult 0.5) — the diagnostic
             must surface bugs, not donate the account.

v1.8.0 changes (per AUTOPSY_v180 findings — evidence -> counterfactual):
  E-1  TAPE-DRIFT GATE (engine-level): block entries AGAINST a trailing
       90 s drift >= 12 bps.  Evidence: LONG into the falling tape won
       11.8% vs SHORT 26.0%; counterfactual +$84.06 (16 blocked, 3 winners
       +$14.01); direction-robust at 8/12/20 bps.
  E-2  ENTRY CADENCE GOVERNOR (engine-level): min 100 s between EXECUTED
       entries (60 s for the diagnostic).  Evidence: 1 trade / 2.5 min in
       the 21:00-22:59 chop = 77% of the loss; rapid re-entries averaged
       -5.52/trade vs -3.14; counterfactual +$132.91.
  E-3  FLOW-CONFLUENCE GATE (engine-level): block entries when the smoothed
       signed-aggressor imbalance is strongly against the side (< -0.30).
       Evidence: 56% of stopped trades were NEVER in profit (median MFE
       0.0 bps) — the signature of stepping in front of one-sided aggression.
  E-4  ESCALATING CIRCUIT BREAKER (engine stand-down latch): the old runner
       cooldowns (30/45/60 s) only paused the PAPER book while the engine
       kept entering internally; 99% of the session's loss happened inside
       streaks >= 5.  Now the ENGINE's entry path itself parks for 60/120/
       300/600/900 s by consecutive-stop count (set_entry_standdown).
  E-5  p_stop ADMISSION GATE for the diagnostic too (max 0.55): the worst
       streak was admitted at the model's own p_stop 0.86; counterfactual
       +$31.73 (13 blocked, 1 winner).
  X-1  BREAKEVEN RATCHET (runner-level, host bracket authority): once MFE
       >= 10 bps the paper stop ratchets to entry + 8 bps — a trade that
       showed a real profit never gives it ALL back to a full stop.
       Counterfactual: +$34.39 (bounded +$96 with unreliable-mfe rows).
  X-2  30 s THESIS-DEAD SCRATCH (runner-level): at 30 s, if unrealized
       gross < +2 bps, exit taker immediately.  Counterfactual: -$81.82
       -> -$24.04 = +$57.78 (11 dead trades; false-positive cost <= $13.71).
  X-3  EXIT URGENCY: signal exits on a NOT-CLEARLY-PROFITABLE position go
       TAKER IMMEDIATELY (no 3 s maker window).  Evidence: maker-window
       taker fallbacks were 11 losers / 1 winner at -10.4 bps avg — the
       window fills when you don't need it and fails when you do.
  B-1  AUDIT-TRAIL HARDENING: heartbeat event every 60 s + reopen-on-error
       log writes (the v1.6.0 session had a 20-min audit gap: 8 trades in
       the CSV with zero log events).
  B-2  FORENSIC MERGE FIX: the engine trade metadata match widened (same
       side, nearest-within-180 s) — 3/101 rows previously lost their
       admission metadata; misses are now AUDITED, never silent.
  B-3  ROTATION-AWARE ORACLE SEEDING: the EV oracle's ring now seeds from
       ALL durable trades CSVs (current + every rotated era), so a header
       change no longer forgets the realized model-vs-reality evidence.
  Plus three new forensic CSV columns (drift_bps_entry, flow_imb_entry,
  entry_gap_s) so the next autopsy measures the gates from the CSV alone.

Retained from v1.7.0: vol lockout (F-1), floor-freeze fix (F-2), EV oracle
(F-3), per-symbol depth floors (F-5), per-side EV brake (F-6).
Retained from v1.6.0: noise-scaled bracket (A-1/A-2), breakeven-floored
trail (A-3), in-streak bracket feedback (A-4), maker-first signal exits
(A-6, now X-3-qualified), admission-time audit + forensic CSV (A-7).

Feed: api.bybit.com public REST (no key, read-only):
  /v5/market/orderbook      (top of book, ~2 Hz)
  /v5/market/recent-trade   (tape, 1 Hz)

Outputs (dashboard + agent):
  state/{profile}_{symbol}.json     live snapshot (rewritten ~every 10 s)
  state/{profile}_{symbol}_trades.csv  closed paper trades (durable)
  state/{profile}_{symbol}_weakness.json  live weakness analytics (true-cost)
  state/{profile}_{symbol}_log.jsonl    every decision/event audit

Usage: python3 paper_live.py --symbol SOLUSDT --profile honest --equity 10000
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import json
import math
import os
import signal
import sys
import time
import traceback
import urllib.error
import urllib.request

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "vrc_scalp"))

from vrc_scalp.config import EdgeConfig, RiskConfig  # noqa: E402
from vrc_scalp.live import LiveSignalEngine  # noqa: E402
from vrc_scalp.fs_merge import CappedJsonlWriter  # noqa: E402
from vrc_scalp.utility import UtilityEngine  # noqa: E402


def _pyc_canary() -> None:
    """v1.9.5 (PYC-CANARY): sandbox snapshot/restore can leave __pycache__
    bytecode that is stale yet mtime-valid — the 2026-12-05/07 crash loops
    (three dead engine generations, ``TypeError: UtilityEngine.__init__()
    got an unexpected keyword argument 'maker_fee_bps'``) ran CORRECT source
    through ANCIENT cached bytecode.  A script executed as __main__ is never
    served from cache, so this canary always runs fresh: it compares the
    imported classes against the fields the current source actually defines
    (subset semantics — new fields are fine, missing ones are fatal).  On
    mismatch it purges every __pycache__ under the package and re-execs the
    process once (fresh compile from source); if the SECOND start still
    disagrees the engine exits with a loud honest message instead of
    error-storming mid-run (no infinite exec loop: env marker guards)."""
    import dataclasses
    import glob
    import shutil
    need_util = {"score_scale_bps", "taker_fee_bps", "maker_fee_bps",
                 "entry_mode", "slippage_bps", "z_confidence", "lambda_tail",
                 "p_fill"}
    have_util = {f.name for f in dataclasses.fields(UtilityEngine)}
    # v2.0.0 (AUDIT-4b F9): the canary also asserts the host<->package API
    # contract — the restore-wipe left the host calling three methods the
    # package never defined (ic_state/flow_state/abandon_position) and the
    # field-subset check could not see it.
    need_api = ("ic_state", "flow_state", "abandon_position",
                "seed_race_oracle", "set_entry_standdown",
                "set_stop_floor_mult", "report_fill", "report_exit",
                "force_exit")
    ok = (need_util <= have_util
          and "maker_fee_bps" in EdgeConfig.__dataclass_fields__
          and all(hasattr(LiveSignalEngine, _m) for _m in need_api))
    if ok:
        return
    msg = (f"[pyc-canary] STALE BYTECODE detected: UtilityEngine fields "
           f"{sorted(have_util)} / EdgeConfig lacks maker_fee_bps — source "
           f"defines {sorted(need_util)}")
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()
    if os.environ.get("VRC_PYC_REEXEC") == "1":
        sys.stderr.write("[pyc-canary] re-exec already tried; refusing to "
                         "loop — exiting (guardian will report this).\n")
        sys.exit(2)
    for d in glob.glob(os.path.join(HERE, "..", "vrc_scalp", "**",
                                     "__pycache__"), recursive=True):
        shutil.rmtree(d, ignore_errors=True)
    os.environ["VRC_PYC_REEXEC"] = "1"
    os.execv(sys.executable, [sys.executable] + sys.argv)


_pyc_canary()

STATE = os.path.join(HERE, "state")
os.makedirs(STATE, exist_ok=True)

BYBIT = "https://api.bybit.com"
STALE_KILL_S = 30.0     # no quotes for this long -> paper halt + log
WRITE_EVERY_S = 10.0    # state snapshot cadence (heartbeat)

# v1.9.3 (FS-MERGE): the audit log is SIZE-CAPPED (fs v20 CappedJsonlWriter;
# measured 73MB in 2.7h on the fs live session before the cap — our
# *_log.jsonl files grow unbounded across restarts).  In-place truncate
# keeps the inode; a session marker is re-emitted after every truncation.
LOG_CAP_BYTES = 32 * 1024 * 1024
EVENTS_CAP = 4000        # in-memory audit list bound (was unbounded)
# v1.9.3 (FS-MERGE): the markout counterfactual journal — every HOST-VETOED
# engine entry is journaled and marked out at +30 s / +150 s (fs mrc.py
# markout-scored counterfactual journal: "evidence collection on trades you
# never took" — the cheapest evidence engine there is).  Capped at 16MB.
MARKOUT_CAP_BYTES = 16 * 1024 * 1024
MARKOUT_H1_S = 30.0
MARKOUT_H2_S = 150.0
# v1.9.4 (SUBAGENT-REVIEW L-2): only SIGNAL-QUALITY vetoes feed the markout
# counterfactual journal.  The old journal took every veto class and a
# 200-slot oldest-drop buffer — routine boot_warmup / loss_cooldown /
# scratch_cooldown entries diluted (and eventually evicted) exactly the
# evidence the feature exists for: "was the ic_block / flow veto right?"
MARKOUT_JOURNAL_REASONS = ("ic_block", "flow_extreme_ti5",
                           "flow_extreme_run", "flow_extreme_maxq",
                           "arrival_chaos")
# v1.9.3 (FS-MERGE): the host admission thresholds for the ported fs
# evidence.  ti5_z / run_z: fs real-tape mining IC +25-34 x1e-3 at 15-30 s,
# 7/7 days same sign — a SUSTAINED extreme against the entry side means
# one-sided aggression into the trade (our own flow_against gate measured
# 56% of stopped trades never in profit; these are the measured-harder
# versions).  maxq_z (single aggressive sweep): fires on prints, so a
# stricter bar.  Hawkes burst_z (arrival-intensity explosion): the vol
# lockout's microstructure cousin — blocks BOTH sides.
FLOW_TI5_VETO_Z = -2.5
FLOW_RUN_VETO_Z = -2.5
FLOW_MAXQ_VETO_Z = -3.0
HAWKES_CHAOS_Z = 8.0
IC_WARMUP_MULT = 1.0     # honest: warmup is not an opinion (engine has
                         # plenty of gates already); blocked/armed below

# venue-true fee tiers (bps per side) — Bybit linear non-VIP
VENUE_FEES = {
    "bybit": dict(taker_fee_bps=5.5, maker_fee_bps=2.0),
    "binance": dict(taker_fee_bps=5.0, maker_fee_bps=2.0),
}

# per-symbol honest tuning (validated horizons, v140_scripts/q5e_final_ev:
# h* BTC 60-90 s, SOL 120-150 s, DOGE 30-45 s — e_move scales with horizon).
# v1.7.0 (AUTOPSY_v170 F5): DOGE min_depth_usd 5000 -> 2000 — the Bybit
# DOGEUSDT touch book is genuinely thinner than BTC/SOL and the flat 5000
# floor rejected 113 of ~400 candidate bars (thin_depth) with ZERO trades
# in 4 h, while DOGE's live-measured odds were the BEST of the three
# (p_stop 0.29 / p_win 0.53).  The participation cap (25% of the depth
# EWMA) already protects fills; the floor only forecloses the market.
HONEST_SYMBOLS = {
    "BTCUSDT": dict(time_stop_seconds=90.0, opportunity_half_life_s=60.0),
    "SOLUSDT": dict(time_stop_seconds=150.0, opportunity_half_life_s=90.0),
    "DOGEUSDT": dict(time_stop_seconds=45.0, opportunity_half_life_s=25.0,
                     min_depth_usd=2000.0),
    # any other symbol trades the generic honest defaults
}

PROFILES = {
    "honest": dict(
        edge=dict(entry_mode="maker"),
        risk=dict(),
        note="PRODUCTION v1.9.3-fsmerge: full gates + maker-entry + resting "
             "maker-TP (blended round trip ~6.1 bps vs 9.5 taker), confirm-2 "
             "entries, min-hold 10s, noise-scaled bracket (stop ~1σ horizon, "
             "rr 1.5), breakeven-floored trail, VOL LOCKOUT + EV ORACLE + "
             "per-side EV brake + TAPE GATES (drift/cadence/flow) + breakeven "
             "ratchet + 30s thesis-dead scratch + escalating stand-down "
             "breaker + v1.9.0 scratch ladder/boot warm-up/host vetoes + "
             "v1.9.1 drift-exhaustion/flow-chop/regime-honest oracle + "
             "v1.9.3 FS-MERGE: honest-IC block (r<=0 stands down), taker-flow "
             "vetoes (ti5/run/maxq), Hawkes arrival-chaos veto, fee-inclusive "
             "sizing, stop-below-cost guard, capped logs, markout counterfactual "
             "journal, L2 shadow observability. Standing down when the model's "
             "odds are proven dishonest is CORRECT behavior.",
    ),
    "exectest": dict(
        edge=dict(entry_mode="maker",
                  # v1.9.2 (AUTOPSY_v192 P-1): cost_gate_mult 0.1 -> 0.5.
                  # Live evidence (the -585.22 ledger, 98% of all four
                  # engines' losses): the 0.1 multiplier admitted brackets
                  # with e_move 0.8-3.5 bps — BELOW the ~6 bps blended
                  # round trip — 5 of 13 v1.9.1-session trades died as
                  # utility_gone/edge_flip churn at true_net ~-10.6 bps
                  # each.  0.5 still admits denser diagnostics than
                  # production (1.0) but refuses structurally -EV brackets.
                  cost_gate_mult=0.5, min_edge=0.5, min_edge_z=0.8,
                  use_utility_gate=False, use_barrier_gate=True,
                  max_stop_hit_prob=0.55,
                  use_race_gate=False, min_net_edge_bps=-50.0,
                  # v1.8.0 (AUTOPSY_v180 E-2): the diagnostic keeps a DENSER
                  # cadence than production (60 s vs 100 s) — it still
                  # surfaces execution bugs — but no longer re-enters the
                  # chop seconds after a stop (rapid re-entries averaged
                  # -5.52/trade vs -3.14 for slower ones).
                  min_entry_gap_s=60.0,
                  # v1.9.2 (AUTOPSY_v192 P-1): min_ev_bps -8.0 -> 0.0.
                  # The -8 valve was the single biggest donor: with the
                  # realized non-win mean ~-10.6 bps and the O-1 soft-loss
                  # ring, it admitted an EV ~-3.5 band that produced the
                  # 23:34-00:16 chain (5 losses, -$31.9) and 9 consecutive
                  # losses overall.  The diagnostic has surfaced its
                  # execution weaknesses (E-1/E-2/E-3, ratchet, oracle);
                  # continuing to admit KNOWN-negative-EV trades is no
                  # longer diagnostics, it is donation.  EV >= 0 keeps the
                  # profile denser than production while honest.
                  min_ev_bps=0.0),
        # v1.5.0 (autopsy R-1): the diagnostic KEEPS TRADING through losing
        # streaks — the whole point is exposing weaknesses on live data, and
        # a halted diagnostic collects no evidence.  Daily-loss and
        # consecutive-loss halts are effectively off.
        # v1.9.2 (P-1): the absolute survival cap 20% -> 10% — the ledger
        # reached -5.85% under the 20% cap; a diagnostic that must never
        # dominate the account's PnL deserves a tighter hard stop.
        risk=dict(kill_switch_consecutive_losses=1000,
                  max_daily_loss_pct=50.0, max_drawdown_pct=10.0),
        note="EXECUTION DIAGNOSTIC v1.9.3-fsmerge — signal gates relaxed BY "
             "DESIGN, halts OFF (trades through losing streaks); maker-first "
             "signal exits + forensic CSV columns; v1.9.2: EV gate HONEST at "
             "min_ev 0 + cost gate 0.5 + 10% hard drawdown cap; v1.9.3 "
             "fs-merge: honest-IC block + flow/hawkes vetoes + fee-inclusive "
             "sizing apply here too (the diagnostic must surface bugs, not "
             "donate). Denser than production, no longer structurally -EV.",
    ),
}

# v1.9.9 (RESTORE-REBUILD — re-applied AUTOPSY_v198 host gates; born from
# the offline gate-sim over the 144-trade v150 ledger, see file header):
# config-driven (a profile may override any key via PROFILES[x]["gates"]),
# fully instrumented, PROVISIONAL — re-evaluate after 1-2 weeks of fresh
# ledger.  Setting any multiplier to 1.0 / cooldown to 0 disables that
# gate without touching any other code path.
HOST_GATES_DEFAULTS = dict(
    # G-1 early scratch: mark >= 3 bps ADVERSE for >= 2 s while runner
    # MFE never paid 1 bps -> immediate taker scratch, bypasses min_hold_s
    # (sim: +$222; autopsy: 40 trades with MFE < 3 bps bled -$320).
    early_scratch_bps=3.0,
    early_scratch_min_elapse_s=2.0,
    early_scratch_max_mfe_bps=1.0,
    # G-2 no re-entry for 60 s after ANY close (sim: removes -$413.59 of
    # immediate re-entry churn).
    post_exit_cooldown_s=60.0,
    # G-3 21-23 UTC held 64.9% of all net losses -> size x0.5 (soft tax,
    # not a ban).
    soft_gate_hours_utc=(21, 22, 23),
    soft_gate_hour_size_mult=0.5,
    # G-4 longs WR 13% vs shorts 28% -> long size x0.5.
    long_size_mult=0.5,
)


# v1.9.4 (SUBAGENT-REVIEW M-2): the 1 Hz loop makes up to 3 sequential
# REST calls per iteration; the old 4 retries x 8 s timeout let one API
# hang freeze the loop ~40-90 s WITH A LEVERAGED PAPER POSITION OPEN —
# bracket fills, breakeven ratchet, thesis-dead scratch and the stale-feed
# kill were all frozen behind the fetch.  2 retries x 3 s caps the worst
# stall ~8 s per call; the loop order was also re-arranged so the
# protective bracket checks run BEFORE the tape/L2 fetches.
def get(url: str, retries=2):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "paper/1.4"})
            with urllib.request.urlopen(req, timeout=3) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (418, 429):        # rate-limit ban: back off
                # v2.0.0 (AUDIT-4b F6): 12s in-loop sleeps froze the protective
                # bracket checks 25-75s with an open position; 3s bounds the
                # blackout while still respecting the ban.
                time.sleep(3.0)
            last = e
            time.sleep(0.4 + i)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.4 + i)
    raise RuntimeError(f"GET {url[:80]} failed: {last}")


def fetch_quote_bybit(symbol: str):
    r = get(f"{BYBIT}/v5/market/orderbook?category=linear&symbol={symbol}&limit=1")
    res = r.get("result") or {}
    b, a = (res.get("b") or [[None]])[0], (res.get("a") or [[None]])[0]
    if not b or not a or b[0] is None or a[0] is None:
        return None
    return {"time": int(res.get("ts", 0)), "bid": float(b[0]), "ask": float(a[0]),
            "bidQty": float(b[1]), "askQty": float(a[1])}


def fetch_trades_bybit(symbol: str, seen: set, keep: list):
    """New trades since last poll, deduped by execId (bounded memory)."""
    r = get(f"{BYBIT}/v5/market/recent-trade?category=linear&symbol={symbol}&limit=200")
    out = []
    for t in (r.get("result") or {}).get("list") or []:
        eid = t.get("execId")
        if eid in seen:
            continue
        seen.add(eid)
        keep.append(eid)
        out.append({"ts": int(t["time"]), "price": float(t["price"]),
                    "size": float(t["size"]),
                    "side": 1 if t["side"] == "Buy" else -1})  # taker side
    if len(keep) > 20000:
        for eid in keep[:10000]:
            seen.discard(eid)
        del keep[:10000]
    out.sort(key=lambda x: x["ts"])
    return out


# ----------------------------------------------------------------- book
class PaperBook:
    """The paper account: real fills modelled on live quotes.

    v1.4.0 (LIVE_DOCTOR): entries book at the ENGINE's resting limit
    (Decision.price carries placed_px — no more fabricated fills at the
    current touch); the TP rests as a post-only limit and fills only on a
    STRICT trade-through (maker fee, zero slippage); the stop path stays
    taker + stop_slippage; every event is audited to the jsonl.
    """

    def __init__(self, symbol: str, equity: float, ec: EdgeConfig, log):
        self.symbol = symbol
        self.equity = float(equity)
        self.ec = ec
        self.log = log
        self.pos = None          # dict(side, px, size_usd, entry_ts, stop_px, tp_px, mode, fee_in, tp_mode)
        self.last_quote = None
        self.trades = []         # closed trades pending CSV append
        self.fees_paid = 0.0
        self.n_trades = 0

    def quote_fill(self, side: int) -> float:
        """Executable price for a taker fill at the freshest quote."""
        q = self.last_quote
        slip = q["mid"] * self.ec.slippage_bps / 1e4
        return q["mid"] + side * (q["half"] + slip)

    def on_enter(self, ts, side: int, size_usd: float, stop_bps: float,
                 tp_bps: float, mode: str, entry_px: float, tp_mode: str):
        fee = self.ec.maker_fee_bps if mode == "maker" \
            else self.ec.taker_fee_bps
        self.pos = {"side": side, "px": float(entry_px), "size_usd": size_usd,
                    "entry_ts": str(ts),
                    "entry_ts_dt": pd.Timestamp(str(ts)),
                    "stop_px": entry_px * (1 - side * stop_bps / 1e4),
                    "tp_px": entry_px * (1 + side * tp_bps / 1e4),
                    "mode": mode, "fee_in": fee, "tp_mode": tp_mode}
        self.log({"ts": str(ts), "ev": "paper_enter", "side": side,
                  "px": entry_px, "size_usd": size_usd, "mode": mode,
                  "tp_mode": tp_mode, "stop": self.pos["stop_px"],
                  "tp": self.pos["tp_px"]})
        return entry_px

    def on_exit(self, ts, px: float, reason: str, exit_fee_bps: float,
                engine_pnl_usd=None, exit_mode: str | None = None):
        p = self.pos
        if p is None:
            return None
        gross = p["side"] * (px / p["px"] - 1.0) * 1e4
        net = gross - p["fee_in"] - exit_fee_bps
        pnl = p["size_usd"] * net / 1e4
        hold_s = None
        try:
            hold_s = max(0.0, (pd.Timestamp(str(ts)) - p["entry_ts_dt"])
                         .total_seconds())
        except Exception:  # noqa: BLE001
            pass
        self.equity += pnl
        self.fees_paid += (p["fee_in"] + exit_fee_bps) * p["size_usd"] / 1e4
        # v1.9.1 (AUTOPSY_v191 F-D): the runner's quote-frequency MFE rides
        # the durable row — the engine's bar-close conservative mark lags
        # the intrabar run (live: a +36 bps TP recorded mfe 4.9).
        _runner_mfe = p.get("runner_mfe_bps")
        rec = {"exit_ts": str(ts), "side": p["side"], "entry_price": p["px"],
               "exit_price": px, "size_usd": p["size_usd"],
               "gross_bps": gross, "net_bps": net, "pnl_usd": pnl,
               "reason": reason, "entry_ts": p["entry_ts"],
               "entry_mode": p["mode"], "hold_s": round(hold_s, 3)
                             if hold_s is not None else None,
               # v1.6.0: explicit exit_mode override (maker-first signal
               # exits fill as maker on a reason that is not a take_profit)
               "exit_mode": (exit_mode or
                             ("maker" if "take_profit" in reason
                              else "taker")),
               "engine_pnl_usd": engine_pnl_usd,
               "runner_mfe_bps": (round(float(_runner_mfe), 3)
                                  if _runner_mfe is not None
                                  and math.isfinite(float(_runner_mfe))
                                  else None)}
        # v1.9.4 (SUBAGENT-REVIEW H-2): the admission-time honesty snapshot
        # rides the EXIT record.  The runner used to read it from
        # book.pos AFTER on_exit had already set self.pos = None — so the
        # 9 v1.9.3 forensic columns (ic_state_entry / ti5_z_entry / ...)
        # were dead code and every durable row shipped them empty.  Pop it
        # off the position BEFORE the clear; persist_trade moves it into
        # the CSV row.
        _fs_snap = p.pop("fs_admission", None)
        if isinstance(_fs_snap, dict):
            rec["fs_admission"] = _fs_snap
        self.trades.append(rec)
        self.n_trades += 1
        self.pos = None
        self.log({"ts": str(ts), "ev": "paper_exit", "reason": reason,
                  "px": px, "net_bps": net, "pnl_usd": pnl,
                  "hold_s": rec["hold_s"], "equity": self.equity})
        return rec

    def check_bracket(self, now_ms: int):
        """Host-authority bracket fills on the freshest quote.

        STOP PRIORITY (conservative): if one quote interval straddles both
        levels the stop fills first.  The maker-TP fills only on a STRICT
        trade-through (bid > tp_px for a long / ask < tp_px for a short).
        Returns (reason, fill_px, exit_fee_bps) or None.
        """
        p, q = self.pos, self.last_quote
        if p is None or q is None:
            return None
        side = p["side"]
        # --- stop: always live, taker + stop slippage -------------------
        if side > 0 and q["bid"] <= p["stop_px"]:
            return ("stop_loss",
                    p["stop_px"] * (1 - self.ec.stop_slippage_bps / 1e4),
                    self.ec.taker_fee_bps)
        if side < 0 and q["ask"] >= p["stop_px"]:
            return ("stop_loss",
                    p["stop_px"] * (1 + self.ec.stop_slippage_bps / 1e4),
                    self.ec.taker_fee_bps)
        # --- maker TP: strict trade-through, maker fee, zero slippage ---
        if p.get("tp_mode", "maker") == "maker":
            if side > 0 and q["bid"] > p["tp_px"]:
                return ("take_profit_maker", p["tp_px"],
                        self.ec.maker_fee_bps)
            if side < 0 and q["ask"] < p["tp_px"]:
                return ("take_profit_maker", p["tp_px"],
                        self.ec.maker_fee_bps)
        else:                                   # taker-TP mode (legacy)
            if side > 0 and q["bid"] >= p["tp_px"]:
                return ("take_profit", p["tp_px"], self.ec.taker_fee_bps)
            if side < 0 and q["ask"] <= p["tp_px"]:
                return ("take_profit", p["tp_px"], self.ec.taker_fee_bps)
        return None

    def mtm(self) -> float:
        eq = self.equity
        if self.pos and self.last_quote:
            q = self.last_quote
            # conservative: assume the taker exit fee on the open leg
            exit_fee = self.ec.taker_fee_bps
            mark = q["mid"] - self.pos["side"] * (
                q["half"] + q["mid"] * self.ec.slippage_bps / 1e4)
            unreal = self.pos["side"] * (mark / self.pos["px"] - 1.0) * 1e4 \
                - exit_fee
            eq += self.pos["size_usd"] * unreal / 1e4
        return eq


# --------------------------------------------------- weakness analytics
class Weakness:
    """Live weakness analytics (the user's core ask: ضعف‌ها باید دیده شوند).

    Aggregates the durable trades CSV incrementally and rewrites the
    weakness JSON on every close: per-exit-reason P&L attribution, cost
    drag (gross vs fees), hold-time buckets, worst losing streak.

    v1.5.0 BUG FIX (found live during the autopsy): this class used ONE
    path for BOTH the CSV it reads and the JSON it writes — and was
    constructed with the JSON path, so ``_load`` parsed the weakness JSON
    as a CSV (garbage) and the analytics silently reset to the current
    session on every restart (observed: trades_total=4 in the JSON while
    the durable CSV held 15).  Now: rows load from the durable TRADES CSV;
    the snapshot writes to the weakness REPORT path.
    """

    BUCKETS = (("<10s", 0.0, 10.0), ("10-30s", 10.0, 30.0),
               ("30-60s", 30.0, 60.0), (">60s", 60.0, math.inf))

    def __init__(self, trades_path: str, report_path: str | None = None,
                 taker_fee_bps: float = 5.5, maker_fee_bps: float = 2.0):
        self.trades_path = trades_path
        self.path = report_path or trades_path   # write target (report JSON)
        # v1.9.4 (SUBAGENT-REVIEW L-1): venue-true fees instead of the
        # hardcoded 5.5/2.0 (a --venue binance runner booked taker 5.0
        # while true_costs still charged 5.5).
        self._taker_fee = float(taker_fee_bps)
        self._maker_fee = float(maker_fee_bps)
        self.rows: list[dict] = []
        self._load()

    def _load(self):
        if os.path.exists(self.trades_path):
            try:
                with open(self.trades_path, newline="") as f:
                    for r in csv.DictReader(f):
                        self.rows.append(r)
            except Exception:  # noqa: BLE001
                self.rows = []

    def add(self, rec: dict):
        self.rows.append({k: ("" if v is None else v) for k, v in rec.items()})

    def _num(self, r: dict, k: str) -> float:
        try:
            return float(r.get(k) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def _hold(self, r: dict) -> float:
        try:
            h = float(r.get("hold_s") or 0.0)
        except (TypeError, ValueError):
            h = 0.0
        if h > 0:
            return h
        try:  # derive from timestamps (legacy rows without hold_s)
            return max(0.0, (pd.Timestamp(r["exit_ts"])
                             - pd.Timestamp(r["entry_ts"])).total_seconds())
        except Exception:  # noqa: BLE001
            return 0.0

    def true_costs(self, r: dict) -> tuple[float, float] | None:
        """v1.5.0 (autopsy F-A): TRUE (gross_bps, net_bps) recomputed from
        the RAW entry/exit prices + per-leg fees — immune to the mixed
        accounting conventions of older CSV rows (pre-02:38 rows overstated
        maker-TP gross by exactly 3.5 bps: 17.9 reported vs 14.4 true)."""
        try:
            e = float(r.get("entry_price") or 0.0)
            x = float(r.get("exit_price") or 0.0)
            side = float(r.get("side") or 0.0)
            if not (e > 0 and x > 0 and side in (-1.0, 1.0)):
                return None
            gross = side * (x / e - 1.0) * 1e4
            fee_in = self._maker_fee \
                if str(r.get("entry_mode")) == "maker" else self._taker_fee
            # v1.9.4 (SUBAGENT-REVIEW L-1): the exit leg reads the ROW's
            # exit_mode first (a maker-window signal exit on a non-TP
            # reason books the MAKER fee — the old reason heuristic charged
            # taker and understated true_net by 3.5 bps on every such row);
            # the reason heuristic stays only for legacy rows without one.
            em = str(r.get("exit_mode") or "")
            reason = str(r.get("reason") or "")
            if em == "maker":
                fee_out = self._maker_fee
            elif em == "taker":
                fee_out = self._taker_fee
            else:
                fee_out = self._maker_fee \
                    if "take_profit" in reason else self._taker_fee
            return gross, gross - fee_in - fee_out
        except (TypeError, ValueError):
            return None

    def snapshot(self, fees_total: float) -> dict:
        n = len(self.rows)
        pnls = [self._num(r, "pnl_usd") for r in self.rows]
        gross = [self._num(r, "gross_bps") for r in self.rows]
        net_usd = sum(pnls)
        wins = sum(1 for p in pnls if p > 0)
        streak = worst = 0
        for p in pnls:
            streak = streak + 1 if p <= 0 else 0
            worst = max(worst, streak)
        by_reason: dict = {}
        for r in self.rows:
            reason = str(r.get("reason") or "?")
            d = by_reason.setdefault(
                reason, {"n": 0, "net_usd": 0.0, "gross_bps": [], "holds": []})
            d["n"] += 1
            d["net_usd"] += self._num(r, "pnl_usd")
            d["gross_bps"].append(self._num(r, "gross_bps"))
            d["holds"].append(self._hold(r))
        for reason, d in by_reason.items():
            g = sorted(d.pop("gross_bps"))
            h = sorted(d.pop("holds"))
            d["gross_bps_avg"] = round(sum(g) / len(g), 3) if g else 0.0
            d["med_hold_s"] = round(h[len(h) // 2], 2) if h else None
            d["net_usd"] = round(d["net_usd"], 4)
        # v1.5.0 (autopsy F-A): TRUE-cost attribution from raw prices
        for reason, d in by_reason.items():
            tg = [self.true_costs(r) for r in self.rows
                  if str(r.get("reason") or "?") == reason]
            tg = [p for p in tg if p is not None]
            d["true_gross_bps_avg"] = round(
                sum(p[0] for p in tg) / len(tg), 3) if tg else None
            d["true_net_bps_avg"] = round(
                sum(p[1] for p in tg) / len(tg), 3) if tg else None
        # v1.5.0: true net (recomputed) in USD over all rows
        tn = 0.0
        for r in self.rows:
            p = self.true_costs(r)
            if p is not None:
                tn += float(r.get("size_usd") or 0.0) * p[1] / 1e4
        buckets: dict = {}
        for name, lo, hi in self.BUCKETS:
            sel = [self._num(r, "pnl_usd") for r in self.rows
                   if lo <= self._hold(r) < hi]
            buckets[name] = {"n": len(sel),
                             "net_usd": round(sum(sel), 4)}
        return {
            "trades_total": n,
            "win_rate": round(wins / n, 4) if n else None,
            "net_usd": round(net_usd, 4),
            "true_net_usd": round(tn, 4),
            "gross_usd": round(sum(self._num(r, "pnl_usd")
                                    + (self._num(r, "net_bps")
                                       - self._num(r, "gross_bps"))
                                    * self._num(r, "size_usd") / 1e4
                                    for r in self.rows), 4),
            "fees_usd": round(fees_total, 4),
            "cost_drag_bps": round(
                (sum(self._num(r, "gross_bps") - self._num(r, "net_bps")
                     for r in self.rows) / n), 3) if n else None,
            "worst_streak": worst,
            "by_reason": dict(sorted(by_reason.items(),
                                     key=lambda kv: kv[1]["net_usd"])),
            "hold_buckets": buckets,
        }

    def write(self, fees_total: float):
        # v1.5.0: the report always lands on the REPORT path — never on the
        # durable trades CSV (the old single-path class conflated them).
        target = self.path if self.path != self.trades_path \
            else self.trades_path + ".weakness.json"
        # v1.8.1 (DUP-2): PID-unique tmp — never collide with a concurrent
        # writer on the same target path.
        tmp = f"{target}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(self.snapshot(fees_total), f, default=str)
            f.flush()
            os.fsync(f.fileno())   # v2.0.0 (AUDIT-4b F3): crash-consistent
        os.replace(tmp, target)


def gate_stats(decisions, n=400):
    out: dict = {}
    for d in decisions[-n:]:
        if str(d.get("action")) == "reject":
            r = str(d.get("reason", "?"))
            out[r] = out.get(r, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


# ------------------------------------------------- bracket feedback (v1.5.0)
class BracketFeedback:
    """Live stop-statistics feedback controller (autopsy R-3).

    The measured live weakness: p_stop = 0.53 with the adaptive bracket
    floored at stop_min_bps = 8.0 — the stop sat INSIDE the venue's
    microstructure noise band, so stops fired on noise, not thesis
    failure.  This controller closes the loop: the trailing stop rate on
    the last WINDOW closed trades feeds back into the bracket geometry
    via eng.set_stop_floor_mult() (pipeline widens the stop FLOOR; the
    TP = rr_target x stop grows with it, so the two-barrier race
    geometry stays sound).

    v1.6.0 (autopsy A-2 — the v1.5.0 controller was too slow to matter):
    min_n 10 -> 6 and hi 0.55 -> 0.48 so it reacts INSIDE one losing
    streak, up x1.15 -> x1.25 so one reaction is meaningful.  Live
    evidence: the v1.5.0 session produced 4 stops in 8 trades = 50% —
    below the old 55% trigger — so ZERO adjustment fired while every
    stop cost -16 net bps.

      stop_rate > HI (0.48)  -> floor x UP (1.25), capped at CAP (2.5)
                                 [protect first: widen fast]
      stop_rate < LO (0.40)  -> floor x DOWN (0.95), floored at 1.0
                                 [relax slowly — never below the
                                  validated default floor]
    Requires MIN_N closes in the window before it opines.  Every
    adjustment is audited to the jsonl + the state JSON.
    """

    def __init__(self, window: int = 20, min_n: int = 6,
                 hi: float = 0.48, lo: float = 0.40,
                 up: float = 1.25, down: float = 0.95, cap: float = 2.5,
                 tp_starve: float = 0.15, tp_narrow: float = 0.90):
        self.window, self.min_n = int(window), int(min_n)
        self.hi, self.lo, self.up, self.down, self.cap = hi, lo, up, down, cap
        self.tp_starve, self.tp_narrow = float(tp_starve), float(tp_narrow)
        self.mult = 1.0
        self.p_stop_trailing: float | None = None
        self.tp_rate_trailing: float | None = None
        self.n_window = 0

    def on_close(self, rows: list[dict]) -> tuple[float, float | None, int]:
        """Recompute from the durable trade rows; returns
        (mult, p_stop_trailing, n_window).

        v1.9.1 (AUTOPSY_v191 F-E): TP-RATE STARVATION COUNTERWEIGHT.  Live
        evidence: the stop-rate loop pinned the floor mult at the 2.5 cap
        (stop 30 / TP 45 bps) while the realized TP-first rate collapsed
        to 0.20-0.24 — every widen pushed the TP further out of the
        tape's reach, so trades resolved as soft losses instead of wins
        and the stop rate STAYED high (oscillation: widen -> TP
        unreachable -> soft losses -> widen).  When the trailing TP
        rate starves below tp_starve (0.15) the mult now narrows by
        tp_narrow (0.90) per close-event — bringing the bracket back
        inside the tape's reach — never below 1.0."""
        recent = rows[-self.window:]
        n = len(recent)
        self.n_window = n
        if n < self.min_n:
            self.p_stop_trailing = None
            return self.mult, None, n
        stops = sum(1 for r in recent
                    if str(r.get("reason") or "") == "stop_loss")
        tps = sum(1 for r in recent
                  if "take_profit" in str(r.get("reason") or ""))
        p = stops / n
        tp_rate = tps / n
        self.p_stop_trailing = round(p, 4)
        self.tp_rate_trailing = round(tp_rate, 4)
        if tp_rate < self.tp_starve and self.mult > 1.0:
            # F-E: the bracket is strangling its own TP — narrow first
            self.mult = max(1.0, round(self.mult * self.tp_narrow, 6))
        elif p > self.hi and self.mult < self.cap:
            self.mult = min(self.cap, round(self.mult * self.up, 6))
        elif p < self.lo and self.mult > 1.0:
            self.mult = max(1.0, round(self.mult * self.down, 6))
        return self.mult, self.p_stop_trailing, n

    def snapshot(self) -> dict:
        return {"stop_floor_mult": round(self.mult, 4),
                "p_stop_trailing": self.p_stop_trailing,
                "tp_rate_trailing": getattr(self, "tp_rate_trailing", None),
                "n_window": self.n_window,
                "window": self.window,
                "min_n": self.min_n}


# v1.6.0 (AUTOPSY_v160 A-7): the forensic columns — the engine's own
# record of the just-closed trade (max favorable excursion, the calibrated
# expected move it was admitted on, the bracket it carried, the race odds)
# merged into the durable row so the next autopsy reads the CSV alone.
# v1.8.0 (AUTOPSY_v180): + the tape-alignment forensics (drift / smoothed
# flow / entry cadence at admission) so the next autopsy measures the new
# gates from the CSV alone.
TRADE_FIELDS = ["exit_ts", "side", "entry_price", "exit_price", "size_usd",
                "gross_bps", "net_bps", "pnl_usd", "reason", "entry_ts",
                "entry_mode", "hold_s", "exit_mode", "engine_pnl_usd",
                "mfe_bps", "e_move_entry", "stop_bps", "tp_bps",
                "p_win_entry", "p_stop_entry",
                "drift_bps_entry", "flow_imb_entry", "entry_gap_s",
                # v1.9.3 (FS-MERGE): admission-time honesty forensics — the
                # composite's measured IC state + the ported taker-flow /
                # hawkes z's the host gates read, so the next autopsy
                # measures the new gates from the CSV alone.
                "ic_state_entry", "ic_r_entry", "ic_n_entry",
                "ti5_z_entry", "run_z_entry", "maxq_z_entry",
                "hawkes_signed_entry", "burst_z_entry", "l2_imb_z_entry"]

# v1.6.0 (AUTOPSY_v160 A-4): how long a maker-first signal exit rests at the
# touch before the taker fallback.  The engine's own cooldown (12 s) is far
# longer, so no engine re-entry decision can arrive inside this window.
MAKER_EXIT_WINDOW_S = 3.0
# reasons that NEVER wait for a maker fill — protection and forced kills.
TAKER_NOW_REASONS = ("stop", "stale", "session_end", "halt", "kill")


# v1.8.0 (AUTOPSY_v180 E-4): the escalating stand-down ladder — the
# counterfactual 3-strike/5-min breaker alone turned the -$438.83 session
# into about -$119; the ladder below keeps 1-2 stop re-entries cheap (the
# diagnostic must still exercise the lifecycle) but parks the ENGINE's
# entry path (not just the paper book — the old runner-only cooldowns let
# the engine keep entering internally as virtual trades) on real streaks:
#   1 stop -> 60 s | 2 -> 120 s | 3 -> 300 s | 4 -> 600 s | 5+ -> 900 s
STANDDOWN_STAGES_S = (60.0, 120.0, 300.0, 600.0, 900.0)

# v1.9.0 (AUTOPSY_v190 L-4): the SCRATCH LADDER — the stop ladder only
# feeds on REAL stop-outs (gross < 0); live evidence showed a regime-miss
# bleeding as a chain of small non-stop losses instead (4 utility_gone
# scratches in 4.5 minutes, -$16.4, every MFE 0-3 bps — the tape did not
# fit the model and the runner kept re-entering at full size).  Any-net-
# loss closes now feed a lighter ladder: 3 -> 60 s | 4 -> 120 s | 5+ ->
# 300 s stand-down + size x0.85 per scratch (floor 0.4x) + a 1.5x min_edge
# entry requirement; a winning close resets it entirely.
SCRATCH_STANDDOWN_S = (60.0, 120.0, 300.0)

# v1.9.0 (AUTOPSY_v190 L-3): BOOT TAPE WARM-UP — the tape gates (drift
# over drift_window_s = 90 s, flow confluence) return NaN — i.e. PASS —
# while their windows fill after a boot; live evidence: 5 entries in the
# 6 minutes after a restart, ALL losers (MFE 0-3 bps, dead on arrival,
# -$16.4).  No entries until the tape has actually been measured for a
# full drift window.
BOOT_WARMUP_S = 120.0


def rotate_trades_csv_if_header_changed(trades_path: str, log) -> None:
    """v1.6.0 (AUTOPSY_v160 A-7): the durable trades CSV is APPEND-only —
    appending rows with MORE columns than the existing header would corrupt
    it.  On startup, if the header does not match TRADE_FIELDS, rotate the
    file aside (old era preserved for autopsy; analytics restart clean on
    the new geometry era)."""
    if not os.path.exists(trades_path):
        return
    try:
        with open(trades_path, newline="") as f:
            header = next(csv.reader(f), [])
    except Exception:                                    # noqa: BLE001
        return
    if header == TRADE_FIELDS:
        return
    stem, ext = os.path.splitext(trades_path)
    rot, k = f"{stem}.v150{ext}", 1
    while os.path.exists(rot):
        k += 1
        rot = f"{stem}.v150_{k}{ext}"
    # v2.0.0 (AUDIT-4b F11): the swap is protected — a STATE-dir wipe between
    # the exists-check and the replace used to crash the boot loop.
    try:
        os.replace(trades_path, rot)
    except OSError:
        return
    log({"ev": "trades_csv_rotated", "moved_to": rot,
         "old_header_n": len(header), "new_header_n": len(TRADE_FIELDS)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--profile", default="honest", choices=list(PROFILES))
    ap.add_argument("--equity", type=float, default=10_000.0)
    ap.add_argument("--venue", default="bybit", choices=["bybit", "binance"])
    ap.add_argument("--max-hours", type=float, default=0.0)
    ap.add_argument("--reset-halt", action="store_true",
                    help="clear a persisted risk halt AFTER importing engine "
                         "state (keeps the calibrator ring; manual_reset)")
    args = ap.parse_args()

    prof = PROFILES[args.profile]
    # v1.9.9: resolve the host gates (defaults + profile override).
    gates = {**HOST_GATES_DEFAULTS, **(prof.get("gates") or {})}
    symbol_over = HONEST_SYMBOLS.get(args.symbol, {}) \
        if args.profile == "honest" else {}
    ec = EdgeConfig(**{**prof["edge"], **VENUE_FEES[args.venue],
                       **symbol_over})

    base = f"{args.profile}_{args.symbol}"
    state_path = os.path.join(STATE, f"{base}.json")
    trades_path = os.path.join(STATE, f"{base}_trades.csv")
    weakness_path = os.path.join(STATE, f"{base}_weakness.json")
    log_path = os.path.join(STATE, f"{base}_log.jsonl")

    # v1.8.1 (DUP-1): SINGLE-INSTANCE LOCK.  Two concurrent spawners (cron
    # keep-alive + dashboard ensure) both saw a stale state mtime and each
    # started a full engine set -> 8 processes fighting over the same state/
    # log/CSV files (FileNotFoundError on os.replace, interleaved logs,
    # phantom re-opens of closed trades).  An exclusive non-blocking flock
    # on state/{base}.lock makes duplicates structurally impossible: the
    # second instance exits BEFORE touching any shared file.
    lock_path = os.path.join(STATE, f"{base}.lock")
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(lock_fd)
        sys.stderr.write(
            f"[dup-guard] another {base} engine holds {lock_path}; "
            f"exiting without touching shared state.\n")
        sys.exit(0)
    os.ftruncate(lock_fd, 0)
    os.write(lock_fd, f"{os.getpid()}\n".encode())
    os.fsync(lock_fd)
    # v2.0.0 (AUDIT-4b F2): if anything deleted/recreated the lock file, our
    # flock is on a dead inode — a second spawn would acquire the fresh one
    # and TWO engines would run concurrently (the historical os.replace
    # error era). Verify the inode we hold is still the live one.
    try:
        if os.fstat(lock_fd).st_ino != os.stat(lock_path).st_ino:
            sys.stderr.write(
                f"[dup-guard] {lock_path} was replaced under us; "
                f"exiting without touching shared state.\n")
            os.close(lock_fd)
            sys.exit(0)
    except OSError:
        pass

    # v1.9.3 (FS-MERGE): the audit stream is a CAPPED JSONL writer (fs v20)
    # — in-place truncate at LOG_CAP_BYTES with a session marker re-emitted
    # after every truncation; the in-memory events list is bounded too.
    # (The old append-only log grew unbounded across restarts — the exact
    # fs live failure mode, 73MB in 2.7h.)
    _session_marker = {"ts": pd.Timestamp.utcnow().isoformat(),
                       "ev": "session_marker", "profile": args.profile,
                       "symbol": args.symbol, "venue": args.venue,
                       "version": "1.9.9", "equity": args.equity,
                       "capped_log": True}
    logw = CappedJsonlWriter(
        log_path, LOG_CAP_BYTES,
        header_fn=lambda: dict(_session_marker, ts=pd.Timestamp.utcnow(
            ).isoformat(), ev="session_marker_after_cap"))
    events: list[dict] = []

    def log(ev: dict):
        events.append(ev)
        if len(events) > EVENTS_CAP:
            del events[:len(events) - EVENTS_CAP]
        try:
            logw.write(ev)
        except Exception:                                   # noqa: BLE001
            pass                                        # events list keeps it

    # v1.9.3 (FS-MERGE): the markout COUNTERFACTUAL JOURNAL (fs mrc.py) —
    # every host-vetoed engine entry is journaled (side, price, why) and
    # marked out at +30 s / +150 s against the live mid.  This is the
    # evidence engine for "was the veto right?" — the next autopsy
    # measures the host gates instead of guessing at them.
    markout_path = os.path.join(STATE, f"{base}_markout.jsonl")
    markout_w = CappedJsonlWriter(
        markout_path, MARKOUT_CAP_BYTES,
        header_fn=lambda: {"ev": "markout_journal_marker",
                           "capped": True,
                           "horizons_s": [MARKOUT_H1_S, MARKOUT_H2_S]})
    markout_pending: list[dict] = []

    def journal_vetoed_entry(why: str, dec) -> None:
        try:
            if last_quote is None:
                return
            markout_pending.append({
                "t0": time.time(), "side": int(dec.side),
                "px": float(last_quote["mid"]), "reason": str(why),
                "stage": 0, "m30_bps": None})
            if len(markout_pending) > 200:
                dropped = len(markout_pending) - 200
                # v2.0.0 (AUDIT-4b F5c): evict the NEWEST — the oldest are
                # closest to resolution and carry the evidence.
                del markout_pending[-dropped:]
                log({"ev": "markout_pending_overflow", "dropped": dropped})
        except Exception:                                   # noqa: BLE001
            pass

    def service_markouts() -> None:
        """Resolve pending markouts at +30 s / +150 s against the live mid."""
        if last_quote is None or not markout_pending:
            return
        # v2.0.0 (AUDIT-4b F5b): never mark against a stale mid — during a feed
        # outage the frozen quote would fabricate garbage evidence rows.
        try:
            _lq_age = (pd.Timestamp.utcnow()
                       - pd.Timestamp(str(last_quote.get("ts"))
                                      )).total_seconds()
        except Exception:                                    # noqa: BLE001
            _lq_age = 0.0
        if _lq_age > 5.0:
            return
        try:
            now_t = time.time()
            mid = float(last_quote["mid"])
            still: list[dict] = []
            for m in markout_pending:
                age = now_t - m["t0"]
                if m["stage"] == 0 and age >= MARKOUT_H1_S:
                    m["m30_bps"] = m["side"] * (mid / m["px"] - 1.0) * 1e4
                    m["m30_age_s"] = round(age, 2)   # capture age (L-2)
                    m["stage"] = 1
                    # v2.0.0 (AUDIT-4b F5a): persist the stage-1 row NOW — a
                    # reap between +30 s and +150 s used to destroy the row
                    # (and its already-captured m30) entirely; the journals
                    # stayed empty. Consumers dedupe by t0, keeping stage 2.
                    markout_w.write({
                        "ts": str(pd.Timestamp.utcnow()),
                        "ev": "veto_markout", "side": m["side"],
                        "px": m["px"], "veto_reason": m["reason"],
                        "stage": 1,
                        "m30_bps": round(m["m30_bps"], 3),
                        "m30_age_s": m["m30_age_s"],
                        "m150_bps": None})
                if age >= MARKOUT_H2_S:
                    m["m150_bps"] = m["side"] * (mid / m["px"] - 1.0) * 1e4
                    markout_w.write({
                        "ts": str(pd.Timestamp.utcnow()),
                        "ev": "veto_markout", "side": m["side"],
                        "px": m["px"], "veto_reason": m["reason"],
                        "m30_bps": (None if m["m30_bps"] is None
                                     else round(m["m30_bps"], 3)),
                        "m30_age_s": m.get("m30_age_s"),
                        "m150_bps": round(m["m150_bps"], 3)})
                    continue
                still.append(m)
            markout_pending[:] = still
        except Exception:                                   # noqa: BLE001
            pass

    # v1.9.3 (FS-MERGE): the L2 SHADOW POLL — a 1 Hz deeper-orderbook read
    # (limit=25) feeding a 25-level imbalance z + wall distance.
    # OBSERVABILITY ONLY (fs audit discipline: the 0.70-weight gap term has
    # never been exercised on live data — giving it score authority now
    # would be an untested behavior change; shadow first, measure, decide).
    l2_imb_ring: list[float] = []
    l2_shadow = {"ok": False, "imb": None, "imb_z": None,
                 "wall_gap_bps": None, "spread_bps": None}
    last_l2 = 0.0
    last_l2_log = 0.0

    def fetch_l2_bybit(symbol: str, levels: int = 25):
        r = get(f"{BYBIT}/v5/market/orderbook?category=linear"
                f"&symbol={symbol}&limit={levels}")
        res = r.get("result") or {}
        bids = res.get("b") or []
        asks = res.get("a") or []
        if not bids or not asks:
            return None
        b_px, b_qty = float(bids[0][0]), float(bids[0][1])
        a_px, a_qty = float(asks[0][0]), float(asks[0][1])
        if not (0 < b_px < a_px):
            return None
        mid = (b_px + a_px) / 2.0
        bid_usd = sum(float(x[0]) * float(x[1]) for x in bids[:levels])
        ask_usd = sum(float(x[0]) * float(x[1]) for x in asks[:levels])
        tot = bid_usd + ask_usd
        imb = (bid_usd - ask_usd) / tot if tot > 1e-9 else 0.0
        # the largest single level (wall) distance from mid, bps
        wall_gap = None
        wb = max(bids[:levels], key=lambda x: float(x[1]) * float(x[0])) \
            if len(bids) > 1 else None
        wa = max(asks[:levels], key=lambda x: float(x[1]) * float(x[0])) \
            if len(asks) > 1 else None
        if wb and wa:
            wall_gap = min((mid - float(wb[0])) / mid * 1e4,
                           (float(wa[0]) - mid) / mid * 1e4)
        return {"mid": mid, "imb": imb, "wall_gap_bps": wall_gap,
                "spread_bps": (a_px - b_px) / mid * 1e4}

    def service_l2_shadow() -> None:
        """1 Hz: refresh the L2 shadow metrics + ring z-score."""
        nonlocal last_l2
        try:
            r = fetch_l2_bybit(args.symbol)
            if r is None:
                l2_shadow["ok"] = False
                return
            l2_imb_ring.append(r["imb"])
            if len(l2_imb_ring) > 300:
                del l2_imb_ring[:len(l2_imb_ring) - 300]
            n = len(l2_imb_ring)
            if n >= 30:
                mu = sum(l2_imb_ring) / n
                var = sum((x - mu) ** 2 for x in l2_imb_ring) / n
                sd = math.sqrt(max(var, 1e-12))
                z = (r["imb"] - mu) / sd if sd > 1e-9 else 0.0
            else:
                z = None
            l2_shadow.update({"ok": True, "imb": round(r["imb"], 4),
                              "imb_z": (round(z, 3) if z is not None
                                         else None),
                              "wall_gap_bps": (round(r["wall_gap_bps"], 2)
                                                if r["wall_gap_bps"]
                                                is not None else None),
                              "spread_bps": round(r["spread_bps"], 2)})
            last_l2 = time.time()
        except Exception:                                   # noqa: BLE001
            l2_shadow["ok"] = False

    # v1.6.0 (AUTOPSY_v160 A-7): rotate the durable trades CSV aside when
    # the header changed (new forensic columns) — old-era rows stay intact,
    # the analytics restart clean on the new geometry era.
    rotate_trades_csv_if_header_changed(trades_path, log)

    # ---- resume across restarts (F-06/F-07 + v1.5.0 R-2): paper equity,
    # engine state, the OPEN PAPER POSITION, runner loss-state, feedback mult
    equity = args.equity
    engine_state = None
    saved_pos = None
    saved_runner = None
    _fees_saved = 0.0
    if os.path.exists(state_path):
        try:
            prev = json.load(open(state_path))
            booked = float((prev.get("paper") or {}).get("booked_equity") or 0)
            if booked > 100.0:
                equity = booked
            _fees_saved = float((prev.get("paper") or {}).get("fees_paid") or 0)
            engine_state = prev.get("engine_export") or None
            saved_pos = (prev.get("paper") or {}).get("position") or None
            saved_runner = prev.get("runner") or None
            log({"ts": pd.Timestamp.utcnow().isoformat(), "ev": "resume",
                 "paper_equity": equity,
                 "engine_state": "yes" if engine_state else "no",
                 "open_position": "yes" if saved_pos else "no"})
        except Exception:  # noqa: BLE001
            pass

    rc = RiskConfig(equity_usd=equity, **prof["risk"])
    eng = LiveSignalEngine(ec, rc, tick=0.1, history_seconds=1800.0)
    if engine_state:
        # v1.5.0: ALWAYS import (the calibrator ring, depth EWMA, loss
        # counters and the bracket-feedback mult all survive restarts);
        # --reset-halt clears a persisted halt AFTER the import.
        try:
            eng.import_state(engine_state)
            log({"ev": "engine_state_imported",
                 "halted": eng.strategy.risk.state.halted})
        except Exception:  # noqa: BLE001
            log({"ev": "engine_state_import_failed",
                 "err": traceback.format_exc(limit=2)})
        if args.reset_halt and eng.strategy.risk.state.halted:
            eng.strategy.risk.manual_reset()
            log({"ev": "halt_cleared_by_operator",
                 "prev_reason": engine_state.get("halt_reason")})
    book = PaperBook(args.symbol, equity, ec,
                     lambda e: log(e))
    # v1.5.0 (autopsy R-2): RE-ATTACH the open paper position — the honest
    # venue model: the resting stop/TP orders LIVE at the exchange, the bot
    # dying does not cancel them.  The old force-flat booked a fabricated
    # `session_end` taker exit the venue would never give.
    if saved_pos and float(saved_pos.get("size_usd") or 0) > 0 \
            and float(saved_pos.get("px") or 0) > 0:
        try:
            saved_pos["entry_ts_dt"] = pd.Timestamp(str(saved_pos["entry_ts"]))
            book.pos = saved_pos
            log({"ts": pd.Timestamp.utcnow().isoformat(),
                 "ev": "position_restored", "side": saved_pos.get("side"),
                 "px": saved_pos.get("px"), "size_usd": saved_pos.get("size_usd"),
                 "stop": saved_pos.get("stop_px"), "tp": saved_pos.get("tp_px"),
                 "held_age_s": round(max(0.0, (
                     pd.Timestamp.utcnow() - saved_pos["entry_ts_dt"])
                     .total_seconds()), 1)})
        except Exception:  # noqa: BLE001
            log({"ev": "position_restore_failed",
                 "err": traceback.format_exc(limit=2)})
    weakness = Weakness(trades_path, weakness_path,
                        taker_fee_bps=ec.taker_fee_bps,
                        maker_fee_bps=ec.maker_fee_bps)
    # v1.9.0 (AUTOPSY_v190 L-1b): RE-BASE the engine's risk ledger to the
    # VENUE-TRUE paper book.  Live evidence: the engine's internal sim had
    # booked trades the host never executed (host-vetoed entries living on
    # internally) and its ledger drifted to $8,777 against the paper book's
    # $9,453 — then that fiction leaked into sizing (risk_usd is equity-
    # scaled), the kill switch and the dashboard headline.  The paper book
    # (venue-true fees, only real executions) is the ONLY ledger; the
    # engine's counters/calibration ring survive, its equity does not.
    try:
        _rs = eng.strategy.risk.state
        _before = float(_rs.equity)
        _booked = float(book.equity)
        _rs.equity = _booked
        _rs.equity_mtm = _booked
        _rs.peak_equity = max(float(_rs.peak_equity or 0.0), _booked)
        # v2.0.0 (AUDIT-4b F4): preserve the imported day baseline unless the
        # UTC day rolled — resetting it on EVERY restart structurally disabled
        # the 2% daily-loss halt on a box whose watchdog reaps engines often.
        _day_saved = str((engine_state or {}).get("day_start_utc_date") or "")
        if _day_saved != str(pd.Timestamp.utcnow().date()):
            _rs.day_start_equity = _booked
        if not float(_rs.streak_start_equity or 0.0):
            _rs.streak_start_equity = _booked
        log({"ts": pd.Timestamp.utcnow().isoformat(),
             "ev": "engine_ledger_rebased", "engine_equity_before": round(_before, 2),
             "paper_booked": round(_booked, 2),
             "delta": round(_booked - _before, 2)})
    except Exception:                                            # noqa: BLE001
        log({"ev": "engine_ledger_rebase_failed",
             "err": traceback.format_exc(limit=2)})
    # v2.0.0 (AUDIT-4b F10): restore the paper book's fee ledger across
    # restarts (it used to reset to 0 while trades_total stayed era-wide)
    # and write the weakness snapshot ONCE at boot — a restart with 0
    # closes used to leave a stale previous-era file on disk for the
    # dashboard to read.
    try:
        if _fees_saved > 0:
            book.fees_paid = _fees_saved
    except Exception:                                            # noqa: BLE001
        pass
    try:
        weakness.write(book.fees_paid)
    except Exception:                                            # noqa: BLE001
        pass
    # v1.5.0 (autopsy R-3/R-4/R-6): bracket feedback + loss-state —
    # restored across restarts (the sandbox reaps us every few minutes).
    feedback = BracketFeedback()
    if saved_runner:
        try:
            feedback.mult = min(4.0, max(1.0, float(saved_runner.get(
                "stop_floor_mult", 1.0) or 1.0)))
        except (TypeError, ValueError):
            pass
    feedback.on_close(weakness.rows)      # seed from the durable history
    eng.set_stop_floor_mult(feedback.mult)
    # v1.7.0 (AUTOPSY_v170 F3): seed the EV oracle's ring from the DURABLE
    # trades CSV (whichever carries more realized evidence wins vs the
    # exported ring — the CSV holds every closed trade ever, the exported
    # ring only what survived the last process).  Without this a restart
    # forgets every realized model-vs-reality outcome and re-bleeds while
    # the ring re-warms (live: 5 TP vs 40 stops, model claimed p_win 0.55).
    # v1.8.0 (AUTOPSY_v180 B-3): ROTATION-AWARE — the v1.8.0 forensic
    # columns rotate the CSV aside at startup, so seed from ALL durable
    # eras ({base}_trades*.csv, newest first), not only the fresh file —
    # a header change must not forget the realized evidence either.
    try:
        import glob as _glob
        era_rows: list[dict] = []
        for p in sorted(_glob.glob(os.path.join(
                STATE, f"{base}_trades*.csv")), reverse=True):
            with open(p, newline="") as f:
                era_rows.extend(list(csv.DictReader(f)))
        # v1.9.4 (SUBAGENT-REVIEW L-5): parse the timestamps — the eras mix
        # ISO "T"-separated rows and legacy space-separated rows; a string
        # sort puts ' ' < 'T' and can misorder same-date rows across eras
        # (the trailing-streak rebase walks this list backwards).
        def _era_ts(r: dict) -> int:
            try:
                return pd.Timestamp(str(r.get("exit_ts") or
                                        "1970-01-01T00:00:00Z")).value
            except Exception:                                   # noqa: BLE001
                return 0
        era_rows.sort(key=_era_ts)
        # v1.9.0 (AUTOPSY_v190 L-5): DEDUP the era rows.  A past guardian
        # step cp -p RESTORED rotated eras back into trades.csv (identical
        # content, mtime preserved to the nanosecond); the next restart
        # rotated that restored copy aside again -> the SAME trade row
        # now lives in v150 AND v150_2 and every all-eras reader counted
        # it TWICE (DOGE's single loss walked as a 2-streak).  Era rows
        # are keyed by (exit_ts, side, entry_price, pnl, reason) — exact
        # duplicates collapse; exit_ts carries microseconds so two REAL
        # trades can never collide on the key.
        _seen_era: set = set()
        _deduped: list[dict] = []
        for r in era_rows:
            _k = (str(r.get("exit_ts") or ""), str(r.get("side") or ""),
                  str(r.get("entry_price") or ""),
                  str(r.get("pnl_usd") or ""), str(r.get("reason") or ""))
            if _k in _seen_era:
                continue
            _seen_era.add(_k)
            _deduped.append(r)
        if len(_deduped) != len(era_rows):
            log({"ts": pd.Timestamp.utcnow().isoformat(),
                 "ev": "era_rows_deduped", "rows_before": len(era_rows),
                 "rows_after": len(_deduped)})
        era_rows = _deduped
        n_orc = eng.seed_race_oracle(era_rows) if era_rows else 0
    except Exception:                                          # noqa: BLE001
        n_orc = 0
    log({"ts": pd.Timestamp.utcnow().isoformat(),
         "ev": "race_oracle_seeded", "n_records": n_orc,
         "oracle": eng.strategy.race_oracle_snapshot()})
    # v1.9.0 (AUTOPSY_v190 L-1c): re-base the engine's consecutive-loss
    # counter to the VENUE-TRUE durable book (ALL eras, sorted by exit_ts —
    # the current-era CSV alone misses the pre-rotation rows: DOGE's whole
    # history lives in the rotated file).  Same phantom pollution as the
    # ledger: SOL's engine counter said 4 while its true last close was a
    # +$12.88 WIN (its kill switch sat 1 phantom loss from halting a
    # profitable engine); exectest counted a protected BE-scratch as #5.
    # Truth rule = the L-1 rule applied to the durable book: walk backwards,
    # a win resets, a net loss counts, a protected scratch (stop reason,
    # gross >= 0) is neutral.
    _true_streak: int = 0
    try:
        def _trailing_loss_streak(rows: list[dict]) -> int:
            n = 0
            for r in reversed(rows):
                try:
                    pnl = float(r.get("pnl_usd") or 0.0)
                except (TypeError, ValueError):
                    pnl = 0.0
                reason = str(r.get("reason") or "")
                try:
                    gross = float(r.get("gross_bps") or 0.0)
                except (TypeError, ValueError):
                    gross = -1.0
                if pnl > 0:
                    break
                if pnl < 0 and not (reason == "stop_loss" and gross >= 0.0):
                    n += 1
            return n
        _true_streak = _trailing_loss_streak(era_rows)
        _rs2 = eng.strategy.risk.state
        _old_streak = int(_rs2.consecutive_losses)
        _rs2.consecutive_losses = int(_true_streak)
        _ks = int(getattr(eng.strategy.risk.cfg,
                          "kill_switch_consecutive_losses", 5))
        _cleared = False
        if _rs2.halted and "consecutive_loss" in str(_rs2.halt_reason or "") \
                and _true_streak < _ks:
            _rs2.halted = False
            _rs2.halt_reason = ""
            _cleared = True
        log({"ts": pd.Timestamp.utcnow().isoformat(),
             "ev": "engine_streak_rebased", "engine_before": _old_streak,
             "true_streak": _true_streak, "halt_cleared": _cleared})
    except Exception:                                            # noqa: BLE001
        log({"ev": "engine_streak_rebase_failed",
             "err": traceback.format_exc(limit=2)})
    loss_state = {"consec_stops": 0, "size_mult": 1.0, "cooldown_until": 0.0,
                  # v1.9.0 (AUTOPSY_v190 L-4): the SCRATCH LADDER — any-net-
                  # loss closes (not only stop-outs) count; 3+ in a row
                  # stands the runner down with an escalating cooldown and
                  # shrinks size until a win resets it.
                  "consec_any": 0, "any_size_mult": 1.0,
                  "any_cooldown_until": 0.0,
                  # v1.9.9 G-2: post-exit cooldown — armed by persist_trade
                  # on EVERY close; a boot starts clean (boot_warmup already
                  # pauses the first entries anyway).
                  "post_exit_until": 0.0}
    if saved_runner:
        loss_state["consec_stops"] = int(saved_runner.get("consec_stops", 0) or 0)
        loss_state["size_mult"] = min(1.0, max(0.25, float(
            saved_runner.get("size_mult", 1.0) or 1.0)))
        loss_state["consec_any"] = int(saved_runner.get("consec_any", 0) or 0)
        loss_state["any_size_mult"] = min(1.0, max(0.4, float(
            saved_runner.get("any_size_mult", 1.0) or 1.0)))
        # v1.9.9 G-2 (review #1): restore the post-exit cooldown too — a
        # reap inside the 60 s window must not forget it (only if still
        # in the future; a stale past timestamp starts clean).
        try:
            _pe_until = float(saved_runner.get("post_exit_until", 0.0) or 0.0)
            if _pe_until > time.time():
                loss_state["post_exit_until"] = _pe_until
        except (TypeError, ValueError):
            pass
    # v1.9.0 (AUTOPSY_v190 L-4b): seed the scratch ladder from the VENUE-
    # TRUE trailing streak — a restart mid-streak must not forget it (the
    # pre-upgrade utility_gone chain would otherwise be lost to the
    # counter while the engine's own kill switch still sees it).
    loss_state["consec_any"] = max(loss_state["consec_any"], _true_streak)
    # v1.6.0 (AUTOPSY_v160 A-4): a pending maker-first signal exit — restored
    # across restarts (the sandbox reaps us mid-window; the honest venue
    # model: a resting exit order survives the bot dying).  A restored
    # window gets a FRESH deadline (the original may be long past).
    maker_exit: dict | None = None
    if saved_pos is not None and saved_runner:
        saved_mk = (saved_runner.get("maker_exit") or None) \
            if isinstance(saved_runner, dict) else None
        if isinstance(saved_mk, dict) \
                and float(saved_mk.get("px") or 0) > 0 \
                and str(saved_mk.get("reason") or ""):
            maker_exit = {"reason": str(saved_mk["reason"]),
                          "px": float(saved_mk["px"]),
                          "deadline": time.time() + MAKER_EXIT_WINDOW_S,
                          "engine_pnl": saved_mk.get("engine_pnl"),
                          "restored": True}
            log({"ts": pd.Timestamp.utcnow().isoformat(),
                 "ev": "maker_exit_restored", **{k: maker_exit[k]
                     for k in ("reason", "px")}})

    log({"ts": pd.Timestamp.utcnow().isoformat(), "ev": "start",
         "profile": args.profile, "symbol": args.symbol, "venue": args.venue,
         "equity": args.equity, "version": "1.9.9",
         "gates": {k: (list(v) if isinstance(v, tuple) else v)
                   for k, v in gates.items()},
         "tp_mode": ec.exit_tp_mode, "confirm_bars": ec.entry_confirm_bars,
         "min_hold_s": ec.min_hold_s,
         "stop_floor_mult": feedback.mult,
         "consec_stops": loss_state["consec_stops"],
         "note": prof["note"]})

    seen_exec: set = set()
    keep_exec: list = []
    last_quote = None
    last_quote_ts = None
    # v1.9.4 (SUBAGENT-REVIEW M-1): one-shot stale logging — the old guard
    # reset last_quote_ts = time.time() WITHOUT a fresh quote, so a dead
    # feed flipped feed.ok true every ~30 s and the audit log filled with
    # identical noise; now feed.ok stays FALSE until a real quote lands.
    stale_logged = False
    last_write = 0.0
    last_tape = 0.0
    stop = {"flag": False}

    def _stop(*_):
        stop["flag"] = True
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    t_start = time.time()
    n_quotes = n_trades = n_polls = 0
    err_streak = 0
    quote_s = 0.45 if args.symbol == "BTCUSDT" else 0.55  # stagger symbols

    def write_state(dec=None):
        s = eng.state()
        st = {
            "profile": args.profile, "symbol": args.symbol,
            "venue": args.venue, "version": "1.9.9",
            "gates": {k: (list(v) if isinstance(v, tuple) else v)
                      for k, v in gates.items()},
            "start_equity": args.equity,
            "profile_note": prof["note"],
            "ts_utc": pd.Timestamp.utcnow().isoformat(),
            "uptime_s": round(time.time() - t_start, 1),
            "engine": {
                "equity": s.get("equity_mtm", s.get("equity")),
                "halted": s.get("halted"),
                "halt_reason": s.get("halt_reason"),
                "consecutive_losses": s.get("consecutive_losses"),
                "position": s.get("position"),
                "pending_entry": s.get("pending_entry"),
                "trades_closed": s.get("n_closed_trades"),
                "buffers": s.get("buffer"), "calibration": s.get("calibration"),
                "bracket_authority": s.get("bracket_authority"),
                "depth_ewma_usd": s.get("depth_ewma_usd"),
                "stop_floor_mult": s.get("stop_floor_mult"),
                # v1.7.0 (AUTOPSY_v170 F3/F1): the oracle + lockout latch
                "race_oracle": s.get("race_oracle"),
                "vol_lockout_until": s.get("vol_lockout_until"),
                # v1.8.0 (AUTOPSY_v180 E-4): the stand-down latch
                "standdown_until": s.get("standdown_until"),
                # v1.8.0 (E-1/E-3): the live tape-gate measures (drift bps
                # over the trailing window + smoothed flow confluence)
                "tape_drift_bps": s.get("tape_drift_bps"),
                "flow_confluence": s.get("flow_confluence"),
                # v1.9.3 (FS-MERGE): the honesty views — taker-flow z's,
                # the composite's IC verdict, the L2 shadow metrics
                "flow": s.get("flow"),
                "ic": s.get("ic"),
                "l2_shadow": dict(l2_shadow),
                "markout_pending": len(markout_pending),
            },
            "engine_export": eng.export_state(),
            "paper": {
                "equity": round(book.mtm(), 2),
                "booked_equity": round(book.equity, 2),
                "fees_paid": round(book.fees_paid, 4),
                "position": book.pos,
                "n_trades": book.n_trades,
                "n_quotes": n_quotes, "n_tape_trades": n_trades,
                "n_polls": n_polls,
                "last_quote": last_quote,
            },
            # v1.5.0 (autopsy R-3/R-4/R-6): the runner-side loss-state —
            # bracket feedback multiplier, stop-streak counter, anti-
            # martingale size mult, loss cooldown until (epoch s) — all
            # restored on resume.
            "runner": {
                "stop_floor_mult": round(feedback.mult, 6),
                "consec_stops": loss_state["consec_stops"],
                "size_mult": round(loss_state["size_mult"], 6),
                "cooldown_until": loss_state["cooldown_until"],
                # v1.9.0 (L-4): the scratch ladder survives reaps too
                "consec_any": loss_state["consec_any"],
                "any_size_mult": round(loss_state["any_size_mult"], 6),
                "any_cooldown_until": loss_state["any_cooldown_until"],
                # v1.6.0: a pending maker-first exit survives reaps
                "maker_exit": (None if maker_exit is None else {
                    "reason": maker_exit["reason"],
                    "px": maker_exit["px"],
                    "engine_pnl": maker_exit.get("engine_pnl")}),
                # v1.9.9 G-2: post-exit cooldown survives reaps
                "post_exit_until": loss_state["post_exit_until"],
            },
            "bracket_feedback": feedback.snapshot(),
            "feed": {
                "last_quote_age_s": (round(time.time() - last_quote_ts, 2)
                                     if last_quote_ts else None),
                "ok": bool(last_quote_ts and
                          time.time() - last_quote_ts < STALE_KILL_S),
            },
            "gate_rejections_last400": gate_stats(eng.strategy.decisions),
            "decisions_last": eng.strategy.decisions[-12:][::-1],
            "last_decision": ({"action": dec.action, "reason": dec.reason,
                               "side": dec.side, "price": dec.price,
                               "size_usd": dec.size_usd,
                               "stop_bps": dec.stop_bps,
                               "tp_bps": dec.tp_bps, "pnl_usd": dec.pnl_usd,
                               "equity": dec.equity} if dec else None),
        }
        # v1.8.1 (DUP-2): PID-unique tmp — two processes must never race
        # on the same tmp path (observed FileNotFoundError when duplicate
        # engines both wrote honest_BTCUSDT.json.tmp).
        tmp = f"{state_path}.{os.getpid()}.tmp"
        try:
            with open(tmp, "w") as f:
                json.dump(st, f, default=str)
                f.flush()
                os.fsync(f.fileno())   # v2.0.0 (AUDIT-4b F3): crash-consistent
            os.replace(tmp, state_path)
        except FileNotFoundError:
            # v2.0.0 (AUDIT-4b F2): the STATE dir can vanish under us (sandbox
            # restore wipe) — recreate once and retry; never crash the loop.
            os.makedirs(STATE, exist_ok=True)
            with open(tmp, "w") as f:
                json.dump(st, f, default=str)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, state_path)

    def persist_trade(rec: dict):
        # v1.6.0 (AUTOPSY_v160 A-7): merge the ENGINE's own record of the
        # just-closed trade (mfe, admission e_move, the bracket it carried,
        # the race odds) into the durable row — same side + recent engine
        # record.  The next autopsy reads the CSV alone.
        # v1.8.0 (AUTOPSY_v180 B-2): the match is now "same side, NEAREST
        # within 180 s" over the last 8 engine trades (the old exact
        # last-row match lost the metadata on 3/101 rows), with an
        # any-side nearest-within-90 s fallback; a MISS is audited, never
        # silent.
        try:
            tr_ = eng.strategy.trades
            exit_ts = pd.Timestamp(str(rec["exit_ts"]))
            best = None
            for cand in reversed(tr_[-8:]):
                if int(cand.get("side") or 0) != int(rec.get("side") or 0):
                    continue
                _gap = abs((exit_ts - pd.Timestamp(
                    str(cand["exit_ts"]))).total_seconds())
                if _gap <= 180.0 and (best is None or _gap < best[0]):
                    best = (_gap, cand)
            if best is None:
                for cand in reversed(tr_[-4:]):
                    _gap = abs((exit_ts - pd.Timestamp(
                        str(cand["exit_ts"]))).total_seconds())
                    if _gap <= 90.0 and (best is None or _gap < best[0]):
                        best = (_gap, cand)
            if best is not None:
                cand = best[1]
                for k in ("mfe_bps", "e_move_entry", "stop_bps", "tp_bps",
                          "p_win_entry", "p_stop_entry", "drift_bps_entry",
                          "flow_imb_entry", "entry_gap_s"):
                    v = cand.get(k)
                    if v is not None and not (isinstance(v, float)
                                              and not math.isfinite(v)):
                        rec[k] = v
            else:
                log({"ts": pd.Timestamp.utcnow().isoformat(),
                     "ev": "forensic_merge_miss",
                     "exit_ts": rec.get("exit_ts"),
                     "reason": rec.get("reason"),
                     "n_engine_trades": len(tr_)})
            # v1.9.1 (AUTOPSY_v191 F-D): TRUE MFE — the engine's bar-close
            # conservative mark lags the intrabar run (live: a +36 bps TP
            # exit recorded mfe 4.9); the runner's quote-frequency MFE is
            # the honest excursion.  max(engine, runner) — works whether
            # or not the engine's own record matched.
            try:
                _eng_mfe = float(rec.get("mfe_bps") or 0.0)
                _run_mfe = float(rec.pop("runner_mfe_bps", 0.0) or 0.0)
                if math.isfinite(_run_mfe) and _run_mfe > _eng_mfe:
                    rec["mfe_bps"] = round(_run_mfe, 3)
            except (TypeError, ValueError):
                rec.pop("runner_mfe_bps", None)
        except Exception:                                     # noqa: BLE001
            pass
        # v1.9.3 (FS-MERGE F-1/F-2/F-3 forensics): merge the admission-time
        # honesty snapshot (IC verdict + flow / hawkes / L2-shadow z's) into
        # the durable row.  v1.9.4 (SUBAGENT-REVIEW H-2): the snapshot now
        # ARRIVES ON THE EXIT RECORD (on_exit pops it off the position
        # before clearing it) — the old book.pos read was dead code, every
        # call site runs after on_exit already set pos = None.
        try:
            _pos_snap = rec.pop("fs_admission", None)
            if not isinstance(_pos_snap, dict):
                _pos_snap = None
            for k in ("ic_state_entry", "ic_r_entry", "ic_n_entry",
                      "ti5_z_entry", "run_z_entry", "maxq_z_entry",
                      "hawkes_signed_entry", "burst_z_entry",
                      "l2_imb_z_entry"):
                v = (_pos_snap or {}).get(k)
                if v is not None and not (isinstance(v, float)
                                          and not math.isfinite(v)):
                    rec[k] = v
        except Exception:                                     # noqa: BLE001
            pass
        # v1.8.0 (B-3): never write NaN/Inf strings into the durable CSV —
        # a missing value stays empty (the analytics read "" as 0/None).
        for k in TRADE_FIELDS:
            v = rec.get(k, "")
            if isinstance(v, float) and not math.isfinite(v):
                rec[k] = ""
        exists = os.path.exists(trades_path)
        with open(trades_path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=TRADE_FIELDS, extrasaction="ignore")
            if not exists:
                w.writeheader()
            w.writerow({k: rec.get(k, "") for k in TRADE_FIELDS})
        weakness.add(rec)
        weakness.write(book.fees_paid)
        # v1.5.0 (autopsy R-3/R-4/R-6): on every close — update the loss
        # state (anti-martingale size, escalating cooldown), then the
        # bracket feedback controller, then push the new floor to the
        # engine.  A stop-out: size x0.8 (floor 0.25x), cooldown 30/45/60 s
        # by streak; a win: full reset.  session_end / stale kills are
        # neutral (not signal failures).
        reason = str(rec.get("reason") or "")
        pnl = float(rec.get("pnl_usd") or 0.0)
        # v1.9.9 G-2: POST-EXIT COOLDOWN — every close (ANY reason: stop,
        # TP, scratch, signal, stale-kill) arms a 60 s no-entry window.
        # Sim evidence: immediate re-entries churned -$413.59 of the
        # ledger; the tape that just closed on us owes us a pause.
        if gates["post_exit_cooldown_s"] > 0.0:
            loss_state["post_exit_until"] = time.time() + \
                gates["post_exit_cooldown_s"]
        # v1.8.0 (AUTOPSY_v180 X-1+E-4): a RATCHETED stop (the breakeven
        # ratchet moved the stop to entry+fees; gross >= 0) is a PROTECTED
        # SCRATCH, not a signal failure — it must NOT feed the stop ladder
        # (live evidence, first v1.8.0 trade: gross +7.5 bps scratch wrongly
        # armed the 300 s stand-down and cut size to 0.51x).  A REAL stop-out
        # (gross < 0) is the ladder's input.
        _gross = float(rec.get("gross_bps") or 0.0)
        if reason == "stop_loss" and _gross < 0.0:
            loss_state["consec_stops"] += 1
            loss_state["size_mult"] = max(
                0.25, round(loss_state["size_mult"] * 0.8, 6))
            # v1.8.0 (AUTOPSY_v180 E-4): the ESCALATING ladder replaces the
            # flat 30/45/60 s tuple; the ENGINE's entry path parks with it
            # (set_entry_standdown — the old runner-only cooldown let the
            # engine keep entering internally as virtual trades).
            stage = STANDDOWN_STAGES_S[
                min(loss_state["consec_stops"] - 1,
                    len(STANDDOWN_STAGES_S) - 1)]
            loss_state["cooldown_until"] = time.time() + stage
            eng.set_entry_standdown(stage)
            log({"ts": pd.Timestamp.utcnow().isoformat(),
                 "ev": "standdown_armed", "consec_stops":
                     loss_state["consec_stops"],
                 "standdown_s": stage,
                 "size_mult": loss_state["size_mult"]})
        elif reason == "stop_loss" and _gross >= 0.0:
            # protected scratch: NEUTRAL — neither feeds the ladder nor
            # resets it (the streak context did not change).
            log({"ts": pd.Timestamp.utcnow().isoformat(),
                 "ev": "protected_scratch", "gross_bps": round(_gross, 2),
                 "consec_stops": loss_state["consec_stops"]})
        elif pnl > 0:
            loss_state["consec_stops"] = 0
            loss_state["size_mult"] = 1.0
            loss_state["cooldown_until"] = 0.0
        # v1.9.0 (AUTOPSY_v190 L-4): the SCRATCH LADDER — any NET-LOSS close
        # (not only real stop-outs) feeds a lighter escalating ladder; a
        # protected scratch (BE-ratcheted stop, gross >= 0) is neutral, a
        # win resets it entirely.  Live evidence: 4 utility_gone scratches
        # in 4.5 minutes (-$16.4, MFE 0-3 bps each) while the stop ladder
        # saw "nothing" and sizes stayed at full.
        _prot_scratch = (reason == "stop_loss" and _gross >= 0.0)
        if pnl < 0 and not _prot_scratch:
            loss_state["consec_any"] += 1
        elif pnl > 0:
            loss_state["consec_any"] = 0
            loss_state["any_size_mult"] = 1.0
            loss_state["any_cooldown_until"] = 0.0
        if loss_state["consec_any"] >= 3 and pnl < 0 and not _prot_scratch:
            stage_any = SCRATCH_STANDDOWN_S[
                min(loss_state["consec_any"] - 3,
                    len(SCRATCH_STANDDOWN_S) - 1)]
            loss_state["any_cooldown_until"] = time.time() + stage_any
            loss_state["any_size_mult"] = max(
                0.4, round(loss_state["any_size_mult"] * 0.85, 6))
            log({"ts": pd.Timestamp.utcnow().isoformat(),
                 "ev": "scratch_standdown_armed",
                 "consec_any": loss_state["consec_any"],
                 "standdown_s": stage_any,
                 "size_mult": loss_state["any_size_mult"],
                 "reason": reason})
        prev_mult = feedback.mult
        mult, p_stop_tr, n_win = feedback.on_close(weakness.rows)
        if mult != prev_mult:
            eng.set_stop_floor_mult(mult)
            log({"ts": pd.Timestamp.utcnow().isoformat(),
                 "ev": "bracket_feedback_adjust",
                 "prev_mult": prev_mult, "new_mult": mult,
                 "p_stop_trailing": p_stop_tr, "n_window": n_win,
                 "consec_stops": loss_state["consec_stops"],
                 "size_mult": loss_state["size_mult"]})

    print(f"[paper-live v1.9.9] {args.profile} {args.symbol} "
          f"equity=${equity:,.0f} (CTRL-C to stop)", flush=True)
    last_heartbeat = 0.0
    # v1.9.0 (L-3): the boot tape warm-up clock
    boot_t0 = time.time()
    while not stop["flag"]:
        try:
            now_ms = int(time.time() * 1000)

            # --- feed: top of book ---------------------------------------
            bt = fetch_quote_bybit(args.symbol)
            if bt is not None and 0 < bt["bid"] < bt["ask"]:
                bid, ask = bt["bid"], bt["ask"]
                mid, half = (bid + ask) / 2.0, (ask - bid) / 2.0
                last_quote = {"bid": bid, "ask": ask, "mid": mid,
                              "half": half, "bid_qty": bt["bidQty"],
                              "ask_qty": bt["askQty"],
                              "spread_bps": round((ask - bid) / mid * 1e4, 4)}
                book.last_quote = last_quote
                eng.on_quote(bt["time"], bid, ask, bt["bidQty"], bt["askQty"])
                last_quote_ts = time.time()
                stale_logged = False          # fresh quote: re-arm one-shot
                n_quotes += 1

            # --- v1.8.0 (AUTOPSY_v180 X-1): the BREAKEVEN RATCHET ----------
            # Host bracket authority: once a position's max favorable
            # excursion reaches ratchet_mfe_bps, the paper stop ratchets to
            # entry + ratchet_stop_bps (never loosens) — a trade that showed
            # a real profit never gives it ALL back to a full stop
            # (counterfactual: +$34.39, bounded +$96).
            if book.pos is not None and last_quote is not None:
                p_ = book.pos
                _mark = last_quote["mid"] - p_["side"] * last_quote["half"]
                _unreal = p_["side"] * (_mark / p_["px"] - 1.0) * 1e4
                if math.isfinite(_unreal):
                    p_["runner_mfe_bps"] = max(
                        float(p_.get("runner_mfe_bps", 0.0) or 0.0), _unreal)
                if float(p_.get("runner_mfe_bps", 0.0) or 0.0) >= \
                        ec.ratchet_mfe_bps \
                        and not bool(p_.get("ratcheted", False)):
                    _new_stop = p_["px"] * (1.0 + p_["side"]
                                            * ec.ratchet_stop_bps / 1e4)
                    if p_["side"] > 0:
                        _new_stop = max(_new_stop, p_.get("stop_px", 0.0))
                    else:
                        _new_stop = min(_new_stop,
                                        p_.get("stop_px", float("inf")))
                    if math.isfinite(_new_stop) and _new_stop > 0:
                        _old = p_.get("stop_px")
                        p_["stop_px"] = _new_stop
                        p_["ratcheted"] = True
                        log({"ts": pd.Timestamp.utcnow().isoformat(),
                             "ev": "stop_ratcheted", "side": p_["side"],
                             "old_stop": _old, "new_stop": _new_stop,
                             "mfe_bps": round(p_["runner_mfe_bps"], 2),
                             "unreal_bps": round(_unreal, 2)})

            # --- v1.9.4 (M-2): PROTECTIVE BRACKET CHECKS FIRST — the host
            # bracket authority (stop priority + maker-TP), the maker exit
            # window and the thesis-dead scratch all run on the FRESHEST
            # quote BEFORE the 1 Hz tape/L2 fetches can stall the loop
            # (the old order ran the tape fetch first: one API hang froze
            # every protective exit ~40-90 s with a position open).

            # --- host-authority bracket fills (stop priority, maker-TP) --
            if book.pos is not None and last_quote is not None:
                hit = book.check_bracket(now_ms)
                if hit is not None:
                    reason, fill_px, exit_fee = hit
                    book.on_exit(pd.Timestamp.utcnow().isoformat(),
                                 fill_px, reason, exit_fee)
                    eng.report_exit(pd.Timestamp.utcnow(), fill_px, reason)
                    persist_trade(book.trades[-1])
                    # v1.6.0: a pending maker-first exit is void once the
                    # bracket closed the position (stop/TP had priority)
                    if maker_exit is not None:
                        log({"ts": pd.Timestamp.utcnow().isoformat(),
                             "ev": "maker_exit_cancelled",
                             "by": reason,
                             "was_reason": maker_exit["reason"]})
                        maker_exit = None

            # --- v1.6.0 maker-first signal exit window (AUTOPSY A-4) ------
            # A resting exit at the touch fills only on a STRICT
            # trade-through (the same conservative model as the maker TP);
            # after the window the taker fallback books the honest cost.
            if maker_exit is not None:
                if book.pos is None or last_quote is None:
                    maker_exit = None          # position gone / no quote
                else:
                    _side = book.pos["side"]
                    _L = maker_exit["px"]
                    _filled = (last_quote["bid"] > _L) if _side > 0 \
                        else (last_quote["ask"] < _L)
                    if _filled:
                        _rec = book.on_exit(
                            pd.Timestamp.utcnow().isoformat(), _L,
                            maker_exit["reason"], ec.maker_fee_bps,
                            engine_pnl_usd=maker_exit.get("engine_pnl"),
                            exit_mode="maker")
                        eng.report_exit(pd.Timestamp.utcnow(), _L,
                                        maker_exit["reason"])
                        persist_trade(_rec)
                        log({"ts": pd.Timestamp.utcnow().isoformat(),
                             "ev": "maker_exit_filled",
                             "reason": maker_exit["reason"], "px": _L,
                             "net_bps": _rec["net_bps"],
                             "pnl_usd": _rec["pnl_usd"]})
                        maker_exit = None
                    elif time.time() >= maker_exit["deadline"]:
                        _px = book.quote_fill(-_side)
                        _rec = book.on_exit(
                            pd.Timestamp.utcnow().isoformat(), _px,
                            maker_exit["reason"], ec.taker_fee_bps,
                            engine_pnl_usd=maker_exit.get("engine_pnl"),
                            exit_mode="taker")
                        eng.report_exit(pd.Timestamp.utcnow(), _px,
                                        maker_exit["reason"])
                        persist_trade(_rec)
                        log({"ts": pd.Timestamp.utcnow().isoformat(),
                             "ev": "maker_exit_taker_fallback",
                             "reason": maker_exit["reason"], "px": _px,
                             "net_bps": _rec["net_bps"],
                             "pnl_usd": _rec["pnl_usd"]})
                        maker_exit = None

            # --- v1.9.9 G-1: EARLY-SCRATCH (AUTOPSY_v198, sim +$222) -----
            # The ledger's 40 trades with whole-trade MFE < 3 bps bled
            # -$320 to full stops (37 never reached 1 bps).  If the mark
            # is >= early_scratch_bps ADVERSE, has been live at least
            # early_scratch_min_elapse_s, and runner MFE never paid
            # early_scratch_max_mfe_bps, the entry is dead-on-arrival
            # against its own tape — exit TAKER NOW, deliberately
            # BYPASSING min_hold_s (the engine's own exits honor it; this
            # is the host's emergency room for DOA entries).
            if book.pos is not None and last_quote is not None \
                    and maker_exit is None \
                    and not bool(book.pos.get("early_scratched", False)):
                p_es = book.pos
                _mark_es = last_quote["mid"] - p_es["side"] \
                    * last_quote["half"]
                _unreal_es = p_es["side"] * (_mark_es / p_es["px"] - 1.0) * 1e4
                _age_es = None
                try:
                    _age_es = max(0.0, (pd.Timestamp.utcnow()
                                        - p_es["entry_ts_dt"]).total_seconds())
                except Exception:                                   # noqa: BLE001
                    pass
                if _age_es is not None and math.isfinite(_unreal_es) \
                        and _age_es >= gates["early_scratch_min_elapse_s"] \
                        and _unreal_es <= -gates["early_scratch_bps"] \
                        and float(p_es.get("runner_mfe_bps", 0.0) or 0.0) \
                        < gates["early_scratch_max_mfe_bps"]:
                    p_es["early_scratched"] = True
                    px_es = book.quote_fill(-p_es["side"])
                    _rec_es = book.on_exit(
                        pd.Timestamp.utcnow().isoformat(), px_es,
                        "early_scratch", ec.taker_fee_bps)
                    eng.report_exit(pd.Timestamp.utcnow(), px_es,
                                    "early_scratch")
                    persist_trade(_rec_es)
                    log({"ts": pd.Timestamp.utcnow().isoformat(),
                         "ev": "early_scratch", "side": p_es["side"],
                         "age_s": round(_age_es, 2),
                         "unreal_bps": round(_unreal_es, 2),
                         "mfe_bps": round(float(
                             p_es.get("runner_mfe_bps", 0.0) or 0.0), 2),
                         "px": px_es, "net_bps": _rec_es["net_bps"],
                         "pnl_usd": _rec_es["pnl_usd"]})

            # --- v1.8.0 (AUTOPSY_v180 X-2): the 30 s THESIS-DEAD SCRATCH ----
            # Live evidence: 11 losers held > 30 s with whole-trade MFE
            # < 2 bps — dead-on-arrival trades that bled to full stops
            # (-$81.82).  Counterfactual: scratch at ~0 at 30 s = -$24.04
            # (+$57.78 saved; false-positive cost <= $13.71).  If the
            # thesis has not paid scratch_min_profit_bps by scratch_age_s,
            # the entry bar's edge is gone — exit TAKER immediately (no
            # maker window: X-3 evidence says the window hurts losers).
            if book.pos is not None and last_quote is not None \
                    and maker_exit is None:
                p_ = book.pos
                _mark = last_quote["mid"] - p_["side"] * last_quote["half"]
                _unreal = p_["side"] * (_mark / p_["px"] - 1.0) * 1e4
                _age = None
                try:
                    _age = max(0.0, (pd.Timestamp.utcnow()
                                    - p_["entry_ts_dt"]).total_seconds())
                except Exception:                                   # noqa: BLE001
                    pass
                if _age is not None and math.isfinite(_unreal) \
                        and _age >= ec.scratch_age_s \
                        and _unreal < ec.scratch_min_profit_bps \
                        and not bool(p_.get("scratched", False)):
                    p_["scratched"] = True
                    px = book.quote_fill(-p_["side"])
                    _rec = book.on_exit(
                        pd.Timestamp.utcnow().isoformat(), px,
                        "scratch_not_paying", ec.taker_fee_bps)
                    eng.report_exit(pd.Timestamp.utcnow(), px,
                                    "scratch_not_paying")
                    persist_trade(_rec)
                    log({"ts": pd.Timestamp.utcnow().isoformat(),
                         "ev": "scratch_not_paying", "side": p_["side"],
                         "age_s": round(_age, 1),
                         "unreal_bps": round(_unreal, 2), "px": px,
                         "net_bps": _rec["net_bps"],
                         "pnl_usd": _rec["pnl_usd"]})

            # --- feed: signed trade tape (1 Hz, deduped) -----------------
            # v1.9.4 (M-2): runs AFTER the protective bracket/maker-exit/
            # scratch checks — a tape/L2 fetch stall must never delay the
            # protective exits (they only need the freshest quote).
            if time.time() - last_tape >= 1.0:
                last_tape = time.time()
                for tr_ in fetch_trades_bybit(args.symbol, seen_exec,
                                              keep_exec):
                    eng.on_trade(tr_["ts"], tr_["price"], tr_["size"],
                                 tr_["side"])
                    n_trades += 1
                # v1.9.3 (FS-MERGE F-7/F-8): service the markout journal
                # (resolve +30/+150 s veto counterfactuals) and the L2
                # shadow poll on the same 1 Hz cadence.
                service_markouts()
                if time.time() - last_l2 >= 1.0:
                    service_l2_shadow()
                if time.time() - last_l2_log >= 10.0 and l2_shadow.get("ok"):
                    last_l2_log = time.time()
                    log({"ts": pd.Timestamp.utcnow().isoformat(),
                         "ev": "l2_shadow", **l2_shadow})

            # --- engine: one decision per completed bar ------------------
            dec = eng.poll(now_ms)
            n_polls += 1
            if dec is not None:
                if dec.action in ("enter_long", "enter_short"):
                    # v1.9.3 (FS-MERGE): the admission-time honesty views the
                    # host gates read (read ONCE per decision — the engine
                    # snapshot is refreshed on every poll).
                    _fs_ic = eng.ic_state() or {}
                    _flow_vs = eng.flow_state() or {}
                    _burst_z = _flow_vs.get("hawkes_burst_z")

                    def _fz(k):
                        v = _flow_vs.get(k)
                        return v if v is not None and math.isfinite(v) \
                            else 0.0

                    _veto_why = None
                    # v1.9.0 (AUTOPSY_v190 L-2): the host is the ONLY
                    # executor — EVERY host-side entry veto now also
                    # ABANDONS the engine's internal position/pending order
                    # (eng.abandon_position).  The old flow let the engine's
                    # sim live the trade out internally and book phantom
                    # PnL into its ledger (-$676 drift vs the paper book).
                    if book.pos is not None:
                        # host holds a position the engine does not mirror
                        # (desync) — veto + abandon, audited.
                        _veto_why = "host_busy"
                        ab = eng.abandon_position("host_busy")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "host_busy", "score": dec.score,
                             "engine_abandoned": bool(ab)})
                    elif time.time() - boot_t0 < BOOT_WARMUP_S:
                        # v1.9.0 (AUTOPSY_v190 L-3): BOOT TAPE WARM-UP.  The
                        # tape gates (drift over drift_window_s=90 s, flow
                        # confluence) return NaN — i.e. PASS — until their
                        # windows fill; the first entries after a boot ran
                        # on an unmeasured tape (live: 5 entries in the 6
                        # minutes after a restart, all losers, MFE 0-3 bps,
                        # -$16.4).  No entries until the tape is measured.
                        _veto_why = "boot_warmup"
                        ab = eng.abandon_position("boot_warmup")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "boot_warmup",
                             "warmup_left_s": round(BOOT_WARMUP_S - (
                                 time.time() - boot_t0), 1),
                             "score": dec.score,
                             "engine_abandoned": bool(ab)})
                    elif time.time() < loss_state["cooldown_until"]:
                        _veto_why = "loss_cooldown"
                        ab = eng.abandon_position("loss_cooldown")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "loss_cooldown",
                             "consec_stops": loss_state["consec_stops"],
                             "cooldown_left_s": round(
                                 loss_state["cooldown_until"] - time.time(), 1),
                             "score": dec.score,
                             "engine_abandoned": bool(ab)})
                    elif time.time() < loss_state["any_cooldown_until"]:
                        # v1.9.0 (L-4): the scratch ladder's cooldown
                        _veto_why = "scratch_cooldown"
                        ab = eng.abandon_position("scratch_cooldown")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "scratch_cooldown",
                             "consec_any": loss_state["consec_any"],
                             "cooldown_left_s": round(
                                 loss_state["any_cooldown_until"] - time.time(), 1),
                             "score": dec.score,
                             "engine_abandoned": bool(ab)})
                    elif time.time() < loss_state["post_exit_until"]:
                        # v1.9.9 G-2: POST-EXIT COOLDOWN — the tape that
                        # just closed a trade (ANY reason) owes us a pause;
                        # immediate re-entries churned -$413.59 of the ledger.
                        _veto_why = "post_exit_cooldown"
                        ab = eng.abandon_position("post_exit_cooldown")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "post_exit_cooldown",
                             "cooldown_left_s": round(
                                 loss_state["post_exit_until"] - time.time(), 1),
                             "score": dec.score,
                             "engine_abandoned": bool(ab)})
                    elif loss_state["consec_stops"] >= 3 and \
                            math.isfinite(dec.score) and \
                            abs(dec.score) < ec.min_edge * 1.5:
                        _veto_why = "loss_streak_edge"
                        ab = eng.abandon_position("loss_streak_edge")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "loss_streak_edge",
                             "consec_stops": loss_state["consec_stops"],
                             "score": dec.score,
                             "needed": round(ec.min_edge * 1.5, 3),
                             "engine_abandoned": bool(ab)})
                    elif loss_state["consec_any"] >= 3 and \
                            math.isfinite(dec.score) and \
                            abs(dec.score) < ec.min_edge * 1.5:
                        # v1.9.0 (L-4): 3+ consecutive net-loss closes = the
                        # tape regime does not fit the model — demand a
                        # stronger-than-normal edge to re-enter.
                        _veto_why = "scratch_streak_edge"
                        ab = eng.abandon_position("scratch_streak_edge")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "scratch_streak_edge",
                             "consec_any": loss_state["consec_any"],
                             "score": dec.score,
                             "needed": round(ec.min_edge * 1.5, 3),
                             "engine_abandoned": bool(ab)})
                    elif _fs_ic.get("state") == "blocked":
                        # v1.9.3 (FS-MERGE F-1): HONEST-IC BLOCK.  The
                        # composite score is measured ANTI-PREDICTIVE
                        # against realized forward returns over the
                        # trailing ring (r <= 0, n >= 30 pairs, overlap-
                        # adjusted).  Standing down when the model's own
                        # signal is proven dishonest is CORRECT behavior —
                        # the fs gate that refused to trade while its
                        # ensemble held IC -0.19 on real BTC.
                        _veto_why = "ic_block"
                        ab = eng.abandon_position("ic_block")
                        log({"ts": str(dec.ts), "ev": "entry_skipped",
                             "why": "ic_block", "score": dec.score,
                             "ic_r": _fs_ic.get("r"),
                             "ic_pairs": _fs_ic.get("pairs"),
                             "ic_t": _fs_ic.get("t"),
                             "engine_abandoned": bool(ab)})
                    else:
                        # v1.9.3 (FS-MERGE F-2/F-3): the measured taker-flow
                        # vetoes — a SUSTAINED extreme against the entry
                        # side (ti5_z / run_z: fs 7/7-day sign-consistent IC
                        # family; maxq_z: single aggressive sweep) or a
                        # Hawkes arrival explosion (blocks BOTH sides).
                        _why_flow = None
                        if _burst_z is not None and math.isfinite(_burst_z) \
                                and _burst_z > HAWKES_CHAOS_Z:
                            _why_flow = "arrival_chaos"
                        elif dec.side * _fz("ti5_z") <= FLOW_TI5_VETO_Z:
                            _why_flow = "flow_extreme_ti5"
                        elif dec.side * _fz("run_z") <= FLOW_RUN_VETO_Z:
                            _why_flow = "flow_extreme_run"
                        elif dec.side * _fz("maxq_z") <= FLOW_MAXQ_VETO_Z:
                            _why_flow = "flow_extreme_maxq"
                        if _why_flow is not None:
                            _veto_why = _why_flow
                            ab = eng.abandon_position(_why_flow)
                            log({"ts": str(dec.ts), "ev": "entry_skipped",
                                 "why": _why_flow, "side": dec.side,
                                 "score": dec.score,
                                 "ti5_z": _fz("ti5_z"),
                                 "run_z": _fz("run_z"),
                                 "maxq_z": _fz("maxq_z"),
                                 "burst_z": _burst_z,
                                 "engine_abandoned": bool(ab)})
                    if _veto_why is not None:
                        # v1.9.3 (F-7) + v1.9.4 (L-2): SIGNAL-QUALITY vetoes
                        # are journaled and marked out at +30/+150 s — the
                        # counterfactual evidence for the veto gates.  Routine
                        # cooldown/warmup vetoes no longer dilute the buffer.
                        if _veto_why in MARKOUT_JOURNAL_REASONS:
                            journal_vetoed_entry(_veto_why, dec)
                    else:
                        _ic_mult = float(_fs_ic.get("evidence_mult") or 1.0)
                        # v1.9.9 G-3/G-4: HOUR + SIDE SOFT-GATES — soft
                        # taxes, never bans.  21-23 UTC held 64.9% of all
                        # net losses (n=84) -> size x0.5 in those hours;
                        # longs won 13% vs shorts' 28% -> long size x0.5.
                        # Instrumented on every engine_enter row.
                        _utc_h = time.gmtime().tm_hour
                        _hour_mult = gates["soft_gate_hour_size_mult"] \
                            if _utc_h in gates["soft_gate_hours_utc"] else 1.0
                        _side_mult = gates["long_size_mult"] \
                            if dec.side > 0 else 1.0
                        size_usd = dec.size_usd * loss_state["size_mult"] \
                            * loss_state["any_size_mult"] * _ic_mult \
                            * _hour_mult * _side_mult
                        # v1.4.0: dec.price IS the engine's resting limit px;
                        # (defensive: a missing price falls back to the honest
                        # executable quote, never to 0)
                        entry_px = float(dec.price) if dec.price else \
                            book.quote_fill(dec.side)
                        px = book.on_enter(
                            pd.Timestamp.utcnow().isoformat(), dec.side,
                            size_usd, dec.stop_bps, dec.tp_bps,
                            ec.entry_mode, entry_px,
                            tp_mode=ec.exit_tp_mode)
                        eng.report_fill(pd.Timestamp.utcnow(), px)
                        # v1.9.3 (FS-MERGE): attach the admission-time
                        # honesty snapshot to the paper position — it rides
                        # the position into the durable trade row (the
                        # next autopsy measures the new gates from the CSV).
                        if book.pos is not None:
                            book.pos["fs_admission"] = {
                                "ic_state_entry": _fs_ic.get("state"),
                                "ic_r_entry": _fs_ic.get("r"),
                                "ic_n_entry": _fs_ic.get("pairs"),
                                "ti5_z_entry": _fz("ti5_z"),
                                "run_z_entry": _fz("run_z"),
                                "maxq_z_entry": _fz("maxq_z"),
                                "hawkes_signed_entry": _flow_vs.get(
                                    "hawkes_signed"),
                                "burst_z_entry": _burst_z,
                                "l2_imb_z_entry": l2_shadow.get("imb_z"),
                            }
                        log({"ts": str(dec.ts), "ev": "engine_enter",
                             "side": dec.side, "size_usd": size_usd,
                             "size_mult": loss_state["size_mult"],
                             "hour_gate_mult": _hour_mult,
                             "side_gate_mult": _side_mult,
                             "utc_hour": _utc_h,
                             "stop_bps": dec.stop_bps, "tp_bps": dec.tp_bps,
                             "paper_px": px, "tp_mode": ec.exit_tp_mode,
                             # v1.6.0 (AUTOPSY A-6): the ADMISSION-time score
                             # (the fill-bar raw_score made entries look
                             # anti-aligned with their own signal) + the
                             # calibrated expected move the trade was
                             # admitted on.
                             "score": dec.score, "e_move_bps": dec.e_move_bps,
                             "p_win": dec.p_win, "p_stop": dec.p_stop})
                elif dec.action == "exit":
                    if book.pos is not None and last_quote is not None:
                        # v1.6.0 (AUTOPSY_v160 A-4) MAKER-FIRST signal exits:
                        # the loss leg paid 2x the win leg (7.5-8 vs 4.0 bps
                        # round trip).  A signal-driven exit is not urgent
                        # (the thesis changed; the position is not being run
                        # over) — rest the exit at the touch for up to
                        # MAKER_EXIT_WINDOW_S and only pay taker on a miss.
                        # Protection (stop/stale/kill reasons) NEVER waits.
                        _rsn = str(dec.reason or "")
                        _urgent = any(t in _rsn for t in TAKER_NOW_REASONS)
                        # v1.8.0 (AUTOPSY_v180 X-3): EXIT URGENCY — the
                        # maker window is ADVERSELY SELECTED on losers
                        # (live: 12 taker fallbacks = 11 losers / 1 winner,
                        # avg -10.4 bps: it fills when you don't need it
                        # and fails when you do).  A signal exit on a
                        # position that is NOT clearly in profit goes
                        # taker IMMEDIATELY; only clearly-profitable
                        # signal exits rest for a maker fill.
                        _unreal_x3 = -math.inf
                        try:
                            _mk = last_quote["mid"] - book.pos["side"] \
                                * last_quote["half"]
                            _unreal_x3 = book.pos["side"] \
                                * (_mk / book.pos["px"] - 1.0) * 1e4
                        except Exception:                               # noqa: BLE001
                            pass
                        _urgent = _urgent or (
                            math.isfinite(_unreal_x3)
                            and _unreal_x3 < ec.scratch_min_profit_bps)
                        if maker_exit is not None:
                            # a window is already open for this position —
                            # ignore the duplicate decision (the engine is
                            # flat internally; this cannot race a fill)
                            pass
                        elif _urgent or book.pos.get("tp_mode", "maker") != "maker":
                            px = book.quote_fill(-book.pos["side"])
                            # v1.5.0 BUG FIX (autopsy R-9): engine_pnl_usd=
                            rec = book.on_exit(pd.Timestamp.utcnow().isoformat(),
                                               px, dec.reason, ec.taker_fee_bps,
                                               engine_pnl_usd=dec.pnl_usd)
                            persist_trade(rec)
                        else:
                            _side = book.pos["side"]
                            maker_exit = {
                                "reason": dec.reason,
                                "px": (last_quote["bid"] if _side > 0
                                       else last_quote["ask"]),
                                "deadline": (time.time()
                                              + MAKER_EXIT_WINDOW_S),
                                "engine_pnl": dec.pnl_usd}
                            log({"ts": pd.Timestamp.utcnow().isoformat(),
                                 "ev": "maker_exit_placed",
                                 "reason": dec.reason,
                                 "px": maker_exit["px"],
                                 "side": _side,
                                 "window_s": MAKER_EXIT_WINDOW_S,
                                 "engine_pnl_usd": dec.pnl_usd})
                    log({"ts": str(dec.ts), "ev": "engine_exit",
                         "reason": dec.reason, "pnl_usd": dec.pnl_usd})

            # --- heartbeat state write ------------------------------------
            if dec is not None or time.time() - last_write >= WRITE_EVERY_S:
                last_write = time.time()
                write_state(dec)

            # --- heartbeat (v1.8.0 B-1): a liveness event every 60 s so ----
            # audit-trail gaps are VISIBLE in the log itself (the v1.6.0
            # session had 20 invisible minutes).
            if time.time() - last_heartbeat >= 60.0:
                last_heartbeat = time.time()
                log({"ts": pd.Timestamp.utcnow().isoformat(),
                     "ev": "heartbeat", "uptime_s": round(
                         time.time() - t_start, 1),
                     "equity": round(book.mtm(), 2),
                     "in_pos": book.pos is not None,
                     "n_quotes": n_quotes, "n_tape": n_trades,
                     "consec_stops": loss_state["consec_stops"],
                     "cooldown_left_s": round(max(
                         0.0, loss_state["cooldown_until"] - time.time()),
                         1)})

            # --- stale-feed guard -----------------------------------------
            # v1.9.4 (M-1): ONE-SHOT — the old guard reset last_quote_ts
            # without a fresh quote, so a dead feed re-logged STALE_FEED
            # every ~30 s and feed.ok flipped true between events; now the
            # log fires once per stale EPISODE and feed.ok stays false
            # until a real quote lands (the position force-flat still
            # happens exactly once at the transition — book.pos is None
            # afterwards, so no repeated kills).
            if last_quote_ts is not None and \
                    time.time() - last_quote_ts > STALE_KILL_S:
                if not stale_logged:
                    stale_logged = True
                    log({"ts": pd.Timestamp.utcnow().isoformat(),
                         "ev": "STALE_FEED",
                         "seconds": time.time() - last_quote_ts})
                    if book.pos is not None and last_quote is not None:
                        px = book.quote_fill(-book.pos["side"])
                        rec = book.on_exit(pd.Timestamp.utcnow().isoformat(),
                                           px, "stale_feed_kill",
                                           ec.taker_fee_bps)
                        eng.force_exit(pd.Timestamp.utcnow(),
                                       "stale_feed_kill")
                        persist_trade(rec)
                    write_state()

            err_streak = 0
            if args.max_hours and (time.time() - t_start) > args.max_hours * 3600:
                log({"ev": "max_hours_reached"})
                break
            time.sleep(quote_s)
        except KeyboardInterrupt:
            break
        except Exception:  # noqa: BLE001
            err_streak += 1
            log({"ts": pd.Timestamp.utcnow().isoformat(), "ev": "error",
                 "err": traceback.format_exc(limit=3)})
            if err_streak > 40:
                log({"ev": "abort", "why": "40 consecutive errors"})
                break
            time.sleep(min(2.0, 0.5 * err_streak))

    # v1.5.0 (autopsy R-2): a clean stop NO LONGER flattens the open paper
    # position — the state JSON persists it (paper.position) and the next
    # run RE-ATTACHES it (position_restored).  The honest venue model: the
    # resting stop/TP orders live at the exchange; the bot stopping does
    # not cancel them.  (The old force-flat booked a fabricated session_end
    # taker exit — observed live: a 1.204 s hold, -9.35 bps.)
    write_state()
    log({"ev": "stop", "paper_equity": book.equity,
         "open_position_kept": bool(book.pos is not None)})
    try:
        logw.close()
    except Exception:                                          # noqa: BLE001
        pass
    try:
        markout_w.close()
    except Exception:                                          # noqa: BLE001
        pass
    print("[paper-live v1.9.9] stopped cleanly", flush=True)


if __name__ == "__main__":
    main()
