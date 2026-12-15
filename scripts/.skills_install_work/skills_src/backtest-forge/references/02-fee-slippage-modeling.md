# 02 — Fee and Slippage Modeling: The Difference Between Fantasy and Reality

This file covers how to model trading costs accurately. Most backtests overstate returns by 30-100% because they ignore or under-model fees, slippage, and funding. This file teaches the honest math.

## Table of Contents

1. The Total Cost Equation
2. Taker Fees
3. Maker Fees
4. Slippage Models
5. Funding Rate
6. Liquidation Fees
7. The Realistic Cost Simulator
8. Why Most Backtests Are Fantasy

---

## 1. The Total Cost Equation

```
net_PnL = gross_PnL - taker_fees - maker_fees - slippage - funding - liquidation_fees

Where:
  gross_PnL = (exit_price - entry_price) × position_size [for LONG]
  taker_fees = sum of taker_fee × notional for each taker order
  maker_fees = sum of maker_fee × notional for each maker order
  slippage = sum of slippage_cost for each order
  funding = sum of funding payments for positions held across funding intervals
  liquidation_fees = sum of liquidation_fee × notional for liquidated positions
```

### Worked example

```
LONG trade on BTC perp:
  Entry: $60,000 (market order → taker)
  Exit: $60,300 (limit order → maker)
  Position size: 1 BTC
  Hold time: 16 hours (crosses 2 funding intervals)

Costs:
  Taker fee (entry): 0.05% × $60,000 = $30
  Maker fee (exit): 0.02% × $60,300 = $12.06
  Slippage (entry): 0.02% × $60,000 = $12 (linear model)
  Slippage (exit): $0 (limit order, no slippage)
  Funding (2 intervals × 0.01% × $60,000): $12

Total costs: $30 + $12.06 + $12 + $0 + $12 = $66.06

Gross PnL: ($60,300 - $60,000) × 1 = $300
Net PnL: $300 - $66.06 = $233.94

Cost ratio: $66.06 / $300 = 22%
```

The strategy that "made $300" actually made $234 — 22% less. For a scalp with $100 gross profit, the same costs would consume 66% of the profit.

---

## 2. Taker Fees

### When they apply

Taker fees apply when you place an order that executes immediately against the order book:
- Market orders (always taker)
- Limit orders that cross the spread (immediate execution)
- Stop-market orders when triggered

### Standard rates (as of 2024)

| Exchange | Taker Fee | Maker Fee |
|---|---|---|
| Binance USD-M | 0.0500% | 0.0200% |
| Bybit Linear | 0.0550% | 0.0200% |
| OKX | 0.0500% | 0.0200% |
| Hyperliquid | 0.0350% | -0.0010% (rebate) |

### Modeling in backtest

```python
def compute_taker_fee(notional: float, fee_rate: float = 0.0005) -> float:
    """Compute taker fee for an order."""
    return notional * fee_rate

# In the backtest engine:
entry_fee = compute_taker_fee(entry_price * position_size)
exit_fee = compute_taker_fee(exit_price * position_size)
total_fees = entry_fee + exit_fee
```

### VIP / tier discounts

Exchanges offer fee discounts for high-volume traders. For backtesting, use the standard rate (not VIP) to be conservative. If your strategy only works with VIP fees, it doesn't have a real edge.

---

## 3. Maker Fees

### When they apply

Maker fees apply when you place a limit order that rests on the order book and is filled by someone else:
- Limit orders that don't cross the spread immediately
- Post-only orders

### Why maker fees are lower

Maker orders provide liquidity to the order book. Exchanges reward this with lower fees (or even rebates on Hyperliquid).

### Modeling in backtest

```python
def compute_maker_fee(notional: float, fee_rate: float = 0.0002) -> float:
    """Compute maker fee for a limit order."""
    return notional * fee_rate

# In the backtest engine:
# If strategy uses limit orders for entry:
entry_fee = compute_maker_fee(entry_price * position_size)
```

### The maker order simulation problem

In a backtest, you don't know if a limit order would have filled. You must model this:

