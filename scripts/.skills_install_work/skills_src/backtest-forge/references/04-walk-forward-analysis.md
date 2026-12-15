# 04 — Walk-Forward Analysis: The Gold Standard for Overfit Prevention

This file covers walk-forward analysis (WFA) — the most important validation method for preventing overfit. A strategy that passes a single backtest but fails WFA is curve-fit and will lose money in live trading.

## Table of Contents

1. Why Standard Backtests Overfit
2. The Walk-Forward Protocol
3. Train/Test Window Selection
4. The Purge (Gap)
5. Out-of-Sample Metrics
6. Robustness Score
7. Common WFA Errors
8. Python Implementation

---

## 1. Why Standard Backtests Overfit

### The problem

A standard backtest:
1. Takes all historical data (e.g., 2020-2024)
2. Optimizes parameters on this data
3. Reports performance on the same data

This is **in-sample testing**. The strategy has "seen" the data it's being evaluated on. It's like studying the exam questions before taking the exam — you'll score well, but you haven't actually learned anything.

### The result

- In-sample Sharpe: 2.5 (looks great!)
- Live trading Sharpe: 0.3 (reality)

The 2.5 was curve-fit. The strategy learned the noise, not the signal.

### The fix

Walk-forward analysis:
1. Train on data from period A
2. Test on data from period B (which the strategy has never seen)
3. Roll forward: train on B, test on C
4. Repeat for many windows
5. Aggregate the out-of-sample results

The out-of-sample results are the honest estimate of live performance.

---

## 2. The Walk-Forward Protocol

### The expanding window method

```
Fold 1: Train [0, 500]     Test [510, 560]
Fold 2: Train [0, 560]     Test [570, 620]    (train expands)
Fold 3: Train [0, 620]    Test [630, 680]
...
```

The training window grows; the test window stays the same size.

### The rolling window method (recommended)

```
Fold 1: Train [0, 500]       Test [510, 560]
Fold 2: Train [60, 560]      Test [570, 620]   (train rolls forward)
Fold 3: Train [120, 620]     Test [630, 680]
...
```

The training window stays the same size and rolls forward with the test window.

### Why rolling > expanding

- **Expanding:** Old data may be irrelevant (market conditions change)
- **Rolling:** Always uses recent, relevant data

For crypto markets (which evolve rapidly), rolling is preferred.

### The gap (purge)

```
Fold 1: Train [0, 500]  GAP [501, 509]  Test [510, 560]
```

The gap prevents **label leakage**. If your labels are "5-bar forward return," a training label at bar 500 uses data up to bar 505. If the test set starts at bar 501, the training label overlaps with the test data. The gap (typically 5-10 bars) prevents this.

---

## 3. Train/Test Window Selection

### Standard configuration

| Strategy Type | Train Window | Test Window | Gap | # Folds |
|---|---|---|---|---|
| Scalping (1m-5m) | 1-3 months | 1 week | 5 bars | 20+ |
| Day trading (1h) | 6 months | 1 month | 1 day (24 bars) | 10+ |
| Swing trading (4h-1D) | 1-2 years | 3 months | 1 week | 5+ |

### Rules of thumb

1. **Train window should be long enough to capture multiple regimes.** For 1h bars, this means at least 6 months (4200 bars) to include trending and ranging periods.
2. **Test window should be long enough to produce 30+ trades.** If your strategy trades once per day, the test window should be 30+ days.
3. **Gap should be at least as long as your label horizon.** If labels use 5-bar forward returns, gap = 5+ bars.
4. **More folds = more robust estimate.** Aim for 10+ folds for statistical significance.

### For the user's strategy

```python
def determine_wfa_config(timeframe: str, trades_per_day: float,
                          label_horizon_bars: int) -> dict:
    """Determine WFA configuration based on strategy characteristics."""
    
    # Bars per year
    bars_per_year = {
        '1m': 525600, '5m': 105120, '15m': 35040,
        '1h': 8760, '4h': 2190, '1D': 365,
    }.get(timeframe, 8760)
    
    # Train window: aim for ~6 months of data
    train_bars = bars_per_year // 2
    
    # Test window: aim for 30+ trades
    test_bars = int(30 / trades_per_day * bars_per_year / 365)
    test_bars = max(test_bars, bars_per_year // 12)  # at least 1 month
    
    # Gap: at least label horizon, minimum 5 bars
    gap = max(label_horizon_bars, 5)
    
    return {
        'train_window': train_bars,
        'test_window': test_bars,
        'gap': gap,
        'bars_per_year': bars_per_year,
    }
```

---

## 4. The Purge (Gap)

### Why the gap is critical

**Without gap (label leakage):**

```
Train set: bars 0-500
Label for bar 500: 5-bar forward return (uses bars 500-505)
Test set: bars 501-560
Test bar 501's data was used in training label for bar 500!
```

The training labels overlap with the test data. The model has "seen" the test data through the labels.

**With gap:**

