"""ENNEAD live feed — CLOSED candles from public exchange REST APIs.

Dry-live adapter for the nine-bot engine. Polls public kline endpoints
(no API key, no auth) and yields CLOSED bars only, in the exact shape the
engine already consumes (``Candle`` with a contiguous 0-based ``idx``).

Design contract (mirrors the engine's own rules):
  * CLOSED BARS ONLY — a kline is yielded only after its close_time has
    passed. The still-open bar is never handed to the bots (no lookahead
    by construction).
  * Contiguous ``idx`` — warm-up bars are idx 0..N-1, live bars continue
    N, N+1, ... exactly like ReplayFeed. ``idx`` is the bar distance the
    bots' cooldown/TTL math relies on.
  * Dedupe by open-time; a candle already yielded is never yielded twice
    (idempotent against overlapping REST windows).
  * Monotonic timestamps; a missing minute (rare exchange gap) is counted
    in ``gaps`` and reported through stats() — the dashboard shows it.
  * Source failover — a chain of public endpoints; on failure the next
    source is tried, and the active source sticks until it fails again.
    Each candle is taken from exactly one source, so OHLC is internally
    consistent.
  * ``stop_event`` — when set, the generator returns cleanly and the
    engine's normal teardown (session report etc.) runs.

Sources (all public, no auth):
  binance-futures  fapi.binance.com/fapi/v1/klines          (taker_buy ✓)
  binance-spot     api.binance.com/api/v3/klines            (taker_buy ✓)
  binance-vision   data-api.binance.vision/api/v3/klines    (taker_buy ✓)
  bybit-linear     api.bybit.com/v5/market/kline            (no taker_buy → 0)

stdlib only (urllib), so the engine stays dependency-free.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

from ..core.types import Candle

__all__ = ["LiveFeed", "SOURCE_IDS", "interval_ms"]

#: Public REST endpoints, tried in order (id, url, style).
_SOURCES: List[Dict[str, str]] = [
    {"id": "binance-futures", "url": "https://fapi.binance.com/fapi/v1/klines", "style": "binance"},
    {"id": "binance-spot", "url": "https://api.binance.com/api/v3/klines", "style": "binance"},
    {"id": "binance-vision", "url": "https://data-api.binance.vision/api/v3/klines", "style": "binance"},
    {"id": "bybit-linear", "url": "https://api.bybit.com/v5/market/kline", "style": "bybit"},
]

SOURCE_IDS: Tuple[str, ...] = tuple(s["id"] for s in _SOURCES)

_INTERVALS_MS: Dict[str, int] = {
    "1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000,
}


def interval_ms(interval: str) -> int:
    return _INTERVALS_MS.get(interval, 60_000)


def _http_get_json(url: str, timeout: float) -> Any:
    """GET a JSON document with a plain urllib request (no auth headers)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "ennead-live-feed/1.0", "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _binance_klines(
    url: str, symbol: str, interval: str, limit: int, timeout: float
) -> List[Candle]:
    """Binance-style klines: nested arrays, oldest first.

    [ open_time, open, high, low, close, volume, close_time, quote_vol,
      trades, taker_buy_base, taker_buy_quote, ignore ]
    """
    doc = _http_get_json(
        f"{url}?symbol={symbol}&interval={interval}&limit={limit}", timeout
    )
    out: List[Candle] = []
    now = int(time.time() * 1000)
    iv = interval_ms(interval)
    for row in doc:
        open_ts = int(row[0])
        close_ts = int(row[6]) if len(row) > 6 else open_ts + iv - 1
        # CLOSED BARS ONLY: the bar must be fully in the past. Binance's
        # close_time is open_time + interval - 1 ms; require it to have
        # passed with a small safety margin.
        if close_ts >= now - 250:
            continue
        out.append(
            Candle(
                idx=0,  # assigned by LiveFeed (contiguous enumeration)
                ts=open_ts,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
                taker_buy=float(row[9]) if len(row) > 9 else 0.0,
                trades=int(row[8]) if len(row) > 8 else 0,
            )
        )
    out.sort(key=lambda c: c.ts)
    return out


