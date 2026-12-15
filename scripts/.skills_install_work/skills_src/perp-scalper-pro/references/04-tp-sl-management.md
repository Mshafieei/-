# 04 — TP/SL Management: The Mathematical Core

This file covers how to compute stop losses and the 3-tier take-profit structure from entry price, ATR, and setup type. This is the mathematical core of perp-scalper-pro — getting this wrong means either getting stopped too often (stops too tight) or leaving money on the table (TPs too close).

## Table of Contents

1. The 3-Tier TP Structure
2. ATR-Based Stop Placement
3. Setup-Specific Multipliers
4. Dynamic TP Adjustment
5. Time-Based Exit
6. Invalid Stop Placements
7. The TP/SL Calculator (Code)
8. Order Management: OCO and Scaling

---

## 1. The 3-Tier TP Structure

Every scalp produced by this skill has 3 take-profit levels. This is non-negotiable — it is the psychological structure that allows scalpers to let winners run without panic-exiting.

### The structure

```
Position size: 100% (at entry)
              ↓
TP1 hit (0.5R): Close 33%, move stop to breakeven
              ↓
Position size: 67% (after TP1)
              ↓
TP2 hit (1.0R): Close 33% (half of remaining)
              ↓
Position size: 34% (after TP2)
              ↓
TP3 (2.0R trailing): Trail with 1.5 ATR until stopped out
              ↓
Final exit: trailing stop hit
```

### Why 3 tiers?

1. **TP1 (0.5R) locks profit** — After TP1, the trade is risk-free (stop at breakeven). This removes psychological pressure and prevents the "give it all back" scenario.
2. **TP2 (1.0R) takes real profit** — Even if TP3 never hits, you have booked 0.5R + 0.33R = 0.83R of profit.
3. **TP3 (2.0R trailing) captures the big move** — When a scalp becomes a runner, the trailing stop lets it run without capping upside.

### The math of expectancy

At 50% win rate with this structure:
- Winning trade: 0.33 × 0.5R + 0.33 × 1.0R + 0.34 × 2.0R (average) = 0.165 + 0.33 + 0.68 = 1.175R
- Losing trade: -1.0R (stop hit before any TP)
- Expectancy: 0.5 × 1.175 - 0.5 × 1.0 = +0.0875R per trade

Positive expectancy. The 3-tier structure converts a 50% win rate into profitability.

### When TPs are adjusted

- **Low volatility regime (ATR percentile < 40):** TPs are tighter — TP1 = 0.5R, TP2 = 1.0R, TP3 = 1.5R (trailing with 1.0 ATR). Smaller moves expected.
- **High volatility regime (ATR percentile > 70):** TPs are wider — TP1 = 0.5R, TP2 = 1.5R, TP3 = 3.0R (trailing with 2.0 ATR). Larger moves expected.
- **Default (ATR percentile 40-70):** Standard structure (0.5R, 1.0R, 2.0R with 1.5 ATR trailing).

---

## 2. ATR-Based Stop Placement

The stop is placed at a distance from entry based on ATR. This is volatility-adaptive: wider stops in volatile markets, tighter stops in calm markets.

### The formula

```
For a LONG:
  stop_distance = ATR × stop_multiplier
  stop_loss = entry_price - stop_distance

For a SHORT:
  stop_distance = ATR × stop_multiplier
  stop_loss = entry_price + stop_distance
```

### Why ATR-based?

- **Adaptive** — In high-vol markets, stops widen automatically, preventing noise-stops. In low-vol markets, stops tighten, keeping risk per trade constant.
- **Comparable across assets** — A 1.5 ATR stop on BTC and a 1.5 ATR stop on SOL represent the same volatility-adjusted risk, even though the dollar amounts differ.
- **Standardized** — ATR is the industry standard for volatility measurement in trading.

### The R-multiple

The stop distance defines the "R" (risk unit):

