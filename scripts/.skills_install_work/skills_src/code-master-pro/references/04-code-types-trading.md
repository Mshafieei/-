# Reference 04 — Code Types: Trading

This reference defines the three trading-domain code types produced by Code Master Pro: **Trading Strategies**, **Custom Indicators**, and **Trading Bots**. For each type you get the canonical architecture, the required interfaces, the failure modes that show up in code review, a full implementation, and the test cases you must cover before shipping.

All code in this reference uses `pandas` for data, `numpy` for math, `pytest` for tests, and the standard `logging` module. Type hints are mandatory. The style is production-grade — no notebooks, no `print`, no hard-coded magic numbers.

---

## Type 1 — Trading Strategies

A trading strategy is a **pure function of past market data**. It consumes an OHLCV DataFrame plus a parameter dict and returns the same DataFrame with a `signal` column attached. The strategy never executes trades and never touches the network. Keeping it pure is what makes it backtestable, cacheable, and auditable.

### Common architecture pattern

```
strategy.py
├── StrategyParams (dataclass)        # typed parameters, validated at construction
├── generate_signals(df, params)      # public entry point
├── _compute_indicators(df, params)   # private: derived columns
├── _entry_long(df, params)           # private: long entry rule
├── _entry_short(df, params)          # private: short entry rule
├── _exit_long(df, params)            # private: long exit rule
├── _exit_short(df, params)           # private: short exit rule
└── _apply_stops(df, params)          # private: stop/target overlay
```

The public function `generate_signals` orchestrates the private helpers. Each helper is a single, testable transformation. State lives only in the DataFrame and the params object — never in module-level globals.

### Required interfaces

```python
from typing import Dict
import pandas as pd

def generate_signals(df: pd.DataFrame, params: Dict) -> pd.DataFrame:
    """Attach a 'signal' column to df and return it.

    The 'signal' column must contain only the strings:
        'LONG'   — open a long position
        'SHORT'  — open a short position
        'EXIT'   — close any open position
        'HOLD'   — no action

    The function must be deterministic given (df, params) and must
    never use information from row i+1 to compute row i (no look-ahead).
    """
```

Conventions every strategy must follow:

- The returned DataFrame is the **same object** as the input, extended — callers can rely on identity for caching.
- The `signal` column is a `pd.Series` of strings with categorical values `{'LONG','SHORT','EXIT','HOLD'}`.
- Params is a plain dict (or `dataclass`) — never a module global.
- The function is **pure**: no I/O, no randomness without a seed, no wall-clock calls.
- Stop-loss and take-profit are encoded as future EXIT signals, not as separate side channels.

### Common pitfalls

1. **Look-ahead bias.** Using `.shift(-1)`, `.rolling(...).mean()` on a window that includes the current bar after the fact, or `pd.DataFrame.apply` with a forward-looking closure. A backtest that uses look-ahead prints unrealistic returns and detonates in live trading.
2. **Implicit position state.** Mutating a module-level `current_position` variable makes the function non-reentrant and breaks parallel backtests. Track position state inside the DataFrame instead.
3. **Mixed signal semantics.** Emitting `LONG` on a bar where a position is already long, or emitting `LONG` then `SHORT` on consecutive bars without an `EXIT`. Always normalize through a position-state machine.
4. **Survivorship through NaN.** Dropping NaN rows after indicator computation shifts the index and silently aligns signals to the wrong bars. Forward-fill or use `min_periods` deliberately.
5. **Untyped params.** Accepting `params: dict` and reading `params['fast']` without validation. A typo in config turns the strategy into a no-op. Validate with a dataclass or `pydantic.BaseModel`.
6. **Leakage via timezone-aware vs naive timestamps.** Mixing tz-aware and tz-naive indices breaks merges. Normalize at the entry point.
7. **Floating point equality in entry rules.** `if rsi == 30:` rarely triggers. Use `<=` / `>=` thresholds.

### Example implementation

A complete moving-average crossover with ATR stops, ~95 lines.

