# 07 — ML & Math Indicators

This file covers the most mathematically sophisticated indicators in the skill — those using techniques from signal processing, machine learning, and advanced statistics. These indicators require Python (numpy/scipy) for full implementation; Pine Script implementations are provided where feasible but are simplified.

## Table of Contents

1. The Math-Heavy Indicator Family
2. Novel Indicator: Regime Hidden Markov Model (RHMM)
3. Novel Indicator: Wavelet Trend Decomposition (WTD)
4. Novel Indicator: Information Coefficient Indicator (ICI)
5. Strategy Integration Patterns

---

## 1. The Math-Heavy Indicator Family

These indicators borrow mathematical structures from:

- **Signal processing** — Fourier transform, wavelet decomposition, Hilbert transform
- **Machine learning** — Hidden Markov Models, clustering, neural networks
- **Information theory** — Shannon entropy, mutual information

The unifying theme: these techniques *decompose* or *model* the price series in ways that reveal structure invisible to standard indicators. They require more computation but produce fundamentally different signals.

### Implementation note

Pine Script has limited support for these techniques due to:
- No native FFT/wavelet functions
- No native HMM library
- Computational limits on historical bar processing

For full implementation, use Python. Pine Script versions are simplified approximations.

---

## 2. Novel Indicator: Regime Hidden Markov Model (RHMM)

### Mathematical Definition

```
Inputs:
  close prices (series)
  returns (computed from closes)
  n_states = 3 (typically: trending up, range-bound, trending down)
  training_window = 500 (bars to train the HMM)

Model:
  A Hidden Markov Model assumes the market is in one of N hidden states at each
  time step. The states are not directly observable, but they produce observable
  outputs (returns) with state-dependent distributions.
  
  Parameters:
    - Transition matrix A[i,j] = probability of transitioning from state i to state j
    - Emission distributions: for each state, the distribution of returns
      (typically Gaussian with state-specific mean and variance)
  
  Training:
    - Use Baum-Welch algorithm (EM) to estimate A and emission params
    - Re-train periodically (e.g., every 50 bars) to adapt to regime changes
  
  Inference:
    - Use Viterbi algorithm to find the most likely sequence of states
    - Or use forward algorithm to compute P(state_t | observations up to t)
  
  Output:
    - Current state probability distribution
    - Most likely current state
    - State transition probabilities (how stable is the current regime?)

Computation:
  returns_t = log(close_t / close_{t-1})
  
  # Train HMM on the most recent training_window returns
  model = HMM(n_states=3)
  model.fit(returns[-training_window:])
  
  # Predict current state probabilities
  state_probs = model.predict_proba(returns[-50:])  # last 50 bars
  current_state = argmax(state_probs[-1])
  
  # Interpret states (post-hoc labeling based on emission means):
  # State 0: mean > 0.0005 → "trending up"
  # State 1: |mean| < 0.0005 → "range-bound"
  # State 2: mean < -0.0005 → "trending down"

Outputs:
  current_state: 0 (up), 1 (range), 2 (down)
  state_confidence: probability of current state (0 to 1)
  regime_stability: probability of staying in current state next bar
```

### Novelty Justification

Standard regime detection uses simple rules (ADX > 25 = trending, ADX < 20 = ranging). RHMM uses a probabilistic model that learns regime characteristics from the data itself. The HMM is standard machine learning but rare in technical analysis.

### Python Implementation

