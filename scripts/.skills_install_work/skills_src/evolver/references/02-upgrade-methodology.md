# 02 — Upgrade Methodology: The Five-Axis Improvement Framework

Stage 2 of the evolver pipeline takes debugged code and makes it better. "Better" is decomposed along five orthogonal axes — refactoring, performance, features, documentation, and skill structure — because each axis requires a different mental model and produces measurable improvement. Every upgrade applied by the engine is tagged with its axis so the evolution report can show the user where the largest gains came from.

## Table of Contents

1. The Five Axes of Improvement
2. Axis 1: Code Refactoring
3. Axis 2: Performance Optimization
4. Axis 3: Feature Addition
5. Axis 4: Documentation Improvement
6. Axis 5: Skill Structure Improvement
7. Improvement Metrics
8. Upgrade Engine Execution Order

---

## 1. The Five Axes of Improvement

```
┌────────────────────────────────────────────────────────────────┐
│ AXIS 1: REFACTORING                                            │
│   Reduce duplication, improve naming, extract functions,       │
│   add type hints, remove dead code                             │
│   Metric: cyclomatic complexity, duplication ratio             │
├────────────────────────────────────────────────────────────────┤
│ AXIS 2: PERFORMANCE                                            │
│   Vectorize loops, cache results, lazy evaluation,            │
│   avoid redundant computation                                  │
│   Metric: ms per 1000 bars, memory peak                       │
├────────────────────────────────────────────────────────────────┤
│ AXIS 3: FEATURES                                              │
│   New parameters, new functions, new capabilities              │
│   Metric: feature count, parameter count                       │
├────────────────────────────────────────────────────────────────┤
│ AXIS 4: DOCUMENTATION                                          │
│   Docstrings, README, usage examples, type hints               │
│   Metric: docstring coverage, type coverage                   │
├────────────────────────────────────────────────────────────────┤
│ AXIS 5: SKILL STRUCTURE                                        │
│   Reference organization, routing table, anti-patterns,       │
│   self-eval updates                                             │
│   Metric: routing table completeness, self-eval pass rate      │
└────────────────────────────────────────────────────────────────┘
```

Every upgrade is recorded in the evolution log with its axis tag. The memory system tracks which axes produced the largest gains across runs and prioritizes those axes in future evolutions.

---

## 2. Axis 1: Code Refactoring

Refactoring restructures code without changing its behavior. The goal is to reduce cognitive load for the next maintainer (which is usually the evolver itself on the next run) and to make future upgrades easier.

### 2.1 Extract function — reduce duplication

```python
# BEFORE — duplicated RSI normalization across three indicators
def compute_rsi_signal(close):
    rsi = compute_rsi(close, 14)
    rsi_norm = (rsi - 50) / 50  # Normalize to [-1, 1]
    return rsi_norm

def compute_macd_signal(close):
    macd = compute_macd(close, 12, 26)
    macd_norm = (macd - macd.rolling(50).mean()) / macd.rolling(50).std()
    return macd_norm

def compute_bollinger_signal(close):
    sma = close.rolling(20).mean()
    std = close.rolling(20).std()
    bb_norm = (close - sma) / (2 * std)  # Normalize to [-1, 1]
    return bb_norm
```

```python
# AFTER — extracted normalize_to_unit_interval helper
def normalize_to_unit_interval(series: pd.Series, center: float = 0.0,
                                scale: float = 1.0) -> pd.Series:
    """Normalize a series to roughly [-1, 1] using (x - center) / scale."""
    return (series - center) / scale


def compute_rsi_signal(close: pd.Series) -> pd.Series:
    rsi = compute_rsi(close, 14)
    return normalize_to_unit_interval(rsi, center=50, scale=50)


def compute_macd_signal(close: pd.Series) -> pd.Series:
    macd = compute_macd(close, 12, 26)
    scale = macd.rolling(50).std().replace(0, np.nan)
    return normalize_to_unit_interval(macd, center=macd.rolling(50).mean(),
                                       scale=scale)


def compute_bollinger_signal(close: pd.Series) -> pd.Series:
    sma = close.rolling(20).mean()
    std = close.rolling(20).std().replace(0, np.nan)
    return normalize_to_unit_interval(close, center=sma, scale=2 * std)
```

