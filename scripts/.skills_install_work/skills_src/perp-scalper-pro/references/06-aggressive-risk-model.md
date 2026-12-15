# 06 — Aggressive Risk Model: 2-3% Risk, Survivable

This file covers the aggressive risk model that perp-scalper-pro uses. Standard professional risk is 1% per trade; this skill uses 2-3%. This is justified by the scalping context (quick exits, frequent trades, small R per trade) but requires the discipline of the 5% daily DD limit to be survivable.

## Table of Contents

1. Why 2-3% Risk Is Justified for Scalping
2. The Position Size Formula
3. Leverage Calculation
4. Daily DD Limit: The Safety Net
5. Compounding Strategy
6. Drawdown Recovery Protocol
7. R-Multiple Accounting
8. Code: Position Sizer

---

## 1. Why 2-3% Risk Is Justified for Scalping

### The standard 1% rule

Most professional traders risk 1% of account per trade. On a $50,000 account, that's $500 per trade. This is conservative and survivable — you can lose 50 trades in a row before losing half your account.

### Why scalping is different

1. **Quick exits** — A scalp is in the market for 5-15 minutes. The capital is at risk for a short time. Annualized, the risk-per-trade is much lower than a swing trade held for days.
2. **Frequent trades** — A scalper takes 5-20 trades per day. At 1% risk, the daily capital at risk is 5-20% of account. But each trade is closed quickly, so the actual drawdown risk per day is bounded by stop losses, not notional.
3. **Small R per trade** — Scalp stops are tight (0.5-1.5 ATR). The dollar risk per trade is small even at 2% of account.
4. **Fee math** — At 1% risk with 0.3% targets, the dollar profit per winning trade is too small to justify the screen time. At 2% risk, the profit is meaningful.

### The math of survivability at 2% risk

```
Account: $50,000
Risk per trade: 2% = $1,000
Stop distance: ~0.3% of price (e.g., $180 on BTC at $60,000)
Position size: $1,000 / $180 = 5.56 BTC
Notional: 5.56 × $60,000 = $333,600
Leverage: $333,600 / $50,000 = 6.67x
```

At 6.67x leverage, a 15% adverse move would liquidate the position. But the stop is at 0.3% — the position is closed long before liquidation. The leverage is a function of the tight stop, not a choice variable.

### Daily DD limit

At 2% risk per trade with 5% daily DD limit:
- Max trades before daily stop = 5% / 2% = 2.5 → daily stop after 3 consecutive losses
- At 50% win rate: P(3 losses in a row) = 12.5% → expected every ~8 trading days
- At 60% win rate (good scalper): P(3 losses) = 6.4% → every ~16 trading days

The 5% daily DD limit means the worst day is -5%. Compare to standard 1% risk / 3% daily limit:
- Worst day at standard: -3%
- Worst day at aggressive: -5%
- Difference: 2% additional risk on bad days

In exchange, the aggressive model produces 2x the profit on good days. Over time, the aggressive model outperforms if the win rate is maintained above 50%.

---

## 2. The Position Size Formula

### The formula

```
position_size_coin = (account_equity × risk_pct / 100) / stop_distance

Where:
  account_equity: current account equity in USD
  risk_pct: risk per trade as % (2.0 for aggressive, 3.0 for very aggressive)
  stop_distance: |entry - stop| in price units
```

### Worked example

```
Account: $50,000
Risk: 2%
Entry: $60,150
Stop: $59,955 (1.5 ATR with ATR = $130)
Stop distance: $60,150 - $59,955 = $195

Risk amount: $50,000 × 0.02 = $1,000
Position size: $1,000 / $195 = 5.128 BTC
Notional: 5.128 × $60,150 = $308,448
Leverage: $308,448 / $50,000 = 6.17x
Margin required (at 6.17x): $308,448 / 6.17 = $50,000 (all of account)
```

Wait — the margin required equals the entire account? That's because at 2% risk with a 0.3% stop, the notional is 6.17x the account. To hold this position, you need 1/6.17 = 16.2% of the notional as margin (at 6.17x leverage).

Actually:
```
Margin required = notional / leverage = $308,448 / 6.17 = $50,000
```

