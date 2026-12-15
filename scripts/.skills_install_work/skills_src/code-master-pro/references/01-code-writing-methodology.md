# 01 — Code Writing Methodology: Production-Quality Python

This reference defines the standards every Code Master Pro module must meet before it ships. The rules here are not aesthetic preferences — each one prevents a recurring class of bug seen in production Python systems. Every section ends with a **before / after** pair so the contrast is concrete.

## Table of Contents

1. Requirements Analysis
2. Architecture Design
3. Implementation Patterns (SOLID, DRY, KISS, YAGNI)
4. Type Hints and mypy Compatibility
5. Docstrings (Google Style)
6. Error Handling
7. Configuration Management
8. Logging
9. Code Documentation

---

## 1. Requirements Analysis

Before writing a single line of code, write down what the code must do. A module written without an explicit requirements sketch almost always drifts into scope creep, missed edge cases, and untestable coupling.

A requirements sketch answers four questions:

- **Inputs** — data shape, parameter types, sources, formats.
- **Outputs** — return values, side effects, files written, topics published.
- **Constraints** — performance budget, memory ceiling, dependency lockfile, latency.
- **Edge cases** — empty data, None, NaN, zero, negative, inf, very large.

### Before (no requirements sketch)

```python
# fetch_prices.py
import requests

def get_prices(symbol):
    r = requests.get(f"https://api.exchange.com/price?sym={symbol}")
    return r.json()["price"]
```

Problems: no validation, no error handling, no rate limit, no docstring, no type hints, hard-coded URL. If the API returns an error shape, the function raises `KeyError` and the caller has no idea why.

### After (requirements sketch first)

```python
"""Price fetcher for the Code Master Pro demo.

Requirements sketch:
  Inputs:
    symbol: str, uppercase trading pair like 'BTCUSDT', length 6-20.
  Outputs:
    float price, raises PriceFetchError on failure.
  Constraints:
    < 2 seconds wall-clock per call, 1 retry with exponential backoff.
  Edge cases:
    symbol not found -> PriceFetchError(status=404)
    API timeout -> PriceFetchError(status=timeout) after 2 attempts
    malformed JSON -> PriceFetchError(status=parse)
"""
from __future__ import annotations

import logging
import requests
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

class PriceFetchError(RuntimeError):
    """Raised when price retrieval fails."""
    def __init__(self, symbol: str, reason: str, status: int | None = None) -> None:
        super().__init__(f"price fetch for {symbol} failed: {reason} (status={status})")
        self.symbol = symbol
        self.reason = reason
        self.status = status

@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4))
def get_price(symbol: str, base_url: str = "https://api.exchange.com") -> float:
    """Fetch the latest price for ``symbol``.

    Args:
        symbol: Uppercase trading pair, e.g. ``"BTCUSDT"``.
        base_url: Exchange REST base URL. Overridable for tests.

    Returns:
        Latest price as a float.

    Raises:
        PriceFetchError: On 404, timeout, or malformed JSON.
    """
    if not symbol or not symbol.isupper():
        raise PriceFetchError(symbol, "symbol must be non-empty uppercase", status=400)
    url = f"{base_url}/price"
    try:
        resp = requests.get(url, params={"sym": symbol}, timeout=2.0)
    except requests.Timeout as exc:
        raise PriceFetchError(symbol, "timeout", status=None) from exc
    if resp.status_code == 404:
        raise PriceFetchError(symbol, "symbol not found", status=404)
    resp.raise_for_status()
    try:
        return float(resp.json()["price"])
    except (ValueError, KeyError) as exc:
        raise PriceFetchError(symbol, "malformed response", status=resp.status_code) from exc
```

The "after" version answers every line of the requirements sketch. A reviewer can read the docstring and the function body side by side and verify they match.

---

## 2. Architecture Design

Architecture decisions are made before code is written. The Code Master Pro architecture is a thin three-layer structure: **entry point → service functions → pure helpers**. Data flows downward; nothing reaches back up.

- **Module structure**: one responsibility per module. `fetcher.py` fetches, `parser.py` parses, `writer.py` writes.
- **Function signatures**: inputs are primitives or dataclasses; outputs are explicit return types — never `dict[str, Any]` when a dataclass is clearer.
- **Data flow**: data passes through the function, never sideways through globals.
- **Separation of concerns**: a function that fetches data does not also format it for display.

### Before (everything in one function)

```python
def do_everything(symbol):
    r = requests.get(f"https://api.exchange.com/ohlcv?sym={symbol}")
    data = r.json()
    df = pd.DataFrame(data)
    df['sma'] = df['close'].rolling(20).mean()
    df.to_csv(f"{symbol}.csv")
    plt.plot(df['close'])
    plt.savefig(f"{symbol}.png")
    return df
```

