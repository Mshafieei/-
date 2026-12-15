# 07 — Parameter Stability: Is the Strategy Robust or Curve-Fit?

This file covers parameter stability analysis — the practice of varying strategy parameters slightly and measuring how much performance changes. A robust strategy has stable performance across parameter variations. A curve-fit strategy collapses when parameters change.

## Table of Contents

1. The Overfit Problem
2. Parameter Sensitivity Test
3. The 2D Parameter Heatmap
4. The Overfit Detection Checklist
5. The Robustness Score
6. What to Do If Parameters Are Unstable
7. Python Implementation

---

## 1. The Overfit Problem

### What is overfitting?

Overfitting occurs when a strategy's parameters are tuned so precisely to historical data that they capture noise rather than signal. The strategy looks great in backtest but fails in live trading.

### Example

```
Strategy with parameters: RSI_period=14, RSI_oversold=27.3, RSI_overbought=72.8
Backtest Sharpe: 2.5 (looks great!)

Now vary RSI_oversold to 28 (just +0.7 change):
Backtest Sharpe: 0.8 (collapses!)

This is overfit. The parameter 27.3 was tuned to noise.
```

### A robust strategy

```
Strategy with parameters: RSI_period=14, RSI_oversold=30, RSI_overbought=70
Backtest Sharpe: 1.8

Vary RSI_oversold from 25 to 35:
All variations produce Sharpe between 1.5 and 2.0.

This is robust. The parameter works across a range.
```

---

## 2. Parameter Sensitivity Test

### The test

For each parameter:
1. Vary it by ±10%, ±20%
2. Re-run the backtest for each variation
3. Measure performance change

### Example

```python
def parameter_sensitivity_test(strategy_fn, df, default_params, 
                                 base_metric='sharpe', variations=[-0.2, -0.1, 0.1, 0.2]):
    """Test parameter sensitivity.
    
    Args:
        strategy_fn: function(data, params) -> signals
        df: OHLCV data
        default_params: dict of default parameters
        base_metric: metric to measure ('sharpe', 'cagr', etc.)
        variations: list of parameter variations (e.g., [-0.2, -0.1, 0.1, 0.2])
    
    Returns:
        Dict: parameter_name -> list of (variation, metric_value)
    """
    # Baseline
    baseline_signals = strategy_fn(df, default_params)
    baseline_metrics = compute_metrics(baseline_signals)
    baseline_value = baseline_metrics[base_metric]
    
    results = {}
    
    for param_name, param_value in default_params.items():
        if not isinstance(param_value, (int, float)):
            continue  # skip non-numeric parameters
        
        param_results = []
        
        for variation in variations:
            # Vary the parameter
            varied_params = default_params.copy()
            varied_params[param_name] = param_value * (1 + variation)
            
            # Round to integer if parameter was integer
            if isinstance(param_value, int):
                varied_params[param_name] = int(round(varied_params[param_name]))
            
            # Run backtest with varied parameter
            signals = strategy_fn(df, varied_params)
            metrics = compute_metrics(signals)
            
            param_results.append({
                'variation': variation,
                'param_value': varied_params[param_name],
                'metric_value': metrics[base_metric],
                'change_pct': (metrics[base_metric] - baseline_value) / baseline_value * 100 if baseline_value != 0 else 0,
            })
        
        results[param_name] = {
            'default_value': param_value,
            'baseline_metric': baseline_value,
            'variations': param_results,
            'max_change_pct': max(abs(r['change_pct']) for r in param_results),
        }
    
    return results
```

### Interpretation

For each parameter, check the `max_change_pct`:
- **< 20%:** Stable — small parameter changes produce small performance changes
- **20-50%:** Moderately stable — some sensitivity but acceptable
- **> 50%:** Unstable — the parameter is curve-fit; small changes destroy the strategy

---

## 3. The 2D Parameter Heatmap

For strategies with 2 key parameters, a heatmap shows how performance varies across all combinations.

