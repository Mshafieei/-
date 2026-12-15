# 02 — Regime Detection: The Foundation of the Decision Pipeline

This file covers regime detection — the first stage of the AI Trade Brain pipeline. A model trained on trending data will fail in range-bound markets. A model trained on high-volatility data will be too conservative in low-volatility regimes. The fix: detect the regime first, then apply the regime-appropriate model.

## Table of Contents

1. Why Regime Detection Is the Foundation
2. Classical Regime Classifiers
3. HMM-Based Regime Detection
4. ML-Based Regime Classifier
5. Online Regime Detection
6. Regime Transition Probability Estimation
7. Strategy Integration

---

## 1. Why Regime Detection Is the Foundation

Markets alternate between regimes:

- **Trending up** — sustained directional movement; trend-following strategies work
- **Trending down** — symmetric
- **Range-bound** — oscillation between support and resistance; mean-reversion strategies work
- **Volatile** — large swings in both directions; breakout strategies work
- **Transition** — between regimes; stand aside

A single ML model trained on all regimes learns an "average" that works in none of them. The fix is to either:

1. **Train per-regime models** — a trend-following model for trending regimes, a mean-reversion model for range-bound, etc.
2. **Include regime as a feature** — let the model learn to gate itself

Option 1 is better when regimes are clearly separable. Option 2 is better when regimes are fuzzy. The AI Trade Brain uses both: regime is detected explicitly, AND included as a feature.

---

## 2. Classical Regime Classifiers

### Hurst exponent threshold

```python
def hurst_regime(returns, window=100):
    """Classify regime using Hurst exponent."""
    from hurst import compute_Hc
    
    def rolling_hurst(series, window):
        results = []
        for i in range(window, len(series)):
            try:
                H, _, _ = compute_Hc(series[i-window:i])
                results.append(H)
            except:
                results.append(0.5)
        return pd.Series([0.5] * window + results, index=series.index)
    
    H = rolling_hurst(returns, window)
    
    # Classify
    regime = pd.Series('unknown', index=returns.index)
    regime[H > 0.6] = 'trending'
    regime[H < 0.4] = 'mean_reverting'
    regime[(H >= 0.4) & (H <= 0.6)] = 'random_walk'
    
    return regime, H
```

### ADX threshold

```python
def adx_regime(high, low, close, adx_period=14, window=90):
    """Classify regime using ADX and ATR percentile."""
    import talib
    
    adx = pd.Series(talib.ADX(high.values, low.values, close.values, adx_period), index=close.index)
    atr = pd.Series(talib.ATR(high.values, low.values, close.values, adx_period), index=close.index)
    
    atr_percentile = atr.rolling(window).rank(pct=True)
    
    regime = pd.Series('unknown', index=close.index)
    regime[(adx > 25) & (atr_percentile < 0.7)] = 'trending'
    regime[(adx > 25) & (atr_percentile >= 0.7)] = 'volatile_trending'
    regime[(adx < 20) & (atr_percentile < 0.3)] = 'compressed_range'
    regime[(adx < 20) & (atr_percentile >= 0.3)] = 'range_bound'
    regime[(adx >= 20) & (adx <= 25)] = 'transition'
    
    return regime
```

### Volatility regime

```python
def volatility_regime(close, atr_period=14, window=90):
    """Classify volatility regime."""
    import talib
    
    atr = pd.Series(talib.ATR(close.values, close.values, close.values, atr_period), index=close.index)
    # Simplified — replace with proper high/low
    
    percentile = atr.rolling(window).rank(pct=True)
    
    regime = pd.Series('normal_vol', index=close.index)
    regime[percentile < 0.2] = 'low_vol'
    regime[percentile > 0.8] = 'high_vol'
    
    return regime
```

---

## 3. HMM-Based Regime Detection

The Hidden Markov Model is the most principled approach to regime detection. It models the market as a sequence of hidden states (regimes) that produce observable outputs (returns) with state-dependent distributions.

### Mathematical formulation

```
States: S = {s_1, s_2, ..., s_N}  (e.g., 3 states: trending up, ranging, trending down)
Observations: O = returns (continuous)

Parameters:
  A: transition matrix, A[i,j] = P(s_t = j | s_{t-1} = i)
  B: emission distributions, B_i = N(μ_i, σ_i²)  (Gaussian with state-specific mean and variance)
  π: initial state distribution

Training: estimate A, B, π from observed returns using Baum-Welch algorithm (EM)
Inference: given returns, compute P(s_t | O_1, ..., O_t) using forward algorithm
```

