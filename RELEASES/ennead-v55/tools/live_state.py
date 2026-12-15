"""ENNEAD live state — the dashboard snapshot schema and builder.

One JSON file (``ennead/live/state.json``) is the SINGLE contract between
the dry-live supervisor (Python) and the web dashboard (Next.js). It is
written atomically (tmp + rename) and always complete — the dashboard can
poll it freely and render everything from it.

The per-symbol snapshot is built INSIDE the engine's own thread (right
after a bar finished processing — see run_live.py's feed wrapper), so bot
internals are read race-free. The aggregate is folded by the writer
thread from the per-symbol dicts (plain dict reads under a lock).

v5.3: the persist block gains two optional, key-gated members —
``fovea`` (F1, the ScaleLearner state while fovea.scale_persist is
armed) and ``immune`` (I2, cumulative alert/triage tallies while
immune.persist_tallies is armed). Both are None (absent semantics) with
the keys off, so the v5.2 contract is unchanged by default.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from ..core.events import TOPICS
from ..core.types import LONG, now_ms

__all__ = ["BOT_ROSTER", "SIGNAL_TOPICS", "symbol_snapshot", "aggregate_snapshot", "empty_state"]

#: Static identity of the eleven bots (the dashboard renders these cards).
BOT_ROSTER: List[Dict[str, Any]] = [
    {"id": "fovea", "fa": "فووِیا", "en": "Fovea",
     "role": "هسته‌ی تشخیص v2.1 — هسته‌ی سیگنال VRC با وزن‌دهی تطبیقی به شاهدها",
     "principle": "انتقال-پاسخ × جذب × ادامه‌داری — هر شاهد فقط تا وقتی پرداخت می‌شود"},
    {"id": "assayer", "fa": "کیمیاگر", "en": "Assayer",
     "role": "عضو دهم — قیمت‌گذاریِ اطلاعات پیش از خرج پول: بازگشتِ سرمایه‌ی اطلاعات",
     "principle": "پرخوری وقتی بازار می‌پردازد، ناشتایی وقتی نشت می‌کند"},
    {"id": "trigger", "fa": "تریگر", "en": "Trigger",
     "role": "میلِ ورود — گیت اشمیت دوآستانه‌ای با مهماتِ فاسدشدنی",
     "principle": "آتش فقط با عبور از آستانه‌ی بالا"},
    {"id": "echo", "fa": "اکو", "en": "Echo",
     "role": "میلِ خروج — خروج وقتی «دلیل» می‌میرد، نه وقتی عدد می‌خورد",
     "principle": "میرایش اطلاعات، نه سطحِ قیمت"},
    {"id": "breath", "fa": "نفس", "en": "Breath",
     "role": "براکت SL/TP از نفسِ خودِ بازار + راچتِ فقط‌تنگ‌شونده",
     "principle": "دَم صدک ۹۷، بازدم صدک ۸۰"},
    {"id": "gatekeeper", "fa": "نگهبان", "en": "Gatekeeper",
     "role": "ماشین حالتِ پوزیشن — قانون دوکلید؛ تنها لمس‌کننده‌ی پول",
     "principle": "پیشنهادِ تازه + برنامه‌ی ریسک"},
    {"id": "coroner", "fa": "پزشک قانونی", "en": "Coroner",
     "role": "کالبدشکافی ضررها — گواهی علت مرگ + هشدار پواسون",
     "principle": "نشتیِ بیش از شانس = باگِ ساختاری"},
    {"id": "immune", "fa": "ایمنی", "en": "Immune",
     "role": "گشت‌زنی سلامت، کاتالوگ پاتوژن/آنتی‌بادی، حافظه‌ی واکسیناسیون",
     "principle": "بیماریِ تکراری = تریاژ فوری"},
    {"id": "maestro", "fa": "ماسترو", "en": "Maestro",
     "role": "سیاست نشست — هالت ضرر، ضد-تیلت، مرجع پچِ زنده",
     "principle": "پچ همان لحظه زنده می‌شود"},
    {"id": "scribe", "fa": "کاتب", "en": "Scribe",
     "role": "حافظه — ژورنال فقط-الحاق؛ دفتر همه‌چیز را اول می‌بیند",
     "principle": "هیچ‌چیز بازنویسی نمی‌شود"},
    {"id": "cortex", "fa": "کورتکس", "en": "Cortex",
     "role": "عضو یازدهم (v6.0، AGENT-CORE v2) — حسابرس مستقل ریسک/اجرا: هر معامله با پریمیتیوهای v2 دوباره قیمت‌گذاری می‌شود",
     "principle": "ناظر، هرگز بازیگر — اندازه‌گیری مجوز نیست"},
]

#: Topics surfaced in the live signals feed, with a compact projection.
_SIGNAL_PROJECTIONS: Dict[str, Any] = {
    "cortex.plan": lambda p: {
        "pid": p.get("pid"), "side": p.get("side"),
        "rho": p.get("rho"), "rho_veto": p.get("rho_veto"),
        "qty_v2": p.get("qty_v2"), "size_ratio": p.get("size_ratio"),
        "heat": p.get("heat"),
    },
    "cortex.audit": lambda p: {
        "pid": p.get("pid"), "exit_reason": p.get("exit_reason"),
        "pnl": p.get("pnl"), "pnl_r": p.get("pnl_r"),
        "day_state": p.get("day_state"), "r_overshoot": p.get("r_overshoot"),
    },
    TOPICS.FOVEA_DETECTION: lambda p: {
        "id": p.get("id"), "idx": p.get("idx"), "side": p.get("side"),
        "focus": round(float(p.get("focus", 0.0)), 4),
        "coherence": round(float(p.get("coherence", 0.0)), 4),
        "clarity": round(float(p.get("clarity", 0.0)), 4),
    },
    TOPICS.FOVEA_CONFLICT: lambda p: {"idx": p.get("idx"), "sides": p.get("sides")},
    TOPICS.ASSAYER_LENS: lambda p: {
        "idx": p.get("idx"), "value_multiplier": p.get("value_multiplier"),
        "info_payback_bps": p.get("info_payback_bps"),
        "focus_slope_bps": p.get("focus_slope_bps"),
        "trade_payback_r": p.get("trade_payback_r"),
        "verdict": p.get("verdict"), "samples": p.get("samples"),
        "probe": p.get("probe") or False,
    },
    TOPICS.TRIGGER_PROPOSAL: lambda p: {
        "idx": p.get("idx"), "side": p.get("side"),
        "desirability": round(float(p.get("desirability", 0.0)), 4),
        "detections": len(p.get("detection_ids") or []),
    },
    TOPICS.ECHO_PROPOSAL: lambda p: {
        "idx": p.get("idx"), "position_id": p.get("position_id"),
        "reason": p.get("reason"), "support": p.get("support"),
    },
    TOPICS.BREATH_BRACKETS: lambda p: {
        "idx": p.get("idx"), "position_id": p.get("position_id"),
        "side": p.get("side"), "sl": p.get("sl"), "tp": p.get("tp"),
        "migrations": p.get("migrations"), "forced": p.get("forced"),
    },
    TOPICS.BREATH_HIT: lambda p: dict(p),
    TOPICS.BREATH_ALARM: lambda p: dict(p),
    TOPICS.GATE_OPENED: lambda p: {
        "position_id": p.get("position_id"), "side": p.get("side"),
        "entry_idx": p.get("idx") or p.get("entry_idx"),
        "entry_price": p.get("entry_price"), "qty": p.get("qty"),
        "sl": (p.get("brackets") or {}).get("sl"),
        "tp": (p.get("brackets") or {}).get("tp"),
    },
    TOPICS.GATE_CLOSED: lambda p: {
        "position_id": p.get("id") or p.get("position_id"),
        "side": p.get("side"), "entry_idx": p.get("entry_idx"),
        "exit_idx": p.get("exit_idx"), "pnl": p.get("pnl"),
        "pnl_r": p.get("pnl_r"), "exit_reason": p.get("exit_reason"),
        "bars_held": (p.get("exit_detail") or {}).get("bars_held"),
    },
    TOPICS.GATE_REJECTED: lambda p: {
        "idx": p.get("idx"), "reason": p.get("reason"),
    },
    TOPICS.CORONER_COD: lambda p: dict(p),
    TOPICS.CORONER_ALERT: lambda p: dict(p),
    TOPICS.IMMUNE_ALERT: lambda p: dict(p),
    TOPICS.IMMUNE_ANTIBODY: lambda p: dict(p),
    TOPICS.MAESTRO_HALT: lambda p: dict(p),
    TOPICS.MAESTRO_RESUME: lambda p: dict(p),
    TOPICS.MAESTRO_PATCH: lambda p: dict(p),
}

SIGNAL_TOPICS: List[str] = list(_SIGNAL_PROJECTIONS.keys())

#: How many recent signals / trades / candles the snapshot carries.
N_SIGNALS = 40
N_TRADES = 14
N_CANDLES = 240


def _signals(bus: Any, n: int = N_SIGNALS) -> List[Dict[str, Any]]:
    """Merged, seq-sorted, compact projections of recent interesting events."""
    merged: List[Dict[str, Any]] = []
    for topic in SIGNAL_TOPICS:
        proj = _SIGNAL_PROJECTIONS[topic]
        for seq, ts, _topic, payload in bus.history(topic):
            try:
                body = proj(payload if isinstance(payload, dict) else {})
            except Exception:
                body = {"idx": payload.get("idx") if isinstance(payload, dict) else None}
            merged.append({"seq": seq, "ts": ts, "topic": topic, "body": body})
    merged.sort(key=lambda r: r["seq"])
    return merged[-n:]


def _position_block(engine: Any, last_close: float) -> Optional[Dict[str, Any]]:
    """Live position card: account fill + bound brackets + live uPnL."""
    pos = engine.account.position
    if pos is None:
        return None
    direction = 1.0 if pos["side"] == LONG else -1.0
    upnl = (last_close - pos["entry_price"]) * pos["qty"] * direction
    brackets: Optional[Dict[str, Any]] = None
    try:
        brackets = engine.breath.bracket_snapshot().get("active")
    except Exception:
        brackets = None
    risk_est = 0.0
    if brackets:
        risk_est = abs(pos["entry_price"] - float(brackets.get("sl", 0.0))) * pos["qty"]
    return {
        "side": pos["side"],
        "qty": pos["qty"],
        "entry_price": pos["entry_price"],
        "entry_ref": pos.get("entry_ref"),
        "mark": last_close,
        "uPnL": round(upnl, 4),
        "uPnL_r": round(upnl / risk_est, 4) if risk_est > 0 else None,
        "brackets": brackets,
        "opened_ts": pos.get("ts"),
    }


def _maestro_patches(maestro: Any) -> List[Dict[str, Any]]:
    """v5.1 (B1/FIX-4): the maestro's patch memory as a JSON-safe list for
    the persist block.

    Live patches (Config.set writes — immune antibodies, cadence theta
    walks) used to be in-memory only, so every restart replayed the whole
    cadence walk from the file defaults. The maestro bot gains
    ``patch_memory`` (``.state() -> {"patches": [...]}``) in v5.1 (B6) —
    against an older maestro, or on any failure, this returns []
    (getattr/try-guarded; the restore side no-ops on [])."""
    try:
        pm = getattr(maestro, "patch_memory", None)
        if pm is None:
            return []
        state = pm.state()
        patches = state.get("patches") if isinstance(state, dict) else None
        if not isinstance(patches, list):
            return []
        return [dict(e) for e in patches if isinstance(e, dict)]
    except Exception:
        return []


def _bot_metrics(engine: Any) -> Dict[str, Any]:
    """v5.1 (DEPLOY-D3): every bot's live metrics() dict, per bot guarded.

    The v5.1 agents publish their state through record_metric — fovea's
    ``vrc_cal_ratio`` / ``scale_learner``, scribe's ``anomaly_watcher``,
    maestro's ``patch_memory``, breath's ``bracket_learner``, echo's
    ``horizon_learner``, immune's ``pathogen_triage`` — which ride the
    heartbeats into the journals but were INVISIBLE in state.json (the
    snapshot only carried structured bot blocks). The dashboard and the
    deploy-time health check need them in the state document itself.
    Additive observability only; a failing bot contributes {} and never
    breaks the snapshot."""
    out: Dict[str, Any] = {}
    for attr in ("fovea", "trigger", "echo", "breath", "gatekeeper",
                 "coroner", "immune", "maestro", "assayer", "scribe"):
        bot = getattr(engine, attr, None)
        if bot is None:
            continue
        try:
            m = bot.metrics()
            out[attr] = dict(m) if isinstance(m, dict) else {}
        except Exception:
            out[attr] = {}
    return out


def _persist_position(engine: Any, acc: Any) -> Optional[Dict[str, Any]]:
    """v5.1 (B1/FIX-2b): the account's open position dict for the persist
    block, defensively enriched with the gatekeeper's open-record facts
    (position id, opened_ts, risk_amount, entry_idx) and the bound
    brackets — the supervisor's restart settlement needs them to write a
    complete synthetic row into the durable ledger (opened_ts, pnl_r,
    brackets). Additive keys only; never raises."""
    if acc.position is None:
        return None
    pos = dict(acc.position)
    try:
        rec = getattr(getattr(engine, "gatekeeper", None), "_open", None)
        if rec is not None:
            for key in ("id", "opened_ts", "risk_amount", "entry_idx"):
                val = getattr(rec, key, None)
                if val is not None:
                    pos[key] = val
    except Exception:
        pass
    try:
        brackets = engine.breath.bracket_snapshot().get("active")
        if isinstance(brackets, dict) and brackets:
            pos["brackets"] = brackets
    except Exception:
        pass
    return pos


def _persist_fovea_scale(engine: Any) -> Optional[Dict[str, Any]]:
    """v5.3 (F1): fovea's ScaleLearner state for the persist block — the
    honest-scale ladder (num/den EWMAs, cooldown, rescales, the ADOPTED
    effective scale). Only written while fovea.scale_persist is armed
    (default 0 = the persist block stays byte-identical to v5.2); the
    supervisor re-injects it AFTER the next boot's warm-up replay. Never
    raises."""
    try:
        if not int(engine.config.get("fovea.scale_persist", 0) or 0):
            return None
        fovea = getattr(engine, "fovea", None)
        if fovea is None:
            return None
        export = fovea.scale_learner_export()
        return export if isinstance(export, dict) else None
    except Exception:
        return None


def _persist_immune_tallies(engine: Any) -> Optional[Dict[str, Any]]:
    """v5.3 (I2): immune's cumulative alert/triage tallies for the persist
    block — these died at every recycle (live: aggregate immune_alerts=0
    while the session history held alerts). Only written while
    immune.persist_tallies is armed (default 0 = v5.2 persist block
    unchanged). Never raises."""
    try:
        if not int(engine.config.get("immune.persist_tallies", 0) or 0):
            return None
        immune = getattr(engine, "immune", None)
        if immune is None:
            return None
        state = immune.health_persist()
        return state if isinstance(state, dict) and state else None
    except Exception:
        return None


def symbol_snapshot(
    symbol: str,
    engine: Any,
    feed: Any,
    started_ts: float,
    cum: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Full per-symbol snapshot. MUST run in the engine's own thread.

    ``cum`` carries the CUMULATIVE (cross-session) trade tallies restored
    by the supervisor (v4.2, SILENCE-FIX E5): the scribe's trade log is
    per-session, but cash/fees/peak are cumulative — the dashboard used to
    show «0 trades» next to a cumulative loss and 14 dollars of fees.
    """
    acc = engine.account
    stats = acc.stats()
    cum = cum or {}
    cum_trades = max(0, int(cum.get("trades", 0) or 0))
    cum_wins = max(0, int(cum.get("wins", 0) or 0))
    cum_losses = max(0, int(cum.get("losses", 0) or 0))
    last_close = float(feed.stats().get("last_close") or 0.0)
    if last_close <= 0.0:
        # fall back to the newest close in the feed window
        rows = feed.window_candles(1)
        if rows:
            last_close = float(rows[0][4])
    mark_equity = acc.mark(last_close) if last_close > 0 else stats["equity"]

    health: Dict[str, Any] = {}
    try:
        health = engine.immune.health_report()
    except Exception as exc:
        health = {"error": repr(exc)}

    certs: List[Dict[str, Any]] = []
    try:
        certs = engine.coroner.certificates()[-8:]
    except Exception:
        certs = []

    session_dir = ""
    try:
        session_dir = str(engine.scribe.session_dir())
    except Exception:
        session_dir = ""

    halted = None
    last_halt = engine.bus.last(TOPICS.MAESTRO_HALT)
    last_resume = engine.bus.last(TOPICS.MAESTRO_RESUME)
    if last_halt and (not last_resume or last_resume[0] < last_halt[0]):
        halted = last_halt[3]

    # v3.0 (AUDIT-4a F4): FULL-session trade tallies — the snapshot used to
    # cap at the last N_TRADES per symbol (5x14=70), so the dashboard
    # showed a tail-only sample while the engine had traded far more; the
    # aggregate win rate was computed on the same capped sample.
    # v4.2 (SILENCE-FIX E5): trades_total is now CUMULATIVE across sessions
    # (restored counters + this session); trades_session is this session's
    # own count.
    # v5.0 (S1): synthetic restart settlements are EXCLUDED from every
    # tally and from the display list — they are mark-to-market
    # bookkeeping, never strategy outcomes.
    _raw_trades = engine.scribe.trade_log()
    _full_trades = [t for t in _raw_trades
                     if not (isinstance(t, dict) and t.get("synthetic"))]
    _session_trades = len(_full_trades)
    _session_wins = sum(1 for t in _full_trades if (t.get("pnl") or 0) > 0)
    _session_losses = _session_trades - _session_wins
    _wins_total = cum_wins + _session_wins
    _losses_total = cum_losses + _session_losses
    _trades_total = cum_trades + _session_trades
    # v6.0 (AUDIT-A2): surface the synthetic restart settlements as their
    # own book — they are mark-to-market accounting, never strategy
    # outcomes. The aggregate used to mix account-cumulative fees with
    # ledger-derived trade counts, which manufactured the phantom
    # "+22.20 unexplained fees" gap; now both books sit side by side
    # (trades vs settlements, fees vs settlement fees) so the dashboard
    # and every future autopsy can reconcile them to the cent.
    _synth = [t for t in _raw_trades if isinstance(t, dict) and t.get("synthetic")]
    _settlements = len(_synth)
    _settlements_pnl = sum(float(t.get("pnl") or 0.0) for t in _synth)
    _settlements_fees = sum(float(t.get("fees") or 0.0) for t in _synth)

    return {
        "symbol": symbol,
        "alive": True,
        "error": None,
        "started_ts": int(started_ts * 1000),
        "bars": feed.stats().get("bars_yielded", 0),
        "last_bar_ts": feed.stats().get("last_candle_ts", 0),
        # v4.0 (DEBUG-W2 A4): per-symbol freshness — the aggregate age is a
        # max() across symbols, so one dead symbol used to be invisible.
        "last_bar_age_secs": (
            round((now_ms() - int(feed.stats().get("last_candle_ts", 0) or 0)) / 1000.0, 1)
            if feed.stats().get("last_candle_ts") else None
        ),
        "last_close": last_close,
        "candles": feed.window_candles(N_CANDLES),
        "account": {
            **stats,
            "mark_equity": round(mark_equity, 4),
            "drawdown_pct": round(acc.drawdown_pct(last_close if last_close > 0 else None), 4),
        },
        "position": _position_block(engine, last_close),
        "gate": engine.gatekeeper.state(),
        "halted": halted,
        "maestro": engine.maestro.cadence_snapshot(),
        "fovea": engine.fovea.snapshot(),
        "assayer": engine.assayer.lens_snapshot(),
        "desire": engine.trigger.desire_snapshot(),
        "echo": engine.echo.echo_snapshot(),
        "ledger": engine.coroner.ledger(),
        "certificates": certs,
        "health": health,
        "signals": _signals(engine.bus),
        "trades": [t for t in _full_trades[-N_TRADES:]
                   if not (isinstance(t, dict) and t.get("synthetic"))],
        "trades_session": _session_trades,
        "trades_total": _trades_total,
        "wins_total": _wins_total,
        "losses_total": _losses_total,
        "win_rate_total": round(_wins_total / _trades_total, 4) if _trades_total else None,
        "settlements": _settlements,
        "settlements_pnl": round(_settlements_pnl, 6),
        "settlements_fees": round(_settlements_fees, 6),
        # v3.0 (AUDIT-4a F8): the durable per-symbol block run_live restores
        # from after a restart (accounts/halts used to reset on every reap;
        # cumulative loss was 7x the dashboard's number).
        "persist": {
            "cash": round(acc.cash, 6),
            "peak": round(getattr(acc, "peak", acc.initial_equity), 6),
            "fees_total": round(acc.fees_total, 6),
            "slippage_total": round(acc.slippage_total, 6),
            "realized": round(acc.realized, 6),
            "closed_count": len(acc.closed_positions),
            "trades_total": _trades_total,
            # v4.2 (SILENCE-FIX E5): cumulative tallies the next restart
            # restores (per-session scribe logs start empty while the
            # account is cumulative — these keep the dashboard honest).
            "cum_trades": _trades_total,
            "cum_wins": _wins_total,
            "cum_losses": _losses_total,
            # v4.2 (SILENCE-FIX E6): the open position + last close — the
            # supervisor settles inherited positions mark-to-market on
            # restore instead of silently losing them (fee charged, position
            # vanished, equity leaked).
            # v5.1 (B1/FIX-2b): enriched with the gatekeeper's open-record
            # facts + bound brackets so the settlement's synthetic ledger
            # row can carry opened_ts / pnl_r / brackets like a real row.
            "position": _persist_position(engine, acc),
            "position_side": (acc.position or {}).get("side") if acc.position else None,
            "last_close": last_close if last_close > 0 else None,
            # v5.3 (F1): the scale-learning state — only while
            # fovea.scale_persist is armed (None keeps the v5.2 shape).
            "fovea": _persist_fovea_scale(engine),
            # v5.3 (I2): immune's cumulative alert/triage tallies — only
            # while immune.persist_tallies is armed (None = v5.2 shape).
            "immune": _persist_immune_tallies(engine),
            # v4.0 (DEBUG-W2 B-4): the bar-space anchor — run_live maps the
            # remaining tilt cooldown into the NEW session's bar space.
            "last_bar_idx": int(feed.stats().get("bars_yielded", 0) or 0) - 1,
            "maestro": {
                "consec": int(getattr(engine.maestro, "_consec", 0) or 0),
                "tilt_halts": int(getattr(engine.maestro, "_tilt_halts", 0) or 0),
                "halted": bool(getattr(engine.maestro, "_halted", False)),
                "halt_reason": str(getattr(engine.maestro, "_halt_reason", "") or ""),
                # v4.0 (DEBUG-W2 B-4): resume_idx + halted_daily used to be
                # dropped on restart — a session that had earned the 240-bar
                # tilt backoff restarted with a 48-bar halt and the dashboard
                # showed no halt at all.
                "resume_idx": getattr(engine.maestro, "_resume_idx", None),
                "halted_daily": bool(getattr(engine.maestro, "_halted_daily", False)),
                # v5.1 (B1/FIX-4): the live patch memory — every Config.set
                # patch (immune antibodies + cadence walks) used to die with
                # the process, so each restart re-walked the cadence ladder
                # from the file defaults (engine.log: the 0.26->0.20 theta_hi
                # walk repeating across >=3 restarts). The next boot
                # re-records and replays these onto the fresh config; []
                # when the maestro bot predates patch_memory (guarded).
                "patches": _maestro_patches(engine.maestro),
            },
        },
        "scribe": engine.scribe.stats(),
        "bot_metrics": _bot_metrics(engine),
        "bus_counts": engine.bus.counts(),
        "feed": feed.stats(),
        "session_dir": session_dir,
    }


