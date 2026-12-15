# 08 — Forward Testing: The Final Gate Before Live Trading

This file covers forward testing (also called "shadow trading" or "paper trading") — the practice of running a strategy on live data without real execution. Forward testing confirms that backtest results translate to live market conditions.

## Table of Contents

1. Why Backtests Are Not Enough
2. The Forward Test Protocol
3. Comparing Forward Results to Backtest
4. Drift Detection
5. The Promotion Gate
6. The Kill Switch
7. Python Implementation

---

## 1. Why Backtests Are Not Enough

### The backtest-reality gap

Even with perfect fee modeling and walk-forward validation, backtests differ from live trading because:

1. **Latency** — Signal generation + execution takes time. In a backtest, you assume instant execution. In live, the market moves during execution.
2. **Data differences** — Historical data is clean. Live data has gaps, delays, anomalies.
3. **Order book dynamics** — Your live orders affect the market. Backtests assume you're a price-taker.
4. **Regime drift** — Market conditions change. A strategy that worked in 2023 may not work in 2024.
5. **Psychological factors** — Even with automation, human oversight introduces errors (manual overrides, missed signals).

### The forward test

Forward testing runs the strategy on live data without real execution. It bridges the gap between backtest and live trading by:
- Using live data (with all its imperfections)
- Simulating execution (with realistic latency assumptions)
- Comparing results to backtest expectations

---

## 2. The Forward Test Protocol

### Step 1: Configure shadow mode

```python
forward_tester = ForwardTester(
    strategy_file='strategy.py',
    exchange='binance',
    symbol='BTCUSDT',
    timeframe='1h',
    params=get_default_params(),
    shadow_mode=True,  # no real execution
    initial_capital=10000,
    risk_pct=1.0,
)

# Set up live data feed
forward_tester.connect_data_feed()

# Start (runs in background)
forward_tester.start()
```

### Step 2: Run for minimum 50 trades or 30 days

The forward test must produce enough data for statistical significance:
- **Minimum 50 trades** — Below this, results are noise
- **Minimum 30 days** — Captures at least one market cycle
- **Whichever is longer**

### Step 3: Compare to backtest expectations

```python
comparison = forward_tester.compare_to_backtest(backtest_results)

print(f"Win rate: backtest={comparison['backtest_win_rate']:.1f}%, "
      f"forward={comparison['forward_win_rate']:.1f}%, "
      f"diff={comparison['win_rate_diff']:.1f}%")

print(f"Expectancy: backtest={comparison['backtest_expectancy']:.2f}R, "
      f"forward={comparison['forward_expectancy']:.2f}R, "
      f"diff={comparison['expectancy_diff']:.2f}R")

print(f"Sharpe: backtest={comparison['backtest_sharpe']:.2f}, "
      f"forward={comparison['forward_sharpe']:.2f}, "
      f"diff={comparison['sharpe_diff']:.2f}")
```

### Step 4: Decision

Based on the comparison:
- **Pass:** Forward test within tolerance of backtest → promote to live
- **Fail:** Forward test significantly worse than backtest → debug and re-test

---

## 3. Comparing Forward Results to Backtest

### Tolerances

| Metric | Tolerance | Why |
|---|---|---|
| Win rate | ±5% | Statistical noise |
| Expectancy | ±0.2R | Slippage and latency |
| Sharpe ratio | ±0.5 | Regime differences |
| Max drawdown | ±5% | Trade ordering |
| Trade frequency | ±20% | Signal generation differences |

### The comparison

```python
def compare_forward_to_backtest(forward_metrics: dict, backtest_metrics: dict) -> dict:
    """Compare forward test results to backtest expectations."""
    
    win_rate_diff = forward_metrics['win_rate'] - backtest_metrics['win_rate']
    expectancy_diff = forward_metrics['expectancy_r'] - backtest_metrics['expectancy_r']
    sharpe_diff = forward_metrics['sharpe'] - backtest_metrics['sharpe']
    
    # Check tolerances
    win_rate_pass = abs(win_rate_diff) <= 5.0
    expectancy_pass = abs(expectancy_diff) <= 0.2
    sharpe_pass = abs(sharpe_diff) <= 0.5
    
    all_pass = win_rate_pass and expectancy_pass and sharpe_pass
    
    if all_pass:
        recommendation = "PASS — Forward test matches backtest. Ready for live trading."
    elif win_rate_pass and expectancy_pass:
        recommendation = "MARGINAL — Core metrics match, Sharpe differs. Proceed with caution."
    else:
        recommendation = "FAIL — Forward test does not match backtest. Debug before going live."
    
    return {
        'win_rate_diff': float(win_rate_diff),
        'expectancy_diff': float(expectancy_diff),
        'sharpe_diff': float(sharpe_diff),
        'win_rate_pass': win_rate_pass,
        'expectancy_pass': expectancy_pass,
        'sharpe_pass': sharpe_pass,
        'all_pass': all_pass,
        'recommendation': recommendation,
    }
```

