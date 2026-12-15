# 01 — Debug Methodology: Trading Code Bug Taxonomy and Repair

This reference defines the debug engine's complete bug taxonomy for trading code. Stage 1 of the evolver pipeline runs every detection listed here and applies the corresponding fix pattern. Each bug class is documented with: detection method, fix pattern, and severity classification. The taxonomy is split into six layers — syntax, runtime, logic (trading-specific), edge cases, performance, and security — because each layer requires a different detection instrument.

## Table of Contents

1. Severity Classification
2. Layer 1: Syntax Errors
3. Layer 2: Runtime Errors
4. Layer 3: Trading-Specific Logic Errors
5. Layer 4: Edge Cases
6. Layer 5: Performance Issues
7. Layer 6: Security Issues
8. Debug Engine Execution Order

---

## 1. Severity Classification

Every bug is assigned one of four severity levels before the fix is applied. Severity drives whether the engine blocks the upgrade stage or proceeds with a warning.

| Severity | Definition | Action |
|---|---|---|
| `CRITICAL` | Bug produces incorrect trading decisions or leaks capital (look-ahead bias, division by zero in PnL, hard-coded API keys) | Block all further stages until fixed |
| `HIGH` | Bug causes intermittent failures on real data (NaN propagation, off-by-one in windows, missing imports) | Fix before upgrade stage |
| `MEDIUM` | Bug degrades performance or maintainability (for-loops on DataFrames, redundant computation) | Fix during upgrade stage |
| `LOW` | Bug is stylistic or convention-violating (missing type hints, dead code, vague naming) | Fix opportunistically |

The engine reports severity counts in the final evolution report under `DEBUG SUMMARY`.

---

## 2. Layer 1: Syntax Errors

Syntax errors prevent the file from importing. They must be caught before any other analysis runs because a syntactically invalid file cannot be AST-parsed.

### 2.1 Detection: `py_compile` byte-compile check

```python
import py_compile
from pathlib import Path

def detect_syntax_errors(file_path: Path) -> list[dict]:
    """Return a list of syntax errors found in the file."""
    errors = []
    try:
        py_compile.compile(str(file_path), doraise=True)
    except py_compile.PyCompileError as exc:
        # exc.error message contains line number and offset
        errors.append({
            "type": "syntax_error",
            "line": _extract_line_number(exc),
            "message": str(exc),
            "severity": "CRITICAL",
        })
    return errors
```

### 2.2 Detection: AST parse for structural validity

```python
import ast

def detect_ast_errors(source: str) -> list[dict]:
    """Parse source code into AST and report failures."""
    try:
        ast.parse(source)
        return []
    except SyntaxError as exc:
        return [{
            "type": "syntax_error",
            "line": exc.lineno,
            "offset": exc.offset,
            "message": exc.msg,
            "severity": "CRITICAL",
        }]
```

### 2.3 Detection: Lint with `pyflakes` for unused imports and undefined names

```python
from pyflakes.api import check
from pyflakes.reporter import Reporter

def detect_undefined_names(file_path: Path) -> list[dict]:
    """Find undefined names and unused imports."""
    bugs = []
    with open(file_path) as f, open(os.devnull, "w") as devnull:
        reporter = Reporter(devnull, devnull)
        # Collect messages via a custom handler
        check_path = str(file_path)
        # pyflakes returns warnings; convert each to a bug dict
        ...
    return bugs
```

### 2.4 Fix pattern: missing colon, unbalanced parentheses

```python
# BEFORE (CRITICAL — syntax error)
def compute_rsi(close, period=14)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    return 100 - (100 / (1 + gain / loss))

# AFTER
def compute_rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    return 100 - (100 / (1 + gain / loss))
```

---

## 3. Layer 2: Runtime Errors

Runtime errors do not stop parsing but raise exceptions when the code executes against real data. The debug engine scans the source statically for these patterns because executing the code is not always safe.

### 3.1 Type errors — operating on incompatible types

```python
# Detection: AST walk for operations on Series without .values or .to_numpy()
def detect_type_confusion(source: str) -> list[dict]:
    tree = ast.parse(source)
    bugs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            # Look for: df['close'] == 'high'  (string vs Series)
            ...
    return bugs
```