One function does fetch, transform, persist, and plot. None of it is testable in isolation; if plotting fails, the CSV is still written; if the API changes, three things break.

### After (layered architecture)

```python
# fetcher.py
def fetch_ohlcv(symbol: str, base_url: str) -> list[dict]:
    """Fetch raw OHLCV rows from the exchange."""
    ...

# transformer.py
def add_sma(df: pd.DataFrame, window: int) -> pd.DataFrame:
    """Return a copy of ``df`` with an ``sma`` column added."""
    out = df.copy()
    out["sma"] = out["close"].rolling(window).mean()
    return out

# writer.py
def write_csv(df: pd.DataFrame, path: Path) -> None:
    """Write ``df`` to ``path`` as CSV, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)

# plotter.py
def plot_close(df: pd.DataFrame, path: Path) -> None:
    """Render a close-price line chart to ``path``."""
    ...

# pipeline.py — orchestration only
def run_pipeline(symbol: str, config: Config) -> None:
    rows = fetch_ohlcv(symbol, config.base_url)
    df = add_sma(pd.DataFrame(rows), window=config.sma_window)
    write_csv(df, config.output_dir / f"{symbol}.csv")
    plot_close(df, config.output_dir / f"{symbol}.png")
```

Each layer is independently testable. `add_sma` takes a DataFrame and returns a DataFrame — no network, no filesystem, no plotting. Tests for the pipeline layer can mock the fetcher to verify orchestration.

---

## 3. Implementation Patterns (SOLID, DRY, KISS, YAGNI)

Four acronymed principles drive day-to-day implementation choices. They are not laws — they are heuristics that catch common defects.

- **S**ingle Responsibility — one reason to change per function.
- **O**pen/closed — extend by adding code, not by editing existing branches.
- **L**iskov substitution — subclasses behave like their parents.
- **I**nterface segregation — clients depend only on the methods they call.
- **D**ependency inversion — depend on abstractions, not concrete classes.
- **DRY** — every fact lives in exactly one place.
- **KISS** — the simplest correct solution wins.
- **YAGNI** — do not build what is not yet needed.

### Naming and length rules

- Functions: verbs, lower_snake_case, under ~40 lines.
- Classes: nouns, PascalCase, under ~200 lines.
- Variables: nouns, intent-revealing (`timeout_seconds`, not `t`).
- Constants: UPPER_SNAKE_CASE, module-level.

### Before (long function, mixed concerns, vague names)

```python
def process(d):
    res = []
    for x in d:
        if x > 0:
            r = x * 1.1
            if r > 100:
                r = 100
            res.append(r)
        else:
            res.append(0)
    return res
```

`process`, `d`, `x`, `r`, `res` are all vague. The cap-at-100 logic is buried in a branch. The reader has to simulate the loop in their head to understand the intent.

### After (named helpers, clear intent)

```python
CAP_VALUE = 100.0
GROWTH_FACTOR = 1.1

def clamp(value: float, cap: float = CAP_VALUE) -> float:
    """Return ``value`` if below ``cap``, else ``cap``."""
    return min(value, cap)

def grow_then_clamp(value: float) -> float:
    """Apply growth factor, then clamp to the configured cap."""
    if value <= 0:
        return 0.0
    return clamp(value * GROWTH_FACTOR)

def grow_series(values: list[float]) -> list[float]:
    """Apply ``grow_then_clamp`` to a list of inputs."""
    return [grow_then_clamp(v) for v in values]
```

Each function is one screen tall, named after its intent, and trivially testable. The cap and growth factor are constants in one place — change once, propagate everywhere (DRY).

---

## 4. Type Hints and mypy Compatibility

Every public function and method ships with full type hints. The project must pass `mypy --strict` without warnings. Hints are documentation the compiler can check.

Key conventions:

- `Optional[X]` is `X | None`; prefer the latter on Python 3.10+.
- `Union[X, Y]` is `X | Y`; same preference.
- `list[X]`, `dict[K, V]`, `tuple[X, ...]`, `set[X]` (lowercase, PEP 585).
- `Callable[[A, B], R]` for callbacks.
- Use `TypedDict` for dict-shaped return values when a dataclass is too heavy.
- `from __future__ import annotations` at the top of every module.

### Before (no hints, ambiguous return)

```python
def parse_row(row):
    return {
        "ts": row[0],
        "price": float(row[1]),
        "qty": float(row[2]),
    }
```

The caller has no idea what `row` is, what keys the dict has, or what types the values are. A typo like `row["timestamp"]` survives until runtime.