This uses the entire account as margin. That's fine — the risk is still only $1,000 (the stop loss). The rest of the margin is returned when the position closes.

### Important: Risk ≠ Margin

- **Risk** = amount lost if stop is hit = $1,000 (2% of account)
- **Margin** = capital locked to hold the position = $50,000 (the entire account, used as collateral)

These are different. The risk is bounded by the stop loss. The margin is just collateral — it's returned when the position closes.

### If the account is smaller

```
Account: $5,000
Risk: 2% = $100
Stop distance: $195

Position size: $100 / $195 = 0.513 BTC
Notional: 0.513 × $60,150 = $30,824
Leverage: $30,824 / $5,000 = 6.17x (same!)
Margin required: $30,824 / 6.17 = $5,000
```

The leverage is the same because the stop distance as a % of price is the same. The dollar amounts scale with account size.

---

## 3. Leverage Calculation

Leverage is a *consequence* of position size and margin, not a choice variable.

### The formula

```
leverage = position_notional / margin_used

Where:
  position_notional = position_size_coin × entry_price
  margin_used = capital allocated as collateral
```

### How to choose leverage

You don't choose leverage. You choose risk %, and leverage falls out:

```
Given:
  risk_pct = 2%
  stop_distance_pct = 0.3% (i.e., stop is 0.3% from entry)
  account_equity = $50,000

Then:
  position_notional = (account_equity × risk_pct) / stop_distance_pct
                    = ($50,000 × 0.02) / 0.003
                    = $1,000 / 0.003
                    = $333,333

  leverage = position_notional / account_equity
           = $333,333 / $50,000
           = 6.67x
```

### Typical leverage for scalping

| Stop distance (% of price) | Risk 2% | Risk 3% |
|---|---|---|
| 0.15% (very tight) | 13.3x | 20x |
| 0.30% (typical) | 6.7x | 10x |
| 0.50% (wider) | 4.0x | 6.0x |
| 1.00% (swing-like) | 2.0x | 3.0x |

For 1m/5m scalping with 0.3% stops, expect 6-10x leverage. This is normal and safe — the stop loss protects you, not the leverage level.

### The liquidation distance

At 6.7x leverage, the liquidation price is approximately:
- For a long at $60,000: $60,000 × (1 - 1/6.7 + 0.005) = $60,000 × 0.855 = $51,300

That's a 14.5% adverse move. Your stop at $59,805 (0.3% away) is nowhere near liquidation. Leverage is not the risk — the stop loss is the risk.

---

## 4. Daily DD Limit: The Safety Net

### The 5% hard cap

```
If daily_pnl_pct <= -5%:
  STOP TRADING for the rest of the day
  
At 2% risk per trade:
  -5% / 2% = 2.5 → stop after 3 consecutive losses

At 3% risk per trade:
  -5% / 3% = 1.67 → stop after 2 consecutive losses
```

### The 50% warning

At -2.5% daily P&L (50% of the limit):
- Issue a warning (not enforced)
- Recommend reducing position size by 50%
- Recommend being more selective with setups

### The daily reset

The daily DD limit resets at 00:00 UTC (or your trading day boundary). Yesterday's losses do not affect today's limit. This prevents "tilt cascades" from carrying over.

### Why 5% and not 3%?

The standard daily DD limit is 3% (for 1% risk per trade). For aggressive scalping at 2-3% risk:
- 3% daily limit / 2% risk = 1.5 → stop after 2 losses
- 3% daily limit / 3% risk = 1.0 → stop after 1 loss

That's too restrictive — you'd stop trading after 1-2 losses, which happens regularly even for winning traders. The 5% limit allows 2-3 losses before stopping, which is the natural rhythm of scalping.

### Why not 10%?

At 10% daily DD limit:
- 10% / 2% = 5 consecutive losses before stop
- At 50% win rate: P(5 losses) = 3.1% → every ~32 trading days

That's too loose. A 10% daily loss is account-damaging. The recovery from -10% requires +11.1% to break even — multiple good days.

5% is the sweet spot: tight enough to prevent disaster, loose enough to allow normal scalping rhythm.

---

## 5. Compounding Strategy

