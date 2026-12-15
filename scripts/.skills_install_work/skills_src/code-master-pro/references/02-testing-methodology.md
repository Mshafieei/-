# 02 — Testing Methodology: Comprehensive Tests with pytest

This reference defines the testing standards every Code Master Pro module must meet. A module ships only when its test file runs green and coverage meets the targets below. The philosophy: tests are not a tax — they are the executable specification of the code's behavior.

## Table of Contents

1. The Test Pyramid
2. pytest Project Layout
3. Unit Test Patterns
4. Integration Test Patterns
5. Edge Case Testing
6. Coverage Targets
7. TDD Workflow (Red / Green / Refactor)
8. Performance Testing

---

## 1. The Test Pyramid

The test pyramid is not a style preference — it is a budget constraint. Slow tests at the top of the pyramid are expensive to run, so they must be rare. Fast tests at the base are cheap, so they must be plentiful.

```
            ┌─────────────┐
            │   e2e (3)   │   slow, brittle, run on release
       ┌────┴─────────────┴────┐
       │  integration (30)     │   medium speed, run on PR
┌──────┴────────────────────────┴──────┐
│         unit tests (300+)            │   fast, deterministic, run on save
└──────────────────────────────────────┘
```

| Layer | Count | Speed | When to run |
|---|---|---|---|
| Unit | many hundreds | < 100 ms each | every save, pre-commit |
| Integration | tens | < 2 s each | on PR open, on merge to main |
| e2e | handful | seconds to minutes | on release candidate |

A project with 50 unit tests and 30 integration tests is upside-down. Integration tests are harder to write, slower to run, and break for environment reasons unrelated to the code. Push tests down the pyramid whenever you can.

### Before (a single slow test for everything)

```python
def test_pipeline():
    df = fetch_live_data("BTCUSDT")         # hits network, 800 ms
    result = compute_indicators(df)         # heavy computation, 1.2 s
    assert result is not None
    write_to_database(result)               # touches real DB
    assert database_row_count() == 1
```

This test takes ~3 seconds, requires a live exchange, a live database, and a working network. If any of those break, the test fails for reasons unrelated to `compute_indicators`. The function `compute_indicators` is never tested in isolation.

### After (separated layers)

```python
# test_compute_indicators.py — unit, fast, deterministic
class TestComputeIndicators:
    @pytest.mark.parametrize("window", [5, 10, 20, 50])
    def test_sma_column_present(self, sample_df, window):
        result = compute_indicators(sample_df, window=window)
        assert "sma" in result.columns
        assert len(result) == len(sample_df)

    def test_sma_first_window_rows_are_nan(self, sample_df):
        result = compute_indicators(sample_df, window=10)
        assert result["sma"].iloc[:9].isna().all()

# test_pipeline.py — integration, mock the network and DB
def test_pipeline_end_to_end(monkeypatch, tmp_path):
    monkeypatch.setattr(fetcher, "fetch_live_data", lambda s: SAMPLE_DF)
    monkeypatch.setattr(writer, "write_to_database", fake_writer)
    run_pipeline("BTCUSDT")
    assert fake_writer.calls == 1
```

Unit tests verify the math. Integration tests verify the wiring. Each layer fails for the right reason.

---

## 2. pytest Project Layout

pytest discovers tests by name. The naming convention is mandatory, not optional.

- Test files: `test_*.py` (e.g., `test_fetcher.py`).
- Test classes: `Test*` (e.g., `TestFetchOhlcv`). No `__init__` method allowed.
- Test functions: `test_*` (e.g., `test_normal_fetch`).
- Fixtures: `conftest.py` at the package root. Shared across all test modules in that tree.

```
project/
├── src/
│   └── mypkg/
│       ├── __init__.py
│       ├── fetcher.py
│       └── transformer.py
├── tests/
│   ├── conftest.py              # shared fixtures
│   ├── unit/
│   │   ├── test_fetcher.py
│   │   └── test_transformer.py
│   ├── integration/
│   │   └── test_pipeline.py
│   └── e2e/
│       └── test_full_run.py
└── pyproject.toml
```

