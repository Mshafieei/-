# 04 — Workflow: Improve Strategy

This file covers the Improve Strategy workflow — diagnosing problems in an existing strategy and routing to the appropriate sibling skill for the fix.

## Table of Contents

1. Workflow Overview
2. Stage 1: Diagnose the Problem
3. Stage 2: Identify the Fix
4. Stage 3: Apply the Fix
5. Stage 4: Re-test
6. Common Diagnosis Patterns

---

## 1. Workflow Overview

```
Stage 1: Diagnose the Problem
  ↓ (what's wrong?)
Stage 2: Identify the Fix
  ↓ (which sibling skill to use?)
Stage 3: Apply the Fix
  ↓ (route to sibling skill)
Stage 4: Re-test
  ↓ (backtest-forge)
Done (or loop back to Stage 1 if not fixed)
```

---

## 2. Stage 1: Diagnose the Problem

### What happens

Trade Master asks the user what's wrong with their strategy:

```
What problem are you experiencing with your strategy?

1. Low profitability (low Sharpe or return)
2. High drawdowns
3. Loses money in specific market conditions
4. Works in backtest but fails in live
5. Win rate is too low
6. Payoff ratio is too small
7. Other (describe)
```

### If the user has backtest results

If the user has already run backtest-forge, Trade Master reads the results and auto-diagnoses:

```python
def auto_diagnose(test_results: dict) -> list:
    """Auto-diagnose problems from test results."""
    problems = []
    metrics = test_results.get('metrics', {})
    validation = test_results.get('validation', {})
    
    # Check Sharpe
    if metrics.get('sharpe_ratio', 0) < 1.0:
        problems.append({
            'name': 'low_sharpe',
            'severity': 'high',
            'description': f"Sharpe ratio is {metrics['sharpe_ratio']:.2f} (below 1.0)",
            'fix_skill': 'indicator-forge',  # need better indicators
        })
    
    # Check drawdown
    if metrics.get('max_drawdown_pct', 0) < -25:
        problems.append({
            'name': 'high_drawdown',
            'severity': 'high',
            'description': f"Max drawdown is {metrics['max_drawdown_pct']:.1f}% (above 25%)",
            'fix_skill': 'futures-trading-pro',  # need better risk management
        })
    
    # Check walk-forward robustness
    wfa = validation.get('walk_forward', {})
    if wfa.get('robustness_score', 1) < 0.5:
        problems.append({
            'name': 'overfit',
            'severity': 'critical',
            'description': f"Walk-forward robustness is {wfa['robustness_score']:.2f} (below 0.5)",
            'fix_skill': 'backtest-forge',  # need parameter stability analysis
        })
    
    # Check Monte Carlo
    mc = validation.get('monte_carlo', {})
    if mc.get('p_ruin_50', 0) > 0.05:
        problems.append({
            'name': 'high_ruin_risk',
            'severity': 'high',
            'description': f"P(50% ruin) is {mc['p_ruin_50']*100:.1f}% (above 5%)",
            'fix_skill': 'futures-trading-pro',  # need better risk management
        })
    
    # Check regime failures
    regime = validation.get('regime_stratified', {})
    failing_regimes = [r for r, m in regime.items() 
                       if isinstance(m, dict) and m.get('sharpe', 0) < -0.5]
    if failing_regimes:
        problems.append({
            'name': 'regime_failure',
            'severity': 'medium',
            'description': f"Fails in regimes: {', '.join(failing_regimes)}",
            'fix_skill': 'ai-trade-brain',  # need regime detection
        })
    
    return problems
```

---

## 3. Stage 2: Identify the Fix

Based on the diagnosis, Trade Master identifies which sibling skill to use:

### Diagnosis → Skill mapping

| Problem | Skill to Use | What the Skill Does |
|---|---|---|
| Low Sharpe | `indicator-forge` | Design better indicators |
| High drawdown | `futures-trading-pro` | Improve risk management (position sizing, circuit breakers) |
| Overfit (low WFA robustness) | `backtest-forge` | Parameter stability analysis, simplify |
| High ruin risk | `futures-trading-pro` | Reduce risk %, add drawdown protocol |
| Regime failure | `ai-trade-brain` | Add regime detection, filter trades |
| Low win rate | `indicator-forge` | Better entry signals |
| Small payoff | `futures-trading-pro` | Better exit rules (let winners run) |
| Look-ahead bias | Code fix | Remove future data access |
| Works in backtest, fails live | `backtest-forge` | Forward test, slippage modeling |

### Presentation to user

