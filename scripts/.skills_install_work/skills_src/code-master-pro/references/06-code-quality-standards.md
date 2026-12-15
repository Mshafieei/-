# Reference 06 — Code Quality Standards

This reference defines what "production-ready" means for code produced by Code Master Pro. Every module that ships must pass these standards. They are not aspirations — they are gates. Code that fails any gate is rejected and rewritten.

The standards are organized into ten sections: PEP 8, type hints, docstrings, error handling, logging, configuration, testing, performance, security, and documentation. The file closes with a 50-point production-readiness checklist that can be run as a single review pass.

---

## 1. PEP 8 compliance

PEP 8 is the baseline. It is not optional, and it is not "nice to have." Consistent formatting is what makes a codebase readable across a team.

### Formatting rules

- **Indentation:** 4 spaces. Never tabs.
- **Line length:** 79 characters for code, 72 for docstrings and comments. Configure your editor to show a ruler at 80.
- **Blank lines:** 2 blank lines between top-level functions and classes; 1 blank line between methods inside a class.
- **Imports:** one import per line (except `from x import a, b`), no wildcard imports (`from x import *`).
- **Whitespace:** no trailing whitespace; exactly one blank line at the end of the file; no multiple blank lines in a row.
- **String quotes:** double quotes (`"..."`) by convention — pick one and stick with it project-wide.
- **Binary operators:** break lines before the operator, not after.

### Naming conventions

| Element | Convention | Example |
|---|---|---|
| Function, method, variable | `snake_case` | `fetch_data`, `row_count` |
| Class | `PascalCase` | `TradingBot`, `AnalysisConfig` |
| Constant | `UPPER_CASE` | `MAX_RETRIES`, `DEFAULT_TIMEOUT` |
| Private | `_leading_underscore` | `_compute_metrics` |
| Module | `snake_case` | `data_pipeline.py` |
| Package | `lowercase` (no underscores) | `code_master_pro` |
| Type variable | `PascalCase` with `_T` suffix optional | `T`, `ResponseType` |

Names that describe a boolean use `is_`, `has_`, or `should_`: `is_connected`, `has_data`, `should_retry`.

### Import organization

Imports are grouped in three blocks, separated by a blank line, in this order:

```python
# 1. Standard library
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional

# 2. Third-party
import numpy as np
import pandas as pd
import requests

# 3. Local / project
from code_master_pro.config import Config
from code_master_pro.utils import hash_file
```

Run `isort --profile black` (or `ruff check --select I`) to enforce this automatically. Code Master Pro emits code that already passes `ruff` and `black --check` out of the box.

---

## 2. Type hints

Type hints are mandatory on every function signature and every public attribute. The codebase must pass `mypy --strict` with zero errors.

### Coverage rules

- **Every function** has typed parameters and return type, including `__init__`, private helpers, and lambdas that escape into module scope.
- **Module-level variables** that hold configuration or constants are typed.
- **Class attributes** on dataclasses are typed by the dataclass mechanism; on regular classes, annotate explicitly.
- **No `Any`** unless it is genuinely untyped external data, and even then document why.

### Required forms

```python
from typing import Dict, List, Optional, Tuple, Union, Callable
from pathlib import Path

# Optional for nullable — prefer Optional[X] over Union[X, None]
def find(path: Path) -> Optional[dict]:
    ...

# Union for multiple types — only when truly polymorphic
def parse(value: Union[str, bytes]) -> Dict[str, float]:
    ...

# Generics — use the typing module forms, not builtins, for 3.8 compat
def batch(items: List[str]) -> Tuple[int, int]:
    ...

# Callable signatures
Handler = Callable[[pd.DataFrame, Dict], pd.DataFrame]

# Modern syntax (Python 3.10+) is acceptable; document the min version
def mean(values: list[float]) -> float:  # OK if min Python >= 3.9
    ...
```

### Mypy discipline

- CI runs `mypy --strict --disallow-untyped-defs --disallow-any-generics`.
- `# type: ignore` is a code smell. If you must use it, add a reason: `# type: ignore[union-attr]  # pandas Index quirk`.
- Prefer narrowing with `isinstance` over `cast()` — `cast` lies to the type checker without runtime verification.

