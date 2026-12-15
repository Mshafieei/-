# 03 — Workflow: Test Bot

This file covers the Test Bot workflow — testing an existing strategy file using backtest-forge. This is the simplest workflow: the user provides code, Trade Master routes to backtest-forge for full validation.

## Table of Contents

1. Workflow Overview
2. Stage 1: Receive Strategy File
3. Stage 2: Run Full Test Suite (backtest-forge)
4. Stage 3: Interpret Results
5. Stage 4: Recommend Next Steps
6. Common Test Outcomes

---

## 1. Workflow Overview

```
Stage 1: Receive Strategy File
  ↓ (user provides file + data)
Stage 2: Run Full Test Suite → backtest-forge
  ↓ (4 test types + 5 validation methods)
Stage 3: Interpret Results
  ↓ (present findings to user)
Stage 4: Recommend Next Steps
  ↓
Done
```

---

## 2. Stage 1: Receive Strategy File

### What happens

Trade Master asks the user for:
1. **Strategy file** — Python file with `generate_signals(df, params)` function
2. **OHLCV data** — CSV file with historical data
3. **Configuration** (optional) — initial capital, risk %, etc.

### The interface check

The strategy file must follow this interface:

```python
def generate_signals(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    """Generate trading signals from OHLCV data."""
    # ... strategy logic ...
    return df  # with 'signal' column added

def get_default_params() -> dict:
    """Return default parameters."""
    return {...}
```

If the file doesn't match, Trade Master reports the issue:

```
ERROR: Strategy file doesn't follow the required interface.

Required functions:
  - generate_signals(df, params) -> DataFrame
  - get_default_params() -> dict

Found: [list of functions in the file]

Please adapt your strategy file to the required interface.
```

---

## 3. Stage 2: Run Full Test Suite (backtest-forge)

### What happens

Trade Master invokes `backtest-forge` to run:
- 4 test types (unit, integration, backtest, forward)
- 5 validation methods (walk-forward, Monte Carlo, purged K-fold, parameter stability, regime-stratified)

### The invocation

```python
# Trade Master routes to backtest-forge
results = backtest_forge.test_runner.run(
    strategy_file='strategy.py',
    data_file='ohlcv.csv',
    initial_capital=10000,
    risk_pct=1.0,
    output_dir='./test_results',
)
```

### What backtest-forge produces

1. **Static analysis** — checks for look-ahead bias, magic numbers, hard-coded dates
2. **Unit tests** — tests signal generation, position sizing, edge cases
3. **Integration tests** — tests full pipeline, look-ahead detection
4. **Backtest** — historical data replay with full fee modeling
5. **Validation:**
   - Walk-forward analysis (10+ folds)
   - Monte Carlo simulation (10,000 runs)
   - Purged K-fold CV (5 folds)
   - Parameter stability (±10%, ±20%)
   - Regime-stratified backtest

### Reports generated

- `test_results/report.html` — HTML dashboard
- `test_results/report.json` — Machine-readable
- `test_results/report.md` — Markdown summary

---

## 4. Stage 3: Interpret Results

### What happens

Trade Master reads the test results and interprets them for the user:

```
=== TEST RESULTS SUMMARY ===

Strategy: strategy.py
Data: 8,760 bars (1 year of 1h data)

1. STATIC ANALYSIS: ✓ PASS
   - No look-ahead bias detected
   - No magic numbers
   - No hard-coded dates

2. UNIT TESTS: ✓ PASS (6/6)
   - returns_dataframe ✓
   - has_signal_column ✓
   - signal_values_valid ✓
   - no_nan_signals ✓
   - empty_data_handling ✓
   - no_look_ahead_bias ✓

3. BACKTEST RESULTS:
   - Total Return: +35.2%
   - CAGR: +18.5%
   - Sharpe: 1.45
   - Sortino: 2.10
   - Max Drawdown: -18.3%
   - Win Rate: 52%
   - Profit Factor: 1.45
   - Expectancy: +0.18R
   - Trades: 245
   - Total Fees: $1,250

4. VALIDATION:
   a. Walk-Forward: ✓ PASS
      - Folds: 10
      - OOS Sharpe: 1.20 (robustness: 0.72)
   
   b. Monte Carlo: ✓ SAFE
      - P(doubling): 68%
      - P(50% ruin): 3.2%
      - Median final equity: $18,500
   
   c. Purged K-Fold: ✓ PASS
      - Mean Sharpe: 1.10
   
   d. Parameter Stability: ✓ STABLE
      - Robustness: 0.78
   
   e. Regime-Stratified: ✓ PASS
      - Trending up: Sharpe 2.10, Expectancy +0.25R
      - Trending down: Sharpe 1.50, Expectancy +0.15R
      - Range-bound: Sharpe 1.00, Expectancy +0.10R
      - No failing regimes

5. GO LIVE CHECKLIST: 11/12 PASSED
   ✓ Positive return
   ✓ CAGR > 15%
   ✓ Sharpe > 1.0
   ✓ Sortino > 1.5
   ✓ Max DD < 25%
   ✓ Calmar > 0.5
   ✓ Profit Factor > 1.3
   ✓ Expectancy > 0.1R
   ✓ Walk-forward robustness > 0.5
   ✓ Monte Carlo P(ruin) < 5%
   ✓ All regimes profitable
   ✓ Parameters stable
   ⚠ Forward test not yet run

Reports:
  HTML: ./test_results/report.html
  JSON: ./test_results/report.json
```