### conftest.py — shared fixtures

```python
# tests/conftest.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

import pandas as pd
import pytest

@pytest.fixture
def sample_df() -> pd.DataFrame:
    """Reproducible 100-row OHLCV frame for unit tests."""
    rows = [
        {"timestamp": 1_700_000_000 + i * 3600,
         "open": 100 + i, "high": 102 + i,
         "low": 99 + i, "close": 101 + i, "volume": 1_000.0 + i}
        for i in range(100)
    ]
    return pd.DataFrame(rows)

@pytest.fixture
def tmp_config(tmp_path: Path) -> Path:
    """Write a minimal config file and return its path."""
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({
        "base_url": "https://api.test.example",
        "timeout_seconds": 1.0,
        "max_retries": 0,
    }), encoding="utf-8")
    return cfg

@pytest.fixture
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Clear env vars that could leak test credentials into production."""
    for key in ("EXCHANGE_API_KEY", "EXCHANGE_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    yield
```

### pyproject.toml — pytest config

```toml
[tool.pytest.ini_options]
minversion = "7.0"
testpaths = ["tests"]
addopts = "-ra --strict-markers --strict-config"
markers = [
    "slow: marks tests as slow (deselect with '-m \"not slow\"')",
    "integration: marks tests that require external resources",
]
```

`--strict-markers` is mandatory. Without it, a typo in `@pytest.mark.itnegration` silently skips the test.

---

## 3. Unit Test Patterns

Unit tests verify one function in isolation. Three patterns cover almost every case.

### 3.1 Arrange-Act-Assert (AAA)

Every test has three blocks separated by blank lines: arrange the inputs, act on the system under test, assert the result. Mixing them is the #1 cause of unreadable tests.

```python
# Before — fused, hard to read
def test_sma():
    assert compute_sma(pd.Series([1, 2, 3, 4, 5]), 3).iloc[2] == 2.0
```

```python
# After — AAA pattern
def test_sma_returns_mean_of_last_three_values():
    # Arrange
    values = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    window = 3

    # Act
    result = compute_sma(values, window)

    # Assert
    assert result.iloc[2] == pytest.approx(2.0)
    assert result.iloc[4] == pytest.approx(4.0)
```

### 3.2 Parameterized tests

When the same logic should hold across many inputs, parameterize rather than copy-paste. One parameterized test replaces a dozen near-duplicates and reports each input separately on failure.

```python
@pytest.mark.parametrize("values, window, expected_last", [
    ([1.0, 2.0, 3.0],           2, 2.5),
    ([1.0, 2.0, 3.0, 4.0],      2, 3.5),
    ([10.0, 20.0, 30.0, 40.0],  3, 30.0),
    ([5.0],                     1, 5.0),
    ([-1.0, -2.0, -3.0],        3, -2.0),
], ids=["len3-w2", "len4-w2", "neg", "single", "negative"])
def test_sma_last_value_matches_expected(values, window, expected_last):
    result = compute_sma(pd.Series(values), window)
    assert result.iloc[-1] == pytest.approx(expected_last)
```

The `ids=` argument makes failure reports readable: `test_sma_last_value_matches_expected[neg]` instead of `test_sma_last_value_matches_expected[3]`.

### 3.3 Property-based testing with Hypothesis

When you can describe a property of the function but cannot enumerate every input, let Hypothesis generate inputs.

```python
from hypothesis import given, strategies as st, settings

@given(
    values=st.lists(st.floats(min_value=-1e6, max_value=1e6,
                              allow_nan=False, allow_infinity=False),
                    min_size=1, max_size=200),
    window=st.integers(min_value=1, max_value=200),
)
def test_sma_window_always_less_than_input_length(values, window):
    """SMA output is always the same length as the input."""
    window = min(window, len(values))
    result = compute_sma(pd.Series(values), window)
    assert len(result) == len(values)
```

Hypothesis will shrink failures to the minimal reproducer and report it as a failing example you can paste into a parameterized test.

### 3.4 Mock objects

