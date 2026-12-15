# 03 — Advanced Metrics: Beyond Simple Return

This file covers the performance metrics that should be computed on the net PnL (after all costs). A strategy with 50% return and 50% drawdown is worse than a strategy with 20% return and 5% drawdown. Metrics matter.

## Table of Contents

1. Return Metrics
2. Risk Metrics
3. Trade Metrics
4. Distribution Metrics
5. Monte Carlo Risk-of-Ruin
6. Walk-Forward Metrics
7. Regime-Stratified Metrics
8. Metric Thresholds

---

## 1. Return Metrics

### Total Return

```
total_return = (final_equity - initial_equity) / initial_equity × 100
```

Simple but insufficient. A 50% return over 10 years is bad; over 1 month is suspicious.

### CAGR (Compound Annual Growth Rate)

```
CAGR = (final_equity / initial_equity)^(1/years) - 1

For sub-1-year backtests, annualize:
CAGR = ((final_equity / initial_equity)^(365/days) - 1) × 100
```

**Interpretation:**
- < 10%: Below market average (just buy index)
- 10-20%: Decent
- 20-50%: Good
- 50-100%: Excellent (or overfit — check WFA)
- > 100%: Suspicious (almost certainly overfit)

### Monthly Return Distribution

```python
def monthly_returns(equity_curve: pd.Series) -> pd.Series:
    """Compute monthly returns from equity curve."""
    monthly = equity_curve.resample('M').last()
    return monthly.pct_change().dropna()
```

**Healthy distribution:**
- Mean > 0
- Median > 0
- Most months positive (60%+)
- Worst month > -10%

---

## 2. Risk Metrics

### Volatility (Annualized)

```
daily_returns = equity_curve.pct_change().dropna()
daily_vol = daily_returns.std()
annualized_vol = daily_vol × sqrt(365)  # crypto trades 365 days/year
```

**Interpretation:**
- < 20%: Low vol (conservative strategy)
- 20-50%: Moderate vol
- > 50%: High vol (aggressive or risky)

### Sharpe Ratio

```
Sharpe = (mean_return - risk_free_rate) / std_return × sqrt(periods_per_year)

For crypto (no risk-free rate, 365 days/year):
Sharpe = (mean_daily_return / daily_std) × sqrt(365)
```

**Interpretation:**
- < 0: Losing strategy
- 0 to 0.5: Poor
- 0.5 to 1.0: Acceptable
- 1.0 to 2.0: Good
- 2.0 to 3.0: Excellent
- > 3.0: Suspicious (likely overfit)

### Sortino Ratio

```
Sortino = (mean_return - risk_free_rate) / downside_std × sqrt(periods_per_year)

Where downside_std = std of negative returns only
```

**Why Sortino > Sharpe:** Sortino penalizes only downside volatility. A strategy with upside volatility (good) but no downside volatility is better than Sharpe suggests.

**Interpretation:** Same thresholds as Sharpe, but typically 1.5-2x higher.

### Maximum Drawdown (MDD)

```
cumulative = (1 + returns).cumprod()
peak = cumulative.expanding().max()
drawdown = (cumulative - peak) / peak
MDD = drawdown.min() × 100  # as percentage
```

**Interpretation:**
- < 10%: Excellent
- 10-20%: Good
- 20-30%: Acceptable
- 30-50%: Risky
- > 50%: Dangerous (one bad period wipes out half the account)

### Calmar Ratio

```
Calmar = CAGR / |MDD|
```

**Interpretation:**
- < 0.5: Poor
- 0.5-1.0: Acceptable
- 1.0-3.0: Good
- > 3.0: Excellent

---

## 3. Trade Metrics

### Win Rate

```
win_rate = (number of winning trades) / (total trades) × 100
```

**Interpretation depends on strategy type:**
- Trend-following: 30-45% is normal (high payoff, low win rate)
- Mean-reversion: 55-70% is normal (low payoff, high win rate)
- Scalping: 50-60% is normal

### Profit Factor

```
profit_factor = gross_profit / gross_loss

Where:
  gross_profit = sum of all winning trades' PnL
  gross_loss = |sum of all losing trades' PnL|
```

**Interpretation:**
- < 1.0: Losing strategy
- 1.0-1.2: Marginal
- 1.2-1.5: Decent
- 1.5-2.0: Good
- > 2.0: Excellent (or overfit)