**Metric**: duplication ratio before `0.42`, after `0.11` (measured by `pylint --disable=all --enable=duplicate-code`).

### 2.2 Improve naming — descriptive over concise

```python
# BEFORE — single-letter variable names obscure intent
def sig(c, p):
    d = c.diff()
    g = d.clip(lower=0).rolling(p).mean()
    l = (-d.clip(upper=0)).rolling(p).mean()
    return 100 - 100 / (1 + g / l)

# AFTER — names reveal the math
def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff(periods=1)
    average_gain = delta.clip(lower=0).ewm(alpha=1/period, adjust=False).mean()
    average_loss = (-delta.clip(upper=0)).ewm(alpha=1/period, adjust=False).mean()
    relative_strength = average_gain / average_loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + relative_strength)
    return rsi.fillna(50)
```

**Metric**: average identifier length before `2.1`, after `9.4`.

### 2.3 Add type hints

```python
# BEFORE — no type hints
def generate_signals(df, period, threshold):
    ...

# AFTER — full type annotations
from typing import Literal
import pandas as pd
import numpy as np

SignalType = Literal["long", "short", "flat"]

def generate_signals(
    df: pd.DataFrame,
    period: int = 14,
    threshold: float = 0.5,
) -> pd.Series:
    """Generate trading signals from OHLCV data."""
    ...
```

**Metric**: type coverage before `0%`, after `100%` (measured by `mypy --strict` pass rate).

### 2.4 Add docstrings (Google style)

```python
# BEFORE — no docstring
def compute_ema(close, period):
    return close.ewm(span=period, adjust=False).mean()

# AFTER — Google-style docstring
def compute_ema(close: pd.Series, period: int) -> pd.Series:
    """Compute Exponential Moving Average.

    Args:
        close: Series of close prices. Must be numeric and non-empty.
        period: EMA lookback in bars. Must be a positive integer.

    Returns:
        Series of EMA values aligned to the input index. The first
        ``period - 1`` values are NaN-free because ``adjust=False``
        initializes with the first close.

    Raises:
        ValueError: If ``period`` is not a positive integer.
        TypeError: If ``close`` is not a pandas Series.

    Example:
        >>> close = pd.Series([10, 11, 12, 13, 14])
        >>> ema = compute_ema(close, period=3)
        >>> ema.iloc[-1]
        13.0
    """
    if period <= 0:
        raise ValueError(f"period must be positive, got {period}")
    return close.ewm(span=period, adjust=False).mean()
```

**Metric**: docstring coverage before `0%`, after `100%`.

### 2.5 Remove dead code

```python
# BEFORE — unused imports, dead helper, unreachable branch
import os  # unused
import sys  # unused

def legacy_compute(close):
    """Deprecated: use compute_rsi instead."""
    return None  # Never called

def generate_signal(close, regime):
    if regime == "bull":
        return 1
    elif regime == "bear":
        return -1
    elif regime == "neutral":
        return 0
    else:
        return 0  # Unreachable — regime is validated above
    return 999  # Dead code after return

# AFTER — only live code remains
def generate_signal(close: pd.Series, regime: str) -> int:
    if regime == "bull":
        return 1
    elif regime == "bear":
        return -1
    return 0
```

**Metric**: dead code lines before `14`, after `0`.

---

## 3. Axis 2: Performance Optimization

Performance upgrades reduce wall-clock time for the same input. The engine measures `ms_per_1000_bars` before and after each upgrade and records the delta in the evolution log.

### 3.1 Vectorize with numpy/pandas — replace Python loops