---

## 5. Stage 4: Recommend Next Steps

Based on the test results, Trade Master recommends:

### If all tests pass:

```
RECOMMENDATION: Forward test before going live.

Your strategy passed all backtest validations. However, backtest success 
does not guarantee live success. Before deploying real capital:

1. Run forward test (shadow trading) for 30 days minimum
2. Verify forward metrics match backtest:
   - Win rate within ±5%
   - Expectancy within ±0.2R
   - Sharpe within ±0.5
3. If forward test passes, deploy at 25% capital
4. Scale to full capital after 30 days profitable live

To set up forward testing, route to: backtest-forge (forward test mode)
```

### If some tests fail:

```
RECOMMENDATION: Improve strategy before going live.

Your strategy failed the following checks:
  ✗ Max Drawdown: -35% (threshold: -25%)
  ✗ Walk-Forward Robustness: 0.32 (threshold: 0.50)

Suggested improvements:
1. Add a drawdown circuit breaker (see futures-trading-pro)
2. The low walk-forward robustness suggests overfitting:
   - Reduce the number of parameters
   - Round magic numbers to natural values
   - See indicator-forge for parameter stability analysis

Route to: Improve Strategy workflow
```

### If critical failures:

```
RECOMMENDATION: Do NOT deploy. Significant issues found.

Critical failures:
  ✗ Look-ahead bias detected (signals use future data)
  ✗ Sharpe: 0.2 (below 1.0 threshold)
  ✗ Monte Carlo P(ruin): 25% (above 5% threshold)

The strategy is not viable. Suggest:
1. Fix the look-ahead bias (critical — the strategy "cheats" by using future data)
2. Redesign the strategy (see Build Bot workflow)
3. Learn fundamentals (see Learning workflow)

Route to: Improve Strategy or Build Bot workflow
```

---

## 6. Common Test Outcomes

### Outcome 1: "Looks great on paper, fails live"

```
Backtest Sharpe: 2.5
Walk-Forward OOS Sharpe: 0.4
Robustness: 0.16

Diagnosis: Overfit. The strategy learned the noise, not the signal.
Fix: Reduce parameters, simplify, use regime filters.
```

### Outcome 2: "Great Sharpe, terrible drawdown"

```
Sharpe: 1.8 (good)
Max DD: -45% (terrible)

Diagnosis: Position sizing is too aggressive relative to the strategy's variance.
Fix: Reduce risk per trade from 2% to 1%, or add drawdown-based position sizing.
```

### Outcome 3: "Works in trends, fails in ranges"

```
Trending Sharpe: 2.1
Ranging Sharpe: -0.5

Diagnosis: Strategy is regime-dependent.
Fix: Add a regime filter — only trade when ADX > 25 (trending).
```

### Outcome 4: "Fails Monte Carlo"

```
Backtest looks good: Sharpe 1.5, DD 15%
Monte Carlo P(50% ruin): 18%

Diagnosis: The backtest got lucky with trade order. The underlying R-multiple 
distribution has a high variance that produces frequent deep drawdowns.
Fix: Reduce position size or improve win rate.
```

---

## Python Implementation

```python
from dataclasses import dataclass
from typing import Optional, Dict, List


@dataclass
class TestBotState:
    """State for the Test Bot workflow."""
    strategy_file: str
    data_file: str
    initial_capital: float = 10000
    risk_pct: float = 1.0
    test_results: Optional[Dict] = None
    recommendation: Optional[str] = None
    
    def run_tests(self) -> Dict:
        """Run the full test suite via backtest-forge."""
        # In practice, this calls backtest-forge's test_runner
        from backtest_forge.test_runner import run_full_test_suite
        
        results = run_full_test_suite(
            strategy_file=self.strategy_file,
            data_file=self.data_file,
            initial_capital=self.initial_capital,
            risk_pct=self.risk_pct,
        )
        
        self.test_results = results
        self.recommendation = self._generate_recommendation(results)
        
        return results
    
    def _generate_recommendation(self, results: Dict) -> str:
        """Generate a recommendation based on test results."""
        metrics = results.get('backtest', {}).get('metrics', {})
        validation = results.get('validation', {})
        
        # Check critical failures
        if results.get('static_analysis', {}).get('issues'):
            for issue in results['static_analysis']['issues']:
                if 'look-ahead' in issue.lower():
                    return "CRITICAL: Look-ahead bias detected. Fix before proceeding."
        
        # Check go-live checklist
        checklist = results.get('go_live_checklist', {})
        if checklist.get('all_passed'):
            return "PASS: Run forward test (30 days) before going live."
        
        # Identify failures
        failures = [k for k, v in checklist.items() if not v and k != 'all_passed']
        
        if 'sharpe_above_1' in failures:
            return "FAIL: Sharpe below 1.0. Strategy has weak edge."
        if 'walk_forward_robust' in failures:
            return "FAIL: Walk-forward robustness below 0.5. Strategy is overfit."
        if 'monte_carlo_safe' in failures:
            return "FAIL: Monte Carlo P(ruin) above 5%. Strategy is too risky."
        
        return f"NEEDS WORK: Failed checks: {', '.join(failures)}"
```

---

## Final notes

The Test Bot workflow is straightforward: provide code, get a comprehensive test report. The value is in the interpretation — Trade Master translates the technical results into actionable recommendations.

The next file (`references/04-workflow-improve-strategy.md`) covers the Improve Strategy workflow — diagnosing and fixing problems in existing strategies.
