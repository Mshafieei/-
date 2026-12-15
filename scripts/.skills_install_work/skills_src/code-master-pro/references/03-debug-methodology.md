# 03 — Debug Methodology: Bug Taxonomy and Repair

This reference is the operational manual for the debug stage of Code Master Pro. Every bug that ships from this skill is classified into one of eight layers, detected with the listed instrument, and repaired with the listed fix pattern. The goal is not "the code runs" — it is "the code runs correctly on every input the production environment will throw at it."

## Table of Contents

1. Bug Severity Classification
2. Layer 1 — Syntax Errors
3. Layer 2 — Runtime Errors
4. Layer 3 — Logic Errors
5. Layer 4 — Trading-Specific Bugs
6. Layer 5 — Edge Cases
7. Layer 6 — Performance Bugs
8. Layer 7 — Security Bugs
9. Layer 8 — Debugging Tools

---

## 1. Bug Severity Classification

Every detected bug is tagged with one of four severity levels. Severity drives whether the engine blocks shipping or proceeds with a warning.

| Severity | Definition | Action |
|---|---|---|
| `CRITICAL` | Produces incorrect results, leaks capital, or compromises security | Block all further stages until fixed |
| `HIGH` | Causes intermittent failures on real data, or crashes specific inputs | Fix before any merge |
| `MEDIUM` | Degrades performance or maintainability, does not break correctness | Fix during the upgrade stage |
| `LOW` | Stylistic or convention violation | Fix opportunistically |

The debug engine emits a per-layer summary at the end of each run, e.g. `DEBUG SUMMARY: critical=0 high=2 medium=5 low=1`.

---

## 2. Layer 1 — Syntax Errors

Syntax errors prevent the file from importing. They are detected before any other analysis because nothing else can run on a file that fails to parse.

### 2.1 Detection

Two instruments catch every class of syntax error:

```python
import ast
import py_compile
from pathlib import Path

def detect_syntax_errors(file_path: Path) -> list[dict]:
    """Run py_compile and ast.parse; return structured failures."""
    errors: list[dict] = []
    source = file_path.read_text(encoding="utf-8")

    # Instrument 1: py_compile reports line-level syntax errors
    try:
        py_compile.compile(str(file_path), doraise=True)
    except py_compile.PyCompileError as exc:
        errors.append({
            "type": "syntax_error",
            "line": _extract_lineno(exc),
            "message": str(exc),
            "severity": "CRITICAL",
        })

    # Instrument 2: ast.parse reports precise offsets
    try:
        ast.parse(source, filename=str(file_path))
    except SyntaxError as exc:
        errors.append({
            "type": "syntax_error",
            "line": exc.lineno,
            "offset": exc.offset,
            "message": exc.msg,
            "severity": "CRITICAL",
        })
    return errors
```

### 2.2 Common syntax mistakes

| Mistake | Symptom | Fix |
|---|---|---|
| Missing colon | `SyntaxError: expected ':'` | Add the colon after the def/if/for header |
| Unclosed bracket | `SyntaxError: '(' was never closed` | Balance the bracket; enable editor bracket matching |
| Mixed indentation | `IndentationError: unindent does not match` | Configure editor to insert 4 spaces, never tabs |
| Trailing comma in call | `SyntaxError: invalid syntax` (Python < 3.7) | Upgrade or remove the comma |
| Unescaped backslash in string | `SyntaxWarning: invalid escape sequence` | Use raw string `r"..."` or escape `\\` |

### 2.3 Before / After

```python
# Before — missing colon and unbalanced parens
def compute_sma(values window
    return values.rolling(window.mean()

# After
def compute_sma(values, window):
    return values.rolling(window).mean()
```

### 2.4 Prevention

- Editor: enable format-on-save with `black` and lint-on-save with `ruff`. Both will refuse to write a syntactically invalid file.
- Pre-commit: install the `pre-commit` hook with `ruff check --fix` and `black --check`.
- CI: the first step in any pipeline is `python -m compileall src/`. If this fails, every later step is wasted.

---

## 3. Layer 2 — Runtime Errors

Runtime errors crash the program at a specific call site. The exception type is the first clue — each type has its own repair pattern.

### 3.1 TypeError — wrong type passed

```python
# Before
def compute_returns(prices):
    return (prices[1:] - prices[:-1]) / prices[:-1]

# Called with a list
compute_returns([100, 110, 121])
# TypeError: unsupported operand type(s) for -: 'list' and 'list'
```

