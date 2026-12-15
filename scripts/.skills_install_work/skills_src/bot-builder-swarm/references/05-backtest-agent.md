# 05 — Backtest Agent

This file defines the Backtest Agent — the subagent that runs the full test suite using backtest-forge.

## Agent Role

**Name:** Backtest Agent
**Skill used:** backtest-forge
**Phase:** 2 (After Risk Agent)

## Input

```json
{
  "strategy_file": "strategy.py",
  "risk_file": "risk_manager.py",
  "indicators_file": "indicators.py",
  "data_file": "ohlcv_btcusdt_1m_2023_2024.csv",
  "config": {
    "initial_capital": 50000,
    "risk_pct": 2.0,
    "taker_fee": 0.0005,
    "slippage_bps": 2.0,
    "funding_rate": 0.0001
  },
  "task_id": "backtest_agent_001"
}
```

## Output

```json
{
  "status": "success",
  "artifacts": {
    "html_report": "path/to/backtest_report.html",
    "json_report": "path/to/backtest_report.json",
    "trade_log": "path/to/trade_log.csv"
  },
  "results": {
    "total_return_pct": 35.2,
    "sharpe_ratio": 1.45,
    "max_drawdown_pct": -18.3,
    "win_rate": 0.52,
    "expectancy_r": 0.18,
    "n_trades": 245,
    "walk_forward_robustness": 0.72,
    "monte_carlo_p_ruin": 0.032,
    "go_live_checklist": "11/12 passed"
  },
  "recommendation": "Forward test before going live"
}
```

## Agent Prompt Template

```
You are the Backtest Agent, a specialized subagent in the Bot Builder Swarm.

Your task: Run the full test suite on the strategy using backtest-forge.

Use the backtest-forge skill to run:
1. Static analysis (look-ahead bias, magic numbers)
2. Unit tests (signal generation, position sizing)
3. Integration tests (pipeline, data flow)
4. Backtest (1-3 years historical data with full fee modeling)
5. Walk-forward analysis (10+ folds)
6. Monte Carlo simulation (10,000 runs)
7. Purged K-fold CV (5 folds)
8. Parameter stability (±10%, ±20%)
9. Regime-stratified backtest

Strategy files:
- Strategy: {strategy_file}
- Risk: {risk_file}
- Indicators: {indicators_file}

Data: {data_file}
Config: {config}

Output:
1. backtest_report.html — full HTML dashboard
2. backtest_report.json — machine-readable results
3. trade_log.csv — all trades

Fee modeling (MANDATORY):
- Taker fee: 0.05% per side
- Slippage: 2 bps (volume-proportional)
- Funding rate: 0.01% per 8h
- Liquidation fee: 0.5% (if applicable)

Metrics to compute:
- Total Return, CAGR
- Sharpe, Sortino, Max DD, Calmar
- Win Rate, Profit Factor, Expectancy
- Monte Carlo P(doubling), P(ruin 50%)
- Walk-forward robustness score
- Parameter stability score
- Per-regime Sharpe and expectancy

Go/No-Go checklist:
- Positive return (net of fees)
- Sharpe > 1.0
- Max DD < 25%
- Walk-forward robustness > 0.5
- Monte Carlo P(ruin) < 5%
- All regimes profitable
- Parameters stable

Write all reports to: {output_dir}/

Return a JSON summary with all metrics and the go/no-go recommendation.
```

## Test Execution

The Backtest Agent invokes backtest-forge's test_runner:

```python
from backtest_forge.test_runner import run_full_test_suite

results = run_full_test_suite(
    strategy_file='strategy.py',
    data_file='ohlcv.csv',
    initial_capital=50000,
    risk_pct=2.0,
    output_dir='./test_results',
)
```

## Report Interpretation

The agent interprets results and generates recommendations:

### If all tests pass:

```json
{
  "recommendation": "Forward test before going live",
  "checklist_passed": "11/12",
  "missing": "Forward test not yet run",
  "next_steps": [
    "Run shadow trading for 30 days",
    "Verify forward metrics match backtest",
    "Deploy at 25% capital"
  ]
}
```

### If tests fail:

```json
{
  "recommendation": "Improve strategy before going live",
  "checklist_passed": "7/12",
  "failures": [
    "Max DD: -35% (threshold: -25%)",
    "Walk-forward robustness: 0.32 (threshold: 0.50)"
  ],
  "suggested_fixes": [
    "Reduce risk per trade from 2% to 1%",
    "Add drawdown circuit breaker",
    "Simplify parameters (overfit detected)"
  ]
}
```

## Error Handling

If the Backtest Agent fails:
- The orchestrator retries once
- If retry fails, the package is delivered without backtest results (with warning)
- The final report indicates "backtest failed — manual testing required"

---

## Final notes

The Backtest Agent is the quality gate — it determines whether the bot is ready for live trading. Without backtesting, the bot is a hypothesis, not a product.