```
=== DIAGNOSIS COMPLETE ===

Problems found:
1. [HIGH] Max drawdown is -35% (above 25% threshold)
   Fix: Use futures-trading-pro to improve risk management
   - Add drawdown circuit breaker
   - Reduce position size in drawdowns
   - Add daily DD limit

2. [MEDIUM] Fails in 'volatile' regime (Sharpe -0.8)
   Fix: Use ai-trade-brain to add regime detection
   - Skip trades when ATR percentile > 80
   - Use regime-specific position sizing

3. [LOW] Walk-forward robustness is 0.45 (borderline)
   Fix: Use backtest-forge to analyze parameter stability

Recommended fix order:
1. Fix drawdown first (HIGH severity)
2. Add regime filter (MEDIUM severity)
3. Check parameter stability (LOW severity)

Proceed with fix 1? (y/n)
```

---

## 4. Stage 3: Apply the Fix

Trade Master routes to the appropriate sibling skill:

### Example: Fix drawdown with futures-trading-pro

```
Trade Master → futures-trading-pro

"Improve risk management for this strategy:
- Current max drawdown: -35%
- Target: below 25%
- Current risk per trade: 2%
- Add: drawdown circuit breaker, daily DD limit"

futures-trading-pro produces:
  - Updated risk management rules:
    - Risk per trade: 1.5% (reduced from 2%)
    - Daily DD limit: 3% (reduced from 5%)
    - Drawdown-based sizing: reduce by 50% at -10% DD, 75% at -15% DD
    - Circuit breaker: stop at -20% DD for 7 days
  - Updated strategy.py with new risk parameters
```

### Example: Add regime filter with ai-trade-brain

```
Trade Master → ai-trade-brain

"Add regime detection to filter out bad trades:
- Strategy fails in 'volatile' regime
- Add: regime classifier, only trade when regime is favorable"

ai-trade-brain produces:
  - Regime classifier (HMM-based)
  - Updated strategy.py with regime filter:
    if regime == 'volatile':
        signal = 0  # skip trade
```

---

## 5. Stage 4: Re-test

After applying the fix, Trade Master routes to `backtest-forge` to verify the improvement:

```
Trade Master → backtest-forge

"Re-test the updated strategy:
- Strategy file: strategy_updated.py
- Data: same as before
- Compare to previous results"

backtest-forge produces:
  - New test results
  - Comparison to previous:
    Before: Max DD -35%, Sharpe 0.8
    After:  Max DD -22%, Sharpe 1.1
    Improvement: DD -13%, Sharpe +0.3
```

### If the fix worked:

```
✓ FIX SUCCESSFUL

Improvement:
- Max DD: -35% → -22% (improved by 13%)
- Sharpe: 0.8 → 1.1 (improved by 0.3)

Strategy now passes the drawdown threshold.
Next: Apply fix 2 (regime filter)?
```

### If the fix didn't work:

```
✗ FIX INSUFFICIENT

Changes:
- Max DD: -35% → -32% (minimal improvement)
- Sharpe: 0.8 → 0.85 (minimal improvement)

The position size reduction was not enough. Suggest:
1. More aggressive size reduction (1% risk instead of 1.5%)
2. Add stop-loss tightening in drawdowns
3. Consider pausing trading entirely at -15% DD

Re-apply fix with stronger parameters? (y/n)
```

---

## 6. Common Diagnosis Patterns

### Pattern 1: "Good strategy, bad risk management"

```
Diagnosis:
  - Sharpe: 1.8 (good)
  - Max DD: -40% (terrible)
  - Win rate: 55% (good)
  - Payoff: 1.5:1 (decent)

Root cause: Position sizing is too aggressive.
Fix: Reduce risk per trade from 2% to 1%.
Expected: DD drops to -20%, Sharpe stays ~1.5.
```

### Pattern 2: "Overfit strategy"

```
Diagnosis:
  - In-sample Sharpe: 3.5 (suspicious)
  - OOS Sharpe: 0.3 (terrible)
  - Robustness: 0.09 (terrible)
  - Parameters: 12 (too many)

Root cause: Curve-fit to historical noise.
Fix: 
  1. Simplify (reduce to 3-5 parameters)
  2. Round magic numbers
  3. Re-run walk-forward
```

### Pattern 3: "Regime-dependent"

```
Diagnosis:
  - Overall Sharpe: 1.2 (decent)
  - Trending Sharpe: 2.5 (great)
  - Ranging Sharpe: -0.8 (loses money)
  - Volatile Sharpe: -1.2 (loses money)

Root cause: Strategy only works in trending markets.
Fix: Add regime filter — only trade when ADX > 25.
Expected: Fewer trades, but all in favorable conditions.
```

### Pattern 4: "Backtest-live gap"

```
Diagnosis:
  - Backtest Sharpe: 1.5
  - Forward test Sharpe: 0.3
  - Slippage not modeled in backtest

Root cause: Real-world costs are higher than backtest assumed.
Fix: 
  1. Increase slippage assumption (2bps → 5bps)
  2. Add latency model
  3. Use maker orders where possible
```

---

## Python Implementation