### Python implementation

```python
import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM

def train_regime_hmm(returns, n_states=3, window=500):
    """Train an HMM for regime detection.
    
    Args:
        returns: Series of returns (typically log returns)
        n_states: Number of hidden states (3 is typical: up, range, down)
        window: Number of bars to use for training
    
    Returns:
        Trained HMM model
    """
    # Use the most recent window for training
    train_data = returns.iloc[-window:].values.reshape(-1, 1)
    
    model = GaussianHMM(
        n_components=n_states,
        covariance_type="full",
        n_iter=200,
        random_state=42,
        tol=0.01
    )
    
    model.fit(train_data)
    
    # Sort states by mean return for consistent labeling
    means = model.means_.flatten()
    sorted_idx = np.argsort(means)
    
    # Remap states so state 0 = lowest mean, state N-1 = highest mean
    # (This makes interpretation consistent)
    
    return model, sorted_idx


def predict_regime(model, returns, sorted_idx=None):
    """Predict regime probabilities for each bar.
    
    Returns:
        DataFrame with columns: regime, confidence, transition_prob
    """
    # Get state probabilities
    state_probs = model.predict_proba(returns.values.reshape(-1, 1))
    
    # Get most likely state
    states = np.argmax(state_probs, axis=1)
    
    # Apply sorting if provided
    if sorted_idx is not None:
        state_map = {old: new for new, old in enumerate(sorted_idx)}
        states = np.array([state_map[s] for s in states])
    
    # Map states to labels
    n_states = model.n_components
    if n_states == 3:
        labels = {0: 'trending_down', 1: 'range_bound', 2: 'trending_up'}
    elif n_states == 4:
        labels = {0: 'trending_down', 1: 'volatile_down', 2: 'volatile_up', 3: 'trending_up'}
    else:
        labels = {i: f'state_{i}' for i in range(n_states)}
    
    # Confidence: probability of the predicted state
    confidence = np.max(state_probs, axis=1)
    
    # Transition probability: P(stay in current state)
    transition_probs = np.array([model.transmat_[s, s] for s in states])
    
    df = pd.DataFrame({
        'regime': [labels.get(s, f'state_{s}') for s in states],
        'confidence': confidence,
        'transition_prob': transition_probs,
        'state': states,
    }, index=returns.index)
    
    return df


def online_regime_update(model, new_returns, retrain_every=50):
    """Update regime model with new data (online learning).
    
    Args:
        model: Existing HMM model
        new_returns: New return observations
        retrain_every: Number of new bars before full retrain
    
    Returns:
        Updated model
    """
    # Store recent observations for retraining
    if not hasattr(model, '_recent_obs'):
        model._recent_obs = []
        model._obs_count = 0
    
    model._recent_obs.extend(new_returns.tolist())
    model._obs_count += len(new_returns)
    
    # Retrain when threshold reached
    if model._obs_count >= retrain_every:
        # Use last 500 observations for retraining
        recent = model._recent_obs[-500:]
        if len(recent) >= 100:
            model.fit(np.array(recent).reshape(-1, 1))
        model._obs_count = 0
        model._recent_obs = model._recent_obs[-500:]  # keep last 500
    
    return model
```

### Choosing the number of states

- **2 states** — too coarse (just up/down). Loses range-bound information.
- **3 states** — sweet spot for most assets (trending up, range-bound, trending down)
- **4 states** — adds volatile vs. calm distinction within each trend
- **5+ states** — overfits; states become indistinguishable

Use Bayesian Information Criterion (BIC) to select the optimal number of states empirically:

```python
def select_n_states(returns, max_states=6):
    """Select optimal number of HMM states using BIC."""
    bic_scores = []
    
    for n in range(2, max_states + 1):
        model = GaussianHMM(n_components=n, covariance_type="full", n_iter=100, random_state=42)
        model.fit(returns.values.reshape(-1, 1))
        
        # BIC = -2 * log_likelihood + n_params * log(n_samples)
        log_likelihood = model.score(returns.values.reshape(-1, 1))
        n_params = n * (n - 1) + 2 * n  # transition matrix + emission params
        bic = -2 * log_likelihood + n_params * np.log(len(returns))
        
        bic_scores.append((n, bic))
    
    return min(bic_scores, key=lambda x: x[1])[0]
```

