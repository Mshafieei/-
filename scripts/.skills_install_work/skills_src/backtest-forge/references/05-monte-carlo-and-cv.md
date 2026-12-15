# 05 — Monte Carlo and Purged K-Fold Validation

This file covers two additional validation methods: Monte Carlo simulation (for risk-of-ruin estimation) and Purged K-Fold cross-validation (for time-series-aware model evaluation). Both complement walk-forward analysis.

## Table of Contents

1. Monte Carlo Simulation: Why and How
2. The Monte Carlo Protocol
3. Interpreting Monte Carlo Results
4. Purged K-Fold Cross-Validation
5. Combinatorial Purged Cross-Validation (CPCV)
6. Python Implementation

---

## 1. Monte Carlo Simulation: Why and How

### The problem with single backtests

A single backtest produces one equity curve. But the order of trades is partly random — the same trades in a different order produce a different equity curve and different drawdowns.

### Example

```
Backtest trades (in order): +1R, +1R, +1R, -1R, -1R, -1R
Equity curve: rises smoothly, then falls. Max DD = 3R.

Same trades, reshuffled: -1R, -1R, -1R, +1R, +1R, +1R
Equity curve: falls first, then recovers. Max DD = 3R.

Same trades, reshuffled: +1R, -1R, +1R, -1R, +1R, -1R
Equity curve: oscillates. Max DD = 1R.
```

Same trades, three different drawdown profiles. Which one will live trading produce? You don't know. Monte Carlo answers: "What's the distribution of possible outcomes?"

---

## 2. The Monte Carlo Protocol

### Step 1: Extract trade results from backtest

```python
trades = backtest_result['trades']  # list of {pnl, r_multiple, ...}
r_multiples = [t['r_multiple'] for t in trades]
```

### Step 2: Reshuffle and simulate (10,000 times)

```python
def monte_carlo_simulation(r_multiples: list, initial_capital: float = 10000,
                            risk_pct: float = 1.0, n_simulations: int = 10000,
                            n_trades: int = None) -> dict:
    """Run Monte Carlo simulation by reshuffling trade order.
    
    Args:
        r_multiples: list of R-multiples from backtest
        initial_capital: starting capital
        risk_pct: risk per trade as % of equity
        n_simulations: number of simulations to run
        n_trades: number of trades per simulation (default: len(r_multiples))
    
    Returns:
        Dict with P(doubling), P(ruin), distribution of final equity
    """
    if n_trades is None:
        n_trades = len(r_multiples)
    
    if not r_multiples:
        return {'error': 'no trades to simulate'}
    
    final_equities = []
    max_drawdowns = []
    n_doublings = 0
    n_ruins_50 = 0
    n_ruins_90 = 0
    
    for sim in range(n_simulations):
        # Reshuffle the R-multiples
        shuffled = np.random.choice(r_multiples, size=n_trades, replace=True)
        
        # Simulate equity curve
        equity = initial_capital
        peak = equity
        max_dd = 0
        
        for r in shuffled:
            # Risk per trade is risk_pct of current equity
            risk_amount = equity * risk_pct / 100
            pnl = r * risk_amount
            equity += pnl
            
            if equity > peak:
                peak = equity
            dd = (peak - equity) / peak if peak > 0 else 0
            max_dd = max(max_dd, dd)
            
            # Check ruin conditions
            if equity <= initial_capital * 0.5:  # 50% drawdown
                n_ruins_50 += 1
                break
            if equity <= initial_capital * 0.1:  # 90% drawdown
                n_ruins_90 += 1
                break
        
        final_equities.append(equity)
        max_drawdowns.append(max_dd)
        
        if equity >= initial_capital * 2:
            n_doublings += 1
    
    return {
        'n_simulations': n_simulations,
        'n_trades_per_sim': n_trades,
        'p_doubling': n_doublings / n_simulations,
        'p_ruin_50': n_ruins_50 / n_simulations,
        'p_ruin_90': n_ruins_90 / n_simulations,
        'median_final_equity': float(np.median(final_equities)),
        'mean_final_equity': float(np.mean(final_equities)),
        'p5_final_equity': float(np.percentile(final_equities, 5)),
        'p25_final_equity': float(np.percentile(final_equities, 25)),
        'p75_final_equity': float(np.percentile(final_equities, 75)),
        'p95_final_equity': float(np.percentile(final_equities, 95)),
        'median_max_drawdown': float(np.median(max_drawdowns)),
        'p95_max_drawdown': float(np.percentile(max_drawdowns, 95)),
        'final_equities': final_equities,  # for histogram
        'max_drawdowns': max_drawdowns,
    }
```