1. **Optimistic:** Assume the limit order fills if price touches the limit level.
2. **Pessimistic:** Assume the limit order fills only if price trades through the limit level by at least 1 tick.
3. **Realistic:** Use a probability model based on order book depth (advanced).

For most backtests, use the pessimistic model — it's more honest.

```python
def simulate_limit_fill(order_price: float, bar_high: float, bar_low: float,
                         side: str, fill_threshold_ticks: int = 1,
                         tick_size: float = 0.5) -> bool:
    """Simulate whether a limit order would have filled.
    
    Pessimistic model: price must trade through the order by fill_threshold_ticks.
    """
    if side == 'LONG':  # buy limit
        # Order fills if bar low <= order_price - fill_threshold_ticks * tick_size
        return bar_low <= order_price - fill_threshold_ticks * tick_size
    else:  # SHORT, sell limit
        return bar_high >= order_price + fill_threshold_ticks * tick_size
```

---

## 4. Slippage Models

Slippage is the difference between your expected fill price and actual fill price. It's caused by your order consuming liquidity from the order book.

### Model 1: Fixed slippage (simplest)

```python
def fixed_slippage(order_size: float, slippage_per_unit: float = 0.5) -> float:
    """Fixed slippage regardless of order size."""
    return order_size * slippage_per_unit
```

**Pros:** Simple, fast.
**Cons:** Unrealistic — large orders should slip more.

### Model 2: Linear slippage (most common)

```python
def linear_slippage(order_size: float, bar_volume: float, 
                     slippage_bps: float = 2.0) -> float:
    """Linear slippage proportional to order_size / bar_volume."""
    if bar_volume == 0:
        return float('inf')  # no liquidity
    
    impact = (order_size / bar_volume) * slippage_bps
    return order_size * impact / 10000  # convert bps to decimal
```

**Pros:** Order-size-aware, realistic for moderate sizes.
**Cons:** Doesn't capture non-linear impact of large orders.

### Model 3: Square-root slippage (advanced)

```python
def sqrt_slippage(order_size: float, bar_volume: float, 
                  slippage_coefficient: float = 0.1) -> float:
    """Square-root slippage model (Almgren-Chriss style).
    
    Used by institutional execution algorithms.
    Impact ~ sqrt(order_size / bar_volume)
    """
    if bar_volume == 0:
        return float('inf')
    
    participation_rate = order_size / bar_volume
    impact = slippage_coefficient * np.sqrt(participation_rate)
    return order_size * impact
```

**Pros:** Most realistic for large orders.
**Cons:** Requires calibration of `slippage_coefficient`.

### Model 4: Volume-proportional (recommended for backtests)

```python
def volume_proportional_slippage(order_notional: float, bar_volume_notional: float,
                                  max_slippage_bps: float = 5.0) -> float:
    """Slippage proportional to order size relative to bar volume.
    
    Caps at max_slippage_bps to prevent unrealistic values on tiny bars.
    """
    if bar_volume_notional == 0:
        return order_notional * max_slippage_bps / 10000
    
    participation = order_notional / bar_volume_notional
    slippage_bps = min(participation * 100, max_slippage_bps)  # cap at 5 bps
    return order_notional * slippage_bps / 10000
```

**Recommendation:** Use Model 4 (volume-proportional) for most backtests. It's realistic without requiring complex calibration.

### Default slippage parameters

For BTC perp on Binance (1h bars):
- `slippage_bps = 2.0` (0.02%) for moderate-size orders
- `max_slippage_bps = 5.0` (0.05%) cap

For ETH perp:
- `slippage_bps = 2.5` (slightly higher due to thinner book)

For altcoin perps (SOL, etc.):
- `slippage_bps = 5.0` (higher due to thinner liquidity)

---

## 5. Funding Rate

### When it applies

Funding is paid every 8 hours (00:00, 08:00, 16:00 UTC) on Binance, Bybit, OKX. Hyperliquid uses 1-hour funding. If your position is open at the funding timestamp, you pay (or receive) funding.

### The formula

```
funding_payment = position_notional × funding_rate

If funding_rate > 0: longs pay shorts
If funding_rate < 0: shorts pay longs
```

### Modeling in backtest