```python
from dataclasses import dataclass, field
from typing import List, Optional, Dict


@dataclass
class Problem:
    """A diagnosed problem."""
    name: str
    severity: str  # 'critical', 'high', 'medium', 'low'
    description: str
    fix_skill: str
    fix_description: str = ""


@dataclass
class ImproveStrategyState:
    """State for the Improve Strategy workflow."""
    strategy_file: str
    problems: List[Problem] = field(default_factory=list)
    fixes_applied: List[Dict] = field(default_factory=list)
    current_fix_index: int = 0
    
    def diagnose(self, test_results: Optional[Dict] = None) -> List[Problem]:
        """Diagnose problems from test results or user description."""
        if test_results:
            self.problems = auto_diagnose(test_results)
        return self.problems
    
    def get_next_fix(self) -> Optional[Problem]:
        """Get the next problem to fix (by severity)."""
        if self.current_fix_index >= len(self.problems):
            return None
        
        # Sort by severity
        severity_order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
        sorted_problems = sorted(self.problems, 
                                   key=lambda p: severity_order.get(p.severity, 99))
        
        if self.current_fix_index < len(sorted_problems):
            problem = sorted_problems[self.current_fix_index]
            self.current_fix_index += 1
            return problem
        return None
    
    def apply_fix(self, problem: Problem, fix_result: Dict):
        """Record a fix that was applied."""
        self.fixes_applied.append({
            'problem': problem.name,
            'skill_used': problem.fix_skill,
            'result': fix_result,
        })


def auto_diagnose(test_results: Dict) -> List[Problem]:
    """Auto-diagnose problems from test results."""
    problems = []
    metrics = test_results.get('backtest', {}).get('metrics', {})
    validation = test_results.get('validation', {})
    
    # Check for look-ahead bias
    static = test_results.get('static_analysis', {})
    if not static.get('passed'):
        for issue in static.get('issues', []):
            if 'look-ahead' in issue.lower():
                problems.append(Problem(
                    name='look_ahead_bias',
                    severity='critical',
                    description='Look-ahead bias detected — strategy uses future data',
                    fix_skill='code_fix',
                    fix_description='Remove future data access in signal generation',
                ))
    
    # Check Sharpe
    sharpe = metrics.get('sharpe_ratio', 0)
    if sharpe < 1.0:
        problems.append(Problem(
            name='low_sharpe',
            severity='high' if sharpe < 0.5 else 'medium',
            description=f'Sharpe ratio is {sharpe:.2f} (below 1.0)',
            fix_skill='indicator-forge',
            fix_description='Design better indicators or add ML confluence',
        ))
    
    # Check drawdown
    max_dd = metrics.get('max_drawdown_pct', 0)
    if max_dd < -25:
        problems.append(Problem(
            name='high_drawdown',
            severity='high' if max_dd < -35 else 'medium',
            description=f'Max drawdown is {max_dd:.1f}% (above 25%)',
            fix_skill='futures-trading-pro',
            fix_description='Reduce risk %, add drawdown circuit breaker, improve stop placement',
        ))
    
    # Check walk-forward
    wfa = validation.get('walk_forward', {})
    robustness = wfa.get('robustness_score', 1)
    if robustness < 0.5:
        problems.append(Problem(
            name='overfit',
            severity='critical' if robustness < 0.3 else 'high',
            description=f'Walk-forward robustness is {robustness:.2f} (below 0.5)',
            fix_skill='backtest-forge',
            fix_description='Reduce parameters, round magic numbers, simplify strategy',
        ))
    
    # Check Monte Carlo
    mc = validation.get('monte_carlo', {})
    p_ruin = mc.get('p_ruin_50', 0)
    if p_ruin > 0.05:
        problems.append(Problem(
            name='high_ruin_risk',
            severity='high' if p_ruin > 0.10 else 'medium',
            description=f'P(50% ruin) is {p_ruin*100:.1f}% (above 5%)',
            fix_skill='futures-trading-pro',
            fix_description='Reduce position size, improve win rate or payoff ratio',
        ))
    
    # Check regime failures
    regime = validation.get('regime_stratified', {})
    failing = [r for r, m in regime.items() 
               if isinstance(m, dict) and m.get('sharpe', 0) < -0.5]
    if failing:
        problems.append(Problem(
            name='regime_failure',
            severity='medium',
            description=f'Strategy fails in: {", ".join(failing)}',
            fix_skill='ai-trade-brain',
            fix_description='Add regime detection, filter trades in unfavorable regimes',
        ))
    
    return problems
```

---

## Final notes

The Improve Strategy workflow is diagnostic and iterative. Trade Master identifies the problems, routes to the right sibling skill for each fix, and re-tests until the strategy meets the go-live checklist. The key is the diagnosis — correctly identifying the root cause before applying fixes.

The next file (`references/05-workflow-live-analysis.md`) covers the Live Analysis workflow for real-time market signals.