```python
import numpy as np
import pandas as pd
from typing import Optional

try:
    from hmmlearn.hmm import GaussianHMM
    HMM_AVAILABLE = True
except ImportError:
    HMM_AVAILABLE = False


def compute_rhmm(
    closes: pd.Series,
    n_states: int = 3,
    training_window: int = 500,
    retrain_every: int = 50,
) -> pd.DataFrame:
    """Compute Regime Hidden Markov Model.
    
    Requires hmmlearn: pip install hmmlearn
    """
    if not HMM_AVAILABLE:
        raise ImportError("hmmlearn not installed. Run: pip install hmmlearn")
    
    returns = np.log(closes / closes.shift(1)).dropna()
    
    df = pd.DataFrame(index=closes.index)
    df['returns'] = returns
    
    # Initialize output columns
    df['state'] = -1
    df['state_confidence'] = 0.0
    df['regime_stability'] = 0.0
    
    model = None
    last_train_idx = 0
    
    for i in range(training_window, len(returns)):
        # Retrain periodically
        if model is None or (i - last_train_idx) >= retrain_every:
            train_data = returns.iloc[i - training_window:i].values.reshape(-1, 1)
            try:
                model = GaussianHMM(n_components=n_states, covariance_type="full",
                                     n_iter=100, random_state=42)
                model.fit(train_data)
                last_train_idx = i
                
                # Sort states by mean return for consistent labeling
                means = model.means_.flatten()
                sorted_idx = np.argsort(means)
                state_map = {old: new for new, old in enumerate(sorted_idx)}
            except Exception:
                continue
        
        # Predict current state
        recent_data = returns.iloc[i-50:i].values.reshape(-1, 1)
        try:
            state_probs = model.predict_proba(recent_data)
            current_probs = state_probs[-1]
            raw_state = np.argmax(current_probs)
            
            # Apply state mapping
            mapped_state = state_map.get(raw_state, raw_state)
            
            df.iloc[i, df.columns.get_loc('state')] = mapped_state
            df.iloc[i, df.columns.get_loc('state_confidence')] = current_probs[raw_state]
            
            # Regime stability: probability of staying in current state
            trans_prob = model.transmat_[raw_state, raw_state]
            df.iloc[i, df.columns.get_loc('regime_stability')] = trans_prob
        except Exception:
            continue
    
    return df
```

### Interpretation Guide

- **State 0 (trending up)**: Bullish regime. Trend-following longs favored.
- **State 1 (range-bound)**: Sideways regime. Mean-reversion favored.
- **State 2 (trending down)**: Bearish regime. Trend-following shorts favored.
- **State confidence > 0.7**: High confidence in regime classification.
- **Regime stability > 0.95**: Stable regime; expect it to persist.
- **Regime stability < 0.85**: Regime is unstable; transition likely.

---

## 3. Novel Indicator: Wavelet Trend Decomposition (WTD)

### Mathematical Definition

```
Inputs:
  close prices (series)
  wavelet = 'db4' (Daubechies 4 — good for financial time series)
  level = 4 (decomposition depth)

Computation:
  # Discrete Wavelet Transform (DWT)
  # Decomposes the price series into:
  #   - Approximation coefficients (low-frequency = trend)
  #   - Detail coefficients at multiple scales (cycles at different periods)
  
  coeffs = pywt.wavedec(closes, wavelet, level=level)
  # coeffs[0] = approximation (lowest frequency = long-term trend)
  # coeffs[1] = detail level 1 (highest frequency = noise)
  # coeffs[2] = detail level 2
  # coeffs[3] = detail level 3
  # coeffs[4] = detail level 4 (lowest frequency detail)
  
  # Reconstruct components
  trend = pywt.wrcoef(coeffs, wavelet, 'a', level)        # approximation only
  cycle_short = pywt.wrcoef(coeffs, wavelet, 'd', 1)      # short cycles
  cycle_medium = pywt.wrcoef(coeffs, wavelet, 'd', 2)     # medium cycles
  cycle_long = pywt.wrcoef(coeffs, wavelet, 'd', 3)       # long cycles
  noise = pywt.wrcoef(coeffs, wavelet, 'd', 4)             # noise
  
  # WTD output: trend + cycle_long (the meaningful low-frequency components)
  WTD_trend = trend + cycle_long
  
  # Cycle amplitude (mean-reversion signal)
  cycle_amplitude = cycle_medium / ATR(14)   # normalized
  
  # Cycle position (where in the cycle are we?)
  cycle_z = (cycle_medium - mean(cycle_medium, 50)) / std(cycle_medium, 50)

Outputs:
  WTD_trend: smoothed trend component
  cycle_amplitude: how strong is the current cycle
  cycle_z: z-score of cycle position (extreme = mean reversion likely)
```

### Novelty Justification

Standard trend indicators (SMA, EMA) cannot separate trend from cycle — they smooth everything. Wavelet decomposition explicitly separates components at different frequencies, allowing the trader to measure cycle properties independently. This is a cross-domain transfer from signal processing.

### Python Implementation