### Expectancy (R-multiple)

```
R = (exit_price - entry_price) / (entry_price - stop_price)  [for LONG]
R = (entry_price - exit_price) / (stop_price - entry_price)  [for SHORT]

Expectancy = mean(R) across all trades
```

**Interpretation:**
- < 0: Losing strategy
- 0 to 0.1: Marginal
- 0.1-0.3: Decent
- 0.3-0.5: Good
- > 0.5: Excellent

### Average Win / Average Loss (Payoff Ratio)

```
payoff_ratio = avg_win / |avg_loss|
```

**Interpretation:**
- < 1.0: Win less than you lose (need high win rate)
- 1.0-2.0: Balanced
- > 2.0: Win more than you lose (can afford low win rate)

### The Win-Rate / Payoff Matrix

| Win Rate | Payoff | Strategy Type |
|---|---|---|
| 30% | 3:1 | Trend-following |
| 40% | 2:1 | Swing trading |
| 50% | 1.5:1 | Day trading |
| 60% | 1:1 | Scalping |
| 70% | 0.5:1 | Market making |

Any combination with positive expectancy is valid.

---

## 4. Distribution Metrics

### Skewness

```
skewness = E[(X - mean)^3] / std^3
```

**Interpretation:**
- Negative skew: Large losses, small wins (trend-following typical)
- Positive skew: Large wins, small losses (mean-reversion typical)
- Near zero: Symmetric distribution

### Kurtosis

```
kurtosis = E[(X - mean)^4] / std^4 - 3  # excess kurtosis
```

**Interpretation:**
- High kurtosis (> 3): Fat tails — extreme outcomes more likely than normal distribution suggests
- Low kurtosis (< 0): Thin tails — fewer extreme outcomes

**Trading implication:** High kurtosis means your backtest underestimates the probability of large losses. Add a safety margin.

### Value at Risk (VaR)

```
VaR_95 = percentile(returns, 5)  # 5th percentile of returns
VaR_99 = percentile(returns, 1)  # 1st percentile

# For dollar VaR:
VaR_95_dollars = equity × |percentile(returns, 5)|
```

**Interpretation:** "There is a 5% chance of losing more than VaR_95 in a single day."

### Conditional VaR (CVaR / Expected Shortfall)

```
CVaR_95 = mean(returns[returns <= VaR_95])
```

**Interpretation:** "Given that you lose more than VaR_95, the average loss is CVaR_95."

**Why CVaR > VaR:** VaR tells you the threshold; CVaR tells you the average beyond the threshold. CVaR is a better risk measure for fat-tailed distributions.

---

## 5. Monte Carlo Risk-of-Ruin

This is covered in detail in `references/05-monte-carlo-and-cv.md`. Summary:

### What it measures

By reshuffling the order of trades 10,000 times, we estimate:
- **Probability of doubling** the account within N trades
- **Probability of ruin** (50% drawdown) within N trades
- **Distribution of final equity** (5th, 50th, 95th percentile)

### Key metrics

```
P_doubling = (number of simulations where final_equity >= 2 × initial) / N_simulations
P_ruin_50 = (number of simulations where max_drawdown >= 50%) / N_simulations
P_ruin_90 = (number of simulations where max_drawdown >= 90%) / N_simulations

median_final_equity = percentile(final_equities, 50)
p5_final_equity = percentile(final_equities, 5)   # unlucky case
p95_final_equity = percentile(final_equities, 95) # lucky case
```

### Interpretation

- **P_doubling > 80%:** Strong strategy
- **P_doubling 50-80%:** Decent strategy
- **P_doubling < 50%:** Weak strategy

- **P_ruin_50 < 2%:** Safe
- **P_ruin_50 2-10%:** Risky
- **P_ruin_50 > 10%:** Dangerous

---

## 6. Walk-Forward Metrics

This is covered in detail in `references/04-walk-forward-analysis.md`. Summary:

### Out-of-Sample Sharpe

The Sharpe ratio computed on out-of-sample (test) windows only. This is the "honest" Sharpe — it reflects performance on data the strategy has never seen.

### Robustness Score

```
robustness_score = out_of_sample_sharpe / in_sample_sharpe
```

**Interpretation:**
- > 0.8: Highly robust
- 0.5-0.8: Moderately robust
- 0.3-0.5: Weakly robust (some overfit)
- < 0.3: Not robust (significantly overfit)

