# 05 — Filters and Gates: The 5 Mandatory Filters

This file covers the 5 filters that gate every signal before it fires. A scalper without filters is a gambler. These filters are non-negotiable — if any fails, the signal is WAIT regardless of how good the setup looks.

## Table of Contents

1. Why Filters Matter More Than Setups
2. Filter 1: Volatility Filter
3. Filter 2: Spread Filter
4. Filter 3: News Filter
5. Filter 4: Time Filter
6. Filter 5: Daily DD Filter
7. The Filter Pipeline
8. Code: Filter Check Module

---

## 1. Why Filters Matter More Than Setups

A perfect setup in the wrong market context will lose money. Examples:

- **Sweep+CHoCH during CPI release** — Price will gap through your stop. Stop loss becomes meaningless.
- **FVG fill at 3 AM UTC** — No liquidity. Spread is 0.15%. You lose 0.15% on entry alone.
- **Volume breakout when ATR is at 90th percentile** — Market is already too volatile. Your stop will be hit by noise.
- **6th scalp of the day after 5 losses** — You are tilted. The next trade will be revenge.

Filters prevent these scenarios. They do not improve your win rate on good trades — they prevent you from taking bad trades. The net effect on profitability is larger than any setup improvement.

### The 80/20 of scalping profitability

- 80% of scalping profitability comes from **NOT trading** when conditions are bad
- 20% comes from setup quality

Most retail scalpers focus on the 20% (finding better setups) and ignore the 80% (filtering bad conditions). This is why they lose.

---

## 2. Filter 1: Volatility Filter

### Purpose

Ensure the market has enough volatility to overcome fees, but not so much that stops are meaningless.

### Threshold

```
ATR Percentile (90-day rolling rank) must be in [30, 80]

Below 30: Market is too dead. Fee-to-range ratio is too high.
Above 80: Market is too volatile. Stops will be killed by noise.
```

### Computation

```python
def volatility_filter(atr: pd.Series, lookback: int = 90) -> dict:
    """Check volatility filter.
    
    Returns: {atr_percentile, passed, reason}
    """
    current_atr = atr.iloc[-1]
    percentile = atr.rolling(lookback).rank(pct=True).iloc[-1] * 100
    
    if percentile < 30:
        return {
            'atr_percentile': float(percentile),
            'passed': False,
            'reason': f'volatility_too_low ({percentile:.0f}th percentile, need >=30)',
        }
    elif percentile > 80:
        return {
            'atr_percentile': float(percentile),
            'passed': False,
            'reason': f'volatility_too_high ({percentile:.0f}th percentile, need <=80)',
        }
    else:
        return {
            'atr_percentile': float(percentile),
            'passed': True,
            'reason': f'volatility_normal ({percentile:.0f}th percentile)',
        }
```

### Why these thresholds?

- **< 30th percentile:** ATR is in the bottom 30% of the last 90 days. Bars are 0.05-0.1% of price. Fee ratio > 0.5. Math is against you.
- **> 80th percentile:** ATR is in the top 20%. Bars are 0.4-0.8% of price. Stops at 1.5 ATR = 0.6-1.2% — too wide for scalping. Noise dominates.

The 30-80 range captures the "Goldilocks zone" where scalping is profitable.

---

## 3. Filter 2: Spread Filter

### Purpose

Ensure the bid-ask spread is narrow enough that fees + slippage do not consume the trade edge.

### Threshold

```
Spread as % of price must be < 0.05%

0.05% spread + 0.10% taker fees = 0.15% round-trip cost
On a 0.3% target, that's 50% of gross profit — too much.
```

### Computation

```python
def spread_filter(best_bid: float, best_ask: float, mid_price: float) -> dict:
    """Check spread filter.
    
    Args:
        best_bid: current best bid price
        best_ask: current best ask price
        mid_price: mid price (or use last trade price)
    
    Returns: {spread_pct, passed, reason}
    """
    if mid_price <= 0:
        return {'spread_pct': float('inf'), 'passed': False, 'reason': 'invalid_price'}
    
    spread = best_ask - best_bid
    spread_pct = (spread / mid_price) * 100
    
    if spread_pct >= 0.05:
        return {
            'spread_pct': float(spread_pct),
            'passed': False,
            'reason': f'spread_too_wide ({spread_pct:.3f}%, need <0.05%)',
        }
    else:
        return {
            'spread_pct': float(spread_pct),
            'passed': True,
            'reason': f'spread_ok ({spread_pct:.3f}%)',
        }
```

