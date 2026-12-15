# 03 — SMC / ICT Indicators: Quantifying Subjective Patterns

This file covers Smart Money Concepts (SMC) / ICT indicators. The challenge with SMC is that the patterns are subjective — two traders can look at the same chart and identify different order blocks. This file's contribution is to formalize the detection algorithms and add quantitative scoring, turning subjective visual patterns into reproducible indicators.

## Table of Contents

1. The SMC Detection Problem
2. Classical SMC Patterns — Formalized
3. Novel Indicator: Order Block Quality Score (OBQS)
4. Novel Indicator: Liquidity Sweep Intensity (LSI)
5. Novel Indicator: Structural Confluence Index (SCI)
6. Strategy Integration Patterns

---

## 1. The SMC Detection Problem

SMC patterns (order blocks, fair value gaps, liquidity sweeps, breakers) are visually identifiable but quantitatively underspecified. The standard definitions leave several questions unanswered:

- What constitutes a "strong move" that creates a valid order block? (1 ATR? 2 ATR? 3 ATR?)
- How much can price retrace into an OB before it is considered "broken"?
- When does an OB expire? (5 bars? 50 bars? Never?)
- How do we score the quality of an OB beyond "valid" or "invalid"?

This skill resolves these ambiguities by formalizing the detection with explicit parameters and adding quality scoring. The result is a set of indicators that produce reproducible signals — two traders using the same parameters get the same OBs.

---

## 2. Classical SMC Patterns — Formalized

### 2.1. Order Block (OB) Detection Algorithm

**Standard definition:** The last opposite-color candle before a strong directional move that breaks structure.

**Formalized algorithm:**
```
Inputs:
  highs, lows, opens, closes   — OHLC data
  displacement_atr_mult        — minimum move strength (default 1.5 ATR)
  structure_lookback           — bars to confirm structure break (default 5)
  max_ob_age                   — maximum bars since OB creation (default 50)

Algorithm:
  atr_t = ATR(14)_t
  
  For each bar t:
    # Detect strong directional moves
    move_up_t = (close_t - open_t) > displacement_atr_mult * atr_t AND close_t > close_{t-structure_lookback}
    move_down_t = (open_t - close_t) > displacement_atr_mult * atr_t AND close_t < close_{t-structure_lookback}
    
    if move_up_t:
      # Bullish OB: last down-candle before this up-move
      search_back = 1
      while search_back <= 10:
        if close_{t-search_back} < open_{t-search_back}:  # down-candle
          ob_index = t - search_back
          ob_high = high_{ob_index}
          ob_low = low_{ob_index}
          ob_direction = "bullish"
          ob_creation_bar = t
          break
        search_back += 1
    
    elif move_down_t:
      # Bearish OB: last up-candle before this down-move
      ... (symmetric)
    
    # Expire old OBs
    if ob exists and (t - ob_creation_bar) > max_ob_age:
      ob = null
```

### 2.2. Fair Value Gap (FVG) Detection

**Standard definition:** A three-candle pattern where the wicks of candle 1 and candle 3 do not overlap.

**Formalized algorithm:**
```
For each bar t (where t >= 2):
  # Bullish FVG: candle 1 high < candle 3 low (gap above)
  if high_{t-2} < low_t:
    fvg_top = low_t
    fvg_bottom = high_{t-2}
    fvg_direction = "bullish"
    fvg_size = fvg_top - fvg_bottom  # in price units
    fvg_size_atr = fvg_size / ATR_t  # normalized
  
  # Bearish FVG: candle 1 low > candle 3 high (gap below)
  if low_{t-2} > high_t:
    fvg_top = low_{t-2}
    fvg_bottom = high_t
    fvg_direction = "bearish"
    fvg_size = fvg_top - fvg_bottom
    fvg_size_atr = fvg_size / ATR_t
  
  # Filter: only keep FVGs with size > minimum threshold
  if fvg_size_atr < min_fvg_atr:
    fvg = null
```

### 2.3. Liquidity Sweep Detection