```
Train set: bars 0-500
Label for bar 500: 5-bar forward return (uses bars 500-505)
Gap: bars 501-505 (5 bars)
Test set: bars 506-560
No overlap!
```

### Gap size

```
gap = max(label_horizon, typical_holding_period, 5)

For scalping with 5-bar labels: gap = 5
For swing trading with 20-bar labels: gap = 20
For position trading with 50-bar labels: gap = 50
```

---

## 5. Out-of-Sample Metrics

### What to report

For each fold, compute:
- In-sample Sharpe (on training data)
- Out-of-sample Sharpe (on test data)
- In-sample CAGR
- Out-of-sample CAGR
- In-sample max drawdown
- Out-of-sample max drawdown

### Aggregation

```python
def aggregate_wfa_results(fold_results: list) -> dict:
    """Aggregate walk-forward results across folds."""
    is_sharpes = [r['is_sharpe'] for r in fold_results]
    oos_sharpes = [r['oos_sharpe'] for r in fold_results]
    is_cagrs = [r['is_cagr'] for r in fold_results]
    oos_cagrs = [r['oos_cagr'] for r in fold_results]
    
    return {
        'n_folds': len(fold_results),
        'is_sharpe_mean': np.mean(is_sharpes),
        'is_sharpe_std': np.std(is_sharpes),
        'oos_sharpe_mean': np.mean(oos_sharpes),
        'oos_sharpe_std': np.std(oos_sharpes),
        'is_cagr_mean': np.mean(is_cagrs),
        'oos_cagr_mean': np.mean(oos_cagrs),
        'robustness_score': np.mean(oos_sharpes) / np.mean(is_sharpes) if np.mean(is_sharpes) > 0 else 0,
        'worst_oos_sharpe': min(oos_sharpes),
        'best_oos_sharpe': max(oos_sharpes),
    }
```

### Interpretation

- **OOS Sharpe mean:** This is your realistic live-trading Sharpe expectation
- **OOS Sharpe std:** Low = stable, High = inconsistent
- **Worst OOS Sharpe:** The strategy's worst period — can you tolerate this?
- **Robustness score:** > 0.7 is good, < 0.3 is overfit

---

## 6. Robustness Score

The robustness score is the key WFA output:

```
robustness_score = mean(oos_sharpe) / mean(is_sharpe)
```

### Interpretation

| Score | Meaning | Action |
|---|---|---|
| > 0.8 | Highly robust | Safe to deploy |
| 0.5 - 0.8 | Moderately robust | Deploy with caution, monitor |
| 0.3 - 0.5 | Weakly robust | Some overfit, reduce size |
| < 0.3 | Not robust | Significantly overfit, do not deploy |

### Why not just use OOS Sharpe?

OOS Sharpe alone doesn't tell you if the strategy is overfit. A strategy with OOS Sharpe 1.0 and IS Sharpe 1.2 (robustness 0.83) is better than a strategy with OOS Sharpe 1.0 and IS Sharpe 3.0 (robustness 0.33). The second strategy is overfit; the first is robust.

---

## 7. Common WFA Errors

### Error 1: No gap

**Problem:** Label leakage from overlapping labels.
**Fix:** Always use a gap >= label horizon.

### Error 2: Too few folds

**Problem:** 2-3 folds is not enough for statistical significance.
**Fix:** Aim for 10+ folds.

### Error 3: Too short test window

**Problem:** Test window produces < 10 trades — results are noise.
**Fix:** Test window should produce 30+ trades.

### Error 4: Optimizing on all data, then WFA

**Problem:** "I optimized on 2020-2024, then walk-forward tested." The optimization already saw the test data.
**Fix:** WFA must include the optimization step. Each fold's parameters are optimized on that fold's training data only.

### Error 5: Cherry-picking folds

**Problem:** "Folds 1-5 were bad, but folds 6-10 were great!" — selecting only good folds.
**Fix:** Report all folds. Do not exclude any.

---

## 8. Python Implementation