```python
# Good — runtime-checked narrowing
def process(data: Union[pd.DataFrame, pd.Series]) -> pd.DataFrame:
    if isinstance(data, pd.Series):
        data = data.to_frame()
    return data  # type narrowed to DataFrame
```

---

## 3. Docstrings

Google-style docstrings on every public function, class, method, and module. Private helpers get at least a one-line summary.

### Required sections

```python
def generate_signals(df: pd.DataFrame, params: Dict) -> pd.DataFrame:
    """Generate LONG/SHORT/EXIT/HOLD signals from OHLCV data.

    The strategy computes fast and slow moving averages, emits a LONG signal
    when the fast crosses above the slow, and a SHORT signal on the inverse.
    ATR-based stops overlay EXIT signals when price hits the stop or target.

    Args:
        df: OHLCV DataFrame with a DatetimeIndex, sorted ascending.
            Must contain columns [open, high, low, close, volume].
        params: Dict with keys 'fast', 'slow', 'atr_window',
            'atr_mult_stop', 'atr_mult_target'. See StrategyParams.

    Returns:
        The input DataFrame with added columns
        ['fast_ma', 'slow_ma', 'atr', 'stop', 'target', 'signal'].
        The 'signal' column contains strings in
        {'LONG', 'SHORT', 'EXIT', 'HOLD'}.

    Raises:
        ValueError: if required columns are missing, data is too short,
            or the index is not sorted ascending.
        TypeError: if params contains values of the wrong type.

    Examples:
        >>> df = load_ohlcv('BTCUSDT', '1h')
        >>> out = generate_signals(df, {'fast': 20, 'slow': 50})
        >>> out['signal'].value_counts()
        HOLD    421
        LONG      3
        ...
    """
```

Rules:

- **First line** is a one-sentence imperative summary, ending with a period, ≤ 79 chars.
- **Blank line** after the summary, then a longer description if useful.
- **Args** documents every parameter: name, type implied by hint, meaning, constraints.
- **Returns** describes the return value, its shape, and its semantics — not just its type.
- **Raises** lists every exception the function can raise, with the trigger condition.
- **Examples** is a doctest-runnable snippet. Run `pytest --doctest-modules` to verify.
- **Classes** get a docstring describing what they represent, plus `Attributes` section listing every public attribute.

---

## 4. Error handling

Errors are first-class. A production module raises specific exceptions, recovers where it can, and cleans up always.

### Rules

1. **Specific exceptions only.** Raise `ValueError`, `TypeError`, `KeyError`, `RuntimeError`, or a custom subclass. Never `raise Exception`.
2. **Custom hierarchy.** Domain errors inherit from a single base so callers can catch them as a group.

```python
class StrategyError(Exception):
    """Base class for all strategy errors."""

class StrategyConfigError(StrategyError):
    """Configuration is invalid or incomplete."""

class StrategyDataError(StrategyError):
    """Input data is missing required columns or is malformed."""
```

3. **No bare `except`.** `except:` swallows `KeyboardInterrupt` and `SystemExit`. Always `except Exception:` at minimum, and prefer the most specific class.

```python
# Bad
try:
    do_thing()
except:
    pass  # swallows everything including Ctrl-C

# Good
try:
    do_thing()
except (ConnectionError, TimeoutError) as exc:
    logger.warning("transient failure: %s", exc)
    raise
```

4. **Meaningful messages.** `"invalid input"` is useless. `"fast (5) must be < slow (3)"` tells the caller what to fix.
5. **Cleanup in `finally`.** Resources (files, sockets, locks) are released in `finally` or via a context manager — never in the happy path only.

```python
def read_config(path: Path) -> dict:
    fh = path.open("r")
    try:
        return json.load(fh)
    except json.JSONDecodeError as exc:
        raise StrategyConfigError(f"config at {path} is invalid JSON: {exc}") from exc
    finally:
        fh.close()
```

