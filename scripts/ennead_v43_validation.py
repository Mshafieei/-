#!/usr/bin/env python3
"""ENNEAD v4.3 AUTOPSY-FIX validation — honest A/B/C on REAL 1m candles.

Arms (all three run the SAME patched engine code, so the comparison
isolates the strategy-geometry effect; cost-aware sizing is a permanent
risk-accounting fix present in every arm):

  A) v4.2 geometry   — breath 0.35/0.65/1.6, no loss-cooldown, no veto
  B) v4.3 geometry   — breath 0.55/1.15/2.0, loss-cooldown 8, veto 0.35
  C) v4.3 + quality  — B plus theta_hi 0.45 / cadence floor 0.42

Per symbol: 2000 fresh real 1m bars, first 350 replay as warm-up (mirrors
the live supervisor), 1650 bars live (~27.5h). Metrics: trades, WR, net
PnL, fees, avg R, worst trade, cost-fraction of risk.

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
BARS = 2000
WARMUP = 350
DATA_DIR = BASE / "scripts" / "v43-validation-data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
OUT = BASE / "runs" / "autopsy" / "v43_validation.json"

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
                                         headers={"User-Agent": "ennead-v43-validation/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            return [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
                     "low": float(r[3]), "close": float(r[4]), "volume": float(r[5]),
                     "trades": int(r[8]), "taker_buy": float(r[9])} for r in doc]
        except Exception as exc:
            print(f"  [fetch] {url} failed: {exc!r}", file=sys.stderr)
    return []


def fetch_klines(symbol: str, total: int = BARS) -> List[Candle]:
    """Closed 1m candles (paginated, newest last); cached 30 min."""
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    now = int(time.time() * 1000)
    if cache.exists() and now - int(cache.stat().st_mtime * 1000) < 30 * 60 * 1000:
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
        if len(rows) >= total:
            return _rows_to_candles(rows[-total:])
    rows: List[dict] = []
    end_ms: int | None = None
    while len(rows) < total:
        page = _fetch_page(symbol, "1m", 1000, end_ms)
        if not page:
            break
        page = [r for r in page if int(r["ts"]) + 60_000 <= now]  # closed only
        if not page:
            break
        rows = page + rows  # prepend (pages walk backwards in time)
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
    if arm == "A_v42_geometry":
        cfg["breath"]["min_sl_pct"] = 0.35
        cfg["breath"]["min_tp_pct"] = 0.65
        cfg["breath"]["max_tp_pct"] = 1.6
        cfg["gatekeeper"]["loss_entry_cooldown_bars"] = 0
        cfg["gatekeeper"]["max_cost_frac_of_risk"] = 999.0  # veto off
    elif arm == "C_v43_quality":
        cfg["trigger"]["theta_hi"] = 0.45
        cfg["maestro"]["cadence"]["theta_floor"] = 0.42
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(cfg, tf)
    tf.close()
    config = Config.load(Path(tf.name))
    config.set("scribe.journal_dir", f"runs/v43-validation/{symbol}-{arm}")

    def feed() -> Iterator[Candle]:
        yield from candles

    eng = EnneadEngine(config, feed(), log_tag=f"v43:{symbol}:{arm}")
    report = eng.run()
    trades = report["trades"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    live_bars = max(1, len(candles) - WARMUP)
    acc = report["account"]
    gk = report["bots"]["gatekeeper"].get("metrics", {})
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
        "avg_r": (sum((t.get("pnl_r") or 0) for t in trades) / len(trades)) if trades else None,
        "tph": len(trades) / (live_bars / 60.0),
        "vetoed_cost": int(gk.get("rejected_cost_dominant_bracket", 0.0)),
    }


def main() -> int:
    print(f"ENNEAD v4.3 AUTOPSY-FIX validation — {BARS} real 1m bars/symbol, warmup {WARMUP}\n")
    arms = ["A_v42_geometry", "B_v43_geometry", "C_v43_quality"]
    results: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for sym in SYMBOLS:
        candles = fetch_klines(sym)
        print(f"[{sym}] {len(candles)} bars "
              f"({time.strftime('%m-%d %H:%M', time.gmtime(candles[0].ts/1000))} -> "
              f"{time.strftime('%m-%d %H:%M', time.gmtime(candles[-1].ts/1000))} UTC)")
        results[sym] = {arm: replay(sym, candles, arm) for arm in arms}

    print()
    hdr = f"{'':24s} {'tr':>4} {'WR':>6} {'net$':>10} {'fees$':>8} {'avgR':>7} {'worst$':>8} {'t/h':>5} {'veto':>4}"
    print(hdr)
    totals = {arm: {"tr": 0, "wins": 0, "net": 0.0, "fees": 0.0, "veto": 0, "worst": 0.0}
              for arm in arms}
    for sym in SYMBOLS:
        for arm in arms:
            r = results[sym][arm]
            wr = f"{r['wr']*100:.0f}%" if r["wr"] is not None else "—"
            ar = f"{r['avg_r']:+.2f}" if r["avg_r"] is not None else "—"
            print(f"{sym+' '+arm:24s} {r['trades']:>4} {wr:>6} {r['net']:>+10.2f} "
                  f"{r['fees']:>8.2f} {ar:>7} {r['worst']:>8.2f} {r['tph']:>5.1f} {r['vetoed_cost']:>4}")
            t = totals[arm]
            t["tr"] += r["trades"]; t["wins"] += r["wins"]; t["net"] += r["net"]
            t["fees"] += r["fees"]; t["veto"] += r["vetoed_cost"]
            t["worst"] = min(t["worst"], r["worst"])
    print()
    for arm in arms:
        t = totals[arm]
        wr = (t["wins"] / t["tr"] * 100) if t["tr"] else 0.0
        print(f"TOTAL {arm:20s} trades={t['tr']:>4}  WR={wr:5.1f}%  net=${t['net']:+,.2f}  "
              f"fees=${t['fees']:,.2f}  worst=${t['worst']:,.2f}  vetoed={t['veto']}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"\nsaved: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