```python
import numpy as np
import pandas as pd
from typing import List, Dict, Callable
from dataclasses import dataclass


@dataclass
class WFAResult:
    """Result of a single walk-forward fold."""
    fold: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    is_sharpe: float
    oos_sharpe: float
    is_cagr: float
    oos_cagr: float
    is_max_dd: float
    oos_max_dd: float
    is_trades: int
    oos_trades: int


@dataclass
class WFAAggregated:
    """Aggregated walk-forward results."""
    n_folds: int
    is_sharpe_mean: float
    is_sharpe_std: float
    oos_sharpe_mean: float
    oos_sharpe_std: float
    oos_cagr_mean: float
    robustness_score: float
    worst_oos_sharpe: float
    best_oos_sharpe: float
    folds: List[WFAResult]
    interpretation: str
    recommendation: str


def run_walk_forward(
    df: pd.DataFrame,
    strategy_fn: Callable,
    param_optimizer: Callable,
    train_window: int = 500,
    test_window: int = 50,
    gap: int = 10,
    initial_capital: float = 10000,
) -> WFAAggregated:
    """Run walk-forward analysis.
    
    Args:
        df: OHLCV data
        strategy_fn: function(data, params) -> signals
        param_optimizer: function(train_data) -> best_params
        train_window: bars for training
        test_window: bars for testing
        gap: bars between train and test (purge)
        initial_capital: starting capital
    
    Returns:
        WFAAggregated with all fold results
    """
    n = len(df)
    n_folds = (n - train_window - gap) // test_window
    
    fold_results = []
    
    for fold in range(n_folds):
        train_start = fold * test_window
        train_end = train_start + train_window
        test_start = train_end + gap
        test_end = test_start + test_window
        
        if test_end > n:
            break
        
        train_data = df.iloc[train_start:train_end]
        test_data = df.iloc[test_start:test_end]
        
        # Optimize parameters on training data
        best_params = param_optimizer(train_data)
        
        # Run strategy on train and test
        train_signals = strategy_fn(train_data, best_params)
        test_signals = strategy_fn(test_data, best_params)
        
        # Compute metrics (simplified — use backtest_engine in practice)
        is_metrics = compute_simple_metrics(train_signals, initial_capital)
        oos_metrics = compute_simple_metrics(test_signals, initial_capital)
        
        fold_results.append(WFAResult(
            fold=fold,
            train_start=train_start,
            train_end=train_end,
            test_start=test_start,
            test_end=test_end,
            is_sharpe=is_metrics['sharpe'],
            oos_sharpe=oos_metrics['sharpe'],
            is_cagr=is_metrics['cagr'],
            oos_cagr=oos_metrics['cagr'],
            is_max_dd=is_metrics['max_dd'],
            oos_max_dd=oos_metrics['max_dd'],
            is_trades=is_metrics['n_trades'],
            oos_trades=oos_metrics['n_trades'],
        ))
        
        print(f"Fold {fold}: IS Sharpe={is_metrics['sharpe']:.2f}, "
              f"OOS Sharpe={oos_metrics['sharpe']:.2f}")
    
    # Aggregate
    is_sharpes = [r.is_sharpe for r in fold_results]
    oos_sharpes = [r.oos_sharpe for r in fold_results]
    oos_cagrs = [r.oos_cagr for r in fold_results]
    
    is_mean = np.mean(is_sharpes) if is_sharpes else 0
    oos_mean = np.mean(oos_sharpes) if oos_sharpes else 0
    
    robustness = oos_mean / is_mean if is_mean > 0 else 0
    
    # Interpretation
    if robustness > 0.8:
        interpretation = "Highly robust — strategy generalizes well"
        recommendation = "Safe to deploy"
    elif robustness > 0.5:
        interpretation = "Moderately robust — some overfit"
        recommendation = "Deploy with caution, monitor closely"
    elif robustness > 0.3:
        interpretation = "Weakly robust — significant overfit"
        recommendation = "Reduce size, consider redesign"
    else:
        interpretation = "Not robust — heavily overfit"
        recommendation = "Do not deploy"
    
    return WFAAggregated(
        n_folds=len(fold_results),
        is_sharpe_mean=float(is_mean),
        is_sharpe_std=float(np.std(is_sharpes)) if is_sharpes else 0,
        oos_sharpe_mean=float(oos_mean),
        oos_sharpe_std=float(np.std(oos_sharpes)) if oos_sharpes else 0,
        oos_cagr_mean=float(np.mean(oos_cagrs)) if oos_cagrs else 0,
        robustness_score=float(robustness),
        worst_oos_sharpe=float(min(oos_sharpes)) if oos_sharpes else 0,
        best_oos_sharpe=float(max(oos_sharpes)) if oos_sharpes else 0,
        folds=fold_results,
        interpretation=interpretation,
        recommendation=recommendation,
    )


def compute_simple_metrics(signals: pd.DataFrame, initial_capital: float) -> dict:
    """Compute simple metrics from signals (placeholder)."""
    # In practice, use backtest_engine.py
    n_trades = (signals['signal'] != 0).sum()
    
    # Simulated returns (placeholder)
    returns = signals['close'].pct_change().fillna(0)
    sharpe = returns.mean() / returns.std() * np.sqrt(8760) if returns.std() > 0 else 0
    cagr = (1 + returns.mean()) ** 8760 - 1 if returns.mean() > 0 else 0
    
    cumulative = (1 + returns).cumprod()
    peak = cumulative.expanding().max()
    dd = (cumulative - peak) / peak
    max_dd = dd.min() if len(dd) > 0 else 0
    
    return {
        'sharpe': float(sharpe),
        'cagr': float(cagr * 100),
        'max_dd': float(max_dd * 100),
        'n_trades': int(n_trades),
    }
```

---

## Final notes

Walk-forward analysis is the gold standard for overfit prevention. A strategy that passes WFA has been tested on data it has never seen, in multiple market conditions. A strategy that fails WFA is curve-fit and will fail in live trading.

The next file (`references/05-monte-carlo-and-cv.md`) covers Monte Carlo simulation and purged K-fold cross-validation.
