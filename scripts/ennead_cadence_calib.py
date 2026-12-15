#!/usr/bin/env python3
"""ENNEAD cadence calibration — replay REAL Binance 1m candles through the
full 9-bot engine with several candidate "high-trade-count" profiles and
report which one delivers the target scalping cadence.

Run from /home/z/my-project:
  python3 scripts/ennead_cadence_calib.py
"""
from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ennead.core.config import Config
from ennead.core.types import Candle
from ennead.data.livefeed import _binance_klines
from ennead.engine import EnneadEngine

BASE = Path(__file__).resolve().parents[1]
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
SOURCES = [
    ("binance-futures", "https://fapi.binance.com/fapi/v1/klines"),
    ("binance-spot", "https://api.binance.com/api/v3/klines"),
    ("binance-vision", "https://data-api.binance.vision/api/v3/klines"),
]


def fetch(symbol: str, limit: int = 1000) -> List[Candle]:
    rows: List[Candle] = []
    for _name, url in SOURCES:
        try:
            rows = _binance_klines(url, symbol, "1m", limit, timeout=10.0)
            if rows:
                break
        except Exception:
            continue
    if not rows:
        raise RuntimeError(f"all klines sources failed for {symbol}")
    rows = rows[-limit:]
    out: List[Candle] = []
    for i, c in enumerate(rows):
        out.append(Candle(
            idx=i, ts=c.ts, open=c.open, high=c.high, low=c.low,
            close=c.close, volume=c.volume, taker_buy=c.taker_buy,
            trades=c.trades,
        ))
    return out


class ListFeed:
    """Feed the engine from an in-memory candle list."""

    def __init__(self, candles: List[Candle]) -> None:
        self._candles = candles

    def __iter__(self) -> Iterator[Candle]:
        return iter(self._candles)


def deep_set(cfg: dict, path: str, value: Any) -> None:
    node = cfg
    parts = path.split(".")
    for p in parts[:-1]:
        node = node.setdefault(p, {})
    node[parts[-1]] = value


def run_profile(name: str, base_cfg: dict, overrides: Dict[str, Any],
                data: Dict[str, List[Candle]]) -> Dict[str, Any]:
    import contextlib
    import io

    cfg = copy.deepcopy(base_cfg)
    for path, value in overrides.items():
        deep_set(cfg, path, value)
    # journal to scratch so we never pollute runs/live
    deep_set(cfg, "scribe.journal_dir", f"/tmp/ennead-cal/{name}")
    config = Config(cfg)

    per_sym: List[Dict[str, Any]] = []
    halt_lines: List[str] = []
    t0 = time.time()
    for sym in SYMBOLS:
        engine = EnneadEngine(config, ListFeed(data[sym]))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            report = engine.run()
        for line in err.getvalue().splitlines():
            if "HALT" in line:
                halt_lines.append(f"{sym}: {line[:110]}")
        acct = report["account"]
        trades = report["trades"]
        bars = report["session"]["bars"]
        wins = sum(1 for t in trades if t.get("pnl", 0) > 0)
        losses = sum(1 for t in trades if t.get("pnl", 0) <= 0)
        hours = bars / 60.0
        per_sym.append({
            "sym": sym,
            "bars": bars,
            "trades": len(trades),
            "per_hour": round(len(trades) / hours, 1) if hours > 0 else 0.0,
            "wins": wins,
            "losses": losses,
            "pnl": round(acct["session_pnl"], 2),
            "fees": round(acct["fees_total"], 2),
            "avg_hold_bars": round(
                sum(t.get("exit_detail", {}).get("bars_held", 0) for t in trades)
                / max(1, len(trades)), 1),
        })
    total_trades = sum(p["trades"] for p in per_sym)
    total_hours = sum(p["bars"] for p in per_sym) / 60.0
    agg_pnl = sum(p["pnl"] for p in per_sym)
    wins = sum(p["wins"] for p in per_sym)
    losses = sum(p["losses"] for p in per_sym)
    out = {
        "profile": name,
        "overrides": overrides,
        "per_symbol": per_sym,
        "total_trades": total_trades,
        "per_hour_per_symbol": round(total_trades / max(0.01, total_hours) / len(SYMBOLS), 1),
        "win_rate": round(wins / max(1, wins + losses), 3),
        "agg_pnl_per_10k": round(agg_pnl, 2),
        "halts": halt_lines,
        "secs": round(time.time() - t0, 1),
    }
    print(json.dumps({k: v for k, v in out.items() if k != "halts"},
                     ensure_ascii=False))
    for h in halt_lines[:8]:
        print("   HALT:", h)
    return out