As the account grows, position sizes grow proportionally. This is "geometric compounding" — the secret to long-term wealth building.

### The formula

```
position_size = (account_equity × risk_pct) / stop_distance

As account_equity grows, position_size grows proportionally.
```

### Example

```
Month 1: Account = $50,000, Risk = $1,000 per trade
Month 2 (after +10%): Account = $55,000, Risk = $1,100 per trade
Month 3 (after +10%): Account = $60,500, Risk = $1,210 per trade
...
Month 12 (after +10% monthly): Account = $156,920, Risk = $3,138 per trade
```

At 10% monthly (aggressive but achievable for a good scalper), the account 3x in a year.

### When to stop compounding

- **Drawdown protocol:** At -10% from peak, reduce risk by 50% (from 2% to 1%). At -20% from peak, stop trading.
- **Withdrawal threshold:** When account reaches 2x initial, withdraw 50% of profits to self-custody. This locks in gains and reduces psychological pressure.

### The anti-martingale rule

NEVER increase risk after a loss. That's martingale — the gambler's fallacy that has destroyed more accounts than any other pattern. Risk stays constant (or decreases in drawdown). It only increases when the account grows.

---

## 6. Drawdown Recovery Protocol

When in drawdown, reduce risk. This is the "trade smaller when losing" rule.

### The protocol

```
Drawdown from peak:
  0-5%: Normal risk (2-3%)
  5-10%: Reduced risk (1-1.5%)
  10-15%: Minimal risk (0.5%)
  15-20%: Stop trading for 1 week
  20%+: Stop trading indefinitely, full system review
```

### Implementation

```python
def get_adjusted_risk_pct(account_equity: float, peak_equity: float,
                          base_risk_pct: float = 2.0) -> float:
    """Compute risk % adjusted for drawdown."""
    if peak_equity <= 0:
        return 0.0
    
    drawdown_pct = (peak_equity - account_equity) / peak_equity * 100
    
    if drawdown_pct < 5:
        return base_risk_pct  # normal
    elif drawdown_pct < 10:
        return base_risk_pct * 0.5  # half
    elif drawdown_pct < 15:
        return base_risk_pct * 0.25  # quarter
    else:
        return 0.0  # stop trading
```

### Why this matters

A 20% drawdown requires a 25% gain to recover. A 50% drawdown requires a 100% gain. The deeper the drawdown, the harder the recovery. Reducing risk in drawdowns:
1. Slows the drawdown (smaller losses per trade)
2. Preserves capital for recovery
3. Reduces psychological pressure

The protocol is automatic — no emotional decision required.

---

## 7. R-Multiple Accounting

Every trade is recorded as an R-multiple (profit/loss as a multiple of initial risk). This normalizes for position size and makes trades comparable.

### The formula

```
R = (exit_price - entry_price) / (entry_price - stop_price)   [for LONG]
R = (entry_price - exit_price) / (stop_price - entry_price)   [for SHORT]
```

### Worked example

```
Long entry: $60,000
Stop: $59,800 (stop distance = $200)
Exit at TP1: $60,100
R = ($60,100 - $60,000) / $200 = 0.5R ✓ (matches TP1 = 0.5R)
```

### Tracking expectancy

```
Expectancy = (win_rate × avg_win_R) - (loss_rate × avg_loss_R)

Where:
  win_rate + loss_rate = 1
  avg_loss_R = -1.0 (assuming stops are hit cleanly)
```

### Healthy scalping expectancy

- **Win rate:** 50-55%
- **Average win:** 1.0-1.2R (due to 3-tier TP structure)
- **Average loss:** -1.0R
- **Expectancy:** 0.0-0.2R per trade

At 0.1R expectancy with 10 trades per day at 2% risk:
- Daily expected return: 0.1R × 10 × 2% = 2% per day
- Annualized (250 trading days): ~500% (before compounding effects)

This is the theoretical edge. In practice, expect 30-50% of theoretical due to:
- Slippage beyond backtested assumptions
- Filters rejecting some good trades
- Psychological errors (moving stops, skipping setups)

---

## 8. Code: Position Sizer