### Parameter Stability Score

```
For each parameter p, vary by ±10% and ±20%:
  performance_change = |sharpe(p_variation) - sharpe(p_default)| / |sharpe(p_default)|

stability_score = 1 - mean(performance_changes)
```

**Interpretation:**
- > 0.8: Highly stable
- 0.5-0.8: Moderately stable
- < 0.5: Unstable (likely overfit)

---

## 7. Regime-Stratified Metrics

This is covered in detail in `references/06-regime-stratified-backtest.md`. Summary:

### Per-Regime Sharpe

Compute Sharpe separately for each market regime:
- Trending up
- Trending down
- Range-bound
- Volatile
- Transition

### Pass criteria

- No regime has Sharpe < 0 (all regimes should be profitable)
- No regime has expectancy < -0.5R (no regime should be catastrophically bad)
- Best regime Sharpe / worst regime Sharpe < 3x (performance should be balanced)

---

## 8. Metric Thresholds

### The "Go Live" Checklist

A strategy is ready for forward testing when ALL of these pass:

| Metric | Threshold | Why |
|---|---|---|
| Total Return (net) | > 0% | Must be profitable after costs |
| CAGR | > 15% | Must beat simple buy-and-hold |
| Sharpe Ratio | > 1.0 | Must have good risk-adjusted return |
| Sortino Ratio | > 1.5 | Must have good downside-adjusted return |
| Max Drawdown | < 25% | Must survive worst period |
| Calmar Ratio | > 0.5 | CAGR must justify drawdown |
| Profit Factor | > 1.3 | Winners must outweigh losers |
| Expectancy | > 0.1R | Must have positive edge per trade |
| Walk-Forward Robustness | > 0.5 | Must not be overfit |
| Monte Carlo P(ruin 50%) | < 5% | Must not risk blowing up |
| Regime Sharpe (worst) | > 0 | Must work in all regimes |
| Parameter Stability | > 0.5 | Must not be curve-fit |

If any metric fails, the strategy needs improvement before forward testing.

### The "Red Flags" Checklist

Any of these is a warning sign:

- Sharpe > 3.0 (likely overfit)
- Max drawdown > 50% (too risky)
- Profit factor > 3.0 (likely overfit)
- Win rate > 80% (likely overfit or unrealistic)
- Walk-forward robustness < 0.3 (significantly overfit)
- Monte Carlo P(ruin 50%) > 10% (dangerous)
- Parameter stability < 0.3 (curve-fit)
- Any regime with Sharpe < -0.5 (catastrophic in that regime)

---

## 9. Python Implementation

