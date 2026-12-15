#!/usr/bin/env python3
"""ENNEAD v4.2 SILENCE-FIX validation — honest A/B on REAL 1m candles.

Replays each symbol through the full ten-bot engine twice with the CURRENT
live profile (v4.1 geometry + probe OFF vs v4.2 probe ON):

  A) probe.enabled=false  — v4.1 behaviour: fasting can deadlock into silence
  B) probe.enabled=true   — v4.2: the epsilon-greedy probe breaks the deadlock

Measures per symbol: trades, trades/h, WR, net PnL, fees, probes armed,
cadence reviews/adjustments, wasted focus. Prints a compact table + totals.

The warm-up split mirrors the live supervisor: first 350 bars replay as
warm-up (gate closed), then 650 bars "live" — the sandbox-recycled reality
of a dry-live session.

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
WARMUP = 350
DATA_DIR = BASE / "scripts" / "v4-validation-data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_SOURCES = [
    "https://fapi.binance.com/fapi/v1/klines",
    "https://api.binance.com/api/v3/klines",
    "https://data-api.binance.vision/api/v3/klines",
]


def fetch_klines(symbol: str, limit: int = 1000) -> List[Candle]:
    """Closed 1m candles from the public chain (no key); cached to disk."""
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    now = int(time.time() * 1000)
    # cache is fresh if younger than 30 minutes
    if cache.exists() and now - int(cache.stat().st_mtime * 1000) < 30 * 60 * 1000:
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
        if len(rows) >= limit:
            return _rows_to_candles(rows[:limit])
    for url in _SOURCES:
        try:
            req = urllib.request.Request(
                f"{url}?symbol={symbol}&interval=1m&limit={limit}",
                headers={"User-Agent": "ennead-v42-validation/1.0"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            rows = [
                {"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
                 "low": float(r[3]), "close": float(r[4]), "volume": float(r[5]),
                 "trades": int(r[8]), "taker_buy": float(r[9])}
                for r in doc
            ]
            rows = [r for r in rows if int(r["ts"]) + 60_000 <= now]  # closed only
            if len(rows) >= limit:
                cache.write_text("\n".join(json.dumps(r) for r in rows))
                return _rows_to_candles(rows[:limit])
        except Exception as exc:
            print(f"  [fetch] {url} failed: {exc!r}", file=sys.stderr)
    # stale cache as last resort
    if cache.exists():
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
        print(f"  [{symbol}] using STALE cache ({len(rows)} bars)", file=sys.stderr)
        return _rows_to_candles(rows[-limit:])
    raise RuntimeError(f"no data for {symbol}")


def _rows_to_candles(rows: List[Dict[str, Any]]) -> List[Candle]:
    out: List[Candle] = []
    for i, r in enumerate(rows):
        out.append(Candle(
            idx=i, ts=int(r["ts"]),
            open=float(r["open"]), high=float(r["high"]), low=float(r["low"]),
            close=float(r["close"]), volume=float(r["volume"]),
            taker_buy=float(r.get("taker_buy", 0.0)),
            trades=int(r.get("trades", 0)),
        ))
    return out


def replay(symbol: str, candles: List[Candle], probe_on: bool) -> Dict[str, Any]:
    cfg = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())
    cfg["engine"]["warmup_bars"] = WARMUP
    cfg.setdefault("assayer", {}).setdefault("probe", {})["enabled"] = probe_on
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(cfg, tf)
    tf.close()
    config = Config.load(Path(tf.name))
    config.set("scribe.journal_dir", f"runs/v42-validation/{symbol}")

    def feed() -> Iterator[Candle]:
        yield from candles

    eng = EnneadEngine(config, feed(), log_tag=f"val:{symbol}")
    report = eng.run()
    trades = report["trades"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    live_bars = max(1, len(candles) - WARMUP)
    hours = live_bars / 60.0
    acc = report["account"]
    asm = report["bots"]["assayer"].get("metrics", {})
    mz = report["bots"]["maestro"].get("metrics", {})
    fov = report["bots"]["fovea"].get("metrics", {})
    Path(tf.name).unlink()
    return {
        "symbol": symbol,
        "trades": len(trades),
        "wins": wins,
        "losses": len(trades) - wins,
        "wr": (wins / len(trades)) if trades else None,
        "net": acc["session_pnl"],
        "fees": acc["fees_total"],
        "tph": len(trades) / hours,
        "probes": asm.get("probes_used", 0.0),
        "cadence_reviews": mz.get("cadence_reviews", 0.0),
        "cadence_adj": mz.get("cadence_adjustments", 0.0),
        "wasted": fov.get("wasted_focus", 0.0),
        "avg_r": (sum((t.get("pnl_r") or 0) for t in trades) / len(trades)) if trades else None,
    }


def main() -> int:
    print(f"ENNEAD v4.2 SILENCE-FIX validation — {BARS} real 1m bars, warmup {WARMUP}\n")
    results: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for sym in SYMBOLS:
        candles = fetch_klines(sym, BARS)
        print(f"[{sym}] fetched {len(candles)} bars "
              f"({candles[0].ts} -> {candles[-1].ts})")
        results[sym] = {
            "A_v4.1_noprobe": replay(sym, candles, probe_on=False),
            "B_v4.2_probe": replay(sym, candles, probe_on=True),
        }

    def row(r: Dict[str, Any]) -> str:
        wr = f"{r['wr']*100:.0f}%" if r["wr"] is not None else "  —"
        ar = f"{r['avg_r']:+.2f}" if r["avg_r"] is not None else "  —"
        return (f"{r['trades']:>3}  {r['tph']:>5.1f}  {wr:>5}  "
                f"{r['net']:+9.2f}  {r['fees']:>7.2f}  {ar:>6}  "
                f"{int(r['probes']):>2}   {int(r['cadence_adj']):>2}")

    hdr = (f"{'':22s} {'tr':>3}  {'t/h':>5}  {'WR':>5}  {'net$':>9}  "
           f"{'fees$':>7}  {'avgR':>6}  {'prb':>2}  {'cad':>2}")
    for variant in ("A_v4.1_noprobe", "B_v4.2_probe"):
        print(f"\n=== {variant} ===")
        print(hdr)
        tot_t = tot_w = tot_l = 0
        tot_net = tot_fees = 0.0
        tot_probes = 0
        for sym in SYMBOLS:
            r = results[sym][variant]
            print(f"{sym:22s} {row(r)}")
            tot_t += r["trades"]; tot_w += r["wins"]; tot_l += r["losses"]
            tot_net += r["net"]; tot_fees += r["fees"]; tot_probes += int(r["probes"])
        print("-" * len(hdr))
        wr = tot_w / tot_t * 100 if tot_t else 0
        print(f"{'TOTAL':22s} {tot_t:>3}          {wr:>4.0f}%  {tot_net:+9.2f}  {tot_fees:>7.2f}  "
              f"probes={tot_probes}")

    out = BASE / "scripts" / "v42-silence-fix-results.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str))
    print(f"\nresults -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