---

## 4. Drift Detection

During the forward test, monitor for drift — changes in the data or model performance that indicate the strategy is degrading.

### Feature drift

The distribution of input features changes over time.

```python
def detect_feature_drift(recent_features: pd.DataFrame, 
                          baseline_features: pd.DataFrame) -> dict:
    """Detect drift in feature distributions."""
    from scipy.stats import ks_2samp
    
    drift_report = {}
    
    for col in recent_features.columns:
        if col in baseline_features.columns:
            stat, p_value = ks_2samp(recent_features[col], baseline_features[col])
            drift_report[col] = {
                'drift_detected': p_value < 0.05,
                'p_value': float(p_value),
                'ks_statistic': float(stat),
            }
    
    n_drifted = sum(1 for v in drift_report.values() if v['drift_detected'])
    
    return {
        'features': drift_report,
        'n_features_drifted': n_drifted,
        'drift_severity': 'high' if n_drifted > 3 else 'medium' if n_drifted > 1 else 'low',
    }
```

### Prediction drift

The distribution of model predictions changes.

```python
def detect_prediction_drift(recent_predictions: np.ndarray, 
                             baseline_predictions: np.ndarray) -> dict:
    """Detect drift in prediction distributions."""
    from scipy.stats import ks_2samp
    
    stat, p_value = ks_2samp(recent_predictions, baseline_predictions)
    
    return {
        'drift_detected': p_value < 0.05,
        'p_value': float(p_value),
        'ks_statistic': float(stat),
    }
```

### Performance drift

Rolling performance metrics decline.

```python
def detect_performance_drift(recent_returns: pd.Series, 
                              baseline_sharpe: float) -> dict:
    """Detect performance decay."""
    recent_sharpe = (recent_returns.mean() / recent_returns.std() * 
                     np.sqrt(8760)) if recent_returns.std() > 0 else 0
    
    decay = baseline_sharpe - recent_sharpe
    
    return {
        'baseline_sharpe': float(baseline_sharpe),
        'recent_sharpe': float(recent_sharpe),
        'decay': float(decay),
        'decay_detected': decay > 0.5,  # significant decay
    }
```

---

## 5. The Promotion Gate

### Criteria for promoting from shadow to live

A strategy can be promoted to live trading when ALL of these are true:

1. **Minimum 50 forward trades completed** (or 30 days, whichever is longer)
2. **Win rate within 5% of backtest**
3. **Expectancy within 0.2R of backtest**
4. **Sharpe within 0.5 of backtest**
5. **No critical errors or data issues**
6. **No significant feature drift**
7. **No significant performance drift**
8. **Forward Sharpe > 0.5** (minimum acceptable live)

```python
def check_promotion_gate(forward_metrics: dict, backtest_metrics: dict,
                          forward_stats: dict) -> dict:
    """Check if strategy can be promoted to live trading."""
    checks = {
        'min_trades': forward_stats['n_trades'] >= 50,
        'min_days': forward_stats['days_elapsed'] >= 30,
        'win_rate_match': abs(forward_metrics['win_rate'] - backtest_metrics['win_rate']) <= 5.0,
        'expectancy_match': abs(forward_metrics['expectancy_r'] - backtest_metrics['expectancy_r']) <= 0.2,
        'sharpe_match': abs(forward_metrics['sharpe'] - backtest_metrics['sharpe']) <= 0.5,
        'min_sharpe': forward_metrics['sharpe'] > 0.5,
        'no_critical_errors': forward_stats['n_errors'] == 0,
        'no_feature_drift': not forward_stats.get('feature_drift', False),
        'no_performance_drift': not forward_stats.get('performance_drift', False),
    }
    
    checks['all_passed'] = all(checks.values())
    
    if checks['all_passed']:
        recommendation = "PASS — Promote to live trading"
    else:
        failed = [k for k, v in checks.items() if not v and k != 'all_passed']
        recommendation = f"FAIL — Issues: {', '.join(failed)}"
    
    return {
        'checks': checks,
        'recommendation': recommendation,
    }
```