```python
# BEFORE (HIGH — runtime TypeError when close is a Series)
def is_bullish(close, threshold):
    if close == "bull":  # TypeError
        return True

# AFTER
def is_bullish(close: pd.Series, threshold: float) -> pd.Series:
    return close > threshold
```

### 3.2 Division by zero — silent NaN or inf propagation

Detection scans for binary division `/` where the denominator is a Series known to contain zeros (volume, turnover, beta).

```python
# Detection: AST walk for BinOp(op=Div) with volume or beta denominator
def detect_unsafe_division(source: str) -> list[dict]:
    tree = ast.parse(source)
    bugs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            denom = ast.unparse(node.right)
            if denom in {"volume", "vol", "beta", "denominator"}:
                bugs.append({
                    "type": "division_by_zero",
                    "line": node.lineno,
                    "denominator": denom,
                    "severity": "HIGH",
                })
    return bugs
```

```python
# BEFORE (HIGH — division by zero on zero-volume bars)
vwap = (close * volume).cumsum() / volume.cumsum()

# AFTER — guard with epsilon or np.where
cum_vol = volume.cumsum().replace(0, np.nan)
vwap = (close * volume).cumsum() / cum_vol
vwap = vwap.fillna(method="ffill")
```

### 3.3 NaN propagation — silent killers in trading code

NaN propagates through arithmetic and aggregates silently. The engine flags any indicator that does not explicit handle NaN in inputs.

```python
# Detection: source scan for rolling/ewm without .fillna or .dropna
def detect_unhandled_nan(source: str) -> list[dict]:
    bugs = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = getattr(node.func, "attr", "")
            if func in {"rolling", "ewm", "expanding"}:
                # Check whether the result is filled
                parent_chain = _get_parent_chain(node)
                if "fillna" not in parent_chain and "dropna" not in parent_chain:
                    bugs.append({
                        "type": "unhandled_nan",
                        "line": node.lineno,
                        "severity": "MEDIUM",
                    })
    return bugs
```

```python
# BEFORE (MEDIUM — NaN propagates into the signal column)
rsi = compute_rsi(close, 14)
signal = (rsi > 70).astype(int)  # NaN > 70 is False, silently suppresses signal

# AFTER — explicit NaN handling
rsi = compute_rsi(close, 14)
signal = (rsi > 70).fillna(False).astype(int)
```

### 3.4 Missing imports — `NameError` at runtime

```python
# Detection: walk AST for Name nodes that are not defined or imported
def detect_missing_imports(source: str) -> list[dict]:
    tree = ast.parse(source)
    defined = set()
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                defined.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                defined.add(alias.asname or alias.name)
        elif isinstance(node, ast.Name):
            used.add(node.id)
    missing = used - defined - dir(__builtins__)
    return [{"type": "missing_import", "name": n, "severity": "HIGH"} for n in missing]
```

```python
# BEFORE (HIGH — NameError when np is not imported)
sma = close.rolling(period).mean()
upper = sma + 2 * np.std(close)  # NameError

# AFTER
import numpy as np
sma = close.rolling(period).mean()
upper = sma + 2 * close.rolling(period).std()
```

### 3.5 `KeyError` on DataFrame column access

```python
# BEFORE (HIGH — KeyError if 'Adj Close' not present)
adj = df['Adj Close']

# AFTER
adj = df.get('Adj Close', df['close'])
```

### 3.6 `IndexError` on positional access

```python
# BEFORE (HIGH — IndexError on single-bar DataFrame)
current_close = close[0]

# AFTER
current_close = close.iloc[-1] if len(close) > 0 else np.nan
```

---

## 4. Layer 3: Trading-Specific Logic Errors

These errors are unique to quantitative trading code. They do not raise exceptions — they produce backtests that look profitable but lose money in live trading. The engine treats all of these as `CRITICAL`.

### 4.1 Look-ahead bias — using current-bar close for current-bar decisions

The single most common bug in trading code. Anywhere a signal uses `close[0]`, `close.iloc[-1]`, or `close.iloc[i]` while deciding what to do at bar `i`, the backtest has look-ahead bias.