### Implementation note

You need real-time order book data for this filter. The filter cannot be backtested without historical spread data (which most exchanges do not provide for free).

**Workaround for backtesting:** Assume spread = 0.02% (typical for liquid BTC perp during normal hours). Add a 0.01% slippage buffer. This is not perfect but approximates reality.

### Why 0.05%?

On a 0.5% scalp target:
- Spread: 0.05%
- Taker fees (round-trip): 0.10%
- Total cost: 0.15%
- Net profit: 0.35% (70% of gross)

That's acceptable. At 0.10% spread:
- Total cost: 0.20%
- Net profit: 0.30% (60% of gross)

Still acceptable but marginal. Above 0.10%, the math breaks down.

---

## 4. Filter 3: News Filter

### Purpose

Avoid trading during scheduled macro news releases that produce extreme volatility and slippage.

### Threshold

```
No new trades within 5 minutes BEFORE or AFTER scheduled high-impact events:
- CPI (Consumer Price Index) — monthly
- FOMC (Federal Open Market Committee) — 8x per year
- NFP (Non-Farm Payrolls) — monthly
- PCE (Personal Consumption Expenditures) — monthly
- FOMC Minutes — 8x per year
- Powell/Yellen speeches — irregular
```

### Computation

```python
from datetime import datetime, timedelta
from typing import List, Dict

def news_filter(news_calendar: List[Dict], current_time: datetime,
                buffer_minutes: int = 5) -> dict:
    """Check news filter.
    
    Args:
        news_calendar: list of {time, event, impact} dicts
        current_time: UTC datetime
        buffer_minutes: no-trade window before/after event
    
    Returns: {next_event_minutes, passed, reason}
    """
    high_impact_events = [e for e in news_calendar if e.get('impact') == 'high']
    
    for event in high_impact_events:
        event_time = event['time'] if isinstance(event['time'], datetime) else \
                     datetime.fromisoformat(event['time'])
        
        time_to_event = (event_time - current_time).total_seconds() / 60
        time_since_event = (current_time - event_time).total_seconds() / 60
        
        # Within buffer before event
        if -buffer_minutes <= time_to_event <= 0:
            return {
                'next_event_minutes': float(time_to_event),
                'event_name': event.get('event', 'unknown'),
                'passed': False,
                'reason': f'news_imminent ({event.get("event")}, {abs(time_to_event):.0f}min)',
            }
        
        # Within buffer after event
        if 0 <= time_since_event <= buffer_minutes:
            return {
                'next_event_minutes': float(-time_since_event),
                'event_name': event.get('event', 'unknown'),
                'passed': False,
                'reason': f'news_recent ({event.get("event")}, {time_since_event:.0f}min ago)',
            }
    
    # Find next event for reporting
    future_events = [e for e in high_impact_events if 
                     (e['time'] if isinstance(e['time'], datetime) else 
                      datetime.fromisoformat(e['time'])) > current_time]
    
    if future_events:
        next_event = min(future_events, key=lambda e: 
                         e['time'] if isinstance(e['time'], datetime) else
                         datetime.fromisoformat(e['time']))
        next_time = next_event['time'] if isinstance(next_event['time'], datetime) else \
                    datetime.fromisoformat(next_event['time'])
        minutes_to_next = (next_time - current_time).total_seconds() / 60
    else:
        minutes_to_next = 999  # no upcoming events
    
    return {
        'next_event_minutes': float(minutes_to_next),
        'passed': True,
        'reason': f'no_news ({minutes_to_next:.0f}min to next event)',
    }
```

### Why 5 minutes?

- **Before:** 5 minutes gives you time to close existing positions or reduce size before the print.
- **After:** The first 5 minutes after a CPI/FOMC release are pure chaos. Spreads widen to 0.5%+, stops slip 0.5-1%, and the direction is often a fake-out before the real move.

For FOMC (the most volatile), consider extending the buffer to 15 minutes before and 30 minutes after.

---

## 5. Filter 4: Time Filter

### Purpose

Avoid trading during low-liquidity hours when spreads are wide and setups are unreliable.

### Threshold