**Fix** — convert to a Series at the boundary, or validate and raise with a useful message:

```python
# After
def compute_returns(prices: pd.Series) -> pd.Series:
    if not isinstance(prices, pd.Series):
        raise TypeError(f"prices must be a Series, got {type(prices).__name__}")
    prices = prices.astype(float)
    return (prices.iloc[1:].values - prices.iloc[:-1].values) / prices.iloc[:-1].values
```

### 3.2 ZeroDivisionError

```python
# Before
def safe_ratio(numerator, denominator):
    return numerator / denominator
```

**Fix** — handle the zero case explicitly:

```python
# After
def safe_ratio(numerator: float, denominator: float) -> float | None:
    """Return ``numerator / denominator`` or ``None`` if denom is zero."""
    if denominator == 0:
        logger.warning("zero denominator in safe_ratio, returning None")
        return None
    return numerator / denominator
```

### 3.3 KeyError — missing dict key

```python
# Before
price = row["close"]   # KeyError if row is missing the column

# After — explicit lookup with fallback
try:
    price = row["close"]
except KeyError as exc:
    raise ConfigError(f"row is missing required column {exc}") from exc

# Or use .get() with a sentinel
price = row.get("close")
if price is None:
    raise ConfigError("row is missing required column 'close'")
```

### 3.4 IndexError — out of bounds

```python
# Before
def last_three(values):
    return values[-3], values[-2], values[-1]

# After — guard the length
def last_three(values: list[float]) -> tuple[float, float, float]:
    if len(values) < 3:
        raise ValueError(f"need at least 3 values, got {len(values)}")
    return values[-3], values[-2], values[-1]
```

### 3.5 AttributeError — None has no attribute

This is the single most common crash in Python code that calls into untyped third-party libraries.

```python
# Before
def process(row):
    price = row.get("price")
    return price * 1.1   # AttributeError: 'NoneType' object has no attribute '__mul__'
```

**Fix** — check for `None` explicitly:

```python
# After
def process(row: dict) -> float | None:
    price = row.get("price")
    if price is None:
        logger.warning("row missing 'price', skipping")
        return None
    return float(price) * 1.1
```

### 3.6 ValueError — invalid value

```python
# Before
def set_window(window):
    return pd.Series([1, 2, 3]).rolling(window).mean()

set_window(-1)   # ValueError: window must be non-negative
```

**Fix** — validate at the function boundary:

```python
# After
def set_window(window: int) -> pd.Series:
    if not isinstance(window, int):
        raise TypeError(f"window must be int, got {type(window).__name__}")
    if window < 1:
        raise ValueError(f"window must be >= 1, got {window}")
    return pd.Series([1.0, 2.0, 3.0]).rolling(window).mean()
```

### 3.7 ImportError — missing module

```python
# Before
import pandas as pd   # ImportError if pandas not installed

# After — feature flag with a helpful error
try:
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False

def requires_pandas():
    if not HAS_PANDAS:
        raise ImportError(
            "pandas is required for this function. "
            "Install with: pip install pandas"
        )
```

---

## 4. Layer 3 — Logic Errors

Logic errors produce output without raising — but the output is wrong. They are the hardest to detect because the program does not crash.

### 4.1 Incorrect formulas (SMA vs EMA)

```python
# Before — labeled as EMA, computed as SMA
def exponential_moving_average(values, span):
    return values.rolling(span).mean()   # WRONG: this is SMA
```

**Fix** — use the correct API:

```python
# After
def exponential_moving_average(values: pd.Series, span: int) -> pd.Series:
    """EMA with the configured decay span."""
    return values.ewm(span=span, adjust=False).mean()
```

**Detection** — write a property test: an EMA with a very large span should converge toward the mean, and the latest value should be much closer to the input than an SMA of the same span.

### 4.2 Off-by-one in loops and slicing

```python
# Before — should average 20 rows, averages 21
def sma(values, window):
    return sum(values[-window-1:-1]) / window   # off-by-one
```

**Fix** — use a half-open slice with a clear boundary:

```python
# After
def sma(values: list[float], window: int) -> float:
    if len(values) < window:
        raise ValueError(f"need >= {window} values, got {len(values)}")
    return sum(values[-window:]) / window   # last `window` elements, inclusive of [-1]
```

**Detection** — test that `sma([1, 2, 3, 4, 5], window=3) == 4.0` (mean of [3, 4, 5]).

