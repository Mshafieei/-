# 04 — Position Sizing Models: From Probability to Risk

This file covers how to convert a model's prediction probability into a position size. The core insight: **a high-probability prediction with a small edge deserves a different size than a moderate-probability prediction with a large edge.** Position sizing is the bridge between the model's output and the actual capital at risk.

## Table of Contents

1. Confidence-Based Sizing
2. Kelly Criterion Adapted for ML
3. Fractional Kelly with Model Uncertainty
4. Drawdown-Aware Sizing
5. Correlation-Aware Sizing
6. Volatility-Regime-Aware Sizing
7. Online Learning of Optimal Sizing

---

## 1. Confidence-Based Sizing

The simplest approach: map the model's probability to a risk percentage using a function.

### Linear mapping

```python
def linear_sizing(probability, min_prob=0.5, max_prob=0.8, 
                  min_risk=0.5, max_risk=2.0):
    """Linear mapping from probability to risk %.
    
    probability < min_prob: no trade (0%)
    probability = min_prob: min_risk
    probability = max_prob: max_risk
    probability > max_prob: capped at max_risk
    """
    if probability < min_prob:
        return 0.0
    
    if probability >= max_prob:
        return max_risk
    
    # Linear interpolation
    t = (probability - min_prob) / (max_prob - min_prob)
    return min_risk + t * (max_risk - min_risk)
```

### Sigmoid mapping (smoother)

```python
import numpy as np

def sigmoid_sizing(probability, k=10, midpoint=0.6, 
                   min_risk=0.5, max_risk=2.0):
    """Sigmoid mapping — smooth transition from min to max risk."""
    if probability < 0.5:
        return 0.0
    
    t = 1 / (1 + np.exp(-k * (probability - midpoint)))
    # Normalize to [0, 1] range
    t_min = 1 / (1 + np.exp(-k * (0.5 - midpoint)))
    t_max = 1 / (1 + np.exp(-k * (1.0 - midpoint)))
    t_normalized = (t - t_min) / (t_max - t_min)
    
    return min_risk + t_normalized * (max_risk - min_risk)
```

### Step function (conservative)

```python
def step_sizing(probability):
    """Step function — conservative thresholds.
    
    Returns risk % based on probability buckets.
    """
    if probability < 0.55:
        return 0.0  # no trade
    elif probability < 0.65:
        return 0.5  # low conviction
    elif probability < 0.75:
        return 1.0  # standard
    elif probability < 0.85:
        return 1.5  # high conviction
    else:
        return 2.0  # max conviction
```

**Recommendation:** Start with the step function — it is conservative, interpretable, and easy to debug. Move to sigmoid after you have validated the model's calibration.

---

## 2. Kelly Criterion Adapted for ML

The Kelly criterion computes the optimal bet size for long-run growth given known edge. For ML, we adapt it: use the model's predicted probability as the "edge."

### Standard Kelly

```
f* = p - q/b = p - (1-p)/b

Where:
  f* = fraction of capital to bet
  p = probability of winning
  q = 1 - p
  b = payoff ratio (win_amount / loss_amount)
```

### ML-adapted Kelly

```python
def ml_kelly(probability, payoff_ratio, base_risk=0.01):
    """Compute Kelly-optimal risk for ML predictions.
    
    Args:
        probability: model's predicted probability of winning
        payoff_ratio: expected avg_win / avg_loss
        base_risk: base risk % (Kelly fraction × account)
    
    Returns:
        Kelly fraction (0 to 1)
    """
    p = probability
    q = 1 - p
    
    if payoff_ratio <= 0:
        return 0.0
    
    kelly = p - (q / payoff_ratio)
    
    # Kelly can be negative (don't bet)
    if kelly < 0:
        return 0.0
    
    return kelly


def apply_kelly_sizing(probability, payoff_ratio, account_equity, max_risk_pct=2.0):
    """Apply Kelly criterion with safety caps."""
    kelly_fraction = ml_kelly(probability, payoff_ratio)
    
    # Convert to risk %
    risk_pct = kelly_fraction * 100
    
    # Cap at max
    risk_pct = min(risk_pct, max_risk_pct)
    
    # Compute dollar risk
    risk_dollars = account_equity * risk_pct / 100
    
    return {
        'risk_pct': risk_pct,
        'risk_dollars': risk_dollars,
        'kelly_fraction': kelly_fraction,
        'capped': kelly_fraction * 100 > max_risk_pct,
    }
```

### Why Kelly alone is dangerous

Kelly assumes known edge. ML edge is *estimated*, with uncertainty. If the model says "60% probability" but true probability is 55%, full Kelly over-bets and produces drawdowns that exceed Kelly's theoretical predictions.

**The fix:** Use fractional Kelly (next section) and add a penalty for model uncertainty.

---

## 3. Fractional Kelly with Model Uncertainty