```
R = stop_distance × position_size

If stop_distance = $200 and position_size = 5 BTC:
  R = $1,000 (the amount lost if stop is hit)
```

All TPs are expressed as multiples of R. This makes trades comparable regardless of position size.

---

## 3. Setup-Specific Multipliers

Different setups have different stop requirements. The skill uses setup-specific multipliers:

| Setup | Stop Multiplier | Rationale |
|---|---|---|
| Imbalance + FVG Fill | 1.0 ATR | FVG boundary is the invalidation; tight stop is OK |
| Liquidity Sweep + CHoCH | 1.5 ATR | Sweep wicks can be deep; wider stop needed |
| VWAP Reclaim | 1.0 ATR | VWAP itself is the invalidation; tight stop |
| Volume Spike Breakout | 1.0 ATR | Breakout bar's range is the invalidation |
| Trend Pullback | 1.5 ATR | Pullback low can be deep before continuation |
| Range Extreme Fade | 2.0 ATR | Wicks beyond range are common; wide stop |

### How to apply

```python
def get_stop_multiplier(setup_type: str) -> float:
    """Get the ATR multiplier for stop placement."""
    multipliers = {
        'fvg_fill': 1.0,
        'sweep_choch': 1.5,
        'vwap_reclaim': 1.0,
        'volume_breakout': 1.0,
        'trend_pullback': 1.5,
        'range_fade': 2.0,
    }
    return multipliers.get(setup_type, 1.5)  # default 1.5
```

### When the structural level is closer than ATR × multiplier

If the setup's structural invalidation level is closer to entry than the ATR-based stop, use the structural level (with a small buffer). Example:

- Entry: $60,150
- ATR: $130
- Setup: sweep_choch (multiplier 1.5 → stop distance $195 → stop at $59,955)
- But the sweep low is at $60,000 (closer than $59,955)

In this case, the stop should be placed below the sweep low (the structural level), not at the ATR-based distance. The structural level is the thesis invalidation.

```python
def compute_stop(entry, atr, setup_type, structural_level=None, buffer=0.1):
    """Compute stop loss, considering both ATR and structural level."""
    atr_stop_distance = atr * get_stop_multiplier(setup_type)
    
    if structural_level is not None:
        # Use the structural level with a buffer
        structural_stop = structural_level - buffer * atr  # for longs
        atr_stop = entry - atr_stop_distance
        
        # Use the one that is FURTHER from entry (more conservative)
        if abs(entry - structural_stop) > atr_stop_distance:
            return structural_stop
    
    return entry - atr_stop_distance  # for longs
```

---

## 4. Dynamic TP Adjustment

TPs adapt to the volatility regime. The base structure is 0.5R/1.0R/2.0R, but it shifts based on ATR percentile:

```python
def get_tp_structure(atr_percentile: float) -> dict:
    """Get TP R-multiples based on volatility regime."""
    if atr_percentile < 40:
        # Low volatility — tighter TPs
        return {
            'tp1_r': 0.5, 'tp2_r': 1.0, 'tp3_r': 1.5,
            'trailing_atr_mult': 1.0,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
        }
    elif atr_percentile > 70:
        # High volatility — wider TPs
        return {
            'tp1_r': 0.5, 'tp2_r': 1.5, 'tp3_r': 3.0,
            'trailing_atr_mult': 2.0,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
        }
    else:
        # Default
        return {
            'tp1_r': 0.5, 'tp2_r': 1.0, 'tp3_r': 2.0,
            'trailing_atr_mult': 1.5,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
        }
```

### Rationale

- **Low vol:** Moves are smaller. The 2.0R TP3 rarely hits. Tighten to 1.5R to lock more profit.
- **High vol:** Moves are larger. The 2.0R TP3 hits often. Widen to 3.0R to capture the big moves.

---

## 5. Time-Based Exit

Scalping has time decay. A scalp that has not moved in your favor within 15 minutes is probably wrong — the market is not participating in your thesis.