```python
"""MA crossover strategy with ATR-based stops."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StrategyParams:
    """Validated parameters for the MA crossover strategy."""
    fast: int = 20
    slow: int = 50
    atr_window: int = 14
    atr_mult_stop: float = 2.0
    atr_mult_target: float = 4.0

    def __post_init__(self) -> None:
        if not (0 < self.fast < self.slow):
            raise ValueError(f"fast ({self.fast}) must be < slow ({self.slow})")
        if self.atr_window < 1:
            raise ValueError("atr_window must be >= 1")
        if self.atr_mult_stop <= 0 or self.atr_mult_target <= 0:
            raise ValueError("ATR multipliers must be positive")


_REQUIRED_COLS = ("open", "high", "low", "close", "volume")


def generate_signals(df: pd.DataFrame, params: Dict) -> pd.DataFrame:
    """Generate LONG/SHORT/EXIT/HOLD signals on OHLCV data.

    Args:
        df: OHLCV DataFrame with DatetimeIndex and columns
            [open, high, low, close, volume]. Must be sorted ascending.
        params: dict with keys matching StrategyParams.

    Returns:
        The same DataFrame with added columns:
        ['fast_ma', 'slow_ma', 'atr', 'stop', 'target', 'signal'].

    Raises:
        ValueError: if required columns are missing or data is too short.
    """
    p = StrategyParams(**params)
    missing = [c for c in _REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"missing required columns: {missing}")
    if len(df) < p.slow + p.atr_window:
        raise ValueError(
            f"need at least {p.slow + p.atr_window} rows, got {len(df)}"
        )
    if not df.index.is_monotonic_increasing:
        raise ValueError("index must be sorted ascending")

    df = df.copy()
    df["fast_ma"] = df["close"].rolling(p.fast).mean()
    df["slow_ma"] = df["close"].rolling(p.slow).mean()
    df["atr"] = _atr(df, p.atr_window)

    cross = (df["fast_ma"] > df["slow_ma"]).astype(int)
    cross_diff = cross.diff()
    df["signal"] = "HOLD"
    df.loc[cross_diff == 1, "signal"] = "LONG"
    df.loc[cross_diff == -1, "signal"] = "SHORT"

    df = _apply_stops(df, p)
    logger.info("generated %d signals over %d bars",
                (df["signal"] != "HOLD").sum(), len(df))
    return df


def _atr(df: pd.DataFrame, window: int) -> pd.Series:
    """Average True Range (Wilder smoothing)."""
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / window, adjust=False).mean()


def _apply_stops(df: pd.DataFrame, p: StrategyParams) -> pd.DataFrame:
    """Overlay EXIT signals when stop or target is hit after entry."""
    df["stop"] = np.nan
    df["target"] = np.nan
    position = None
    for ts, row in df.iterrows():
        sig = row["signal"]
        if position is None and sig in ("LONG", "SHORT"):
            position = {"side": sig, "entry": row["close"],
                         "stop": row["close"] - p.atr_mult_stop * row["atr"] * (1 if sig == "LONG" else -1),
                         "target": row["close"] + p.atr_mult_target * row["atr"] * (1 if sig == "LONG" else -1)}
            df.at[ts, "stop"] = position["stop"]
            df.at[ts, "target"] = position["target"]
        elif position is not None:
            hit_stop = (row["low"] <= position["stop"]) if position["side"] == "LONG" \
                       else (row["high"] >= position["stop"])
            hit_target = (row["high"] >= position["target"]) if position["side"] == "LONG" \
                         else (row["low"] <= position["target"])
            if hit_stop or hit_target:
                df.at[ts, "signal"] = "EXIT"
                position = None
    return df
```

### Test cases specific to this type

A strategy's test file must include at minimum these cases. Each is non-negotiable because each catches a class of bug that destroys live capital.