### Step 3: Analyze the distribution

```python
def interpret_monte_carlo(result: dict) -> dict:
    """Interpret Monte Carlo results."""
    p_doubling = result['p_doubling']
    p_ruin_50 = result['p_ruin_50']
    p_ruin_90 = result['p_ruin_90']
    median_equity = result['median_final_equity']
    p5_equity = result['p5_final_equity']
    
    if p_ruin_50 > 0.10:
        risk_level = "DANGEROUS"
        recommendation = "Do not deploy — risk of 50% drawdown is too high"
    elif p_ruin_50 > 0.05:
        risk_level = "RISKY"
        recommendation = "Deploy with reduced size"
    elif p_ruin_50 > 0.02:
        risk_level = "ACCEPTABLE"
        recommendation = "Deploy with caution"
    else:
        risk_level = "SAFE"
        recommendation = "Safe to deploy"
    
    if p_doubling > 0.80:
        profitability = "EXCELLENT"
    elif p_doubling > 0.50:
        profitability = "GOOD"
    elif p_doubling > 0.20:
        profitability = "MARGINAL"
    else:
        profitability = "POOR"
    
    return {
        'risk_level': risk_level,
        'profitability': profitability,
        'recommendation': recommendation,
        'expected_outcome': f"Median final equity: ${median_equity:,.0f} "
                           f"(unlucky 5%: ${p5_equity:,.0f})",
    }
```

---

## 3. Interpreting Monte Carlo Results

### Probability of Doubling

```
P_doubling = (number of simulations where final_equity >= 2 × initial) / N_simulations
```

| P_doubling | Interpretation |
|---|---|
| > 80% | Excellent — strategy has strong edge |
| 50-80% | Good — strategy is profitable |
| 20-50% | Marginal — strategy has weak edge |
| < 20% | Poor — strategy barely beats random |

### Probability of Ruin (50% Drawdown)

```
P_ruin_50 = (number of simulations where max_drawdown >= 50%) / N_simulations
```

| P_ruin_50 | Risk Level | Action |
|---|---|---|
| < 2% | Safe | Deploy |
| 2-5% | Acceptable | Deploy with caution |
| 5-10% | Risky | Reduce size |
| > 10% | Dangerous | Do not deploy |

### Distribution of Final Equity

```
p5_equity = 5th percentile (unlucky case — 1 in 20 chance of worse)
median_equity = 50th percentile (expected outcome)
p95_equity = 95th percentile (lucky case — 1 in 20 chance of better)
```

**Rule of thumb:** Plan for the p5 outcome. If you can survive the unlucky case, the strategy is safe.

### Median Max Drawdown

The median max drawdown across all simulations. This is your "expected" drawdown.

Compare to your backtest's max drawdown. If the backtest DD is much lower than the Monte Carlo median DD, your backtest got lucky with trade order.

---

## 4. Purged K-Fold Cross-Validation

### Why standard K-fold fails for time series

Standard K-fold randomly shuffles data into K folds. For time series, this is wrong because:
1. **Temporal ordering is broken** — training on future data to predict past
2. **Label leakage** — overlapping labels (5-bar forward returns) leak between folds

### The purged K-fold fix

1. **Time-ordered folds:** Split data chronologically (not randomly)
2. **Purge:** Remove `gap` bars around each fold boundary to prevent label leakage

```python
def purged_kfold_indices(n: int, k: int = 5, gap: int = 10):
    """Generate purged K-fold indices for time series.
    
    Args:
        n: total number of samples
        k: number of folds
        gap: number of bars to purge around each fold boundary
    
    Yields:
        (train_indices, test_indices) for each fold
    """
    fold_size = n // k
    indices = np.arange(n)
    
    for i in range(k):
        test_start = i * fold_size
        test_end = (i + 1) * fold_size if i < k - 1 else n
        
        test_idx = indices[test_start:test_end]
        
        # Purge: remove `gap` bars before and after test set
        train_idx = np.concatenate([
            indices[:max(0, test_start - gap)],
            indices[min(n, test_end + gap):]
        ])
        
        yield train_idx, test_idx
```