---

## 6. The Kill Switch

### When to stop the forward test

Stop immediately if any of these occur:

```python
def check_kill_switch(forward_metrics: dict, recent_trades: list) -> dict:
    """Check if forward test should be killed."""
    triggers = []
    
    # Sharpe drops below 0 for 30+ trades
    if len(recent_trades) >= 30:
        recent_30 = recent_trades[-30:]
        recent_sharpe = compute_sharpe(recent_30)
        if recent_sharpe < 0:
            triggers.append({
                'trigger': 'negative_sharpe_30_trades',
                'value': recent_sharpe,
                'threshold': 0,
            })
    
    # Win rate drops below 30%
    if len(recent_trades) >= 20:
        recent_wins = sum(1 for t in recent_trades[-20:] if t.get('pnl', 0) > 0)
        recent_win_rate = recent_wins / 20
        if recent_win_rate < 0.30:
            triggers.append({
                'trigger': 'low_win_rate_20_trades',
                'value': recent_win_rate,
                'threshold': 0.30,
            })
    
    # Expectancy drops below -0.5R
    if len(recent_trades) >= 10:
        recent_rs = [t.get('r_multiple', 0) for t in recent_trades[-10:]]
        recent_expectancy = np.mean(recent_rs)
        if recent_expectancy < -0.5:
            triggers.append({
                'trigger': 'negative_expectancy_10_trades',
                'value': recent_expectancy,
                'threshold': -0.5,
            })
    
    # Max drawdown exceeds backtest's by 2x
    if 'max_drawdown' in forward_metrics:
        backtest_max_dd = forward_metrics.get('backtest_max_dd', 25)
        if forward_metrics['max_drawdown'] > backtest_max_dd * 2:
            triggers.append({
                'trigger': 'drawdown_exceeded_2x_backtest',
                'value': forward_metrics['max_drawdown'],
                'threshold': backtest_max_dd * 2,
            })
    
    return {
        'kill_triggered': len(triggers) > 0,
        'triggers': triggers,
        'action': 'STOP_FORWARD_TEST' if triggers else 'CONTINUE',
    }
```

---

## 7. Python Implementation