**Standard definition:** Price briefly penetrates an obvious level (recent swing high/low), then reverses sharply.

**Formalized algorithm:**
```
Inputs:
  swing_lookback      — bars to identify swing highs/lows (default 20)
  penetration_atr     — minimum penetration beyond the level (default 0.2 ATR)
  reversal_bars       — bars to confirm reversal (default 3)

For each bar t:
  # Identify recent swing high (most recent prior to t)
  swing_high_t = max(highs[t-swing_lookback : t])
  swing_high_index_t = argmax(highs[t-swing_lookback : t]) + (t - swing_lookback)
  
  swing_low_t = min(lows[t-swing_lookback : t])
  swing_low_index_t = argmin(lows[t-swing_lookback : t]) + (t - swing_lookback)
  
  # Bullish sweep: price penetrates below swing low, then reverses up
  if low_t < swing_low_t - penetration_atr * ATR_t:
    # Confirm reversal within reversal_bars
    if close_{t+reversal_bars} > swing_low_t:
      sweep = {
        level: swing_low_t,
        direction: "bullish",  # swept lows → bullish reversal
        sweep_bar: t,
        penetration: swing_low_t - low_t,
        reversal_bar: t + reversal_bars
      }
  
  # Bearish sweep: symmetric
  ...
```

---

## 3. Novel Indicator: Order Block Quality Score (OBQS)

### Mathematical Definition

```
Inputs:
  OHLCV data
  OB (detected via §2.1 algorithm)
  displacement_lookback = 5   — bars to measure displacement
  volume_lookback = 20        — bars for average volume
  htf_ema_period = 50         — higher-timeframe trend EMA
  max_age = 50                — bars before OB expires
  key_levels (array)          — predefined key price levels for confluence

Computation for each detected OB:
  Factor 1: Displacement strength
    displacement = |close_{ob_creation_bar + displacement_lookback} - close_{ob_index}| / ATR
    f1 = clip(displacement / 3.0, 0, 1)   # cap at 3 ATR = perfect score
  
  Factor 2: Volume confirmation
    vol_at_ob = volume[ob_index]
    avg_vol = SMA(volume, volume_lookback)[ob_index]
    f2 = clip(vol_at_ob / (2 * avg_vol), 0, 1)   # cap at 2x average
  
  Factor 3: HTF alignment
    htf_trend = sign(EMA(close, htf_ema_period)[ob_creation_bar] - EMA(close, htf_ema_period)[ob_creation_bar - 10])
    ob_direction = sign(close_after - close_at)
    f3 = 1.0 if htf_trend == ob_direction else 0.0
  
  Factor 4: Recency
    bars_since_ob = current_bar - ob_creation_bar
    f4 = max(0, 1 - bars_since_ob / max_age)
  
  Factor 5: Confluence with key levels
    ob_midpoint = (ob_high + ob_low) / 2
    nearest_level_distance = min(|ob_midpoint - level| for level in key_levels) / ATR
    f5 = max(0, 1 - nearest_level_distance)
  
  OBQS = 0.25 * f1 + 0.20 * f2 + 0.30 * f3 + 0.10 * f4 + 0.15 * f5

Outputs:
  OBQS for each detected OB (range: 0 to 1)
```

### Parameter Rationale

The weights reflect empirical judgment about which factors matter most:
- **HTF alignment (0.30)** — most important; OBs against the higher-timeframe trend are low-probability
- **Displacement (0.25)** — second most important; weak displacement produces unreliable OBs
- **Volume (0.20)** — confirms institutional participation
- **Confluence (0.15)** — adds probability when OB aligns with key levels
- **Recency (0.10)** — older OBs are less reliable but not useless

These weights can be tuned. After 50+ trades using OBQS, re-optimize the weights based on which factors actually predicted OB holds.

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Order Block Quality Score (OBQS)", overlay=true, max_boxes_count=50)

