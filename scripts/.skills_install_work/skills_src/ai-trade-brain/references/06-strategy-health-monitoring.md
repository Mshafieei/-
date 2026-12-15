# 06 — Strategy Health Monitoring: Detecting Broken Systems

This file covers how to monitor the health of your AI trading system in production. Every strategy will eventually break — regimes shift, edges decay, markets evolve. The question is not "will it break?" but "when will it break, and how do we detect it before it costs us 30% of our account?"

## Table of Contents

1. The Strategy Health Problem
2. Statistical Process Control for Trading
3. Rolling Performance Metrics
4. Change Point Detection
5. Strategy Failure Modes
6. Automatic Shutdown Triggers
7. Recovery Protocol

---

## 1. The Strategy Health Problem

A trading system's performance is a noisy signal. A 10% drawdown might be:
- **Normal variance** — the system is fine, this is expected
- **Edge decay** — the system is breaking, the edge has eroded
- **Regime shift** — the system is fine for the old regime, but the regime has changed
- **Bug** — something is broken in the code or data pipeline

Distinguishing these is critical. Stopping a working system during a normal drawdown is expensive (you miss the recovery). Continuing to trade a broken system is catastrophic (the drawdown continues).

The AI Trade Brain uses statistical process control (SPC) and change point detection to distinguish noise from signal degradation.

---

## 2. Statistical Process Control for Trading

SPC was developed for manufacturing (Walter Shewhart, 1920s) to detect when a process was "out of control." We apply the same techniques to trading equity curves.

### CUSUM (Cumulative Sum)

```python
import numpy as np

class CUSUMonitor:
    """CUSUM monitor for detecting shifts in equity curve.
    
    Detects when the cumulative deviation from expected return
    exceeds a threshold, indicating a shift in system performance.
    """
    
    def __init__(self, expected_return=0.001, threshold=0.10, drift=0.0005):
        """
        Args:
            expected_return: expected per-bar return (e.g., 0.001 = 0.1%)
            threshold: alarm threshold for cumulative deviation
            drift: allowable drift before alarm
        """
        self.expected_return = expected_return
        self.threshold = threshold
        self.drift = drift
        
        self.cumulative_pos = 0  # positive deviations (improvement)
        self.cumulative_neg = 0  # negative deviations (degradation)
    
    def update(self, observed_return):
        """Process a new return observation."""
        deviation = observed_return - self.expected_return
        
        # CUSUM with drift
        self.cumulative_pos = max(0, self.cumulative_pos + deviation - self.drift)
        self.cumulative_neg = max(0, self.cumulative_neg - deviation - self.drift)
        
        # Alarm if either cumulative exceeds threshold
        alarm = (self.cumulative_pos > self.threshold or 
                  self.cumulative_neg > self.threshold)
        
        direction = None
        if self.cumulative_pos > self.threshold:
            direction = 'improvement'
        elif self.cumulative_neg > self.threshold:
            direction = 'degradation'
        
        return {
            'alarm': alarm,
            'direction': direction,
            'cumulative_pos': self.cumulative_pos,
            'cumulative_neg': self.cumulative_neg,
        }
```

### EWMA (Exponentially Weighted Moving Average)

```python
class EWMA_Monitor:
    """EWMA monitor — smoother than CUSUM, good for slow shifts."""
    
    def __init__(self, expected_return=0.001, lambda_=0.1, control_limit=3):
        """
        Args:
            expected_return: expected per-bar return
            lambda_: EWMA smoothing (0-1, lower = smoother)
            control_limit: number of std deviations for alarm
        """
        self.expected_return = expected_return
        self.lambda_ = lambda_
        self.control_limit = control_limit
        
        self.ewma = expected_return
        self.ewma_variance = 0.0001  # initial estimate
    
    def update(self, observed_return):
        """Process new observation."""
        deviation = observed_return - self.expected_return
        
        # Update EWMA
        self.ewma = self.lambda_ * observed_return + (1 - self.lambda_) * self.ewma
        
        # Update variance estimate
        self.ewma_variance = self.lambda_ * deviation**2 + (1 - self.lambda_) * self.ewma_variance
        
        # Control limits
        std = np.sqrt(self.ewma_variance)
        ucl = self.expected_return + self.control_limit * std
        lcl = self.expected_return - self.control_limit * std
        
        alarm = (self.ewma > ucl) or (self.ewma < lcl)
        
        return {
            'alarm': alarm,
            'ewma': self.ewma,
            'ucl': ucl,
            'lcl': lcl,
            'direction': 'improvement' if self.ewma > ucl else 
                         ('degradation' if self.ewma < lcl else 'normal'),
        }
```

