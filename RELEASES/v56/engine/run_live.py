"""ENNEAD dry-live supervisor — real candles, many symbols, one state file.

Runs ONE independent nine-bot engine per symbol (each with its own paper
account and its own journal session under runs/live/<SYMBOL>/), polls the
public kline REST chain for CLOSED bars, and continuously folds every
engine's live state into ``ennead/live/state.json`` — the single contract
the web dashboard polls.

Topology
  SymbolRunner(thread)  feed wrapper -> engine.run() -> snapshot per bar
                       (snapshot built INSIDE the engine thread — race-free)
  writer thread         folds per-symbol snapshots -> aggregate -> state.json
  main thread           signals (SIGTERM/SIGINT/SIGHUP) -> stop feeds ->
                       join runners -> engines finish cleanly (report.json
                       per session) -> final state write

PAPER ONLY. No orders, no exchange keys, public market data only.

v5.3: post-warm-up persist injection (F1 fovea.scale_persist + I2
immune.persist_tallies — restored after the warm-up replay, inside the
engine thread) and the stop-time orphan seal (RS,
engine.seal_orphan_on_stop — open positions are settled mark-to-market
at stop with a synthetic ``restart_seal`` ledger row instead of leaking
phantom fees into the next session's books).
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..core.config import Config
from ..core.events import TOPICS
from ..core.types import now_ms
from ..data.livefeed import LiveFeed
from ..engine import EnneadEngine
from .live_state import aggregate_snapshot, empty_state, symbol_snapshot

BASE = Path(__file__).resolve().parents[2]

#: v5.3.2-exp (2026-12-13 audit): instance-scoped runs root. Journals
#: (scribe.journal_dir) and the durable ledger were hardcoded to
#: runs/live/<SYM> — a second instance would interleave session dirs with
#: the LIVE journals and append rows to the LIVE trades.jsonl (cross-
#: contaminating live tilt/cooldown restore via _ledger_tallies).
#: ENNEAD_RUNS_ROOT scopes both per instance; default = unchanged.
RUNS_ROOT = os.environ.get("ENNEAD_RUNS_ROOT", "runs/live")

#: Snapshot cadence during the warm-up burst (bars are near-instant there).
WARMUP_SNAPSHOT_EVERY = 10


def _norm_stamp(s):
    """v5.1 (B1/FIX-3): normalize a session stamp for compare/dedup.

    Scribe S2 stamps ledger rows ``session-20261211T...`` while
    scripts/seed_durable_ledgers.py writes ``20261211T...`` (it strips the
    directory prefix when it parses session dirs) — the SAME trade under
    the two spellings must dedup to one, or a seed re-run double-counts
    (and would double-append)."""
    return str(s)[len("session-"):] if str(s).startswith("session-") else str(s)


def _ledger_tallies(symbol: str, base: Path) -> Optional[Dict[str, Any]]:
    """v5.0 (DURABLE-LEDGER): count REAL closed trades from the durable
    per-symbol ledger runs/live/<SYM>/trades.jsonl.

    The persist block's cum_* tallies are written by the engine every ~2s,
    but a sandbox recycle between two writes, or a fresh-boot state read
    failure, could still lose them — the 2026-12-11 "dashboard shows zero
    trades" incident. The append-only ledger is the source of truth:
    whichever of (persist cum, ledger count) is larger wins. Synthetic
    restart settlements are excluded (flagged by Scribe v5.0 S1).

    v5.1 (B1/FIX-3): rows are deduped on the NORMALIZED key
    ``(_norm_stamp(session), id)`` — stamps with and without the
    ``session-`` prefix are the same session, so a seed re-run can never
    double-count. Synthetic rows are no longer silently dropped: they are
    reported separately as ``settlements`` (count) and ``settlements_pnl``
    (sum) so the "restart tax" stays visible; consumers that do not know
    the new keys are unaffected."""
    try:
        path = base / RUNS_ROOT / symbol / "trades.jsonl"
        if not path.exists():
            return None
        trades = wins = losses = 0
        settlements = 0
        settlements_pnl = 0.0
        seen: set = set()
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if not isinstance(rec, dict):
                    continue
                # v5.1 (FIX-3): dedup on the normalized (session, id) key.
                rid = rec.get("id")
                if isinstance(rid, str) and rid:
                    key = (_norm_stamp(rec.get("session")), rid)
                    if key in seen:
                        continue  # same trade, two stamp spellings — count once
                    seen.add(key)
                if rec.get("synthetic") or \
                        str(rec.get("exit_reason", "") or "") == "restart_settlement":
                    # mark-to-market settlement, not a strategy outcome —
                    # tallied separately so the restart tax stays visible.
                    settlements += 1
                    spnl = rec.get("pnl")
                    if isinstance(spnl, (int, float)) and not isinstance(spnl, bool):
                        settlements_pnl += float(spnl)
                    continue
                pnl = rec.get("pnl")
                if not isinstance(pnl, (int, float)) or isinstance(pnl, bool):
                    continue
                trades += 1
                if pnl > 0:
                    wins += 1
                elif pnl < 0:
                    losses += 1
        return {
            "trades": trades, "wins": wins, "losses": losses,
            "settlements": settlements,
            "settlements_pnl": round(settlements_pnl, 6),
        }
    except Exception:
        return None


def _trailing_consec_losses(symbol: str, base: Path) -> Optional[int]:
    """v5.1 (B1/FIX-1): trailing consecutive REAL losses in the durable
    ledger, iterated from the END and stopping at the first row whose
    outcome is not a loss (``pnl_r >= 0``, falling back to the pnl sign
    when pnl_r is missing). Synthetic restart settlements are skipped —
    pre-v5.0 counted them as losses and the persisted consec drifted
    (forensics: DOGE restored consec=5 while the ledger holds only 2
    trailing losses). Returns None when the ledger does not exist or
    cannot be read — the caller then keeps the persisted value."""
    try:
        path = base / RUNS_ROOT / symbol / "trades.jsonl"
        if not path.exists():
            return None
        rows: list = []
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if isinstance(rec, dict):
                    rows.append(rec)
        consec = 0
        for rec in reversed(rows):
            if rec.get("synthetic") or \
                    str(rec.get("exit_reason", "") or "") == "restart_settlement":
                continue  # bookkeeping, not a strategy outcome
            outcome = rec.get("pnl_r")
            if outcome is None:
                outcome = rec.get("pnl")  # sign of pnl == sign of pnl_r
            if isinstance(outcome, bool) or not isinstance(outcome, (int, float)):
                break  # unknowable outcome — stop the walk conservatively
            if outcome >= 0:
                break  # a win/breakeven ends the losing streak
            consec += 1
        return consec
    except Exception:
        return None


def _dead_default(symbol: str) -> Dict[str, Any]:
    """Minimal per-symbol block before the first bar / after a crash."""
    return {
        "symbol": symbol,
        "alive": False,
        "error": None,
        "bars": 0,
        "last_bar_ts": 0,
        "last_close": 0.0,
        "candles": [],
        "account": {
            "initial_equity": 0.0, "equity": 0.0, "session_pnl": 0.0,
            "realized": 0.0, "fees_total": 0.0, "slippage_total": 0.0,
            "open": False, "closed_count": 0, "mark_equity": 0.0,
            "drawdown_pct": 0.0,
        },
        "position": None,
        "gate": {"state": "flat", "position_id": None},
        "halted": None,
        "maestro": {},
        "fovea": {},
        "desire": {},
        "echo": {},
        "ledger": {},
        "certificates": [],
        "health": {},
        "signals": [],
        "trades": [],
        "scribe": {},
        "bus_counts": {},
        "feed": {"symbol": symbol, "source": None, "bars_yielded": 0,
                 "gaps": 0, "fetch_errors": 0, "stopped": True},
        "session_dir": "",
    }


class SymbolRunner(threading.Thread):
    """One symbol = one independent ENNEAD engine on a live feed."""

    def __init__(
        self,
        symbol: str,
        config_path: Path,
        interval: str,
        warmup: int,
        poll_secs: float,
        stop_event: threading.Event,
        sink: Callable[[str, Dict[str, Any]], None],
        state_path: Optional[Path] = None,
        prev_persist: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(name=f"ennead-{symbol}", daemon=True)
        self.symbol = symbol
        self.config_path = config_path
        self.interval = interval
        self.warmup = warmup
        self.poll_secs = poll_secs
        self.stop_event = stop_event
        self.sink = sink
        self.state_path = state_path
        # v4.0 (DEBUG-W2 A5): the durable persist block is handed in by the
        # supervisor — read from the state file BEFORE the boot write could
        # clobber it. The old code re-read state.json from inside the runner,
        # which started AFTER run_forever()'s initial write_state() had
        # already replaced the file with an empty document — making this
        # whole restore path dead code (every restart silently reset the
        # $10k accounts and every halt; zero "[live:SYM] restored:" lines
        # in the log despite persist blocks on disk).
        self.prev_persist: Dict[str, Any] = dict(prev_persist or {})
        # v5.3 (F1/I2): post-warm-up injection latch — the scale learner
        # and immune tallies must be restored AFTER the warm-up replay
        # (which rebuilds them from scratch), at the first moment the
        # engine thread is parked waiting for its next candle (race-free:
        # same thread as the wrapped feed).
        self._post_warmup_done: bool = False
        # v4.2 (SILENCE-FIX E5): cumulative trade tallies restored from the
        # previous persist block — the scribe's trade log restarts empty
        # every session while the account money is cumulative; these keep
        # the dashboard's trade counters honest across restarts.
        self._cum: Dict[str, int] = {
            "trades": int((prev_persist or {}).get("cum_trades", 0) or 0),
            "wins": int((prev_persist or {}).get("cum_wins", 0) or 0),
            "losses": int((prev_persist or {}).get("cum_losses", 0) or 0),
        }
        self.error: Optional[str] = None
        self.report: Optional[Dict[str, Any]] = None
        self.t0 = time.time()

    # v3.0 (AUDIT-4a F8) + v4.0 (DEBUG-W2 A5/B-4): restore the durable
    # per-symbol account + risk state from the SUPERVISOR'S pre-boot copy
    # of the previous state document.
    def _restore_state(self, engine: Any) -> None:
        try:
            p = self.prev_persist
            if not p:
                return
            acc = engine.account
            if isinstance(p.get("cash"), (int, float)) and p["cash"] > 0:
                acc.cash = float(p["cash"])
            if isinstance(p.get("peak"), (int, float)) and p["peak"] > 0:
                acc.peak = max(getattr(acc, "peak", 0.0) or acc.initial_equity,
                               float(p["peak"]))
            for k in ("fees_total", "slippage_total", "realized"):
                if isinstance(p.get(k), (int, float)):
                    setattr(acc, k, float(p[k]))
            m = p.get("maestro") or {}
            if m:
                mz = engine.maestro
                # v5.1 (B1/FIX-1): the persisted value is PROVISIONAL — the
                # durable-ledger recompute below is the authority for the
                # tilt ladder (pre-v5.0 counted restart settlements as
                # losses, so the persisted consec drifted: DOGE restored
                # consec=5 vs 2 real trailing losses in the ledger).
                mz._consec = int(m.get("consec") or 0)
                mz._tilt_halts = int(m.get("tilt_halts") or 0)                # v4.0 (DEBUG-W2 B-4): daily-loss halts survive too.
                if m.get("halted_daily"):
                    mz._halted_daily = True
                    mz._halt_reason = "daily_loss"
                    try:
                        engine.gatekeeper._halted = True
                    except Exception:
                        pass
                if m.get("halted"):
                    # Map the REMAINING tilt cooldown into THIS session's
                    # bar space (v4.0): warm-up bars are 0..warmup-1, live
                    # bars continue at warmup+. The old code always armed a
                    # base 48-bar halt — a session that had earned the
                    # 240-bar backoff restarted with a fraction of it.
                    mz._halted = True
                    mz._halt_reason = str(m.get("halt_reason") or "tilt")
                    prev_resume = m.get("resume_idx")
                    prev_last = p.get("last_bar_idx")
                    if isinstance(prev_resume, int) and isinstance(prev_last, int) \
                            and prev_resume > prev_last:
                        remaining = prev_resume - prev_last
                    else:
                        _cd = self.config_get_cooldown()
                        remaining = max(1, _cd)
                    mz._resume_idx = self.warmup + max(1, remaining)
                    try:
                        engine.gatekeeper._halted = True
                    except Exception:
                        pass
                    # v4.0 (DEBUG-W2 B-4): publish a synthetic halt record so
                    # Gatekeeper locks via its own handler AND the dashboard
                    # (which reads the bus history) actually shows the halt —
                    # restored halts used to be invisible.
                    engine.bus.publish(TOPICS.MAESTRO_HALT, {
                        "idx": -1,
                        "reason": mz._halt_reason,
                        "force_close": False,
                        "restored": True,
                        "resume_idx": mz._resume_idx,
                    })
            # v5.1 (B1/FIX-4): replay the previous session's maestro patches
            # onto the live config — patches (Config.set writes) used to be
            # in-memory only, so every restart replayed the whole cadence
            # walk from the file defaults (engine.log shows the 0.26->0.20
            # theta_hi walk repeating across >=3 restarts).
            self._replay_patches(engine, m)
            # v5.1 (B1/FIX-1): recompute the tilt ladder from the durable
            # ledger tail — the ledger is the surviving record; the persist
            # block is only a 2s-granularity cache of it.
            led_consec = _trailing_consec_losses(self.symbol, BASE)
            if led_consec is not None:
                mz = engine.maestro
                persisted_consec = int(m.get("consec") or 0)
                mz._consec = int(led_consec)
                if int(getattr(mz, "_max_consec", 0) or 0) < mz._consec:
                    mz._max_consec = mz._consec
                print(f"[live:{self.symbol}] consec recomputed from ledger: "
                      f"{mz._consec} (persisted said {persisted_consec})",
                      file=sys.stderr)
            # v4.2 (SILENCE-FIX E6): settle an INHERITED open position at
            # the last close, mark-to-market. The old restore only carried
            # cash/peak/fees — an open position (entry fee already counted)
            # silently vanished: its round-trip outcome never hit the
            # account. Settling realizes gross - exit fee - entry fee so
            # the books stay honest, and publishes a synthetic gate.closed
            # so Coroner/Assayer/Scribe see the outcome.
            # v5.1 (B1/FIX-2): the settlement now also (a) lands the exit
            # fee in fees_total, (b) writes its own synthetic row into the
            # durable ledger (the scribe's tap is NOT installed at restore
            # time — bot.start() runs inside engine.run() — so the row is
            # written here directly), and (c) surfaces in the restored log
            # below. Together this closes the "restart tax" that destroyed
            # ~$31-65 of profit in 48h of restarts.
            settled_pnl: Optional[float] = None
            pos = p.get("position")
            last_close = p.get("last_close")
            if isinstance(pos, dict) and isinstance(last_close, (int, float)) and last_close > 0:
                try:
                    side = str(pos.get("side"))
                    qty = float(pos.get("qty", 0.0) or 0.0)
                    entry_price = float(pos.get("entry_price", 0.0) or 0.0)
                    entry_fee = float(pos.get("fee", 0.0) or 0.0)
                    if qty > 0 and entry_price > 0 and side in ("long", "short"):
                        # v6.0 (AUDIT-A3): never settle the same orphan twice.
                        # If the durable ledger already carries a synthetic
                        # row for this exact position (the stop-time seal
                        # settled it while the books were still alive, or an
                        # earlier restore did), restoring it again would
                        # double-charge the exit fee and pnl — the exact
                        # drift that poisoned the books by +22.20.
                        if self._already_settled(entry_price, qty):
                            print(
                                f"[live:{self.symbol}] inherited position already "
                                f"settled in the durable ledger — skip "
                                f"(no double charge)",
                                file=sys.stderr,
                            )
                        else:
                            direction = 1.0 if side == "long" else -1.0
                            slip = last_close * acc.slippage_bps / 10_000.0
                            exit_price = last_close - slip if side == "long" else last_close + slip
                            exit_fee = abs(exit_price * qty) * acc.fee_bps / 10_000.0
                            gross = (exit_price - entry_price) * qty * direction
                            pnl = gross - exit_fee - entry_fee
                            # v5.1 (FIX-2a): the exit leg must land in fees_total
                            # too (the entry fee was already counted when the
                            # position opened) — restarts used to under-report
                            # lifetime costs on every inherited settlement.
                            acc.fees_total += exit_fee
                            acc.cash += pnl
                            acc.realized += pnl
                            acc.peak = max(acc.peak, acc.cash)
                            # v5.1 (FIX-2b): the durable-ledger row (never fatal).
                            self._append_settlement_row(
                                engine, pos, side, qty, entry_price, exit_price,
                                entry_fee, exit_fee, gross, pnl, float(last_close),
                            )
                            # v6.0 (AUDIT-A4): the bus event is QUEUED here and
                            # flushed by the runner at the first yielded bar —
                            # publishing during restore meant the journal never
                            # saw it (the scribe's tap installs inside
                            # engine.run()); only the ledger row was written.
                            self._pending_settlement = {
                                "id": f"restored-{self.symbol}",
                                "position_id": f"restored-{self.symbol}",
                                "side": side, "qty": qty,
                                "entry_price": entry_price, "exit_price": exit_price,
                                "fees": exit_fee + entry_fee,
                                "gross": gross, "pnl": pnl,
                                "pnl_r": None,
                                "entry_idx": None, "exit_idx": None,
                                "synthetic": True,
                                "exit_reason": "restart_settlement",
                                "exit_detail": {"bars_held": None, "settled_at": float(last_close)},
                            }
                            settled_pnl = pnl
                            print(
                                f"[live:{self.symbol}] inherited position settled "
                                f"mark-to-market: {side} qty={qty:.6f} entry={entry_price:.2f} "
                                f"-> {exit_price:.2f} pnl={pnl:+.2f}",
                                file=sys.stderr,
                            )
                except Exception as exc:
                    print(f"[live:{self.symbol}] position settlement skipped: {exc!r}",
                          file=sys.stderr)
            # v5.1 (FIX-2c): the restored line carries the settlement and
            # the EFFECTIVE (ledger-recomputed) consec.
            settlement_txt = (
                f" settlement={settled_pnl:+.2f}" if settled_pnl is not None
                else " settlement=none"
            )
            print(f"[live:{self.symbol}] restored: cash={acc.cash:.2f} "
                  f"peak={acc.peak:.2f} "
                  f"consec={int(getattr(engine.maestro, '_consec', 0) or 0)} "
                  f"cum_trades={self._cum['trades']}"
                  f"{' HALTED(until bar ' + str(getattr(engine.maestro, '_resume_idx', '?')) + ')' if m.get('halted') else ''}"
                  f"{settlement_txt}",
                  file=sys.stderr)
        except Exception as exc:
            print(f"[live:{self.symbol}] restore skipped: {exc!r}", file=sys.stderr)

    # v5.1 (B1/FIX-4): patch persistence — the replay side ----------------------

    def _replay_patches(self, engine: Any, m: Dict[str, Any]) -> None:
        """Re-record + replay the previous session's maestro patches onto
        the live config.

        The maestro bot is expected to expose ``patch_memory`` (v5.1 B6:
        ``.record(path, value, reason)`` + ``.replay(config)`` + ``.state()``)
        — every access is getattr/try-guarded, so against the pre-v5.1
        maestro this is a silent no-op (the persisted patches simply stay
        un-replayed until the bot catches up). Never raises."""
        try:
            patches = m.get("patches")
            if not isinstance(patches, list) or not patches:
                return
            pm = getattr(getattr(engine, "maestro", None), "patch_memory", None)
            if pm is None:
                return  # old maestro — nothing to replay into
            recorded: list = []
            for entry in patches:
                if not isinstance(entry, dict):
                    continue
                path = entry.get("path")
                if not isinstance(path, str) or not path:
                    continue
                try:
                    pm.record(path, entry.get("value"), entry.get("reason"))
                    recorded.append(path)
                except Exception as exc:
                    print(f"[live:{self.symbol}] patch record failed "
                          f"({path}): {exc!r}", file=sys.stderr)
            if not recorded:
                return
            try:
                pm.replay(getattr(engine, "config", None))
            except Exception as exc:
                print(f"[live:{self.symbol}] patch replay failed: {exc!r}",
                      file=sys.stderr)
                return
            print(f"[live:{self.symbol}] patches replayed: {len(recorded)} "
                  f"({', '.join(recorded)})", file=sys.stderr)
        except Exception as exc:
            print(f"[live:{self.symbol}] patch replay skipped: {exc!r}",
                  file=sys.stderr)

    # v5.1 (B1/FIX-2b): the settlement's durable-ledger row ---------------------

    def _append_settlement_row(
        self,
        engine: Any,
        pos: Dict[str, Any],
        side: str,
        qty: float,
        entry_price: float,
        exit_price: float,
        entry_fee: float,
        exit_fee: float,
        gross: float,
        pnl: float,
        last_close: float,
    ) -> None:
        """Append the restart settlement as a synthetic row to the durable
        per-symbol ledger runs/live/<SYM>/trades.jsonl.

        Same JSON shape as a Scribe S2 row (gate.closed payload + session +
        symbol) PLUS ``synthetic: true`` and ``exit_reason:
        "restart_settlement"`` — so every consumer (tallies, consec
        recompute, forensics) can recognize and exclude it while still
        seeing the money. The scribe's tap is not installed at restore
        time, hence the direct append (open "a" + flush + os.fsync).
        Never fatal."""
        try:
            # Session stamp: the scribe session does not exist yet (start()
            # runs inside engine.run()) — mint one in the scribe's format;
            # _norm_stamp makes either spelling equivalent for dedup.
            stamp = ""
            try:
                stamp = str((engine.scribe.stats() or {}).get("session_stamp") or "")
            except Exception:
                stamp = ""
            if not stamp:
                stamp = "session-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
            risk_raw = pos.get("risk_amount")
            risk_amount = float(risk_raw) \
                if isinstance(risk_raw, (int, float)) and not isinstance(risk_raw, bool) \
                else 0.0
            rec: Dict[str, Any] = {
                "id": f"restored-{self.symbol}",
                "position_id": f"restored-{self.symbol}",
                "symbol": self.symbol,
                "session": stamp,
                "side": side,
                "qty": qty,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "entry_idx": pos.get("entry_idx"),
                "exit_idx": None,
                "opened_ts": pos.get("opened_ts") or pos.get("ts"),
                "closed_ts": now_ms(),
                "risk_amount": risk_amount if risk_amount > 0 else None,
                "fees": exit_fee + entry_fee,
                "slippage_cost": pos.get("slippage_cost"),
                "gross": gross,
                "pnl": pnl,
                "pnl_r": (pnl / risk_amount) if risk_amount > 0 else None,
                "exit_reason": "restart_settlement",
                "synthetic": True,
                "cod": [],
                "exit_detail": {
                    "bars_held": None,
                    "settled_at": last_close,
                    "position_id": pos.get("id"),
                },
            }
            brackets = pos.get("brackets")
            if isinstance(brackets, dict) and brackets:
                rec["brackets"] = brackets
            ledger_dir = BASE / RUNS_ROOT / self.symbol
            ledger_dir.mkdir(parents=True, exist_ok=True)
            with open(ledger_dir / "trades.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        except Exception as exc:
            print(f"[live:{self.symbol}] settlement ledger row skipped: {exc!r}",
                  file=sys.stderr)

    def config_get_cooldown(self) -> int:
        try:
            cfg = Config.load(self.config_path)
            return int(cfg.get("maestro.tilt_cooldown_bars", 60) or 60)
        except Exception:
            return 60

    # v5.3 (F1/I2) — post-warm-up persist injection --------------------------------

    def _restore_post_warmup(self, engine: Any) -> None:
        """Inject the previous session's fovea scale-learner state and
        immune tallies AFTER the warm-up replay.

        The warm-up replay deterministically re-feeds every bot ~350 bars,
        rebuilding the ScaleLearner and re-recording any warm-up alerts;
        restoring BEFORE the replay would simply be overwritten. This runs
        inside wrapped_feed at the moment the engine has consumed exactly
        `warmup` candles and is parked waiting for the next one — the same
        thread, so bot internals are touched race-free. Key-gated
        (fovea.scale_persist / immune.persist_tallies, both default 0 =
        this is a no-op); never raises."""
        if self._post_warmup_done:
            return
        self._post_warmup_done = True
        try:
            p = self.prev_persist or {}
            # F1: the honest-scale ladder resumes instead of re-walking.
            if int(engine.config.get("fovea.scale_persist", 0) or 0):
                st = p.get("fovea")
                if isinstance(st, dict):
                    try:
                        ok = engine.fovea.scale_learner_load(st)
                        print(f"[live:{self.symbol}] scale learner restored "
                              f"after warmup: {ok}", file=sys.stderr)
                    except Exception as exc:
                        print(f"[live:{self.symbol}] scale learner restore "
                              f"skipped: {exc!r}", file=sys.stderr)
            # I2: cumulative alert/triage tallies survive the recycle.
            if int(engine.config.get("immune.persist_tallies", 0) or 0):
                st = p.get("immune")
                if isinstance(st, dict):
                    try:
                        engine.immune.health_restore(st)
                    except Exception as exc:
                        print(f"[live:{self.symbol}] immune tallies restore "
                              f"skipped: {exc!r}", file=sys.stderr)
        except Exception as exc:
            print(f"[live:{self.symbol}] post-warmup restore skipped: {exc!r}",
                  file=sys.stderr)

    # v5.3 (RS) — stop-time orphan seal --------------------------------------------

    def _seal_open_position(self, engine: Any, last_close: float) -> None:
        """Seal an orphan position at engine stop, mark-to-market.

        The v5.1 restore-side settlement only fires when the persist block
        happened to carry the position + last close (2s snapshot
        granularity) — 12 live sessions died with opened>=1/closed=0 and
        the books drifted (ledger gap -5.46, unrecorded fees 22.70). This
        stop-side seal closes the position while every engine object is
        still alive: the account settles (cash/peak/fees/realized), a
        synthetic gate.closed (exit_reason="restart_seal", synthetic:true)
        rides the bus so the scribe's tap writes the durable ledger row and
        coroner/maestro/assayer can recognize and EXCLUDE it, and the
        consec ladder stays computed from real trades only (synthetic rows
        are skipped by _trailing_consec_losses). Key-gated:
        engine.seal_orphan_on_stop (default 0 = the v5.2 "left open"
        behaviour). Never raises."""
        try:
            acc = engine.account
            pos = acc.position
            if pos is None:
                return
            side = str(pos.get("side", ""))
            qty = float(pos.get("qty", 0.0) or 0.0)
            entry_price = float(pos.get("entry_price", 0.0) or 0.0)
            if qty <= 0 or entry_price <= 0 or side not in ("long", "short") \
                    or last_close <= 0:
                print(f"[live:{self.symbol}] seal skipped: unusable position "
                      f"or price (qty={qty}, entry={entry_price}, "
                      f"close={last_close})", file=sys.stderr)
                return
            # Gatekeeper record facts (entry_idx / risk_amount / pid) — the
            # synthetic row should read like a real one.
            gk_rec = getattr(getattr(engine, "gatekeeper", None), "_open", None)
            pid = getattr(gk_rec, "id", None) or f"sealed-{self.symbol}"
            entry_idx = getattr(gk_rec, "entry_idx", None)
            risk_amount = getattr(gk_rec, "risk_amount", 0.0) or 0.0
            opened_ts = getattr(gk_rec, "opened_ts", None) or pos.get("ts")
            brackets = {}
            try:
                b = getattr(gk_rec, "brackets", None)
                if isinstance(b, dict):
                    brackets = b
            except Exception:
                brackets = {}
            # The account settles the money (fees both legs, slippage on
            # the exit, cash/peak/realized) — the same path every close
            # takes, so the books stay internally consistent.
            fill = acc.close_position(float(last_close), now_ms())
            pnl = float(fill.get("pnl", 0.0))
            payload = {
                "id": pid,
                "position_id": pid,
                "side": side,
                "qty": qty,
                "entry_price": entry_price,
                "exit_price": float(fill.get("exit_price", last_close)),
                "entry_idx": entry_idx,
                "exit_idx": None,
                "opened_ts": opened_ts,
                "closed_ts": now_ms(),
                "risk_amount": float(risk_amount) if risk_amount > 0 else None,
                "fees": float(fill.get("fees", 0.0)),
                "slippage_cost": float(fill.get("slippage_cost", 0.0)),
                "gross": float(fill.get("gross", 0.0)),
                "pnl": pnl,
                "pnl_r": (pnl / float(risk_amount)) if risk_amount > 0 else None,
                "exit_reason": "restart_seal",
                "synthetic": True,
                "cod": [],
                "exit_detail": {
                    "bars_held": None,
                    "sealed_at": float(last_close),
                },
            }
            if brackets:
                payload["brackets"] = brackets
            # Publish on the bus: the scribe's tap is still installed and
            # writes the durable ledger row; coroner/maestro/assayer skip
            # synthetic restart_seal records by exit_reason.
            engine.bus.publish(TOPICS.GATE_CLOSED, payload)
            print(f"[live:{self.symbol}] ORPHAN SEALED at stop: {side} "
                  f"qty={qty:.6f} entry={entry_price:.6f} -> "
                  f"{float(fill.get('exit_price', last_close)):.6f} "
                  f"pnl={pnl:+.2f} (synthetic restart_seal)",
                  file=sys.stderr)
        except Exception as exc:
            print(f"[live:{self.symbol}] orphan seal skipped: {exc!r}",
                  file=sys.stderr)

    def _already_settled(self, entry_price: float, qty: float) -> bool:
        """v6.0 (AUDIT-A3): dedupe restore-settlement against the durable
        ledger — a synthetic row (restart_seal / restart_settlement) with the
        same (entry_price, qty) means this orphan's round trip is already
        booked; restoring it again would double-charge the exit. Tolerances
        are exact-price-tight (1e-9) and qty-loose (1e-6) — good enough to
        distinguish siblings on the same symbol; never fatal."""
        candidates = []
        try:
            root = Path(RUNS_ROOT)
            if not root.is_absolute():
                candidates.append(Path(__file__).resolve().parents[2] / root / self.symbol / "trades.jsonl")
            candidates.append(root / self.symbol / "trades.jsonl")
        except Exception:
            return False
        tol_p = abs(entry_price) * 1e-9 + 1e-12
        tol_q = abs(qty) * 1e-6 + 1e-12
        for path in candidates:
            try:
                if not path.is_file():
                    continue
                with open(path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except Exception:
                            continue
                        if not isinstance(rec, dict):
                            continue
                        if not (rec.get("synthetic") or str(rec.get("exit_reason", "") or "")
                                in ("restart_settlement", "restart_seal")):
                            continue
                        rp, rq = rec.get("entry_price"), rec.get("qty")
                        if isinstance(rp, (int, float)) and isinstance(rq, (int, float)) \
                                and not isinstance(rp, bool) and not isinstance(rq, bool) \
                                and abs(float(rp) - entry_price) <= tol_p \
                                and abs(float(rq) - qty) <= tol_q:
                            return True
            except Exception:
                continue
        return False

    def run(self) -> None:
        feed: Optional[LiveFeed] = None
        try:
            config = Config.load(self.config_path)
            # Per-symbol journal sessions: <RUNS_ROOT>/<SYMBOL>/session-*/
            # (v5.3.2-exp: ENNEAD_RUNS_ROOT keeps instances' journals apart)
            config.set("scribe.journal_dir", f"{RUNS_ROOT}/{self.symbol}")
            feed = LiveFeed(
                self.symbol,
                interval=self.interval,
                warmup=self.warmup,
                poll_secs=self.poll_secs,
                stop_event=self.stop_event,
            )
            cell: Dict[str, Any] = {"engine": None}
            bar_no = {"n": 0}

            def wrapped_feed():
                """Yield candles; after each one (engine has fully processed
                it once the next pull happens) refresh the symbol snapshot."""
                for candle in feed:
                    yield candle
                    bar_no["n"] += 1
                    # v6.0 (AUDIT-A4): flush a restore settlement queued by
                    # _restore_state — right here, after the FIRST bar, when
                    # the scribe's tap is installed (engine.run() installed it
                    # before pulling this very candle). Publishing during
                    # restore meant the journal never saw the settlement.
                    _pend = getattr(self, "_pending_settlement", None)
                    if _pend is not None:
                        self._pending_settlement = None
                        try:
                            _eng = cell.get("engine") or engine
                            _eng.bus.publish(TOPICS.GATE_CLOSED, _pend)
                        except Exception as exc:
                            print(f"[live:{self.symbol}] settlement journal "
                                  f"flush failed: {exc!r}", file=sys.stderr)
                    eng = cell["engine"]
                    if eng is None:
                        continue
                    # v5.3 (F1/I2): the warm-up replay just completed when
                    # exactly `warmup` candles have been consumed — inject
                    # the persisted learner/tally state NOW (the engine
                    # thread is parked on this very generator: race-free).
                    if bar_no["n"] == feed.warmup:
                        try:
                            self._restore_post_warmup(eng)
                        except Exception as exc:
                            print(f"[live:{self.symbol}] post-warmup "
                                  f"injection error: {exc!r}", file=sys.stderr)
                    # during the warm-up burst only snapshot every Nth bar
                    in_warmup = bar_no["n"] <= feed.warmup
                    if in_warmup and bar_no["n"] % WARMUP_SNAPSHOT_EVERY != 0:
                        continue
                    try:
                        self.sink(self.symbol, symbol_snapshot(
                            self.symbol, eng, feed, self.t0, cum=self._cum))
                    except Exception as exc:  # the snapshot must never kill the engine
                        print(f"[live:{self.symbol}] snapshot error: {exc!r}",
                              file=sys.stderr)

            engine = EnneadEngine(
                config, wrapped_feed(), log_tag=f"live:{self.symbol}",
            )
            cell["engine"] = engine
            self._restore_state(engine)
            self.report = engine.run()  # blocks until the feed stops
            # v5.3 (RS — stop-time orphan seal): if the engine stopped with
            # an open position, settle it mark-to-market NOW, while the
            # account/bots/bus are all still alive — the durable ledger row
            # is written by the scribe's still-installed tap, the synthetic
            # record is excluded by coroner/maestro/assayer/_ledger_tallies,
            # and the account books stay consistent across the restart
            # (no more phantom-fee drift). Key-gated
            # engine.seal_orphan_on_stop (default 0 = v5.2 "left open").
            if int(config.get("engine.seal_orphan_on_stop", 0) or 0):
                try:
                    seal_close = 0.0
                    stats = feed.stats() if feed is not None else {}
                    seal_close = float(stats.get("last_close") or 0.0)
                    if seal_close <= 0.0:
                        rows = feed.window_candles(1) if feed is not None else []
                        if rows:
                            seal_close = float(rows[0][4])
                    self._seal_open_position(engine, seal_close)
                except Exception as exc:
                    print(f"[live:{self.symbol}] seal path error: {exc!r}",
                          file=sys.stderr)
            # final snapshot from this thread: engine is parked, race-free
            if feed is not None:
                try:
                    self.sink(self.symbol, symbol_snapshot(
                        self.symbol, engine, feed, self.t0, cum=self._cum))
                except Exception:
                    pass
        except Exception as exc:  # engine crash: mark and surface
            self.error = repr(exc)
            print(f"[live:{self.symbol}] ENGINE ERROR: {self.error}", file=sys.stderr)


class LiveSupervisor:
    """Owns the runners, the state dict and the atomic state writer."""

    def __init__(
        self,
        symbols: list[str],
        config_path: Path,
        state_path: Path,
        interval: str,
        warmup: int,
        poll_secs: float,
        write_every: float,
        max_run_secs: Optional[float] = None,
    ) -> None:
        self.symbols = symbols
        self.config_path = config_path
        self.state_path = state_path
        self.interval = interval
        self.warmup = warmup
        self.poll_secs = poll_secs
        self.write_every = write_every
        self.max_run_secs = max_run_secs
        self.stop_event = threading.Event()
        self.started_ts = time.time()
        self._lock = threading.Lock()
        self._per_symbol: Dict[str, Dict[str, Any]] = {}
        self.runners: Dict[str, SymbolRunner] = {}
        self._stopping = False
        self._booted = False
        # v4.0 (DEBUG-W2 A5): capture the previous durable state BEFORE any
        # write can clobber it, and seed the per-symbol map so the boot write
        # preserves dashboard continuity instead of flashing an empty doc.
        self._prev_persist: Dict[str, Dict[str, Any]] = {}
        # v5.0 (DURABLE-LEDGER): reconcile every symbol's cum tallies with
        # the append-only per-symbol trade ledger BEFORE the runners are
        # built — the ledger is the surviving record; the persist block is
        # only a 2s-granularity cache of it.
        try:
            if Path(state_path).exists():
                with open(state_path, "r", encoding="utf-8") as fh:
                    prev = json.load(fh)
                prev_per = prev.get("per_symbol") or {}
                for sym in self.symbols:
                    snap = prev_per.get(sym) or {}
                    p = snap.get("persist") or {}
                    led = _ledger_tallies(sym, BASE)
                    if led is not None and p:
                        # whichever of (persist cache, durable ledger) saw
                        # more real trades wins — the ledger cannot go
                        # backwards, the 2s cache can.
                        if led["trades"] > int(p.get("cum_trades", 0) or 0):
                            p = dict(p)
                            p["cum_trades"] = led["trades"]
                            p["cum_wins"] = max(
                                int(p.get("cum_wins", 0) or 0), led["wins"])
                            p["cum_losses"] = max(
                                int(p.get("cum_losses", 0) or 0), led["losses"])
                            print(
                                f"[live] {sym}: cum tallies reconciled from the "
                                f"durable ledger -> trades={led['trades']} "
                                f"W={led['wins']} L={led['losses']}",
                                file=sys.stderr,
                            )
                    if p:
                        self._prev_persist[sym] = p
                    if snap:
                        seeded = dict(snap)
                        seeded["alive"] = False
                        seeded["restarting"] = True
                        self._per_symbol[sym] = seeded
        except Exception as exc:
            print(f"[live] previous state unavailable (fresh boot): {exc!r}",
                  file=sys.stderr)

    # -- snapshot sink (called from engine threads) ---------------------------

    def _sink(self, symbol: str, snap: Dict[str, Any]) -> None:
        with self._lock:
            self._per_symbol[symbol] = snap

    # -- state writing ---------------------------------------------------------

    def build_state(self, status: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            per = {s: dict(self._per_symbol.get(s) or _dead_default(s))
                   for s in self.symbols}
        # patch runner status (dead / errored / stopped)
        for sym, snap in per.items():
            runner = self.runners.get(sym)
            if runner is None:
                continue
            if runner.error:
                snap["alive"] = False
                snap["error"] = runner.error
            elif not runner.is_alive() and runner.report is not None:
                snap["alive"] = False  # clean finish (feed stopped)
        meta = {
            "mode": "dry-live",
            "pid": os.getpid(),
            "started_ts": self.started_ts,
            "interval": self.interval,
            "status": status,
        }
        if not per or all(not v.get("candles") for v in per.values()):
            if status:
                doc = empty_state(meta)
                doc["engine_status"] = status
                return doc
            return empty_state(meta)
        return aggregate_snapshot(per, meta)

    def write_state(self, status: Optional[str] = None) -> None:
        state = self.build_state(status)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, default=str)
        os.replace(tmp, self.state_path)

    # -- lifecycle ---------------------------------------------------------------

    def start(self) -> None:
        for sym in self.symbols:
            runner = SymbolRunner(
                sym, self.config_path, self.interval, self.warmup,
                self.poll_secs, self.stop_event, self._sink,
                state_path=self.state_path,
                prev_persist=self._prev_persist.get(sym),
            )
            self.runners[sym] = runner
            runner.start()

    def stop(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        self.stop_event.set()  # feeds end -> engines finish -> reports written
        deadline = time.time() + 45
        for runner in self.runners.values():
            runner.join(timeout=max(1.0, deadline - time.time()))
        self.write_state("stopped")  # final state: alive=False everywhere

    def run_forever(self) -> None:
        # v4.0 (DEBUG-W2 A5): the boot write now PRESERVES the previous
        # per-symbol blocks (seeded alive=False in __init__) instead of
        # clobbering the durable state the runners were about to restore.
        # The old empty-first-write made the whole F8 restore path dead code.
        self.write_state("starting")
        self._booted = True
        self.start()
        try:
            while not self.stop_event.is_set():
                self.write_state()
                if self.max_run_secs and time.time() - self.started_ts >= self.max_run_secs:
                    print("[live] max_run_secs reached — stopping cleanly")
                    break
                self.stop_event.wait(self.write_every)
        finally:
            self.stop()


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="ennead-live", description="ENNEAD dry-live supervisor (paper only)")
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,DOGEUSDT")
    ap.add_argument("--config", default=str(BASE / "ennead" / "configs" / "live.json"))
    ap.add_argument("--interval", default="1m")
    ap.add_argument("--warmup", type=int, default=350)
    ap.add_argument("--poll", type=float, default=12.0)
    ap.add_argument("--write-every", type=float, default=2.0)
    ap.add_argument("--state", default=str(BASE / "ennead" / "live" / "state.json"))
    ap.add_argument("--max-run-secs", type=float, default=None,
                    help="optional wall-clock cap (testing)")
    args = ap.parse_args(argv)

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    if not symbols:
        ap.error("no symbols given")

    state_path = Path(args.state)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    # v4.0 (DEBUG-W2 F): single-instance guard — two supervisors writing the
    # same state.json flap the dashboard and duplicate sessions. The lock
    # file is held for the process lifetime (released by the OS on death).
    lock_path = state_path.with_suffix(".lock")
    lock_fh = open(lock_path, "w")
    try:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(
            f"[live] another ENNEAD supervisor already holds {lock_path} — exiting",
            file=sys.stderr,
        )
        return 0

    # v4.3 (REVIVE-FIX): the supervisor itself now publishes its pid right
    # after winning the lock. The old flow left engine.pid to whoever spawned
    # us — the start script wrote `$!` (the pid of the short-lived setsid
    # wrapper, dead within seconds), so every liveness check that trusted
    # engine.pid (scripts/ennead-live-start.sh, /api/engine/ensure,
    # revive_stack.sh) false-negated a LIVE engine and kept spawning
    # duplicates that the flock had to eat. Only the true lock holder ever
    # writes this file, so it can never hold a dying dupe's pid.
    pid_path = state_path.parent / "engine.pid"
    try:
        pid_path.write_text(f"{os.getpid()}\n", encoding="utf-8")
    except Exception as exc:
        print(f"[live] could not write {pid_path}: {exc!r}", file=sys.stderr)

    supervisor = LiveSupervisor(
        symbols=symbols,
        config_path=Path(args.config),
        state_path=state_path,
        interval=args.interval,
        warmup=args.warmup,
        poll_secs=args.poll,
        write_every=args.write_every,
        max_run_secs=args.max_run_secs,
    )

    def _graceful(signum, _frame):  # noqa: ANN001
        print(f"[live] signal {signum} — graceful stop", file=sys.stderr)
        supervisor.stop_event.set()

    signal.signal(signal.SIGTERM, _graceful)
    signal.signal(signal.SIGINT, _graceful)
    signal.signal(signal.SIGHUP, _graceful)

    print(
        f"[live] ENNEAD dry-live starting — symbols={symbols} interval={args.interval} "
        f"warmup={args.warmup} state={args.state} pid={os.getpid()}",
        flush=True,
    )
    supervisor.run_forever()
    print("[live] stopped cleanly", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