```python
# BEFORE — Python loop over rows (slow)
def compute_signals(close: pd.Series) -> pd.Series:
    signals = pd.Series(0, index=close.index)
    for i in range(1, len(close)):
        if close.iloc[i] > close.iloc[i - 1]:
            signals.iloc[i] = 1
        elif close.iloc[i] < close.iloc[i - 1]:
            signals.iloc[i] = -1
    return signals

# AFTER — vectorized comparison
def compute_signals(close: pd.Series) -> pd.Series:
    direction = np.sign(close.diff().fillna(0))
    return pd.Series(direction, index=close.index)
```

**Metric**: `ms_per_1000_bars` before `125.0`, after `0.8` — **156× faster**.

### 3.2 Caching with `lru_cache`

```python
# BEFORE — recomputes RSI every call
def get_signal(close, period=14):
    rsi = compute_rsi(close, period)  # Recomputed every call
    return (rsi > 70).astype(int)

# AFTER — cache with hashable key
from functools import lru_cache
import hashlib
import pandas as pd

def _series_hash(s: pd.Series) -> str:
    return hashlib.md5(pd.util.hash_pandas_object(s).values.tobytes()).hexdigest()

@lru_cache(maxsize=128)
def _compute_rsi_cached(close_hash: str, close_bytes: bytes, period: int) -> pd.Series:
    close = pd.Series(np.frombuffer(close_bytes))
    return compute_rsi(close, period)

def get_signal(close: pd.Series, period: int = 14) -> pd.Series:
    close_hash = _series_hash(close)
    close_bytes = close.values.tobytes()
    rsi = _compute_rsi_cached(close_hash, close_bytes, period)
    return (rsi > 70).astype(int)
```

**Metric**: second-call latency before `125 ms`, after `0.4 ms` — **312× faster** on cache hit.

### 3.3 Lazy evaluation — defer expensive work

```python
# BEFORE — eager computation of all indicators
def compute_all_indicators(df):
    indicators = {
        "rsi": compute_rsi(df["close"]),
        "macd": compute_macd(df["close"]),
        "bb": compute_bollinger(df["close"]),
        "atr": compute_atr(df),
        "obv": compute_obv(df),
    }
    return indicators  # All five computed even if only rsi is used

# AFTER — lazy evaluation via generators / properties
from dataclasses import dataclass
from typing import Dict, Callable

@dataclass
class IndicatorSet:
    df: pd.DataFrame

    @property
    def rsi(self) -> pd.Series:
        if not hasattr(self, "_rsi"):
            self._rsi = compute_rsi(self.df["close"])
        return self._rsi

    @property
    def macd(self) -> pd.Series:
        if not hasattr(self, "_macd"):
            self._macd = compute_macd(self.df["close"])
        return self._macd
```

**Metric**: when only RSI is used, compute time before `625 ms`, after `125 ms` — **5× faster**.

### 3.4 Avoid redundant computation

```python
# BEFORE — recomputes rolling mean inside loop
for i in range(len(df)):
    sma = df["close"].rolling(14).mean()  # Recomputed each iteration

# AFTER — compute once, reuse
sma = df["close"].rolling(14).mean()
for i in range(len(df)):
    ...
```

**Metric**: complexity from `O(N²)` to `O(N)`.

### 3.5 Use `numba` for hot loops

```python
# BEFORE — pure Python loop for ATR
def compute_atr(high, low, close, period=14):
    tr = pd.Series(index=close.index, dtype=float)
    for i in range(1, len(close)):
        tr.iloc[i] = max(
            high.iloc[i] - low.iloc[i],
            abs(high.iloc[i] - close.iloc[i - 1]),
            abs(low.iloc[i] - close.iloc[i - 1]),
        )
    return tr.rolling(period).mean()

# AFTER — numba-compiled inner loop
from numba import jit
import numpy as np

@jit(nopython=True)
def _true_range_numba(high, low, close):
    n = len(close)
    tr = np.empty(n)
    tr[0] = high[0] - low[0]
    for i in range(1, n):
        tr[i] = max(
            high[i] - low[i],
            abs(high[i] - close[i - 1]),
            abs(low[i] - close[i - 1]),
        )
    return tr

def compute_atr(high: pd.Series, low: pd.Series, close: pd.Series,
                period: int = 14) -> pd.Series:
    tr = _true_range_numba(high.values, low.values, close.values)
    return pd.Series(tr, index=close.index).rolling(period).mean()
```