def aggregate_snapshot(per_symbol: Dict[str, Dict[str, Any]], meta: Dict[str, Any]) -> Dict[str, Any]:
    """Fold per-symbol snapshots into the top-level state document."""
    symbols = list(per_symbol.values())
    initial = sum(s.get("account", {}).get("initial_equity", 0.0) for s in symbols)
    equity = sum(s.get("account", {}).get("mark_equity", 0.0) for s in symbols)
    # v3.0 (AUDIT-4a F4): aggregate from the FULL-session tallies, not the
    # display-capped trades list. v4.2: tallies are cumulative (E5) and a
    # session-scoped count is reported alongside so the KPI can show both.
    trades_total = sum(int(s.get("trades_total", 0) or 0) for s in symbols)
    trades_session = sum(int(s.get("trades_session", 0) or 0) for s in symbols)
    wins = sum(int(s.get("wins_total", 0) or 0) for s in symbols)
    # display sample stays for the trades tab
    trades = [t for s in symbols for t in s.get("trades", [])]
    losses = trades_total - wins
    fees = sum(s.get("account", {}).get("fees_total", 0.0) for s in symbols)
    # v6.0 (AUDIT-A2): the restart-tax book, aggregated — see the note in
    # symbol_snapshot. settlements/settlements_pnl/settlements_fees let the
    # dashboard reconcile aggregate fees against the ledger without a
    # phantom gap.
    settlements = sum(int(s.get("settlements", 0) or 0) for s in symbols)
    settlements_pnl = sum(float(s.get("settlements_pnl", 0) or 0) for s in symbols)
    settlements_fees = sum(float(s.get("settlements_fees", 0) or 0) for s in symbols)
    open_positions = sum(1 for s in symbols if s.get("position"))
    alive = sum(1 for s in symbols if s.get("alive"))
    now = now_ms()
    newest_bar = max((s.get("last_bar_ts", 0) for s in symbols), default=0)
    alerts = sum(len((s.get("health") or {}).get("alerts") or {}) for s in symbols)

    return {
        "ts": now,
        "mode": meta.get("mode", "dry-live"),
        "pid": meta.get("pid"),
        "started_ts": meta.get("started_ts"),
        "uptime_secs": int(time.time() - meta["started_ts"]) if meta.get("started_ts") else 0,
        "interval": meta.get("interval", "1m"),
        "symbols": [s["symbol"] for s in symbols],
        # v4.0 (DEBUG-W2 F): explicit lifecycle statuses — "starting" while
        # the runners boot (no live snapshot yet), "stopped" after a clean
        # shutdown. A hard-kill keeps the last "running"/"degraded", which
        # the dashboard now catches via the state-file age check.
        "engine_status": (
            meta.get("status")
            if meta.get("status") in ("starting", "stopped")
            else ("running" if alive == len(symbols) and symbols else "degraded")
        ),
        "bots": BOT_ROSTER,
        "aggregate": {
            "initial_equity": round(initial, 2),
            "equity": round(equity, 2),
            "pnl": round(equity - initial, 2),
            "pnl_pct": round((equity / initial - 1.0) * 100.0, 4) if initial else 0.0,
            "open_positions": open_positions,
            "trades": trades_total,
            "trades_session": trades_session,
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / trades_total, 4) if trades_total else None,
            "fees_total": round(fees, 2),
            "settlements": settlements,
            "settlements_pnl": round(settlements_pnl, 2),
            "settlements_fees": round(settlements_fees, 2),
            "symbols_alive": alive,
            "symbols_total": len(symbols),
            "immune_alerts": alerts,
            "last_bar_age_secs": round((now - newest_bar) / 1000.0, 1) if newest_bar else None,
        },
        "per_symbol": {s["symbol"]: s for s in symbols},
    }


def empty_state(meta: Dict[str, Any]) -> Dict[str, Any]:
    """State document before the first bar: complete but empty."""
    return aggregate_snapshot({}, {**meta, "started_ts": meta.get("started_ts") or time.time()})