```python
import numpy as np
import pandas as pd

try:
    import pywt
    PYWT_AVAILABLE = True
except ImportError:
    PYWT_AVAILABLE = False


def compute_wtd(
    closes: pd.Series,
    wavelet: str = 'db4',
    level: int = 4,
    window: int = 100,
) -> pd.DataFrame:
    """Compute Wavelet Trend Decomposition.
    
    Requires PyWavelets: pip install PyWavelets
    """
    if not PYWT_AVAILABLE:
        raise ImportError("PyWavelets not installed. Run: pip install PyWavelets")
    
    df = pd.DataFrame(index=closes.index)
    df['close'] = closes
    
    # Initialize output
    df['wtd_trend'] = np.nan
    df['cycle_medium'] = np.nan
    df['cycle_z'] = np.nan
    
    for i in range(window, len(closes)):
        # Decompose the rolling window
        window_data = closes.iloc[i-window:i].values
        
        try:
            # Wavelet decomposition
            coeffs = pywt.wavedec(window_data, wavelet, level=level)
            
            # Reconstruct trend (approximation only)
            trend_coeffs = [coeffs[0]] + [np.zeros_like(c) for c in coeffs[1:]]
            trend = pywt.waverec(trend_coeffs, wavelet)[:len(window_data)]
            
            # Reconstruct medium cycle (detail level 2)
            cycle_coeffs = [np.zeros_like(coeffs[0])]
            for j in range(1, len(coeffs)):
                if j == 2:
                    cycle_coeffs.append(coeffs[j])
                else:
                    cycle_coeffs.append(np.zeros_like(coeffs[j]))
            cycle_medium = pywt.waverec(cycle_coeffs, wavelet)[:len(window_data)]
            
            # Store latest values
            df.iloc[i, df.columns.get_loc('wtd_trend')] = trend[-1]
            df.iloc[i, df.columns.get_loc('cycle_medium')] = cycle_medium[-1]
        except Exception:
            continue
    
    # Compute z-score of cycle
    df['cycle_z'] = (df['cycle_medium'] - df['cycle_medium'].rolling(50).mean()) / \
                     df['cycle_medium'].rolling(50).std().replace(0, np.nan)
    
    return df
```

### Interpretation Guide

- **WTD_trend slope > 0**: Long-term trend is up. Bias long.
- **Cycle_z > 2**: Cycle is at a high extreme. Mean reversion likely (consider taking profit on longs, or short).
- **Cycle_z < -2**: Cycle is at a low extreme. Mean reversion likely (consider longs).
- **|Cycle_z| < 0.5**: Cycle is in the middle of its range. Trend-following favored.

---

## 4. Novel Indicator: Information Coefficient Indicator (ICI)

### Mathematical Definition

```
Inputs:
  predictor (any indicator value, e.g., RSI, funding rate)
  forward_returns (returns over next N bars)
  window = 100 (rolling window for IC computation)

Computation:
  # Information Coefficient (IC) = Spearman rank correlation between
  # predictor at time t and forward return at time t
  
  # Rolling IC over the window
  IC_t = spearman_correlation(predictor[t-window:t], forward_returns[t-window:t])
  
  # Stability of IC (how consistent is the predictive value)
  IC_stability_t = mean(IC[t-20:t]) / std(IC[t-20:t])    # Sharpe-like ratio
  
  # Statistical significance
  t_stat_t = IC_t * sqrt(window - 2) / sqrt(1 - IC_t^2)
  p_value_t = 2 * (1 - t_dist_cdf(abs(t_stat_t), df=window-2))
  
  # ICI composite
  # - High |IC| with high stability and low p-value = strong predictor
  # - Low |IC| or unstable or insignificant = weak predictor
  
  ICI_t = sign(IC_t) * |IC_t| * IC_stability_t * (1 - p_value_t)

Outputs:
  ICI: composite predictive quality score
  IC: raw information coefficient (correlation)
  IC_stability: consistency of IC over time
  p_value: statistical significance
```

### Novelty Justification

Standard indicators are not evaluated for predictive value — they are just plotted. ICI measures the actual predictive quality of any indicator over a rolling window. This is a *meta-indicator*: it tells you whether another indicator is currently working. Cross-domain transfer from quantitative finance (where IC is a standard metric for evaluating alpha factors).

