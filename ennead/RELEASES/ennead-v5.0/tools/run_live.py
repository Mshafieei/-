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
from ..data.livefeed import LiveFeed
from ..engine import EnneadEngine
from .live_state import aggregate_snapshot, empty_state, symbol_snapshot

BASE = Path(__file__).resolve().parents[2]

#: Snapshot cadence during the warm-up burst (bars are near-instant there).
WARMUP_SNAPSHOT_EVERY = 10


def _ledger_tallies(symbol: str, base: Path) -> Optional[Dict[str, int]]:
    """v5.0 (DURABLE-LEDGER): count REAL closed trades from the durable
    per-symbol ledger runs/live/<SYM>/trades.jsonl.

    The persist block's cum_* tallies are written by the engine every ~2s,
    but a sandbox recycle between two writes, or a fresh-boot state read
    failure, could still lose them — the 2026-12-11 "dashboard shows zero
    trades" incident. The append-only ledger is the source of truth:
    whichever of (persist cum, ledger count) is larger wins. Synthetic
    restart settlements are excluded (flagged by Scribe v5.0 S1)."""
    try:
        path = base / "runs" / "live" / symbol / "trades.jsonl"
        if not path.exists():
            return None
        trades = wins = losses = 0
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if rec.get("synthetic"):
                    continue  # mark-to-market settlement, not a strategy outcome
                pnl = rec.get("pnl")
                if not isinstance(pnl, (int, float)) or isinstance(pnl, bool):
                    continue
                trades += 1
                if pnl > 0:
                    wins += 1
                elif pnl < 0:
                    losses += 1
        return {"trades": trades, "wins": wins, "losses": losses}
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
            print(f"[live:{self.symbol}] restored: cash={acc.cash:.2f} "
                  f"peak={acc.peak:.2f} consec={m.get('consec') or 0} "
                  f"cum_trades={self._cum['trades']}"
                  f"{' HALTED(until bar ' + str(getattr(engine.maestro, '_resume_idx', '?')) + ')' if m.get('halted') else ''}",
                  file=sys.stderr)
            # v4.2 (SILENCE-FIX E6): settle an INHERITED open position at
            # the last close, mark-to-market. The old restore only carried
            # cash/peak/fees — an open position (entry fee already counted)
            # silently vanished: its round-trip outcome never hit the
            # account. Settling realizes gross - exit fee - entry fee so
            # the books stay honest, and publishes a synthetic gate.closed
            # so Coroner/Assayer/Scribe see the outcome.
            pos = p.get("position")
            last_close = p.get("last_close")
            if isinstance(pos, dict) and isinstance(last_close, (int, float)) and last_close > 0:
                try:
                    side = str(pos.get("side"))
                    qty = float(pos.get("qty", 0.0) or 0.0)
                    entry_price = float(pos.get("entry_price", 0.0) or 0.0)
                    entry_fee = float(pos.get("fee", 0.0) or 0.0)
                    if qty > 0 and entry_price > 0 and side in ("long", "short"):
                        direction = 1.0 if side == "long" else -1.0
                        slip = last_close * acc.slippage_bps / 10_000.0
                        exit_price = last_close - slip if side == "long" else last_close + slip
                        exit_fee = abs(exit_price * qty) * acc.fee_bps / 10_000.0
                        gross = (exit_price - entry_price) * qty * direction
                        pnl = gross - exit_fee - entry_fee
                        acc.cash += pnl
                        acc.realized += pnl
                        acc.peak = max(acc.peak, acc.cash)
                        engine.bus.publish(TOPICS.GATE_CLOSED, {
                            "id": f"restored-{self.symbol}",
                            "position_id": f"restored-{self.symbol}",
                            "side": side, "qty": qty,
                            "entry_price": entry_price, "exit_price": exit_price,
                            "fees": exit_fee + entry_fee,
                            "gross": gross, "pnl": pnl,
                            "pnl_r": None,
                            "entry_idx": None, "exit_idx": None,
                            "exit_reason": "restart_settlement",
                            "exit_detail": {"bars_held": None, "settled_at": float(last_close)},
                        })
                        print(
                            f"[live:{self.symbol}] inherited position settled "
                            f"mark-to-market: {side} qty={qty:.6f} entry={entry_price:.2f} "
                            f"-> {exit_price:.2f} pnl={pnl:+.2f}",
                            file=sys.stderr,
                        )
                except Exception as exc:
                    print(f"[live:{self.symbol}] position settlement skipped: {exc!r}",
                          file=sys.stderr)
        except Exception as exc:
            print(f"[live:{self.symbol}] restore skipped: {exc!r}", file=sys.stderr)

    def config_get_cooldown(self) -> int:
        try:
            cfg = Config.load(self.config_path)
            return int(cfg.get("maestro.tilt_cooldown_bars", 60) or 60)
        except Exception:
            return 60

    def run(self) -> None:
        feed: Optional[LiveFeed] = None
        try:
            config = Config.load(self.config_path)
            # Per-symbol journal sessions: runs/live/<SYMBOL>/session-*/
            config.set("scribe.journal_dir", f"runs/live/{self.symbol}")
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
                    eng = cell["engine"]
                    if eng is None:
                        continue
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