def _bybit_klines(
    url: str, symbol: str, interval: str, limit: int, timeout: float
) -> List[Candle]:
    """Bybit v5 klines: {result:{list:[[start, o, h, l, c, volume, turnover], ...]}}
    NEWEST FIRST. No taker-buy field (flow stream degrades to neutral)."""
    doc = _http_get_json(
        f"{url}?category=linear&symbol={symbol}&interval={interval}&limit={limit}",
        timeout,
    )
    rows = (doc.get("result") or {}).get("list") or []
    out: List[Candle] = []
    now = int(time.time() * 1000)
    iv = interval_ms(interval)
    for row in rows:
        open_ts = int(row[0])
        close_ts = open_ts + iv - 1
        if close_ts >= now - 250:
            continue
        out.append(
            Candle(
                idx=0,
                ts=open_ts,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
                taker_buy=0.0,  # not provided by Bybit — flow judge abstains
                trades=0,
            )
        )
    out.sort(key=lambda c: c.ts)
    return out


_FETCHERS = {"binance": _binance_klines, "bybit": _bybit_klines}


class LiveFeed:
    """Polling feed of CLOSED candles for one symbol.

    Yields warm-up history first (one burst), then live bars as they
    close. Deterministic idx enumeration, dedupe by open-time, source
    failover, and a clean stop via a threading.Event.
    """

    def __init__(
        self,
        symbol: str,
        interval: str = "1m",
        warmup: int = 350,
        poll_secs: float = 12.0,
        live_window: int = 8,
        timeout: float = 10.0,
        stop_event: Optional[threading.Event] = None,
        history_keep: int = 420,
        max_consecutive_errors: int = 40,
    ) -> None:
        self.symbol = symbol.upper()
        self.interval = interval
        self.warmup = warmup
        self.poll_secs = poll_secs
        self.live_window = live_window
        self.timeout = timeout
        self.stop_event = stop_event or threading.Event()
        self.max_consecutive_errors = max_consecutive_errors
        self._history: Deque[Candle] = deque(maxlen=max(2, history_keep))
        self._last_ts: int = -1          # newest open-time already yielded
        self._idx_counter: int = 0
        self._lock = threading.Lock()
        # -- stats (read by the snapshot writer from another thread) ------
        self._stats: Dict[str, Any] = {
            "symbol": self.symbol,
            "interval": interval,
            "source": None,
            "source_history": [],
            "bars_yielded": 0,
            "warmup_bars": 0,
            "fetch_errors": 0,
            "consecutive_errors": 0,
            "gaps": 0,
            "last_fetch_ok_ts": 0,
            "last_candle_ts": 0,
            "last_close": 0.0,
            "stopped": False,
            "error": None,
        }

    # -- fetching -------------------------------------------------------------

    def _fetch(self, limit: int) -> Tuple[List[Candle], Optional[str]]:
        """Fetch closed candles, walking the source chain on failure.
        Returns (candles, source_id) or ([], None) when every source failed."""
        tried: List[str] = []
        for src in _SOURCES:
            if self.stop_event.is_set():
                return [], None
            try:
                fetcher = _FETCHERS[src["style"]]
                candles = fetcher(src["url"], self.symbol, self.interval, limit, self.timeout)
                if candles:
                    self._stats["source"] = src["id"]
                    return candles, src["id"]
                tried.append(f"{src['id']}:empty")
            except Exception as exc:  # network/HTTP/parse — try next source
                tried.append(f"{src['id']}:{type(exc).__name__}")
        with self._lock:
            self._stats["fetch_errors"] += 1
            self._stats["consecutive_errors"] += 1
            self._stats["source_history"] = (self._stats["source_history"] + tried)[-12:]
        return [], None

    def _new_closed(self, candles: List[Candle]) -> List[Candle]:
        """Deduplicate against what was already yielded AND within the batch;
        keep only NEW closed bars strictly newer than the last yielded
        open-time. (Audit finding D-2: a source response carrying a repeated
        open-time must never yield the same bar twice.)"""
        fresh = [c for c in candles if c.ts > self._last_ts]
        fresh.sort(key=lambda c: c.ts)
        seen: set = set()
        out: List[Candle] = []
        for c in fresh:
            if c.ts in seen:
                continue
            seen.add(c.ts)
            out.append(c)
        return out

    # -- public read API (snapshot writer) ------------------------------------

    def stats(self) -> Dict[str, Any]:
        """Thread-safe copy of the feed stats (for the dashboard snapshot)."""
        with self._lock:
            return dict(self._stats)

    def window_candles(self, n: int) -> List[List[float]]:
        """The last n yielded candles as compact rows [ts,o,h,l,c,v,tb,n]."""
        with self._lock:
            take = list(self._history)[-max(1, n):]
        return [
            [c.ts, c.open, c.high, c.low, c.close, c.volume, c.taker_buy, c.trades]
            for c in take
        ]

    # -- the generator (engine's pull loop) ------------------------------------

    def _emit(self, candle: Candle) -> Candle:
        """Assign the next contiguous idx, record history, bump stats."""
        out = Candle(
            idx=self._idx_counter,
            ts=candle.ts,
            open=candle.open,
            high=candle.high,
            low=candle.low,
            close=candle.close,
            volume=candle.volume,
            taker_buy=candle.taker_buy,
            trades=candle.trades,
        )
        self._idx_counter += 1
        with self._lock:
            self._history.append(out)
            self._stats["bars_yielded"] = self._idx_counter
            self._stats["last_candle_ts"] = out.ts
            self._stats["last_close"] = out.close
            if self._last_ts > 0 and out.ts - self._last_ts > interval_ms(self.interval):
                self._stats["gaps"] += 1
        self._last_ts = out.ts
        return out

    def __iter__(self):
        # -- 1. warm-up: one burst of closed history -------------------------
        # Ask for a couple extra klines: the newest one in the response is
        # usually the still-open bar and is dropped by the closed-only rule,
        # so warmup+2 requested -> at least `warmup` CLOSED bars delivered.
        try:
            candles, _src = self._fetch(max(50, min(1000, self.warmup + 2)))
        except Exception:  # pragma: no cover — _fetch already swallows
            candles = []
        if candles:
            candles = candles[-self.warmup :] if len(candles) > self.warmup else candles
            with self._lock:
                self._stats["warmup_bars"] = 0
            for c in self._new_closed(candles):
                yield self._emit(c)
                if self.stop_event.is_set():
                    return
            with self._lock:
                self._stats["warmup_bars"] = self._idx_counter
                self._stats["consecutive_errors"] = 0
                self._stats["last_fetch_ok_ts"] = int(time.time() * 1000)

        # -- 2. live: poll for newly closed bars ------------------------------
        while not self.stop_event.is_set():
            candles, _src = self._fetch(self.live_window)
            if candles:
                fresh = self._new_closed(candles)
                for c in fresh:
                    yield self._emit(c)
                    if self.stop_event.is_set():
                        return
                with self._lock:
                    self._stats["consecutive_errors"] = 0
                    self._stats["last_fetch_ok_ts"] = int(time.time() * 1000)
                if fresh:
                    continue  # caught up quickly; poll again soon
            with self._lock:
                if self._stats["consecutive_errors"] >= self.max_consecutive_errors:
                    self._stats["error"] = (
                        f"feed exhausted: {self._stats['consecutive_errors']} "
                        "consecutive fetch failures"
                    )
                    self._stats["stopped"] = True
                if self._stats.get("stopped"):
                    return
            # sleep in small slices so stop_event is honored promptly
            deadline = time.monotonic() + self.poll_secs
            while time.monotonic() < deadline and not self.stop_event.is_set():
                time.sleep(min(0.5, max(0.05, deadline - time.monotonic())))
        with self._lock:
            self._stats["stopped"] = True