### Usage

```python
def run_purged_kfold(df: pd.DataFrame, strategy_fn: Callable, 
                      param_optimizer: Callable, k: int = 5, gap: int = 10) -> dict:
    """Run purged K-fold cross-validation."""
    n = len(df)
    fold_results = []
    
    for fold, (train_idx, test_idx) in enumerate(purged_kfold_indices(n, k, gap)):
        train_data = df.iloc[train_idx]
        test_data = df.iloc[test_idx]
        
        # Optimize on train
        params = param_optimizer(train_data)
        
        # Evaluate on test
        train_signals = strategy_fn(train_data, params)
        test_signals = strategy_fn(test_data, params)
        
        train_metrics = compute_simple_metrics(train_signals, 10000)
        test_metrics = compute_simple_metrics(test_signals, 10000)
        
        fold_results.append({
            'fold': fold,
            'train_size': len(train_idx),
            'test_size': len(test_idx),
            'train_sharpe': train_metrics['sharpe'],
            'test_sharpe': test_metrics['sharpe'],
            'train_cagr': train_metrics['cagr'],
            'test_cagr': test_metrics['cagr'],
        })
    
    # Aggregate
    test_sharpes = [r['test_sharpe'] for r in fold_results]
    train_sharpes = [r['train_sharpe'] for r in fold_results]
    
    return {
        'n_folds': k,
        'gap': gap,
        'mean_test_sharpe': float(np.mean(test_sharpes)),
        'std_test_sharpe': float(np.std(test_sharpes)),
        'mean_train_sharpe': float(np.mean(train_sharpes)),
        'cv_score': float(np.mean(test_sharpes) / np.mean(train_sharpes)) if np.mean(train_sharpes) > 0 else 0,
        'folds': fold_results,
    }
```

### Interpretation

| CV Score | Meaning |
|---|---|
| > 0.8 | Highly robust |
| 0.5-0.8 | Moderately robust |
| 0.3-0.5 | Weakly robust |
| < 0.3 | Not robust (overfit) |

---

## 5. Combinatorial Purged Cross-Validation (CPCV)

### The limitation of standard purged K-fold

Standard purged K-fold produces K test sets, but each test set is tested only once. CPCV produces many more test sets by combining folds in different ways.

### How CPCV works

1. Split data into N groups (e.g., N=6)
2. Choose K groups for training, N-K for testing (e.g., K=4, test=2)
3. Enumerate all combinations: C(6,4) = 15 test sets
4. Each group appears in test sets multiple times

### Why CPCV is better

- More test sets = more robust evaluation
- Each bar is tested multiple times (in different combinations)
- Better for small datasets where K-fold produces too few folds

### Implementation

```python
from itertools import combinations

def cpcv_indices(n: int, n_groups: int = 6, k_train: int = 4, gap: int = 10):
    """Combinatorial Purged Cross-Validation indices.
    
    Args:
        n: total samples
        n_groups: number of groups to split into
        k_train: number of groups for training (rest for testing)
        gap: purge gap
    
    Yields:
        (train_indices, test_indices) for each combination
    """
    group_size = n // n_groups
    group_indices = [np.arange(i * group_size, min((i + 1) * group_size, n)) 
                     for i in range(n_groups)]
    
    k_test = n_groups - k_train
    
    for test_groups in combinations(range(n_groups), k_test):
        test_idx = np.concatenate([group_indices[g] for g in test_groups])
        
        # Training groups
        train_groups = [g for g in range(n_groups) if g not in test_groups]
        train_idx_raw = np.concatenate([group_indices[g] for g in train_groups])
        
        # Apply purge: remove `gap` bars around test set boundaries
        test_start = min(test_idx)
        test_end = max(test_idx)
        
        train_idx = np.concatenate([
            train_idx_raw[train_idx_raw < test_start - gap],
            train_idx_raw[train_idx_raw > test_end + gap]
        ])
        
        yield train_idx, test_idx
```

---

## 6. Python Implementation