### 4.3 Wrong conditional logic

```python
# Before — fires when price is below threshold (but comment says above)
# Trigger signal when price > 100
if price < 100:
    signal = "BUY"
```

**Fix** — match the comment, then remove the comment with a named constant:

```python
# After
BUY_THRESHOLD = 100.0
if price > BUY_THRESHOLD:
    signal = "BUY"
```

**Detection** — boundary test: `assert signal_for(100.0) == "HOLD"` and `assert signal_for(100.01) == "BUY"`.

### 4.4 Incorrect variable references

```python
# Before — typo: `close` vs `closes`
def compute_returns(df):
    closes = df["close"]
    return closes.pct_change() + closes.iloc[:-1].values   # WRONG variable
```

**Fix** — enable `mypy --strict` and `ruff` to catch undefined names; use autocomplete-friendly variable names:

```python
# After
def compute_returns(df: pd.DataFrame) -> pd.Series:
    close = df["close"]
    return close.pct_change()
```

---

## 5. Layer 4 — Trading-Specific Bugs

Trading code has its own bug class because it operates on time-series data and the most expensive bugs are the ones that look like profitable strategies.

### 5.1 Look-ahead bias

Using information that was not yet available at decision time. This is the most dangerous trading bug because backtests show inflated profits that vanish in live trading.

```python
# Before — uses today's close to decide today's signal
def generate_signal(df):
    if df["close"].iloc[-1] > df["close"].iloc[-2]:   # today's close vs yesterday's
        return "BUY"                                  # but "today's close" was not known at open
```

The bug: `df["close"].iloc[-1]` is the close of the current bar, which is only known when the bar closes. If the signal is acted upon at the open of the same bar, the strategy has seen the future.

**Detection** — audit every `.iloc[-1]`, `.iloc[0]` (when 0 means current), and `shift(-1)`:

```python
# Scan a source tree for look-ahead patterns
import re
LOOKAHEAD_PATTERNS = [
    r"\.iloc\[-1\]",
    r"\.iloc\[0\]",
    r"shift\(-\d+\)",
    r"\.iat\[-1",
]
def scan_lookahead(source: str) -> list[tuple[int, str]]:
    hits = []
    for lineno, line in enumerate(source.splitlines(), 1):
        for pattern in LOOKAHEAD_PATTERNS:
            if re.search(pattern, line):
                hits.append((lineno, line.strip()))
    return hits
```

**Fix** — shift the decision series forward so the signal at bar `t` uses only data up to and including bar `t-1`:

```python
# After
def generate_signal(df: pd.DataFrame) -> pd.Series:
    """Signal at bar t uses only data through bar t-1."""
    prior_close = df["close"].shift(1)              # close of previous bar
    prior_prior_close = df["close"].shift(2)
    signal = (prior_close > prior_prior_close).map({True: "BUY", False: "HOLD"})
    return signal
```

### 5.2 Survivorship bias

Testing only on assets that survived to the end of the period, ignoring those that were delisted.

**Detection** — list the symbols in the test set and compare against the historical universe:

```python
# Before
df = pd.read_csv("current_sp500.csv")   # only companies in the S&P today
backtest(df)
# Result is biased upward — the bankrupt companies are missing
```

**Fix** — use a point-in-time universe file:

```python
# After — reconstruct the universe as it existed at each decision date
universe = pd.read_csv("sp500_point_in_time.csv")  # symbol, date_added, date_removed
universe_at_t = universe[
    (universe["date_added"] <= decision_date)
    & (universe["date_removed"] > decision_date)
]
```

### 5.3 Data leakage

Using future data in feature engineering, scaling, or model training.

```python
# Before — fit scaler on the full dataset, then split
from sklearn.preprocessing import StandardScaler
scaler = StandardScaler().fit(df)        # LEAK: scaler saw the test set
df_scaled = scaler.transform(df)
train, test = train_test_split(df_scaled)
```

**Fix** — fit on train only, transform test with the train-fitted scaler:

```python
# After
train, test = train_test_split(df)
scaler = StandardScaler().fit(train)
train_scaled = scaler.transform(train)
test_scaled = scaler.transform(test)
```

**Detection** — write a test that fits the scaler on train only, transforms test, and asserts the result is invariant to changes in the test set's scale.

---

## 6. Layer 5 — Edge Cases

Edge cases break code that works on normal inputs. Every public function must declare its behavior on each of these inputs.