6. **Re-raise with context.** Use `raise ... from exc` to preserve the original traceback.

```python
try:
    value = int(raw)
except ValueError as exc:
    raise TypeError(f"expected int, got {raw!r}") from exc
```

7. **Don't catch what you can't handle.** If you cannot meaningfully recover, let it propagate. A caught-and-logged exception that continues execution often produces worse failures downstream.

---

## 5. Logging

`logging` module, not `print`. Structured, leveled, context-rich, and safe.

### Rules

1. **Module-level logger.** `logger = logging.getLogger(__name__)` at the top of every module. Never `logging.info(...)` directly.
2. **Appropriate levels:**
   - `DEBUG` — verbose internals, only useful to a developer tracing a bug.
   - `INFO` — normal operations: "bot connected", "pipeline stage done", "order placed".
   - `WARNING` — recoverable anomalies: "rate limit hit, backing off", "config key missing, using default".
   - `ERROR` — operation failed but the process continues: "notifier failed, alert lost".
   - `CRITICAL` — process cannot continue: "circuit breaker tripped, stopping".
3. **Structured format.** Use `json` or `key=value` so logs are machine-parseable.

```python
import logging.config

LOGGING_CONFIG = {
    "version": 1,
    "formatters": {
        "json": {
            "format": '{"ts":"%(asctime)s","level":"%(levelname)s",'
                      '"logger":"%(name)s","msg":"%(message)s"}'
        }
    },
    "handlers": {
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": "app.log",
            "maxBytes": 10_000_000,
            "backupCount": 5,
            "formatter": "json"
        }
    },
    "root": {"handlers": ["file"], "level": "INFO"},
}
logging.config.dictConfig(LOGGING_CONFIG)
```

4. **Context in every message.** Include identifiers: order id, symbol, stage name, row count.

```python
logger.info("order placed side=%s size=%s id=%s", side, size, order_id)
```

5. **Lazy formatting.** Pass args as positional parameters (`logger.info("x=%s", x)`) so the format string is only built if the level is enabled. Never `logger.info(f"x={x}")` — the f-string is always evaluated.
6. **No secrets.** API keys, passwords, tokens must never appear in logs. Use a `logging.Filter` to redact.

```python
class SecretFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if "api_key" in record.getMessage().lower():
            record.msg = record.msg.replace(record.args.get("api_key", ""), "***")
        return True
```

7. **Log rotation.** Always configure `RotatingFileHandler` or `TimedRotatingFileHandler`. An unbounded log file fills the disk.
8. **Exceptions are logged with traceback.** `logger.exception(...)` inside an `except` block includes the full traceback. Never `logger.error(str(exc))` alone.

---

## 6. Configuration

No hard-coded values. Every tunable parameter lives in a config file, an environment variable, or a CLI argument.

### Rules

1. **Config files** for non-secret defaults: JSON or YAML.

```json
{
    "strategy": {"fast": 20, "slow": 50, "atr_window": 14},
    "poll_seconds": 60,
    "max_consecutive_errors": 5
}
```

2. **Environment variables** for secrets and environment-specific values.

```python
import os
api_key = os.environ["EXCHANGE_API_KEY"]  # raises if missing — fail fast
telegram_token = os.getenv("TELEGRAM_TOKEN", "")  # optional with default
```

3. **CLI args** with `argparse` for entry points.

```python
import argparse

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run the trading bot.")
    p.add_argument("--config", required=True, help="Path to config.json")
    p.add_argument("--dry-run", action="store_true",
                   help="Generate signals without placing orders")
    p.add_argument("--log-level", default="INFO",
                   choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return p.parse_args()
```

4. **Typed config via dataclass.** Load the raw dict, validate, instantiate a frozen dataclass.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Config:
    fast: int
    slow: int
    poll_seconds: float = 60.0

    def __post_init__(self) -> None:
        if self.fast >= self.slow:
            raise ValueError("fast must be < slow")