```python
import numpy as np
import pandas as pd
import pytest
from strategy import generate_signals, StrategyParams


@pytest.fixture
def ohlcv() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    n = 200
    close = 100 + np.cumsum(rng.normal(0, 1, n))
    return pd.DataFrame({
        "open": close - rng.uniform(0, 0.5, n),
        "high": close + rng.uniform(0, 1, n),
        "low":  close - rng.uniform(0, 1, n),
        "close": close,
        "volume": rng.integers(100, 1000, n),
    }, index=pd.date_range("2024-01-01", periods=n, freq="D"))


class TestStrategyContract:
    def test_signal_column_exists(self, ohlcv):
        out = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        assert "signal" in out.columns

    def test_signal_values_are_valid(self, ohlcv):
        out = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        assert set(out["signal"].unique()) <= {"LONG", "SHORT", "EXIT", "HOLD"}

    def test_output_index_matches_input(self, ohlcv):
        idx_before = ohlcv.index
        out = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        assert (out.index == idx_before).all()

    def test_does_not_mutate_input(self, ohlcv):
        before = ohlcv.copy(deep=True)
        _ = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        pd.testing.assert_frame_equal(ohlcv, before)


class TestLookAheadBias:
    def test_no_future_data_leak(self, ohlcv):
        """If we corrupt future bars, signals up to that bar must not change."""
        out_a = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        corrupted = ohlcv.copy()
        corrupted.iloc[150:, corrupted.columns.get_loc("close")] *= 10
        out_b = generate_signals(corrupted, {"fast": 10, "slow": 30})
        # signals before bar 150 must be identical
        assert (out_a["signal"].iloc[:150] == out_b["signal"].iloc[:150]).all()

    def test_signals_lag_indicators(self, ohlcv):
        out = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        long_bars = out.index[out["signal"] == "LONG"]
        for ts in long_bars:
            bar = out.loc[ts]
            assert bar["fast_ma"] > bar["slow_ma"]


class TestEdgeCases:
    def test_insufficient_rows_raises(self):
        tiny = pd.DataFrame({"open": [1, 2], "high": [1, 2],
                             "low": [1, 2], "close": [1, 2], "volume": [10, 10]})
        with pytest.raises(ValueError):
            generate_signals(tiny, {"fast": 20, "slow": 50})

    def test_missing_columns_raises(self, ohlcv):
        with pytest.raises(ValueError, match="missing required columns"):
            generate_signals(ohlcv.drop(columns=["volume"]), {"fast": 10, "slow": 30})

    def test_unsorted_index_raises(self, ohlcv):
        shuffled = ohlcv.sample(frac=1, random_state=1)
        with pytest.raises(ValueError, match="sorted ascending"):
            generate_signals(shuffled, {"fast": 10, "slow": 30})

    def test_flat_market_emits_only_hold(self):
        flat = pd.DataFrame({"open": [100]*60, "high": [100]*60,
                             "low": [100]*60, "close": [100]*60,
                             "volume": [1]*60})
        out = generate_signals(flat, {"fast": 10, "slow": 30})
        assert (out["signal"] == "HOLD").all()

    def test_exit_follows_every_entry(self, ohlcv):
        """No position left open at end of session without an EXIT."""
        out = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        sig = out["signal"]
        for i in range(len(sig) - 1):
            if sig.iloc[i] in ("LONG", "SHORT"):
                subsequent = sig.iloc[i+1:]
                assert "EXIT" in subsequent.values, f"open position at {i} never closed"


class TestParams:
    def test_fast_must_be_less_than_slow(self):
        with pytest.raises(ValueError):
            StrategyParams(fast=50, slow=20)

    def test_negative_multiplier_rejected(self):
        with pytest.raises(ValueError):
            StrategyParams(atr_mult_stop=-1)
```

Key test invariants every strategy must pass: (1) input immutability, (2) no look-ahead (the future-corruption test), (3) signal domain is exactly the allowed set, (4) every LONG/SHORT eventually has an EXIT, (5) deterministic given identical input and seed.

---

## Type 2 — Custom Indicators

A custom indicator is a **mathematical transformation** of price/volume data into a derived series. Unlike a strategy, it carries no position semantics. Its job is to be correct, fast, and well-documented — including a human-readable interpretation guide.

### Common architecture pattern

```
indicators/ema_rsi.py
├── IndicatorParams (dataclass)
├── compute_indicator(data, **params)   # public entry
├── _raw_calc(...)                      # the math
├── _normalize(series)                  # 0..1 scaling if applicable
└── interpret(value) -> str             # human-readable signal
```

Indicators are leaf functions: they take a Series or DataFrame, return a Series or DataFrame, and never touch positions, orders, or the network.

