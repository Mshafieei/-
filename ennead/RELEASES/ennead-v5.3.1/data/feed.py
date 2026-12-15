"""ENNEAD market feeds.

Feeds are deterministic iterators of Candle (1m bars). Two sources:
  * SyntheticFeed — regime-switching microstructure generator (seeded).
    Used for demos and reproducible research. Deterministic per (seed, bars).
  * ReplayFeed   — replays a JSONL file of closed bars (fields:
    ts, open, high, low, close, volume, taker_buy, trades).

No third-party imports. Everything is stdlib.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Iterator, List, Optional

from ..core.types import Candle

_JSON_FIELDS = ("ts", "open", "high", "low", "close", "volume", "taker_buy", "trades")


class SyntheticFeed:
    """Regime-switching synthetic 1m bars.

    Three regimes — quiet, trend, chop — switch as a Markov chain
    (p_switch per bar). Within a bar, 4 intrabar sub-steps synthesize OHLC.
    taker_buy correlates with the bar return (order-flow proxy) and volume
    correlates with |return| (activity proxy). Seeded => fully replayable.
    """

    REGIMES = {
        "quiet": {"drift": 0.0, "vol": 0.00035},
        "trend": {"drift": 0.00016, "vol": 0.00055},
        "chop":  {"drift": 0.0, "vol": 0.00085},
    }

    def __init__(
        self,
        bars: int = 800,
        seed: int = 7,
        start_price: float = 100.0,
        ts0: int = 1_700_000_000_000,
        switch_p: float = 0.012,
        bar_seconds: int = 60,
    ) -> None:
        self._bars = bars
        self._rng = random.Random(seed)
        self._price = start_price
        self._ts = ts0
        self._switch_p = switch_p
        self._bar_seconds = bar_seconds
        self._regime = "quiet"
        self._regime_hist: List[str] = []

    # -- one bar ------------------------------------------------------------

    def _next_regime(self) -> str:
        if self._rng.random() < self._switch_p:
            options = [r for r in self.REGIMES if r != self._regime]
            self._regime = self._rng.choice(options)
        return self._regime

    def _make_candle(self, idx: int) -> Candle:
        regime = self._next_regime()
        self._regime_hist.append(regime)
        p = self.REGIMES[regime]
        o = self._price
        # 4 intrabar sub-steps -> OHLC
        hi, lo = o, o
        cur = o
        for _ in range(4):
            step = self._rng.gauss(p["drift"] / 4.0, p["vol"] / 2.0)
            cur = cur * (1.0 + step)
            hi = max(hi, cur)
            lo = min(lo, cur)
        c = cur
        self._price = c
        ret = (c - o) / o if o else 0.0
        volume = max(50.0, 400.0 * abs(ret) * 200.0 + self._rng.uniform(60.0, 240.0))
        kappa = 0.22 if abs(ret) > 1e-12 else 0.0
        tb_share = 0.5 + kappa * (1 if ret > 0 else -1) + self._rng.uniform(-0.06, 0.06)
        tb_share = min(0.85, max(0.15, tb_share))
        taker_buy = volume * tb_share
        trades = max(8, int(volume / 9.0))
        candle = Candle(
            idx=idx, ts=self._ts, open=o, high=max(hi, o, c),
            low=min(lo, o, c), close=c,
            volume=round(volume, 2), taker_buy=round(taker_buy, 2), trades=trades,
        )
        self._ts += self._bar_seconds * 1000
        return candle

    def __iter__(self) -> Iterator[Candle]:
        for i in range(self._bars):
            yield self._make_candle(i)


class ReplayFeed:
    """Replay bars from a JSONL file (one JSON object per line)."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        if not self._path.exists():
            raise FileNotFoundError(f"replay file not found: {self._path}")

    def __iter__(self) -> Iterator[Candle]:
        idx = 0
        with open(self._path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if not all(k in row for k in _JSON_FIELDS):
                    raise ValueError(f"line {idx} missing fields: {line[:80]}")
                yield Candle(
                    idx=idx,
                    ts=int(row["ts"]),
                    open=float(row["open"]), high=float(row["high"]),
                    low=float(row["low"]), close=float(row["close"]),
                    volume=float(row.get("volume", 0.0)),
                    taker_buy=float(row.get("taker_buy", 0.0)),
                    trades=int(row.get("trades", 0)),
                )
                idx += 1


def build_feed(kind: str, **kwargs) -> Iterator[Candle]:
    """Factory: kind in {"synthetic", "replay"}."""
    if kind == "synthetic":
        return SyntheticFeed(
            bars=int(kwargs.get("bars", 800)),
            seed=int(kwargs.get("seed", 7)),
            start_price=float(kwargs.get("start_price", 100.0)),
        )
    if kind == "replay":
        return ReplayFeed(kwargs["path"])
    raise ValueError(f"unknown feed kind: {kind}")