### After (full hints, TypedDict)

```python
from __future__ import annotations

from typing import TypedDict

class ParsedRow(TypedDict):
    ts: int           # epoch milliseconds
    price: float
    qty: float

def parse_row(row: tuple[str, str, str]) -> ParsedRow:
    """Parse a CSV row into a typed dict.

    Args:
        row: Tuple of (timestamp, price, quantity) as strings.

    Returns:
        ParsedRow with typed fields.

    Raises:
        ValueError: If price or quantity cannot be parsed as float.
    """
    return {
        "ts": int(row[0]),
        "price": float(row[1]),
        "qty": float(row[2]),
    }
```

mypy now catches `parse_row(("1", "two", "3"))` at type-check time. The TypedDict turns the dict into something the type system can reason about, and the IDE auto-completes the keys.

### mypy config (pyproject.toml)

```toml
[tool.mypy]
python_version = "3.10"
strict = true
warn_return_any = true
warn_unused_ignores = true
disallow_untyped_defs = true
disallow_incomplete_defs = true
```

---

## 5. Docstrings (Google Style)

Every module, class, and public function carries a docstring. Google style is the project standard because it parses cleanly into structured docs (Sphinx napoleon, mkdocs) and reads well as plain text.

Required sections per docstring:

- **One-line summary** — imperative mood, ends with a period, under 80 chars.
- **Args** — every parameter, with type and meaning.
- **Returns** — return type and meaning, even if `None`.
- **Raises** — every exception the function can raise.
- **Examples** — a doctest-able snippet for non-trivial functions.
- **Notes** — implementation gotchas, performance characteristics.

### Before (no docstring, or "does the thing")

```python
def sma(values, window):
    # computes the sma
    return values.rolling(window).mean()
```

The reader does not know the window unit, what `values` must contain, what happens if `window > len(values)`, or what `None` means in the output.

### After (Google style, full coverage)

```python
def simple_moving_average(values: pd.Series, window: int) -> pd.Series:
    """Compute the simple moving average of a price series.

    The SMA at index ``i`` is the arithmetic mean of ``window`` consecutive
    values ending at ``i``. The first ``window - 1`` positions are ``NaN``.

    Args:
        values: Numeric series, typically close prices. Must be sorted by
            ascending timestamp and contain no ``NaN`` in the middle.
        window: Number of observations to average, must be a positive
            integer strictly less than ``len(values)``.

    Returns:
        A series of the same length and index as ``values``. The first
        ``window - 1`` entries are ``NaN``.

    Raises:
        ValueError: If ``window`` is not a positive integer, or if
            ``window`` is greater than or equal to ``len(values)``.

    Examples:
        >>> import pandas as pd
        >>> s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        >>> simple_moving_average(s, 3).tolist()
        [nan, nan, 2.0, 3.0, 4.0]

    Notes:
        Uses ``pandas.Series.rolling`` internally. For windows above 1000,
        consider an exponential moving average for O(n) throughput.
    """
    if window <= 0:
        raise ValueError(f"window must be positive, got {window}")
    if window >= len(values):
        raise ValueError(f"window {window} must be less than {len(values)}")
    return values.rolling(window=window).mean()
```

### Module-level and class docstrings

```python
"""Price transformation utilities.

This module exposes pure functions that derive secondary price series
(open, high, low, close, volume) from raw OHLCV frames. No function in
this module performs I/O or mutates its inputs.
"""
from __future__ import annotations


class RollingWindow:
    """Fixed-capacity rolling buffer over numeric values.

    The buffer keeps the most recent ``capacity`` values in insertion
    order and discards older ones. Useful for streaming indicators
    that need only the last N observations.

    Attributes:
        capacity: Maximum number of retained values.
    """
    ...
```

---

## 6. Error Handling

Error handling is the difference between code that crashes and code that degrades. Three rules:

1. Never catch `Exception` bare — catch the specific exception classes you intend to handle.
2. Raise a domain-specific exception so callers can branch on intent.
3. Include context in the message: what was the input, what was expected, what was the failure.

### Before (bare except, swallowed errors)

```python
def load_config(path):
    try:
        with open(path) as f:
            data = json.load(f)
        return data
    except:
        return {}
```

The bare `except:` swallows `KeyboardInterrupt`, `SystemExit`, and `MemoryError`. Returning `{}` on every failure hides config corruption behind a silent default — the program runs with the wrong config and the user never knows.

### After (specific exceptions, custom class, context)