Use `unittest.mock` to isolate the function under test from its collaborators. The two rules:

1. **Mock at the boundary**, not at the function under test. Patch `requests.get`, not `requests.Session.send`.
2. **Assert the call was made**, not just the return value. Otherwise mocks silently accept incorrect inputs.

```python
from unittest.mock import MagicMock, patch

def test_fetch_ohlcv_calls_correct_url():
    # Arrange
    fake_response = MagicMock()
    fake_response.status_code = 200
    fake_response.json.return_value = [{"ts": 1, "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 10}]
    fake_response.raise_for_status = MagicMock()

    # Act + assert call shape
    with patch("fetcher.requests.get", return_value=fake_response) as mock_get:
        df = fetch_ohlcv("BTCUSDT", base_url="https://api.test")

    # Assert
    mock_get.assert_called_once_with(
        "https://api.test/ohlcv",
        params={"sym": "BTCUSDT", "interval": "1h", "limit": 500},
        timeout=5.0,
    )
    assert len(df) == 1
    assert df["close"].iloc[0] == 1.5
```

---

## 4. Integration Test Patterns

Integration tests verify that modules compose correctly. They still must be deterministic — meaning external systems are either mocked or running in a local container.

### 4.1 Mocking external APIs with `requests_mock`

For HTTP integrations, `requests_mock` is more readable than `unittest.mock.patch` for complex responses.

```python
import pytest
import requests_mock as rm

def test_fetch_ohlcv_handles_429_then_success():
    with requests_mock.Mocker() as m:
        m.get("https://api.exchange.com/ohlcv",
              [{"status_code": 429, "json": {"error": "rate limit"}},
               {"status_code": 200, "json": [{"ts": 1, "price": 100.0}]}])
        df = fetch_ohlcv("BTCUSDT", max_retries=2)
    assert len(df) == 1
    assert df["price"].iloc[0] == 100.0
```

### 4.2 Database testing

Use a real database in a Docker container, not a mock. SQLite is acceptable for unit tests of query logic; Postgres in a container is required for SQL that uses Postgres-specific features.

```python
import pytest
from sqlalchemy import create_engine
from mypkg.models import Base

@pytest.fixture(scope="session")
def pg_url() -> str:
    return os.environ.get("TEST_PG_URL", "postgresql+psycopg://test:test@localhost:5433/test")

@pytest.fixture
def db_session(pg_url: str):
    engine = create_engine(pg_url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
        session.rollback()
    Base.metadata.drop_all(engine)
```

Each test gets a fresh schema, runs in a transaction, and rolls back on teardown — no test pollution.

### 4.3 File system testing

Use `tmp_path` — never write to a real working directory. Tests must be repeatable on a clean checkout.

```python
def test_write_csv_creates_parent_dirs(tmp_path):
    target = tmp_path / "deeply" / "nested" / "out.csv"
    write_csv(SAMPLE_DF, target)
    assert target.exists()
    assert target.read_text().splitlines()[0] == "timestamp,open,high,low,close,volume"
```

---

## 5. Edge Case Testing

Edge cases are where production code breaks. Every public function gets an edge-case test for every category below. Skipping any category is a defect.

| Category | Inputs to test |
|---|---|
| Empty | `[]`, `""`, `{}`, empty DataFrame |
| None | `None` as a parameter |
| NaN | `float("nan")` in a numeric series |
| Zero | `0`, `0.0`, `0j` |
| Negative | `-1`, `-1e9` |
| Infinity | `float("inf")`, `float("-inf")` |
| Boundary | exactly at the limit (window == len) |
| Type mismatch | `int` where `float` expected |
| Very large | `1e308`, near float max |

### Before (only happy path)

```python
def test_compute_returns():
    assert compute_returns(pd.Series([100, 110, 121])).tolist() == [None, 0.1, 0.1]
```

### After (edge cases included)