### 6.1 Empty DataFrame

```python
# Before — crashes on empty input
def compute_returns(df):
    return df["close"].pct_change()   # KeyError on empty df

# After
def compute_returns(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        logger.warning("compute_returns called on empty df")
        return pd.Series(dtype=float)
    if "close" not in df.columns:
        raise KeyError("df must contain a 'close' column")
    return df["close"].pct_change()
```

### 6.2 Single-row DataFrame

```python
# Before — division by zero or empty result
def normalize(df):
    return (df - df.mean()) / df.std()
# On a single row: std=0 -> division by zero -> NaN

# After
def normalize(df: pd.DataFrame) -> pd.DataFrame:
    if len(df) < 2:
        logger.warning("normalize requires >= 2 rows, returning copy")
        return df.copy()
    return (df - df.mean()) / df.std()
```

### 6.3 All-NaN columns

```python
# Before — propagates NaN silently
def fillna_mean(df):
    return df.fillna(df.mean())   # if column is all-NaN, mean is NaN, nothing filled

# After
def fillna_mean(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    for col in result.columns:
        col_mean = result[col].mean()
        if pd.isna(col_mean):
            logger.warning("column %s is all-NaN, leaving as-is", col)
            continue
        result[col] = result[col].fillna(col_mean)
    return result
```

### 6.4 Extreme values (inf, -inf, very large)

```python
# Before — inf corrupts downstream math
def compute_stats(df):
    return {"mean": df["price"].mean(), "std": df["price"].std()}
# If price has inf, mean is inf, std is NaN

# After — sanitize before computing
def compute_stats(df: pd.DataFrame) -> dict[str, float]:
    prices = df["price"].replace([float("inf"), float("-inf")], pd.NA).dropna()
    if prices.empty:
        return {"mean": float("nan"), "std": float("nan")}
    return {"mean": float(prices.mean()), "std": float(prices.std())}
```

### 6.5 Zero values in denominators

```python
# Before
def safe_divide(a, b):
    return a / b   # ZeroDivisionError when b is 0

# After
def safe_divide(a: float, b: float, default: float | None = None) -> float | None:
    if b == 0:
        logger.debug("safe_divide: zero denominator, returning default=%s", default)
        return default
    return a / b
```

**Prevention** — every test file ships with an edge-case test class (see reference 02 section 5). Failing to add an edge-case test for a public function is a CI error.

---

## 7. Layer 6 — Performance Bugs

Performance bugs do not crash — they burn CPU and memory silently. They are detected by profiling, not by running the code once.

### 7.1 N+1 query pattern

```python
# Before — one query per symbol
def fetch_all(symbols):
    rows = []
    for s in symbols:
        rows.append(db.execute(f"SELECT price FROM ticks WHERE sym='{s}' ORDER BY ts DESC LIMIT 1"))
    return rows
# 500 symbols -> 500 round-trips -> 5 seconds
```

**Fix** — single batched query:

```python
# After — one query for all symbols
def fetch_all(symbols: list[str]) -> dict[str, float]:
    placeholders = ",".join(["%s"] * len(symbols))
    rows = db.execute(
        f"SELECT sym, price FROM ticks "
        f"WHERE sym IN ({placeholders}) "
        f"AND ts = (SELECT MAX(ts) FROM ticks t2 WHERE t2.sym = ticks.sym)",
        symbols,
    )
    return {r["sym"]: r["price"] for r in rows}
```

### 7.2 Unnecessary for-loops (should be vectorized)

```python
# Before — Python loop over pandas rows
def add_returns(df):
    returns = []
    for i in range(1, len(df)):
        prev = df["close"].iloc[i - 1]
        cur = df["close"].iloc[i]
        returns.append((cur - prev) / prev)
    return returns
# 100k rows -> ~3 seconds
```

**Fix** — vectorize:

```python
# After
def add_returns(df: pd.DataFrame) -> pd.Series:
    return df["close"].pct_change()
# 100k rows -> ~1 ms
```

**Detection** — `cProfile` flags `iterrows`, `itertuples`, and explicit `for` loops over DataFrame rows as hotspots.

### 7.3 Redundant computation

```python
# Before — computes the rolling mean twice
def normalized_sma(df, window):
    sma = df["close"].rolling(window).mean()
    sma2 = df["close"].rolling(window).mean()   # redundant
    return sma / sma2
```

**Fix** — compute once, reuse:

```python
# After
def normalized_sma(df: pd.DataFrame, window: int) -> pd.Series:
    sma = df["close"].rolling(window).mean()
    return sma / sma
```

### 7.4 Memory leaks (growing lists/dicts)

```python
# Before — appends to a list across calls
_cache: list = []
def process(item):
    _cache.append(item)   # grows unbounded across the process lifetime
    return transform(item)
```

**Fix** — bounded cache or per-call scope:

```python
# After — use functools.lru_cache for memoization with a bound
from functools import lru_cache

@lru_cache(maxsize=1024)
def process(item: tuple) -> float:
    return transform(item)
```

### 7.5 Slow string concatenation

```python
# Before — quadratic in string length
def build_csv(rows):
    s = ""
    for r in rows:
        s += ",".join(r) + "\n"   # each += creates a new string
    return s
```

**Fix** — collect and join:

```python
# After
def build_csv(rows: list[list[str]]) -> str:
    return "".join(",".join(r) + "\n" for r in rows)
```

---

## 8. Layer 7 — Security Bugs

Security bugs are the only class that can produce catastrophic, irreversible damage. They get their own layer and a higher severity floor.

### 8.1 SQL injection

```python
# Before — string interpolation into SQL
def get_price(symbol):
    q = f"SELECT price FROM ticks WHERE sym='{symbol}'"
    return db.execute(q)
# Input: '; DROP TABLE ticks; --   ->  drops the table
```

**Fix** — parameterized queries:

```python
# After
def get_price(symbol: str) -> float:
    if not _is_valid_symbol(symbol):
        raise ValueError(f"invalid symbol: {symbol!r}")
    return db.execute("SELECT price FROM ticks WHERE sym = %s", (symbol,))[0]["price"]
```

### 8.2 Command injection

```python
# Before — shell=True with user input
import subprocess
def fetch(symbol):
    subprocess.run(f"curl https://api.exchange.com/price?sym={symbol}", shell=True)
# Input: BTC; rm -rf /   ->  shell interprets the semicolon
```

**Fix** — never use `shell=True`; pass argv:

```python
# After
def fetch(symbol: str) -> bytes:
    if not _is_valid_symbol(symbol):
        raise ValueError(f"invalid symbol: {symbol!r}")
    result = subprocess.run(
        ["curl", "--silent", f"https://api.exchange.com/price?sym={symbol}"],
        capture_output=True,
        check=True,
        timeout=10,
    )
    return result.stdout
```

### 8.3 Hard-coded secrets

```python
# Before
API_KEY = "sk_live_abc123"
def fetch():
    headers = {"X-API-KEY": API_KEY}
    ...
```

**Detection** — scan source for high-entropy strings:

```python
import re
SECRET_PATTERNS = [
    r"sk_live_[A-Za-z0-9]{16,}",
    r"sk_test_[A-Za-z0-9]{16,}",
    r"AKIA[0-9A-Z]{16}",                       # AWS access key
    r"ghp_[A-Za-z0-9]{36}",                    # GitHub PAT
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
]
def scan_secrets(source: str) -> list[tuple[int, str]]:
    hits = []
    for lineno, line in enumerate(source.splitlines(), 1):
        for pat in SECRET_PATTERNS:
            if re.search(pat, line):
                hits.append((lineno, line.strip()))
    return hits
```

**Fix** — read from environment; fail loudly if absent:

```python
# After
import os
API_KEY = os.environ.get("EXCHANGE_API_KEY")
if not API_KEY:
    raise ConfigError("EXCHANGE_API_KEY environment variable is not set")
```

### 8.4 Unsafe deserialization

```python
# Before — pickle from untrusted source
import pickle
def load_state(blob: bytes):
    return pickle.loads(blob)   # arbitrary code execution if blob is hostile
```

**Fix** — use a safe format; if pickle is unavoidable, restrict the allowed classes:

```python
# After
import json
def load_state(blob: bytes) -> dict:
    return json.loads(blob.decode("utf-8"))
```

### 8.5 Path traversal

```python
# Before — user-controlled path joins parent directory
from pathlib import Path
def read_config(name: str) -> str:
    return Path("/etc/app").joinpath(name).read_text()
# Input: ../../../etc/passwd   ->  reads /etc/passwd
```

**Fix** — resolve and verify the path stays within the allowed root:

```python
# After
def read_config(name: str) -> str:
    root = Path("/etc/app").resolve()
    target = (root / name).resolve()
    if not str(target).startswith(str(root) + os.sep):
        raise PermissionError(f"path traversal blocked: {name!r}")
    return target.read_text()
```

---

## 9. Layer 8 — Debugging Tools

When the bug is not in any of the seven layers above, the debugger must work it out interactively. Five instruments cover every case.

### 9.1 pdb — interactive breakpoint

```python
import pdb; pdb.set_trace()   # Python 3.6 and earlier
breakpoint()                  # Python 3.7+ — uses the configured debugger
```

Essential commands:

| Command | Action |
|---|---|
| `n` | next — execute the current line, stop at the next |
| `s` | step — step into a function call |
| `c` | continue — run until the next breakpoint |
| `p expr` | print the value of an expression |
| `pp expr` | pretty-print an expression (dicts, lists) |
| `l` | list 11 lines around the current position |
| `w` | where — print the full stack trace |
| `a` | args — print arguments to the current function |
| `q` | quit — exit the debugger and the program |

For long-running programs, set the breakpoint just before the failure:

```python
def compute(s):
    if s.iloc[-1] < 0:   # condition that triggers the bug
        breakpoint()     # drops into the debugger only on the bug case
    return _expensive(s)
```

### 9.2 Logging-based debugging

For distributed or async code where a breakpoint is impractical, add structured logs at the boundary of each step. The rule: log the inputs and outputs of every public function at DEBUG level.

```python
def compute_returns(prices: pd.Series) -> pd.Series:
    logger.debug("compute_returns in: len=%d first=%s last=%s",
                 len(prices), prices.iloc[0] if len(prices) else None,
                 prices.iloc[-1] if len(prices) else None)
    result = prices.pct_change()
    logger.debug("compute_returns out: len=%d n_nan=%d",
                 len(result), int(result.isna().sum()))
    return result
```

Toggle the level at runtime with `logging.getLogger("mypkg").setLevel(logging.DEBUG)`. No code change required.

### 9.3 Assertions

Assertions are for catching programmer errors, not user errors. They are removed with `python -O`, so they must never carry side effects or guard against runtime data.

```python
# Correct use — invariant the function depends on
def process(df: pd.DataFrame) -> pd.DataFrame:
    assert "close" in df.columns, "caller must ensure 'close' is present"
    ...

# Wrong use — this is input validation, not an assertion
def process(symbol: str) -> dict:
    assert len(symbol) >= 3   # bad: removed by -O, no error message for user
```

### 9.4 print debugging — when appropriate

`print()` is acceptable in three cases:

1. One-off scripts that will be thrown away.
2. Inside a `pytest` failure for a value that the test framework prints poorly.
3. Inside a Jupyter notebook.

In every other context, replace `print` with `logger.debug` so the output is filterable, timestamped, and routed to a file.

### 9.5 IDE debugger

VS Code and PyCharm both ship visual debuggers that wrap `pdb`. Configure a launch profile:

```json
// .vscode/launch.json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "Run tests under debugger",
            "type": "debugpy",
            "request": "launch",
            "module": "pytest",
            "args": ["-x", "--pdb"],
            "console": "integratedTerminal"
        }
    ]
}
```

`-x` stops at the first failure; `--pdb` drops into the interactive debugger at the failing assertion. Combined with conditional breakpoints, this is the fastest way to diagnose a regression.

---

## Summary

| Layer | Detection instrument | Severity floor |
|---|---|---|
| Syntax | `py_compile`, `ast.parse`, `ruff` | CRITICAL |
| Runtime | exception type at crash site | HIGH |
| Logic | property tests, boundary tests, code review | HIGH |
| Trading-specific | audit of `.iloc[-1]`, `shift(-1)`, point-in-time universes | CRITICAL |
| Edge cases | test suite (see reference 02 section 5) | HIGH |
| Performance | `pytest-benchmark`, `cProfile` | MEDIUM |
| Security | secret scanner, parameterized-query audit | CRITICAL |
| Debugging tools | `pdb`, structured logging, assertions | (instrument, not a layer) |

Every code package shipped by Code Master Pro runs through all eight layers before the package is assembled. A package with one unresolved CRITICAL or HIGH issue is not shipped — it is sent back to the code generation stage with a fix list.

The discipline is not optional. Code that "works on the happy path" is code that has not yet been tested on the unhappy path. Every unhappy path that reaches production is a bug the user found for you.