```python
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

class ConfigError(RuntimeError):
    """Raised when a configuration file is missing, unreadable, or invalid."""

def load_config(path: Path) -> dict[str, Any]:
    """Load and validate a JSON config file.

    Args:
        path: Path to a JSON file. Must exist and be readable.

    Returns:
        Parsed config as a dict.

    Raises:
        ConfigError: If the file does not exist, is not valid JSON,
            or is empty.
    """
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config file {path}: {exc}") from exc
    if not text.strip():
        raise ConfigError(f"config file is empty: {path}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path} at line {exc.lineno}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"config root must be an object, got {type(data).__name__}")
    logger.info("loaded config from %s (%d keys)", path, len(data))
    return data
```

Each failure mode has its own branch with a precise message. The caller can catch `ConfigError` once and present it to the user.

### Graceful degradation

When degradation is preferable to failure, return a sentinel and log loudly:

```python
def fetch_price(symbol: str) -> float | None:
    """Fetch latest price; returns ``None`` and logs on transient failure."""
    try:
        return _do_fetch(symbol)
    except PriceFetchError as exc:
        logger.warning("price fetch for %s degraded: %s", symbol, exc.reason)
        return None
```

Return `None` only when callers explicitly know to check for it; otherwise raise.

---

## 7. Configuration Management

Hard-coded values are defects waiting to happen. The Code Master Pro rule:

- **No magic literals** in function bodies — URLs, timeouts, thresholds, paths, API keys.
- **Three layers of config**, checked in this order: CLI args → environment variables → config file → defaults.
- **Secrets never go in config files** — they live in environment variables or a secrets manager.

### Before (hard-coded values)

```python
def fetch_orders():
    r = requests.get("https://api.exchange.com/orders",
                     headers={"X-API-KEY": "sk_live_abc123"},
                     timeout=5)
    return r.json()
```

The API key is committed to source control. The URL and timeout cannot be overridden for tests. Every environment needs a separate build.

### After (layered config)

```python
"""Order fetcher with layered configuration."""
from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
from typing import Any

import requests
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

class FetcherConfig(BaseModel):
    base_url: str = "https://api.exchange.com"
    api_key: str = Field(default="", repr=False)
    timeout_seconds: float = 5.0
    max_retries: int = 2

    @classmethod
    def from_layered(cls, cli_args: argparse.Namespace, file_path: Path) -> "FetcherConfig":
        """Build config from CLI > env > file > defaults."""
        file_data: dict[str, Any] = {}
        if file_path.exists():
            file_data = json.loads(file_path.read_text(encoding="utf-8"))
        env_data = {
            "base_url": os.environ.get("EXCHANGE_BASE_URL"),
            "api_key": os.environ.get("EXCHANGE_API_KEY"),
            "timeout_seconds": os.environ.get("EXCHANGE_TIMEOUT"),
        }
        env_data = {k: v for k, v in env_data.items() if v is not None}
        cli_data = {k: v for k, v in vars(cli_args).items() if v is not None}
        merged = {**file_data, **env_data, **cli_data}
        return cls(**merged)

def fetch_orders(config: FetcherConfig) -> list[dict[str, Any]]:
    """Fetch recent orders from the configured exchange.

    Args:
        config: Validated FetcherConfig with api_key set.

    Returns:
        List of order dicts as returned by the exchange.

    Raises:
        PermissionError: If ``api_key`` is empty.
    """
    if not config.api_key:
        raise PermissionError("EXCHANGE_API_KEY is not set")
    headers = {"X-API-KEY": config.api_key}
    resp = requests.get(
        f"{config.base_url}/orders",
        headers=headers,
        timeout=config.timeout_seconds,
    )
    resp.raise_for_status()
    return resp.json()
```

The CLI argument parser overrides env vars; env vars override file values; file values override the dataclass defaults. Tests construct a `FetcherConfig` directly with a fake URL and key — no monkey-patching of constants required.

---

## 8. Logging

`print()` is banned in production code. Use the `logging` module with structured records. The four hard rules:

1. **Log levels are meaningful** — DEBUG for tracing, INFO for milestones, WARNING for degraded mode, ERROR for failed operation, CRITICAL for failed system.
2. **Log structured context** — every record includes the symbol, user, request id, or whatever is needed to find related entries.
3. **Use lazy formatting** — `logger.info("got %d rows", n)`, not `logger.info(f"got {n} rows")`. The former skips string formatting when DEBUG is disabled.
4. **Rotate logs** — never write to a file without a rotation handler.

### Before (print statements, f-strings in log calls)

```python
def process(symbol):
    print(f"starting {symbol}")
    data = fetch(symbol)
    print(f"got {len(data)} rows")
    result = transform(data)
    print("done")
    return result
```

