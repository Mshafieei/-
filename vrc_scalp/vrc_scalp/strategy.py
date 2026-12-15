"""VRScalper — signal -> order lifecycle with honest latency semantics.

Anti-bug properties (all enforced, all tested):

  * ONE position at a time; no pyramiding, no averaging down; cooldown after
    every exit.
  * Latency is modeled as *pending orders*, not as column shifting: a signal
    computed on bar t becomes an order that rests and fills at bar t+lag at
    the then-prevailing executable price.  (Vacuum Edge shifted execution
    columns backwards, which made its "latency stress" nearly free; here the
    latency stress actually bites — exits too, not just entries.)
  * Stops are RESTING orders at the exchange: they trigger intrabar (bar
    high/low, executable side) and fill at the stop level + stop slippage,
    with no decision latency.
  * Exit priority is fixed and cannot be skipped by a later condition:
    stop > trailing > take-profit > utility-invalidation > opportunity
    expiry > time stop > edge-flip.
  * Entry requires, in order: cooldown -> risk approval -> data validity ->
    tradeable snapshot (spread/depth/staleness/z/cost) -> adaptive bracket
    (vol-scaled stop, cost-floored TP; v1.2.0) -> utility gate (positive
    conservative lower bound with margin) -> barrier gate (first-passage
    stop probability inside the noise) -> race gate (two-barrier first-
    passage race odds must clear both an absolute floor and a margin over
    the driftless geometry; v1.2.0) -> participation cap (re-checked at
    fill).
  * Utility-invalidation exit (MRC 32.2): if the robust utility of holding
    the position's side stays below the invalidation threshold for
    `invalidation_confirm_bars`, the opportunity is gone — exit.
  * Every placement, fill and cancel is written to an audit log (MRC s.39).

v1.1.0: the old monolithic ``run()`` loop is refactored into ``step(d, i)``
(advance exactly one bar) so the live adapter in ``live.py`` drives the
IDENTICAL per-bar code path the backtester drives — parity by construction,
not by imitation (MRC s.28).  Same bar stream in, same trades out.

v1.2.0: the bracket becomes adaptive and per-position (the P3 lesson from
the user's evolved vacuum_edge branch: size off the stop that will actually
be placed, never off a stale config constant), the race gate ranks the two
barriers before entry, and the risk manager sees mark-to-market equity every
bar (P4: drawdown must see open PnL, not just booked closes).

v1.4.0 (LIVE-DOCTOR edition — realdata/out/LIVE_DOCTOR.md, 16 live findings):

  * ENTRY CONFIRMATION (F-04): an entry candidate must persist — same-side
    |score| >= min_edge for ``entry_confirm_bars`` consecutive completed
    bars — before an entry order may be placed; the z/cost gates are
    evaluated on the last confirmed bar.  A failing bar resets the counter
    (audit "confirm_reset"; waiting bars audit "confirm_wait").
  * MIN-HOLD + CONFIRMED EXITS (F-04): signal exits (edge_flip,
    utility_gone, opportunity_expired, time_stop) are suppressed until the
    position is ``min_hold_s`` old; edge_flip needs
    ``edge_flip_confirm_bars`` consecutive confirm bars.  stop_loss,
    trailing and take_profit are never suppressed.
  * MAKER-TP EXITS (F-01/F-05): in ``exit_tp_mode="maker"`` the TP rests as
    a post-only limit — it fills intrabar when the bar's extreme trades
    STRICTLY THROUGH tp_px, at the maker fee with zero slippage; the stop
    path stays taker + stop_slippage_bps, with STOP PRIORITY when both
    levels are touched inside one bar.
  * BRACKET AUTHORITY (F-11/F-12): ``bracket_authority="host"`` (the live
    default via LiveSignalEngine) delegates stop/TP fills to the host
    paper book (host reports them via ``report_exit``); the engine only
    keeps a STALE-HOST GUARD — if a bracket level traded through and no
    report arrived within 2 completed bars, it force-closes at the level
    (reason ``*_stale_host``) so its state can never wedge.
  * DEPTH-EWMA PARTICIPATION (F-13): the participation cap is sized against
    an EWMA of the top-of-book min-side notional, not a single
    whale-flicker snapshot.
  * GATE-REJECTION VISIBILITY (F-09): every stand-down / armed-but-rejected
    candidate appends a compact reject record into the decisions audit
    (hard-capped at the last 2000 records) so the host can histogram WHY
    the engine stands down.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import EdgeConfig, RiskConfig
from .edge import EdgeEngine, EdgeSnapshot
from .risk import RiskManager


# v1.4.0 (doctor F-09): the decisions audit is bounded — the live host reads
# it every poll for rejection histograms; an unbounded list is a slow leak
# on a long session.
class _BoundedDecisionLog(list):
    """A list that keeps only its last ``cap`` records (audit ring).

    ``n_appends`` counts EVERY append ever (monotone), so a consumer can
    keep a trim-proof cursor: effective_start = cursor - (n_appends -
    len(self)); the trimmed prefix just shrinks the live window."""

    def __init__(self, cap: int = 2000):
        super().__init__()
        self._cap = int(cap)
        self.n_appends = 0

    def append(self, item):
        super().append(item)
        self.n_appends += 1
        if len(self) > self._cap:
            del self[:-self._cap]


@dataclass
class PendingOrder:
    kind: str                       # "entry" | "exit"
    side: int                       # entry: position side; exit: position side
    decided_ts: pd.Timestamp
    fill_after_ts: pd.Timestamp
    expires_ts: pd.Timestamp
    size_usd: float
    reason: str = ""                # for exits: which condition fired
    meta: dict = field(default_factory=dict)


@dataclass
class Position:
    side: int
    entry_ts: pd.Timestamp
    entry_price: float
    size_usd: float
    stop_bps: float
    tp_bps: float
    e_move_entry: float = 0.0
    utility_entry: float = 0.0
    lcb_entry: float = 0.0
    p_win_entry: float = np.nan
    p_stop_entry: float = np.nan
    state_entry: str = ""
    decided_ts: pd.Timestamp | None = None
    mfe_bps: float = 0.0
    trail_armed: bool = False
    invalidation_count: int = 0
    # v1.3.0: the fee the entry leg actually paid (maker in maker mode) so
    # the close books the honest round trip, not a taker constant.
    entry_fee_bps: float = 0.0
    entry_mode: str = "taker"
    # ---- v1.4.0 ------------------------------------------------------------
    flip_count: int = 0        # consecutive edge-flip confirm bars
    # stale-host guard (bracket_authority="host"): once a bracket level has
    # been traded through, the host must report the fill within 2 completed
    # bars or the engine force-closes at the level (never wedge).
    bracket_latch: str | None = None        # "stop" | "take_profit" once crossed
    bracket_latch_ts: pd.Timestamp | None = None
    stale_wait: int = 0                     # completed bars since the cross
    # ---- v1.8.0 (AUTOPSY_v180 E-1/E-2/E-3): admission-time forensics -------
    # the tape drift / smoothed flow imbalance / seconds since the previous
    # fill this trade was admitted on — carried to the trade record so the
    # next autopsy reads the CSV alone.
    drift_bps_entry: float = np.nan
    flow_imb_entry: float = np.nan
    entry_gap_s: float = np.nan


class VRScalper:
    def __init__(self, edge_cfg: EdgeConfig, risk_cfg: RiskConfig,
                 bracket_authority: str = "engine"):
        self.ec = edge_cfg
        self.rc = risk_cfg
        self.edge = EdgeEngine(edge_cfg)
        self.risk = RiskManager(risk_cfg)
        self.pos: Position | None = None
        self.pending_entry: PendingOrder | None = None
        self.pending_exit: PendingOrder | None = None
        self.last_exit_ts: pd.Timestamp | None = None
        self.trades: list[dict] = []
        # v1.4.0: bounded audit ring (F-09) — the host reads this for
        # rejection histograms; only the last 2000 records are kept.
        self.decisions: list[dict] = _BoundedDecisionLog(2000)
        # clock-rollover keys (shared by run() and the live adapter's step)
        self._last_hour_key = None
        self._last_day_key = None
        # v1.4.0: BRACKET AUTHORITY (doctor F-11/F-12).  "engine" (backtest
        # default): this loop owns stop/TP fills.  "host" (live default via
        # LiveSignalEngine): the host paper book owns bracket fills and
        # reports them via report_exit(); this loop only runs the stale-host
        # guard so engine state can never wedge.
        if bracket_authority not in ("engine", "host"):
            raise ValueError("bracket_authority must be 'engine' or 'host'")
        self.bracket_authority = bracket_authority
        # v1.4.0: entry-confirmation state (F-04) — consecutive same-side
        # candidate bars while flat; a failing bar resets it.
        self._confirm_side: int = 0
        self._confirm_count: int = 0
        # v1.4.0 (F-13): EWMA of the top-of-book min-side notional (USD) —
        # the participation cap sizes against this, not a single snapshot.
        self._depth_ewma: float | None = None
        # v1.7.0 (AUTOPSY_v170 F1): the post-lockout entry cooldown latch —
        # set while lockout bars keep appearing, expires vol_lockout_cooldown_s
        # after the last one; entries inside the latch stand down while the
        # tape normalizes (live: post-crash re-entries into the whipsaw
        # chain-stopped 14x).
        self._vol_lockout_until: pd.Timestamp | None = None
        # v1.7.0 (AUTOPSY_v170 F3): the EV-oracle ring — trailing
        # bracket-resolved closes as (ts, is_tp, p_win_model, net_bps, side);
        # the entry gate corrects the race model's odds by realized outcomes.
        # Seeded by the host from the durable trades CSV on restart.
        self._race_ring: list[tuple] = []
        # v1.8.0 (AUTOPSY_v180 E-1/E-3): tape-drift / flow history for the
        # admission gates — (ts, mid) pairs and per-bar flow_norm values,
        # maintained in step() so live and backtest see identical gates.
        self._mid_hist: list[tuple] = []
        self._flow_hist: list[float] = []
        # v1.8.0 (E-2): the last ENTRY FILL ts (the cadence governor clocks
        # on executed entries, not candidate bars).
        self._last_fill_ts: pd.Timestamp | None = None
        # v1.8.0: an operator stand-down latch (the host can park the entry
        # path for N seconds — e.g. an escalating post-stop cooldown — via
        # LiveSignalEngine.set_entry_standdown; entries during the window
        # are rejected with reason "standdown", audited like every gate).
        self.standdown_until: pd.Timestamp | None = None

    # ------------------------------------------------------------- helpers
    def _lag_bars(self, bar_seconds: float) -> int:
        return int(np.ceil(self.ec.latency_ms / 1000.0 / max(bar_seconds, 1e-9)))

    def _cost_bps(self) -> float:
        # v1.3.0: mode-aware honest round-trip cost
        return self.ec.round_trip_cost_bps()

    def _bar_seconds(self, d: pd.DataFrame) -> float:
        return float(d["bar_seconds"].iloc[0]) if "bar_seconds" in d else 1.0

    def warmup_ok(self, d: pd.DataFrame, i: int) -> bool:
        b = self._bar_seconds(d)
        need = max(30,
                   int(self.ec.trade_window / b),
                   int(self.ec.vol_window / b) // 4,
                   int(self.ec.cal_horizon_bars) + 10)
        return i >= need and np.isfinite(d["raw_score"].iloc[i])

    def _entry_px(self, row: pd.Series, side: int) -> float:
        half_spread = row["spread"] / 2.0
        slip = row["mid"] * self.ec.slippage_bps / 1e4
        return row["mid"] + side * (half_spread + slip)

    def _limit_px(self, row: pd.Series, side: int) -> float:
        """v1.3.0 maker mode: the passive limit price = the touch on our side
        (bid for a long, ask for a short).  Post-only: never crosses."""
        half_spread = row["spread"] / 2.0
        return row["mid"] - side * half_spread

    def _mark(self, row: pd.Series, side: int) -> float:
        half_spread = row["spread"] / 2.0
        slip = row["mid"] * self.ec.slippage_bps / 1e4
        return row["mid"] - side * (half_spread + slip)

    # ------------------------------------------- v1.4.0 depth EWMA (F-13)
    def _update_depth_ewma(self, row: pd.Series, bar_seconds: float) -> None:
        """EWMA of the SAME touch-depth metric v1.3.0 capped against
        (``depth_usd`` = (bid_size + ask_size) * mid — the whole touch),
        SMOOTHED so whale-flicker snapshots no longer set the participation
        cap.  The metric semantics are unchanged from v1.3.0 on purpose:
        the fix is the smoothing, not a 90x tighter basis (a min-side basis
        measured as low as $82 on the synthetic harness and nuked every
        entry to ``size_too_small``; on real BTC books min-side and sum-side
        are the same order of magnitude, and the flicker — the actual bug —
        is in the sampling, not the metric)."""
        try:
            x = float(row["depth_usd"]) if "depth_usd" in row else float("nan")
        except (TypeError, ValueError):
            x = float("nan")
        if not np.isfinite(x):
            return
        if self._depth_ewma is None:
            self._depth_ewma = x
            return
        hl_bars = max(self.ec.depth_ewma_halflife_s / max(bar_seconds, 1e-9),
                      1e-9)
        alpha = 1.0 - math.exp(-math.log(2.0) / hl_bars)
        self._depth_ewma = alpha * x + (1.0 - alpha) * self._depth_ewma

    def participation_cap_usd(self, row: pd.Series | None = None) -> float:
        """v1.4.0 (F-13): notional allowed by the participation cap — the
        SMOOTHED touch depth (EWMA of ``depth_usd``) when warmed, falling
        back to the single-snapshot depth (legacy/direct-call frames) so
        the cap is never NaN-poisoned."""
        base = self._depth_ewma
        if base is None or not np.isfinite(base):
            if row is None:
                return float("nan")
            base = float(row.get("depth_usd", float("nan")))
        return base * self.rc.participation_cap

    # ------------------------------------------- v1.4.0 confirm layer (F-04)
    def _entry_with_confirm(self, snap: EdgeSnapshot, row: pd.Series,
                            ts: pd.Timestamp,
                            bar_seconds: float) -> PendingOrder | None:
        """Entry confirmation (doctor F-04 churn fix, validated in
        v140_scripts/q5b_confirm2_ev.json): the candidate must persist —
        same-side |score| >= min_edge for ``entry_confirm_bars`` CONSECUTIVE
        completed bars; the z/cost gates are evaluated on the LAST confirmed
        bar.  A failing bar resets the counter (audit "confirm_reset").
        Shared by backtest and live — both drive step(), so the semantics
        are identical by construction."""
        c = self.ec
        if c.entry_confirm_bars <= 1:
            return self.maybe_place_entry(snap, row, ts, bar_seconds)
        cand = int(np.sign(snap.score)) \
            if np.isfinite(snap.score) and abs(snap.score) >= c.min_edge else 0
        if cand == 0 or (self._confirm_count > 0 and cand != self._confirm_side):
            # the chain failed to persist: reset.  AUDIT ONLY REAL BREAKS
            # (confirm_count > 0) — a flat/idle bar (count == 0, cand == 0)
            # must stay silent, else the rejection histogram drowns in
            # confirm_reset noise (734 idle-bar records in one 50-min live
            # replay — found by the LIVE_DOCTOR).
            if self._confirm_count > 0:
                self.decisions.append({
                    "ts": ts, "action": "reject", "side": cand,
                    "reason": "confirm_reset",
                    "confirm_count": self._confirm_count, "score": snap.score,
                    "detail": snap.reason})
            self._confirm_side = cand
            self._confirm_count = 1 if cand != 0 else 0
            return None
        if self._confirm_count == 0:
            self._confirm_side = cand
        self._confirm_count += 1
        if self._confirm_count < c.entry_confirm_bars:
            self.decisions.append({
                "ts": ts, "action": "reject", "side": cand,
                "reason": "confirm_wait",
                "confirm_count": self._confirm_count, "score": snap.score})
            return None
        # confirmed: run the full gate battery on THIS (last confirmed) bar
        return self.maybe_place_entry(snap, row, ts, bar_seconds)

    # ------------------------------------------- v1.7.0 EV oracle (F-03)
    def _race_ring_append(self, ts: pd.Timestamp, reason: str,
                           p_win_entry: float, net_bps: float, side: int) -> None:
        """Record a bracket-resolved close into the oracle ring (stop /
        take-profit only — soft exits are not race outcomes).  Bounded."""
        rsn = str(reason)
        is_tp = "take_profit" in rsn
        is_stop = (not is_tp) and "stop" in rsn
        if not (is_tp or is_stop):
            return
        pw = float(p_win_entry) if np.isfinite(p_win_entry) else None
        self._race_ring.append((ts, is_tp, pw, float(net_bps), int(side)))
        cap = max(int(self.ec.ev_window) * 4, 100)
        if len(self._race_ring) > cap:
            del self._race_ring[:-cap]

    def seed_race_ring(self, rows: list) -> int:
        """v1.7.0: seed the oracle ring from the HOST's durable trade rows
        (dicts with reason / p_win_entry / net_bps / side / exit_ts) so a
        restart does not forget the realized model-vs-reality evidence.
        Returns the number of records seeded."""
        ring = []
        for r in rows or []:
            try:
                rsn = str(r.get("reason") or "")
                is_tp = "take_profit" in rsn
                if not (is_tp or "stop" in rsn):
                    continue
                ts = pd.Timestamp(str(r.get("exit_ts")))
                pw = float(r.get("p_win_entry") or 0.0)
                net = float(r.get("net_bps"))
                side = int(float(r.get("side") or 0))
                if not (np.isfinite(net) and side in (-1, 1)):
                    continue
                ring.append((ts, is_tp, pw if pw > 0 else None, net, side))
            except (TypeError, ValueError, KeyError):
                continue
        cap = max(int(self.ec.ev_window) * 4, 100)
        self._race_ring = ring[-cap:]
        return len(self._race_ring)

    def _ev_oracle(self, ts: pd.Timestamp, p_win: float,
                   stop_bps: float, tp_bps: float) -> dict | None:
        """v1.7.0 (AUTOPSY_v170 F3): corrected race odds from realized
        outcomes.  Returns None when the oracle has no opinion (too few
        bracket-resolved closes, or no finite model p_win in the ring) —
        the gate then stays neutral (cold start must be able to trade to
        learn).  Otherwise returns the correction, the corrected odds and
        the priced EV of THIS bar's bracket in net bps.

        correction = clamp(realized_p / model_p, floor, 1.0), then relaxed
        toward 1.0 as the newest ring record ages (staleness decay — a
        gate that blocks all entries must eventually forgive, else the
        engine wedges flat: the ring only updates on closes)."""
        c = self.ec
        ring = self._race_ring[-int(c.ev_window):] if c.ev_window > 0 \
            else self._race_ring
        n = len(ring)
        if n < int(c.ev_min_n):
            return None
        models = [r[2] for r in ring if r[2] is not None]
        if not models:
            return None
        model_p = float(sum(models) / len(models))
        if not (np.isfinite(model_p) and model_p > 1e-9):
            return None
        realized_p = sum(1 for r in ring if r[1]) / float(n)
        correction = min(1.0, max(float(c.ev_correction_floor),
                                  realized_p / model_p))
        # staleness decay: relax toward 1.0 as the evidence ages
        newest = max(r[0] for r in ring)
        age_s = (ts - newest).total_seconds()
        if np.isfinite(age_s) and c.ev_relax_s > 0:
            relax = min(1.0, max(0.0, age_s / float(c.ev_relax_s)))
            correction = correction + (1.0 - correction) * relax
        p_eff = min(0.95, max(0.0, correction * model_p))
        # price THIS bar's bracket in net bps (entry maker / exit maker-TP
        # blended with the honest taker stop leg)
        exit_fee = (c.maker_fee_bps if c.exit_tp_mode == "maker"
                    else c.taker_fee_bps)
        win_net = tp_bps - c.entry_fee_bps() - exit_fee
        lose_net = -(stop_bps + c.entry_fee_bps() + c.taker_fee_bps
                     + c.stop_slippage_bps)
        ev = p_eff * win_net + (1.0 - p_eff) * lose_net
        return {"n": n, "realized_p": round(realized_p, 4),
                "model_p": round(model_p, 4),
                "correction": round(correction, 4),
                "p_win_eff": round(p_eff, 4),
                "ev_bps": round(ev, 3)}

    def race_oracle_snapshot(self) -> dict:
        """v1.7.0: dashboard/state view of the oracle (no opinion leaks)."""
        ring = self._race_ring[-int(self.ec.ev_window):]
        if not ring:
            return {"n_ring": 0}
        models = [r[2] for r in ring if r[2] is not None]
        return {"n_ring": len(ring),
                "realized_p": round(sum(1 for r in ring if r[1])
                                     / len(ring), 4),
                "model_p": round(sum(models) / len(models), 4) if models
                                else None,
                "side_ev": {s: round(sum(r[3] for r in ring if r[4] == s)
                                     / max(1, sum(1 for r in ring
                                                  if r[4] == s)), 3)
                            for s in (1, -1)
                            if any(r[4] == s for r in ring)}}

    # ------------------------------------------------------ order placement
    # --------------------------------------------- v1.8.0 admission gates
    def _update_tape_histories(self, ts: pd.Timestamp, row: pd.Series) -> None:
        """E-1/E-3: maintain the bounded (ts, mid) and flow_norm histories the
        admission gates read.  Runs every stepped bar (warmup included) so
        the drift measure has its full window the moment trading starts."""
        c = self.ec
        try:
            mid = float(row["mid"])
            if np.isfinite(mid):
                self._mid_hist.append((ts, mid))
        except (KeyError, TypeError, ValueError):
            pass
        cut = ts - pd.Timedelta(seconds=max(1.0, c.drift_window_s) * 1.5)
        while self._mid_hist and self._mid_hist[0][0] < cut:
            del self._mid_hist[0]
        try:
            fn = float(row.get("flow_norm", np.nan))
        except (TypeError, ValueError):
            fn = np.nan
        self._flow_hist.append(fn)
        cap = max(30, int(c.flow_confluence_window) * 3)
        if len(self._flow_hist) > cap:
            del self._flow_hist[:-cap]

    def _tape_drift_bps(self, ts: pd.Timestamp) -> float:
        """E-1: trailing tape drift in bps over drift_window_s.  Returns NaN
        when the history does not yet span >= half the window (the gate
        then passes — an unmeasured tape is not a blocked tape; identical
        conservative rule to the counterfactual validation)."""
        c = self.ec
        if not self._mid_hist:
            return np.nan
        now_mid = self._mid_hist[-1][1]
        target = ts - pd.Timedelta(seconds=c.drift_window_s)
        ref = None
        for t, m in self._mid_hist:          # ascending: first at/after target
            if t >= target:
                ref = m
                break
        if ref is None:                      # window shorter than lookback
            ref = self._mid_hist[0][1]
            span = (ts - self._mid_hist[0][0]).total_seconds()
            if span < 0.5 * c.drift_window_s:
                return np.nan
        if not (np.isfinite(ref) and ref > 0):
            return np.nan
        return (now_mid / ref - 1.0) * 1e4

    def _flow_confluence(self) -> float:
        """E-3: smoothed signed-aggressor imbalance over the last
        flow_confluence_window bars (NaN-safe).  Returns NaN when fewer
        than 3 finite samples exist (no opinion -> gate passes)."""
        c = self.ec
        k = max(1, int(c.flow_confluence_window))
        vals = [v for v in self._flow_hist[-k:] if np.isfinite(v)]
        if len(vals) < 3:
            return np.nan
        return sum(vals) / len(vals)

    def maybe_place_entry(self, snap: EdgeSnapshot, row: pd.Series,
                          ts: pd.Timestamp, bar_seconds: float) -> PendingOrder | None:
        c = self.ec
        if self.pos is not None or self.pending_entry is not None:
            return None
        if self.last_exit_ts is not None and \
                (ts - self.last_exit_ts).total_seconds() < c.cooldown_seconds:
            # v1.4.0 (doctor F-09): stand-downs are AUDITED, never silent —
            # the host histograms why the engine is not trading.
            self.decisions.append({
                "ts": ts, "action": "reject",
                "side": int(np.sign(snap.score)) if np.isfinite(snap.score) else 0,
                "reason": "cooldown", "score": snap.score,
                "state": snap.state})
            return None
        ok, reason = self.risk.can_trade()
        if not ok:
            self.decisions.append({
                "ts": ts, "action": "reject",
                "side": int(np.sign(snap.score)) if np.isfinite(snap.score) else 0,
                "reason": "halted", "detail": reason, "score": snap.score,
                "state": snap.state})
            return None
        if not snap.tradeable:
            # v1.4.0 (F-09): the snapshot's own diagnostics (wide_spread /
            # edge_below_cost / z_below_min / stale / thin_depth / ...) are
            # the reason the honest profile stands down — surface them.
            self.decisions.append({
                "ts": ts, "action": "reject",
                "side": int(np.sign(snap.score)) if np.isfinite(snap.score) else 0,
                "reason": snap.reason, "score": snap.score, "z": snap.z,
                "state": snap.state})
            return None

        # ---- v1.7.0 (AUTOPSY_v170 F1): VOL LOCKOUT --------------------------
        # A bar whose horizon noise demands a stop BEYOND the cap is not
        # tradeable: clipping at the cap and trading anyway put the stop
        # INSIDE the expected noise (33 live trades, 21 stop-outs, holds
        # 0.7-2.9 s, the session's worst streak 14).  Stand down, latch a
        # post-lockout cooldown, and let the tape normalize first.
        if c.use_vol_lockout:
            if bool(row.get("vol_lockout", False)):
                self._vol_lockout_until = ts + pd.Timedelta(
                    seconds=c.vol_lockout_cooldown_s)
                self.decisions.append({
                    "ts": ts, "action": "reject",
                    "side": int(np.sign(snap.score)) if np.isfinite(snap.score) else 0,
                    "reason": "vol_lockout", "score": snap.score,
                    "stop_raw_bps": row.get("br_stop_raw_bps", None),
                    "state": snap.state})
                return None
            if self._vol_lockout_until is not None and ts < self._vol_lockout_until:
                self.decisions.append({
                    "ts": ts, "action": "reject",
                    "side": int(np.sign(snap.score)) if np.isfinite(snap.score) else 0,
                    "reason": "vol_lockout_cooldown", "score": snap.score,
                    "cooldown_left_s": round(
                        (self._vol_lockout_until - ts).total_seconds(), 1),
                    "state": snap.state})
                return None

        side = snap.direction

        # ---- v1.8.0 (AUTOPSY_v180): the tape-alignment admission gates ----
        # E-1 drift, E-2 cadence, E-3 flow confluence — every reject is
        # audited like the existing gates (the next autopsy reads them).
        if self.standdown_until is not None and ts < self.standdown_until:
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "standdown", "score": snap.score,
                "standdown_left_s": round(
                    (self.standdown_until - ts).total_seconds(), 1),
                "state": snap.state})
            return None
        if c.min_entry_gap_s > 0 and self._last_fill_ts is not None:
            gap_s = (ts - self._last_fill_ts).total_seconds()
            if gap_s < c.min_entry_gap_s:
                self.decisions.append({
                    "ts": ts, "action": "reject", "side": side,
                    "reason": "entry_gap", "score": snap.score,
                    "gap_s": round(gap_s, 1),
                    "need_s": c.min_entry_gap_s, "state": snap.state})
                return None
        drift_bps = self._tape_drift_bps(ts)
        if np.isfinite(drift_bps) and \
                side * drift_bps <= -c.drift_block_bps:
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "counter_drift", "score": snap.score,
                "drift_bps": round(drift_bps, 2),
                "drift_window_s": c.drift_window_s, "state": snap.state})
            return None
        flow_imb = self._flow_confluence()
        if np.isfinite(flow_imb) and \
                side * flow_imb < -c.flow_against_block:
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "flow_against", "score": snap.score,
                "flow_imb": round(flow_imb, 3), "state": snap.state})
            return None
        entry_gap_s = ((ts - self._last_fill_ts).total_seconds()
                       if self._last_fill_ts is not None else np.nan)

        lcb = float(row["lcb_long"] if side > 0 else row["lcb_short"])
        u = float(row["u_long"] if side > 0 else row["u_short"])
        e_move = float(row.get("e_move_bps", np.nan))
        if c.use_utility_gate and (not np.isfinite(lcb)
                                    or lcb < c.min_utility_margin_bps):
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "utility_below_margin", "score": snap.score,
                "u": u, "lcb": lcb, "state": snap.state})
            return None

        # ---- the bracket this trade will actually carry (v1.2.0) --------
        # Adaptive (default): the pipeline's per-bar br_stop/br_tp columns —
        # the stop scales with the noise over the trade horizon, the TP keeps
        # a stable reward:risk.  Fixed fallback: the config constants.
        if c.adaptive_bracket:
            stop_bps = float(row.get("br_stop_bps", np.nan))
            tp_bps = float(row.get("br_tp_bps", np.nan))
        else:
            stop_bps, tp_bps = float(c.stop_loss_bps), float(c.take_profit_bps)
        if not (np.isfinite(stop_bps) and stop_bps > 0
                and np.isfinite(tp_bps) and tp_bps > 0):
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "bracket_invalid", "score": snap.score,
                "state": snap.state})
            return None
        # P3 economics: a TP that cannot pay the live round-trip cost
        # (fees + slippage + the spread this bar) plus the minimum net
        # edge is not tradeable at any size — stand down instead of trading
        # a negative-EV bracket.
        # v1.4.0: in maker-TP mode the honest floor uses the BLENDED
        # expected round trip (maker exit with probability p_win — the
        # already-computed race probability — taker + stop slippage
        # otherwise).  NaN p_win fails closed to the full taker round trip.
        if c.exit_tp_mode == "maker":
            p_win_f = float(row.get("p_win", np.nan))
            rt = (c.expected_round_trip_bps(p_win_f) if np.isfinite(p_win_f)
                  else self.ec.round_trip_cost_bps())
        else:
            rt = self.ec.round_trip_cost_bps()
        tp_floor = (rt + float(row.get("spread_bps", 0.0)) + c.min_net_edge_bps)
        if tp_bps < tp_floor:
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "bracket_below_cost", "score": snap.score,
                "stop_bps": stop_bps, "tp_bps": tp_bps,
                "tp_floor": tp_floor, "state": snap.state})
            return None

        # barrier geometry gate (v0.5.0 merge): the stop must not sit inside
        # the noise.  P(PnL touches the stop inside the horizon) from the
        # calibrated drift + realised vol; NaN fails closed (no invented
        # confidence — same rule as the calibrator).
        p_stop = float(row.get("p_stop", np.nan))
        if c.use_barrier_gate and (not np.isfinite(p_stop)
                                   or p_stop > c.max_stop_hit_prob):
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "barrier_geometry", "score": snap.score,
                "p_stop": p_stop, "state": snap.state})
            return None

        # race-odds gate (v1.2.0): the two-barrier first-passage race.  The
        # calibrated edge must BOTH clear the absolute floor on P(TP first)
        # AND add a material margin over the driftless geometry
        # stop/(tp+stop) — an edge that does not tilt the bracket's race
        # odds is not an edge for THIS bracket.  NaN fails closed.
        p_win = float(row.get("p_win", np.nan))
        if c.use_race_gate:
            p_win0 = float(row.get("p_win_driftless", np.nan))
            need = max(c.min_race_win_prob,
                       p_win0 + c.min_race_edge_prob
                       if np.isfinite(p_win0) else np.inf)
            if not np.isfinite(p_win) or p_win < need:
                self.decisions.append({
                    "ts": ts, "action": "reject", "side": side,
                    "reason": "race_odds", "score": snap.score,
                    "p_win": p_win, "p_win_driftless": p_win0,
                    "need": need, "state": snap.state})
                return None

        # ---- v1.7.0 (AUTOPSY_v170 F3): the EV ORACLE -----------------------
        # The live evidence: the race model admitted p_win ~0.55 on average
        # while the realized TP-first rate was 11% of bracket-resolved
        # closes — nothing checked the model against its own outcomes.  The
        # oracle corrects the model's odds by the trailing realized rate
        # (never above 1.0 — it can only honest the model, never hype it)
        # and prices THIS bar's bracket with the corrected odds.  Stale
        # evidence relaxes toward 1.0 over ev_relax_s so a proven-bad regime
        # pauses trading without wedging the engine flat forever.
        if c.use_ev_gate:
            orc = self._ev_oracle(ts, p_win, stop_bps, tp_bps)
            if orc is not None and orc["ev_bps"] < c.min_ev_bps:
                self.decisions.append({
                    "ts": ts, "action": "reject", "side": side,
                    "reason": "ev_negative", "score": snap.score,
                    "p_win_model": p_win, "p_win_eff": orc["p_win_eff"],
                    "realized_p": orc["realized_p"], "model_p": orc["model_p"],
                    "correction": orc["correction"], "ev_bps": orc["ev_bps"],
                    "n_ring": orc["n"], "state": snap.state})
                return None

        # P3 sizing lesson: size off the stop that will actually be placed
        # (the adaptive bracket), never off a stale config constant.
        size = self.risk.size_usd(stop_bps, row["rv_bps"], snap.confidence)
        # v1.7.0 (AUTOPSY_v170 F6): per-side realized-EV brake — the live
        # falling tape paid LONG 13.0% wins vs SHORT 23.8%; when this side's
        # trailing realized net EV is deeply negative, cut the size (the
        # oracle above judges direction; this only limits collateral).
        if c.side_brake_mult < 1.0:
            recent = [t for t in self.trades[-c.side_brake_window:]
                      if int(t.get("side", 0) or 0) == side
                      and np.isfinite(t.get("net_bps", np.nan))]
            if len(recent) >= c.side_brake_min_n:
                side_ev = sum(float(t["net_bps"]) for t in recent) / len(recent)
                if side_ev < c.side_brake_ev_bps:
                    size *= c.side_brake_mult
                    self.decisions.append({
                        "ts": ts, "action": "side_brake", "side": side,
                        "reason": "side_ev_negative", "side_ev_bps":
                            round(side_ev, 3), "n_side": len(recent),
                        "size_mult": c.side_brake_mult, "score": snap.score})
        # participation cap (v1.4.0 F-13: against the depth EWMA, never a
        # single whale-flicker snapshot): never send more than a fraction
        # of what the book actually sustains at the touch.
        size = min(size, self.participation_cap_usd(row))
        # NaN poison guard (P8 class): a non-finite size must never become a
        # phantom position bookkept with NaN prices/PnL.  The minimum-risk
        # check uses the bracket's own stop (P3: the stop that will be
        # placed), so a widened adaptive stop cannot silently inflate the
        # dollar risk of a "small" position.
        if not np.isfinite(size) or size <= 0.0 or size * stop_bps / 1e4 < 1.0:
            self.decisions.append({
                "ts": ts, "action": "reject", "side": side,
                "reason": "size_too_small", "score": snap.score,
                "u": u, "lcb": lcb, "state": snap.state})
            return None

        lag = self._lag_bars(bar_seconds)
        fill_after = ts + pd.Timedelta(seconds=lag * bar_seconds)
        if c.entry_mode == "maker":
            # v1.3.0 maker mode: the order rests at the touch for the fill
            # window (fills are evaluated bar-by-bar in step(); see the
            # honest adverse-selection model there).
            expires = ts + pd.Timedelta(seconds=c.maker_fill_window_s)
        else:
            expires = ts + pd.Timedelta(seconds=max(3, lag + 2) * bar_seconds)
        po = PendingOrder(
            kind="entry", side=side, decided_ts=ts, fill_after_ts=fill_after,
            expires_ts=expires, size_usd=size,
            meta={"score": snap.score, "z": snap.z, "confidence": snap.confidence,
                  "u": u, "lcb": lcb, "e_move": e_move, "state": snap.state,
                  "reason": snap.reason,
                  "stop_bps": stop_bps, "tp_bps": tp_bps,
                  "p_stop": p_stop, "p_win": p_win,
                  # v1.8.0 (AUTOPSY_v180 E-1/E-2/E-3): admission-time
                  # forensics carried to the position -> trade record
                  "drift_bps": drift_bps, "flow_imb": flow_imb,
                  "entry_gap_s": entry_gap_s,
                  "limit_px": self._limit_px(row, side),
                  "fill_seed": int(hashlib.md5(
                      f"{ts}|{side}|{size:.4f}".encode()).hexdigest()[:8],
                      16)})
        self.decisions.append({
            "ts": ts, "action": "place_entry", "side": side, "size": size,
            "reason": snap.reason, "score": snap.score, "u": u, "lcb": lcb,
            "state": snap.state, "e_move": e_move,
            "stop_bps": stop_bps, "tp_bps": tp_bps, "p_win": p_win})
        return po

    # ----------------------------------------------------------- exits
    def _maker_entry_step(self, po: PendingOrder, row: pd.Series,
                          ts: pd.Timestamp) -> None:
        """v1.3.0 maker entry path — evaluated once per bar while the
        post-only limit rests at the touch.  Honest adverse-selection model:

          * only the bar's ADVERSE extreme trading THROUGH the level fills a
            passive order (you get filled exactly when flow hits you);
          * a fill_ratio queue discount — ONE deterministic roll per order
            (md5 seed), first touch only: a miss cancels the order
            (conservative: a missed queue slot is not re-rolled);
          * mid running away > maker_chase_bps cancels (missed_move) —
            later bars re-place at the new touch if the signal persists;
          * signal flip / risk veto / invalid data cancel.
        """
        c = self.ec
        side = po.side
        limit_px = float(po.meta["limit_px"])
        cur_score = float(row["raw_score"])
        ok, reason = self.risk.can_trade()
        data_ok = bool(row.get("data_valid", False))
        flipped = (np.sign(cur_score) == -side
                   and abs(cur_score) >= c.min_edge)
        if not ok or not data_ok or flipped:
            self.decisions.append({
                "ts": ts, "action": "cancel_entry", "side": side,
                "reason": ("risk_" + reason if not ok else
                           ("invalid_data" if not data_ok else "signal_flipped"))})
            self.pending_entry = None
            return
        if ts < po.fill_after_ts:      # inside decision latency
            return
        run_bps = side * (row["mid"] / limit_px - 1.0) * 1e4
        if run_bps > c.maker_chase_bps:
            self.decisions.append({"ts": ts, "action": "cancel_entry",
                                   "side": side, "reason": "missed_move"})
            self.pending_entry = None
            return
        adverse = row["low"] if side > 0 else row["high"]
        touched = (adverse <= limit_px) if side > 0 else (adverse >= limit_px)
        if not touched:
            return                     # keep resting
        rng = np.random.default_rng(int(po.meta["fill_seed"]))
        if float(rng.random()) > c.fill_ratio:
            self.decisions.append({"ts": ts, "action": "cancel_entry",
                                   "side": side, "reason": "queue_missed"})
            self.pending_entry = None
            return
        # participation re-check at fill (v1.4.0: against the depth EWMA):
        # the book may have thinned
        size = min(po.size_usd, self.participation_cap_usd(row))
        stop_dec = float(po.meta.get("stop_bps", c.stop_loss_bps))
        if size * stop_dec / 1e4 < 1.0:
            self.decisions.append({"ts": ts, "action": "cancel_entry",
                                   "side": side, "reason": "book_thinned"})
            self.pending_entry = None
            return
        self.fill_maker_entry(po, ts, size)

    def fill_maker_entry(self, po: PendingOrder, ts: pd.Timestamp,
                         size_usd: float) -> None:
        """v1.4.0: book a maker entry fill at the RESTING limit price (maker
        fee, zero slippage).  Used by the bar-close path (backtest parity:
        fills when the bar's adverse extreme trades through the level) and
        by LiveSignalEngine's per-quote fill detection (live sees every
        quote, not only bar extremes — doctor F-02/F-03).  The fill audit
        record carries the placed_px."""
        c = self.ec
        placed_px = float(po.meta["limit_px"])
        self.pos = Position(
            side=po.side, entry_ts=ts, entry_price=placed_px,
            size_usd=size_usd,
            stop_bps=float(po.meta.get("stop_bps", c.stop_loss_bps)),
            tp_bps=float(po.meta.get("tp_bps", c.take_profit_bps)),
            e_move_entry=po.meta.get("e_move", np.nan),
            utility_entry=po.meta.get("u", np.nan),
            lcb_entry=po.meta.get("lcb", np.nan),
            p_win_entry=po.meta.get("p_win", np.nan),
            p_stop_entry=po.meta.get("p_stop", np.nan),
            state_entry=po.meta.get("state", ""),
            decided_ts=po.decided_ts,
            entry_fee_bps=c.maker_fee_bps, entry_mode="maker",
            drift_bps_entry=(po.meta.get("drift_bps", np.nan)
                             if po.meta.get("drift_bps") is not None
                             and np.isfinite(po.meta.get("drift_bps", np.nan))
                             else np.nan),
            flow_imb_entry=(po.meta.get("flow_imb", np.nan)
                            if po.meta.get("flow_imb") is not None
                            and np.isfinite(po.meta.get("flow_imb", np.nan))
                            else np.nan),
            entry_gap_s=(po.meta.get("entry_gap_s", np.nan)
                         if po.meta.get("entry_gap_s") is not None
                         and np.isfinite(po.meta.get("entry_gap_s", np.nan))
                         else np.nan))
        # v1.8.0 (E-2): the cadence governor clocks on executed entries
        self._last_fill_ts = ts
        self.risk.on_fill()
        self.decisions.append({"ts": ts, "action": "fill_entry", "side": po.side,
                               "price": placed_px, "placed_px": placed_px,
                               "size": size_usd, "entry_mode": "maker",
                               # v1.6.0 (AUTOPSY_v160 A-6): the admission-time
                               # signal snapshot from the order's meta — the
                               # fill-bar raw_score is a DIFFERENT bar and made
                               # entries look anti-aligned with their own
                               # signal in the audit trail.
                               "score": po.meta.get("score"),
                               "e_move": po.meta.get("e_move"),
                               "u": po.meta.get("u"),
                               "p_win": po.meta.get("p_win"),
                               "p_stop": po.meta.get("p_stop")})
        self.pending_entry = None

    def _decided_exit(self, row: pd.Series, ts: pd.Timestamp, i: int,
                      snap: EdgeSnapshot | None) -> str | None:
        """Fixed priority: trail > tp > utility-invalidation > expiry > time
        > edge-flip.  All decided exits become pending orders (latency).

        v1.4.0: (a) in maker-TP mode the TP is a RESTING post-only limit
        filled intrabar by the step loop / the host — there is no bar-close
        decided TP; in host-authority mode the host owns the TP in both
        exit modes.  (b) signal exits (edge_flip, utility_gone,
        opportunity_expired, time_stop) are suppressed until the position
        is min_hold_s old (doctor F-04: stop_loss, trailing and
        take_profit are NEVER suppressed).  (c) edge_flip needs
        edge_flip_confirm_bars consecutive confirm bars (anti-wobble)."""
        c = self.ec
        p = self.pos
        mark = self._mark(row, p.side)
        pnl_bps = p.side * (mark / p.entry_price - 1.0) * 1e4
        p.mfe_bps = max(p.mfe_bps, pnl_bps)
        # v1.6.0 (AUTOPSY_v160 A-3): the arm level scales with the TP THIS
        # position carries (max(arm_bps, 0.55 * tp_bps)) — with the widened
        # v1.6.0 bracket (S≈1σ noise, TP≈1.5R) the old fixed 8 bps arm sat
        # barely past breakeven and fired on the first noise retrace.
        arm_lvl = max(c.trailing_arm_bps,
                      getattr(c, "trailing_arm_frac_tp", 0.0) * p.tp_bps)
        if not p.trail_armed and p.mfe_bps >= arm_lvl:
            p.trail_armed = True

        if p.trail_armed and (p.mfe_bps - pnl_bps) >= c.trailing_gap_bps:
            # v1.6.0 FEE-BREAKEVEN FLOOR: once armed, the trail never
            # realizes an exit below entry_fee + taker fee GROSS (the mark
            # already carries half-spread + slippage, so this is the honest
            # scratch level).  Live evidence: 5 v1.5.0 trail exits averaged
            # +2.79 gross -> -4.71 net; holding to the bracket instead
            # converts those into TP/stop/time-stop decisions.  NaN-safe:
            # non-finite fees fall back to zero entry fee.
            if getattr(c, "trailing_breakeven_floor", False):
                be_gross = (p.entry_fee_bps if np.isfinite(p.entry_fee_bps)
                            else 0.0) + c.taker_fee_bps
                if pnl_bps < be_gross:
                    return None          # hold — the bracket decides
            return "trail"
        if c.exit_tp_mode != "maker" and self.bracket_authority != "host" \
                and pnl_bps >= p.tp_bps:
            # (v1.4.0: taker-TP mode + engine authority only — in maker mode
            # the resting TP fills intrabar in step(); with host authority
            # the host owns the TP fill and reports it via report_exit)
            return "take_profit"
        # utility invalidation: the reason you entered is gone
        age_s = (ts - p.entry_ts).total_seconds()
        hold_ok = age_s >= c.min_hold_s
        if c.use_invalidation_exit:
            u = float(row["hold_long"] if p.side > 0 else row["hold_short"])
            if u < c.invalidation_threshold_bps:   # NaN-safe: NaN < x is False
                p.invalidation_count += 1
            else:
                p.invalidation_count = 0
            if hold_ok and p.invalidation_count >= c.invalidation_confirm_bars:
                return "utility_gone"
            if hold_ok and age_s >= c.opportunity_half_life_s and \
                    pnl_bps < c.expiry_min_capture * p.e_move_entry:
                return "opportunity_expired"
        else:
            p.invalidation_count = 0
        if hold_ok and age_s >= c.time_stop_seconds:
            return "time_stop"
        # edge flip: needs edge_flip_confirm_bars CONSECUTIVE confirm bars
        # (v1.4.0, doctor F-04: one bad bar must not close the trade)
        if snap is not None and snap.direction != 0 and snap.direction == -p.side \
                and snap.score * p.side <= c.edge_flip_exit:
            p.flip_count += 1
            if hold_ok and p.flip_count >= c.edge_flip_confirm_bars:
                return "edge_flip"
        else:
            p.flip_count = 0
        return None

    def _close_position(self, ts: pd.Timestamp, exit_px: float,
                        reason: str, bar_seconds: float | None = None,
                        exit_fee_bps: float | None = None) -> dict:
        p = self.pos
        b = bar_seconds if bar_seconds is not None else 1.0
        gross_bps = p.side * (exit_px / p.entry_price - 1.0) * 1e4
        # v1.3.0: honest per-trade round trip — the entry leg pays the fee it
        # actually paid (maker in maker mode, taker otherwise); the exit leg
        # is always taker (stops/decided exits are aggressive).  Slippage is
        # already inside the fill prices.
        # v1.4.0: exit_fee_bps override — a RESTING maker TP fills at the
        # maker fee (zero slippage); the default stays the taker fee.
        fee = self.ec.taker_fee_bps if exit_fee_bps is None else float(exit_fee_bps)
        net_bps = gross_bps - p.entry_fee_bps - fee
        pnl_usd = p.size_usd * net_bps / 1e4
        rec = {
            "entry_ts": p.entry_ts, "exit_ts": ts, "side": p.side,
            "entry_price": p.entry_price, "exit_price": exit_px,
            "size_usd": p.size_usd, "gross_bps": gross_bps, "net_bps": net_bps,
            "pnl_usd": pnl_usd, "reason": reason, "mfe_bps": p.mfe_bps,
            "bars_held": (ts - p.entry_ts).total_seconds() / b,
            "utility_entry": p.utility_entry, "lcb_entry": p.lcb_entry,
            "e_move_entry": p.e_move_entry, "state_entry": p.state_entry,
            # v1.2.0: the bracket + race odds this trade actually carried
            # (per-position now that the bracket is adaptive)
            "stop_bps": p.stop_bps, "tp_bps": p.tp_bps,
            "p_win_entry": p.p_win_entry, "p_stop_entry": p.p_stop_entry,
            # v1.8.0 (AUTOPSY_v180): admission-time forensics — the tape
            # drift / flow confluence / entry cadence this trade carried
            "drift_bps_entry": p.drift_bps_entry,
            "flow_imb_entry": p.flow_imb_entry,
            "entry_gap_s": p.entry_gap_s,
            "ts_decided": p.decided_ts,
            "entry_fee_bps": p.entry_fee_bps, "entry_mode": p.entry_mode,
            "exit_fee_bps": fee,
        }
        self.trades.append(rec)
        # v1.7.0 (AUTOPSY_v170 F3): feed the EV oracle's ring — the next
        # entry gate prices this bracket's race with realized odds.
        self._race_ring_append(ts, reason, p.p_win_entry, net_bps, p.side)
        self.risk.on_trade_close(pnl_usd)
        self.pos = None
        self.last_exit_ts = ts
        self.decisions.append({"ts": ts, "action": "exit", "side": p.side,
                                "reason": reason, "pnl_usd": pnl_usd})
        return rec

    # ------------------------------------------------------------- the loop
    def step(self, d: pd.DataFrame, i: int) -> float:
        """Advance exactly one bar of frame ``d`` (index position ``i``).

        This is THE decision step — ``run()`` (backtest) and ``LiveSignalEngine``
        (live) both drive the engine through this method, so both see the
        identical order of operations: pending fills -> resting stop ->
        decided exits -> entry evaluation -> mark-to-market.  Returns the
        bar-end MTM equity for equity-curve consumers.
        """
        b = self._bar_seconds(d)
        lag = self._lag_bars(b)
        row = d.iloc[i]
        ts = d.index[i]

        # roll risk budgets on clock boundaries (same in backtest and live)
        hour_key = ts.floor("h")
        day_key = ts.floor("D")
        if self._last_hour_key is not None and hour_key != self._last_hour_key:
            self.risk.new_hour()
        if self._last_day_key is not None and day_key != self._last_day_key:
            self.risk.new_day()
        self._last_hour_key, self._last_day_key = hour_key, day_key

        # v1.4.0 (F-13): the depth EWMA warms on every bar (warmup bars too)
        # so the participation cap is never a single whale-flicker snapshot.
        self._update_depth_ewma(row, b)
        # v1.8.0 (AUTOPSY_v180 E-1/E-3): the tape histories warm on every
        # stepped bar (warmup included) so the admission gates have their
        # full window the moment trading starts.
        self._update_tape_histories(ts, row)

        if not self.warmup_ok(d, i):
            return self.risk.state.equity

        # ---- 1) fills of pending orders (latency realized) ----------
        if self.pending_exit is not None and self.pos is not None:
            if ts >= self.pending_exit.fill_after_ts:
                exit_px = self._mark(row, self.pos.side)
                self._close_position(ts, exit_px, self.pending_exit.reason, b)
                self.pending_exit = None

        if self.pending_entry is not None and self.pos is None:
            po = self.pending_entry
            if ts > po.expires_ts:
                self.decisions.append({"ts": ts, "action": "cancel_entry",
                                       "side": po.side, "reason": "expired"})
                self.pending_entry = None
            elif self.ec.entry_mode == "maker":
                self._maker_entry_step(po, row, ts)
            elif ts >= po.fill_after_ts:
                cur_score = float(row["raw_score"])
                ok, reason = self.risk.can_trade()
                data_ok = bool(row.get("data_valid", False))
                flipped = (np.sign(cur_score) == -po.side
                           and abs(cur_score) >= self.ec.min_edge)
                if not ok or not data_ok or flipped:
                    self.decisions.append({
                        "ts": ts, "action": "cancel_entry", "side": po.side,
                        "reason": ("risk_" + reason if not ok else
                                   ("invalid_data" if not data_ok else "signal_flipped"))})
                    self.pending_entry = None
                else:
                    # re-apply the participation cap at FILL time: the
                    # book may have thinned between decision and fill
                    # (v1.4.0: against the depth EWMA, F-13)
                    size = min(po.size_usd, self.participation_cap_usd(row))
                    stop_dec = float(po.meta.get("stop_bps",
                                                 self.ec.stop_loss_bps))
                    if size * stop_dec / 1e4 < 1.0:
                        self.decisions.append({
                            "ts": ts, "action": "cancel_entry",
                            "side": po.side, "reason": "book_thinned"})
                        self.pending_entry = None
                    else:
                        px = self._entry_px(row, po.side)
                        self.pos = Position(
                            side=po.side, entry_ts=ts, entry_price=px,
                            size_usd=size,
                            stop_bps=float(po.meta.get("stop_bps",
                                                       self.ec.stop_loss_bps)),
                            tp_bps=float(po.meta.get("tp_bps",
                                                     self.ec.take_profit_bps)),
                            e_move_entry=po.meta.get("e_move", np.nan),
                            utility_entry=po.meta.get("u", np.nan),
                            lcb_entry=po.meta.get("lcb", np.nan),
                            p_win_entry=po.meta.get("p_win", np.nan),
                            p_stop_entry=po.meta.get("p_stop", np.nan),
                            state_entry=po.meta.get("state", ""),
                            decided_ts=po.decided_ts,
                            entry_fee_bps=self.ec.taker_fee_bps,
                            entry_mode="taker",
                            drift_bps_entry=po.meta.get("drift_bps", np.nan),
                            flow_imb_entry=po.meta.get("flow_imb", np.nan),
                            entry_gap_s=po.meta.get("entry_gap_s", np.nan))
                        # v1.8.0 (E-2): the cadence governor clocks on entries
                        self._last_fill_ts = ts
                        self.risk.on_fill()
                        self.decisions.append({
                            "ts": ts, "action": "fill_entry", "side": po.side,
                            "price": px, "size": size,
                            "entry_mode": "taker"})
                        self.pending_entry = None

        # ---- 2) bracket fills: intrabar, highest priority, no latency --
        # v1.4.0: the stop is ALWAYS a resting order filled taker +
        # stop_slippage_bps.  In exit_tp_mode="maker" the TP is ALSO a
        # resting order (post-only limit) filled at tp_px at the MAKER fee
        # with zero slippage — but only when the bar's extreme trades
        # STRICTLY THROUGH tp_px (tp_strict_through).  STOP PRIORITY when
        # both levels are touched inside one bar (conservative).  Under
        # bracket_authority="host" the fills belong to the HOST paper
        # book (reported via report_exit); this loop only runs the
        # stale-host guard so engine state can never wedge.
        if self.pos is not None:
            p = self.pos
            slip_c = row["spread"] / 2.0 + row["mid"] * self.ec.slippage_bps / 1e4
            if p.side > 0:
                worst_mark = row["low"] - slip_c
            else:
                worst_mark = row["high"] + slip_c
            worst_bps = p.side * (worst_mark / p.entry_price - 1.0) * 1e4
            stop_hit = worst_bps <= -p.stop_bps
            tp_hit = False
            tp_px = p.entry_price * (1.0 + p.side * p.tp_bps / 1e4)
            if self.ec.exit_tp_mode == "maker":
                fav = row["high"] if p.side > 0 else row["low"]
                if self.ec.tp_strict_through:
                    tp_hit = fav > tp_px if p.side > 0 else fav < tp_px
                else:
                    tp_hit = fav >= tp_px if p.side > 0 else fav <= tp_px
            if self.bracket_authority == "engine":
                if stop_hit:
                    stop_px = p.entry_price * (1.0 - p.side * p.stop_bps / 1e4)
                    stop_px *= (1.0 - p.side * self.ec.stop_slippage_bps / 1e4)
                    if self.pending_exit is not None:
                        self.pending_exit = None
                    self._close_position(ts, stop_px, "stop", b)
                elif tp_hit:
                    # resting post-only TP fills at the limit, maker fee
                    if self.pending_exit is not None:
                        self.pending_exit = None
                    self._close_position(ts, tp_px, "take_profit", b,
                                         exit_fee_bps=self.ec.maker_fee_bps)
            else:
                # ---- stale-host guard (doctor F-11/F-12) ----------------
                # The host owns the bracket; once a level is traded
                # through the fill MUST arrive via report_exit within 2
                # completed bars — otherwise force-close at the level so
                # engine state can never wedge (reason *_stale_host).  The
                # latch is sticky: a crossed stop is already filled on the
                # venue, so silence keeps aging even if the price comes
                # back inside the bracket.
                if p.bracket_latch is None:
                    if stop_hit or tp_hit:
                        p.bracket_latch = "stop" if stop_hit else "take_profit"
                        p.bracket_latch_ts = ts
                        p.stale_wait = 0
                else:
                    p.stale_wait += 1
                if p.bracket_latch is not None and p.stale_wait >= 2:
                    if p.bracket_latch == "stop":
                        px = p.entry_price * (1.0 - p.side * p.stop_bps / 1e4)
                        px *= (1.0 - p.side * self.ec.stop_slippage_bps / 1e4)
                        self.pending_exit = None
                        self._close_position(ts, px,
                                             "stop_loss_stale_host", b)
                    else:
                        self.pending_exit = None
                        self._close_position(ts, tp_px,
                                             "take_profit_stale_host", b,
                                             exit_fee_bps=self.ec.maker_fee_bps)

        # ---- 3) decided exits become pending orders (latency) --------
        if self.pos is not None and self.pending_exit is None:
            snap = self.edge.snapshot(d, i, age_ms=float(row.get("quote_age_ms", 0.0)))
            reason = self._decided_exit(row, ts, i, snap)
            if reason is not None:
                fill_after = ts + pd.Timedelta(seconds=lag * b)
                self.pending_exit = PendingOrder(
                    kind="exit", side=self.pos.side, decided_ts=ts,
                    fill_after_ts=fill_after, expires_ts=fill_after,
                    size_usd=self.pos.size_usd, reason=reason)
                self.decisions.append({
                    "ts": ts, "action": "place_exit", "side": self.pos.side,
                    "reason": reason})

        # ---- 4) entry evaluation --------------------------------------
        # v1.4.0: entry CONFIRMATION runs in this shared layer so the
        # backtest (run/step) and the live adapter (step) behave
        # identically: the candidate must persist entry_confirm_bars
        # consecutive completed bars before the gate battery runs.
        if self.pos is None and self.pending_entry is None \
                and self.pending_exit is None:
            snap = self.edge.snapshot(d, i, age_ms=float(row.get("quote_age_ms", 0.0)))
            po = self._entry_with_confirm(snap, row, ts, b)
            if po is not None:
                self.pending_entry = po

        # ---- 5) mark-to-market equity + MTM risk (v1.2.0: P4) -------------
        # Drawdown is a risk-carried measure: feed the risk manager the MTM
        # equity (realised + open PnL) so the drawdown / daily-loss gates see
        # open risk, then let a *soft* (consecutive-loss) halt re-arm on
        # genuine recovery (at reduced size).  The backtest and the live
        # adapter both drive this through step(), so parity is preserved.
        eq = self.risk.state.equity
        if self.pos is not None:
            mark = self._mark(row, self.pos.side)
            unreal_bps = self.pos.side * (mark / self.pos.entry_price - 1.0) * 1e4
            eq += self.pos.size_usd * (unreal_bps - self.ec.taker_fee_bps) / 1e4
        self.risk.mark_equity(eq)
        self.risk.maybe_rearm()
        return eq

    def run(self, d: pd.DataFrame) -> pd.Series:
        """Backtest entry point: step every bar, collect the equity curve.

        Live consumers must drive ``step()`` directly (see live.py); calling
        ``run()`` on a strategy that has already stepped part of the same
        frame is a misuse (it would re-step from bar 0)."""
        b = self._bar_seconds(d)
        equity_curve = []
        for i in range(len(d)):
            equity_curve.append(self.step(d, i))
        equity = pd.Series(equity_curve, index=d.index, name="equity")
        return equity
