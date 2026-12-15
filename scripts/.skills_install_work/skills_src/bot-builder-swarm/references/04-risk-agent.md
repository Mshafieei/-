# 04 — Risk Agent

This file defines the Risk Agent — the subagent that designs the risk management module.

## Agent Role

**Name:** Risk Agent
**Skill used:** futures-trading-pro (risk math)
**Phase:** 2 (After Strategy Agent)

## Input

```json
{
  "strategy": {
    "file": "strategy.py",
    "params": {
      "atr_period": 14,
      "risk_pct": 2.0
    }
  },
  "account": {
    "equity": 50000,
    "max_daily_dd": 5.0,
    "max_concurrent_positions": 1
  },
  "task_id": "risk_agent_001"
}
```

## Output

```json
{
  "status": "success",
  "artifacts": {
    "risk_manager_py": "path/to/risk_manager.py",
    "risk_config": "path/to/risk_config.json"
  },
  "risk_summary": {
    "risk_per_trade": "2.0%",
    "daily_dd_limit": "5.0%",
    "position_sizing": "risk-first (not leverage-first)",
    "drawdown_protocol": "cascading (reduce 50% at -10% DD, stop at -20%)",
    "kelly_fraction": "quarter Kelly (0.25x)"
  }
}
```

## Agent Prompt Template

```
You are the Risk Agent, a specialized subagent in the Bot Builder Swarm.

Your task: Design the risk management module for the strategy.

Use the futures-trading-pro skill (references/04-risk-and-position-sizing.md) to:
1. Design position sizing (risk-first, not leverage-first)
2. Compute Kelly fraction based on expected strategy parameters
3. Design drawdown protocol (cascading size reduction)
4. Set daily DD limit and circuit breaker
5. Implement position size calculator

Strategy parameters:
- Risk per trade: {risk_pct}%
- Account equity: ${equity}
- Max daily DD: {max_daily_dd}%
- Max concurrent positions: {max_positions}

Output:
1. risk_manager.py — with the following interface:

   def compute_position_size(account_equity, risk_pct, entry_price, stop_price):
       """Compute position size from risk %."""
   
   def get_drawdown_adjusted_risk(current_drawdown, base_risk_pct):
       """Reduce risk based on current drawdown."""
   
   def check_daily_dd_limit(today_pnl, account_equity, max_daily_dd):
       """Check if daily DD limit is hit."""

2. risk_config.json — risk parameters

Risk model requirements:
- Risk-first sizing (position_size = risk_amount / stop_distance)
- Leverage is a consequence, not a choice
- Quarter Kelly for crypto futures
- Cascading drawdown protocol
- Daily DD hard stop

Write all files to: {output_dir}/

Return a JSON summary of the risk management design.
```

## Risk Management Design

### Position Sizing

```python
def compute_position_size(account_equity, risk_pct, entry_price, stop_price):
    """Risk-first position sizing."""
    risk_amount = account_equity * risk_pct / 100
    stop_distance = abs(entry_price - stop_price)
    if stop_distance == 0:
        return 0
    position_size = risk_amount / stop_distance
    return position_size
```

### Drawdown Protocol

```python
def get_drawdown_adjusted_risk(current_drawdown_pct, base_risk_pct=2.0):
    """Cascading drawdown protocol."""
    if current_drawdown_pct < 5:
        return base_risk_pct  # normal
    elif current_drawdown_pct < 10:
        return base_risk_pct * 0.5  # half size
    elif current_drawdown_pct < 15:
        return base_risk_pct * 0.25  # quarter size
    else:
        return 0  # stop trading
```

### Daily DD Limit

```python
def check_daily_dd_limit(today_pnl_dollars, account_equity, max_daily_dd_pct=5.0):
    """Check if daily DD limit is hit."""
    daily_pnl_pct = (today_pnl_dollars / account_equity) * 100
    if daily_pnl_pct <= -max_daily_dd_pct:
        return {'stop_trading': True, 'reason': f'Daily DD limit hit: {daily_pnl_pct:.2f}%'}
    return {'stop_trading': False}
```

## Integration

The risk_manager.py is imported by strategy.py:

```python
from risk_manager import compute_position_size, get_drawdown_adjusted_risk

# In strategy execution:
position_size = compute_position_size(
    account_equity=50000,
    risk_pct=2.0,
    entry_price=60150,
    stop_price=59955
)
```

## Error Handling

If the Risk Agent fails:
- The orchestrator retries once
- If retry fails, the strategy uses default risk settings (1% risk, 3% daily DD)
- The final report indicates that custom risk management was not available

---

## Final notes

The Risk Agent is what keeps the bot alive. A good strategy with bad risk management will blow up the account. The Risk Agent ensures position sizing is correct, drawdowns are managed, and the daily DD limit is enforced.