### The time exit rule

```
If bars_in_trade > max_bars AND unrealized_R < 0.3:
  Exit at market
```

Where `max_bars` depends on timeframe:
- 1m chart: max_bars = 15 (15 minutes)
- 5m chart: max_bars = 6 (30 minutes)

### Implementation

```python
def should_time_exit(bars_in_trade: int, timeframe: str, unrealized_r: float) -> bool:
    """Check if time-based exit should trigger."""
    max_bars = {'1m': 15, '5m': 6}.get(timeframe, 10)
    
    return bars_in_trade > max_bars and unrealized_r < 0.3
```

### Why time exits matter

- **Opportunity cost** — Capital tied up in a non-performing trade could be deployed elsewhere.
- **Thesis decay** — If the setup was valid, it should have worked by now. If it hasn't, the thesis is wrong.
- **Psychological relief** — Holding a dead trade is stressful. Time exit removes the decision.

---

## 6. Invalid Stop Placements

These stop placements are FORBIDDEN by the skill:

### Too tight (< 0.3 ATR)

Stops closer than 0.3 ATR to entry will be killed by market noise. Even in low-vol regimes, 0.3 ATR is the minimum.

### At round numbers

Stops at $60,000, $61,000, $50,000, etc. are hunted. Other traders have their stops there, and the market sweeps them. Always place stops beyond the round number, with a buffer.

### At recent swing high/low

Stops just below the recent swing low (for longs) are the most hunted stops in the market. Place the stop further away — beyond the sweep zone.

### At "affordable" loss levels

A stop that risks $200 because "$200 is what I can afford" has no thesis. It is gambling. Stops are placed where the thesis is wrong, not where the wallet is comfortable.

---

## 7. The TP/SL Calculator (Code)

