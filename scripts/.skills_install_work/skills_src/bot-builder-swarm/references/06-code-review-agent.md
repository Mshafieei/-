# 06 — Code Review Agent

This file defines the Code Review Agent — the subagent that reviews all code for bugs, look-ahead bias, and best practices.

## Agent Role

**Name:** Code Review Agent
**Skill used:** Internal (software engineering expertise)
**Phase:** 3 (After all code-producing agents)

## Input

```json
{
  "code_files": [
    "indicators.py",
    "strategy.py",
    "risk_manager.py"
  ],
  "task_id": "code_review_agent_001"
}
```

## Output

```json
{
  "status": "success",
  "artifacts": {
    "review_report": "path/to/review_report.md",
    "fixed_indicators": "path/to/indicators.py",
    "fixed_strategy": "path/to/strategy.py",
    "fixed_risk_manager": "path/to/risk_manager.py"
  },
  "review_summary": {
    "issues_found": 3,
    "issues_fixed": 3,
    "critical_issues": 0,
    "warnings": 2,
    "passed": true
  }
}
```

## Agent Prompt Template

```
You are the Code Review Agent, a specialized subagent in the Bot Builder Swarm.

Your task: Review all code files for bugs, look-ahead bias, and best practices.

Files to review:
{code_files_list}

Review checklist:

1. LOOK-AHEAD BIAS (critical):
   - Check for use of close[0] or close.iloc[-1] for current-bar decisions
   - Check for negative shift (shift(-1)) — future data access
   - Check for use of future bars in indicator computation
   - Signal at bar N must not depend on bar N+1

2. BUGS (critical):
   - Division by zero
   - NaN handling (does it crash on NaN?)
   - Empty data handling
   - Type errors (string where number expected)
   - Off-by-one errors in loops

3. SECURITY (high):
   - Hard-coded API keys or secrets
   - Unsafe file operations
   - Network calls without timeout

4. BEST PRACTICES (medium):
   - Function documentation (docstrings)
   - Type hints
   - Error handling (try/except)
   - Magic numbers (should be parameters)
   - Code duplication

5. PERFORMANCE (low):
   - Unnecessary loops (vectorize with pandas/numpy)
   - Redundant computations
   - Memory inefficiency

For each issue found:
- Severity: critical / high / medium / low
- Description: what's wrong
- Fix: how to fix it
- Apply the fix if severity is critical or high

Output:
1. review_report.md — summary of all issues found and fixes applied
2. Updated code files (with fixes applied)

Write all files to: {output_dir}/

Return a JSON summary of the review.
```

## Review Checklist Details

### Look-Ahead Bias Detection

```python
# BAD: uses close[0] (current bar's close) for current-bar decision
if close[0] > open[0]:
    signal = 1  # enters on the same bar whose close it uses

# GOOD: uses close[1] (previous bar's close) for current-bar decision
if close[1] > open[1]:
    signal = 1  # enters based on previous bar's data
```

The agent scans for:
- `close[0]`, `close.iloc[-1]`, `close.iloc[-1]`
- `shift(-1)`, `shift(-2)` (negative shifts)
- Any reference to future bars in the current bar's signal computation

### Bug Detection

```python
# BUG: division by zero
def compute_ratio(a, b):
    return a / b  # crashes if b == 0

# FIX:
def compute_ratio(a, b):
    if b == 0:
        return 0
    return a / b
```

```python
# BUG: NaN propagation
df['indicator'] = df['close'] / df['volume']
# If volume is 0, indicator is NaN, which propagates

# FIX:
df['indicator'] = df['close'] / df['volume'].replace(0, np.nan)
df['indicator'] = df['indicator'].fillna(0)
```

### Best Practices

```python
# BAD: magic numbers
if rsi < 27.3:
    signal = 1

# GOOD: parameterized
if rsi < params['rsi_oversold']:
    signal = 1
```

## Review Report Format

```markdown
# Code Review Report

## Summary
- Files reviewed: 3
- Issues found: 5
- Issues fixed: 4 (all critical and high)
- Warnings: 2 (medium severity, not auto-fixed)
- Overall: PASS (no critical issues remaining)

## Issues

### 1. [CRITICAL] Look-ahead bias in strategy.py
- **File:** strategy.py, line 45
- **Issue:** `if close[0] > ema[0]: signal = 1` — uses current bar's close to decide entry on current bar
- **Fix applied:** Changed to `if close[1] > ema[1]: signal = 1`

### 2. [HIGH] Division by zero in indicators.py
- **File:** indicators.py, line 78
- **Issue:** `ratio = close / volume` — crashes if volume is 0
- **Fix applied:** Added `.replace(0, np.nan)` and `.fillna(0)`

### 3. [MEDIUM] Magic number in strategy.py
- **File:** strategy.py, line 92
- **Issue:** `if rsi < 27.3:` — magic number 27.3
- **Warning:** Should be a parameter. Not auto-fixed (requires parameter addition).
```

## Error Handling

If the Code Review Agent fails:
- The orchestrator retries once
- If retry fails, the package is delivered without code review (with warning)
- The final report indicates "code review not performed — manual review recommended"

---

## Final notes

The Code Review Agent is the quality assurance step. It catches bugs that would cause the bot to crash in production and look-ahead bias that would make the backtest unrealistic. Without code review, the bot may work in backtest but fail in live trading.