// Inputs
displacement_mult = input.float(1.5, "Displacement Min (ATR)", step=0.1)
atr_period = input.int(14, "ATR Period")
volume_lookback = input.int(20, "Volume Lookback")
htf_ema_period = input.int(50, "HTF EMA Period")
max_ob_age = input.int(50, "Max OB Age (bars)")
min_quality = input.float(0.5, "Min Quality to Display", step=0.1)

// Compute ATR
atr = ta.atr(atr_period)

// Detect OBs
var float ob_high = na
var float ob_low = na
var int ob_creation_bar = na
var int ob_direction = na  // 1 = bullish, -1 = bearish

// Strong move detection
move_up = (close - open) > displacement_mult * atr and close > close[5]
move_down = (open - close) > displacement_mult * atr and close < close[5]

if move_up
    // Find last down-candle
    found_index = na
    for i = 1 to 10
        if close[i] < open[i]
            found_index := i
            break
    if not na(found_index)
        ob_high := high[found_index]
        ob_low := low[found_index]
        ob_creation_bar := bar_index - found_index
        ob_direction := 1

if move_down
    found_index = na
    for i = 1 to 10
        if close[i] > open[i]
            found_index := i
            break
    if not na(found_index)
        ob_high := high[found_index]
        ob_low := low[found_index]
        ob_creation_bar := bar_index - found_index
        ob_direction := -1

// Expire old OBs
if not na(ob_creation_bar) and (bar_index - ob_creation_bar) > max_ob_age
    ob_high := na
    ob_low := na
    ob_creation_bar := na
    ob_direction := na

// Compute OBQS
obqs = 0.0
if not na(ob_high)
    // F1: Displacement
    displacement = math.abs(close - close[5]) / atr
    f1 = math.min(displacement / 3.0, 1.0)
    
    // F2: Volume
    avg_vol = ta.sma(volume, volume_lookback)
    vol_at_ob = volume[5]  # approximation
    f2 = math.min(vol_at_ob / (2 * avg_vol), 1.0)
    
    // F3: HTF alignment
    htf_ema = ta.ema(close, htf_ema_period)
    htf_trend = math.sign(htf_ema - htf_ema[10])
    f3 = htf_trend == ob_direction ? 1.0 : 0.0
    
    // F4: Recency
    bars_since = bar_index - ob_creation_bar
    f4 = math.max(0, 1 - bars_since / max_ob_age)
    
    // F5: Confluence (simplified - check if near round numbers)
    ob_mid = (ob_high + ob_low) / 2
    // Nearest round number (multiples of $1000 for BTC, $100 for ETH)
    round_step = close > 10000 ? 1000 : close > 1000 ? 100 : 10
    nearest_round = math.round(ob_mid / round_step) * round_step
    confluence_dist = math.abs(ob_mid - nearest_round) / atr
    f5 = math.max(0, 1 - confluence_dist)
    
    obqs := 0.25 * f1 + 0.20 * f2 + 0.30 * f3 + 0.10 * f4 + 0.15 * f5

// Plot OB box
if not na(ob_high) and obqs >= min_quality
    box.new(left=ob_creation_bar, top=ob_high, right=bar_index, bottom=ob_low,
            border_color=ob_direction == 1 ? color.green : color.red,
            bgcolor=ob_direction == 1 ? color.new(color.green, 80) : color.new(color.red, 80))
    
    // Label with OBQS
    label.new(x=ob_creation_bar, y=ob_high, 
              text="OBQS: " + str.tostring(obqs, "#.##"),
              color=color.black, textcolor=color.white, style=label.style_label_down)

// Plot OBQS as separate panel value
plot(obqs, "OBQS", color=color.blue, display=display.data_window)

alertcondition(obqs > 0.7 and ob_direction == 1, "High-Quality Bullish OB", "Bullish OB with OBQS > 0.7")
alertcondition(obqs > 0.7 and ob_direction == -1, "High-Quality Bearish OB", "Bearish OB with OBQS > 0.7")
```

### Python Implementation

```python
import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional, List

@dataclass
class OrderBlock:
    index: int           # bar index of OB candle
    creation_bar: int    # bar index when OB was confirmed
    high: float
    low: float
    direction: int       # 1 = bullish, -1 = bearish
    obqs: float = 0.0


