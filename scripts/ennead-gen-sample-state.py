"""Generate a REAL sample state.json for dashboard development.

Replays ~1100 REAL 1m candles per symbol through the full nine-bot engine
(live config) and captures the final snapshot via the very same builder
the dry-live supervisor uses — so the dashboard develops against the exact
production schema, with real trades, certificates, signals and feed stats.

For one symbol the window is truncated right after the last gate.opened so
the sample also contains an OPEN position (position card + live brackets).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ennead.core.config import Config
from ennead.core.events import TOPICS
from ennead.core.types import Candle
from ennead.data.livefeed import LiveFeed
from ennead.engine import EnneadEngine
from ennead.tools.live_state import aggregate_snapshot, symbol_snapshot

BASE = Path(__file__).resolve().parents[1]
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BARS = 1100


class ListFeedAdapter:
    """Duck-types the slice of LiveFeed the snapshot builder needs."""

    def __init__(self, symbol: str, candles: List[Candle]) -> None:
        self.symbol = symbol
        self.candles = candles
        self.warmup = len(candles)

    def stats(self) -> Dict[str, Any]:
        last = self.candles[-1] if self.candles else None
        return {
            "symbol": self.symbol,
            "interval": "1m",
            "source": "binance-futures",
            "bars_yielded": len(self.candles),
            "warmup_bars": len(self.candles),
            "fetch_errors": 0,
            "consecutive_errors": 0,
            "gaps": 0,
            "last_fetch_ok_ts": int(time.time() * 1000),
            "last_candle_ts": last.ts if last else 0,
            "last_close": last.close if last else 0.0,
            "stopped": True,
            "error": None,
        }

    def window_candles(self, n: int) -> List[List[float]]:
        return [
            [c.ts, c.open, c.high, c.low, c.close, c.volume, c.taker_buy, c.trades]
            for c in self.candles[-max(1, n):]
        ]


def fetch(symbol: str, bars: int) -> List[Candle]:
    feed = LiveFeed(symbol, warmup=bars)
    raw, _src = feed._fetch(bars)  # noqa: SLF001 — sample generator
    raw = raw[-bars:]
    return [
        Candle(idx=i, ts=c.ts, open=c.open, high=c.high, low=c.low, close=c.close,
               volume=c.volume, taker_buy=c.taker_buy, trades=c.trades)
        for i, c in enumerate(raw)
    ]


def run(symbol: str, candles: List[Candle]) -> EnneadEngine:
    config = Config.load(BASE / "ennead" / "configs" / "live.json")
    config.set("scribe.journal_dir", "runs/calib")
    engine = EnneadEngine(config, iter(candles))
    engine.run()
    return engine


def main() -> int:
    per: Dict[str, Dict[str, Any]] = {}
    truncated_done = False
    for sym in SYMBOLS:
        candles = fetch(sym, BARS)
        if len(candles) < 300:
            print(f"{sym}: only {len(candles)} bars — skipped")
            continue

        # Pass 1: full window — find the last gate.opened bar.
        engine = run(sym, candles)
        opens = [rec for rec in engine.bus.history(TOPICS.GATE_OPENED)]
        if opens and not truncated_done:
            open_idx = int(opens[-1][3].get("entry_idx", -1))
            if 60 < open_idx < len(candles) - 1:
                # Pass 2: truncate just after the open -> ends with live position.
                candles = candles[: open_idx + 2]
                engine = run(sym, candles)
                truncated_done = True
                print(f"{sym}: window truncated at bar {open_idx + 1} for an open position")

        feed = ListFeedAdapter(sym, candles)
        per[sym] = symbol_snapshot(sym, engine, feed, time.time() - 60)
        acc = per[sym]["account"]
        print(
            f"{sym}: bars={len(candles)} trades={len(per[sym]['trades'])} "
            f"pnl={acc['session_pnl']:+.2f} pos={'OPEN' if per[sym]['position'] else 'flat'} "
            f"signals={len(per[sym]['signals'])}"
        )

    state = aggregate_snapshot(per, {
        "mode": "dry-live", "pid": 0, "started_ts": time.time() - 60,
        "interval": "1m",
    })
    out = BASE / "ennead" / "live" / "state.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    import json

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, default=str)
    print(f"\nsample state written: {out} ({out.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
