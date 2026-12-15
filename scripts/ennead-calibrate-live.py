"""Calibrate the ENNEAD engine on REAL 1m candles (dry-live readiness check).

For each symbol: fetch ~1100 closed 1m bars from the live feed chain, run the
FULL nine-bot engine over them at several focus_threshold values, and report
detections / proposals / opens / closes / PnL. This tells us whether the
synthetic-calibrated defaults fire at all on real microstructure, and which
threshold gives a healthy dry-live cadence.

Run:  python3 scripts/ennead-calibrate-live.py [--bars 1100] [--symbols ...]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Iterator, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ennead.core.config import Config
from ennead.core.types import Candle
from ennead.data.livefeed import LiveFeed
from ennead.engine import EnneadEngine

DEFAULT_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BASE = Path(__file__).resolve().parents[1]


def fetch_real(symbol: str, bars: int) -> List[Candle]:
    """Fetch closed bars and re-index them contiguously (idx 0..n-1)."""
    feed = LiveFeed(symbol, warmup=bars, poll_secs=1.0)
    candles, _src = feed._fetch(bars)  # noqa: SLF001 — calibration helper
    candles = candles[-bars:]
    return [
        Candle(idx=i, ts=c.ts, open=c.open, high=c.high, low=c.low,
               close=c.close, volume=c.volume, taker_buy=c.taker_buy,
               trades=c.trades)
        for i, c in enumerate(candles)
    ]


def run_engine(candles: List[Candle], threshold: float) -> dict:
    config = Config.load(BASE / "ennead" / "configs" / "default.json")
    config.set("fovea.focus_threshold", threshold)
    config.set("scribe.journal_dir", "runs/calib")  # keep calibration apart
    engine = EnneadEngine(config, iter(candles))
    return engine.run()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", type=int, default=1100)
    ap.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    ap.add_argument("--thresholds", default="0.55,0.62,0.68")
    args = ap.parse_args()

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    thresholds = [float(t) for t in args.thresholds.split(",")]

    for sym in symbols:
        candles = fetch_real(sym, args.bars)
        if len(candles) < 300:
            print(f"{sym}: only {len(candles)} bars fetched — skipped")
            continue
        closes = [c.close for c in candles]
        print(
            f"\n=== {sym} — {len(candles)} real 1m bars "
            f"({time.strftime('%H:%M', time.gmtime(candles[0].ts / 1000))}→"
            f"{time.strftime('%H:%M', time.gmtime(candles[-1].ts / 1000))} UTC) "
            f"close {closes[0]:.4f}→{closes[-1]:.4f} "
            f"({(closes[-1] / closes[0] - 1) * 100:+.2f}%) ==="
        )
        for th in thresholds:
            t0 = time.time()
            rep = run_engine(candles, th)
            acc = rep["account"]
            trades = rep["trades"]
            wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
            counts = rep["journal"]["by_topic"]
            det = counts.get("fovea.detection", 0)
            prop = counts.get("trigger.proposal", 0)
            rej = counts.get("gate.rejected", 0)
            print(
                f"  th={th:.2f}: det={det:3d} prop={prop:3d} open={len(trades):3d} "
                f"rej={rej:3d} | wins={wins} losses={len(trades) - wins} "
                f"pnl={acc['session_pnl']:+9.2f} fees={acc['fees_total']:7.2f} "
                f"| {time.time() - t0:.1f}s"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