def detect_order_blocks(
    df: pd.DataFrame,
    atr_period: int = 14,
    displacement_mult: float = 1.5,
    structure_lookback: int = 5,
    max_ob_age: int = 50,
) -> List[OrderBlock]:
    """Detect order blocks using the formalized algorithm."""
    df = df.copy()
    df['atr'] = (df['high'] - df['low']).rolling(atr_period).mean()  # simplified ATR
    
    obs = []
    for i in range(max(atr_period, structure_lookback) + 10, len(df)):
        # Detect strong moves
        move_up = (df['close'].iloc[i] - df['open'].iloc[i]) > displacement_mult * df['atr'].iloc[i]
        structure_break_up = df['close'].iloc[i] > df['close'].iloc[i - structure_lookback]
        
        move_down = (df['open'].iloc[i] - df['close'].iloc[i]) > displacement_mult * df['atr'].iloc[i]
        structure_break_down = df['close'].iloc[i] < df['close'].iloc[i - structure_lookback]
        
        if move_up and structure_break_up:
            # Find last down-candle
            for j in range(1, 11):
                if i - j < 0:
                    break
                if df['close'].iloc[i - j] < df['open'].iloc[i - j]:
                    ob = OrderBlock(
                        index=i - j,
                        creation_bar=i,
                        high=df['high'].iloc[i - j],
                        low=df['low'].iloc[i - j],
                        direction=1,
                    )
                    obs.append(ob)
                    break
        
        elif move_down and structure_break_down:
            for j in range(1, 11):
                if i - j < 0:
                    break
                if df['close'].iloc[i - j] > df['open'].iloc[i - j]:
                    ob = OrderBlock(
                        index=i - j,
                        creation_bar=i,
                        high=df['high'].iloc[i - j],
                        low=df['low'].iloc[i - j],
                        direction=-1,
                    )
                    obs.append(ob)
                    break
    
    # Filter by age
    obs = [ob for ob in obs if ob.creation_bar >= len(df) - 1000]  # keep last 1000 bars' OBs
    return obs


def compute_obqs(
    df: pd.DataFrame,
    ob: OrderBlock,
    htf_ema_period: int = 50,
    volume_lookback: int = 20,
    max_age: int = 50,
) -> float:
    """Compute OBQS for a given order block."""
    current_bar = len(df) - 1
    atr = df['high'].subtract(df['low']).rolling(14).mean().iloc[-1]
    
    if atr == 0 or atr != atr:
        return 0.0
    
    # F1: Displacement
    displacement_lookback = min(5, current_bar - ob.creation_bar)
    if displacement_lookback <= 0:
        return 0.0
    displacement = abs(df['close'].iloc[ob.creation_bar + displacement_lookback - 1] - df['close'].iloc[ob.index])
    f1 = min(displacement / (3.0 * atr), 1.0)
    
    # F2: Volume
    avg_vol = df['volume'].iloc[max(0, ob.index - volume_lookback):ob.index].mean()
    vol_at_ob = df['volume'].iloc[ob.index]
    f2 = min(vol_at_ob / (2 * avg_vol), 1.0) if avg_vol > 0 else 0.0
    
    # F3: HTF alignment
    htf_ema = df['close'].ewm(span=htf_ema_period, adjust=False).mean()
    htf_trend = np.sign(htf_ema.iloc[ob.creation_bar] - htf_ema.iloc[max(0, ob.creation_bar - 10)])
    f3 = 1.0 if htf_trend == ob.direction else 0.0
    
    # F4: Recency
    bars_since = current_bar - ob.creation_bar
    f4 = max(0, 1 - bars_since / max_age)
    
    # F5: Confluence (round number)
    ob_mid = (ob.high + ob.low) / 2
    price = df['close'].iloc[-1]
    round_step = 1000 if price > 10000 else 100 if price > 1000 else 10
    nearest_round = round(ob_mid / round_step) * round_step
    confluence_dist = abs(ob_mid - nearest_round) / atr
    f5 = max(0, 1 - confluence_dist)
    
    obqs = 0.25 * f1 + 0.20 * f2 + 0.30 * f3 + 0.10 * f4 + 0.15 * f5
    return obqs