```python
def compute_funding(position_notional: float, position_side: str,
                     funding_rate: float, hold_periods: int) -> float:
    """Compute total funding paid over the hold period.
    
    Args:
        position_notional: position size × entry price
        position_side: 'LONG' or 'SHORT'
        funding_rate: per-interval funding rate (e.g., 0.0001 = 0.01%)
        hold_periods: number of funding intervals the position was held
    
    Returns:
        Total funding paid (positive = cost, negative = received)
    """
    if position_side == 'LONG':
        # Longs pay if funding > 0
        return position_notional * funding_rate * hold_periods
    else:  # SHORT
        # Shorts pay if funding < 0, receive if > 0
        return -position_notional * funding_rate * hold_periods
```

### Historical funding rates

For accurate backtests, use historical funding rates (not a fixed 0.01%). Funding varies significantly:
- Normal market: 0.005% to 0.015% per 8h
- Bull market (overcrowded longs): 0.05% to 0.10% per 8h
- Bear market (overcrowded shorts): -0.05% to -0.10% per 8h

### Data sources

- Binance: `GET /fapi/v1/fundingRate?symbol=BTCUSDT&startTime=...&endTime=...`
- Bybit: `GET /v5/market/funding/history?category=linear&symbol=BTCUSDT`
- OKX: `GET /api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP`

### Simplification for backtests

If you don't have historical funding data, use these conservative defaults:
- Bull market periods: 0.03% per 8h (longs pay)
- Bear market periods: -0.02% per 8h (shorts pay)
- Range periods: 0.01% per 8h

---

## 6. Liquidation Fees

### When they apply

If your position is liquidated (stop loss fails to execute, or gap move), the exchange charges a liquidation fee on top of your loss.

### Standard rates

- Binance: 0.50% of notional
- Bybit: 0.50% of notional
- OKX: 0.50% of notional

### Modeling in backtest

```python
def compute_liquidation_fee(position_notional: float, 
                             liquidation_fee_rate: float = 0.005) -> float:
    """Compute liquidation fee if position is liquidated."""
    return position_notional * liquidation_fee_rate
```

### When to model liquidation

- If your backtest has any trades where the loss exceeds the planned stop (gap moves)
- If your strategy uses high leverage (>10x)
- If you're trading during high-volatility events (CPI, FOMC)

For most backtests with reasonable stops (1-2 ATR), liquidation is rare. But it should be modeled for completeness.

---

## 7. The Realistic Cost Simulator

```python
import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional


@dataclass
class CostModel:
    """Trading cost model."""
    taker_fee: float = 0.0005  # 0.05%
    maker_fee: float = 0.0002  # 0.02%
    slippage_bps: float = 2.0  # 0.02%
    max_slippage_bps: float = 5.0  # 0.05% cap
    funding_rate: float = 0.0001  # 0.01% per 8h
    funding_interval_hours: int = 8
    liquidation_fee: float = 0.005  # 0.5%


@dataclass
class TradeCosts:
    """Costs for a single trade."""
    entry_fee: float
    exit_fee: float
    entry_slippage: float
    exit_slippage: float
    funding: float
    liquidation_fee: float
    
    @property
    def total(self) -> float:
        return (self.entry_fee + self.exit_fee + 
                self.entry_slippage + self.exit_slippage +
                self.funding + self.liquidation_fee)


def compute_trade_costs(
    entry_price: float,
    exit_price: float,
    position_size: float,
    side: str,  # 'LONG' or 'SHORT'
    entry_type: str,  # 'market' or 'limit'
    exit_type: str,  # 'market' or 'limit'
    entry_bar_volume: float,
    exit_bar_volume: float,
    hold_hours: float,
    model: CostModel,
    liquidated: bool = False,
) -> TradeCosts:
    """Compute all costs for a trade."""
    entry_notional = entry_price * position_size
    exit_notional = exit_price * position_size
    
    # Fees
    entry_fee = entry_notional * (model.taker_fee if entry_type == 'market' else model.maker_fee)
    exit_fee = exit_notional * (model.taker_fee if exit_type == 'market' else model.maker_fee)
    
    # Slippage (only for market orders)
    entry_slippage = 0.0
    if entry_type == 'market' and entry_bar_volume > 0:
        participation = entry_notional / entry_bar_volume
        slippage_bps = min(participation * 100, model.max_slippage_bps)
        entry_slippage = entry_notional * slippage_bps / 10000
    
    exit_slippage = 0.0
    if exit_type == 'market' and exit_bar_volume > 0:
        participation = exit_notional / exit_bar_volume
        slippage_bps = min(participation * 100, model.max_slippage_bps)
        exit_slippage = exit_notional * slippage_bps / 10000
    
    # Funding
    funding_intervals = hold_hours / model.funding_interval_hours
    if side == 'LONG':
        funding = entry_notional * model.funding_rate * funding_intervals
    else:
        funding = -entry_notional * model.funding_rate * funding_intervals
    
    # Liquidation
    liq_fee = entry_notional * model.liquidation_fee if liquidated else 0.0
    
    return TradeCosts(
        entry_fee=entry_fee,
        exit_fee=exit_fee,
        entry_slippage=entry_slippage,
        exit_slippage=exit_slippage,
        funding=funding,
        liquidation_fee=liq_fee,
    )


def compute_net_pnl(
    entry_price: float,
    exit_price: float,
    position_size: float,
    side: str,
    costs: TradeCosts,
) -> float:
    """Compute net PnL after all costs."""
    if side == 'LONG':
        gross_pnl = (exit_price - entry_price) * position_size
    else:
        gross_pnl = (entry_price - exit_price) * position_size
    
    return gross_pnl - costs.total
```