```python
import numpy as np
from dataclasses import dataclass, asdict
from typing import Optional

@dataclass
class TPSLCalc:
    """TP/SL calculation result."""
    entry: float
    stop: float
    tp1: float
    tp2: float
    tp3: float
    tp1_r: float
    tp2_r: float
    tp3_r: float
    tp1_size_pct: int
    tp2_size_pct: int
    tp3_size_pct: int
    trailing_atr_mult: float
    stop_distance: float
    r_value: float  # dollar risk if stop hit


def compute_tp_sl(
    entry: float,
    atr: float,
    side: str,  # 'LONG' or 'SHORT'
    setup_type: str,
    atr_percentile: float = 50.0,
    structural_level: Optional[float] = None,
    position_size: Optional[float] = None,
) -> dict:
    """Compute stop and 3 TPs for a scalp.
    
    Args:
        entry: entry price
        atr: current ATR (14-period typical)
        side: 'LONG' or 'SHORT'
        setup_type: one of the 6 setup types
        atr_percentile: ATR percentile rank (0-100) for dynamic adjustment
        structural_level: optional structural invalidation level (sweep low, FVG boundary, etc.)
        position_size: position size in coin (for R-value computation)
    
    Returns:
        Dict with stop, tp1, tp2, tp3, and metadata
    """
    if atr <= 0:
        raise ValueError("ATR must be positive")
    if side not in ('LONG', 'SHORT'):
        raise ValueError("side must be 'LONG' or 'SHORT'")
    
    # Get setup-specific stop multiplier
    stop_multiplier = get_stop_multiplier(setup_type)
    
    # Compute ATR-based stop distance
    atr_stop_distance = atr * stop_multiplier
    
    # Compute stop price
    if side == 'LONG':
        atr_stop = entry - atr_stop_distance
        # If structural level is provided, use the more conservative (further) stop
        if structural_level is not None:
            structural_stop = structural_level - 0.1 * atr  # small buffer
            stop = min(atr_stop, structural_stop)  # min for long = further from entry
        else:
            stop = atr_stop
    else:  # SHORT
        atr_stop = entry + atr_stop_distance
        if structural_level is not None:
            structural_stop = structural_level + 0.1 * atr
            stop = max(atr_stop, structural_stop)  # max for short = further from entry
        else:
            stop = atr_stop
    
    # Actual stop distance
    stop_distance = abs(entry - stop)
    
    # Get TP structure based on volatility regime
    tp_config = get_tp_structure(atr_percentile)
    
    # Compute TPs
    if side == 'LONG':
        tp1 = entry + tp_config['tp1_r'] * stop_distance
        tp2 = entry + tp_config['tp2_r'] * stop_distance
        tp3 = entry + tp_config['tp3_r'] * stop_distance
    else:
        tp1 = entry - tp_config['tp1_r'] * stop_distance
        tp2 = entry - tp_config['tp2_r'] * stop_distance
        tp3 = entry - tp_config['tp3_r'] * stop_distance
    
    # R-value (dollar risk if stop hit)
    r_value = stop_distance * position_size if position_size else stop_distance
    
    return {
        'entry': entry,
        'stop': stop,
        'tp1': tp1,
        'tp2': tp2,
        'tp3': tp3,
        'take_profits': {
            'tp1': {
                'price': tp1,
                'r_multiple': tp_config['tp1_r'],
                'size_pct': tp_config['tp1_size_pct'],
            },
            'tp2': {
                'price': tp2,
                'r_multiple': tp_config['tp2_r'],
                'size_pct': tp_config['tp2_size_pct'],
            },
            'tp3': {
                'price': tp3,
                'r_multiple': tp_config['tp3_r'],
                'size_pct': tp_config['tp3_size_pct'],
                'trailing': True,
                'trailing_atr_mult': tp_config['trailing_atr_mult'],
            },
        },
        'stop_distance': stop_distance,
        'r_value': r_value,
    }


def get_stop_multiplier(setup_type: str) -> float:
    """Get ATR multiplier for stop placement by setup type."""
    multipliers = {
        'fvg_fill': 1.0,
        'sweep_choch': 1.5,
        'vwap_reclaim': 1.0,
        'volume_breakout': 1.0,
        'trend_pullback': 1.5,
        'range_fade': 2.0,
    }
    return multipliers.get(setup_type, 1.5)


def get_tp_structure(atr_percentile: float) -> dict:
    """Get TP R-multiples based on volatility regime."""
    if atr_percentile < 40:
        return {
            'tp1_r': 0.5, 'tp2_r': 1.0, 'tp3_r': 1.5,
            'trailing_atr_mult': 1.0,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
        }
    elif atr_percentile > 70:
        return {
            'tp1_r': 0.5, 'tp2_r': 1.5, 'tp3_r': 3.0,
            'trailing_atr_mult': 2.0,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
        }
    else:
        return {
            'tp1_r': 0.5, 'tp2_r': 1.0, 'tp3_r': 2.0,
            'trailing_atr_mult': 1.5,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
        }


def update_trailing_stop(
    current_stop: float,
    current_price: float,
    atr: float,
    side: str,
    trailing_mult: float = 1.5,
) -> float:
    """Update trailing stop — only moves in profit direction.
    
    For LONG: stop only moves UP
    For SHORT: stop only moves DOWN
    """
    if side == 'LONG':
        new_stop = current_price - trailing_mult * atr
        return max(current_stop, new_stop)  # never move stop against position
    else:
        new_stop = current_price + trailing_mult * atr
        return min(current_stop, new_stop)
```

---

## 8. Order Management: OCO and Scaling

### OCO (One-Cancels-Other)

When entering a scalp, place 4 orders simultaneously:
1. Stop-loss order (market if touched)
2. TP1 limit order
3. TP2 limit order
4. TP3 limit order

When any of TP1/TP2/TP3 fills, the others should be partially cancelled (to reflect the reduced position size). When the stop fills, all TPs are cancelled.