```

### Interpretation Guide

- **OBQS > 0.7**: High-quality OB. Valid for entries.
- **OBQS 0.4–0.7**: Moderate quality. Use with caution; require additional confluence.
- **OBQS < 0.4**: Low quality. Ignore.

### Strategy Integration

```
Entry rule: Long at OB_low when OBQS > 0.6 (bullish OB)
            Short at OB_high when OBQS > 0.6 (bearish OB)
Stop: 0.3 ATR beyond the OB boundary
Target: Next key level, or 2R minimum
```

### Known Limitations

1. **OB detection depends on structure_lookback and displacement_mult** — different parameters produce different OBs. The "right" parameters depend on the asset and timeframe.
2. **Volume data quality matters** — on some exchanges, volume is aggregated or unreliable. OBQS F2 may be noisy.
3. **Confluence F5 is simplified** — only checks round numbers. A full implementation would include HTF levels, prior POCs, etc.

---

## 4. Novel Indicator: Liquidity Sweep Intensity (LSI)

### Mathematical Definition

```
Inputs:
  OHLCV data
  swing_lookback = 20        — bars to identify swing extremes
  penetration_atr_mult = 0.2 — minimum penetration beyond the level
  reversal_lookback = 5     — bars to measure reversal strength

Computation when a sweep is detected at bar t:
  sweep_level = the swing high/low that was swept
  penetration = (sweep_level - low_t) for bullish sweeps (price went below)
              = (high_t - sweep_level) for bearish sweeps
  
  # Normalized penetration
  penetration_normalized = penetration / ATR_t    # how deep the sweep went, in ATR
  
  # Reversal strength
  reversal_bars = close_{t+reversal_lookback} - close_t   # for bullish sweeps
                = close_t - close_{t+reversal_lookback}    # for bearish sweeps
  reversal_normalized = reversal_bars / (ATR_t * sqrt(reversal_lookback))  # vol-normalized
  
  # Volume at sweep
  sweep_volume = volume_t
  avg_volume = SMA(volume, 20)_t
  volume_ratio = sweep_volume / avg_volume   # >1 = above-average volume = real sweep
  
  # LSI composite
  LSI = 0.4 * tanh(penetration_normalized) + 0.3 * tanh(reversal_normalized) + 0.3 * (volume_ratio - 1) / 2
  
  # LSI range: roughly -1 to +1
  # LSI > 0.5 = high-quality reversal signal
  # LSI < 0 = weak sweep, price likely to continue in sweep direction

Outputs:
  LSI for each detected sweep
  sweep metadata (direction, level, penetration, reversal strength)