```
Block trading during: 02:00 - 05:00 UTC (Asia dead zone)

This is when:
- European markets are closed
- US markets are closed
- Asian markets are in the dead middle of their session
- Liquidity is at its lowest
- Spreads are widest
```

### Computation

```python
from datetime import datetime

def time_filter(current_time: datetime) -> dict:
    """Check time filter.
    
    Args:
        current_time: UTC datetime
    
    Returns: {utc_hour, passed, reason}
    """
    hour = current_time.hour
    
    # Asia dead zone: 2-5 AM UTC
    if 2 <= hour < 5:
        return {
            'utc_hour': hour,
            'passed': False,
            'reason': f'low_liquidity_hour ({hour}:00 UTC, Asia dead zone)',
        }
    
    # Optional: Friday late NY (21-24 UTC on Fridays)
    if current_time.weekday() == 4 and hour >= 21:  # Friday
        return {
            'utc_hour': hour,
            'passed': False,
            'reason': f'friday_late ({hour}:00 UTC Friday)',
        }
    
    return {
        'utc_hour': hour,
        'passed': True,
        'reason': f'normal_hours ({hour}:00 UTC)',
    }
```

### Why these hours?

- **02:00-05:00 UTC:** European session ended (London close at 16:00 local = 15:00 UTC winter / 14:00 UTC summer). US session ended (NY close at 17:00 local = 22:00 UTC winter / 21:00 UTC summer). Asian session is in its dead middle. Liquidity is at minimum.
- **Friday late NY:** Weekend positioning begins. Volume drops. Often a slow grind into Saturday.

### Optional: Best hours

For information only (not enforced):
- **Best:** 13:00-16:00 UTC (London/NY overlap)
- **Good:** 07:00-13:00 UTC (London session)
- **Moderate:** 00:00-02:00 UTC (Asia open)

---

## 6. Filter 5: Daily DD Filter

### Purpose

Stop trading when the daily loss limit is hit. Prevents tilt cascades from destroying the account.

### Threshold

```
If daily P&L <= -5% of account equity: STOP TRADING for the day.

5% is the aggressive limit. At 2% risk per trade, this is reached after
2-3 consecutive losses. The filter enforces a hard stop.
```

### Computation

```python
def daily_dd_filter(today_trades: List[dict], account_equity: float,
                    daily_dd_limit_pct: float = 5.0) -> dict:
    """Check daily drawdown filter.
    
    Args:
        today_trades: list of {pnl_dollars, ...} for today's closed trades
        account_equity: current account equity
        daily_dd_limit_pct: max daily loss as % of equity
    
    Returns: {daily_pnl_pct, daily_pnl_dollars, passed, reason}
    """
    if not today_trades:
        return {
            'daily_pnl_pct': 0.0,
            'daily_pnl_dollars': 0.0,
            'n_trades': 0,
            'passed': True,
            'reason': 'no_trades_today',
        }
    
    daily_pnl_dollars = sum(t['pnl_dollars'] for t in today_trades)
    daily_pnl_pct = (daily_pnl_dollars / account_equity) * 100
    
    if daily_pnl_pct <= -daily_dd_limit_pct:
        return {
            'daily_pnl_pct': float(daily_pnl_pct),
            'daily_pnl_dollars': float(daily_pnl_dollars),
            'n_trades': len(today_trades),
            'passed': False,
            'reason': f'daily_dd_exceeded ({daily_pnl_pct:.2f}%, limit -{daily_dd_limit_pct}%)',
        }
    
    # Warning at 50% of limit
    if daily_pnl_pct <= -daily_dd_limit_pct / 2:
        return {
            'daily_pnl_pct': float(daily_pnl_pct),
            'daily_pnl_dollars': float(daily_pnl_dollars),
            'n_trades': len(today_trades),
            'passed': True,
            'reason': f'daily_dd_warning ({daily_pnl_pct:.2f}%, approaching -{daily_dd_limit_pct}% limit)',
        }
    
    return {
        'daily_pnl_pct': float(daily_pnl_pct),
        'daily_pnl_dollars': float(daily_pnl_dollars),
        'n_trades': len(today_trades),
        'passed': True,
        'reason': f'daily_pnl_ok ({daily_pnl_pct:.2f}%)',
    }
```

### Why 5%?

At 2% risk per trade:
- 5% / 2% = 2.5 → daily stop after 3 consecutive losses (rounded up)
- At 50% win rate, probability of 3 consecutive losses = 12.5% → every ~8 trading days
- At 3% risk: 5% / 3% = 1.67 → daily stop after 2 losses → every ~4 trading days