---

## 3. Rolling Performance Metrics

Track these metrics on rolling windows (e.g., 30-day, 90-day, 180-day):

```python
import pandas as pd
import numpy as np

def compute_rolling_metrics(returns_series, windows=[30, 90, 180]):
    """Compute rolling performance metrics."""
    results = {}
    
    for window in windows:
        # Rolling Sharpe ratio (annualized)
        rolling_mean = returns_series.rolling(window).mean()
        rolling_std = returns_series.rolling(window).std()
        rolling_sharpe = (rolling_mean / rolling_std) * np.sqrt(365 * 24)  # for hourly bars
        
        # Rolling win rate
        rolling_wins = (returns_series > 0).rolling(window).mean()
        
        # Rolling max drawdown
        rolling_max_dd = returns_series.rolling(window).apply(
            lambda x: compute_max_dd(x), raw=False
        )
        
        # Rolling expectancy
        rolling_expectancy = returns_series.rolling(window).mean()
        
        results[f'rolling_sharpe_{window}d'] = rolling_sharpe
        results[f'rolling_win_rate_{window}d'] = rolling_wins
        results[f'rolling_max_dd_{window}d'] = rolling_max_dd
        results[f'rolling_expectancy_{window}d'] = rolling_expectancy
    
    return pd.DataFrame(results)


def compute_max_dd(returns):
    """Compute max drawdown for a return series."""
    cumulative = (1 + returns).cumprod()
    peak = cumulative.expanding().max()
    drawdown = (cumulative - peak) / peak
    return drawdown.min()
```

### Healthy vs. unhealthy metrics

| Metric | Healthy | Concerning | Critical |
|---|---|---|---|
| Rolling 30-day Sharpe | > 1.0 | 0.5 - 1.0 | < 0.5 |
| Rolling 90-day Sharpe | > 1.5 | 1.0 - 1.5 | < 1.0 |
| Rolling 30-day win rate | > 40% | 30-40% | < 30% |
| Rolling 30-day max DD | < 5% | 5-10% | > 10% |
| Rolling 30-day expectancy | > 0.1R | 0-0.1R | < 0 |

---

## 4. Change Point Detection

Detect statistically significant changes in the equity curve.

### ruptures library (offline)

```python
import ruptures as rpt

def detect_change_points(equity_curve, method='pelt', pen=10):
    """Detect change points in equity curve.
    
    Args:
        equity_curve: Series of equity values
        method: 'pelt', 'binseg', 'window', 'dynp'
        pen: penalty (higher = fewer change points detected)
    
    Returns:
        List of change point indices
    """
    signal = equity_curve.diff().dropna().values  # returns
    
    if method == 'pelt':
        algo = rpt.Pelt(model='rbf').fit(signal)
        change_points = algo.predict(pen=pen)
    elif method == 'binseg':
        algo = rpt.Binseg(model='rbf').fit(signal)
        change_points = algo.predict(pen=pen)
    else:
        algo = rpt.Window(model='rbf').fit(signal)
        change_points = algo.predict(pen=pen)
    
    return change_points
```

### Bayesian Online Change Point Detection (real-time)