cfg = Config(**json.loads(Path("config.json").read_text()))
```

5. **Layered precedence:** defaults < config file < environment variables < CLI args. The most specific wins.
6. **Never hard-code** file paths, URLs, time intervals, thresholds, symbols, or credentials in source.

---

## 7. Testing

Tests are mandatory. Coverage ≥ 80%. Every public API is tested. Every edge case and error condition is tested. Tests run in CI.

### Rules

1. **Coverage ≥ 80%.** Measured with `pytest-cov`: `pytest --cov=src --cov-report=term --cov-fail-under=80`.
2. **All public functions and classes** have at least one test.
3. **Edge cases tested:** empty input, single-element input, NaN/None, zero, negative, very large values, unicode strings.
4. **Error conditions tested:** invalid input raises the right exception; missing files raise `FileNotFoundError`; network failures are retried or propagated correctly.
5. **Tests are deterministic.** No wall-clock dependency, no real network, no real filesystem outside `tmp_path`. Seed every RNG.
6. **Tests are isolated.** Each test creates and destroys its own fixtures. No shared mutable state across tests.
7. **Test layout mirrors source layout.** `src/foo.py` → `tests/test_foo.py`.

```python
# tests/test_strategy.py
import numpy as np
import pandas as pd
import pytest
from strategy import generate_signals, StrategyParams


@pytest.fixture
def ohlcv():
    rng = np.random.default_rng(42)
    n = 200
    close = 100 + np.cumsum(rng.normal(0, 1, n))
    return pd.DataFrame({
        "open": close, "high": close + 1, "low": close - 1,
        "close": close, "volume": rng.integers(100, 1000, n),
    }, index=pd.date_range("2024-01-01", periods=n, freq="D"))


class TestGenerateSignals:
    def test_returns_signal_column(self, ohlcv):
        out = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        assert "signal" in out.columns

    def test_empty_input_raises(self):
        with pytest.raises(ValueError):
            generate_signals(pd.DataFrame(columns=["open","high","low","close","volume"]),
                             {"fast": 10, "slow": 30})

    def test_no_lookahead(self, ohlcv):
        # corrupt future bars; past signals must not change
        a = generate_signals(ohlcv, {"fast": 10, "slow": 30})
        corrupted = ohlcv.copy()
        corrupted.iloc[150:, corrupted.columns.get_loc("close")] *= 10
        b = generate_signals(corrupted, {"fast": 10, "slow": 30})
        assert (a["signal"].iloc[:150] == b["signal"].iloc[:150]).all()
```

8. **Parametrize** when the same logic applies to many inputs.

```python
@pytest.mark.parametrize("value, expected", [
    (75.0, "overbought"), (50.0, "neutral"), (25.0, "oversold"),
])
def test_interpret(value, expected):
    assert interpret(value) == expected
```

9. **CI-ready.** `pytest tests/` runs cleanly with no external services running. Mock all I/O.

---

## 8. Performance

Code must be correct first, then fast. But "fast enough" is a quality gate — a 1000x slowdown from a careless loop is a bug.

### Rules

1. **Vectorize, don't loop.** Pandas and numpy operations over Python loops.

```python
# Bad — 1000x slower on a 1M-row frame
for i in range(len(df)):
    df.loc[i, "ret"] = df.loc[i, "close"] / df.loc[i-1, "close"] - 1

# Good
df["ret"] = df["close"].pct_change()
```

2. **Efficient data structures.** Use `set` for membership tests, `dict` for lookups, not `list`.

```python
# Bad — O(n) lookup
if symbol in symbols_list: ...

# Good — O(1) lookup
if symbol in symbols_set: ...
```

3. **Caching** for expensive pure functions.

```python
from functools import lru_cache

@lru_cache(maxsize=128)
def fib(n: int) -> int:
    return n if n < 2 else fib(n - 1) + fib(n - 2)
```

4. **Memory-conscious.** Use `dtype` arguments on `read_csv`; drop columns you don't need; stream with `chunksize` for large files.

```python
df = pd.read_csv("big.csv", usecols=["date", "close"],
                 dtype={"close": "float32"}, parse_dates=["date"])