The 5% limit means most days you will trade normally, but the bad days are contained. Without this filter, a tilt cascade can produce 10-15% daily losses — account-killing.

### The 50% warning

At -2.5% daily P&L (50% of the 5% limit), the filter issues a warning. This is a psychological cue:
- Reduce position size by 50%
- Be more selective with setups
- Consider stopping for the day if you feel tilted

The warning is not enforced — it is informational. The hard stop is at 5%.

---

## 7. The Filter Pipeline

All 5 filters must pass for a signal to fire:

```python
def check_all_filters(market_state: dict, account_state: dict) -> dict:
    """Run all 5 filters and return aggregated result.
    
    Args:
        market_state: dict with:
            - atr: pandas Series of ATR values
            - best_bid, best_ask, mid_price: current order book
            - news_calendar: list of upcoming events
            - current_time: UTC datetime
        account_state: dict with:
            - today_trades: list of today's closed trades
            - account_equity: current equity
    
    Returns:
        {
            'all_passed': bool,
            'failed_filter': str or None,
            'filters': {per-filter results}
        }
    """
    results = {}
    
    # Filter 1: Volatility
    results['volatility'] = volatility_filter(market_state['atr'])
    
    # Filter 2: Spread
    results['spread'] = spread_filter(
        market_state['best_bid'],
        market_state['best_ask'],
        market_state['mid_price']
    )
    
    # Filter 3: News
    results['news'] = news_filter(
        market_state.get('news_calendar', []),
        market_state['current_time']
    )
    
    # Filter 4: Time
    results['time'] = time_filter(market_state['current_time'])
    
    # Filter 5: Daily DD
    results['daily_dd'] = daily_dd_filter(
        account_state.get('today_trades', []),
        account_state['account_equity']
    )
    
    # Aggregate
    all_passed = all(r['passed'] for r in results.values())
    
    failed_filter = None
    if not all_passed:
        for name, result in results.items():
            if not result['passed']:
                failed_filter = name
                break
    
    return {
        'all_passed': all_passed,
        'failed_filter': failed_filter,
        'filters': results,
    }
```

### Order of evaluation

The filters are evaluated in the order above. If an early filter fails, the later filters are still checked (for diagnostic purposes), but the signal is already rejected. This means:
1. Volatility — if market is too dead/volatile, no point checking spread
2. Spread — if spread is too wide, no point checking news
3. News — if news is imminent, no point checking time
4. Time — if it's 3 AM UTC, no point checking DD
5. Daily DD — if DD is exceeded, stop trading regardless

The order is from "market condition" to "personal condition" — outer to inner.

---

## 8. Code: Filter Check Module

The complete filter check module (also in `scripts/filter_check.py`):