```python
import time
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from dataclasses import dataclass, field
import numpy as np
import pandas as pd


@dataclass
class ForwardTestConfig:
    """Forward test configuration."""
    strategy_file: str
    exchange: str
    symbol: str
    timeframe: str
    params: dict
    shadow_mode: bool = True
    initial_capital: float = 10000
    risk_pct: float = 1.0
    min_trades: int = 50
    min_days: int = 30


@dataclass
class ForwardTestState:
    """Forward test state."""
    start_time: datetime
    n_trades: int = 0
    n_errors: int = 0
    trades: List[dict] = field(default_factory=list)
    equity_curve: List[float] = field(default_factory=list)
    current_equity: float = 10000
    running: bool = False


class ForwardTester:
    """Forward test runner for shadow trading."""
    
    def __init__(self, config: ForwardTestConfig):
        self.config = config
        self.state = ForwardTestState(start_time=datetime.now())
        self.strategy = self._load_strategy()
    
    def _load_strategy(self):
        """Load strategy from file."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("strategy", self.config.strategy_file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    
    def start(self):
        """Start the forward test."""
        self.state.running = True
        self.state.start_time = datetime.now()
        print(f"Forward test started at {self.state.start_time}")
    
    def stop(self):
        """Stop the forward test."""
        self.state.running = False
        print(f"Forward test stopped. Trades: {self.state.n_trades}")
    
    def process_bar(self, bar_data: dict):
        """Process a new bar from the live data feed."""
        if not self.state.running:
            return
        
        try:
            # Convert to DataFrame
            df = pd.DataFrame([bar_data])
            
            # Generate signal
            signals = self.strategy.generate_signals(df, self.config.params)
            
            # Check if signal generated
            signal = signals['signal'].iloc[-1] if 'signal' in signals.columns else 0
            
            if signal != 0:
                # Simulate trade (shadow mode — no real execution)
                trade = self._simulate_trade(signal, bar_data)
                self.state.trades.append(trade)
                self.state.n_trades += 1
                
                # Update equity
                self.state.current_equity += trade.get('pnl', 0)
                self.state.equity_curve.append(self.state.current_equity)
        
        except Exception as e:
            self.state.n_errors += 1
            print(f"Error processing bar: {e}")
    
    def _simulate_trade(self, signal: int, bar_data: dict) -> dict:
        """Simulate a trade in shadow mode."""
        entry_price = bar_data['close']
        
        # Simplified — in practice, would compute stop and TPs
        if signal == 1:  # LONG
            stop = entry_price * 0.99  # 1% stop
            target = entry_price * 1.02  # 2% target
        else:  # SHORT
            stop = entry_price * 1.01
            target = entry_price * 0.98
        
        # Simulate outcome (random for demo)
        outcome = np.random.choice(['win', 'loss'], p=[0.5, 0.5])
        
        if signal == 1:  # LONG
            if outcome == 'win':
                exit_price = target
                pnl = (exit_price - entry_price) * 1  # 1 unit
            else:
                exit_price = stop
                pnl = (exit_price - entry_price) * 1
        else:  # SHORT
            if outcome == 'win':
                exit_price = target
                pnl = (entry_price - exit_price) * 1
            else:
                exit_price = stop
                pnl = (entry_price - exit_price) * 1
        
        return {
            'entry_time': datetime.now().isoformat(),
            'side': 'LONG' if signal == 1 else 'SHORT',
            'entry_price': entry_price,
            'exit_price': exit_price,
            'pnl': pnl,
            'r_multiple': pnl / abs(entry_price - stop) if abs(entry_price - stop) > 0 else 0,
        }
    
    def get_progress(self) -> dict:
        """Get forward test progress."""
        elapsed = datetime.now() - self.state.start_time
        days_elapsed = elapsed.total_seconds() / 86400
        
        return {
            'n_trades': self.state.n_trades,
            'min_trades': self.config.min_trades,
            'days_elapsed': float(days_elapsed),
            'min_days': self.config.min_days,
            'n_errors': self.state.n_errors,
            'current_equity': self.state.current_equity,
            'progress_pct': min(100, max(
                self.state.n_trades / self.config.min_trades * 100,
                days_elapsed / self.config.min_days * 100
            )),
        }
    
    def is_complete(self) -> bool:
        """Check if forward test is complete."""
        progress = self.get_progress()
        return (progress['n_trades'] >= self.config.min_trades and
                progress['days_elapsed'] >= self.config.min_days)
    
    def get_metrics(self) -> dict:
        """Compute forward test metrics."""
        if not self.state.trades:
            return {'win_rate': 0, 'expectancy_r': 0, 'sharpe': 0, 'max_drawdown': 0}
        
        pnls = [t['pnl'] for t in self.state.trades]
        rs = [t['r_multiple'] for t in self.state.trades]
        
        wins = [p for p in pnls if p > 0]
        win_rate = len(wins) / len(pnls) if pnls else 0
        
        expectancy = np.mean(rs) if rs else 0
        
        if len(pnls) > 1:
            sharpe = np.mean(pnls) / np.std(pnls) * np.sqrt(252) if np.std(pnls) > 0 else 0
        else:
            sharpe = 0
        
        # Max drawdown
        cumulative = np.cumsum(pnls)
        peak = np.maximum.accumulate(cumulative)
        dd = peak - cumulative
        max_dd = float(max(dd)) if len(dd) > 0 else 0
        
        return {
            'n_trades': len(pnls),
            'win_rate': float(win_rate),
            'expectancy_r': float(expectancy),
            'sharpe': float(sharpe),
            'max_drawdown': float(max_dd),
            'total_pnl': float(sum(pnls)),
        }
```

---

## Final notes

Forward testing is the final gate before live trading. It confirms that the backtest results translate to live market conditions. A strategy that passes backtest but fails forward test is not ready for live trading — the backtest-reality gap is too large.

The skill is now complete. The 4-type testing pyramid (unit + integration + backtest + forward) combined with the 5 validation methods (walk-forward + Monte Carlo + purged K-fold + parameter stability + regime-stratified) provides comprehensive validation that catches overfit, fragility, and regime-dependence.

Backtest honestly. Forward test before going live. The market will punish any shortcut you take.
