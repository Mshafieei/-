# 06 — Risk-Based Indicators

This file covers indicators for risk management and position sizing. These indicators do not predict price direction — they help the trader size positions correctly, manage drawdowns, and adapt to changing system performance.

## Table of Contents

1. Classical Risk Indicators — Reframed
2. Novel Indicator: Adaptive Risk Allocator (ARA)
3. Novel Indicator: Correlation-Adjusted Position Size (CAPS)
4. Novel Indicator: Drawdown Recovery Probability (DRP)
5. Strategy Integration Patterns

---

## 1. Classical Risk Indicators — Reframed

### ATR (Average True Range)

**Math:**
```
TR_t = max(high_t - low_t, |high_t - close_{t-1}|, |low_t - close_{t-1}|)
ATR_t = EMA(TR, n)_t   # n typically 14
```

**Use in risk management:** ATR sets stop-loss distance (e.g., stop = entry - 2 × ATR for longs). It is volatility-adaptive: wider stops in volatile markets, tighter stops in calm markets.

### Kelly Fraction (rolling)

**Math:**
```
Rolling Kelly = win_rate(window) - loss_rate(window) / payoff_ratio(window)
```

**Use:** Dynamically adjust position size based on recent system performance. When rolling Kelly rises, increase size; when it falls, reduce size.

---

## 2. Novel Indicator: Adaptive Risk Allocator (ARA)

### Mathematical Definition

```
Inputs:
  trade_history (list of PnLs in R-multiples)
  base_risk_pct = 1.0 (e.g., 1% of account per trade)
  window = 30 (rolling window for performance metrics)
  max_risk_mult = 1.5 (max multiplier on base risk)
  min_risk_mult = 0.5 (min multiplier on base risk)

Computation:
  win_rate_t = wins(window) / total_trades(window)
  avg_win_t = mean(positive R-multiples in window)
  avg_loss_t = mean(abs(negative R-multiples in window))
  
  # Kelly fraction (capped)
  if avg_loss_t > 0:
    kelly = win_rate_t - (1 - win_rate_t) / (avg_win_t / avg_loss_t)
  else:
    kelly = 0
  
  # Map Kelly to risk multiplier
  # Kelly = 0.25 (typical good system) → multiplier = 1.0 (use base risk)
  # Kelly = 0.10 (mediocre) → multiplier = 0.5 (cut risk)
  # Kelly = 0.40 (excellent) → multiplier = 1.5 (max boost)
  
  raw_mult = kelly / 0.25   # normalize to base
  
  # Apply drawdown penalty: if account is in drawdown, reduce risk further
  current_equity = sum(pnl)
  peak_equity = max(cumsum(pnl))
  drawdown_pct = (peak_equity - current_equity) / peak_equity if peak_equity > 0 else 0
  
  drawdown_mult = max(0, 1 - 2 * drawdown_pct)   # at 50% drawdown, multiplier = 0
  
  # Final multiplier
  risk_mult = clip(raw_mult * drawdown_mult, min_risk_mult, max_risk_mult)
  
  ARA_risk_pct_t = base_risk_pct * risk_mult

Outputs:
  ARA_risk_pct: the risk percentage to use on the next trade
  risk_mult: the multiplier (for diagnostic)
  kelly: the underlying Kelly fraction
  drawdown_mult: the drawdown penalty
```

### Novelty Justification