```python
#!/usr/bin/env python3
"""filter_check.py — 5 mandatory filters for perp-scalper-pro."""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict


def check_all_filters(market_state: dict, account_state: dict) -> dict:
    """Run all 5 filters."""
    results = {}
    results['volatility'] = volatility_filter(market_state['atr'])
    results['spread'] = spread_filter(
        market_state.get('best_bid', 0),
        market_state.get('best_ask', 0),
        market_state.get('mid_price', 1)
    )
    results['news'] = news_filter(
        market_state.get('news_calendar', []),
        market_state.get('current_time', datetime.utcnow())
    )
    results['time'] = time_filter(market_state.get('current_time', datetime.utcnow()))
    results['daily_dd'] = daily_dd_filter(
        account_state.get('today_trades', []),
        account_state.get('account_equity', 10000)
    )
    
    all_passed = all(r['passed'] for r in results.values())
    failed_filter = next((name for name, r in results.items() if not r['passed']), None)
    
    return {
        'all_passed': all_passed,
        'failed_filter': failed_filter,
        'filters': results,
    }


def volatility_filter(atr: pd.Series, lookback: int = 90) -> dict:
    """Filter 1: Volatility must be in 30-80 percentile."""
    if len(atr) < lookback:
        return {'atr_percentile': 50.0, 'passed': True, 'reason': 'insufficient_history'}
    
    percentile = atr.rolling(lookback).rank(pct=True).iloc[-1] * 100
    
    if percentile < 30:
        return {'atr_percentile': float(percentile), 'passed': False,
                'reason': f'volatility_too_low ({percentile:.0f}th)'}
    elif percentile > 80:
        return {'atr_percentile': float(percentile), 'passed': False,
                'reason': f'volatility_too_high ({percentile:.0f}th)'}
    return {'atr_percentile': float(percentile), 'passed': True,
            'reason': f'volatility_normal ({percentile:.0f}th)'}


def spread_filter(best_bid: float, best_ask: float, mid_price: float) -> dict:
    """Filter 2: Spread must be < 0.05%."""
    if mid_price <= 0:
        return {'spread_pct': float('inf'), 'passed': False, 'reason': 'invalid_price'}
    
    spread = best_ask - best_bid
    spread_pct = (spread / mid_price) * 100
    
    passed = spread_pct < 0.05
    return {
        'spread_pct': float(spread_pct),
        'passed': passed,
        'reason': f'spread_{"ok" if passed else "wide"} ({spread_pct:.3f}%)',
    }


def news_filter(news_calendar: List[Dict], current_time: datetime,
                buffer_minutes: int = 5) -> dict:
    """Filter 3: No trades 5min around high-impact news."""
    high_impact = [e for e in news_calendar if e.get('impact') == 'high']
    
    for event in high_impact:
        event_time = event['time'] if isinstance(event['time'], datetime) else \
                     datetime.fromisoformat(event['time'])
        
        time_to_event = (event_time - current_time).total_seconds() / 60
        
        if -buffer_minutes <= time_to_event <= buffer_minutes:
            return {
                'next_event_minutes': float(time_to_event),
                'event_name': event.get('event', 'unknown'),
                'passed': False,
                'reason': f'news_window ({event.get("event")}, {abs(time_to_event):.0f}min)',
            }
    
    return {'next_event_minutes': 999.0, 'passed': True, 'reason': 'no_news_imminent'}


def time_filter(current_time: datetime) -> dict:
    """Filter 4: Avoid 2-5 AM UTC and Friday late NY."""
    hour = current_time.hour
    
    if 2 <= hour < 5:
        return {'utc_hour': hour, 'passed': False,
                'reason': f'low_liquidity ({hour}:00 UTC)'}
    
    if current_time.weekday() == 4 and hour >= 21:
        return {'utc_hour': hour, 'passed': False,
                'reason': f'friday_late ({hour}:00 UTC)'}
    
    return {'utc_hour': hour, 'passed': True, 'reason': f'normal ({hour}:00 UTC)'}


def daily_dd_filter(today_trades: List[dict], account_equity: float,
                    daily_dd_limit_pct: float = 5.0) -> dict:
    """Filter 5: Stop if daily loss exceeds 5%."""
    if not today_trades:
        return {'daily_pnl_pct': 0.0, 'passed': True, 'reason': 'no_trades_today'}
    
    daily_pnl = sum(t.get('pnl_dollars', 0) for t in today_trades)
    daily_pnl_pct = (daily_pnl / account_equity) * 100
    
    if daily_pnl_pct <= -daily_dd_limit_pct:
        return {'daily_pnl_pct': float(daily_pnl_pct), 'passed': False,
                'reason': f'daily_dd_exceeded ({daily_pnl_pct:.2f}%)'}
    
    return {'daily_pnl_pct': float(daily_pnl_pct), 'passed': True,
            'reason': f'daily_pnl_ok ({daily_pnl_pct:.2f}%)'}


if __name__ == '__main__':
    # Self-test
    import numpy as np
    atr = pd.Series(np.random.uniform(100, 200, 100))
    market_state = {
        'atr': atr,
        'best_bid': 60000,
        'best_ask': 60005,
        'mid_price': 60002.5,
        'news_calendar': [],
        'current_time': datetime.utcnow(),
    }
    account_state = {
        'today_trades': [],
        'account_equity': 50000,
    }
    
    result = check_all_filters(market_state, account_state)
    print("Filter Check Result:")
    import json
    print(json.dumps(result, indent=2, default=str))
```

---

## Final notes

The 5 filters are the immune system of perp-scalper-pro. Without them, even the best setups will lose money over time — because bad market conditions will eat your edge. With them, you trade only when the math is in your favor.

The next file (`references/06-aggressive-risk-model.md`) covers how to size positions aggressively but survivably — the 2-3% risk model that makes scalping worthwhile.