```python
import numpy as np
import pandas as pd
from typing import List, Callable
from dataclasses import dataclass


@dataclass
class MonteCarloResult:
    """Monte Carlo simulation results."""
    n_simulations: int
    n_trades: int
    p_doubling: float
    p_ruin_50: float
    p_ruin_90: float
    median_final_equity: float
    p5_final_equity: float
    p95_final_equity: float
    median_max_drawdown: float
    p95_max_drawdown: float
    risk_level: str
    recommendation: str


def run_monte_carlo(r_multiples: List[float], initial_capital: float = 10000,
                     risk_pct: float = 1.0, n_simulations: int = 10000,
                     n_trades: int = None, seed: int = 42) -> MonteCarloResult:
    """Run Monte Carlo simulation.
    
    Args:
        r_multiples: list of R-multiples from backtest
        initial_capital: starting capital
        risk_pct: risk per trade as % of equity
        n_simulations: number of simulations
        n_trades: trades per simulation (default: len(r_multiples))
        seed: random seed for reproducibility
    """
    np.random.seed(seed)
    
    if n_trades is None:
        n_trades = len(r_multiples)
    
    if not r_multiples:
        return MonteCarloResult(
            n_simulations=0, n_trades=0,
            p_doubling=0, p_ruin_50=0, p_ruin_90=0,
            median_final_equity=initial_capital,
            p5_final_equity=initial_capital,
            p95_final_equity=initial_capital,
            median_max_drawdown=0, p95_max_drawdown=0,
            risk_level='NO_DATA', recommendation='No trades to simulate'
        )
    
    final_equities = []
    max_drawdowns = []
    n_doublings = 0
    n_ruins_50 = 0
    n_ruins_90 = 0
    
    for _ in range(n_simulations):
        shuffled = np.random.choice(r_multiples, size=n_trades, replace=True)
        
        equity = initial_capital
        peak = equity
        max_dd = 0
        
        for r in shuffled:
            risk_amount = equity * risk_pct / 100
            pnl = r * risk_amount
            equity += pnl
            
            if equity > peak:
                peak = equity
            dd = (peak - equity) / peak if peak > 0 else 0
            max_dd = max(max_dd, dd)
            
            if equity <= initial_capital * 0.5:
                n_ruins_50 += 1
                break
            if equity <= initial_capital * 0.1:
                n_ruins_90 += 1
                break
        
        final_equities.append(equity)
        max_drawdowns.append(max_dd)
        
        if equity >= initial_capital * 2:
            n_doublings += 1
    
    p_doubling = n_doublings / n_simulations
    p_ruin_50 = n_ruins_50 / n_simulations
    p_ruin_90 = n_ruins_90 / n_simulations
    
    # Risk level
    if p_ruin_50 > 0.10:
        risk_level = 'DANGEROUS'
        recommendation = 'Do not deploy — risk of 50% drawdown is too high'
    elif p_ruin_50 > 0.05:
        risk_level = 'RISKY'
        recommendation = 'Deploy with reduced size'
    elif p_ruin_50 > 0.02:
        risk_level = 'ACCEPTABLE'
        recommendation = 'Deploy with caution'
    else:
        risk_level = 'SAFE'
        recommendation = 'Safe to deploy'
    
    return MonteCarloResult(
        n_simulations=n_simulations,
        n_trades=n_trades,
        p_doubling=float(p_doubling),
        p_ruin_50=float(p_ruin_50),
        p_ruin_90=float(p_ruin_90),
        median_final_equity=float(np.median(final_equities)),
        p5_final_equity=float(np.percentile(final_equities, 5)),
        p95_final_equity=float(np.percentile(final_equities, 95)),
        median_max_drawdown=float(np.median(max_drawdowns)),
        p95_max_drawdown=float(np.percentile(max_drawdowns, 95)),
        risk_level=risk_level,
        recommendation=recommendation,
    )
```

---

## Final notes

Monte Carlo simulation and purged K-fold CV are essential validation methods that complement walk-forward analysis:

- **Walk-Forward:** Tests the strategy on unseen data over time
- **Monte Carlo:** Tests the strategy against random trade orderings
- **Purged K-Fold:** Tests the strategy across multiple time periods with label leakage prevention

Together, these three methods provide comprehensive validation that catches overfit, fragility, and regime-dependence.

The next file (`references/06-regime-stratified-backtest.md`) covers regime-stratified backtesting — verifying the strategy works in all market conditions.