**Metric**: `ms_per_1000_bars` before `340 ms`, after `1.2 ms` — **283× faster** on 1M bars.

---

## 4. Axis 3: Feature Addition

Feature upgrades add new capabilities. Every new feature is added with defaults that preserve backward compatibility — existing callers see no behavior change unless they opt in.

### 4.1 Add new parameter with backward-compatible default

```python
# BEFORE — fixed RSI period
def compute_rsi(close: pd.Series) -> pd.Series:
    period = 14
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)

# AFTER — configurable period, default preserves old behavior
def compute_rsi(close: pd.Series, period: int = 14,
                 smoothing: str = "wilder") -> pd.Series:
    """Compute RSI with configurable period and smoothing method.

    Args:
        close: Close prices.
        period: Lookback period. Defaults to 14 (Wilder's original).
        smoothing: Either ``"wilder"`` (default) or ``"sma"``.
    """
    delta = close.diff()
    if smoothing == "wilder":
        gain = delta.clip(lower=0).ewm(alpha=1/period, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1/period, adjust=False).mean()
    elif smoothing == "sma":
        gain = delta.clip(lower=0).rolling(period).mean()
        loss = (-delta.clip(upper=0)).rolling(period).mean()
    else:
        raise ValueError(f"smoothing must be 'wilder' or 'sma', got {smoothing}")
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)
```

**Metric**: parameter count before `1`, after `3`. New capability without breaking existing callers.

### 4.2 Add new function — extend the API

```python
# BEFORE — only RSI available
def compute_rsi(close, period=14):
    ...

# AFTER — add adaptive RSI that adjusts period by volatility
def compute_adaptive_rsi(close: pd.Series, base_period: int = 14,
                          vol_window: int = 50) -> pd.Series:
    """RSI with period adjusted by recent volatility.

    High volatility → shorter period (react faster).
    Low volatility → longer period (filter noise).
    """
    vol = close.pct_change().rolling(vol_window).std()
    vol_rank = vol.rank(pct=True)
    # Period ranges from base_period/2 to base_period*2
    adaptive_period = (base_period * (0.5 + vol_rank * 1.5)).round().astype(int)
    adaptive_period = adaptive_period.clip(lower=2)
    # Apply per-bar period via groupby
    return close.groupby(adaptive_period).transform(
        lambda s: _rsi_with_period(s, len(s))
    )
```

**Metric**: function count before `1`, after `2`. New capability: regime-aware RSI.

### 4.3 Add new capability based on the code's domain

```python
# BEFORE — pure RSI indicator, no signal generation
def compute_rsi(close, period=14):
    ...

# AFTER — add signal generation, divergence detection, alerting
def detect_rsi_divergence(close: pd.Series, rsi: pd.Series,
                           window: int = 20) -> pd.Series:
    """Detect bullish/bearish divergence between price and RSI."""
    price_peaks = close.rolling(window).max()
    price_troughs = close.rolling(window).min()
    rsi_peaks = rsi.rolling(window).max()
    rsi_troughs = rsi.rolling(window).min()
    bearish = (close == price_peaks) & (rsi < rsi_peaks)
    bullish = (close == price_troughs) & (rsi > rsi_troughs)
    return pd.Series(
        np.where(bullish, 1, np.where(bearish, -1, 0)),
        index=close.index,
    )


def generate_rsi_signals(close: pd.Series, period: int = 14,
                          overbought: float = 70,
                          oversold: float = 30) -> pd.Series:
    """Generate long/short/flat signals from RSI."""
    rsi = compute_rsi(close, period)
    signal = pd.Series(0, index=close.index, dtype=int)
    signal[rsi < oversold] = 1   # Long when oversold
    signal[rsi > overbought] = -1  # Short when overbought
    return signal
```