```python
import math

class TestComputeReturns:
    def test_happy_path(self):
        s = pd.Series([100.0, 110.0, 121.0])
        result = compute_returns(s)
        assert result.iloc[1] == pytest.approx(0.1)
        assert result.iloc[2] == pytest.approx(0.1)

    def test_empty_series_returns_empty(self):
        assert compute_returns(pd.Series([], dtype=float)).empty

    def test_single_value_returns_nan_only(self):
        result = compute_returns(pd.Series([42.0]))
        assert len(result) == 1
        assert math.isnan(result.iloc[0])

    def test_zero_price_does_not_raise(self):
        result = compute_returns(pd.Series([0.0, 0.0]))
        assert math.isnan(result.iloc[1]) or result.iloc[1] == 0.0

    def test_nan_propagates_through_return(self):
        result = compute_returns(pd.Series([100.0, float("nan"), 121.0]))
        assert math.isnan(result.iloc[1])
        assert math.isnan(result.iloc[2])

    def test_negative_price_handled(self):
        result = compute_returns(pd.Series([-100.0, -110.0]))
        assert result.iloc[1] == pytest.approx(0.1)

    def test_inf_price_returns_inf(self):
        result = compute_returns(pd.Series([1.0, float("inf")]))
        assert math.isinf(result.iloc[1])

    def test_very_large_price_does_not_overflow(self):
        result = compute_returns(pd.Series([1e300, 1.1e300]))
        assert not math.isnan(result.iloc[1])

    def test_type_mismatch_raises(self):
        with pytest.raises(TypeError):
            compute_returns([100, 110])    # list, not Series
```

The single "before" test would have shipped code that crashes on empty data. The nine "after" tests document the contract: NaN propagates, inf is preserved, type mismatches raise.

---

## 6. Coverage Targets

Coverage is a floor, not a ceiling. Hitting the target does not mean the code is correct; missing it means the test suite has known gaps.

### What to test

- **Public API surface** — every public function and method, every parameter combination.
- **Error paths** — every `raise` statement must be exercised by at least one test.
- **Edge cases** — every category in the table above.
- **Branch logic** — both sides of every `if` and every `except`.

### What NOT to test

- **Private methods** (`_foo`) — they are tested through the public API.
- **Trivial code** — `__init__` that only assigns attributes, `@property` getters.
- **Third-party libraries** — you are not testing `pandas.rolling`.

### Coverage measurement

```bash
pytest --cov=mypkg --cov-report=term-missing --cov-report=html
```

```toml
# pyproject.toml — coverage configuration
[tool.coverage.run]
source = ["mypkg"]
branch = true
omit = ["*/tests/*", "*/__init__.py"]

[tool.coverage.report]
fail_under = 85
show_missing = true
skip_covered = false
exclude_lines = [
    "pragma: no cover",
    "raise NotImplementedError",
    "if __name__ == .__main__.:",
    "if TYPE_CHECKING:",
]
```

### Target thresholds

| Layer | Target |
|---|---|
| Line coverage | ≥ 85% |
| Branch coverage | ≥ 80% |
| Public API coverage | 100% |
| Error-path coverage | 100% of explicit `raise` statements |

`fail_under = 85` makes CI fail when coverage drops. Branch coverage is the harder metric — it forces every `if/else` to be exercised both ways.

---

## 7. TDD Workflow (Red / Green / Refactor)

TDD is not a religion; it is a discipline that produces tests worth keeping. The cycle:

1. **Red** — write a failing test that describes the desired behavior.
2. **Green** — write the minimum code to make the test pass.
3. **Refactor** — clean up the code without changing behavior; the test must stay green.

### Worked example

The user wants: "compute the exponential moving average of a price series."

**Red** — write the test first:

```python
# test_ema.py
def test_ema_decays_exponentially():
    values = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    result = compute_ema(values, span=3)
    # EMA should rise toward 5 but lag behind the price
    assert result.iloc[0] == pytest.approx(1.0)
    assert result.iloc[-1] < 5.0
    assert result.iloc[-1] > 4.0
```

Run it — fails with `NameError: name 'compute_ema' is not defined`. That is the red state.

**Green** — implement the minimum:

```python
# ema.py
def compute_ema(values: pd.Series, span: int) -> pd.Series:
    return values.ewm(span=span, adjust=False).mean()
```

