#!/usr/bin/env python3
"""ENNEAD v4 validation — honest A/B/C replay on REAL 1m candles.

Fetches ~1000 recent closed 1m bars per symbol from the public Binance
chain (the same endpoints the live feed uses), then replays each symbol
through the full ten-bot engine three times:

  A) v3 profile  — the parameters that produced the losing live session
                   (theta_hi 0.45, echo 8/0.45/2/3/0.85, cadence floor
                   0.45 == theta_hi, entry_cd 6, max_tp 3.0) with the
                   assayer NEUTRALIZED (weights 0) so it measures the OLD
                   strategy, not the old code.
  B) v4 profile  — the repaired geometry (theta_hi 0.38, echo 30/0.38/4/8/
                   0.92, cadence floor 0.36, entry_cd 4, max_tp 1.6) with
                   the assayer NEUTRALIZED — isolates the geometry fix.
  C) v4 + assayer — full v4: geometry fix + the information-payback lens
                   pricing every desire credit.

Prints a compact per-symbol and aggregate table: trades/h, WR, net, fees,
gross (net+fees+slippage), avg R, wasted focus, cadence adjustments.

PAPER ONLY. stdlib only. Deterministic replay.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterator, List

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.core.config import Config  # noqa: E402
from ennead.core.types import Candle  # noqa: E402
from ennead.engine import EnneadEngine  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BARS = 1000
DATA_DIR = BASE / "scripts" / "v4-validation-data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_SOURCES = [
    "https://fapi.binance.com/fapi/v1/klines",
    "https://api.binance.com/api/v3/klines",
    "https://data-api.binance.vision/api/v3/klines",
]


def fetch_klines(symbol: str, limit: int = 1000) -> List[Candle]:
    """Closed 1m candles from the public chain (no key)."""
    now = int(time.time() * 1000)
    for url in _SOURCES:
        try:
            req = urllib.request.Request(
                f"{url}?symbol={symbol}&interval=1m&limit={limit}",
                headers={"User-Agent": "ennead-v4-validation/1.0"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            out: List[Candle] = []
            for row in doc:
                close_ts = int(row[6])
                if close_ts >= now - 250:
                    continue  # still-open bar — closed bars only
                out.append(Candle(
                    idx=0, ts=int(row[0]),
                    open=float(row[1]), high=float(row[2]),
                    low=float(row[3]), close=float(row[4]),
                    volume=float(row[5]), taker_buy=float(row[9]) if len(row) > 9 else 0.0,
                    trades=int(row[8]) if len(row) > 8 else 0,
                ))
            if out:
                out.sort(key=lambda c: c.ts)
                return out
        except Exception as exc:
            print(f"  [fetch] {url} failed: {exc!r}", file=sys.stderr)
    return []


def load_or_fetch(symbol: str) -> List[Candle]:
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    if cache.exists():
        out = []
        for line in cache.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                out.append(Candle(idx=0, ts=r["ts"], open=r["open"], high=r["high"],
                                  low=r["low"], close=r["close"], volume=r["volume"],
                                  taker_buy=r["taker_buy"], trades=r["trades"]))
        return out
    candles = fetch_klines(symbol, BARS + 2)
    if not candles:
        return []
    candles = candles[-BARS:]
    with open(cache, "w", encoding="utf-8") as fh:
        for c in candles:
            fh.write(json.dumps({
                "ts": c.ts, "open": c.open, "high": c.high, "low": c.low,
                "close": c.close, "volume": c.volume, "taker_buy": c.taker_buy,
                "trades": c.trades,
            }) + "\n")
    return candles


# ---- config profiles -------------------------------------------------------

V3_OVERRIDES = {
    # the losing live profile (2026-12-09)
    "trigger.theta_hi": 0.45, "trigger.theta_lo": 0.20, "trigger.refractory_bars": 1,
    "echo.exit_support": 0.45, "echo.eval_period": 2, "echo.max_hold_bars": 8,
    "echo.freshness_bars": 3, "echo.stale_decay": 0.85,
    "breath.max_tp_pct": 3.0, "breath.favorable_p": 80,
    "gatekeeper.entry_cooldown_bars": 6,
    "coroner.cooldown_bars": 6,
    "maestro.cadence.theta_floor": 0.45, "maestro.cadence.theta_cap": 0.85,
    "maestro.cadence.target_trades_per_hour": 4.0,
    # assayer neutralized
    "assayer.mult_w_level": 0.0, "assayer.mult_w_slope": 0.0, "assayer.mult_w_trade": 0.0,
}

V4_NO_ASSAYER = {
    "trigger.theta_hi": 0.38, "trigger.theta_lo": 0.12, "trigger.refractory_bars": 2,
    "echo.exit_support": 0.38, "echo.eval_period": 4, "echo.max_hold_bars": 30,
    "echo.freshness_bars": 8, "echo.stale_decay": 0.92,
    "breath.max_tp_pct": 1.6, "breath.favorable_p": 78,
    "gatekeeper.entry_cooldown_bars": 4,
    "coroner.cooldown_bars": 8,
    "maestro.cadence.theta_floor": 0.36, "maestro.cadence.theta_cap": 0.70,
    "maestro.cadence.target_trades_per_hour": 2.0,
    # assayer neutralized
    "assayer.mult_w_level": 0.0, "assayer.mult_w_slope": 0.0, "assayer.mult_w_trade": 0.0,
}

V4_FULL = {
    "trigger.theta_hi": 0.38, "trigger.theta_lo": 0.12, "trigger.refractory_bars": 2,
    "echo.exit_support": 0.38, "echo.eval_period": 4, "echo.max_hold_bars": 30,
    "echo.freshness_bars": 8, "echo.stale_decay": 0.92,
    "breath.max_tp_pct": 1.6, "breath.favorable_p": 78,
    "gatekeeper.entry_cooldown_bars": 4,
    "coroner.cooldown_bars": 8,
    "maestro.cadence.theta_floor": 0.36, "maestro.cadence.theta_cap": 0.70,
    "maestro.cadence.target_trades_per_hour": 2.0,
    # assayer LIVE (defaults from live.json)
}


def run_profile(name: str, symbol: str, candles: List[Candle], overrides: Dict[str, Any]) -> Dict[str, Any]:
    cfg = Config.load(str(BASE / "ennead" / "configs" / "live.json"))
    for path, value in overrides.items():
        cfg.set(path, value)
    tmpdir = tempfile.mkdtemp(prefix=f"v4val-{name}-{symbol}-")
    cfg.set("scribe.journal_dir", tmpdir)
    # warmup 350 of 1000 bars -> 650 live bars evaluated (like the real live split)
    # NOTE: the engine's idx contract (contiguous, 0-based) is assigned HERE —
    # LiveFeed/ReplayFeed do this in their own loops; passing raw idx=0 candles
    # collapses the whole run into "bar 0" (first validation round's bug).
    feed: Iterator[Candle] = (
        Candle(idx=i, ts=c.ts, open=c.open, high=c.high, low=c.low,
               close=c.close, volume=c.volume, taker_buy=c.taker_buy, trades=c.trades)
        for i, c in enumerate(candles)
    )
    engine = EnneadEngine(cfg, feed)
    report = engine.run()
    acc = report["account"]
    trades = report["trades"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    losses = len(trades) - wins
    live_bars = max(1, report["session"]["bars"] - 350)
    fovea_metrics = report["bots"]["fovea"]["metrics"]
    maestro_metrics = report["bots"]["maestro"]["metrics"]
    assayer_metrics = report["bots"]["assayer"]["metrics"]
    rs = [t.get("pnl_r") for t in trades if t.get("pnl_r") is not None]
    return {
        "profile": name, "symbol": symbol,
        "bars": report["session"]["bars"], "live_bars": live_bars,
        "trades": len(trades), "wins": wins, "losses": losses,
        "wr": round(wins / len(trades), 3) if trades else None,
        "trades_per_h": round(len(trades) * 60.0 / live_bars, 2),
        "net": round(acc["session_pnl"], 2),
        "fees": round(acc["fees_total"], 2),
        "slip": round(acc["slippage_total"], 2),
        "gross": round(acc["session_pnl"] + acc["fees_total"] + acc["slippage_total"], 2),
        "avg_r": round(sum(rs) / len(rs), 3) if rs else None,
        "wasted_focus": int(fovea_metrics.get("wasted_focus", 0)),
        "detections": int(fovea_metrics.get("events_long", 0) + fovea_metrics.get("events_short", 0)),
        "cadence_adj": int(maestro_metrics.get("cadence_adjustments", 0)),
        "cadence_pinned": int(maestro_metrics.get("cadence_pinned", 0)),
        "assayer_mult": round(float(assayer_metrics.get("value_multiplier", 1.0) or 1.0), 3),
        "assayer_payback": assayer_metrics.get("info_payback_bps"),
        "assayer_verdict": {0.0: "warming", 1.0: "neutral", 2.0: "paying", 3.0: "fasting"}.get(
            float(assayer_metrics.get("verdict_code", 0.0) or 0.0), "?"),
    }


def main() -> int:
    print("=" * 100)
    print("ENNEAD v4 VALIDATION — real 1m candles, ten-bot engine, A/B/C replay")
    print("=" * 100)
    all_rows: List[Dict[str, Any]] = []
    for sym in SYMBOLS:
        candles = load_or_fetch(sym)
        if not candles:
            print(f"[{sym}] FETCH FAILED — skipping")
            continue
        print(f"\n[{sym}] {len(candles)} closed bars fetched")
        for name, overrides in (("A:v3", V3_OVERRIDES), ("B:v4-nolens", V4_NO_ASSAYER), ("C:v4+lens", V4_FULL)):
            row = run_profile(name, sym, candles, overrides)
            all_rows.append(row)
            print(
                f"  {row['profile']:<12} trades={row['trades']:>3} ({row['trades_per_h']:>5}/h) "
                f"W/L={row['wins']}/{row['losses']} WR={row['wr'] if row['wr'] is not None else '—'} "
                f"net={row['net']:>8.2f} fees={row['fees']:>7.2f} gross={row['gross']:>8.2f} "
                f"avgR={row['avg_r'] if row['avg_r'] is not None else '—':>6} "
                f"wasted={row['wasted_focus']:>3} adj={row['cadence_adj']}"
                + (f" lens=x{row['assayer_mult']} ({row['assayer_verdict']}, {row['assayer_payback']}bps)"
                   if name == "C:v4+lens" else "")
            )
    # aggregate
    print("\n" + "=" * 100)
    print("AGGREGATE (5 symbols)")
    print("=" * 100)
    for name in ("A:v3", "B:v4-nolens", "C:v4+lens"):
        rows = [r for r in all_rows if r["profile"] == name]
        if not rows:
            continue
        tr = sum(r["trades"] for r in rows)
        wn = sum(r["wins"] for r in rows)
        ls = sum(r["losses"] for r in rows)
        print(
            f"{name:<12} trades={tr:>3} ({sum(r['trades_per_h'] for r in rows):>6}/h) "
            f"W/L={wn}/{ls} WR={round(wn / tr, 3) if tr else '—'} "
            f"net={sum(r['net'] for r in rows):>9.2f} fees={sum(r['fees'] for r in rows):>8.2f} "
            f"gross={sum(r['gross'] for r in rows):>9.2f} "
            f"wasted={sum(r['wasted_focus'] for r in rows):>4} "
            f"adj={sum(r['cadence_adj'] for r in rows):>3} pinned={sum(r['cadence_pinned'] for r in rows):>3}"
        )
    out = BASE / "scripts" / "v4-validation-results.json"
    out.write_text(json.dumps(all_rows, indent=1, ensure_ascii=False, default=str))
    print(f"\nfull results: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