```python
class BayesianChangePointDetector:
    """Real-time Bayesian change point detection.
    
    For each new observation, computes the probability that
    a change point has occurred.
    """
    
    def __init__(self, hazard=0.01, prior_mean=0.001, prior_var=0.0001):
        """
        Args:
            hazard: prior probability of change point per bar
            prior_mean: prior mean of returns
            prior_var: prior variance of returns
        """
        self.hazard = hazard
        self.prior_mean = prior_mean
        self.prior_var = prior_var
        
        self.run_lengths = np.array([0])
        self.recent_returns = []
    
    def update(self, new_return):
        """Process new observation."""
        # Compute predictive probabilities for each run length
        predictive_probs = self._compute_predictive_probs(new_return)
        
        # Update run lengths
        growth = predictive_probs * (1 - self.hazard)
        changepoint = np.sum(predictive_probs) * self.hazard
        
        self.run_lengths = np.concatenate([
            np.array([changepoint]),
            growth
        ])
        
        # Normalize
        self.run_lengths /= np.sum(self.run_lengths)
        
        # Probability of change point (run length = 0)
        cp_prob = self.run_lengths[0]
        
        self.recent_returns.append(new_return)
        
        return {
            'change_point_probability': float(cp_prob),
            'most_likely_run_length': int(np.argmax(self.run_lengths)),
            'alert': cp_prob > 0.5,
        }
    
    def _compute_predictive_probs(self, new_return):
        """Compute predictive probability for each possible run length."""
        # Simplified: use Gaussian predictive distribution
        # In practice, use Student-t for better small-sample behavior
        
        n = len(self.recent_returns)
        if n == 0:
            return np.array([1.0])
        
        # For each run length, compute predictive probability
        probs = []
        for run_length in range(min(n + 1, 100)):  # cap for performance
            if run_length == 0:
                mu = self.prior_mean
                var = self.prior_var
            else:
                recent = self.recent_returns[-run_length:] if run_length <= n else self.recent_returns
                mu = np.mean(recent) if recent else self.prior_mean
                var = np.var(recent) if len(recent) > 1 else self.prior_var
            
            # Gaussian PDF
            prob = np.exp(-(new_return - mu)**2 / (2 * var)) / np.sqrt(2 * np.pi * var)
            probs.append(prob)
        
        return np.array(probs)
```

---

## 5. Strategy Failure Modes

Different failure modes require different responses:

### 5.1 Regime shift

The market regime has changed, and the model (trained on the old regime) no longer applies.

**Detection:** Regime classifier changes state, model accuracy drops sharply.

**Response:** Switch to regime-appropriate model if available. Otherwise, stand aside.

### 5.2 Edge decay

The market has adapted to the strategy's signal. What worked is no longer working.

**Detection:** Rolling Sharpe declines gradually over weeks/months. Win rate stays roughly the same but payoff ratio decreases (winners are smaller).

**Response:** Re-train model on most recent data. Investigate whether the signal has been crowded out.

### 5.3 Parameter decay

The model's hyperparameters are no longer optimal.

**Detection:** Model accuracy is fine in-sample but degraded out-of-sample. Walk-forward performance has declined.

**Response:** Re-tune hyperparameters. Re-run walk-forward.

### 5.4 Market microstructure change

The market has structurally changed (e.g., new regulations, new dominant participants, exchange rule changes).

**Detection:** All of the above indicators fire simultaneously. The "shape" of the equity curve looks different.

**Response:** Stop trading. Investigate the cause. May need to redesign the system from scratch.

### 5.5 Overcrowding

Too many traders are using the same signal. The edge has been competed away.

**Detection:** Performance correlates inversely with funding rates (when funding is extreme, the strategy underperforms). Performance drops after media coverage of the strategy type.

**Response:** Reduce size. Look for new, less-crowded signals.

---

## 6. Automatic Shutdown Triggers

Define hard rules for when to stop trading:

```python
class StrategyHealthMonitor:
    """Monitors strategy health and triggers shutdown if needed."""
    
    def __init__(self, config):
        self.config = config
        self.returns_history = []
        self.shutdown_triggers = []
    
    def update(self, new_return):
        """Process new return and check health."""
        self.returns_history.append(new_return)
        
        if len(self.returns_history) < 30:
            return {'status': 'warming_up', 'triggers': []}
        
        returns = pd.Series(self.returns_history)
        
        # Check each trigger
        triggers = []
        
        # Trigger 1: Drawdown exceeds threshold
        current_dd = self._compute_current_drawdown(returns)
        if current_dd > self.config.get('max_drawdown', 0.20):
            triggers.append({
                'name': 'max_drawdown_exceeded',
                'value': current_dd,
                'threshold': self.config.get('max_drawdown', 0.20),
            })
        
        # Trigger 2: Rolling Sharpe below threshold
        rolling_sharpe_30 = self._compute_rolling_sharpe(returns, 30)
        if rolling_sharpe_30 < self.config.get('min_sharpe_30d', 0.0):
            triggers.append({
                'name': 'sharpe_below_zero_30d',
                'value': rolling_sharpe_30,
                'threshold': self.config.get('min_sharpe_30d', 0.0),
            })
        
        # Trigger 3: Consecutive losses
        consecutive_losses = self._count_consecutive_losses(returns)
        if consecutive_losses >= self.config.get('max_consecutive_losses', 10):
            triggers.append({
                'name': 'too_many_consecutive_losses',
                'value': consecutive_losses,
                'threshold': self.config.get('max_consecutive_losses', 10),
            })
        
        # Trigger 4: Win rate below threshold
        win_rate_30 = (returns.iloc[-30:] > 0).mean()
        if win_rate_30 < self.config.get('min_win_rate_30d', 0.25):
            triggers.append({
                'name': 'win_rate_below_threshold',
                'value': win_rate_30,
                'threshold': self.config.get('min_win_rate_30d', 0.25),
            })
        
        # Trigger 5: Change point detected
        if len(returns) > 100:
            cp_prob = self._check_change_point(returns)
            if cp_prob > self.config.get('change_point_threshold', 0.7):
                triggers.append({
                    'name': 'change_point_detected',
                    'value': cp_prob,
                    'threshold': self.config.get('change_point_threshold', 0.7),
                })
        
        self.shutdown_triggers = triggers
        
        if triggers:
            return {
                'status': 'shutdown_recommended',
                'triggers': triggers,
            }
        else:
            return {
                'status': 'healthy',
                'triggers': [],
            }
    
    def _compute_current_drawdown(self, returns):
        cumulative = (1 + returns).cumprod()
        peak = cumulative.expanding().max()
        drawdown = (cumulative - peak) / peak
        return float(drawdown.iloc[-1]) if len(drawdown) > 0 else 0.0
    
    def _compute_rolling_sharpe(self, returns, window):
        if len(returns) < window:
            return 0.0
        rolling = returns.iloc[-window:]
        if rolling.std() == 0:
            return 0.0
        return float(rolling.mean() / rolling.std() * np.sqrt(365 * 24))
    
    def _count_consecutive_losses(self, returns):
        losses = (returns < 0).astype(int).values
        if len(losses) == 0:
            return 0
        count = 0
        for l in losses[::-1]:
            if l == 1:
                count += 1
            else:
                break
        return count
    
    def _check_change_point(self, returns):
        # Simplified: check if last 30 days differ significantly from previous 30
        recent = returns.iloc[-30:]
        prior = returns.iloc[-60:-30]
        
        if len(prior) < 30:
            return 0.0
        
        # T-test
        from scipy.stats import ttest_ind
        _, p_value = ttest_ind(recent, prior)
        
        # Convert p-value to "probability of change"
        return 1 - p_value
```

---

## 7. Recovery Protocol

When the shutdown triggers fire, follow this protocol:

```python
def recovery_protocol(shutdown_triggers, days_shutdown=7):
    """Recovery protocol after shutdown.
    
    Returns: action plan
    """
    plan = {
        'immediate': [],
        'day_1': [],
        'day_3': [],
        'day_7': [],
    }
    
    # Immediate actions
    plan['immediate'].append('Close all open positions')
    plan['immediate'].append('Disable live trading')
    plan['immediate'].append('Notify human trader')
    
    # Investigate each trigger
    for trigger in shutdown_triggers:
        if trigger['name'] == 'max_drawdown_exceeded':
            plan['day_1'].append('Investigate: was this a single bad trade or a pattern?')
            plan['day_1'].append('Review trade journal for the drawdown period')
        
        elif trigger['name'] == 'sharpe_below_zero_30d':
            plan['day_1'].append('Investigate: has the regime changed?')
            plan['day_1'].append('Re-run regime detection on recent data')
            plan['day_3'].append('Re-train model on most recent 6 months')
        
        elif trigger['name'] == 'change_point_detected':
            plan['day_1'].append('Investigate: what changed? (news, regulation, participant behavior)')
            plan['day_3'].append('Walk-forward test with new data')
    
    # Day 7: resume at reduced size
    plan['day_7'].append('If triggers have not re-fired:')
    plan['day_7'].append('  - Resume trading at 25% size')
    plan['day_7'].append('  - Monitor closely for 1 week')
    plan['day_7'].append('  - If healthy, gradually increase to 50%, then 100%')
    plan['day_7'].append('If triggers re-fire:')
    plan['day_7'].append('  - Full system review required')
    plan['day_7'].append('  - May need to redesign strategy')
    
    return plan
```

---

## Final notes

Strategy health monitoring is the immune system of the AI Trade Brain. Without it, a broken system keeps trading until the account is gone. With it, the system shuts down before catastrophic damage and resumes only when healthy.

The next file (`references/07-training-and-online-learning.md`) covers the meta-layer: how to train models properly with walk-forward validation, and how to update them online as new data arrives.