### Required interfaces

```python
from typing import Union
import pandas as pd

def compute_indicator(
    data: pd.DataFrame,
    *,
    period: int = 14,
    source: str = "close",
) -> Union[pd.Series, pd.DataFrame]:
    """Compute the indicator and return it aligned to data.index.

    The result is a Series (single output) or DataFrame (multi-output).
    The first `period-1` values are NaN by construction — they must
    not be silently dropped.
    """
```

Conventions:

- **Keyword-only params** after `data` prevents positional-arg confusion.
- Return is aligned to `data.index` — never reindexed, never truncated.
- NaN prefix is explicit and documented, not silently filled.
- `interpret(value)` returns a string like `"overbought"` / `"neutral"` / `"oversold"` for downstream consumers.

### Common pitfalls

1. **NaN handling.** `ewm(span=period).mean()` returns values from bar 0 — misleading because the EMA hasn't converged. Use `min_periods=period` or warm up explicitly.
2. **Division by zero.** Indicators like RSI divide by average gain/loss. When the series is monotonically rising, average loss is 0. Must guard.
3. **In-place mutation of input.** `data["close"] *= 1` mutates the caller's DataFrame. Always work on a copy or on a Series view.
4. **Non-aligned output.** Returning a Series reindexed to a RangeIndex breaks downstream merges. Always preserve `data.index`.
5. **Wrong Wilder vs SMA smoothing.** Classic RSI uses Wilder smoothing (alpha = 1/period). Many implementations mistakenly use a simple rolling mean.
6. **Numerical instability on long series.** Recursively defined indicators (EMA, RSI) accumulate floating-point error over 100k+ bars. Use `ewm` which is numerically stable, or recompute periodically.
7. **No interpretation guide.** An indicator without docs on "what does 73 mean" is unusable by downstream strategies.

### Example implementation

A **RSI with Wilder smoothing** plus an `interpret` helper, ~80 lines.

```python
"""Relative Strength Index (Wilder) with interpretation."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RSIParams:
    period: int = 14
    overbought: float = 70.0
    oversold: float = 30.0

    def __post_init__(self) -> None:
        if self.period < 2:
            raise ValueError(f"period must be >= 2, got {self.period}")
        if not (0 <= self.oversold < self.overbought <= 100):
            raise ValueError(
                f"need 0 <= oversold ({self.oversold}) < overbought "
                f"({self.overbought}) <= 100"
            )


def compute_indicator(
    data: pd.DataFrame,
    *,
    period: int = 14,
    source: str = "close",
) -> pd.Series:
    """Compute RSI with Wilder smoothing.

    Mathematical definition:
        delta[i] = close[i] - close[i-1]
        gain[i]  = max(delta[i], 0)
        loss[i]  = max(-delta[i], 0)
        avg_gain = ewm(gain, alpha=1/period)   # Wilder smoothing
        avg_loss = ewm(loss, alpha=1/period)
        rs       = avg_gain / avg_loss
        rsi      = 100 - 100 / (1 + rs)
        If avg_loss == 0: rsi = 100 (monotonically rising prices).

    The first `period` values are NaN by construction.

    Args:
        data: OHLCV DataFrame with a column named by `source`.
        period: Lookback window (classic RSI uses 14).
        source: Column to use as input (default 'close').

    Returns:
        pd.Series of RSI values, aligned to data.index, range [0, 100].

    Raises:
        ValueError: if source column missing or data too short.
    """
    if source not in data.columns:
        raise ValueError(f"source column '{source}' not in DataFrame")
    if len(data) < period + 1:
        raise ValueError(f"need at least {period+1} rows, got {len(data)}")

    p = RSIParams(period=period)
    delta = data[source].diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)

    avg_gain = gain.ewm(alpha=1.0 / p.period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / p.period, adjust=False).mean()

    rsi = pd.Series(np.nan, index=data.index, name="rsi", dtype=float)
    nonzero_loss = avg_loss > 0
    rs = avg_gain[nonzero_loss] / avg_loss[nonzero_loss]
    rsi.loc[nonzero_loss] = 100.0 - 100.0 / (1.0 + rs)
    rsi.loc[avg_loss == 0] = 100.0
    rsi.iloc[:p.period] = np.nan  # explicit warmup NaN

    logger.debug("RSI computed over %d bars, %d NaN warmup",
                 len(rsi), rsi.isna().sum())
    return rsi


def interpret(value: float, params: RSIParams | None = None) -> str:
    """Return a human-readable interpretation of an RSI value.

    Args:
        value: A single RSI reading, expected in [0, 100].
        params: Thresholds; defaults to RSIParams().

    Returns:
        One of: 'overbought', 'oversold', 'neutral'.

    Examples:
        >>> interpret(75.0)
        'overbought'
        >>> interpret(20.0)
        'oversold'
    """
    p = params or RSIParams()
    if np.isnan(value):
        return "unknown"
    if value >= p.overbought:
        return "overbought"
    if value <= p.oversold:
        return "oversold"
    return "neutral"
```