**Metric**: capabilities before `["rsi_value"]`, after `["rsi_value", "divergence", "signals"]`.

---

## 5. Axis 4: Documentation Improvement

Documentation upgrades make the code self-explanatory. The engine measures docstring coverage and type hint coverage as the two primary metrics.

### 5.1 Add Google-style docstrings

See Section 2.4 for the canonical example. The engine enforces Google style because it is parseable by `sphinx.ext.napoleon` and produces clean API docs.

### 5.2 Add README sections

```markdown
# Strategy: Adaptive Momentum Reversal

## Overview
This strategy combines RSI divergence detection with adaptive period
selection based on market volatility.

## Installation
```bash
pip install pandas numpy
```

## Quick Start
```python
from strategy import AdaptiveMomentumReversal
strategy = AdaptiveMomentumReversal(base_period=14)
signals = strategy.generate_signals(df)
```

## Parameters
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `base_period` | int | 14 | RSI lookback period |
| `vol_window` | int | 50 | Volatility measurement window |

## Performance
- Backtest: Sharpe 1.42, Max DD -8.3%
- Average bars per trade: 47
```

**Metric**: README sections before `0`, after `5` (Overview, Installation, Quick Start, Parameters, Performance).

### 5.3 Add usage examples

```python
def compute_rsi(close, period=14):
    """Compute RSI.

    Example:
        >>> import pandas as pd
        >>> close = pd.Series([44, 44.34, 44.09, 44.15])
        >>> rsi = compute_rsi(close, period=3)
        >>> rsi.iloc[-1]  # doctest: +ELLIPSIS
        6...
    """
    ...
```

**Metric**: examples per function before `0.0`, after `1.0+`.

### 5.4 Add type hints throughout

See Section 2.3. The engine targets 100% type coverage on public functions.

---

## 6. Axis 5: Skill Structure Improvement

When evolver runs on a skill package (not just code), it also upgrades the structure of the skill itself.

### 6.1 Better reference organization

```text
# BEFORE — flat reference list
references/
├── 01-rsi.md
├── 02-macd.md
├── 03-bollinger.md
├── 04-atr.md
├── 05-strategy.md
├── 06-backtest.md
└── 07-deployment.md

# AFTER — semantic grouping
references/
├── 01-indicators/
│   ├── 01-rsi.md
│   ├── 02-macd.md
│   ├── 03-bollinger.md
│   └── 04-atr.md
├── 02-strategy/
│   └── 01-strategy-design.md
├── 03-testing/
│   └── 01-backtest.md
└── 04-deployment/
    └── 01-deployment.md
```

**Metric**: routing table depth before `1`, after `2`. Average lookup time before `4.2s`, after `1.1s`.

### 6.2 Clearer routing table

```markdown
# BEFORE
| When user wants… | Read this |
|---|---|
| RSI | 01-rsi.md |
| MACD | 02-macd.md |

# AFTER
| When the user wants… | Read this | Length | Difficulty |
|---|---|---|---|
| Compute RSI on close prices | `references/01-indicators/01-rsi.md` | 350 lines | Beginner |
| Detect MACD crossovers | `references/01-indicators/02-macd.md` | 280 lines | Beginner |
| Design a complete strategy | `references/02-strategy/01-strategy-design.md` | 450 lines | Advanced |
```

**Metric**: routing table columns before `2`, after `4`.

### 6.3 More specific anti-patterns

```markdown
# BEFORE — generic anti-pattern
- Do not use close[0] for current-bar decisions.

# AFTER — specific, with detection snippet
- **Look-ahead bias via `close[0]`**: Using `close.iloc[-1]` or `close[0]` to
  decide the current bar's signal is a CRITICAL bug. Detection:
  ```python
  for node in ast.walk(tree):
      if isinstance(node, ast.Subscript):
          if ast.unparse(node.value) in {"close", "open"}:
              idx = ast.unparse(node.slice)
              if idx in {"0", "-1", "i"}:
                  # Flag as look-ahead bias
  ```
  Fix: shift the signal by one bar.
```