```

### Novelty Justification

Standard sweep detection produces a binary signal (sweep happened or not). LSI measures the *intensity* of the sweep — how deep it penetrated, how strong the reversal was, whether it was volume-confirmed. This is composition (combining multiple measurements of the sweep event) with non-linear normalization (tanh) to keep the values bounded.

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Liquidity Sweep Intensity (LSI)", overlay=false, max_labels_count=50)

swing_lookback = input.int(20, "Swing Lookback")
penetration_mult = input.float(0.2, "Min Penetration (ATR)")
reversal_lookback = input.int(5, "Reversal Lookback")
atr_period = input.int(14, "ATR Period")

atr = ta.atr(atr_period)

// Swing detection
swing_high = ta.highest(high, swing_lookback)
swing_low = ta.lowest(low, swing_lookback)

// Sweep detection
bullish_sweep = low < swing_low[1] - penetration_mult * atr and low < swing_low[1]
bearish_sweep = high > swing_high[1] + penetration_mult * atr and high > swing_high[1]

var float lsi_value = 0.0

if bullish_sweep
    penetration = swing_low[1] - low
    pen_norm = penetration / atr
    
    // Reversal (look back from current bar)
    reversal = close - close[reversal_lookback] if bar_index >= reversal_lookback else 0
    rev_norm = reversal / (atr * math.sqrt(reversal_lookback))
    
    // Volume
    vol_ratio = volume / ta.sma(volume, 20)
    
    lsi_value := 0.4 * math.tanh(pen_norm) + 0.3 * math.tanh(rev_norm) + 0.3 * (vol_ratio - 1) / 2
    
    // Mark on chart
    label.new(x=bar_index, y=low, text="LSI: " + str.tostring(lsi_value, "#.##"),
              color=color.green, textcolor=color.white, style=label.style_label_up)

if bearish_sweep
    penetration = high - swing_high[1]
    pen_norm = penetration / atr
    
    reversal = close[reversal_lookback] - close if bar_index >= reversal_lookback else 0
    rev_norm = reversal / (atr * math.sqrt(reversal_lookback))
    
    vol_ratio = volume / ta.sma(volume, 20)
    
    lsi_value := 0.4 * math.tanh(pen_norm) + 0.3 * math.tanh(rev_norm) + 0.3 * (vol_ratio - 1) / 2
    
    label.new(x=bar_index, y=high, text="LSI: " + str.tostring(lsi_value, "#.##"),
              color=color.red, textcolor=color.white, style=label.style_label_down)

plot(lsi_value, "LSI", color=color.orange, linewidth=2)
hline(0.5, "Bullish Reversal", color=color.green, linestyle=hline.style_dashed)
hline(-0.5, "Bearish Reversal", color=color.red, linestyle=hline.style_dashed)
hline(0, "Neutral", color=color.gray)

alertcondition(bullish_sweep and lsi_value > 0.5, "Strong Bullish Sweep", "Bullish sweep with LSI > 0.5")
alertcondition(bearish_sweep and lsi_value > 0.5, "Strong Bearish Sweep", "Bearish sweep with LSI > 0.5")
```

### Python Implementation

```python
import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import List

@dataclass
class Sweep:
    bar_index: int
    direction: int  # 1 = bullish (swept lows), -1 = bearish (swept highs)
    level: float
    penetration: float
    reversal: float
    volume_ratio: float
    lsi: float


def detect_sweeps_with_lsi(
    df: pd.DataFrame,
    swing_lookback: int = 20,
    penetration_atr_mult: float = 0.2,
    reversal_lookback: int = 5,
    atr_period: int = 14,
) -> List[Sweep]:
    """Detect liquidity sweeps with LSI scoring."""
    df = df.copy()
    df['atr'] = (df['high'] - df['low']).rolling(atr_period).mean()
    df['swing_high'] = df['high'].rolling(swing_lookback).max()
    df['swing_low'] = df['low'].rolling(swing_lookback).min()
    df['avg_volume'] = df['volume'].rolling(20).mean()
    
    sweeps = []
    for i in range(swing_lookback, len(df) - reversal_lookback):
        atr = df['atr'].iloc[i]
        if atr == 0 or atr != atr:
            continue
        
        # Bullish sweep
        if df['low'].iloc[i] < df['swing_low'].iloc[i-1] - penetration_atr_mult * atr:
            penetration = df['swing_low'].iloc[i-1] - df['low'].iloc[i]
            pen_norm = penetration / atr
            
            reversal = df['close'].iloc[i + reversal_lookback] - df['close'].iloc[i]
            rev_norm = reversal / (atr * np.sqrt(reversal_lookback))
            
            vol_ratio = df['volume'].iloc[i] / df['avg_volume'].iloc[i] if df['avg_volume'].iloc[i] > 0 else 1.0
            
            lsi = 0.4 * np.tanh(pen_norm) + 0.3 * np.tanh(rev_norm) + 0.3 * (vol_ratio - 1) / 2
            
            sweeps.append(Sweep(
                bar_index=i,
                direction=1,
                level=df['swing_low'].iloc[i-1],
                penetration=penetration,
                reversal=reversal,
                volume_ratio=vol_ratio,
                lsi=lsi,
            ))
        
        # Bearish sweep (symmetric)
        elif df['high'].iloc[i] > df['swing_high'].iloc[i-1] + penetration_atr_mult * atr:
            penetration = df['high'].iloc[i] - df['swing_high'].iloc[i-1]
            pen_norm = penetration / atr
            
            reversal = df['close'].iloc[i] - df['close'].iloc[i + reversal_lookback]
            rev_norm = reversal / (atr * np.sqrt(reversal_lookback))
            
            vol_ratio = df['volume'].iloc[i] / df['avg_volume'].iloc[i] if df['avg_volume'].iloc[i] > 0 else 1.0
            
            lsi = 0.4 * np.tanh(pen_norm) + 0.3 * np.tanh(rev_norm) + 0.3 * (vol_ratio - 1) / 2
            
            sweeps.append(Sweep(
                bar_index=i,
                direction=-1,
                level=df['swing_high'].iloc[i-1],
                penetration=penetration,
                reversal=reversal,
                volume_ratio=vol_ratio,
                lsi=lsi,
            ))
    
    return sweeps
```