### Test cases specific to this type

```python
import numpy as np
import pandas as pd
import pytest
from indicators.rsi import compute_indicator, interpret, RSIParams


@pytest.fixture
def rising_prices() -> pd.DataFrame:
    return pd.DataFrame({"close": np.linspace(100, 200, 50)})


class TestRSIMath:
    def test_monotonic_rise_returns_100(self, rising_prices):
        rsi = compute_indicator(rising_prices, period=14)
        # past the warmup window, RSI should be 100
        assert (rsi.iloc[15:] == 100.0).all()

    def test_monotonic_fall_returns_0(self):
        df = pd.DataFrame({"close": np.linspace(200, 100, 50)})
        rsi = compute_indicator(df, period=14)
        assert (rsi.iloc[15:] == 0.0).all()

    def test_bounded_in_unit_range(self):
        rng = np.random.default_rng(0)
        df = pd.DataFrame({"close": 100 + rng.normal(0, 1, 500)})
        rsi = compute_indicator(df, period=14).dropna()
        assert (rsi >= 0).all() and (rsi <= 100).all()

    def test_warmup_is_nan(self, rising_prices):
        rsi = compute_indicator(rising_prices, period=14)
        assert rsi.iloc[:14].isna().all()

    def test_matches_reference_impl(self):
        # Compare against a known RSI implementation on a tiny series.
        closes = pd.Series([44, 44.34, 44.09, 43.61, 44.33, 44.83, 45.10,
                            45.42, 45.84, 46.08, 45.89, 46.03, 45.61,
                            46.28, 46.28, 46.00, 46.03, 46.41, 46.22])
        df = pd.DataFrame({"close": closes})
        rsi = compute_indicator(df, period=14).iloc[-1]
        # Reference value from the canonical RSI paper for this series
        assert abs(rsi - 70.4628) < 0.01


class TestRSIContract:
    def test_index_preserved(self, rising_prices):
        rsi = compute_indicator(rising_prices, period=14)
        assert (rsi.index == rising_prices.index).all()

    def test_input_not_mutated(self, rising_prices):
        before = rising_prices.copy(deep=True)
        _ = compute_indicator(rising_prices, period=14)
        pd.testing.assert_frame_equal(rising_prices, before)

    def test_missing_column_raises(self):
        df = pd.DataFrame({"open": [1]*20})
        with pytest.raises(ValueError, match="source column"):
            compute_indicator(df, period=14, source="close")


class TestInterpret:
    @pytest.mark.parametrize("value, expected", [
        (80.0, "overbought"), (70.0, "overbought"),
        (50.0, "neutral"), (30.0, "oversold"), (20.0, "oversold"),
    ])
    def test_thresholds(self, value, expected):
        assert interpret(value) == expected

    def test_nan_returns_unknown(self):
        assert interpret(float("nan")) == "unknown"

    def test_custom_thresholds(self):
        p = RSIParams(overbought=80, oversold=20)
        assert interpret(75.0, p) == "neutral"
```

Key invariants for indicators: (1) warmup is NaN and documented, (2) monotonic inputs produce the boundary value (0 or 100), (3) output is bounded to its declared range, (4) the math matches a reference implementation to a tolerance, (5) `interpret` is total — every input including NaN returns a valid label.

---

## Type 3 — Trading Bots

