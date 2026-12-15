# 01 — Testing Methodology: The 4-Type Testing Pyramid

This file covers the 4 types of tests that every strategy must pass: Unit, Integration, Backtest, and Forward. Each type catches different bugs. Skipping any level produces a strategy that passes backtests but fails in live trading.

## Table of Contents

1. The Testing Pyramid
2. Level 1: Unit Tests
3. Level 2: Integration Tests
4. Level 3: Backtest
5. Level 4: Forward Test
6. When to Use Each Type
7. Common Testing Anti-Patterns

---

## 1. The Testing Pyramid

```
┌─────────────────────────────────────────────────────────┐
│ LEVEL 4: FORWARD TEST                                    │
│   Live data, no execution (shadow trading)              │
│   Few tests, slow, high confidence                      │
│   Catches: backtest-reality gap, regime drift           │
├─────────────────────────────────────────────────────────┤
│ LEVEL 3: BACKTEST                                        │
│   Historical data replay with fee modeling              │
│   One test, medium speed, medium confidence             │
│   Catches: poor edge, bad risk management               │
├─────────────────────────────────────────────────────────┤
│ LEVEL 2: INTEGRATION TEST                                 │
│   Full pipeline test with synthetic data                │
│   Several tests, fast, medium confidence                │
│   Catches: pipeline bugs, data leaks                    │
├─────────────────────────────────────────────────────────┤
│ LEVEL 1: UNIT TEST                                       │
│   Individual functions in isolation                     │
│   Many tests, very fast, low confidence                 │
│   Catches: logic bugs, math errors                      │
└─────────────────────────────────────────────────────────┘
```

The pyramid is inverted from confidence: unit tests are many and fast but low confidence; forward tests are few and slow but high confidence. A strategy must pass all 4 levels.

---

## 2. Level 1: Unit Tests

### What they test

Individual functions in isolation. Each function is tested with controlled inputs and expected outputs.

### What they catch