```python
def parameter_heatmap(strategy_fn, df, param1_name, param1_values,
                       param2_name, param2_values, other_params,
                       metric='sharpe'):
    """Generate 2D parameter heatmap.
    
    Args:
        strategy_fn: function(data, params) -> signals
        df: OHLCV data
        param1_name, param2_name: names of the 2 parameters to vary
        param1_values, param2_values: lists of values to test
        other_params: dict of other parameters (held constant)
        metric: metric to measure
    
    Returns:
        2D array of metric values
    """
    results = np.zeros((len(param1_values), len(param2_values)))
    
    for i, p1 in enumerate(param1_values):
        for j, p2 in enumerate(param2_values):
            params = other_params.copy()
            params[param1_name] = p1
            params[param2_name] = p2
            
            signals = strategy_fn(df, params)
            metrics = compute_metrics(signals)
            
            results[i, j] = metrics[metric]
    
    return results


def plot_heatmap(results, param1_values, param2_values, param1_name, param2_name, metric):
    """Plot the heatmap."""
    import matplotlib.pyplot as plt
    
    fig, ax = plt.subplots(figsize=(10, 8))
    im = ax.imshow(results, cmap='RdYlGn', aspect='auto')
    
    # Labels
    ax.set_xticks(range(len(param2_values)))
    ax.set_xticklabels([f'{v:.1f}' for v in param2_values])
    ax.set_yticks(range(len(param1_values)))
    ax.set_yticklabels([f'{v:.1f}' for v in param1_values])
    
    ax.set_xlabel(param2_name)
    ax.set_ylabel(param1_name)
    ax.set_title(f'{metric} across {param1_name} × {param2_name}')
    
    # Add colorbar
    plt.colorbar(im, ax=ax, label=metric)
    
    # Add text annotations
    for i in range(len(param1_values)):
        for j in range(len(param2_values)):
            ax.text(j, i, f'{results[i, j]:.2f}', ha='center', va='center', 
                   color='black' if results[i, j] > results.mean() else 'white')
    
    return fig
```

### Interpreting the heatmap

- **Smooth gradient (good):** Performance changes gradually as parameters change. Strategy is robust.
- **Single bright spot (bad):** One parameter combination works; all others fail. Strategy is curve-fit.
- **No bright spots (bad):** No parameter combination works. Strategy has no edge.

---

## 4. The Overfit Detection Checklist

A strategy is likely overfit if it has any of these red flags:

### Red flag 1: Too many parameters

```
Parameters: RSI_period, RSI_oversold, RSI_overbought, MACD_fast, MACD_slow, 
            MACD_signal, EMA_fast, EMA_slow, ATR_period, ATR_multiplier
Total: 10 parameters
```

**Rule:** Strategies with >7 parameters are almost certainly overfit. Each parameter adds a degree of freedom that can be tuned to noise.

**Fix:** Simplify. Use 3-5 parameters max.

### Red flag 2: Specific entry times

```
if hour == 14 and minute == 32:
    enter_long()
```

**Rule:** Strategies that enter at specific times (rather than based on market conditions) are curve-fit to historical patterns.

**Fix:** Use market conditions (price, volume, indicators), not clock times.

### Red flag 3: Too-good-to-be-true Sharpe

```
Backtest Sharpe: 4.5
```

**Rule:** Sharpe > 3.0 in backtest is suspicious. Real-world strategies rarely exceed 2.0.

**Fix:** Run walk-forward analysis. If OOS Sharpe < 1.0, the strategy is overfit.

### Red flag 4: Specific magic numbers

```
if price > 61234.56:  # why this exact number?
    enter_long()
```

**Rule:** Magic numbers (especially precise ones) are almost always curve-fit.

**Fix:** Use round numbers or structurally meaningful levels.

### Red flag 5: Parameter sensitivity > 50%

```
Default RSI_oversold = 27.3, Sharpe = 2.5
RSI_oversold = 28, Sharpe = 0.8  # 68% drop!
```

**Rule:** If a ±5% parameter change causes >50% performance drop, the parameter is curve-fit.

**Fix:** Round to a less precise value (e.g., 30 instead of 27.3) and re-test.

---

## 5. The Robustness Score

### The formula

```
For each parameter p:
  sensitivity_p = max(|sharpe(p_variation) - sharpe(p_default)|) / |sharpe(p_default)|

robustness_score = 1 - mean(sensitivity_p for all p)
```

### Interpretation

| Score | Meaning |
|---|---|
| > 0.8 | Highly robust |
| 0.5-0.8 | Moderately robust |
| 0.3-0.5 | Weakly robust (some overfit) |
| < 0.3 | Not robust (curve-fit) |

---

## 6. What to Do If Parameters Are Unstable

### Option 1: Simplify

Reduce the number of parameters. Remove parameters that have high sensitivity. Use defaults instead.

### Option 2: Round parameters

```
Before: RSI_oversold = 27.3 (curve-fit)
After: RSI_oversold = 30 (robust)
```

Round to "natural" values: 10, 15, 20, 25, 30, etc.

### Option 3: Use regime filters

Instead of tuning parameters to work in all conditions, use regime filters to only trade when conditions are favorable.

### Option 4: Re-design

If the strategy is fundamentally curve-fit (too many parameters, magic numbers, specific times), redesign it from scratch with fewer parameters and more structural logic.

---

## 7. Python Implementation