```python
#!/usr/bin/env python3
"""Position sizer for aggressive scalping."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class PositionSize:
    """Position sizing result."""
    account_equity: float
    risk_pct: float
    risk_dollars: float
    stop_distance: float
    position_size_coin: float
    position_notional: float
    leverage: float
    margin_required: float


def compute_position_size(
    account_equity: float,
    risk_pct: float,
    entry_price: float,
    stop_price: float,
    max_leverage: float = 20.0,
) -> PositionSize:
    """Compute position size for a scalp.
    
    Args:
        account_equity: current account equity in USD
        risk_pct: risk per trade as % (2.0 for aggressive, 3.0 for very aggressive)
        entry_price: entry price
        stop_price: stop loss price
        max_leverage: hard cap on leverage (default 20x)
    
    Returns:
        PositionSize dataclass
    """
    if account_equity <= 0:
        raise ValueError("account_equity must be positive")
    if risk_pct <= 0 or risk_pct > 5:
        raise ValueError("risk_pct must be in (0, 5]")
    if entry_price <= 0 or stop_price <= 0:
        raise ValueError("prices must be positive")
    
    stop_distance = abs(entry_price - stop_price)
    if stop_distance == 0:
        raise ValueError("stop_distance cannot be zero")
    
    # Risk amount
    risk_dollars = account_equity * risk_pct / 100
    
    # Position size
    position_size_coin = risk_dollars / stop_distance
    
    # Notional
    position_notional = position_size_coin * entry_price
    
    # Leverage
    leverage = position_notional / account_equity
    
    # Cap leverage if exceeds max
    if leverage > max_leverage:
        leverage = max_leverage
        position_notional = account_equity * leverage
        position_size_coin = position_notional / entry_price
        # Note: this increases risk beyond the target. Warn the user.
        actual_risk = stop_distance * position_size_coin
        actual_risk_pct = actual_risk / account_equity * 100
        print(f"WARNING: Leverage capped at {max_leverage}x. "
              f"Actual risk: {actual_risk_pct:.2f}% (target was {risk_pct}%)")
    
    # Margin required
    margin_required = position_notional / leverage if leverage > 0 else position_notional
    
    return PositionSize(
        account_equity=account_equity,
        risk_pct=risk_pct,
        risk_dollars=risk_dollars,
        stop_distance=stop_distance,
        position_size_coin=position_size_coin,
        position_notional=position_notional,
        leverage=leverage,
        margin_required=margin_required,
    )


def get_drawdown_adjusted_risk(
    account_equity: float,
    peak_equity: float,
    base_risk_pct: float = 2.0,
) -> float:
    """Get risk % adjusted for current drawdown."""
    if peak_equity <= 0:
        return 0.0
    
    drawdown_pct = (peak_equity - account_equity) / peak_equity * 100
    
    if drawdown_pct < 5:
        return base_risk_pct
    elif drawdown_pct < 10:
        return base_risk_pct * 0.5
    elif drawdown_pct < 15:
        return base_risk_pct * 0.25
    else:
        return 0.0  # stop trading


# Self-test
if __name__ == '__main__':
    # Example: 2% risk scalp on BTC
    result = compute_position_size(
        account_equity=50000,
        risk_pct=2.0,
        entry_price=60150,
        stop_price=59955,
    )
    print(f"Account: ${result.account_equity:,.2f}")
    print(f"Risk: {result.risk_pct}% = ${result.risk_dollars:,.2f}")
    print(f"Stop distance: ${result.stop_distance:.2f}")
    print(f"Position size: {result.position_size_coin:.4f} BTC")
    print(f"Notional: ${result.position_notional:,.2f}")
    print(f"Leverage: {result.leverage:.2f}x")
    print(f"Margin required: ${result.margin_required:,.2f}")
```

---

## Final notes

The aggressive risk model (2-3% per trade, 5% daily DD limit) is what makes perp-scalper-pro worthwhile. At 1% risk, scalping produces too little profit to justify the screen time. At 5%+ risk, it's gambling. The 2-3% range is the sweet spot — aggressive enough to be profitable, survivable enough to last.

The next file (`references/07-integration-with-ecosystem.md`) covers how this skill fits with the other 3 skills in the ecosystem.