Standard position sizing uses a fixed risk per trade. ARA adapts the risk based on two factors: (1) recent system performance (rolling Kelly), and (2) current drawdown (drawdown penalty). The composition of Kelly with drawdown-based de-risking is the novelty. ARA is to position sizing what a thermostat is to temperature — it self-adjusts.

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_ara(
    pnls: list,  # list of R-multiples
    base_risk_pct: float = 1.0,
    window: int = 30,
    max_risk_mult: float = 1.5,
    min_risk_mult: float = 0.5,
) -> dict:
    """Compute Adaptive Risk Allocator for the next trade."""
    if len(pnls) < 5:
        return {
            'ara_risk_pct': base_risk_pct,
            'risk_mult': 1.0,
            'kelly': 0,
            'drawdown_mult': 1.0,
            'reason': 'insufficient_history',
        }
    
    # Rolling window
    recent = pnls[-window:]
    wins = [p for p in recent if p > 0]
    losses = [abs(p) for p in recent if p < 0]
    
    if not wins or not losses:
        return {
            'ara_risk_pct': base_risk_pct * min_risk_mult,
            'risk_mult': min_risk_mult,
            'kelly': 0,
            'drawdown_mult': 1.0,
            'reason': 'no_wins_or_losses',
        }
    
    win_rate = len(wins) / len(recent)
    avg_win = np.mean(wins)
    avg_loss = np.mean(losses)
    
    # Kelly
    payoff = avg_win / avg_loss
    kelly = win_rate - (1 - win_rate) / payoff if payoff > 0 else 0
    
    # Raw multiplier (normalize to 0.25 Kelly = multiplier 1.0)
    raw_mult = kelly / 0.25
    
    # Drawdown penalty
    cumulative = np.cumsum(pnls)
    peak = np.max(cumulative)
    current = cumulative[-1]
    drawdown_pct = (peak - current) / peak if peak > 0 else 0
    drawdown_mult = max(0, 1 - 2 * drawdown_pct)
    
    # Final multiplier
    risk_mult = np.clip(raw_mult * drawdown_mult, min_risk_mult, max_risk_mult)
    
    return {
        'ara_risk_pct': base_risk_pct * risk_mult,
        'risk_mult': float(risk_mult),
        'kelly': float(kelly),
        'win_rate': float(win_rate),
        'payoff': float(payoff),
        'drawdown_pct': float(drawdown_pct),
        'drawdown_mult': float(drawdown_mult),
        'reason': 'ok',
    }
```

### Interpretation Guide

- **ARA risk multiplier > 1.0**: System is performing well. Increase position size up to the cap.
- **ARA risk multiplier < 1.0**: System is underperforming or in drawdown. Reduce position size.
- **ARA = min_risk_mult**: Severe drawdown or negative Kelly. Cut risk to minimum.

---

## 3. Novel Indicator: Correlation-Adjusted Position Size (CAPS)

### Mathematical Definition

```
Inputs:
  target_risk_pct = 1.0 (total portfolio risk)
  positions (list of {symbol, entry, stop, risk_per_trade_pct})
  correlation_matrix (NxN matrix of correlations between asset returns)

Computation:
  # Step 1: Compute naive risk per position
  for each position i:
    naive_risk_i = position_risk_pct_i  # e.g., 1% each
  
  # Step 2: Compute portfolio risk with correlation
  # Portfolio variance = sum(w_i^2 * var_i) + 2 * sum(w_i * w_j * cov_ij)
  # Where w_i = risk_i (since we are sizing by risk)
  
  # For N correlated positions, effective risk ≈ sqrt(N * avg_risk^2 * (1 + (N-1) * avg_correlation))
  
  avg_corr = mean of pairwise correlations
  N = number of positions
  avg_risk = mean(naive_risk_i)
  
  effective_risk = sqrt(N * avg_risk^2 * (1 + (N-1) * avg_corr))
  
  # Step 3: Scale down so effective_risk = target_risk_pct
  scaling_factor = target_risk_pct / effective_risk
  
  # Step 4: Adjusted risk per position
  for each position i:
    adjusted_risk_i = naive_risk_i * scaling_factor
  
  # If positions have different individual risk levels, weight proportionally
  # (Higher-quality setups get more risk budget)

Outputs:
  adjusted_risk_per_position: list of risk percentages after correlation adjustment
  portfolio_effective_risk: the total portfolio risk
  scaling_factor: the multiplier applied