```python
# Detection: AST walk for close.iloc[i] / close[0] / close.iloc[-1] inside signal logic
def detect_lookahead_bias(source: str) -> list[dict]:
    tree = ast.parse(source)
    bugs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript):
            target = ast.unparse(node.value)
            if target in {"close", "open", "high", "low", "volume"}:
                idx = ast.unparse(node.slice)
                if idx in {"0", "-1", "i", "current"}:
                    bugs.append({
                        "type": "lookahead_bias",
                        "line": node.lineno,
                        "target": target,
                        "index": idx,
                        "severity": "CRITICAL",
                    })
    return bugs
```

```python
# BEFORE (CRITICAL — uses current bar's close to decide current-bar signal)
def generate_signals(close):
    signals = []
    for i in range(len(close)):
        if close[i] > close[i - 1]:
            signals.append(1)  # Buys at close[i] — but we can't see close[i] yet
    return signals

# AFTER — shift by one bar so signals are actionable next bar
def generate_signals(close: pd.Series) -> pd.Series:
    signal = (close > close.shift(1)).astype(int)
    return signal.shift(1).fillna(0)  # Execute on next bar's open
```

### 4.2 Negative shift misuse

```python
# BEFORE (CRITICAL — close.shift(-1) looks into the future)
future_close = close.shift(-1)
target = (future_close > close).astype(int)
# A model trained on this target will have look-ahead bias baked in

# AFTER
future_close = close.shift(-1)
target = (future_close > close).astype(int)
# Document clearly: target is for training only; never use as input feature
```

### 4.3 Off-by-one in rolling windows

Rolling windows must be sized in bars, not points. A 14-period RSI needs `window=14`, but a common mistake is `window=13` because of inclusive indexing.

```python
# BEFORE (HIGH — RSI period of 13 instead of 14)
def compute_rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period - 1).mean()  # Off by one
    return 100 - 100 / (1 + gain / loss)

# AFTER
def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff(periods=1)
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    return rsi.fillna(50)
```

### 4.4 Incorrect formula implementation

The engine keeps a registry of canonical formulas (RSI Wilder, MACD standard, Bollinger Bands) and compares each implementation against the canonical form.

```python
# BEFORE (CRITICAL — uses SMA instead of Wilder's EMA for RSI)
def compute_rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()  # SMA, not Wilder
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    return 100 - 100 / (1 + gain / loss)

# AFTER — Wilder's smoothing
def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)
```

### 4.5 Survivorship bias in instrument selection

```python
# BEFORE (CRITICAL — backtests only on currently listed symbols)
tickers = ["AAPL", "MSFT", "GOOGL"]  # All currently alive
results = [backtest(t) for t in tickers]

# AFTER — include delisted symbols and use point-in-time universe
universe = get_point_in_time_universe(date_range)
results = [backtest(t) for t in universe]
```

---

## 5. Layer 4: Edge Cases

Edge cases are inputs that occur in production but rarely in synthetic test data. The engine constructs a battery of edge-case inputs and runs the code against each.

### 5.1 Empty DataFrame

```python
# Detection: run function with empty DataFrame
def test_empty_input(compute_fn):
    empty = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    try:
        result = compute_fn(empty)
        if result.isna().all().all():
            return {"type": "empty_input_returns_all_nan", "severity": "MEDIUM"}
    except Exception as exc:
        return {"type": "empty_input_crashes", "exception": str(exc), "severity": "HIGH"}
    return None
```

```python
# BEFORE (HIGH — KeyError on empty DataFrame)
def compute_vwap(df):
    return (df['close'] * df['volume']).sum() / df['volume'].sum()  # Crashes on empty

# AFTER
def compute_vwap(df: pd.DataFrame) -> float:
    if df.empty or df['volume'].sum() == 0:
        return np.nan
    return (df['close'] * df['volume']).sum() / df['volume'].sum()
```

### 5.2 Single bar input

```python
# BEFORE (HIGH — rolling(14) on 1-bar input returns all NaN)
def compute_sma(close, period=14):
    return close.rolling(period).mean()  # Returns all NaN

# AFTER — fall back to last value when insufficient history
def compute_sma(close: pd.Series, period: int = 14) -> pd.Series:
    sma = close.rolling(period, min_periods=1).mean()
    return sma
```

### 5.3 All-NaN columns