---

## 4. ML-Based Regime Classifier

An alternative to HMM: train a supervised classifier on labeled regime data.

### Labeling regimes

The challenge: we don't have ground-truth regime labels. We can create pseudo-labels using heuristic rules:

```python
def label_regimes_heuristic(df, adx_threshold=25, atr_window=90):
    """Create pseudo-labels for regime classification.
    
    This is a teacher for the ML classifier.
    """
    import talib
    
    adx = pd.Series(talib.ADX(df['high'].values, df['low'].values, df['close'].values, 14), index=df.index)
    atr = pd.Series(talib.ATR(df['high'].values, df['low'].values, df['close'].values, 14), index=df.index)
    atr_percentile = atr.rolling(atr_window).rank(pct=True)
    
    # Forward return (for trend direction)
    forward_return = df['close'].shift(-10) / df['close'] - 1
    
    labels = pd.Series('range_bound', index=df.index)
    
    # Trending up: ADX > 25, ATR not extreme, forward return positive
    labels[(adx > adx_threshold) & (atr_percentile < 0.7) & (forward_return > 0.02)] = 'trending_up'
    
    # Trending down: ADX > 25, ATR not extreme, forward return negative
    labels[(adx > adx_threshold) & (atr_percentile < 0.7) & (forward_return < -0.02)] = 'trending_down'
    
    # Volatile: ADX > 25 AND ATR > 70th percentile
    labels[(adx > adx_threshold) & (atr_percentile >= 0.7)] = 'volatile'
    
    # Compressed: ADX < 20 AND ATR < 20th percentile
    labels[(adx < 20) & (atr_percentile < 0.2)] = 'compressed'
    
    return labels


def train_regime_classifier(features, labels):
    """Train a Random Forest regime classifier."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.metrics import classification_report
    
    # Drop NaN rows
    mask = ~labels.isna() & ~features.isna().any(axis=1)
    X = features[mask]
    y = labels[mask]
    
    # Time-series aware CV
    tscv = TimeSeriesSplit(n_splits=5)
    
    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=8,
        min_samples_leaf=50,
        random_state=42,
        n_jobs=-1,
        class_weight='balanced'
    )
    
    # Train on all data (final model)
    model.fit(X, y)
    
    # Validate with CV
    cv_scores = []
    for train_idx, test_idx in tscv.split(X):
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        m = RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42, class_weight='balanced')
        m.fit(X_train, y_train)
        cv_scores.append(m.score(X_test, y_test))
    
    print(f"CV accuracy: {np.mean(cv_scores):.3f} ± {np.std(cv_scores):.3f}")
    
    return model
```

---

## 5. Online Regime Detection

For live trading, the regime detector must work in real-time on streaming data.

### Sliding-window HMM

```python
class OnlineRegimeDetector:
    """Streaming regime detector using sliding window HMM."""
    
    def __init__(self, n_states=3, window_size=500, retrain_every=50):
        self.n_states = n_states
        self.window_size = window_size
        self.retrain_every = retrain_every
        
        self.returns_buffer = []
        self.model = None
        self.bars_since_retrain = 0
        self.current_state = None
        self.state_history = []
    
    def update(self, new_return):
        """Process a new return observation."""
        self.returns_buffer.append(new_return)
        
        # Keep buffer at window size
        if len(self.returns_buffer) > self.window_size:
            self.returns_buffer = self.returns_buffer[-self.window_size:]
        
        # Train or retrain
        if self.model is None and len(self.returns_buffer) >= 200:
            self._train()
        elif self.bars_since_retrain >= self.retrain_every and len(self.returns_buffer) >= 200:
            self._train()
        
        # Predict current regime
        if self.model is not None:
            recent = np.array(self.returns_buffer[-50:]).reshape(-1, 1)
            state_probs = self.model.predict_proba(recent)
            self.current_state = np.argmax(state_probs[-1])
            self.current_confidence = state_probs[-1, self.current_state]
            self.state_history.append(self.current_state)
        
        self.bars_since_retrain += 1
    
    def _train(self):
        """Retrain the HMM."""
        from hmmlearn.hmm import GaussianHMM
        
        data = np.array(self.returns_buffer).reshape(-1, 1)
        self.model = GaussianHMM(
            n_components=self.n_states,
            covariance_type="full",
            n_iter=100,
            random_state=42
        )
        self.model.fit(data)
        self.bars_since_retrain = 0
        
        # Sort states by mean
        means = self.model.means_.flatten()
        self.sorted_idx = np.argsort(means)
    
    def get_current_regime(self):
        """Get current regime with confidence."""
        if self.current_state is None:
            return {'regime': 'unknown', 'confidence': 0.0}
        
        # Map sorted state to label
        if self.n_states == 3:
            mapped = list(self.sorted_idx).index(self.current_state)
            labels = {0: 'trending_down', 1: 'range_bound', 2: 'trending_up'}
            return {
                'regime': labels.get(mapped, 'unknown'),
                'confidence': float(self.current_confidence),
                'state': int(self.current_state),
            }
        return {'regime': f'state_{self.current_state}', 'confidence': float(self.current_confidence)}
```