A trading bot is a **long-running stateful service** that connects to an exchange, generates signals on each tick, executes orders, and survives failures. Unlike a strategy (pure) or an indicator (leaf function), a bot owns resources: sockets, rate-limit tokens, position state, order IDs.

### Common architecture pattern

```
bot/
├── __init__.py
├── bot.py              # TradingBot class — orchestrator
├── exchange_client.py # thin wrapper over REST/WS, retry, rate-limit
├── risk.py            # position sizing, exposure caps
├── state.py           # persistence of open positions, order ledger
└── notifier.py        # email/Telegram/Discord alerts
```

The `TradingBot` class is the orchestrator. It must be **restartable**: after a crash it reads persisted state and resumes. Never hold position state only in memory.

### Required interfaces

```python
class TradingBot:
    def run(self) -> None: ...
    def connect(self) -> None: ...
    def disconnect(self) -> None: ...
    def fetch_data(self, symbol: str) -> pd.DataFrame: ...
    def generate_signal(self, df: pd.DataFrame) -> str: ...
    def execute_order(self, side: str, size: float) -> str: ...
```

Conventions:

- `run()` is the only public entry point. It blocks, loops, and handles all exceptions internally — it must never raise to the caller.
- `connect()` / `disconnect()` are idempotent: calling them twice is a no-op.
- `execute_order` returns an **order id** (string), not a boolean. The caller needs the id to reconcile later.
- All I/O goes through `exchange_client` so it can be mocked in tests.
- Position state is persisted on every transition; recovery on startup reads from disk.
- Rate limiting is enforced inside `exchange_client`, not sprinkled through the bot.

### Common pitfalls

1. **Crash-loses-position.** Keeping open orders only in memory. A restart leaves you with a real exchange position and no local record. Persist on every fill.
2. **No rate limiting.** Exchange APIs throttle aggressively. Without a token bucket you get 429s and bans. Enforce at the client layer.
3. **Blocking I/O in the signal loop.** `requests.get` with no timeout blocks the loop indefinitely when the network dies. Every network call needs a timeout and retry with backoff.
4. **Unhandled WebSocket disconnects.** A silently-dead socket means the bot trades on stale data. Heartbeat the connection and reconnect with backoff.
5. **Order id not persisted.** You sent the order, the exchange accepted it, you crashed before recording the id. Now you cannot cancel or reconcile. Persist the id **before** sending, mark it `PENDING`, update to `FILLED` on confirmation.
6. **No circuit breaker.** After N consecutive losses or errors the bot should stop trading, not keep firing. Implement a kill switch.
7. **Logging secrets.** API keys in log lines. Use a log filter that redacts `api_key`, `api_secret`, `token`.
8. **Time drift.** Relying on local clock for order expiry. Sync via NTP and use exchange-provided timestamps for critical decisions.
9. **No graceful shutdown.** SIGTERM kills the process mid-order. Catch signals, finish in-flight requests, close positions if configured, persist state, exit.

### Example implementation

A minimal but production-shaped `TradingBot`, ~110 lines. Network calls are abstracted behind an `ExchangeClient` interface so tests can mock them.