```python
# BEFORE (MEDIUM — NaN propagates through indicators)
def normalize(close):
    return (close - close.min()) / (close.max() - close.min())  # All NaN if close is NaN

# AFTER
def normalize(close: pd.Series) -> pd.Series:
    if close.isna().all():
        return pd.Series(0.5, index=close.index)
    return (close - close.min()) / (close.max() - close.min())
```

### 5.4 Extreme values (`inf`, `-inf`)

```python
# Detection: scan results for np.inf
def detect_inf_in_results(result: pd.DataFrame) -> list[dict]:
    bugs = []
    for col in result.columns:
        if np.isinf(result[col]).any():
            bugs.append({
                "type": "inf_in_result",
                "column": col,
                "severity": "HIGH",
            })
    return bugs
```

```python
# BEFORE (HIGH — log of zero produces -inf)
log_volume = np.log(volume)  # volume == 0 produces -inf

# AFTER
log_volume = np.log(volume.replace(0, np.nan)).fillna(-10)
```

### 5.5 Zero volume

```python
# BEFORE (HIGH — division by zero in VWAP)
vwap = (close * volume).cumsum() / volume.cumsum()  # NaN on zero-volume bars

# AFTER
cum_vol = volume.cumsum().replace(0, np.nan)
vwap = (close * volume).cumsum() / cum_vol
vwap = vwap.fillna(method="ffill").fillna(close)
```

### 5.6 Duplicate timestamps

```python
# BEFORE (MEDIUM — duplicate timestamps break rolling)
def resample_to_1m(df):
    return df.resample("1min").last()  # Does not deduplicate

# AFTER
def resample_to_1m(df: pd.DataFrame) -> pd.DataFrame:
    df = df[~df.index.duplicated(keep="last")]
    return df.resample("1min").last().ffill()
```

---

## 6. Layer 5: Performance Issues

Performance bugs do not produce wrong results — they make the code slow. Trading code that takes 60 seconds to backtest a year of 1-minute bars will never be used. The engine flags the following patterns as `MEDIUM` severity.

### 6.1 Unnecessary `for`-loops (should be vectorized)

```python
# Detection: count for-loops over DataFrame rows
def detect_row_loops(source: str) -> list[dict]:
    tree = ast.parse(source)
    bugs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.For):
            target = ast.unparse(node.target)
            iter_ = ast.unparse(node.iter)
            if ".iterrows()" in iter_ or ".index" in iter_:
                bugs.append({
                    "type": "row_loop",
                    "line": node.lineno,
                    "severity": "MEDIUM",
                })
    return bugs
```

```python
# BEFORE (MEDIUM — 1000x slower than vectorized)
signals = []
for i in range(len(df)):
    if df['close'].iloc[i] > df['close'].iloc[i - 1]:
        signals.append(1)
    else:
        signals.append(0)

# AFTER — vectorized
signals = (df['close'] > df['close'].shift(1)).astype(int)
```

### 6.2 Redundant computation

```python
# BEFORE (MEDIUM — recomputes SMA inside the loop)
for i in range(len(df)):
    sma = df['close'].rolling(14).mean()  # Recomputes full SMA each iteration

# AFTER — compute once
sma = df['close'].rolling(14).mean()
```

### 6.3 Memory leaks — growing caches, unbounded dicts

```python
# BEFORE (MEDIUM — cache grows unbounded)
_cache = {}
def expensive(x):
    if x not in _cache:
        _cache[x] = compute(x)
    return _cache[x]

# AFTER — bounded LRU cache
from functools import lru_cache

@lru_cache(maxsize=1024)
def expensive(x):
    return compute(x)
```

### 6.4 `.apply()` where vectorization is possible

```python
# BEFORE (MEDIUM — .apply() is slow on simple elementwise ops)
df['signal'] = df['rsi'].apply(lambda x: 1 if x > 70 else 0)

# AFTER — vectorized with np.where
df['signal'] = np.where(df['rsi'] > 70, 1, 0)
```

---

## 7. Layer 6: Security Issues

Security bugs in trading code can leak API keys, allow arbitrary file access, or accept untrusted input. All security bugs are `CRITICAL`.

### 7.1 Hard-coded API keys

