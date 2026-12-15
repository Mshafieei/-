"""LiveSignalEngine: the bridge from the research engine to a live scalping
engine (merged from vacuum_edge v0.5.0's adapter, rebuilt for VRC).

The backtester runs ``VRScalper.run()`` over a finished frame; a live engine
needs the same decisions one event at a time.  This module is a thin,
stateful wrapper that:

  * buffers rolling quote / trade / L2 history (``on_quote / on_trade / on_l2``),
  * on each poll rebuilds the decision frame EXACTLY like the backtest path
    (same ``build_decision_frame`` — same features, validity, regime, state
    machine, score, calibration, utility, barrier columns),
  * only ever evaluates **completed** bars — a partial bar in live would
    differ from the same bar in a replay and silently break parity,
  * advances the SAME ``VRScalper.step()`` the backtester advances, so a
    decision taken on bar ``t`` becomes a pending order and fills at the
    then-prevailing prices of bar ``t + lag`` — the honest latency model,
    identical in backtest and live (parity by construction, verified by
    ``test_live_parity_with_backtest``),
  * returns a ``Decision`` the host engine can execute or log,
  * lets the host report the ACTUAL fills: ``report_fill`` (entry) and
    ``report_exit`` (any exchange-side exit — e.g. a resting stop touched
    intrabar), so the internal position tracks reality instead of theory,
  * supports an operator kill switch: ``force_exit(ts, reason, fee_bps,
    slippage_bps)`` — flatten now, with operator-set exit fee / slippage
    overrides (carried over from vacuum_edge v0.5.0),
  * exposes a ``state()`` snapshot for dashboards.

Wiring (Bitunix or any exchange):

    from vrc_scalp import EdgeConfig, RiskConfig, LiveSignalEngine

    eng = LiveSignalEngine(EdgeConfig(), RiskConfig(), tick=0.1)
    # feed the websocket book + trade streams (ts: epoch ms or Timestamp)
    eng.on_quote(ts, bid, ask, bid_size, ask_size)   # every book update
    eng.on_trade(ts, price, size, side)              # every fill, side=+1 buy
    eng.on_l2(ts, [("bid", p, s), ...])              # optional, book levels
    dec = eng.poll(ts)                               # ~1/s or every event
    if dec and dec.action == "enter_long":           # your executor:
        ...send the market order, place the stop at the reported level...
        eng.report_fill(ts, actual_fill_price)       # keep accounting real
    # when the exchange reports the stop filled intrabar:
    eng.report_exit(ts, actual_exit_price, "exchange_stop")

v1.4.0 (LIVE-DOCTOR edition — realdata/out/LIVE_DOCTOR.md):

  * BRACKET AUTHORITY = HOST (F-11/F-12): by default the engine does NOT
    close positions internally on bar-close bracket checks — the host
    paper book owns stop/TP fills and reports them via ``report_exit``.
    A stale-host guard force-closes at the level (reason
    ``stop_loss_stale_host`` / ``take_profit_stale_host``) if a bracket
    level traded through and no report arrived within 2 completed bars,
    so engine state can never wedge.  Set ``bracket_authority="engine"``
    to restore the v1.3.0 behaviour (the engine fills its own brackets —
    used by the backtest parity test).
  * Pending maker entries fill on EVERY quote (F-02/F-03): a resting
    post-only fills the moment the quote trades through its placed price
    (side>0: ask <= placed_px; side<0: bid >= placed_px), at placed_px
    with the maker fee — the fill audit carries the placed_px.
    Expire/cancel logic is unchanged (bar-close evaluated).
  * ``export_state`` / ``import_state`` (F-06/F-07): equity, consecutive
    losses, peak/day-start equity, halts (+ dates), kill counters, the
    calibrator markout ring (last 500 samples) and the depth EWMA survive
    restarts; a daily-loss halt auto-clears on a new UTC day at import.
  * Gate-rejection visibility (F-09): every stand-down is in
    ``strategy.decisions`` (bounded ring of 2000) for host histograms.
  * The participation cap sizes against the depth EWMA (F-13).

Honesty notes:
  * The internal paper accounting fills at the theoretical executable price
    (worse side of the book + slippage, latency = pending orders).  Real
    fills differ; ``report_fill`` / ``report_exit`` replace them with reality.
  * Sub-bar stop execution belongs to the exchange (resting stop).  This
    loop evaluates stops once per completed bar exactly like the backtest;
    an intrabar exchange stop should be reported via ``report_exit``.
  * Late-arriving events (a trade landing in an already-stepped bar) are a
    live-only parity hazard: the decision already made is *not* re-made; the
    corrected feature only affects later bars.
  * The rolling buffer restarts the state machine / calibrator each rebuild:
    keep ``history_seconds`` >= the largest pipeline window (state
    transition window 600, calibration window 300 + horizon 30, score stats
    300, regime 300) plus warm-up; the default 3600 s satisfies all of them.
    With a buffer that short-changes a window, features near the buffer
    start are computed from less history than a full replay — the parity
    test uses a full-session buffer and is exact.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import math

import numpy as np
import pandas as pd

from .config import EdgeConfig, RiskConfig
from .pipeline import build_decision_frame
from .strategy import VRScalper


def _to_ts(x) -> pd.Timestamp:
    """Accept pd.Timestamp / datetime / epoch-ms / epoch-s and return UTC."""
    if isinstance(x, pd.Timestamp):
        return x if x.tzinfo else x.tz_localize("UTC")
    if isinstance(x, datetime):
        return pd.Timestamp(x if x.tzinfo else x.replace(tzinfo=timezone.utc))
    if isinstance(x, (int, float)):  # epoch: ms if huge, else seconds
        return pd.Timestamp(x / (1000.0 if x > 1e11 else 1.0), unit="s", tz="UTC")
    return pd.Timestamp(pd.to_datetime(x, utc=True))


def _utc_date(x) -> str:
    """UTC calendar date (ISO) of a ts-able thing — for state export."""
    return _to_ts(x).floor("D").date().isoformat()


@dataclass
class Decision:
    ts: pd.Timestamp
    action: str            # no_trade | enter_long | enter_short | exit | warmup | halted
    reason: str
    side: int = 0
    price: float | None = None
    size_usd: float = 0.0
    stop_bps: float = 0.0
    tp_bps: float = 0.0
    score: float = 0.0
    z: float = 0.0
    confidence: float = 0.0
    pnl_usd: float | None = None
    equity: float | None = None
    p_stop: float | None = None
    p_win: float | None = None
    # v1.6.0 (AUTOPSY_v160 A-6): the ADMISSION-time calibrated expected move
    # (bps) for entry decisions — carried from the order's meta, not sampled
    # from a later bar.
    e_move_bps: float | None = None
    warmup_seconds_left: float | None = None


@dataclass
class LiveSignalEngine:
    edge_cfg: EdgeConfig = field(default_factory=EdgeConfig)
    risk_cfg: RiskConfig = field(default_factory=RiskConfig)
    tick: float = 0.01
    history_seconds: float = 3600.0   # rolling buffer >= all pipeline windows
    # v1.4.0 (doctor F-11/F-12): "host" (default) — the host paper book
    # owns stop/TP fills and reports them via report_exit; the engine only
    # runs the stale-host guard (force-close at the level after 2 silent
    # completed bars).  "engine" — the engine fills its own brackets
    # intrabar exactly like the backtest (backtest parity runs).
    bracket_authority: str = "host"

    def __post_init__(self):
        self.ec = self.edge_cfg
        self.rc = self.risk_cfg
        self.strategy = VRScalper(self.ec, self.rc,
                                  bracket_authority=self.bracket_authority)
        self._quotes: list[dict] = []
        self._trades: list[dict] = []
        self._l2: list[dict] = []
        self._last_quote: dict | None = None     # newest quote (mark fallback)
        self._stepped_ts: pd.Timestamp | None = None   # last bar label stepped
        self._last_decisions = 0
        # v2.0.0 (AUDIT-4b F1): the fs-merge tape instruments the host's
        # admission gates read via ic_state()/flow_state() — these were the
        # v1.9.3 FS-MERGE engine-side wrappers lost in the 2026-12-08
        # restore; without them the host crashes on the first entry
        # candidate (AttributeError -> phantom-ledger disease) and the
        # F-1/F-2/F-3 gates + markout journal stay dead code.
        from .fs_merge import FlowTape, HawkesIntensity, SignalIC  # noqa: E402
        self._fs_flowtape = FlowTape()
        self._fs_hawkes = HawkesIntensity()
        self._fs_signal_ic = SignalIC(
            horizon_bars=max(15, int(30 / max(self.ec.bar_seconds, 0.1))),
            cadence_bars=max(5, int(15 / max(self.ec.bar_seconds, 0.1))),
            window=120, min_pairs=30, min_r=0.03,
            min_abs_pred=0.30, cold_sigma=10.0, t_ref=2.0)
        # v1.4.0 fix (found live): PERSISTENT, trim-proof reporting cursors.
        # Decisions are appended OUTSIDE poll() too (the on_quote maker-fill
        # path); n0 = len(decisions) captured at poll start SKIPPED those,
        # so the host never saw entries the engine had already filled.
        # _reported_seq counts appends ever; the trim-aware slice maps it
        # back onto the bounded (capped-2000) decisions list.
        self._reported_seq = 0
        self._reported_trade_idx = 0
        self._cached_frame: pd.DataFrame | None = None
        self._frame_upto: pd.Timestamp | None = None
        # v1.4.0 (F-06/F-07): restart-safe engine state
        #   _halt_utc_date   when the current halt latched (observed here)
        #   _cal_ring        realized (ts, pred_bps, real_bps) markout samples
        #                    (exported; capped at the last 500)
        #   _cal_warm        the IMPORTED samples that re-seed the calibrator
        #   _cal_next_ts     oldest sample ts not yet harvested
        self._halt_utc_date: str | None = None
        self._cal_ring: list[tuple] = []
        self._cal_warm: list[tuple] | None = None
        self._cal_next_ts: pd.Timestamp | None = None
        # v1.5.0 (autopsy R-3): live stop-statistics feedback — the host
        # runner widens the adaptive-bracket stop floor when the venue's
        # realized stop rate says the stop sits inside the noise band.
        # Persisted through export/import; clamped [1.0, 4.0]; only ever
        # widens above the validated default floor.
        self._stop_floor_mult: float = 1.0
        # warm-up estimate for the dashboard: the largest pipeline window
        self._warmup_need = max(self.ec.regime_window,
                                self.ec.vol_window,
                                self.ec.state_transition_window,
                                self.ec.cal_window * self.ec.bar_seconds,
                                300.0) + 30.0 * self.ec.bar_seconds

    # ------------------------------------------------------------ v1.5.0 api
    def set_stop_floor_mult(self, m: float) -> float:
        """Live stop-statistics feedback (autopsy R-3): widen the adaptive
        bracket's stop floor.  Clamped to [1.0, 4.0] — the controller can
        only ever WIDEN the floor above the validated default (1.0 = the
        v1.4.0 behavior).  Returns the applied multiplier.  Existing open
        positions are untouched: each position carries the bracket it was
        admitted with (per-position, v1.2.0 semantics)."""
        try:
            v = float(m)
        except (TypeError, ValueError):
            return self._stop_floor_mult
        if not np.isfinite(v):
            return self._stop_floor_mult
        self._stop_floor_mult = round(min(max(v, 1.0), 4.0), 6)
        return self._stop_floor_mult

    def seed_race_oracle(self, rows: list) -> int:
        """v1.7.0 (AUTOPSY_v170 F3): seed the EV oracle's ring from the
        HOST's durable trade rows (dicts with reason / p_win_entry /
        net_bps / side / exit_ts — e.g. the paper-live runner's weakness
        rows read from the trades CSV).  A restart without this forgets
        every realized model-vs-reality outcome and re-bleeds while the
        ring re-warms.  Returns the number of records seeded."""
        return self.strategy.seed_race_ring(rows)

    def set_entry_standdown(self, seconds: float) -> None:
        """v1.8.0 (AUTOPSY_v180 E-4): park the ENTRY path for ``seconds``
        (wall clock).  The strategy rejects every entry candidate during
        the window with reason "standdown" (audited like every gate).

        The live evidence: 99% of the session's loss happened inside losing
        streaks >= 5 while the runner-side cooldowns (30-60 s) only paused
        the PAPER book — the engine kept entering internally (virtual
        trades) and the cadence barely slowed.  This latch stops the entry
        path INSIDE the engine: no candidates, no pending orders, no
        virtual fills.  The host runner arms it after escalating stop
        streaks (3 -> 300 s, 5 -> 600 s, 7+ -> 900 s)."""
        if seconds is None or not np.isfinite(float(seconds)) \
                or float(seconds) <= 0:
            return
        now = pd.Timestamp.now(tz="UTC")
        until = now + pd.Timedelta(seconds=float(seconds))
        if self.strategy.standdown_until is None \
                or until > self.strategy.standdown_until:
            self.strategy.standdown_until = until

    # ------------------------------------------------------------ v2.0.0 api
    def ic_state(self) -> dict:
        """v2.0.0 (AUDIT-4b F1): honest-IC verdict snapshot for the host's
        admission gates (F-1 ic_block veto + evidence_mult sizing)."""
        try:
            return self._fs_signal_ic.snapshot()
        except Exception:                                    # noqa: BLE001
            return {}

    def flow_state(self) -> dict:
        """v2.0.0 (AUDIT-4b F1): measured taker-flow state for the host's
        admission gates (F-2 ti5/run/maxq vetoes + F-3 Hawkes arrival chaos)."""
        try:
            now_s = (self._last_quote["ts"].timestamp()
                     if self._last_quote is not None
                     else pd.Timestamp.now(tz="UTC").timestamp())
            out = dict(self._fs_flowtape.state(now_s))
            hk = self._fs_hawkes.state(now_s)
            out["hawkes_burst_z"] = hk.get("burst_z")
            out["hawkes_signed"] = hk.get("signed")
            return out
        except Exception:                                    # noqa: BLE001
            return {}

    def abandon_position(self, reason: str = "host_veto") -> bool:
        """v2.0.0 (AUDIT-4b F1): the host is the ONLY executor.  Every
        host-side entry veto also abandons the engine's internal
        position / pending orders so the engine's sim can never live a
        trade out the host refused (the v1.9.0 L-2 phantom-ledger fix,
        restored).  Hard drop — no trade record, no fee, no risk-state
        update: the host refused the trade entirely, neither ledger may
        see it.  Returns True when something was actually abandoned."""
        s = self.strategy
        had = (s.pos is not None) or (s.pending_entry is not None) \
            or (s.pending_exit is not None)
        try:
            if s.pending_entry is not None:
                s.pending_entry = None
            if s.pending_exit is not None:
                s.pending_exit = None
            if s.pos is not None:
                s.pos = None
            if had:
                s.decisions.append({
                    "ts": pd.Timestamp.now(tz="UTC"),
                    "action": "reject", "side": 0,
                    "reason": "abandoned", "detail": str(reason)})
            return bool(had)
        except Exception:                                    # noqa: BLE001
            return False

    # ------------------------------------------------------------ ingestion
    def on_quote(self, ts, bid: float, ask: float, bid_size: float, ask_size: float):
        t = _to_ts(ts)
        self._last_quote = {"ts": t, "bid": float(bid), "ask": float(ask),
                            "bid_size": float(bid_size), "ask_size": float(ask_size)}
        self._quotes.append(dict(self._last_quote))
        self._trim(t)
        # v1.4.0 (doctor F-02/F-03): pending maker entries fill on EVERY
        # quote, not only on bar close — the resting price trading through
        # IS the fill on the venue.
        self._maybe_fill_maker_entry(t)

    def _maybe_fill_maker_entry(self, t: pd.Timestamp) -> None:
        """v1.4.0: detect a pending maker ENTRY fill on every quote.  If the
        resting price is traded through (side>0: ask <= placed_px; side<0:
        bid >= placed_px) the order fills at placed_px with the maker fee.
        Decision latency (fill_after_ts) and the expiry window are still
        respected; expire/cancel logic stays bar-close evaluated."""
        s = self.strategy
        po = s.pending_entry
        if po is None or s.pos is not None or self.ec.entry_mode != "maker":
            return
        if t < po.fill_after_ts or t > po.expires_ts:
            return
        q = self._last_quote
        if q is None:
            return
        placed_px = float(po.meta["limit_px"])
        through = (q["ask"] <= placed_px) if po.side > 0 else (q["bid"] >= placed_px)
        if not through:
            return
        # participation re-check at fill (v1.4.0: against the depth EWMA)
        cap = s.participation_cap_usd()
        size = min(po.size_usd, cap) if np.isfinite(cap) else 0.0
        stop_dec = float(po.meta.get("stop_bps", self.ec.stop_loss_bps))
        if size * stop_dec / 1e4 < 1.0:
            s.decisions.append({"ts": t, "action": "cancel_entry",
                                "side": po.side, "reason": "book_thinned"})
            s.pending_entry = None
            return
        s.fill_maker_entry(po, t, size)

    def on_trade(self, ts, price: float, size: float, side: int):
        t = _to_ts(ts)
        self._trades.append({"ts": t, "price": float(price),
                             "size": float(size), "side": int(side)})
        # v2.0.0 (AUDIT-4b F1): feed the fs-merge tape instruments from the
        # SAME prints the frame sees (taker side: +1 buy lifts the ask).
        try:
            ts_s = float(t.timestamp())
            self._fs_flowtape.add(ts_s, float(size), int(side))
            self._fs_hawkes.add(ts_s, int(side))
        except Exception:                                    # noqa: BLE001
            pass
        self._trim(ts)

    def on_l2(self, ts, rows):
        """rows: iterable of (side 'bid'/'ask', price, size)."""
        t = _to_ts(ts)
        for side, price, size in rows:
            self._l2.append({"ts": t, "side": str(side), "price": float(price),
                             "size": float(size)})
        if len(self._l2) > 40_000:
            self._l2 = self._l2[-20_000:]

    def _trim(self, ts):
        t = _to_ts(ts)
        cut = t - pd.Timedelta(seconds=self.history_seconds)
        if len(self._quotes) and self._quotes[0]["ts"] < cut:
            self._quotes = [q for q in self._quotes if q["ts"] >= cut]
        if len(self._trades) and self._trades[0]["ts"] < cut:
            self._trades = [q for q in self._trades if q["ts"] >= cut]
        if len(self._l2) and self._l2[0]["ts"] < cut:
            self._l2 = [q for q in self._l2 if q["ts"] >= cut]

    # ------------------------------------------------------------ evaluation
    def _frame(self, now: pd.Timestamp) -> pd.DataFrame | None:
        """Decision frame built ONLY from events with ts <= now (no future
        leak even if the host feeds with clock skew), same builder as the
        backtest.  Cached until now advances."""
        if self._cached_frame is not None and self._frame_upto == now:
            return self._cached_frame
        if not self._quotes:
            return None
        q = pd.DataFrame(self._quotes)
        q = q[q["ts"] <= now]
        if len(q) < 30:
            return None
        t: pd.DataFrame
        if self._trades:
            t = pd.DataFrame([r for r in self._trades if r["ts"] <= now])
        else:
            t = pd.DataFrame({
                "ts": pd.Series(dtype="datetime64[ns, UTC]"),
                "price": pd.Series(dtype=float),
                "size": pd.Series(dtype=float),
                "side": pd.Series(dtype=int)})
        l2 = None
        if self._l2:
            l2 = pd.DataFrame([r for r in self._l2 if r["ts"] <= now])
        try:
            d = build_decision_frame(q, t, l2, self.ec, tick=self.tick,
                                     cal_warm_history=self._cal_warm,
                                     stop_floor_mult=self._stop_floor_mult)
        except (ValueError, KeyError):
            return None
        if d is None or d.empty:
            return None
        self._cached_frame = d
        self._frame_upto = now
        return d

    def poll(self, ts) -> Decision | None:
        """Evaluate the newest completed bar.  None = nothing new to decide."""
        now = _to_ts(ts)
        b = self.ec.bar_seconds
        s = self.strategy
        # v1.4.0 (F-06): roll the UTC day even when no bar completes (e.g. a
        # halted engine idling across midnight) so a daily-loss halt
        # auto-clears on the new day.
        if s._last_day_key is not None:
            day_key = now.floor("D")
            if day_key != s._last_day_key:
                s.risk.new_day()
                s._last_day_key = day_key
        newest_completed = now.floor(f"{b}s")
        if self._stepped_ts is not None and newest_completed <= self._stepped_ts:
            return None

        d = self._frame(now)
        if d is None or len(d) < 2:
            first = self._quotes[0]["ts"] if self._quotes else now
            left = max(0.0, self._warmup_need - (now - first).total_seconds())
            return Decision(now, "warmup", "insufficient_history",
                            warmup_seconds_left=left)

        # bars strictly after the last stepped bar, capped at the frame
        start = 0 if self._stepped_ts is None else \
            int(d.index.searchsorted(self._stepped_ts, side="right"))
        target = int(d.index.searchsorted(newest_completed, side="right")) - 1
        if target < start:
            return None

        n0_seq = self._reported_seq          # v1.4.0 fix: PERSISTENT,
        # trim-proof cursor — decisions appended OUTSIDE poll (the on_quote
        # maker-fill and bracket paths) must surface at the NEXT poll;
        # n0 = len(decisions) at poll start SKIPPED them (found live: the
        # engine entered 3x, the paper host saw none of it, and the
        # stale-host guard force-closed positions the host never held).
        dl = self.strategy.decisions
        trimmed = getattr(dl, "n_appends", len(dl)) - len(dl)
        n0 = max(0, n0_seq - trimmed)
        t0 = self._reported_trade_idx
        for i in range(start, target + 1):
            self.strategy.step(d, i)
        self._stepped_ts = d.index[target]
        # v1.4.0 (F-07): harvest newly-realized markout samples into the
        # exportable ring (they re-seed the calibrator after a restart)
        self._harvest_cal_history(d, target)
        # v2.0.0 (AUDIT-4b F1): honest-IC measurement on the stepped bar —
        # schedule the composite z at cadence slots, realize the horizon,
        # so ic_state() can veto/scale host admissions on MEASURED evidence.
        try:
            _row_t = d.iloc[target]
            _ts_s = float(d.index[target].timestamp())
            _score = _row_t.get("score_z", _row_t.get("raw_score", np.nan))
            _sigma_h = _row_t.get("rv_bps", np.nan)
            if np.isfinite(_sigma_h) and _sigma_h > 1e-9:
                _sigma_h = float(_sigma_h) * math.sqrt(
                    float(self._fs_signal_ic.horizon_bars))
                _mid = _row_t.get("mid", np.nan)
                if np.isfinite(_mid) and _mid > 0:
                    self._fs_signal_ic.schedule(
                        _ts_s, float(_score) if np.isfinite(_score) else 0.0,
                        float(_mid), _sigma_h,
                        cadence_slot=int(target % self._fs_signal_ic.cadence_bars))
            _quotes = self._quotes

            def _mid_at(ts_s):
                # last quote at or before ts_s (quotes buffer is ordered)
                lo, hi, ans = 0, len(_quotes) - 1, None
                while lo <= hi:
                    m = (lo + hi) // 2
                    qt = _quotes[m]["ts"].timestamp()
                    if qt <= ts_s:
                        ans = _quotes[m]; lo = m + 1
                    else:
                        hi = m - 1
                if ans is None:
                    return None
                q = ans
                return float((q["bid"] + q["ask"]) / 2.0) \
                    if q.get("bid") and q.get("ask") else None

            self._fs_signal_ic.realize(_ts_s, _mid_at)
        except Exception:                                    # noqa: BLE001
            pass
        # v1.4.0 (F-06): observe halt latching for the export (halt_utc_date)
        rs = self.strategy.risk.state
        if rs.halted and self._halt_utc_date is None:
            self._halt_utc_date = _utc_date(now)
        elif not rs.halted:
            self._halt_utc_date = None
        new = dl[n0:]
        self._reported_seq = max(getattr(dl, "n_appends", len(dl)),
                                 self._reported_seq)
        self._reported_trade_idx = len(self.strategy.trades)

        # Map the stepped bars' decisions to ONE actionable Decision that
        # reflects the CURRENT state: walk the decisions in order, remember
        # the most recent actionable event (exit or entry fill).  A catch-up
        # can legally contain exit -> re-entry; reporting only the first
        # exit would hide the new position from the host.
        row = d.iloc[target]
        actionable = None            # (kind, payload, decision)
        t_idx = t0
        for dec in new:
            act = dec.get("action")
            if act == "exit":
                # exits append one trade record each, in decision order
                actionable = ("exit", self.strategy.trades[t_idx]
                              if t_idx < len(self.strategy.trades) else None, dec)
                t_idx += 1
            elif act == "fill_entry":
                actionable = ("fill", dec, dec)
        if actionable is not None:
            kind, rec, dec = actionable
            if kind == "exit" and rec is not None:
                return Decision(now, "exit", str(rec["reason"]),
                                side=int(rec["side"]),
                                price=float(rec["exit_price"]),
                                size_usd=float(rec["size_usd"]),
                                stop_bps=float(rec.get("stop_bps",
                                                       self.ec.stop_loss_bps)),
                                tp_bps=float(rec.get("tp_bps",
                                                     self.ec.take_profit_bps)),
                                score=float(rec.get("utility_entry", 0.0) or 0.0),
                                pnl_usd=float(rec["pnl_usd"]),
                                equity=float(self.strategy.risk.state.equity))
            if kind == "fill":
                bar_ts = dec["ts"]
                frow = d.loc[bar_ts] if bar_ts in d.index else row
                # v1.2.0 review fix: report the ADMISSION-time odds (the
                # position carries them), not the fill-bar values — a host
                # logging Decision.p_win/p_stop as "entry odds" must see the
                # numbers the gates actually admitted the trade on
                pos = self.strategy.pos
                p_stop = float(pos.p_stop_entry) if pos is not None else np.nan
                p_win = float(pos.p_win_entry) if pos is not None else np.nan
                # the bracket the JUST-FILLED position carries (v1.2.0:
                # adaptive, per-position — never the stale config constants)
                stop_bps = float(pos.stop_bps) if pos is not None \
                    else float(self.ec.stop_loss_bps)
                tp_bps = float(pos.tp_bps) if pos is not None \
                    else float(self.ec.take_profit_bps)
                # v1.6.0 (AUTOPSY_v160 A-6): log the ADMISSION-time signal
                # snapshot carried by the fill_entry decision (the order's
                # meta), NOT the fill-bar raw_score — the fill bar is a
                # different bar and made entries look anti-aligned with
                # their own signal in the audit trail.
                adm = {k: dec.get(k) for k in
                       ("score", "e_move", "u", "p_win", "p_stop")}
                adm_score = adm.get("score")
                return Decision(
                    now, "enter_long" if dec["side"] > 0 else "enter_short",
                    "edge_signal", side=int(dec["side"]),
                    price=float(dec["price"]), size_usd=float(dec["size"]),
                    stop_bps=stop_bps,
                    tp_bps=tp_bps,
                    score=(float(adm_score)
                           if adm_score is not None
                           and np.isfinite(float(adm_score))
                           else (float(frow.get("raw_score", np.nan))
                                 if hasattr(frow, "get") else 0.0)),
                    confidence=float(frow.get("confidence", 0.0))
                        if hasattr(frow, "get") else 0.0,
                    equity=self._equity_mtm(frow),
                    e_move_bps=(float(adm["e_move"])
                                if adm.get("e_move") is not None
                                and np.isfinite(float(adm.get("e_move")))
                                else None),
                    p_stop=p_stop if np.isfinite(p_stop) else None,
                    p_win=p_win if np.isfinite(p_win) else None)

        # nothing actionable this bar: report holding / idle state
        if self.strategy.pos is not None:
            return Decision(now, "no_trade", "holding",
                            side=self.strategy.pos.side,
                            score=float(row.get("raw_score", 0.0)),
                            equity=self._equity_mtm(row))
        return Decision(now, "no_trade", "idle",
                        equity=float(self.strategy.risk.state.equity))

    def _equity_mtm(self, row) -> float:
        s = self.strategy
        eq = s.risk.state.equity
        if s.pos is not None and np.isfinite(row.get("mid", np.nan)):
            half = row["spread"] / 2.0
            slip = row["mid"] * s.ec.slippage_bps / 1e4
            mark = row["mid"] - s.pos.side * (half + slip)
            unreal = s.pos.side * (mark / s.pos.entry_price - 1.0) * 1e4
            eq += s.pos.size_usd * (unreal - s.ec.taker_fee_bps) / 1e4
        return float(eq)

    # ------------------------------------------------------------ operator api
    def report_fill(self, ts, price: float):
        """Call right after an entry decision was executed by the host engine:
        replaces the theoretical entry price with the actual fill so all
        subsequent stop/TP/PnL accounting tracks reality."""
        p = self.strategy.pos
        if p is not None:
            p.entry_price = float(price)
            p.entry_ts = _to_ts(ts)

    def report_exit(self, ts, price: float, reason: str = "exchange_stop"):
        """Report an ACTUAL exchange-side exit (e.g. the resting stop filled
        intrabar — something the bar-close loop cannot see).  Closes the
        internal position at the real fill price; fees still apply (they are
        real), slippage does not (it is already inside the fill price).

        This is the fix for a weakness the v0.5.0 adapter shipped with: there
        the exchange stop could fire intrabar and the adapter would keep a
        phantom position open until the bar closed.

        v1.4.0: the exit-leg FEE is inferred from the reason — in maker-TP
        mode a reported take-profit filled at the RESTING limit, so it pays
        the maker fee; every other exit stays taker.  The stale-host latch
        clears with the position."""
        s = self.strategy
        if s.pos is None:
            return None
        ts_bar = _to_ts(ts)
        exit_px = float(price)
        b = self.ec.bar_seconds
        rsn = str(reason)
        # v1.2.0: report the bracket THIS position actually carried
        # (adaptive brackets make stop/tp per-position, not config constants)
        stop_bps = float(s.pos.stop_bps)
        tp_bps = float(s.pos.tp_bps)
        # v1.4.0: maker fee for host-reported TP fills in maker-TP mode
        exit_fee = None
        if self.ec.exit_tp_mode == "maker" \
                and ("take_profit" in rsn.lower() or rsn.lower() == "tp"):
            exit_fee = self.ec.maker_fee_bps
        s.pending_exit = None
        rec = s._close_position(ts_bar, exit_px, rsn, b, exit_fee_bps=exit_fee)
        return Decision(ts_bar, "exit", str(rec["reason"]), side=rec["side"],
                        price=exit_px, size_usd=float(rec["size_usd"]),
                        stop_bps=stop_bps,
                        tp_bps=tp_bps,
                        pnl_usd=float(rec["pnl_usd"]),
                        equity=float(s.risk.state.equity))

    def force_exit(self, ts, reason: str = "operator",
                   fee_bps: float | None = None,
                   slippage_bps: float | None = None) -> Decision | None:
        """Operator kill switch: flatten at the last executable mark, with
        optional operator-set exit fee / slippage (bps) — carried over from
        vacuum_edge v0.5.0.  ``fee_bps`` replaces the exit-leg taker fee;
        ``slippage_bps`` replaces the exit-leg slippage model.  Entry leg
        keeps the configured taker fee."""
        s = self.strategy
        if s.pos is None:
            return None
        now = _to_ts(ts)
        mid, spread, b = self._last_mid_spread()
        if mid is None:
            return None
        p = s.pos
        fee = s.ec.taker_fee_bps if fee_bps is None else max(0.0, float(fee_bps))
        slip = s.ec.slippage_bps if slippage_bps is None \
            else max(0.0, float(slippage_bps))
        exit_px = mid - p.side * (spread / 2.0 + mid * slip / 1e4)
        gross = p.side * (exit_px / p.entry_price - 1.0) * 1e4
        # entry fee = the fee the entry leg actually paid (maker in maker
        # mode); exit fee = operator override or configured taker (v1.3.0)
        net = gross - p.entry_fee_bps - fee
        pnl = p.size_usd * net / 1e4
        rec = {
            "entry_ts": p.entry_ts, "exit_ts": now, "side": p.side,
            "entry_price": p.entry_price, "exit_price": exit_px,
            "size_usd": p.size_usd, "gross_bps": gross, "net_bps": net,
            "pnl_usd": pnl, "reason": reason, "mfe_bps": p.mfe_bps,
            "bars_held": (now - p.entry_ts).total_seconds() / b,
            "utility_entry": p.utility_entry, "lcb_entry": p.lcb_entry,
            "e_move_entry": p.e_move_entry, "state_entry": p.state_entry,
            "stop_bps": p.stop_bps, "tp_bps": p.tp_bps,
            "p_win_entry": p.p_win_entry, "ts_decided": p.decided_ts,
            "entry_fee_bps": p.entry_fee_bps, "entry_mode": p.entry_mode,
            "exit_fee_bps": fee,
            "operator": True,
        }
        s.trades.append(rec)
        s.risk.on_trade_close(pnl)
        s.pos = None
        s.pending_entry = None
        s.pending_exit = None
        s.last_exit_ts = now
        s.decisions.append({"ts": now, "action": "exit", "side": rec["side"],
                            "reason": reason, "pnl_usd": pnl, "operator": True})
        return Decision(now, "exit", reason, side=rec["side"],
                        price=float(exit_px), size_usd=float(rec["size_usd"]),
                        stop_bps=float(rec["stop_bps"]),
                        tp_bps=float(rec["tp_bps"]),
                        pnl_usd=float(pnl),
                        equity=float(s.risk.state.equity))

    def _last_mid_spread(self) -> tuple[float | None, float, float]:
        """(mid, spread, bar_seconds) from the freshest quote — the honest
        executable mark when no completed bar is available yet."""
        q = self._last_quote or (self._quotes[-1] if self._quotes else None)
        if q is None:
            return None, 0.0, self.ec.bar_seconds
        mid = (q["bid"] + q["ask"]) / 2.0
        spread = q["ask"] - q["bid"]
        return float(mid), float(spread), float(self.ec.bar_seconds)

    def state(self) -> dict:
        """Dashboard snapshot: risk state, open position, buffers, calibration."""
        s = self.strategy
        r = s.risk.state
        pos = None
        if s.pos is not None:
            now = self._last_quote["ts"] if self._last_quote is not None \
                else (self._quotes[-1]["ts"] if self._quotes
                     else pd.Timestamp.now(tz="UTC"))
            # v1.4.0: position AGE (hold_s) + the confirmed-exit counters
            pos = {"side": s.pos.side, "entry_ts": str(s.pos.entry_ts),
                   "entry_price": s.pos.entry_price, "size_usd": s.pos.size_usd,
                   "stop_bps": s.pos.stop_bps, "tp_bps": s.pos.tp_bps,
                   "mfe_bps": s.pos.mfe_bps, "trail_armed": s.pos.trail_armed,
                   "hold_s": max(0.0, (now - s.pos.entry_ts).total_seconds()),
                   "invalidation_count": int(s.pos.invalidation_count),
                   "flip_count": int(s.pos.flip_count),
                   "entry_mode": s.pos.entry_mode}
        cal = {}
        if self._cached_frame is not None and len(self._cached_frame):
            last = self._cached_frame.iloc[-1]
            cal = {"cal_ratio": float(last.get("cal_ratio", np.nan)),
                   "cal_n": int(last.get("cal_n", 0)),
                   "p_stop": float(last.get("p_stop", np.nan)),
                   "p_win": float(last.get("p_win", np.nan)),
                   "br_stop_bps": float(last.get("br_stop_bps", np.nan)),
                   "br_tp_bps": float(last.get("br_tp_bps", np.nan)),
                   "state": str(last.get("state", "UNKNOWN"))}
        return {
            "equity": r.equity, "halted": r.halted, "halt_reason": r.halt_reason,
            "halt_utc_date": self._halt_utc_date,
            "consecutive_losses": r.consecutive_losses,
            "trades_this_hour": r.trades_this_hour,
            "day_start_equity": r.day_start_equity,
            "day_start_utc_date": (str(s._last_day_key.date())
                                    if s._last_day_key is not None else None),
            "position": pos,
            "pending_entry": self.strategy.pending_entry is not None,
            "pending_exit": self.strategy.pending_exit is not None,
            "n_closed_trades": len(s.trades),
            "last_stepped_bar": str(self._stepped_ts) if self._stepped_ts is not None else None,
            "bracket_authority": self.bracket_authority,
            "buffer": {"quotes": len(self._quotes), "trades": len(self._trades),
                       "l2": len(self._l2)},
            "calibration": cal,
            "depth_ewma_usd": (None if s._depth_ewma is None
                                else float(s._depth_ewma)),
            "stop_floor_mult": float(self._stop_floor_mult),
            # v1.7.0 (AUTOPSY_v170 F3): the live model-vs-reality oracle
            "race_oracle": s.race_oracle_snapshot(),
            # v1.7.0 (AUTOPSY_v170 F1): vol-lockout latch for dashboards
            "vol_lockout_until": (str(s._vol_lockout_until)
                                   if s._vol_lockout_until is not None else None),
            # v1.8.0 (AUTOPSY_v180 E-1/E-2/E-4): the admission-gate view —
            # the tape-drift / flow-confluence measures behind the current
            # candidate + the operator stand-down latch, for dashboards.
            "standdown_until": (str(s.standdown_until)
                                if s.standdown_until is not None else None),
            "tape_drift_bps": (None if not s._mid_hist else round(
                (s._mid_hist[-1][1] / s._mid_hist[0][1] - 1.0) * 1e4, 2)),
            "flow_confluence": (None if not s._flow_hist else round(
                sum(v for v in s._flow_hist[-max(1, int(
                    self.ec.flow_confluence_window)):]
                    if np.isfinite(v)) / max(1, sum(
                    1 for v in s._flow_hist[-max(1, int(
                        self.ec.flow_confluence_window)):]
                    if np.isfinite(v))), 3)),
            # v2.0.0 (AUDIT-4b F1): the measured tape views the host gates
            # read (state.json engine.flow / engine.ic were null before).
            "flow": self.flow_state(),
            "ic": self.ic_state(),
        }

    # ------------------------------------------------ v1.4.0 persistence (F-06/F-07)
    def _harvest_cal_history(self, d: pd.DataFrame, target: int) -> None:
        """v1.4.0 (F-07): append newly-realized (ts, pred, real) markout pairs
        to the exportable ring (capped at the last 500).  A sample recorded at
        bar s becomes realizable at s + cal_horizon_bars; after stepping to
        ``target`` every sample with ts <= target - H and not yet harvested is
        appended — the exact pairs the calibrator would have used, so an
        imported ring re-seeds it after a restart."""
        if d is None or not len(d) or "raw_score" not in d or "mid" not in d:
            return
        H = int(self.ec.cal_horizon_bars)
        if target - H < 0:
            return
        cutoff_ts = d.index[target - H]
        if self._cal_next_ts is None:
            # first harvest: start from the oldest frame bar (the calibrator
            # would have used everything the buffer holds)
            self._cal_next_ts = d.index[0]
        if cutoff_ts < self._cal_next_ts:
            return
        lo = int(d.index.searchsorted(self._cal_next_ts, side="left"))
        hi = int(d.index.searchsorted(cutoff_ts, side="right"))
        scale = self.ec.score_scale_bps
        for i in range(lo, hi):
            row_s = d.iloc[i]
            row_e = d.iloc[min(i + H, len(d) - 1)]
            score = float(row_s.get("raw_score", np.nan))
            m0 = float(row_s.get("mid", np.nan))
            m1 = float(row_e.get("mid", np.nan))
            if not (np.isfinite(score) and np.isfinite(m0) and np.isfinite(m1)):
                continue
            S = row_s.get("br_stop_bps", self.ec.stop_loss_bps)
            T = row_s.get("br_tp_bps", self.ec.take_profit_bps)
            try:
                pred = scale * abs(score)
                mk = float(np.sign(score) * (m1 / m0 - 1.0) * 1e4)
                real = float(np.clip(mk, -float(S), float(T))) \
                    if np.isfinite(S) and np.isfinite(T) else float("nan")
            except (TypeError, ValueError):
                continue
            if np.isfinite(real):
                self._cal_ring.append((d.index[i], pred, real))
        if len(self._cal_ring) > 500:
            self._cal_ring = self._cal_ring[-500:]
        self._cal_next_ts = cutoff_ts

    def export_state(self) -> dict:
        """v1.4.0 (doctor F-06/F-07): a JSON-serializable snapshot of the
        engine state that must survive a restart — equity / risk halts /
        kill counters (so a supervisor restart can no longer forgive a
        kill-switch or daily-loss halt), the calibrator markout ring (last
        500 samples — re-seeds the calibrator, no 30+ bar re-warm) and the
        depth EWMA.  The host persists this (e.g. the state json) and calls
        ``import_state`` after a restart."""
        s = self.strategy
        r = s.risk.state
        today = _utc_date(pd.Timestamp.now(tz="UTC"))
        day = str(s._last_day_key.date()) if s._last_day_key is not None else today
        return {
            "vrc_version": "1.5.0",
            "equity": float(r.equity),
            "equity_mtm": float(r.equity_mtm),
            "peak_equity": float(r.peak_equity),
            "day_start_equity": float(r.day_start_equity),
            "day_start_utc_date": day,
            "halted": bool(r.halted),
            "halt_reason": str(r.halt_reason),
            "halt_utc_date": (self._halt_utc_date or today) if r.halted else None,
            "consecutive_losses": int(r.consecutive_losses),
            "trades_this_hour": int(r.trades_this_hour),
            "size_mult": float(r.size_mult),
            "streak_start_equity": float(r.streak_start_equity),
            "halt_equity": float(r.halt_equity),
            "n_closed_trades": len(s.trades),
            "last_exit_utc": (str(s.last_exit_ts) if s.last_exit_ts is not None
                               else None),
            "depth_ewma_usd": (None if s._depth_ewma is None
                               else float(s._depth_ewma)),
            "stop_floor_mult": float(self._stop_floor_mult),
            # v2.0.0 (AUDIT-4b F1): the honest-IC pair ring survives restarts
            "ic_pairs": self._fs_signal_ic.export(),
            "race_oracle": s.race_oracle_snapshot(),
            "cal_history": [[str(t0), float(p0), float(x0)]
                            for (t0, p0, x0) in self._cal_ring][-500:],
            # v1.7.0 (AUTOPSY_v170 F3): the oracle ring survives restarts —
            # a wedge of consecutive losses must not be forgiven by a
            # sandbox reap.  (ts, is_tp, p_win_model | None, net_bps, side)
            "race_ring": [[str(r[0]), bool(r[1]),
                           (None if r[2] is None else float(r[2])),
                           float(r[3]), int(r[4])]
                          for r in s._race_ring][-200:],
            # v1.8.0 (AUTOPSY_v180 E-2/E-4): the cadence clock + the operator
            # stand-down latch survive restarts (a sandbox reap must not
            # forgive a 10-minute cooldown mid-chain).
            "last_fill_utc": (str(s._last_fill_ts)
                              if s._last_fill_ts is not None else None),
            "standdown_until": (str(s.standdown_until)
                                 if s.standdown_until is not None else None),
        }

    def import_state(self, d: dict | None) -> None:
        """v1.4.0: restore the state captured by ``export_state`` after a
        restart.  A daily-loss halt AUTO-CLEARS on a new UTC day (the import
        runs risk.new_day() when the saved state is from a previous day);
        structural halts (max drawdown) and the consecutive-loss kill switch
        keep their v1.2.0 semantics (re-open at half size at the day
        boundary).  Also re-seeds the calibrator ring and the depth EWMA."""
        if not isinstance(d, dict) or not d:
            return
        s = self.strategy
        st = s.risk.state

        def _f(k, default):
            try:
                v = float(d.get(k, default))
                return v if np.isfinite(v) else default
            except (TypeError, ValueError):
                return default

        st.equity = _f("equity", st.equity)
        st.equity_mtm = _f("equity_mtm", st.equity)
        st.peak_equity = max(_f("peak_equity", st.equity), st.equity)
        st.day_start_equity = _f("day_start_equity", st.equity)
        st.consecutive_losses = int(_f("consecutive_losses", 0))
        st.trades_this_hour = int(_f("trades_this_hour", 0))
        st.size_mult = _f("size_mult", 1.0)
        st.streak_start_equity = _f("streak_start_equity", st.equity)
        st.halt_equity = _f("halt_equity", 0.0)
        if bool(d.get("halted", False)):
            st.halted = True
            st.halt_reason = str(d.get("halt_reason", "halted"))
            self._halt_utc_date = d.get("halt_utc_date") or _utc_date(
                pd.Timestamp.now(tz="UTC"))
        else:
            st.halted = False
            st.halt_reason = ""
            self._halt_utc_date = None
        # last exit ts (cooldown continuity)
        if d.get("last_exit_utc"):
            try:
                s.last_exit_ts = _to_ts(d["last_exit_utc"])
            except Exception:
                pass
        # depth EWMA (F-13)
        if d.get("depth_ewma_usd") is not None:
            try:
                ew = float(d["depth_ewma_usd"])
                if np.isfinite(ew) and ew > 0:
                    s._depth_ewma = ew
            except (TypeError, ValueError):
                pass
        # v1.5.0 (autopsy R-3): bracket feedback multiplier survives restarts
        try:
            m = float(d.get("stop_floor_mult", 1.0))
            if np.isfinite(m) and m >= 1.0:
                self._stop_floor_mult = min(m, 4.0)
        except (TypeError, ValueError):
            pass
        # v2.0.0 (AUDIT-4b F1): the honest-IC pair ring survives restarts
        try:
            if d.get("ic_pairs"):
                self._fs_signal_ic.import_state({"pairs": d["ic_pairs"]})
        except Exception:                                    # noqa: BLE001
            pass
        # v1.7.0 (AUTOPSY_v170 F3): the oracle ring survives restarts (the
        # host may additionally re-seed it from the durable trades CSV —
        # whichever carries more realized evidence wins in the runner)
        ring = []
        for r in (d.get("race_ring") or [])[-200:]:
            try:
                t0 = _to_ts(r[0])
                is_tp = bool(r[1])
                pw = None if r[2] is None else float(r[2])
                net = float(r[3])
                side = int(r[4])
                if np.isfinite(net) and side in (-1, 1):
                    ring.append((t0, is_tp, pw, net, side))
            except (TypeError, ValueError, IndexError):
                continue
        if ring:
            s._race_ring = ring
        # v1.8.0 (E-2/E-4): cadence clock + stand-down latch across restarts
        if d.get("last_fill_utc"):
            try:
                s._last_fill_ts = _to_ts(d["last_fill_utc"])
            except Exception:
                pass
        if d.get("standdown_until"):
            try:
                until = _to_ts(d["standdown_until"])
                if until > pd.Timestamp.now(tz="UTC"):
                    s.standdown_until = until
            except Exception:
                pass
        # calibrator markout ring (F-07): restore + re-seed the frame build
        ring = []
        for row in (d.get("cal_history") or [])[-500:]:
            try:
                t0, p0, x0 = row[0], float(row[1]), float(row[2])
                if np.isfinite(p0) and np.isfinite(x0):
                    ring.append((_to_ts(t0), p0, x0))
            except (TypeError, ValueError, IndexError):
                continue
        self._cal_ring = ring
        self._cal_warm = [(p0, x0) for (_, p0, x0) in ring] or None
        self._cal_next_ts = ring[-1][0] if ring else None
        # day boundary: a saved state from a PREVIOUS UTC day rolls the day —
        # daily-loss halts auto-clear, consecutive-loss re-opens at half
        # size, max-drawdown halts persist (risk.new_day semantics).
        saved_day = d.get("day_start_utc_date")
        if saved_day:
            try:
                saved_day_ts = _to_ts(saved_day)
            except Exception:
                saved_day_ts = None
            if saved_day_ts is not None and \
                    saved_day_ts.floor("D") < pd.Timestamp.now(tz="UTC").floor("D"):
                s.risk.new_day()
        # keep the strategy's day key on TODAY so step()/poll() do not
        # double-roll the day
        s._last_day_key = pd.Timestamp.now(tz="UTC").floor("D")