### Python Implementation

```python
import numpy as np
import pandas as pd
from scipy.stats import spearmanr, t as t_dist

def compute_ici(
    predictor: pd.Series,
    closes: pd.Series,
    forward_window: int = 5,
    ic_window: int = 100,
    stability_window: int = 20,
) -> pd.DataFrame:
    """Compute Information Coefficient Indicator."""
    df = pd.DataFrame({
        'predictor': predictor,
        'close': closes,
    })
    
    # Forward returns
    df['forward_return'] = df['close'].shift(-forward_window) / df['close'] - 1
    
    # Rolling IC (Spearman rank correlation)
    def rolling_ic(window_pred, window_ret):
        if len(window_pred) < 10 or window_pred.isna().any() or window_ret.isna().any():
            return np.nan
        try:
            corr, _ = spearmanr(window_pred, window_ret)
            return corr
        except Exception:
            return np.nan
    
    df['ic'] = df['predictor'].rolling(ic_window).apply(
        lambda x: rolling_ic(x, df['forward_return'].loc[x.index]),
        raw=False
    )
    
    # IC stability (mean/std over stability window)
    df['ic_mean'] = df['ic'].rolling(stability_window).mean()
    df['ic_std'] = df['ic'].rolling(stability_window).std()
    df['ic_stability'] = df['ic_mean'] / df['ic_std'].replace(0, np.nan)
    
    # Approximate p-value (using normal approximation for large samples)
    # t_stat = IC * sqrt(n-2) / sqrt(1 - IC^2)
    df['t_stat'] = df['ic'] * np.sqrt(ic_window - 2) / np.sqrt(1 - df['ic']**2).clip(0, 0.9999)
    
    # Approximate p-value from t-distribution
    df['p_value'] = 2 * (1 - t_dist.cdf(df['t_stat'].abs(), df=ic_window - 2))
    
    # ICI composite
    df['ici'] = np.sign(df['ic']) * np.abs(df['ic']) * df['ic_stability'].fillna(0) * \
                (1 - df['p_value'].fillna(1))
    
    return df
```

### Interpretation Guide

- **|ICI| > 0.3**: Strong predictive value. The predictor indicator is currently working.
- **|ICI| 0.1–0.3**: Moderate predictive value. Use with caution.
- **|ICI| < 0.1**: Weak predictive value. The predictor is not working in the current regime.
- **Sign of ICI**: positive = predictor predicts positive returns; negative = predictor predicts negative returns (inverse).

---

## 5. Strategy Integration Patterns

### Pattern 1: RHMM as regime filter

Use RHMM to filter strategy signals:
- Only take trend-following signals when RHMM state = 0 (trending up) or 2 (trending down)
- Only take mean-reversion signals when RHMM state = 1 (range-bound)

### Pattern 2: WTD for cycle timing

Use WTD cycle_z to time mean-reversion entries:
- Enter longs when cycle_z < -2 (cycle at low)
- Enter shorts when cycle_z > 2 (cycle at high)
- Take profit when cycle_z returns to 0

### Pattern 3: ICI for indicator selection

Monitor ICI for your favorite indicators. When ICI drops below 0.1, the indicator has lost predictive value in the current regime — reduce reliance on it. When ICI rises above 0.3, the indicator is working — increase reliance.

### Pattern 4: Adaptive strategy selection

Combine RHMM + ICI:
- If RHMM says trending and your trend indicator's ICI is high → trade trend-following
- If RHMM says range-bound and your mean-reversion indicator's ICI is high → trade mean-reversion
- If RHMM and ICI disagree → stand aside

---

## Final notes

The three ML/math indicators (RHMM, WTD, ICI) are the most computationally intensive in the skill. They require Python with scipy/scikit-learn/hmmlearn/pywt installed. Pine Script implementations are limited to simplified approximations.

These indicators represent the frontier of technical analysis — applying rigorous mathematical and statistical techniques to extract signal from price data. They are not for beginners, but for traders who want to go beyond standard indicators, they offer genuinely novel ways of seeing the market.

The next file (`references/08-strategy-design-patterns.md`) brings everything together — showing how to combine indicators from all six families into complete, tradeable strategies with full code and backtest integration.