```

### Novelty Justification

Standard position sizing treats each position as independent. CAPS adjusts for the correlation between positions — recognizing that 3 correlated longs are essentially one large long. The composition is: per-position risk × correlation matrix × portfolio risk target. This is standard portfolio theory (Markowitz) applied to per-trade risk sizing.

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_caps(
    positions: list,  # list of dicts: {symbol, risk_pct}
    correlation_matrix: pd.DataFrame,  # symbol x symbol
    target_portfolio_risk_pct: float = 1.0,
) -> dict:
    """Compute Correlation-Adjusted Position Size."""
    if not positions:
        return {'adjusted_risks': [], 'portfolio_risk': 0, 'scaling_factor': 1.0}
    
    symbols = [p['symbol'] for p in positions]
    risks = np.array([p['risk_pct'] for p in positions])
    
    # Subset correlation matrix to the symbols we have positions in
    try:
        corr_sub = correlation_matrix.loc[symbols, symbols].values
    except KeyError:
        # If some symbols not in matrix, assume average correlation of 0.7
        n = len(symbols)
        corr_sub = np.full((n, n), 0.7)
        np.fill_diagonal(corr_sub, 1.0)
    
    # Portfolio variance
    # Var = sum(w_i^2 * var_i) + 2 * sum(w_i * w_j * cov_ij)
    # With risk as weight and unit variance (since we're working with %):
    cov_matrix = corr_sub  # treating variance as 1 for simplicity (risk already captures it)
    
    portfolio_variance = float(risks @ cov_matrix @ risks)
    portfolio_risk = np.sqrt(portfolio_variance)
    
    # Scaling factor
    scaling = target_portfolio_risk_pct / portfolio_risk if portfolio_risk > 0 else 1.0
    
    # Adjusted risks
    adjusted_risks = risks * scaling
    
    return {
        'adjusted_risks': [
            {'symbol': sym, 'original_risk_pct': float(r), 'adjusted_risk_pct': float(ar)}
            for sym, r, ar in zip(symbols, risks, adjusted_risks)
        ],
        'portfolio_risk': float(portfolio_risk),
        'target_portfolio_risk': target_portfolio_risk_pct,
        'scaling_factor': float(scaling),
        'avg_correlation': float(np.mean(corr_sub[np.triu_indices_from(corr_sub, k=1)])),
    }
```

### Interpretation Guide

- **Scaling factor < 1.0**: Positions are highly correlated. Reduce each position's risk to keep total portfolio risk at target.
- **Scaling factor > 1.0**: Positions are uncorrelated or negatively correlated. You can size up.
- **Avg correlation > 0.7**: You are essentially trading one position (e.g., BTC + ETH + SOL longs). Treat as a single position for risk purposes.

---

## 4. Novel Indicator: Drawdown Recovery Probability (DRP)

### Mathematical Definition

```
Inputs:
  trade_history (list of R-multiples)
  current_drawdown (in % of account)
  target_recovery_window = 100 (number of trades to estimate recovery probability)
  n_simulations = 10000 (Monte Carlo iterations)

Computation:
  # Step 1: Estimate system parameters from history
  win_rate = wins(history) / len(history)
  avg_win = mean(positive R-multiples)
  avg_loss = mean(abs(negative R-multiples))
  
  # Step 2: Monte Carlo simulation
  # For each simulation:
  #   - Generate N trades (target_recovery_window) using the estimated parameters
  #   - Start from current drawdown level
  #   - Track whether drawdown is recovered (account reaches new high) within N trades
  
  recoveries = 0
  for sim in range(n_simulations):
    equity = current_equity
    peak = current_equity
    original_peak = current_equity * (1 + current_drawdown)  # the peak we need to recover to
    
    for trade in range(target_recovery_window):
      # Simulate one trade
      if random() < win_rate:
        equity += avg_win * current_risk_per_trade
      else:
        equity -= avg_loss * current_risk_per_trade
      
      if equity >= original_peak:
        recoveries += 1
        break
  
  DRP = recoveries / n_simulations

Outputs:
  DRP: probability (0 to 1) of recovering from current drawdown within target_recovery_window trades
  expected_recovery_trades: median number of trades to recover
```

### Novelty Justification

Standard drawdown analysis reports current drawdown as a number. DRP estimates the *probability of recovery* given the system's historical parameters. This is a Monte Carlo forward projection — composition of historical statistics with simulation. The output is actionable: if DRP is low, the trader should consider stopping or reducing risk.