- Math errors (wrong formula, off-by-one)
- Edge case failures (empty data, NaN values, division by zero)
- Type errors (string where number expected)
- Logic bugs (signal generated when it shouldn't be)

### Example unit tests for a strategy

```python
import pytest
import pandas as pd
import numpy as np
from strategy import generate_signals, get_default_params


class TestSignalGeneration:
    """Unit tests for the generate_signals function."""
    
    def test_returns_dataframe(self):
        """generate_signals must return a DataFrame."""
        df = pd.DataFrame({
            'timestamp': range(100),
            'open': np.random.uniform(99, 101, 100),
            'high': np.random.uniform(101, 102, 100),
            'low': np.random.uniform(98, 99, 100),
            'close': np.random.uniform(99, 101, 100),
            'volume': np.random.uniform(100, 200, 100),
        })
        result = generate_signals(df, get_default_params())
        assert isinstance(result, pd.DataFrame)
    
    def test_has_signal_column(self):
        """Result must have a 'signal' column."""
        df = create_synthetic_data(100)
        result = generate_signals(df, get_default_params())
        assert 'signal' in result.columns
    
    def test_signal_values_valid(self):
        """Signal values must be in {-2, -1, 0, 1, 2}."""
        df = create_synthetic_data(100)
        result = generate_signals(df, get_default_params())
        valid_signals = {-2, -1, 0, 1, 2}
        assert set(result['signal'].unique()).issubset(valid_signals)
    
    def test_no_nan_signals(self):
        """Signal column must not contain NaN."""
        df = create_synthetic_data(100)
        result = generate_signals(df, get_default_params())
        assert not result['signal'].isna().any()
    
    def test_empty_data(self):
        """Function must handle empty DataFrame gracefully."""
        df = pd.DataFrame(columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        # Should not crash; may return empty or raise specific exception
        try:
            result = generate_signals(df, get_default_params())
            assert len(result) == 0
        except ValueError:
            pass  # acceptable to raise ValueError on empty
    
    def test_single_bar(self):
        """Function must handle single-bar DataFrame."""
        df = create_synthetic_data(1)
        result = generate_signals(df, get_default_params())
        assert len(result) == 1
    
    def test_insufficient_history(self):
        """Function must handle insufficient history (e.g., RSI needs 14 bars)."""
        df = create_synthetic_data(5)  # less than RSI period
        result = generate_signals(df, get_default_params())
        # Should return all-zero signals (no data to compute indicator)
        assert (result['signal'] == 0).all()
    
    def test_constant_price(self):
        """Function must handle constant price (zero volatility)."""
        df = pd.DataFrame({
            'timestamp': range(50),
            'open': 100.0,
            'high': 100.0,
            'low': 100.0,
            'close': 100.0,
            'volume': 100.0,
        })
        result = generate_signals(df, get_default_params())
        # Should not crash, may produce no signals
        assert isinstance(result, pd.DataFrame)


class TestPositionSizing:
    """Unit tests for position sizing logic."""
    
    def test_position_size_zero_risk(self):
        """Zero risk should produce zero position size."""
        size = compute_position_size(account_equity=10000, risk_pct=0, 
                                      entry=100, stop=99)
        assert size == 0
    
    def test_position_size_normal(self):
        """Normal case: 1% risk, $100 stop distance."""
        size = compute_position_size(account_equity=10000, risk_pct=1.0,
                                      entry=100, stop=99)
        # risk_amount = $100, stop_distance = $1, size = 100 units
        assert size == 100
    
    def test_position_size_negative_risk_raises(self):
        """Negative risk should raise ValueError."""
        with pytest.raises(ValueError):
            compute_position_size(account_equity=10000, risk_pct=-1.0,
                                   entry=100, stop=99)


def create_synthetic_data(n: int) -> pd.DataFrame:
    """Create synthetic OHLCV data for testing."""
    np.random.seed(42)
    prices = [100]
    for _ in range(n - 1):
        prices.append(prices[-1] + np.random.normal(0, 1))
    
    return pd.DataFrame({
        'timestamp': range(n),
        'open': prices,
        'high': [p + 0.5 for p in prices],
        'low': [p - 0.5 for p in prices],
        'close': prices,
        'volume': np.random.uniform(100, 200, n),
    })
```

### Running unit tests

```bash
pytest tests/test_unit.py -v --cov=strategy --cov-report=html
```

### Coverage target

- 90%+ line coverage for the strategy module
- 100% coverage for critical functions (position sizing, signal generation)

---

## 3. Level 2: Integration Tests

### What they test

The full pipeline: data loading → indicator computation → signal generation → order execution → PnL calculation.

### What they catch

- Data flow bugs (wrong column names, missing data)
- Look-ahead bias (using future data in current-bar decisions)
- Pipeline integration issues (function A outputs format function B doesn't expect)
- Performance issues (slow on realistic data sizes)

### Example integration test

```python
import pytest
import pandas as pd
import numpy as np
from strategy import generate_signals, get_default_params
from backtest_engine import BacktestEngine


class TestPipeline:
    """Integration tests for the full trading pipeline."""
    
    def test_full_pipeline_synthetic_trending(self):
        """Test full pipeline on synthetic trending data."""
        df = create_trending_data(500, trend=0.1)
        signals = generate_signals(df, get_default_params())
        
        engine = BacktestEngine(initial_capital=10000, risk_pct=1.0)
        result = engine.run(signals)
        
        assert result is not None
        assert 'trades' in result
        assert 'equity_curve' in result
        assert 'metrics' in result
        assert len(result['trades']) > 0  # should have trades in trending market
    
    def test_full_pipeline_synthetic_ranging(self):
        """Test full pipeline on synthetic ranging data."""
        df = create_ranging_data(500, range_size=5)
        signals = generate_signals(df, get_default_params())
        
        engine = BacktestEngine(initial_capital=10000, risk_pct=1.0)
        result = engine.run(signals)
        
        assert result is not None
    
    def test_no_look_ahead_bias(self):
        """Verify no look-ahead bias in signal generation."""
        df = create_synthetic_data(200)
        
        # Generate signals on full data
        full_signals = generate_signals(df, get_default_params())
        
        # Generate signals on truncated data (first 100 bars)
        truncated_signals = generate_signals(df.iloc[:100], get_default_params())
        
        # The first 100 signals should be identical (no future data used)
        pd.testing.assert_series_equal(
            full_signals['signal'].iloc[:100],
            truncated_signals['signal'].iloc[:100],
            check_names=False
        )
    
    def test_signal_at_bar_n_does_not_use_bar_n_plus_1(self):
        """Specific look-ahead test: signal at bar N must not depend on bar N+1."""
        df = create_synthetic_data(200)
        original_signals = generate_signals(df, get_default_params())
        
        # Modify bar 150 (future) and check that signals up to 149 are unchanged
        df_modified = df.copy()
        df_modified.loc[150, 'close'] *= 2  # dramatic change
        
        modified_signals = generate_signals(df_modified, get_default_params())
        
        # Signals up to bar 149 should be identical
        pd.testing.assert_series_equal(
            original_signals['signal'].iloc[:150],
            modified_signals['signal'].iloc[:150],
            check_names=False
        )
    
    def test_pipeline_performance(self):
        """Pipeline should complete in reasonable time on 1 year of hourly data."""
        import time
        df = create_synthetic_data(8760)  # 1 year of hourly bars
        
        start = time.time()
        signals = generate_signals(df, get_default_params())
        engine = BacktestEngine(initial_capital=10000, risk_pct=1.0)
        result = engine.run(signals)
        duration = time.time() - start
        
        assert duration < 10.0  # should complete in under 10 seconds
```

---

## 4. Level 3: Backtest

### What it tests

Historical performance with realistic fee modeling.

### What it catches

- Poor edge (strategy doesn't have positive expectancy net of fees)
- Bad risk management (position sizing produces unacceptable drawdowns)
- Regime dependency (strategy works in some regimes but fails in others)

### The backtest protocol

1. Load 1-3 years of historical OHLCV data
2. Run strategy's `generate_signals` function
3. Simulate execution with:
   - Taker fee: 0.05% per side
   - Maker fee: 0.02% per side (if limit orders used)
   - Slippage: 0.02% (linear model based on order size)
   - Funding rate: 0.01% per 8h (for positions held across funding)
4. Compute all metrics (see `references/03-advanced-metrics.md`)
5. Run all 5 validation methods

### Example backtest invocation

```python
from backtest_engine import BacktestEngine
from strategy import generate_signals, get_default_params

# Load historical data
df = pd.read_csv('btc_1h_2022_2024.csv')

# Generate signals
signals = generate_signals(df, get_default_params())

# Run backtest
engine = BacktestEngine(
    initial_capital=10000,
    risk_pct=1.0,
    taker_fee=0.0005,
    maker_fee=0.0002,
    slippage_model='linear',
    slippage_bps=2,
    funding_rate=0.0001,
    funding_interval_hours=8,
)

result = engine.run(signals)

# Print metrics
print(f"Total Return: {result['metrics']['total_return_pct']:.2f}%")
print(f"Sharpe Ratio: {result['metrics']['sharpe_ratio']:.2f}")
print(f"Max Drawdown: {result['metrics']['max_drawdown_pct']:.2f}%")
print(f"Win Rate: {result['metrics']['win_rate']*100:.1f}%")
print(f"Expectancy: {result['metrics']['expectancy_r']:.3f}R")
```

### Pass criteria

- **Total Return:** Positive net of fees
- **Sharpe Ratio:** > 1.0 (annualized)
- **Max Drawdown:** < 25%
- **Win Rate:** > 40% (for trend-following) or > 55% (for mean-reversion)
- **Expectancy:** > 0.1R per trade

If any criterion fails, the strategy needs redesign before proceeding to forward testing.

---

## 5. Level 4: Forward Test

### What it tests

Whether the backtest results translate to live market conditions.

### What it catches

- Slippage underestimation (real slippage is higher than modeled)
- Latency (signal generation + execution takes time; market moves during that time)
- Regime drift (market has changed since the backtest period)
- Data feed issues (real-time data has gaps, delays, anomalies)

### The forward test protocol

1. **Shadow mode:** Run the strategy on live data WITHOUT executing trades
2. **Duration:** Minimum 50 trades or 30 days, whichever is longer
3. **Compare to backtest:**
   - Win rate within 5% of backtest
   - Expectancy within 0.2R of backtest
   - Sharpe within 0.5 of backtest
4. **Drift detection:** Monitor for feature drift, prediction drift, performance decay

### Example forward test setup

```python
from forward_tester import ForwardTester
from strategy import generate_signals, get_default_params

tester = ForwardTester(
    strategy_file='strategy.py',
    exchange='binance',
    symbol='BTCUSDT',
    timeframe='1h',
    params=get_default_params(),
    shadow_mode=True,  # no real execution
    min_trades=50,
    min_days=30,
)

# Start forward test (runs in background)
tester.start()

# Check progress
progress = tester.get_progress()
print(f"Trades: {progress['n_trades']}/{tester.min_trades}")
print(f"Days: {progress['days_elapsed']}/{tester.min_days}")
print(f"Current Sharpe: {progress['current_sharpe']:.2f}")
print(f"Backtest Sharpe: {progress['backtest_sharpe']:.2f}")

# When complete, get comparison
if tester.is_complete():
    comparison = tester.compare_to_backtest()
    print(f"Win rate diff: {comparison['win_rate_diff']:.1f}%")
    print(f"Expectancy diff: {comparison['expectancy_diff']:.2f}R")
    print(f"Recommendation: {comparison['recommendation']}")
```

### Promotion criteria

The strategy can be promoted from shadow to live when:
- 50+ forward trades completed
- Win rate within 5% of backtest
- Expectancy within 0.2R of backtest
- No critical errors or data issues
- Sharpe ratio > 0.5 (minimum acceptable live)

### Kill switch

Stop the forward test if:
- Sharpe drops below 0 for 30+ trades
- Win rate drops below 30%
- Expectancy drops below -0.5R
- Any critical system error

---

## 6. When to Use Each Type

| Situation | Test Type | Why |
|---|---|---|
| Developing a new function | Unit | Fast feedback on logic |
| Integrating functions | Integration | Catches interface mismatches |
| Validating edge | Backtest | Measures performance |
| Going live | Forward | Confirms backtest matches reality |
| After any code change | All 4 | Regression testing |
| After market regime change | Forward | Re-validate in new regime |

---

## 7. Common Testing Anti-Patterns

### Anti-pattern 1: Skipping unit tests

"We'll just backtest it." → The backtest fails for unknown reasons because the bug is in a helper function. Unit tests catch the bug in seconds.

### Anti-pattern 2: Look-ahead in integration tests

Integration tests that use full-data signals (instead of incrementally-generated signals) hide look-ahead bias. Always test with truncated data.

### Anti-pattern 3: No fee modeling in backtest

"We'll add fees later." → The strategy looks profitable, you go live, and it loses money. Always model fees from the first backtest.

### Anti-pattern 4: Forward test too short

"10 trades looks good, let's go live." → 10 trades is noise. You need 50+ trades for statistical significance.

### Anti-pattern 5: No regime awareness

"The backtest shows 50% return!" → But 80% of that return came from a single trending period. In ranging markets, the strategy loses. Always check per-regime performance.

---

## Final notes

The 4-type testing pyramid is the foundation of rigorous strategy validation. Skipping levels saves time in the short run but produces strategies that fail in live trading. Always test at all 4 levels.

The next file (`references/02-fee-slippage-modeling.md`) covers the fee and slippage modeling that makes backtests honest.