```python
import numpy as np
import pandas as pd
from scipy import stats
from dataclasses import dataclass
from typing import List, Dict


@dataclass
class PerformanceMetrics:
    """Complete performance metrics."""
    # Return metrics
    total_return_pct: float
    cagr_pct: float
    
    # Risk metrics
    volatility_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown_pct: float
    calmar_ratio: float
    
    # Trade metrics
    n_trades: int
    win_rate: float
    profit_factor: float
    expectancy_r: float
    avg_win_r: float
    avg_loss_r: float
    payoff_ratio: float
    
    # Distribution metrics
    skewness: float
    kurtosis: float
    var_95: float
    cvar_95: float


def compute_metrics(equity_curve: pd.Series, trades: List[dict],
                    initial_capital: float, periods_per_year: int = 365) -> PerformanceMetrics:
    """Compute all performance metrics.
    
    Args:
        equity_curve: Series of equity values over time
        trades: List of trade dicts with 'pnl' and 'r_multiple' keys
        initial_capital: starting capital
        periods_per_year: 365 for crypto (24/7), 252 for traditional
    """
    # Returns
    returns = equity_curve.pct_change().dropna()
    
    # Return metrics
    total_return = (equity_curve.iloc[-1] - initial_capital) / initial_capital
    n_periods = len(equity_curve)
    years = n_periods / periods_per_year
    cagr = (equity_curve.iloc[-1] / initial_capital) ** (1 / years) - 1 if years > 0 else 0
    
    # Risk metrics
    vol = returns.std() * np.sqrt(periods_per_year)
    sharpe = (returns.mean() / returns.std() * np.sqrt(periods_per_year)) if returns.std() > 0 else 0
    
    downside_returns = returns[returns < 0]
    downside_std = downside_returns.std() if len(downside_returns) > 0 else 0
    sortino = (returns.mean() / downside_std * np.sqrt(periods_per_year)) if downside_std > 0 else 0
    
    # Max drawdown
    peak = equity_curve.expanding().max()
    drawdown = (equity_curve - peak) / peak
    max_dd = drawdown.min()
    
    calmar = cagr / abs(max_dd) if max_dd != 0 else 0
    
    # Trade metrics
    n_trades = len(trades)
    if n_trades == 0:
        return PerformanceMetrics(
            total_return_pct=total_return * 100,
            cagr_pct=cagr * 100,
            volatility_pct=vol * 100,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            max_drawdown_pct=max_dd * 100,
            calmar_ratio=calmar,
            n_trades=0,
            win_rate=0, profit_factor=0, expectancy_r=0,
            avg_win_r=0, avg_loss_r=0, payoff_ratio=0,
            skewness=0, kurtosis=0, var_95=0, cvar_95=0,
        )
    
    wins = [t for t in trades if t.get('pnl', 0) > 0]
    losses = [t for t in trades if t.get('pnl', 0) < 0]
    
    win_rate = len(wins) / n_trades
    gross_profit = sum(t['pnl'] for t in wins)
    gross_loss = abs(sum(t['pnl'] for t in losses))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
    
    rs = [t.get('r_multiple', 0) for t in trades]
    win_rs = [r for r in rs if r > 0]
    loss_rs = [r for r in rs if r < 0]
    
    expectancy = np.mean(rs)
    avg_win_r = np.mean(win_rs) if win_rs else 0
    avg_loss_r = np.mean(loss_rs) if loss_rs else 0
    payoff = avg_win_r / abs(avg_loss_r) if avg_loss_r != 0 else 0
    
    # Distribution metrics
    skewness = stats.skew(returns) if len(returns) > 2 else 0
    kurtosis = stats.kurtosis(returns) if len(returns) > 3 else 0
    
    var_95 = np.percentile(returns, 5) if len(returns) > 0 else 0
    cvar_95 = returns[returns <= var_95].mean() if len(returns[returns <= var_95]) > 0 else var_95
    
    return PerformanceMetrics(
        total_return_pct=total_return * 100,
        cagr_pct=cagr * 100,
        volatility_pct=vol * 100,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        max_drawdown_pct=max_dd * 100,
        calmar_ratio=calmar,
        n_trades=n_trades,
        win_rate=win_rate,
        profit_factor=profit_factor if profit_factor != float('inf') else 999.0,
        expectancy_r=expectancy,
        avg_win_r=avg_win_r,
        avg_loss_r=avg_loss_r,
        payoff_ratio=payoff,
        skewness=skewness,
        kurtosis=kurtosis,
        var_95=var_95,
        cvar_95=cvar_95,
    )


def check_go_live_checklist(metrics: PerformanceMetrics,
                            walk_forward_robustness: float,
                            monte_carlo_p_ruin: float,
                            worst_regime_sharpe: float,
                            parameter_stability: float) -> Dict[str, bool]:
    """Check the 'Go Live' checklist."""
    checks = {
        'positive_return': metrics.total_return_pct > 0,
        'cagr_above_15': metrics.cagr_pct > 15,
        'sharpe_above_1': metrics.sharpe_ratio > 1.0,
        'sortino_above_1.5': metrics.sortino_ratio > 1.5,
        'max_dd_below_25': metrics.max_drawdown_pct < 25,
        'calmar_above_0.5': metrics.calmar_ratio > 0.5,
        'profit_factor_above_1.3': metrics.profit_factor > 1.3,
        'expectancy_above_0.1': metrics.expectancy_r > 0.1,
        'walk_forward_robust': walk_forward_robustness > 0.5,
        'monte_carlo_safe': monte_carlo_p_ruin < 0.05,
        'all_regimes_profitable': worst_regime_sharpe > 0,
        'parameters_stable': parameter_stability > 0.5,
    }
    
    checks['all_passed'] = all(checks.values())
    return checks
```

---

## Final notes

Metrics are the lens through which you evaluate a strategy. Without comprehensive metrics, you're flying blind. The "Go Live" checklist is the gate — if any metric fails, the strategy is not ready for live trading.

The next file (`references/04-walk-forward-analysis.md`) covers the most important validation method: walk-forward analysis.