### Python Implementation

```python
import numpy as np
import random

def compute_drp(
    pnls: list,  # list of R-multiples
    current_drawdown_pct: float,  # e.g., 0.15 for 15% drawdown
    risk_per_trade_pct: float = 1.0,
    target_recovery_window: int = 100,
    n_simulations: int = 10000,
    seed: int = 42,
) -> dict:
    """Compute Drawdown Recovery Probability via Monte Carlo."""
    random.seed(seed)
    np.random.seed(seed)
    
    if len(pnls) < 10:
        return {
            'drp': 0.5,
            'reason': 'insufficient_history',
        }
    
    # Estimate parameters
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    
    if not wins or not losses:
        return {
            'drp': 0.0 if not wins else 1.0,
            'reason': 'no_wins_or_losses',
        }
    
    win_rate = len(wins) / len(pnls)
    avg_win = np.mean(wins)
    avg_loss = abs(np.mean(losses))
    
    # Monte Carlo
    current_equity = 1.0  # normalized
    peak_equity = current_equity / (1 - current_drawdown_pct) if current_drawdown_pct < 1 else 2.0
    
    recoveries = 0
    recovery_trades = []
    
    for _ in range(n_simulations):
        equity = current_equity
        recovered = False
        
        for trade in range(target_recovery_window):
            # Simulate trade (R-multiple × risk per trade × equity)
            if random.random() < win_rate:
                equity *= (1 + avg_win * risk_per_trade_pct / 100)
            else:
                equity *= (1 - avg_loss * risk_per_trade_pct / 100)
            
            if equity >= peak_equity:
                recoveries += 1
                recovery_trades.append(trade + 1)
                recovered = True
                break
        
        if not recovered:
            recovery_trades.append(target_recovery_window + 1)
    
    drp = recoveries / n_simulations
    median_recovery = np.median(recovery_trades) if recovery_trades else target_recovery_window
    
    return {
        'drp': float(drp),
        'win_rate': float(win_rate),
        'avg_win': float(avg_win),
        'avg_loss': float(avg_loss),
        'current_drawdown_pct': float(current_drawdown_pct),
        'median_recovery_trades': int(median_recovery),
        'n_simulations': n_simulations,
    }
```

### Interpretation Guide

- **DRP > 0.8**: High probability of recovery. Continue trading at normal risk.
- **DRP 0.5–0.8**: Moderate recovery probability. Consider reducing risk by 25-50%.
- **DRP < 0.5**: Low recovery probability. Stop trading or significantly reduce risk.
- **DRP < 0.2**: System may be broken. Stop trading and re-evaluate.

---

## 5. Strategy Integration Patterns

### Pattern 1: ARA + CAPS combined

Use ARA to determine the base risk per trade, then CAPS to adjust for correlation across multiple open positions:

```
1. Compute ARA risk multiplier based on rolling Kelly and drawdown
2. Apply ARA multiplier to base risk: risk_pct = base_risk × ARA_mult
3. For each open position, compute CAPS-adjusted risk
4. Total portfolio risk = target (e.g., 5%)
```

### Pattern 2: DRP as a kill switch

If DRP < 0.3, stop trading for a week. Re-evaluate. The DRP is a forward-looking risk indicator that complements the backward-looking drawdown number.

### Pattern 3: ARA during drawdowns

When the account is in drawdown, ARA automatically reduces risk (via the drawdown penalty). This implements the "trade smaller when losing" rule that is hard to enforce manually.

---

## Final notes

The three novel risk indicators (ARA, CAPS, DRP) demonstrate different applications of risk management:

- **ARA**: adaptive position sizing based on system performance
- **CAPS**: portfolio-aware position sizing using correlation
- **DRP**: forward-looking drawdown recovery estimation via Monte Carlo

These are not directional indicators — they help the trader size and manage positions correctly regardless of market direction. They are the risk management complement to the directional indicators in the other reference files.

The next file (`references/07-ml-math-indicators.md`) covers the most mathematically advanced indicators — those using Fourier transforms, wavelets, hidden Markov models, and other techniques from signal processing and machine learning.