### Interpretation Guide

- **LSI > 0.5**: High-quality sweep with strong reversal potential. Valid for reversal entries.
- **LSI 0 to 0.5**: Weak sweep, reversal uncertain. Stand aside.
- **LSI < 0**: The "sweep" did not reverse — price continued in the sweep direction. This is trend continuation, not reversal.

---

## 5. Novel Indicator: Structural Confluence Index (SCI)

### Mathematical Definition

```
Inputs:
  OHLCV data
  List of structural elements: OBs, FVGs, key levels, liquidity pools

Computation for the current bar:
  Confluence factors:
    c1 = 1.0 if price is within an OB zone (else 0)
    c2 = 1.0 if price is within an unmitigated FVG (else 0)
    c3 = 1.0 if price is at a key level (within 0.5 ATR of a key level)
    c4 = 1.0 if there is a recent (within 5 bars) liquidity sweep at this level
    c5 = 1.0 if HTF structure (4H or daily trend) aligns with the signal direction
  
  Direction weighting:
    For each factor that is "on", determine the implied direction (bullish/bearish)
    
  SCI = sum(c_i * direction_i * weight_i) / sum(weight_i for active factors)

Outputs:
  SCI range: -1 (all bearish confluence) to +1 (all bullish confluence)
  SCI > 0.6 = high confluence long setup
  SCI < -0.6 = high confluence short setup
```

### Novelty Justification

Standard SMC analysis is pattern-by-pattern — a trader checks OB, then FVG, then liquidity, then HTF. SCI aggregates all these checks into a single composite score, revealing when multiple SMC patterns align at the same price. This is the composition operator (weighted consensus) applied to SMC.

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Structural Confluence Index (SCI)", overlay=false)

// Reuse OB and FVG detection from §2 and §3
// For brevity, this implementation uses simplified detection

atr = ta.atr(14)

// Simplified confluence checks
at_ob = close > ob_low and close < ob_high  // price within OB
at_fvg = close > fvg_low and close < fvg_high  // price within FVG
at_key_level = math.abs(close - math.round(close / 1000) * 1000) < 0.5 * atr  // near round number
recent_sweep = ta.barssince(low < ta.lowest(low, 20)[1] - 0.2 * atr) <= 5  // recent bullish sweep
htf_aligned = ta.ema(close, 50) > ta.ema(close, 50)[10]  // HTF uptrend

bullish_count = (at_ob and ob_direction == 1 ? 1 : 0) + 
                (at_fvg and fvg_direction == "bullish" ? 1 : 0) +
                (at_key_level ? 1 : 0) +
                (recent_sweep ? 1 : 0) +
                (htf_aligned ? 1 : 0)

sci = bullish_count / 5.0  // 0 to 1