```python
# Detection: regex scan for key-like strings
import re
API_KEY_PATTERNS = [
    r"api_key\s*=\s*['\"][A-Za-z0-9]{20,}['\"]",
    r"secret\s*=\s*['\"][A-Za-z0-9]{20,}['\"]",
    r"token\s*=\s*['\"][A-Za-z0-9]{20,}['\"]",
]

def detect_hardcoded_keys(source: str) -> list[dict]:
    bugs = []
    for pat in API_KEY_PATTERNS:
        for match in re.finditer(pat, source):
            bugs.append({
                "type": "hardcoded_api_key",
                "line": source[:match.start()].count("\n") + 1,
                "severity": "CRITICAL",
            })
    return bugs
```

```python
# BEFORE (CRITICAL — key in source code)
API_KEY = "sk-1234567890abcdef1234567890abcdef"

# AFTER — load from environment
import os
API_KEY = os.environ.get("EXCHANGE_API_KEY")
if not API_KEY:
    raise RuntimeError("EXCHANGE_API_KEY environment variable not set")
```

### 7.2 Unsafe file operations

```python
# BEFORE (CRITICAL — path traversal vulnerability)
def load_data(filename):
    return pd.read_csv(f"/data/{filename}")  # ../../etc/passwd

# AFTER
from pathlib import Path
DATA_DIR = Path("/data").resolve()

def load_data(filename: str) -> pd.DataFrame:
    target = (DATA_DIR / filename).resolve()
    if not str(target).startswith(str(DATA_DIR)):
        raise ValueError(f"Path traversal attempt: {filename}")
    return pd.read_csv(target)
```

### 7.3 Missing input validation

```python
# BEFORE (HIGH — accepts negative periods)
def compute_rsi(close, period):
    return close.rolling(period).mean()  # Negative period crashes

# AFTER
def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    if period <= 0:
        raise ValueError(f"period must be positive, got {period}")
    if not isinstance(close, pd.Series):
        raise TypeError(f"close must be pd.Series, got {type(close)}")
    ...
```

### 7.4 Use of `eval` or `exec`

```python
# BEFORE (CRITICAL — arbitrary code execution)
def apply_user_formula(df, formula):
    return df.eval(formula)  # User can inject arbitrary Python

# AFTER — whitelist columns and operations
ALLOWED_COLUMNS = {"open", "high", "low", "close", "volume"}
ALLOWED_OPS = {"+", "-", "*", "/", "(", ")", " "}

def apply_user_formula(df: pd.DataFrame, formula: str) -> pd.Series:
    tokens = formula.split()
    for tok in tokens:
        if tok not in ALLOWED_COLUMNS and tok not in ALLOWED_OPS:
            raise ValueError(f"Disallowed token: {tok}")
    return df.eval(formula)
```

---

## 8. Debug Engine Execution Order

The debug engine runs the six layers in a fixed order. Earlier layers gate later layers — a syntactically invalid file never reaches the runtime layer.

```
Layer 1 (Syntax)        ──►  If CRITICAL, stop and report
   ↓
Layer 2 (Runtime)       ──►  If HIGH or CRITICAL, fix before upgrade
   ↓
Layer 3 (Logic)         ──►  Trading-specific bugs, all CRITICAL
   ↓
Layer 4 (Edge cases)    ──►  Run synthetic input battery
   ↓
Layer 5 (Performance)   ──►  Defer most fixes to upgrade stage
   ↓
Layer 6 (Security)      ──►  All CRITICAL, fix before upgrade
```

### Output of Stage 1: Debug

The debug engine returns a structured list of bugs, each with `type`, `line`, `severity`, and `fix_pattern`. The orchestrator applies fixes in order: CRITICAL first, then HIGH, then MEDIUM, then LOW. After all CRITICAL and HIGH bugs are fixed, Stage 2 (Upgrade) begins. The remaining MEDIUM and LOW bugs are addressed opportunistically during upgrade.

### What the debug engine does NOT do

- It does not execute the file. Static analysis only.
- It does not modify the file in place. The original file is preserved; the engine writes a new file with `_evolved_v1.1.py` suffix.
- It does not run unit tests. That is the job of `backtest-forge`.
- It does not fix bugs it cannot classify. Unknown bug types are flagged for manual review.

### Integration with the memory system

After each debug run, the engine records which bug types were found and how many. If the same bug type appears in three consecutive runs, the memory system promotes it to `common_bugs` in the evolution log, and future runs prioritize its detection. See `04-memory-system.md` for the full memory schema.