Run it — passes. That is the green state.

**Refactor** — add type hints, docstring, validation:

```python
def compute_ema(values: pd.Series, span: int) -> pd.Series:
    """Exponential moving average with the configured decay span."""
    if span < 1:
        raise ValueError(f"span must be >= 1, got {span}")
    return values.ewm(span=span, adjust=False).mean()
```

Add tests for the new error path:

```python
def test_ema_span_zero_raises():
    with pytest.raises(ValueError, match="span must be >= 1"):
        compute_ema(pd.Series([1.0, 2.0]), span=0)
```

Run the full suite — still green. Cycle complete.

### When TDD breaks down

- **Exploratory code** — write the prototype, throw it away, TDD the second version.
- **UI layout** — visual behavior is hard to capture in a unit test.
- **Performance experiments** — the goal is to find what is fast, not to verify a fixed contract.

In those cases, write the test after the implementation. The test is still mandatory; only the order changes.

---

## 8. Performance Testing

Performance bugs do not show up in unit tests because unit tests run on tiny inputs. Two tools catch them:

### 8.1 pytest-benchmark

```python
def test_sma_benchmark(benchmark):
    df = pd.DataFrame({"close": np.random.randn(10_000)})
    benchmark(compute_sma, df["close"], window=20)
```

`pytest --benchmark-only` runs only the benchmark tests and reports statistics:

```
--------------------------------------------------------------------------------
Name (time in ms)          Min      Max     Mean    StdDev   Median
--------------------------------------------------------------------------------
test_sma_benchmark        1.42     1.58     1.47     0.05     1.46
--------------------------------------------------------------------------------
```

CI fails if a benchmark regresses by more than a configured threshold:

```bash
pytest --benchmark-compare --benchmark-compare-fail=mean:10%
```

### 8.2 cProfile

For deeper investigation, profile a representative run:

```python
import cProfile, pstats
from io import StringIO

def profile_pipeline():
    profiler = cProfile.Profile()
    profiler.enable()
    run_pipeline("BTCUSDT", config)
    profiler.disable()
    stream = StringIO()
    pstats.Stats(profiler, stream=stream).sort_stats("cumulative").print_stats(20)
    print(stream.getvalue())
```

Typical findings and their fixes:

| Hotspot | Cause | Fix |
|---|---|---|
| `pandas.DataFrame.iterrows` | per-row Python loop | vectorize with `.apply` or numpy |
| 200 calls to `requests.get` | N+1 fetch pattern | batch into one paginated call |
| `pd.concat` inside a loop | quadratic list growth | collect frames, concat once at end |
| `json.dumps` of large dict | re-serialization per call | cache the serialized form |

### Performance budget

Every public function should declare a budget:

```python
# test_perf.py
def test_sma_handles_100k_rows_under_50ms(benchmark):
    """SMA over 100k rows must complete in under 50 ms."""
    df = pd.DataFrame({"close": np.random.randn(100_000)})
    result = benchmark(compute_sma, df["close"], window=20)
    assert benchmark.stats.stats.mean < 0.050
```

If the budget is exceeded, CI fails. Budgets catch slow drift long before users notice.

---

## Summary

| Section | Hard rule |
|---|---|
| Pyramid | Many unit, fewer integration, rare e2e. |
| Layout | `test_*.py`, `Test*`, `test_*`, `conftest.py`. `--strict-markers` always on. |
| Unit patterns | AAA blocks, parameterize repetition, Hypothesis for inputs, mock at the boundary. |
| Integration | `requests_mock` for HTTP, real DB in container, `tmp_path` for files. |
| Edge cases | Every public function gets empty / None / NaN / zero / negative / inf / boundary tests. |
| Coverage | ≥ 85% line, ≥ 80% branch, 100% public API and error paths. |
| TDD | Red → Green → Refactor. Write the failing test first when feasible. |
| Performance | `pytest-benchmark` for budgets, `cProfile` for hotspot hunting. |

A test file that satisfies every row of this table is the executable contract of the module. The module ships when the contract runs green.