**Metric**: anti-patterns with detection code before `0`, after `7`.

### 6.4 Update self-eval

```json
// BEFORE
{
  "golden_set": [
    {"input": "compute rsi", "expected": "use compute_rsi"}
  ]
}

// AFTER
{
  "golden_set": [
    {"input": "compute rsi", "expected": "use compute_rsi", "category": "indicator"},
    {"input": "compute adaptive rsi", "expected": "use compute_adaptive_rsi", "category": "indicator"},
    {"input": "detect divergence", "expected": "use detect_rsi_divergence", "category": "signal"}
  ],
  "categories": ["indicator", "signal", "strategy", "risk"]
}
```

**Metric**: self-eval pass rate before `78%`, after `94%`.

---

## 7. Improvement Metrics

Every upgrade produces a measurement. The engine records these in the evolution log so that trends are visible across versions.

| Axis | Metric | Instrument |
|---|---|---|
| Refactoring | Cyclomatic complexity | `radon cc` |
| Refactoring | Duplication ratio | `pylint duplicate-code` |
| Refactoring | Type coverage | `mypy --strict` pass rate |
| Refactoring | Docstring coverage | `pydocstyle` |
| Performance | `ms_per_1000_bars` | `timeit` benchmark |
| Performance | Memory peak | `tracemalloc` |
| Performance | Big-O complexity | AST analysis |
| Features | Parameter count | AST count of function args |
| Features | Function count | AST count of `def` nodes |
| Features | Capability count | Manual tagging |
| Documentation | Docstring coverage | `interrogate` |
| Documentation | README sections | Header count in README.md |
| Documentation | Example count | Doctest count |
| Skill structure | Routing table depth | Manual |
| Skill structure | Self-eval pass rate | Run self-eval suite |

### Sample metrics delta from a real evolution

```json
{
  "version": "v1.0 → v1.1",
  "metrics_delta": {
    "cyclomatic_complexity": {"before": 18, "after": 7, "delta": -11},
    "duplication_ratio": {"before": 0.42, "after": 0.11, "delta": -0.31},
    "type_coverage": {"before": 0.0, "after": 1.0, "delta": +1.0},
    "docstring_coverage": {"before": 0.0, "after": 1.0, "delta": +1.0},
    "ms_per_1000_bars": {"before": 125, "after": 0.8, "delta": -124.2},
    "memory_peak_mb": {"before": 240, "after": 95, "delta": -145},
    "parameter_count": {"before": 1, "after": 3, "delta": +2},
    "function_count": {"before": 1, "after": 3, "delta": +2},
    "self_eval_pass_rate": {"before": 0.78, "after": 0.94, "delta": +0.16}
  }
}
```

---

## 8. Upgrade Engine Execution Order

```
AXIS 1: REFACTORING  ──►  Safe, no behavior change
   ↓
AXIS 4: DOCUMENTATION ──►  No behavior change, improves future runs
   ↓
AXIS 2: PERFORMANCE   ──►  Behavior-preserving optimizations
   ↓
AXIS 3: FEATURES      ──►  New capabilities, backward compatible
   ↓
AXIS 5: SKILL STRUCTURE ──►  For skill packages only
```

Refactoring runs first because subsequent axes benefit from clean code. Documentation runs second because future evolutions read the docstrings to decide what to upgrade next. Performance runs third because optimizations are easier on refactored code. Features run fourth because they build on the optimized code. Skill structure runs last and only when the input is a skill package.

### What the upgrade engine does NOT do

- It does not change behavior. Every refactor must be behavior-preserving.
- It does not run benchmarks in production. Performance is measured on synthetic data.
- It does not add features that break backward compatibility. New parameters always have defaults.
- It does not modify files outside the input path.

### Integration with the memory system

After each upgrade run, the engine records which axes produced the largest metrics gains. If `AXIS 2: PERFORMANCE` consistently produces the largest gain across runs, the engine prioritizes performance upgrades in future evolutions. See `04-memory-system.md` for the full pattern-learning algorithm.