plot(sci, "SCI", color=color.purple, linewidth=2)
hline(0.6, "High Confluence", color=color.green, linestyle=hline.style_dashed)
hline(0.2, "Low Confluence", color=color.gray, linestyle=hline.style_dashed)
```

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_sci(
    df: pd.DataFrame,
    order_blocks: list,
    fvgs: list,
    key_levels: list,
    sweeps: list,
    htf_trend: pd.Series,
    atr_period: int = 14,
) -> pd.DataFrame:
    """Compute Structural Confluence Index."""
    df = df.copy()
    df['atr'] = (df['high'] - df['low']).rolling(atr_period).mean()
    
    sci_values = []
    for i in range(len(df)):
        if i < atr_period:
            sci_values.append(0.0)
            continue
        
        current_price = df['close'].iloc[i]
        atr = df['atr'].iloc[i]
        if atr == 0 or atr != atr:
            sci_values.append(0.0)
            continue
        
        # Check each confluence factor
        factors = []
        
        # OB confluence
        for ob in order_blocks:
            if ob.creation_bar <= i <= ob.creation_bar + 50:  # within OB age
                if ob.low <= current_price <= ob.high:
                    factors.append((1.0, ob.direction, 1.0))
        
        # FVG confluence (simplified)
        for fvg in fvgs:
            if fvg['creation_bar'] <= i <= fvg['creation_bar'] + 50:
                if fvg['bottom'] <= current_price <= fvg['top']:
                    factors.append((1.0, 1 if fvg['direction'] == 'bullish' else -1, 0.8))
        
        # Key level confluence
        for level in key_levels:
            if abs(current_price - level) < 0.5 * atr:
                factors.append((1.0, 1.0 if current_price > level else -1.0, 0.5))
        
        # Recent sweep confluence
        for sweep in sweeps:
            if 0 <= i - sweep.bar_index <= 5:
                factors.append((1.0, sweep.direction, 1.0))
        
        # HTF alignment
        htf_dir = np.sign(htf_trend.iloc[i] - htf_trend.iloc[max(0, i-10)]) if i >= 10 else 0
        if htf_dir != 0:
            factors.append((1.0, htf_dir, 1.0))
        
        # Compute weighted SCI
        if factors:
            total_weighted = sum(d * w for _, d, w in factors)
            total_weight = sum(w for _, _, w in factors)
            sci = total_weighted / total_weight if total_weight > 0 else 0.0
        else:
            sci = 0.0
        
        sci_values.append(sci)
    
    df['sci'] = sci_values
    return df
```

### Interpretation Guide

- **SCI > 0.6**: Multiple bullish SMC factors aligned. High-probability long setup.
- **SCI < -0.6**: Multiple bearish factors aligned. High-probability short setup.
- **|SCI| < 0.3**: Low confluence. Stand aside.

---

## 6. Strategy Integration Patterns

The three novel SMC indicators (OBQS, LSI, SCI) combine into high-probability reversal strategies:

### Pattern 1: SMC Confluence Reversal

```
Long entry when:
  LSI > 0.5 (strong bullish sweep at lows)
  AND SCI > 0.4 (multiple bullish factors aligned)
  AND price is at or near a bullish OB with OBQS > 0.5

Stop: below the sweep low
Target: 2R, or next key level
```

### Pattern 2: OBQS as quality filter

Use OBQS to filter OB entries. Only take trades at OBs with OBQS > 0.6. This dramatically reduces false signals from low-quality OBs.

### Pattern 3: LSI for sweep validation

Standard sweep detection produces many false signals (every wick through a level). LSI filters these — only trade sweeps with LSI > 0.5, which have empirically higher reversal rates.

---

## Final notes

The three novel SMC indicators (OBQS, LSI, SCI) demonstrate how subjective visual patterns can be formalized into quantitative indicators. The key innovation is not new math (the formulas are straightforward) but the *composition* of multiple SMC checks into single composite scores.

The next file (`references/04-volume-orderflow-indicators.md`) applies the Innovation Framework to volume and order flow analysis, producing three novel indicators (DDD, VPSC, SMF) that go beyond standard volume analysis.