```

5. **No unnecessary copies.** `df.copy()` is sometimes needed for safety, but copying a 1 GB frame inside a hot loop is fatal. Profile before optimizing, but never copy blindly.
6. **Generator over list** when you only iterate once and the data is large.

```python
# Memory-bound
def read_rows(path: Path):
    with path.open() as fh:
        for line in fh:
            yield parse(line)
```

7. **Profile, don't guess.** `cProfile` and `line_profiler` find the real bottleneck. Intuition about performance is wrong ~50% of the time.

---

## 9. Security

Code that handles money, credentials, or user input must be hostile to misuse by default.

### Rules

1. **No secrets in code.** No API keys, passwords, tokens in source files, config files committed to git, or log lines. Use environment variables or a secrets manager.
2. **Input validation.** Validate at every trust boundary — file paths, user input, API responses.

```python
def read_file(path: Path) -> str:
    resolved = path.resolve()
    base = Path("/var/data").resolve()
    if not str(resolved).startswith(str(base)):
        raise ValueError(f"path escapes allowed directory: {path}")
    return resolved.read_text()
```

3. **Safe file operations.** No `os.system`, no `subprocess.run(..., shell=True)` with user input, no `pickle` on untrusted data.

```python
# Bad — shell injection
os.system(f"convert {user_filename} out.png")

# Good — argument list, no shell
subprocess.run(["convert", user_filename, "out.png"], check=True)
```

4. **No `eval` / `exec`.** Ever. If you think you need them, you almost certainly want `ast.literal_eval` or a real parser.
5. **Parameterized queries.** Never f-string SQL.

```python
# Bad — SQL injection
cursor.execute(f"SELECT * FROM users WHERE name = '{name}'")

# Good — parameterized
cursor.execute("SELECT * FROM users WHERE name = ?", (name,))
```

6. **Secrets redaction in logs.** (See section 5.)
7. **TLS for network.** `https://` endpoints, certificate verification on. Never `verify=False`.
8. **Least privilege.** API keys scoped to the minimum needed — read-only keys for analysis, trade-only keys for execution, never admin keys in code.
9. **Dependency pinning.** `requirements.txt` with exact versions; run `pip-audit` or `safety check` in CI for known vulnerabilities.
10. **No `chmod 777`.** Files and directories created by the code have restrictive permissions (`0o600` for files containing secrets).

---

## 10. Documentation

Code is read more than it is written. Documentation makes the codebase navigable.

### Rules

1. **README.md** at the project root with: installation, usage, examples, configuration, testing instructions.

```markdown
# Project Name

One-paragraph description of what this does.

## Installation

    pip install -r requirements.txt

## Usage

    python main.py --config config.json

## Configuration

See `config.example.json` for all options.

## Testing

    pytest tests/

## Examples

See `examples/` for runnable demos.
```

2. **Inline comments** for complex logic only. Comment the *why*, not the *what*.

```python
# Wilder smoothing uses alpha = 1/period, not 2/(period+1) like EMA.
# This matches the original RSI paper and every major charting platform.
avg_gain = gain.ewm(alpha=1.0 / period, adjust=False).mean()
```

3. **API docs.** For libraries, generate with `sphinx` or `pdoc`. For internal modules, the docstrings are the API docs.
4. **CHANGELOG.md** for user-visible changes per release.
5. **CONTRIBUTING.md** if the project accepts external contributions — code style, test requirements, PR process.
6. **Examples** in an `examples/` directory — runnable scripts that demonstrate the main use cases.
7. **No stale docs.** A comment that disagrees with the code is worse than no comment. Update docs in the same commit that changes the code.

---

## 50-Point Production-Readiness Checklist

Run this checklist before declaring any module "done." Every box must be checked or explicitly waived with a written reason.

### PEP 8 (5 points)
- [ ] 1. Code passes `ruff check` with zero errors
- [ ] 2. Code passes `black --check` (or equivalent formatter) with zero diffs
- [ ] 3. Imports are sorted into stdlib / third-party / local groups
- [ ] 4. No line exceeds 79 characters (code) or 72 (comments/docstrings)
- [ ] 5. Naming follows snake_case / PascalCase / UPPER_CASE conventions consistently