```python
def fractional_kelly_with_uncertainty(probability, payoff_ratio, 
                                       model_confidence, 
                                       fraction=0.25,
                                       max_risk_pct=2.0):
    """Fractional Kelly with uncertainty penalty.
    
    Args:
        probability: model's predicted probability
        payoff_ratio: avg_win / avg_loss
        model_confidence: confidence in the probability estimate (0-1)
                          (e.g., from calibration curve or ensemble agreement)
        fraction: Kelly fraction (0.25 = quarter Kelly)
        max_risk_pct: hard cap on risk %
    
    Returns:
        Risk % to use
    """
    # Full Kelly
    full_kelly = ml_kelly(probability, payoff_ratio)
    
    # Apply fraction
    fractional = full_kelly * fraction
    
    # Apply uncertainty penalty
    # If model confidence is low, scale down further
    uncertainty_penalty = model_confidence ** 2  # quadratic penalty
    adjusted = fractional * uncertainty_penalty
    
    # Convert to risk %
    risk_pct = adjusted * 100
    
    # Cap
    risk_pct = min(risk_pct, max_risk_pct)
    risk_pct = max(risk_pct, 0.0)
    
    return risk_pct
```

### Why quarter Kelly?

For crypto futures, quarter Kelly (0.25×) is the standard recommendation because:

1. **Fat tails** — Crypto returns have fatter tails than Kelly assumes. Full Kelly drawdowns exceed theoretical predictions.
2. **Estimation error** — Model probabilities are estimates, not ground truth. Fractional Kelly provides margin.
3. **Psychological tolerance** — Full Kelly produces drawdowns of 50%+ that most traders cannot tolerate.

---

## 4. Drawdown-Aware Sizing

Reduce risk automatically when in drawdown. This implements the "trade smaller when losing" rule that is hard to enforce manually.

```python
def drawdown_aware_sizing(base_risk_pct, current_drawdown_pct, 
                          max_drawdown_threshold=0.20):
    """Reduce risk based on current drawdown.
    
    Args:
        base_risk_pct: risk % before adjustment (e.g., 1.0)
        current_drawdown_pct: current drawdown as decimal (0.15 = 15%)
        max_drawdown_threshold: drawdown level at which risk = 0
    
    Returns:
        Adjusted risk %
    """
    if current_drawdown_pct >= max_drawdown_threshold:
        return 0.0  # stop trading
    
    # Linear reduction: at 0% DD, full risk; at max threshold, 0 risk
    multiplier = 1.0 - (current_drawdown_pct / max_drawdown_threshold)
    
    return base_risk_pct * multiplier


def get_current_drawdown(trade_history):
    """Compute current drawdown from trade history."""
    if not trade_history:
        return 0.0
    
    cumulative = np.cumsum([t.get('pnl', 0) for t in trade_history])
    peak = np.maximum.accumulate(cumulative)
    drawdown = (peak - cumulative) / peak if peak[-1] > 0 else 0
    
    return float(drawdown[-1]) if len(drawdown) > 0 else 0.0
```

### Cascading drawdown protocol

```python
def cascading_drawdown_protocol(current_drawdown):
    """Multi-tier drawdown protocol."""
    if current_drawdown < 0.05:
        return {'action': 'normal', 'size_mult': 1.0}
    elif current_drawdown < 0.10:
        return {'action': 'reduce_25pct', 'size_mult': 0.75}
    elif current_drawdown < 0.15:
        return {'action': 'reduce_50pct', 'size_mult': 0.50}
    elif current_drawdown < 0.20:
        return {'action': 'reduce_75pct', 'size_mult': 0.25}
    else:
        return {'action': 'stop_trading', 'size_mult': 0.0}
```

---

## 5. Correlation-Aware Sizing

When holding multiple correlated positions, the effective portfolio risk is higher than the sum of individual risks.

```python
import numpy as np

def correlation_aware_sizing(positions, correlation_matrix, target_portfolio_risk_pct=5.0):
    """Adjust position sizes for correlation.
    
    Args:
        positions: list of dicts with {symbol, risk_pct}
        correlation_matrix: DataFrame of correlations
        target_portfolio_risk_pct: max total portfolio risk
    
    Returns:
        Adjusted risk per position
    """
    if not positions:
        return []
    
    symbols = [p['symbol'] for p in positions]
    risks = np.array([p['risk_pct'] for p in positions])
    
    # Get correlation submatrix
    try:
        corr_sub = correlation_matrix.loc[symbols, symbols].values
    except KeyError:
        # Default: assume 0.7 correlation for crypto
        n = len(symbols)
        corr_sub = np.full((n, n), 0.7)
        np.fill_diagonal(corr_sub, 1.0)
    
    # Portfolio variance
    portfolio_variance = float(risks @ corr_sub @ risks)
    portfolio_risk = np.sqrt(portfolio_variance)
    
    if portfolio_risk == 0:
        return [{'symbol': s, 'adjusted_risk': r} for s, r in zip(symbols, risks)]
    
    # Scaling factor
    scaling = target_portfolio_risk_pct / portfolio_risk
    
    return [
        {
            'symbol': s,
            'original_risk': float(r),
            'adjusted_risk': float(r * scaling),
            'scaling_factor': float(scaling),
        }
        for s, r in zip(symbols, risks)
    ]
```

---

## 6. Volatility-Regime-Aware Sizing