### Scaling out

When TP1 fills:
- Close 33% of position at TP1 price
- Move stop to breakeven (entry price)
- Cancel original stop, place new stop at breakeven
- TP2 and TP3 remain active on the remaining 67%

When TP2 fills:
- Close 33% (which is 50% of the remaining 67%) at TP2 price
- TP3 remains active on the remaining 34%
- Stop can be tightened to 1.0 ATR trailing (from 1.5)

When TP3 trailing stop fills:
- Close the remaining 34% at the trailing stop price
- Trade complete

### Code: Order management simulation

```python
class ScalpPosition:
    """Represents an open scalp position with 3-tier TP management."""
    
    def __init__(self, side, entry, stop, tp1, tp2, tp3, 
                 position_size, atr, trailing_mult=1.5):
        self.side = side
        self.entry = entry
        self.stop = stop
        self.tp1 = tp1
        self.tp2 = tp2
        self.tp3 = tp3
        self.remaining_size_pct = 100
        self.atr = atr
        self.trailing_mult = trailing_mult
        self.tp1_hit = False
        self.tp2_hit = False
        self.bars_held = 0
    
    def update(self, bar_high, bar_low, bar_close):
        """Process a new bar. Returns action if any, else None."""
        self.bars_held += 1
        
        # Check stop
        if self.side == 'LONG' and bar_low <= self.stop:
            return {'action': 'STOP_HIT', 'price': self.stop}
        if self.side == 'SHORT' and bar_high >= self.stop:
            return {'action': 'STOP_HIT', 'price': self.stop}
        
        # Check TP1
        if not self.tp1_hit:
            if (self.side == 'LONG' and bar_high >= self.tp1) or \
               (self.side == 'SHORT' and bar_low <= self.tp1):
                self.tp1_hit = True
                self.remaining_size_pct -= 33
                self.stop = self.entry  # move to breakeven
                return {'action': 'TP1_HIT', 'price': self.tp1, 'remaining_pct': self.remaining_size_pct}
        
        # Check TP2
        if self.tp1_hit and not self.tp2_hit:
            if (self.side == 'LONG' and bar_high >= self.tp2) or \
               (self.side == 'SHORT' and bar_low <= self.tp2):
                self.tp2_hit = True
                self.remaining_size_pct -= 33
                # Tighten trailing stop
                self.trailing_mult = 1.0
                return {'action': 'TP2_HIT', 'price': self.tp2, 'remaining_pct': self.remaining_size_pct}
        
        # Update trailing stop for TP3
        if self.tp1_hit:
            new_stop = update_trailing_stop(
                self.stop, bar_close, self.atr, self.side, self.trailing_mult
            )
            if new_stop != self.stop:
                self.stop = new_stop
        
        # Check time exit
        if self.bars_held > 15 and self.remaining_size_pct > 0:
            unrealized_r = self._compute_unrealized_r(bar_close)
            if unrealized_r < 0.3:
                return {'action': 'TIME_EXIT', 'price': bar_close}
        
        return None
    
    def _compute_unrealized_r(self, current_price):
        stop_dist = abs(self.entry - self.stop) if not self.tp1_hit else abs(self.entry - self.entry)  # after BE
        # Simplified — would need original stop distance
        if self.side == 'LONG':
            return (current_price - self.entry) / stop_dist if stop_dist > 0 else 0
        else:
            return (self.entry - current_price) / stop_dist if stop_dist > 0 else 0
```

---

## Final notes

The TP/SL logic in this file is the mathematical core of perp-scalper-pro. A scalp with the wrong stops or TPs will lose money even if the entry timing is perfect. The 3-tier TP structure, ATR-based stops, setup-specific multipliers, and time exits together create the edge that turns 50% win rate scalping into positive expectancy.

The next file (`references/05-filters-and-gates.md`) covers the 5 mandatory filters that gate every signal before it fires.
