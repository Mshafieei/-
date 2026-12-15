# 06 — Regime-Stratified Backtest: Does It Work in All Conditions?

This file covers regime-stratified backtesting — the practice of evaluating strategy performance separately in each market regime. A strategy that returns 50% overall but loses money in trending markets is fragile. Regime stratification reveals this.

## Table of Contents

1. Why Aggregate Metrics Hide Failures
2. Regime Classification Methods
3. Per-Regime Metrics
4. The Regime Report
5. Strategy Adaptation
6. Python Implementation

---

## 1. Why Aggregate Metrics Hide Failures

### The problem

A strategy backtest produces:
- Total Return: 50%
- Sharpe: 1.5
- Win Rate: 55%

These look good. But what if:
- In trending markets (60% of backtest period): 80% return, Sharpe 2.5
- In ranging markets (30% of period): -10% return, Sharpe -0.5
- In volatile markets (10% of period): -5% return, Sharpe -1.0

The aggregate 50% return hides the fact that the strategy loses money in 40% of market conditions. Live trading will encounter these conditions, and the strategy will fail.

### The fix

Break the backtest into regimes and compute metrics separately for each. The strategy is only robust if it works in ALL regimes (or at least doesn't catastrophically fail in any).

---

## 2. Regime Classification Methods

### Method 1: ADX-based (simple)

```python
def classify_regime_adx(df: pd.DataFrame, adx_period: int = 14,
                         adx_trending: int = 25, adx_ranging: int = 20) -> pd.Series:
    """Classify regime using ADX.
    
    ADX > 25: trending
    ADX < 20: ranging
    20-25: transition
    """
    import talib
    adx = pd.Series(talib.ADX(df['high'].values, df['low'].values, 
                              df['close'].values, adx_period), index=df.index)
    
    # Also use EMA alignment for trend direction
    ema_fast = df['close'].rolling(20).mean()
    ema_slow = df['close'].rolling(50).mean()
    
    regime = pd.Series('transition', index=df.index)
    
    # Trending
    trending = adx > adx_trending
    uptrend = trending & (ema_fast > ema_slow)
    downtrend = trending & (ema_fast < ema_slow)
    
    regime[uptrend] = 'trending_up'
    regime[downtrend] = 'trending_down'
    regime[(adx < adx_ranging)] = 'range_bound'
    
    # Volatile: high ATR percentile
    atr = (df['high'] - df['low']).rolling(adx_period).mean()
    atr_pct = atr.rolling(90).rank(pct=True)
    regime[atr_pct > 0.8] = 'volatile'
    
    return regime
```

### Method 2: HMM-based (advanced)

```python
def classify_regime_hmm(df: pd.DataFrame, n_states: int = 4) -> pd.Series:
    """Classify regime using Hidden Markov Model."""
    from hmmlearn.hmm import GaussianHMM
    
    returns = df['close'].pct_change().dropna()
    returns_array = returns.values.reshape(-1, 1)
    
    model = GaussianHMM(n_components=n_states, covariance_type='full',
                        n_iter=200, random_state=42)
    model.fit(returns_array)
    
    states = model.predict(returns_array)
    
    # Label states by mean return
    means = model.means_.flatten()
    sorted_idx = np.argsort(means)
    
    labels = ['trending_down', 'range_bearish', 'range_bullish', 'trending_up']
    state_map = {old: labels[new] for new, old in enumerate(sorted_idx)}
    
    regime = pd.Series([state_map[s] for s in states], index=returns.index)
    return regime
```

### Method 3: Volatility-based (simple, fast)

```python
def classify_regime_volatility(df: pd.DataFrame, atr_period: int = 14,
                                lookback: int = 90) -> pd.Series:
    """Classify regime by volatility percentile."""
    atr = (df['high'] - df['low']).rolling(atr_period).mean()
    atr_pct = atr.rolling(lookback).rank(pct=True) * 100
    
    regime = pd.Series('normal_vol', index=df.index)
    regime[atr_pct < 20] = 'low_vol'
    regime[atr_pct > 80] = 'high_vol'
    
    return regime
```

### Recommended approach

Use a combination of ADX (for trend) and volatility percentile (for volatility):

```python
def classify_regime_combined(df: pd.DataFrame) -> pd.Series:
    """Combined regime classification: trend × volatility."""
    # ... implementation combining ADX and ATR percentile ...
    # 4 states: trending_normal, trending_volatile, ranging_normal, ranging_volatile
    pass
```

---

## 3. Per-Regime Metrics

For each regime, compute:
- Number of trades
- Win rate
- Expectancy (R-multiple)
- Sharpe ratio
- Total PnL
- Max drawdown

```python
def compute_regime_metrics(trades: List[dict], regime_at_entry: pd.Series) -> dict:
    """Compute metrics per regime.
    
    Args:
        trades: list of trade dicts with 'pnl', 'r_multiple', 'entry_time'
        regime_at_entry: Series mapping timestamp to regime
    
    Returns:
        Dict: regime_name -> metrics
    """
    regime_metrics = {}
    
    for trade in trades:
        # Get regime at trade entry
        entry_time = trade.get('entry_time')
        regime = regime_at_entry.get(entry_time, 'unknown')
        
        if regime not in regime_metrics:
            regime_metrics[regime] = {
                'trades': [],
                'pnls': [],
                'rs': [],
            }
        
        regime_metrics[regime]['trades'].append(trade)
        regime_metrics[regime]['pnls'].append(trade.get('pnl', 0))
        regime_metrics[regime]['rs'].append(trade.get('r_multiple', 0))
    
    # Compute metrics per regime
    results = {}
    for regime, data in regime_metrics.items():
        pnls = data['pnls']
        rs = data['rs']
        
        n = len(pnls)
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p < 0]
        
        win_rate = len(wins) / n if n > 0 else 0
        total_pnl = sum(pnls)
        expectancy = np.mean(rs) if rs else 0
        
        # Sharpe (simplified)
        if len(pnls) > 1:
            mean_pnl = np.mean(pnls)
            std_pnl = np.std(pnls)
            sharpe = mean_pnl / std_pnl * np.sqrt(252) if std_pnl > 0 else 0  # annualized
        else:
            sharpe = 0
        
        # Max drawdown within this regime
        cumulative = np.cumsum(pnls)
        peak = np.maximum.accumulate(cumulative)
        dd = peak - cumulative
        max_dd = max(dd) if len(dd) > 0 else 0
        
        results[regime] = {
            'n_trades': n,
            'win_rate': float(win_rate),
            'expectancy_r': float(expectancy),
            'total_pnl': float(total_pnl),
            'sharpe': float(sharpe),
            'max_drawdown': float(max_dd),
            'avg_win': float(np.mean(wins)) if wins else 0,
            'avg_loss': float(np.mean(losses)) if losses else 0,
        }
    
    return results
```

---

## 4. The Regime Report

### Example output

```
=== REGIME-STRATIFIED BACKTEST REPORT ===

Regime          | Trades | Win Rate | Expectancy | Sharpe | Total PnL  | Max DD
----------------|--------|----------|------------|--------|------------|-------
trending_up     |    156 |    58.3% |     +0.45R |   2.10 |  +$3,200   |  $800
trending_down   |     89 |    52.8% |     +0.32R |   1.60 |  +$1,500   |  $600
range_bound     |    203 |    61.2% |     +0.18R |   1.20 |  +$1,800   |  $400
volatile        |     45 |    35.6% |     -0.25R |  -0.80 |  -$800     |  $1,200
transition      |     28 |    42.9% |     -0.10R |  -0.30 |  -$200     |  $300

=== ANALYSIS ===
Best regime: trending_up (Sharpe 2.10)
Worst regime: volatile (Sharpe -0.80)

WARNING: Strategy loses money in 'volatile' regime.
Recommendation: Add a volatility filter to skip trades when ATR percentile > 80.

Overall Sharpe: 1.45 (misleading — hides regime-specific failures)
```

### Pass criteria

- **No regime with Sharpe < -0.5** (catastrophic failure)
- **No regime with expectancy < -0.5R** (consistent losses)
- **Best/worst regime Sharpe ratio < 3x** (balanced performance)

If any criterion fails, the strategy needs regime filtering.

---

## 5. Strategy Adaptation

### When the strategy fails in a specific regime

**Option 1: Add a regime filter**

```python
def generate_signals_with_filter(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    """Strategy with regime filter — skip trades in failing regimes."""
    signals = original_strategy(df, params)
    
    # Compute regime
    regime = classify_regime_adx(df)
    
    # Filter out signals in failing regimes
    failing_regimes = params.get('failing_regimes', ['volatile'])
    
    for i in range(len(signals)):
        if regime.iloc[i] in failing_regimes:
            signals.iloc[i, signals.columns.get_loc('signal')] = 0  # no trade
    
    return signals
```

**Option 2: Use regime-specific parameters**

```python
def generate_signals_adaptive(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    """Strategy with regime-specific parameters."""
    regime = classify_regime_adx(df)
    
    signals = pd.DataFrame(index=df.index)
    signals['signal'] = 0
    
    for i in range(len(df)):
        current_regime = regime.iloc[i]
        regime_params = params.get(current_regime, params.get('default', {}))
        
        # Run strategy with regime-specific params
        # (simplified — in practice, would need to vectorize this)
        pass
    
    return signals
```

**Option 3: Use regime-specific strategies**

Different strategies for different regimes:
- Trending regime: trend-following strategy
- Ranging regime: mean-reversion strategy
- Volatile regime: stand aside

This is the most sophisticated approach and requires the `ai-trade-brain` skill's regime detection.

---

## 6. Python Implementation

```python
import numpy as np
import pandas as pd
from typing import List, Dict
from dataclasses import dataclass


@dataclass
class RegimeMetrics:
    """Metrics for a single regime."""
    regime: str
    n_trades: int
    win_rate: float
    expectancy_r: float
    sharpe: float
    total_pnl: float
    max_drawdown: float
    avg_win: float
    avg_loss: float


@dataclass
class RegimeStratifiedResult:
    """Complete regime-stratified backtest result."""
    regimes: Dict[str, RegimeMetrics]
    best_regime: str
    worst_regime: str
    best_worst_ratio: float
    has_failing_regime: bool
    failing_regimes: List[str]
    recommendation: str


def run_regime_stratified_backtest(trades: List[dict], 
                                     regime_series: pd.Series) -> RegimeStratifiedResult:
    """Run regime-stratified backtest.
    
    Args:
        trades: list of trade dicts with 'pnl', 'r_multiple', 'entry_time'
        regime_series: Series mapping timestamp to regime
    
    Returns:
        RegimeStratifiedResult with per-regime metrics
    """
    # Group trades by regime
    regime_groups = {}
    for trade in trades:
        entry_time = trade.get('entry_time')
        regime = regime_series.get(entry_time, 'unknown')
        
        if regime not in regime_groups:
            regime_groups[regime] = []
        regime_groups[regime].append(trade)
    
    # Compute metrics per regime
    regime_metrics = {}
    for regime, regime_trades in regime_groups.items():
        pnls = [t.get('pnl', 0) for t in regime_trades]
        rs = [t.get('r_multiple', 0) for t in regime_trades]
        
        n = len(pnls)
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p < 0]
        
        win_rate = len(wins) / n if n > 0 else 0
        expectancy = np.mean(rs) if rs else 0
        total_pnl = sum(pnls)
        
        if len(pnls) > 1:
            mean_pnl = np.mean(pnls)
            std_pnl = np.std(pnls)
            sharpe = mean_pnl / std_pnl * np.sqrt(252) if std_pnl > 0 else 0
        else:
            sharpe = 0
        
        # Max drawdown within regime
        cumulative = np.cumsum(pnls)
        peak = np.maximum.accumulate(cumulative)
        dd = peak - cumulative
        max_dd = float(max(dd)) if len(dd) > 0 else 0
        
        regime_metrics[regime] = RegimeMetrics(
            regime=regime,
            n_trades=n,
            win_rate=float(win_rate),
            expectancy_r=float(expectancy),
            sharpe=float(sharpe),
            total_pnl=float(total_pnl),
            max_drawdown=max_dd,
            avg_win=float(np.mean(wins)) if wins else 0,
            avg_loss=float(np.mean(losses)) if losses else 0,
        )
    
    # Find best and worst regimes
    sharpes = {r: m.sharpe for r, m in regime_metrics.items()}
    best_regime = max(sharpes, key=sharpes.get) if sharpes else 'none'
    worst_regime = min(sharpes, key=sharpes.get) if sharpes else 'none'
    
    best_sharpe = sharpes.get(best_regime, 0)
    worst_sharpe = sharpes.get(worst_regime, 0)
    
    best_worst_ratio = abs(best_sharpe / worst_sharpe) if worst_sharpe != 0 else float('inf')
    
    # Identify failing regimes
    failing_regimes = [
        r for r, m in regime_metrics.items()
        if m.sharpe < -0.5 or m.expectancy_r < -0.5
    ]
    
    has_failing = len(failing_regimes) > 0
    
    # Recommendation
    if has_failing:
        recommendation = (f"Strategy fails in: {', '.join(failing_regimes)}. "
                         f"Add regime filter to skip these conditions.")
    elif best_worst_ratio > 3:
        recommendation = (f"Performance is unbalanced (best/worst ratio = {best_worst_ratio:.1f}x). "
                         f"Strategy works well in {best_regime} but poorly in {worst_regime}.")
    else:
        recommendation = "Strategy performs acceptably across all regimes."
    
    return RegimeStratifiedResult(
        regimes=regime_metrics,
        best_regime=best_regime,
        worst_regime=worst_regime,
        best_worst_ratio=float(best_worst_ratio),
        has_failing_regime=has_failing,
        failing_regimes=failing_regimes,
        recommendation=recommendation,
    )
```

---

## Final notes

Regime-stratified backtesting reveals what aggregate metrics hide: a strategy that works in some conditions but fails in others. Without regime analysis, you'll deploy a strategy that looks profitable but loses money in 30-40% of market conditions.

The next file (`references/07-parameter-stability.md`) covers parameter stability analysis — detecting whether your strategy's parameters are robust or curve-fit.