```python
"""TradingBot — long-running orchestrator with state persistence."""
from __future__ import annotations

import json
import logging
import signal
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class Position:
    side: str          # 'LONG' | 'SHORT' | 'FLAT'
    size: float
    entry_price: float
    order_id: Optional[str] = None


class TradingBot:
    """Orchestrates data fetching, signal generation, order execution.

    Attributes:
        client: Exchange client (REST/WS wrapper). Must implement
            fetch_ohlcv, place_order, cancel_order, get_position.
        strategy: Callable (df) -> signal string.
        state_path: Where position state is persisted (JSON).
        poll_seconds: Sleep between ticks.
        max_consecutive_errors: Circuit-breaker threshold.
    """

    def __init__(self, client, strategy, *,
                 state_path: Path, poll_seconds: float = 60.0,
                 max_consecutive_errors: int = 5) -> None:
        self.client = client
        self.strategy = strategy
        self.state_path = Path(state_path)
        self.poll_seconds = poll_seconds
        self.max_consecutive_errors = max_consecutive_errors
        self.position: Position = Position("FLAT", 0.0, 0.0)
        self._running = False
        self._consecutive_errors = 0

    # ---- lifecycle -------------------------------------------------

    def connect(self) -> None:
        if self._running:
            return
        self.client.connect()
        self._load_state()
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)
        self._running = True
        logger.info("bot connected, position=%s", self.position)

    def disconnect(self) -> None:
        if not self._running:
            return
        self._save_state()
        self.client.disconnect()
        self._running = False
        logger.info("bot disconnected")

    def run(self) -> None:
        """Main loop. Never raises; logs and sleeps on every error."""
        self.connect()
        try:
            while self._running:
                try:
                    self._tick()
                    self._consecutive_errors = 0
                except Exception as exc:  # noqa: BLE001 — top-level guard
                    self._consecutive_errors += 1
                    logger.exception("tick failed (%d/%d): %s",
                                     self._consecutive_errors,
                                     self.max_consecutive_errors, exc)
                    if self._consecutive_errors >= self.max_consecutive_errors:
                        logger.critical("circuit breaker tripped, stopping")
                        break
                time.sleep(self.poll_seconds)
        finally:
            self.disconnect()

    # ---- internals -------------------------------------------------

    def _tick(self) -> None:
        df = self.fetch_data("BTCUSDT")
        sig = self.generate_signal(df)
        if sig in ("LONG", "SHORT") and self.position.side == "FLAT":
            size = 0.01  # delegate to risk.py in real code
            order_id = self.execute_order(sig, size)
            self.position = Position(sig, size, df["close"].iloc[-1], order_id)
            self._save_state()
        elif sig == "EXIT" and self.position.side != "FLAT":
            self.execute_order("EXIT" if self.position.side == "FLAT"
                               else ("SHORT" if self.position.side == "LONG"
                                     else "LONG"), self.position.size)
            self.position = Position("FLAT", 0.0, 0.0)
            self._save_state()

    def fetch_data(self, symbol: str) -> pd.DataFrame:
        return self.client.fetch_ohlcv(symbol, limit=200)

    def generate_signal(self, df: pd.DataFrame) -> str:
        return self.strategy(df)

    def execute_order(self, side: str, size: float) -> str:
        order_id = self.client.place_order(side=side, size=size)
        logger.info("order placed side=%s size=%s id=%s", side, size, order_id)
        return order_id

    # ---- state -----------------------------------------------------

    def _save_state(self) -> None:
        self.state_path.write_text(json.dumps(asdict(self.position), default=str))

    def _load_state(self) -> None:
        if self.state_path.exists():
            data = json.loads(self.state_path.read_text())
            self.position = Position(**data)
            logger.info("recovered position from disk: %s", self.position)

    def _handle_signal(self, signum, frame) -> None:
        logger.warning("received signal %d, shutting down", signum)
        self._running = False
```

### Test cases specific to this type

Bots are tested with a fake exchange client injected through the constructor — never call a real exchange from a unit test.