Reduce size in high-volatility regimes. The same 1% risk in a low-vol regime produces a smaller stop distance (and thus larger position) than in a high-vol regime.

```python
def volatility_aware_sizing(base_risk_pct, atr_percentile):
    """Adjust risk based on volatility regime.
    
    Args:
        base_risk_pct: standard risk %
        atr_percentile: ATR percentile rank (0-100)
    
    Returns:
        Adjusted risk %
    """
    if atr_percentile < 20:
        # Low vol — can take full risk
        return base_risk_pct * 1.0
    elif atr_percentile < 50:
        # Normal vol — standard
        return base_risk_pct * 1.0
    elif atr_percentile < 80:
        # High vol — reduce by 25%
        return base_risk_pct * 0.75
    else:
        # Extreme vol — reduce by 50%
        return base_risk_pct * 0.50
```

---

## 7. Online Learning of Optimal Sizing

For advanced use: learn the optimal sizing function from experience using bandit algorithms.

```python
import numpy as np

class SizingBandit:
    """Multi-armed bandit for learning optimal sizing.
    
    Each "arm" is a sizing multiplier (e.g., 0.5x, 1.0x, 1.5x, 2.0x).
    The bandit learns which sizing works best for which model confidence level.
    """
    
    def __init__(self, confidence_bins=5, sizing_options=None):
        self.confidence_bins = confidence_bins
        self.sizing_options = sizing_options or [0.5, 1.0, 1.5, 2.0]
        
        # Track rewards per (confidence_bin, sizing_option)
        self.rewards = np.zeros((confidence_bins, len(self.sizing_options)))
        self.counts = np.zeros((confidence_bins, len(self.sizing_options)))
    
    def get_sizing(self, confidence_bin):
        """Get sizing using UCB (Upper Confidence Bound)."""
        if confidence_bin >= self.confidence_bins:
            confidence_bin = self.confidence_bins - 1
        
        # UCB1 algorithm
        total_pulls = self.counts[confidence_bin].sum()
        
        if total_pulls == 0:
            # No data yet — try each option once
            for i in range(len(self.sizing_options)):
                if self.counts[confidence_bin, i] == 0:
                    return self.sizing_options[i]
            return self.sizing_options[0]
        
        # Compute UCB for each option
        avg_rewards = self.rewards[confidence_bin] / np.maximum(self.counts[confidence_bin], 1)
        ucb_values = avg_rewards + np.sqrt(2 * np.log(total_pulls) / np.maximum(self.counts[confidence_bin], 1))
        
        best_idx = np.argmax(ucb_values)
        return self.sizing_options[best_idx]
    
    def update(self, confidence_bin, sizing_option, reward):
        """Update bandit with observed reward."""
        sizing_idx = self.sizing_options.index(sizing_option) if sizing_option in self.sizing_options else 0
        
        if confidence_bin >= self.confidence_bins:
            confidence_bin = self.confidence_bins - 1
        
        self.rewards[confidence_bin, sizing_idx] += reward
        self.counts[confidence_bin, sizing_idx] += 1
```

---

## Putting It All Together: The Sizing Pipeline

```python
def compute_final_position_size(model_probability, payoff_ratio, 
                                  account_equity, current_drawdown,
                                  correlation_matrix, positions_list,
                                  atr_percentile, model_confidence,
                                  base_risk_pct=1.0):
    """Full position sizing pipeline.
    
    Applies all adjustments in sequence:
    1. Kelly-based sizing
    2. Drawdown adjustment
    3. Volatility adjustment
    4. Correlation adjustment
    5. Final cap
    """
    # Step 1: Kelly
    kelly_risk = fractional_kelly_with_uncertainty(
        model_probability, payoff_ratio, model_confidence, fraction=0.25
    )
    
    # Use max of Kelly and base risk (Kelly is often too conservative)
    risk = max(kelly_risk, base_risk_pct) if kelly_risk > 0 else base_risk_pct
    
    # Step 2: Drawdown adjustment
    risk = drawdown_aware_sizing(risk, current_drawdown)
    
    # Step 3: Volatility adjustment
    risk = volatility_aware_sizing(risk, atr_percentile)
    
    # Step 4: Correlation adjustment (if other positions open)
    if positions_list:
        adjusted = correlation_aware_sizing(
            positions_list + [{'symbol': 'new', 'risk_pct': risk}],
            correlation_matrix
        )
        # Get the adjusted risk for the new position
        risk = adjusted[-1]['adjusted_risk']
    
    # Step 5: Final cap
    risk = min(risk, 2.0)  # never risk more than 2% per trade
    
    return {
        'final_risk_pct': risk,
        'kelly_risk_pct': kelly_risk,
        'drawdown_adjustment': current_drawdown,
        'volatility_adjustment': atr_percentile,
        'dollar_risk': account_equity * risk / 100,
    }
```

---

## Final notes

Position sizing is where ML predictions meet capital. A model with 55% accuracy can be profitable with proper sizing; a model with 65% accuracy can blow up an account with bad sizing. The math in this file is what separates a working AI trading system from a gambling bot.

The next file (`references/05-trade-management-models.md`) covers decisions for positions that are already open — HOLD, ADD, TRIM, EXIT.