```python
import numpy as np
import pandas as pd
from typing import Callable, Dict, List
from dataclasses import dataclass


@dataclass
class ParameterStabilityResult:
    """Parameter stability analysis result."""
    n_parameters: int
    baseline_sharpe: float
    parameter_sensitivities: Dict[str, float]
    robustness_score: float
    unstable_parameters: List[str]
    overfit_checklist: Dict[str, bool]
    recommendation: str


def analyze_parameter_stability(
    strategy_fn: Callable,
    df: pd.DataFrame,
    default_params: Dict,
    variations: List[float] = None,
) -> ParameterStabilityResult:
    """Analyze parameter stability.
    
    Args:
        strategy_fn: function(data, params) -> signals
        df: OHLCV data
        default_params: default parameters
        variations: list of variations (default: [-0.2, -0.1, 0.1, 0.2])
    """
    if variations is None:
        variations = [-0.2, -0.1, 0.1, 0.2]
    
    # Baseline
    baseline_signals = strategy_fn(df, default_params)
    baseline_metrics = compute_simple_metrics(baseline_signals)
    baseline_sharpe = baseline_metrics['sharpe']
    
    # Test each parameter
    sensitivities = {}
    unstable = []
    
    for param_name, param_value in default_params.items():
        if not isinstance(param_value, (int, float)):
            continue
        
        max_change = 0
        
        for variation in variations:
            varied_params = default_params.copy()
            new_value = param_value * (1 + variation)
            
            if isinstance(param_value, int):
                new_value = max(1, int(round(new_value)))
            
            varied_params[param_name] = new_value
            
            signals = strategy_fn(df, varied_params)
            metrics = compute_simple_metrics(signals)
            
            if baseline_sharpe != 0:
                change = abs(metrics['sharpe'] - baseline_sharpe) / abs(baseline_sharpe)
                max_change = max(max_change, change)
        
        sensitivities[param_name] = float(max_change)
        
        if max_change > 0.5:  # 50% change threshold
            unstable.append(param_name)
    
    # Robustness score
    if sensitivities:
        robustness = 1 - np.mean(list(sensitivities.values()))
    else:
        robustness = 1.0
    
    # Overfit checklist
    n_numeric_params = sum(1 for v in default_params.values() if isinstance(v, (int, float)))
    
    overfit_checklist = {
        'too_many_parameters': n_numeric_params > 7,
        'unstable_parameters': len(unstable) > 0,
        'too_good_sharpe': baseline_sharpe > 3.0,
        # Would need to inspect strategy code for magic numbers and specific times
    }
    
    overfit_count = sum(overfit_checklist.values())
    
    if overfit_count == 0:
        recommendation = "Strategy appears robust — no overfit indicators"
    elif overfit_count == 1:
        recommendation = "Minor overfit concern — review flagged items"
    elif overfit_count == 2:
        recommendation = "Significant overfit concern — simplify strategy"
    else:
        recommendation = "Strategy is likely overfit — redesign recommended"
    
    return ParameterStabilityResult(
        n_parameters=n_numeric_params,
        baseline_sharpe=float(baseline_sharpe),
        parameter_sensitivities=sensitivities,
        robustness_score=float(robustness),
        unstable_parameters=unstable,
        overfit_checklist=overfit_checklist,
        recommendation=recommendation,
    )


def compute_simple_metrics(signals: pd.DataFrame) -> dict:
    """Compute simple metrics (placeholder)."""
    if 'close' not in signals.columns:
        return {'sharpe': 0, 'cagr': 0, 'max_dd': 0, 'n_trades': 0}
    
    returns = signals['close'].pct_change().fillna(0)
    sharpe = returns.mean() / returns.std() * np.sqrt(8760) if returns.std() > 0 else 0
    cagr = (1 + returns.mean()) ** 8760 - 1 if returns.mean() > 0 else 0
    
    cumulative = (1 + returns).cumprod()
    peak = cumulative.expanding().max()
    dd = (cumulative - peak) / peak
    max_dd = dd.min() if len(dd) > 0 else 0
    
    n_trades = (signals.get('signal', pd.Series()) != 0).sum()
    
    return {
        'sharpe': float(sharpe),
        'cagr': float(cagr * 100),
        'max_dd': float(max_dd * 100),
        'n_trades': int(n_trades),
    }
```

---

## Final notes

Parameter stability analysis is the final validation method. A strategy that passes walk-forward, Monte Carlo, and regime-stratified tests but fails parameter stability is still curve-fit — it just happens to work with the exact parameters chosen.

The next file (`references/08-forward-testing.md`) covers the final step: forward testing (shadow trading) to confirm the backtest matches reality.