---

## 6. Regime Transition Probability Estimation

The HMM's transition matrix tells us the probability of moving from one regime to another. This is actionable intelligence:

```python
def analyze_transitions(model, sorted_idx=None):
    """Analyze regime transition probabilities."""
    transmat = model.transmat_
    
    if sorted_idx is not None:
        # Reorder for consistent interpretation
        transmat = transmat[np.ix_(sorted_idx, sorted_idx)]
    
    if model.n_components == 3:
        labels = ['trending_down', 'range_bound', 'trending_up']
    else:
        labels = [f'state_{i}' for i in range(model.n_components)]
    
    print("Transition Matrix:")
    print(f"{'From \\ To':>15}", end="")
    for label in labels:
        print(f"{label:>15}", end="")
    print()
    
    for i, from_label in enumerate(labels):
        print(f"{from_label:>15}", end="")
        for j in range(len(labels)):
            print(f"{transmat[i, j]:>15.3f}", end="")
        print()
    
    print("\nStability (probability of staying in current regime):")
    for i, label in enumerate(labels):
        print(f"  {label}: {transmat[i, i]:.3f}")
    
    return transmat
```

### Using transition probabilities in trading

- **Stability > 0.95** — high confidence the regime will persist. Trade the current regime strategy with full size.
- **Stability 0.85-0.95** — moderate confidence. Reduce size by 25%.
- **Stability < 0.85** — regime is unstable. Reduce size by 50% or stand aside.

---

## 7. Strategy Integration

### Per-regime model routing

```python
class RegimeAwareDecisionEngine:
    """Decision engine that routes to regime-specific models."""
    
    def __init__(self, regime_detector, models_by_regime):
        """
        Args:
            regime_detector: trained HMM or classifier
            models_by_regime: dict mapping regime name to trained model
        """
        self.regime_detector = regime_detector
        self.models = models_by_regime
    
    def predict(self, features):
        """Make a decision using the regime-appropriate model."""
        # Step 1: Detect regime
        regime_info = self.regime_detector.get_current_regime()
        regime = regime_info['regime']
        confidence = regime_info['confidence']
        
        # Step 2: Route to appropriate model
        if regime not in self.models:
            return {
                'action': 'WAIT',
                'reason': f'No model for regime: {regime}',
                'regime': regime_info,
            }
        
        model = self.models[regime]
        
        # Step 3: Get prediction
        prediction = model.predict_proba(features)[0]
        action = ['LONG', 'SHORT', 'WAIT'][np.argmax(prediction)]
        probability = max(prediction)
        
        # Step 4: Adjust confidence by regime confidence
        adjusted_probability = probability * confidence
        
        return {
            'action': action,
            'probability': float(probability),
            'adjusted_probability': float(adjusted_probability),
            'regime': regime_info,
            'model_used': regime,
        }
```

### Regime as a feature

Alternatively, include regime as a categorical feature in a single model:

```python
def add_regime_feature(features_df, regime_df):
    """Add regime as a one-hot encoded feature."""
    regime_dummies = pd.get_dummies(regime_df['regime'], prefix='regime')
    return pd.concat([features_df, regime_dummies], axis=1)
```

The model learns to gate itself based on the regime feature.

---

## Final notes

Regime detection is the foundation of the AI Trade Brain. Without it, models trained on mixed regimes average effects and fail in all of them. With it, you can train per-regime models that exploit the specific patterns of each regime.

The next file (`references/03-entry-exit-models.md`) covers the core prediction layer — the models that take features (including regime) and produce LONG/SHORT/WAIT decisions with calibrated probabilities.