```python
import json
from pathlib import Path
import pandas as pd
import pytest
from bot import TradingBot, Position


class FakeClient:
    def __init__(self, df: pd.DataFrame):
        self.df = df
        self.connected = False
        self.orders = []
    def connect(self): self.connected = True
    def disconnect(self): self.connected = False
    def fetch_ohlcv(self, symbol, limit=200): return self.df
    def place_order(self, side, size):
        oid = f"ORD-{len(self.orders)+1:04d}"
        self.orders.append((side, size, oid))
        return oid


@pytest.fixture
def df() -> pd.DataFrame:
    n = 60
    return pd.DataFrame({
        "open": [100]*n, "high": [101]*n, "low": [99]*n,
        "close": [100]*n, "volume": [10]*n,
    }, index=pd.date_range("2024-01-01", periods=n, freq="D"))


@pytest.fixture
def tmp_state(tmp_path) -> Path:
    return tmp_path / "state.json"


class TestLifecycle:
    def test_connect_disconnect_idempotent(self, df, tmp_state):
        bot = TradingBot(FakeClient(df), lambda d: "HOLD", state_path=tmp_state)
        bot.connect(); bot.connect()
        assert bot._running
        bot.disconnect(); bot.disconnect()
        assert not bot._running

    def test_run_completes_on_halt(self, df, tmp_state):
        bot = TradingBot(FakeClient(df), lambda d: "HOLD",
                         state_path=tmp_state, poll_seconds=0)
        bot._running = True
        # run exactly one tick then stop
        def stop_after_one(_): bot._running = False
        bot._tick = lambda: stop_after_one(None)  # noqa: E731
        bot.run()  # must not raise


class TestStateRecovery:
    def test_position_persisted_after_entry(self, df, tmp_state):
        client = FakeClient(df)
        bot = TradingBot(client, lambda d: "LONG",
                         state_path=tmp_state, poll_seconds=0)
        bot.connect()
        bot._tick()
        assert tmp_state.exists()
        saved = json.loads(tmp_state.read_text())
        assert saved["side"] == "LONG"
        assert saved["order_id"].startswith("ORD-")

    def test_state_recovered_on_reconnect(self, df, tmp_state):
        tmp_state.write_text(json.dumps(
            {"side": "LONG", "size": 0.01, "entry_price": 100.0, "order_id": "ORD-0099"}
        ))
        bot = TradingBot(FakeClient(df), lambda d: "HOLD", state_path=tmp_state)
        bot.connect()
        assert bot.position.side == "LONG"
        assert bot.position.order_id == "ORD-0099"

    def test_exit_clears_position(self, df, tmp_state):
        client = FakeClient(df)
        bot = TradingBot(client, lambda d: "LONG",
                         state_path=tmp_state, poll_seconds=0)
        bot.connect()
        bot._tick()
        bot.strategy = lambda d: "EXIT"  # flip the signal
        bot._tick()
        assert bot.position.side == "FLAT"


class TestCircuitBreaker:
    def test_stops_after_max_errors(self, df, tmp_state):
        client = FakeClient(df)
        bot = TradingBot(client, lambda d: "HOLD",
                         state_path=tmp_state, poll_seconds=0,
                         max_consecutive_errors=3)
        def boom(): raise RuntimeError("simulated failure")
        bot._tick = boom  # noqa: E731
        bot.run()
        # exited because breaker tripped, not because of an unhandled exception
        assert bot._consecutive_errors == 3


class TestOrderFlow:
    def test_order_id_returned_and_logged(self, df, tmp_state, caplog):
        client = FakeClient(df)
        bot = TradingBot(client, lambda d: "LONG",
                         state_path=tmp_state, poll_seconds=0)
        bot.connect()
        bot._tick()
        assert client.orders[-1][0] == "LONG"
        assert bot.position.order_id is not None
        assert "order placed" in caplog.text

    def test_no_double_entry_when_already_long(self, df, tmp_state):
        client = FakeClient(df)
        bot = TradingBot(client, lambda d: "LONG",
                         state_path=tmp_state, poll_seconds=0)
        bot.connect()
        bot._tick(); bot._tick(); bot._tick()
        assert len(client.orders) == 1  # only the first tick opened a position
```

Key invariants for bots: (1) `run()` never raises to its caller, (2) state survives a restart, (3) circuit breaker halts on repeated errors, (4) no double-entry when a position is already open, (5) graceful shutdown on SIGTERM/SIGINT, (6) every order has a persisted id, (7) logs contain no API secrets (verify with a regex on `caplog.text`).

---

## Cross-cutting rules for all three trading types

- **Determinism.** Given identical `(df, params)` and a fixed seed, output is byte-identical across runs.
- **No bare `except`.** Catch `Exception` only at the top of a loop (`run`) and log the full traceback via `logger.exception`.
- **Time zones.** Always store timestamps as tz-aware UTC. Convert to local only at the presentation layer.
- **Numeric types.** Use `float64` for prices and sizes; never `float32` for anything that touches order math.
- **Logging.** Every state transition (entry, exit, error, reconnect, breaker trip) emits a log line with enough context to reconstruct the event offline.
- **Secrets.** API keys live in environment variables or a secrets manager, never in code or config files committed to git.

Ship a strategy that has no look-ahead, an indicator that matches its mathematical definition, and a bot that survives a crash. Anything less is not production code.