def main() -> int:
    base_cfg = json.loads((BASE / "ennead/configs/live.json").read_text())

    print("fetching real 1m klines from Binance futures ...")
    data: Dict[str, List[Candle]] = {}
    for sym in SYMBOLS:
        candles = fetch(sym, 1000)
        data[sym] = candles
        print(f"  {sym}: {len(candles)} closed bars "
              f"({candles[0].ts} .. {candles[-1].ts})")

    profiles: List[Dict[str, Any]] = [
        {
            "name": "P4-scalper-lab",
            "overrides": {
                # entry side: lower gates, faster re-arm
                "fovea.focus_threshold": 0.42,
                "fovea.cooldown_bars": 2,
                "fovea.conflict_gap_bars": 2,
                "fovea.ttl_bars": 10,
                "trigger.theta_hi": 0.45,
                "trigger.theta_lo": 0.12,
                "trigger.refractory_bars": 2,
                # exit side: recycle positions fast
                "echo.max_hold_bars": 12,
                "echo.eval_period": 2,
                "echo.exit_support": 0.50,
                "echo.freshness_bars": 4,
                "echo.stale_decay": 0.85,
                # economics: small risk, small notional -> fee drag shrinks
                "gatekeeper.risk_per_trade_pct": 0.25,
                "gatekeeper.max_notional_x": 2.0,
                # halt budgets realistic for a high-count paper scalper
                "maestro.daily_loss_halt_pct": 10.0,
                "maestro.tilt_halt_losses": 5,
                "maestro.tilt_cooldown_bars": 20,
                # cadence: aim high, governor steers theta_hi automatically
                "maestro.cadence.target_trades_per_hour": 10.0,
                "maestro.cadence.review_every_bars": 6,
                "immune.max_open_bars": 40,
            },
        },
        {
            "name": "P5-scalper-lab-safe",
            "overrides": {
                "fovea.focus_threshold": 0.45,
                "fovea.cooldown_bars": 3,
                "fovea.conflict_gap_bars": 3,
                "fovea.ttl_bars": 12,
                "trigger.theta_hi": 0.48,
                "trigger.theta_lo": 0.15,
                "trigger.refractory_bars": 3,
                "echo.max_hold_bars": 15,
                "echo.eval_period": 2,
                "echo.exit_support": 0.52,
                "gatekeeper.risk_per_trade_pct": 0.25,
                "gatekeeper.max_notional_x": 2.0,
                "maestro.daily_loss_halt_pct": 10.0,
                "maestro.tilt_halt_losses": 5,
                "maestro.tilt_cooldown_bars": 20,
                "maestro.cadence.target_trades_per_hour": 8.0,
                "maestro.cadence.review_every_bars": 6,
                "immune.max_open_bars": 40,
            },
        },
        {
            "name": "P6-machine-gun",
            "overrides": {
                "fovea.focus_threshold": 0.40,
                "fovea.cooldown_bars": 1,
                "fovea.conflict_gap_bars": 2,
                "fovea.ttl_bars": 8,
                "trigger.theta_hi": 0.42,
                "trigger.theta_lo": 0.10,
                "trigger.refractory_bars": 1,
                "echo.max_hold_bars": 8,
                "echo.eval_period": 2,
                "echo.exit_support": 0.48,
                "echo.freshness_bars": 3,
                "echo.stale_decay": 0.82,
                "breath.min_sl_pct": 0.15,
                "breath.min_tp_pct": 0.22,
                "gatekeeper.risk_per_trade_pct": 0.15,
                "gatekeeper.max_notional_x": 1.5,
                "maestro.daily_loss_halt_pct": 12.0,
                "maestro.tilt_halt_losses": 6,
                "maestro.tilt_cooldown_bars": 15,
                "maestro.cadence.target_trades_per_hour": 15.0,
                "maestro.cadence.review_every_bars": 4,
                "immune.max_open_bars": 30,
            },
        },
    ]

    results = []
    for p in profiles:
        results.append(run_profile(p["name"], base_cfg, p["overrides"], data))

    print("\n=== SUMMARY (sorted by per-symbol hourly cadence) ===")
    for r in sorted(results, key=lambda x: -x["per_hour_per_symbol"]):
        print(f"{r['profile']:24s} trades={r['total_trades']:4d} "
              f"per_h_per_sym={r['per_hour_per_symbol']:5.1f} "
              f"win={r['win_rate']:5.1%} pnl={r['agg_pnl_per_10k']:8.2f} "
              f"({r['secs']}s)")
    out_path = BASE / "scripts/cadence_calib_results.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"\nfull results -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