Output goes to stdout only, cannot be filtered by level, cannot be redirected to a file, cannot be correlated across modules, and runs even in production where no one is watching stdout.

### After (structured logging with rotation)

```python
"""Module-level logger setup."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

def configure_logging(log_dir: Path, level: str = "INFO") -> None:
    """Configure root logger with console + rotating file handlers.

    Args:
        log_dir: Directory for log files. Created if it does not exist.
        level: Logging level name, e.g. ``"INFO"`` or ``"DEBUG"``.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    file_handler = RotatingFileHandler(
        log_dir / "app.log",
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(file_handler)
    root.addHandler(console)

logger = logging.getLogger(__name__)

def process(symbol: str) -> dict[str, float]:
    """Fetch and transform data for ``symbol``."""
    logger.info("processing symbol=%s", symbol, extra={"symbol": symbol})
    data = fetch(symbol)
    logger.info("fetched rows=%d symbol=%s", len(data), symbol, extra={"symbol": symbol, "rows": len(data)})
    result = transform(data)
    logger.info("done symbol=%s result_keys=%s", symbol, list(result), extra={"symbol": symbol})
    return result
```

### Context-aware logging

For request-scoped context, use `logging.LoggerAdapter` or `structlog`:

```python
adapter = logging.LoggerAdapter(logger, {"request_id": uuid4().hex})
adapter.info("starting job")
adapter.warning("rate limit hit, backing off")
```

Every record includes `request_id`, so traces are trivial to reconstruct.

---

## 9. Code Documentation

A module without documentation is a module no one will use safely. Every package ships with a README that follows a fixed structure:

1. **Title and one-line description.**
2. **Features** — bullet list of what it does.
3. **Installation** — exact `pip install` command and Python version.
4. **Quick start** — copy-paste runnable example.
5. **Configuration** — table of every config key, type, default, and meaning.
6. **Usage** — full reference for every public function.
7. **Testing** — how to run the tests.
8. **Contributing** — branch, lint, test conventions.
9. **License.**

### Before (no README)

```
# my package
some code I wrote
```

### After (structured README)

```markdown
# price-fetcher

Fetches OHLCV data from a configurable exchange and writes CSV files.

## Features
- Layered config: CLI > env > file > defaults
- Exponential-backoff retries on transient failures
- Structured logging with rotation
- Type-hinted, mypy-strict, 95% test coverage

## Installation
```bash
pip install -r requirements.txt
```
Requires Python 3.10+.

## Quick start
```python
from fetcher import configure_logging, fetch_ohlcv
configure_logging(Path("logs"))
df = fetch_ohlcv("BTCUSDT", interval="1h", limit=500)
df.to_csv("btcusdt.csv", index=False)
```

## Configuration
| Key | Type | Default | Description |
|---|---|---|---|
| `base_url` | str | `https://api.exchange.com` | Exchange REST base URL |
| `api_key` | str | `""` | Set via `EXCHANGE_API_KEY` env var |
| `timeout_seconds` | float | `5.0` | HTTP timeout per request |
| `max_retries` | int | `2` | Number of retry attempts |

## Testing
```bash
pytest --cov=fetcher --cov-report=term-missing
```

## License
MIT.
```

### Inline comments

Reserve inline comments for **why**, not **what**. The code already says what; the comment explains the non-obvious decision.

```python
# Before (useless)
i += 1  # increment i

# After (explains the why)
# Skip the warm-up window: the first N rows are stale due to backfill
i = warm_up_window
```

### API documentation

For non-trivial packages, generate API docs from docstrings with `mkdocs` + `mkdocstrings`:

```yaml
# mkdocs.yml
site_name: price-fetcher
plugins:
  - mkdocstrings:
      handlers:
        python:
          options:
            docstring_style: google
            show_source: true
```

Running `mkdocs build` produces an HTML site where every public function's docstring becomes a navigable page. Google-style docstrings parse cleanly into Args / Returns / Raises sections because we wrote them in the standard format from section 5.

---

## Summary

| Section | Hard rule |
|---|---|
| Requirements | Write the sketch before the code. |
| Architecture | One responsibility per module. Data flows down. |
| Implementation | Functions under ~40 lines. Named after intent. |
| Type hints | `mypy --strict` passes with no warnings. |
| Docstrings | Google style, every public symbol documented. |
| Errors | Specific exceptions, domain class, context in message. |
| Config | CLI > env > file > defaults. No magic literals. |
| Logging | `logging` module, levels, rotation, lazy formatting. |
| Docs | README with the 9-section structure. Inline comments explain why. |

A module that satisfies every row of the table is production-ready. Anything less is a draft.
