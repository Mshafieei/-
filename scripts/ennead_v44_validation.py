#!/usr/bin/env python3
"""ENNEAD v4.4 VRC-CORE validation — honest A/B on REAL 1m candles.

Arms (same engine code; the ONLY difference is the detection core + its
theta profile, so the comparison isolates the signal-core effect):

  A) v4.3 classic — fovea.core=classic (v1 witnesses: EMA/flow/xtf),
     focus_threshold 0.40, theta_hi 0.45 / lo 0.12, cadence floor 0.42
  B) v4.4 vrc     — fovea.core=vrc (adaptive VRC core + payoff rings +
     edge/z/cost gates), focus_threshold 0.20, theta_hi 0.26 / lo 0.08,
     cadence floor 0.22 (the new live.json, verbatim)

Per symbol: 2000 fresh real 1m bars, first 350 replay as warm-up (mirrors
the live supervisor), 1650 bars live (~27.5h). Metrics: trades, WR, net,
fees, avg R, worst, cadence, plus fovea-side diagnostics (detections,
gate blocks, wasted focus) for each arm.

PAPER ONLY. stdlib only. Deterministic replay. No lookahead.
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
BARS = 2000
WARMUP = 350
DATA_DIR = BASE / "scripts" / "v43-validation-data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
OUT = BASE / "runs" / "vrc" / "v44_validation.json"

_SOURCES = [
    "https://fapi.binance.com/fapi/v1/klines",
    "https://api.binance.com/api/v3/klines",
    "https://data-api.binance.vision/api/v3/klines",
]


def _fetch_page(symbol: str, interval: str, limit: int, end_ms: int | None) -> List[dict]:
    for url in _SOURCES:
        try:
            q = f"symbol={symbol}&interval={interval}&limit={limit}"
            if end_ms:
                q += f"&endTime={end_ms}"
            req = urllib.request.Request(f"{url}?{q}",
                                         headers={"User-Agent": "ennead-v44-validation/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            return [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
                     "low": float(r[3]), "close": float(r[4]), "volume": float(r[5]),
                     "trades": int(r[8]), "taker_buy": float(r[9])} for r in doc]
        except Exception as exc:
            print(f"  [fetch] {url} failed: {exc!r}", file=sys.stderr)
    return []


def fetch_klines(symbol: str, total: int = BARS) -> List[Candle]:
    """Closed 1m candles (paginated, newest last); cached 25 min."""
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    now = int(time.time() * 1000)
    if cache.exists() and now - int(cache.stat().st_mtime * 1000) < 25 * 60 * 1000:
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
        if len(rows) >= total:
            return _rows_to_candles(rows[-total:])
    rows: List[dict] = []
    end_ms: int | None = None
    while len(rows) < total:
        page = _fetch_page(symbol, "1m", 1000, end_ms)
        if not page:
            break
        page = [r for r in page if int(r["ts"]) + 60_000 <= now]
        if not page:
            break
        rows = page + rows
        end_ms = int(page[0]["ts"]) - 60_000
    if len(rows) >= total:
        rows = rows[-total:]
        cache.write_text("\n".join(json.dumps(r) for r in rows))
    elif cache.exists():
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
        print(f"  [{symbol}] using STALE cache ({len(rows)} bars)", file=sys.stderr)
    else:
        raise RuntimeError(f"no data for {symbol}")
    return _rows_to_candles(rows[-total:])


def _rows_to_candles(rows: List[Dict[str, Any]]) -> List[Candle]:
    return [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                   low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                   taker_buy=float(r.get("taker_buy", 0.0)), trades=int(r.get("trades", 0)))
            for i, r in enumerate(rows)]


def replay(symbol: str, candles: List[Candle], arm: str) -> Dict[str, Any]:
    cfg = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())
    cfg["engine"]["warmup_bars"] = WARMUP
    if arm == "A_v43_classic":
        cfg["fovea"]["core"] = "classic"
        cfg["fovea"]["focus_threshold"] = 0.40
        cfg["fovea"]["ttl_bars"] = 6
        cfg["trigger"]["theta_hi"] = 0.45
        cfg["trigger"]["theta_lo"] = 0.12
        cfg["maestro"]["cadence"]["theta_floor"] = 0.42
        cfg["maestro"]["cadence"]["theta_cap"] = 0.7
        cfg["maestro"]["cadence"]["theta_step"] = 0.05
        cfg["maestro"]["cadence"]["target_trades_per_hour"] = 2.0
    # arm B: live.json verbatim (v4.4 VRC profile)
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(cfg, tf)
    tf.close()
    config = Config.load(Path(tf.name))
    config.set("scribe.journal_dir", f"runs/v44-validation/{symbol}-{arm}")

    def feed() -> Iterator[Candle]:
        yield from candles

    eng = EnneadEngine(config, feed(), log_tag=f"v44:{symbol}:{arm}")
    report = eng.run()
    trades = report["trades"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    live_bars = max(1, len(candles) - WARMUP)
    acc = report["account"]
    fov = report["bots"].get("fovea", {})
    fov_m = fov.get("metrics", {})
    Path(tf.name).unlink()
    pnls = [(t.get("pnl") or 0.0) for t in trades]
    return {
        "symbol": symbol,
        "trades": len(trades),
        "wins": wins,
        "wr": (wins / len(trades)) if trades else None,
        "net": acc["session_pnl"],
        "fees": acc["fees_total"],
        "worst": min(pnls) if pnls else 0.0,
        "best": max(pnls) if pnls else 0.0,
        "avg_r": (sum((t.get("pnl_r") or 0) for t in trades) / len(trades)) if trades else None,
        "tph": len(trades) / (live_bars / 60.0),
        "fovea": {
            "events_long": int(fov_m.get("events_long", 0)),
            "events_short": int(fov_m.get("events_short", 0)),
            "vrc_candidates": int(fov_m.get("vrc_candidates", 0)),
            "vrc_blocked_cost": int(fov_m.get("vrc_blocked_cost", 0)),
            "vrc_blocked_z": int(fov_m.get("vrc_blocked_z", 0)),
            "vrc_blocked_edge": int(fov_m.get("vrc_blocked_edge", 0)),
            "wasted_focus": int(fov_m.get("wasted_focus", 0)),
            "orientation_suspect": int(fov_m.get("orientation_suspect", 0)),
        },
    }


def main() -> int:
    print(f"ENNEAD v4.4 VRC-CORE validation — {BARS} real 1m bars/symbol, warmup {WARMUP}\n")
    arms = ["A_v43_classic", "B_v44_vrc"]
    results: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for sym in SYMBOLS:
        candles = fetch_klines(sym)
        print(f"[{sym}] {len(candles)} bars "
              f"({time.strftime('%m-%d %H:%M', time.gmtime(candles[0].ts/1000))} -> "
              f"{time.strftime('%m-%d %H:%M', time.gmtime(candles[-1].ts/1000))} UTC)")
        results[sym] = {arm: replay(sym, candles, arm) for arm in arms}

    print()
    hdr = f"{'':26s} {'tr':>4} {'WR':>6} {'net$':>10} {'fees$':>8} {'avgR':>7} {'worst$':>8} {'best$':>8} {'t/h':>5}"
    print(hdr)
    totals = {arm: {"tr": 0, "wins": 0, "net": 0.0, "fees": 0.0, "worst": 0.0, "best": 0.0}
              for arm in arms}
    for sym in SYMBOLS:
        for arm in arms:
            r = results[sym][arm]
            wr = f"{r['wr']*100:.0f}%" if r["wr"] is not None else "—"
            ar = f"{r['avg_r']:+.2f}" if r["avg_r"] is not None else "—"
            print(f"{sym+' '+arm:26s} {r['trades']:>4} {wr:>6} {r['net']:>+10.2f} "
                  f"{r['fees']:>8.2f} {ar:>7} {r['worst']:>8.2f} {r['best']:>8.2f} {r['tph']:>5.2f}")
            t = totals[arm]
            t["tr"] += r["trades"]; t["wins"] += r["wins"]; t["net"] += r["net"]
            t["fees"] += r["fees"]
            t["worst"] = min(t["worst"], r["worst"]); t["best"] = max(t["best"], r["best"])
    print()
    for arm in arms:
        t = totals[arm]
        wr = (t["wins"] / t["tr"] * 100) if t["tr"] else 0.0
        print(f"TOTAL {arm:22s} trades={t['tr']:>4}  WR={wr:5.1f}%  net=${t['net']:+,.2f}  "
              f"fees=${t['fees']:,.2f}  worst=${t['worst']:,.2f}  best=${t['best']:,.2f}")
    print()
    for sym in SYMBOLS:
        fa = results[sym]["A_v43_classic"]["fovea"]
        fb = results[sym]["B_v44_vrc"]["fovea"]
        print(f"[{sym}] A events L/S: {fa['events_long']}/{fa['events_short']} wasted: {fa['wasted_focus']}"
              f"  |  B events L/S: {fb['events_long']}/{fb['events_short']} "
              f"candidates: {fb['vrc_candidates']} blocked z/edge/cost: "
              f"{fb['vrc_blocked_z']}/{fb['vrc_blocked_edge']}/{fb['vrc_blocked_cost']} "
              f"wasted: {fb['wasted_focus']} orient_suspect: {fb['orientation_suspect']}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"\nsaved: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