### Example usage

```python
model = CostModel(
    taker_fee=0.0005,
    maker_fee=0.0002,
    slippage_bps=2.0,
    funding_rate=0.0001,
)

costs = compute_trade_costs(
    entry_price=60000,
    exit_price=60300,
    position_size=1.0,
    side='LONG',
    entry_type='market',
    exit_type='limit',
    entry_bar_volume=500000,  # $500k volume on entry bar
    exit_bar_volume=450000,
    hold_hours=16,  # crossed 2 funding intervals
    model=model,
)

print(f"Gross PnL: ${(60300 - 60000) * 1:.2f}")
print(f"Total costs: ${costs.total:.2f}")
print(f"Net PnL: ${compute_net_pnl(60000, 60300, 1.0, 'LONG', costs):.2f}")
print(f"Cost ratio: {costs.total / 300 * 100:.1f}%")
```

---

## 8. Why Most Backtests Are Fantasy

### The 30-100% overstatement

A strategy that backtests at +50% gross typically produces:
- **+35% net** with proper fee modeling (30% overstatement)
- **+15% net** with proper fee + slippage modeling (70% overstatement)
- **+5% net** with proper fee + slippage + funding modeling (90% overstatement)

The 5% net is the honest number. The 50% gross is the fantasy.

### Common fantasy patterns

1. **No fees at all** — "Look, 200% return!" → Reality: 20% after fees
2. **Taker fees only, no slippage** — "100% return!" → Reality: 40% after slippage
3. **No funding** — "I held for a week and made 10%!" → Reality: 8% after funding
4. **Optimistic limit fills** — "All my limit orders filled!" → Reality: 60% fill rate, rest missed
5. **No liquidation modeling** — "I never get liquidated!" → Reality: 1-2 liquidations per year during black swans

### The honest backtest checklist

- [ ] Taker fees modeled (0.05% per side)
- [ ] Maker fees modeled (0.02% per side, if limit orders used)
- [ ] Slippage modeled (volume-proportional, 2-5 bps)
- [ ] Funding rate modeled (historical, not fixed 0.01%)
- [ ] Liquidation fees modeled (0.5% on liquidated positions)
- [ ] Limit order fill probability modeled (pessimistic)
- [ ] All costs deducted from gross PnL to compute net PnL
- [ ] All metrics (Sharpe, drawdown, etc.) computed on NET PnL, not gross

If any box is unchecked, the backtest is fantasy.

---

## Final notes

Fee and slippage modeling is what separates honest backtests from fantasy. A strategy that returns 50% gross might return 5% net — and that 5% is the number that matters for live trading.

The next file (`references/03-advanced-metrics.md`) covers the performance metrics that should be computed on the net PnL.