### Type hints (5 points)
- [ ] 6. Every function has typed parameters and return type
- [ ] 7. Every public class attribute is annotated
- [ ] 8. `mypy --strict` passes with zero errors
- [ ] 9. No `Any` without a documented reason
- [ ] 10. No `# type: ignore` without a specific error code and a comment

### Docstrings (5 points)
- [ ] 11. Every public function/method has a Google-style docstring
- [ ] 12. Every class has a docstring with an Attributes section
- [ ] 13. Every module has a top-level docstring
- [ ] 14. Docstrings include Args, Returns, Raises where applicable
- [ ] 15. At least one Example section is doctest-runnable and passes

### Error handling (5 points)
- [ ] 16. Only specific exceptions are raised (no bare `raise Exception`)
- [ ] 17. Custom exception hierarchy exists for domain errors
- [ ] 18. No bare `except:` anywhere in the codebase
- [ ] 19. Resource cleanup uses `finally` or context managers
- [ ] 20. Re-raised exceptions preserve the cause with `raise ... from exc`

### Logging (5 points)
- [ ] 21. Module-level `logger = logging.getLogger(__name__)` in every module
- [ ] 22. No `print()` statements in production code
- [ ] 23. Logging is structured (JSON or key=value) and rotated
- [ ] 24. No secrets appear in any log line (verified by grep)
- [ ] 25. `logger.exception()` used inside `except` blocks for tracebacks

### Configuration (5 points)
- [ ] 26. No hard-coded file paths, URLs, or time intervals in source
- [ ] 27. Secrets come from environment variables, not config files in git
- [ ] 28. Config is validated at load time (dataclass `__post_init__` or pydantic)
- [ ] 29. CLI entry points use `argparse` with help text on every flag
- [ ] 30. A `config.example.json` exists with all keys documented

### Testing (5 points)
- [ ] 31. Test coverage ≥ 80% (`pytest --cov-fail-under=80`)
- [ ] 32. All public functions and classes have at least one test
- [ ] 33. Edge cases tested: empty, NaN, zero, negative, very large
- [ ] 34. Error conditions tested: invalid input raises the right exception
- [ ] 35. Tests are deterministic (seeded RNGs, mocked I/O, `tmp_path`)

### Performance (5 points)
- [ ] 36. No Python loops where pandas/numpy vectorization applies
- [ ] 37. Membership tests use `set`/`dict`, not `list`
- [ ] 38. Expensive pure functions cached with `lru_cache` where appropriate
- [ ] 39. Large files read with `usecols`/`dtype`/`chunksize`
- [ ] 40. No unnecessary `df.copy()` of large frames inside hot loops

### Security (5 points)
- [ ] 41. No secrets in source, configs, or logs (verified by `gitleaks` or equivalent)
- [ ] 42. No `eval`, `exec`, `pickle.loads` on untrusted data
- [ ] 43. No `subprocess.run(..., shell=True)` with user input
- [ ] 44. SQL uses parameterized queries, never f-strings
- [ ] 45. Network calls use HTTPS with certificate verification enabled

### Documentation (5 points)
- [ ] 46. README.md with installation, usage, configuration, testing sections
- [ ] 47. Inline comments explain *why* complex logic works, not *what* it does
- [ ] 48. CHANGELOG.md tracks user-visible changes per release
- [ ] 49. `examples/` directory contains at least one runnable demo
- [ ] 50. No stale comments or docstrings that disagree with the code

---

## Using the checklist

A reviewer (human or automated) walks the checklist against every PR. Any unchecked box blocks merge unless the author attaches a written waiver explaining why the standard does not apply and what compensating control exists.

Code Master Pro emits code that passes all 50 points by default. When a user requests a shortcut that violates a point ("skip the tests", "just print it", "hard-code the key"), the skill refuses and cites the relevant point in this reference. The standards are the contract — between the skill, the engineer using it, and the team that will maintain the code after.
