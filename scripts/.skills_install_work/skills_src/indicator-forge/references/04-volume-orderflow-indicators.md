# 04 — Volume & Order Flow Indicators

This file covers volume and order flow indicators for crypto futures. Volume is the second most important market data stream (after price), and order flow — the real-time sequence of bids and asks — is where institutional activity is most visible.

## Table of Contents

1. Classical Volume Indicators — Reframed
2. Novel Indicator: Delta Divergence Detector (DDD)
3. Novel Indicator: Volume Profile Shape Classifier (VPSC)
4. Novel Indicator: Smart Money Footprint (SMF)
5. Strategy Integration Patterns

---

## 1. Classical Volume Indicators — Reframed

### Volume Profile

**Math:** A histogram of volume traded at each price level over a period. Key levels:
- POC (Point of Control): highest-volume price
- VAH/VAL: upper/lower boundary of 70% value area
- HVN/LVN: high/low volume nodes (price levels with above/below-average volume)

**Structural insight:** Volume profile reveals where the market spent time (high-volume nodes) and where it passed through quickly (low-volume nodes). This is a *price-organized* view of volume, not a time-organized view.

### VWAP (Volume-Weighted Average Price)

**Math:**
```
VWAP_t = cumulative_sum(price_t × volume_t) / cumulative_sum(volume_t)   # intraday
```

**Structural insight:** VWAP is the average price weighted by volume. It is the benchmark institutional traders use to evaluate execution quality. Price above VWAP = bullish; below = bearish.

### Cumulative Volume Delta (CVD)

**Math:**
```
For each bar, estimate delta = volume_on_up_moves - volume_on_down_moves
  Approximation: delta_t = volume_t × (2 * (close_t - low_t) / (high_t - low_t) - 1)
                 (assumes volume is proportional to where close is in the bar's range)

CVD_t = cumulative_sum(delta_t)
```

**Structural insight:** CVD measures the cumulative net buying vs. selling pressure. Rising CVD = net buying; falling CVD = net selling. Divergences between CVD and price reveal hidden strength/weakness.

**Limitation:** Without true tick-level bid/ask data, CVD is an approximation. The approximation assumes volume distribution within a bar is uniform, which is not always true.

---

## 2. Novel Indicator: Delta Divergence Detector (DDD)

### Mathematical Definition

```
Inputs:
  OHLCV data
  window = 20   — lookback for divergence detection
  smoothing = 5 — EMA smoothing for both price and delta

Computation:
  delta_t = volume_t × (2 * (close_t - low_t) / (high_t - low_t) - 1)
  CVD_t = EMA(cumsum(delta), smoothing)
  
  price_change_t = close_t - close_{t-1}
  delta_change_t = CVD_t - CVD_t-1
  
  # Bullish divergence: price down, delta up (sellers exhausted, buyers stepping in)
  bullish_div_t = (price_change_t < 0) AND (delta_change_t > 0)
  
  # Bearish divergence: price up, delta down (buyers exhausted, sellers stepping in)
  bearish_div_t = (price_change_t > 0) AND (delta_change_t < 0)
  
  # Strength: z-score of the divergence magnitude
  div_strength_t = (delta_change_t - mean(delta_change, window)) / std(delta_change, window)
  
  DDD_signal_t = 
    bullish_div_t ? div_strength_t :
    bearish_div_t ? -div_strength_t : 0

Outputs:
  DDD_signal: positive = bullish divergence, negative = bearish divergence
  Magnitude: |DDD_signal| > 1.5 = strong divergence
```

### Novelty Justification

Standard CVD analysis requires visual inspection to spot divergences. DDD automates this — it detects divergences quantitatively and scores their strength. The composition is: CVD + price change + z-scoring. The novelty is in the automated detection with magnitude scoring.

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Delta Divergence Detector (DDD)", overlay=false)

window = input.int(20, "Divergence Window")
smoothing = input.int(5, "EMA Smoothing")

// Approximate delta (close-position within bar)
hl_range = high - low
hl_range := hl_range == 0 ? 0.0001 : hl_range
delta = volume * (2 * (close - low) / hl_range - 1)

// CVD (smoothed)
cvd = ta.ema(ta.cum(delta), smoothing)
cvd_change = cvd - cvd[1]

// Price change
price_change = close - close[1]

// Divergence detection
bullish_div = price_change < 0 and cvd_change > 0
bearish_div = price_change > 0 and cvd_change < 0

// Strength: z-score
delta_mean = ta.sma(cvd_change, window)
delta_std = ta.stdev(cvd_change, window)
div_strength = delta_std > 0 ? (cvd_change - delta_mean) / delta_std : 0

// DDD signal
ddd = bullish_div ? div_strength : (bearish_div ? -div_strength : 0)

plot(ddd, "DDD", color=color.blue, linewidth=2, style=plot.style_columns)
hline(1.5, "Bullish Div", color=color.green, linestyle=hline.style_dashed)
hline(-1.5, "Bearish Div", color=color.red, linestyle=hline.style_dashed)
hline(0, "Neutral", color=color.gray)

alertcondition(ddd > 1.5, "Bullish Delta Divergence", "Bullish divergence with strength > 1.5")
alertcondition(ddd < -1.5, "Bearish Delta Divergence", "Bearish divergence with strength > 1.5")
```

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_ddd(df: pd.DataFrame, window: int = 20, smoothing: int = 5) -> pd.DataFrame:
    """Compute Delta Divergence Detector."""
    df = df.copy()
    
    # Approximate delta
    hl_range = (df['high'] - df['low']).replace(0, 1e-10)
    df['delta'] = df['volume'] * (2 * (df['close'] - df['low']) / hl_range - 1)
    
    # CVD (smoothed)
    df['cvd'] = df['delta'].cumsum().ewm(span=smoothing, adjust=False).mean()
    df['cvd_change'] = df['cvd'].diff()
    
    # Price change
    df['price_change'] = df['close'].diff()
    
    # Divergence detection
    df['bullish_div'] = (df['price_change'] < 0) & (df['cvd_change'] > 0)
    df['bearish_div'] = (df['price_change'] > 0) & (df['cvd_change'] < 0)
    
    # Strength: z-score
    df['delta_mean'] = df['cvd_change'].rolling(window).mean()
    df['delta_std'] = df['cvd_change'].rolling(window).std()
    df['div_strength'] = (df['cvd_change'] - df['delta_mean']) / df['delta_std'].replace(0, np.nan)
    df['div_strength'] = df['div_strength'].fillna(0)
    
    # DDD signal
    df['ddd'] = np.where(df['bullish_div'], df['div_strength'],
                np.where(df['bearish_div'], -df['div_strength'], 0))
    
    return df
```

### Interpretation Guide

- **DDD > 1.5**: Strong bullish divergence. Price went down but delta went up — buyers absorbing selling pressure. Reversal likely.
- **DDD < -1.5**: Strong bearish divergence. Price went up but delta went down — sellers absorbing buying pressure.
- **|DDD| < 0.5**: No divergence. Price and delta are confirming each other.

---

## 3. Novel Indicator: Volume Profile Shape Classifier (VPSC)

### Mathematical Definition

```
Inputs:
  OHLCV data
  profile_window = 100   — bars to compute the volume profile over
  value_area_pct = 0.70  — value area percentage

Computation:
  # Build volume profile over the window
  price_min = min(low, profile_window)
  price_max = max(high, profile_window)
  num_bins = 50  # discretization
  bin_size = (price_max - price_min) / num_bins
  
  volume_at_price[i] = sum(volume[t] for t in window where 
                            bin(price[t]) == i)
  
  # Find POC, VAH, VAL
  POC = argmax(volume_at_price)
  total_volume = sum(volume_at_price)
  
  # Expand value area around POC until 70% of volume is captured
  value_area_volume = volume_at_price[POC]
  lower_bound = POC
  upper_bound = POC
  while value_area_volume / total_volume < value_area_pct:
    if volume_at_price[lower_bound - 1] > volume_at_price[upper_bound + 1]:
      lower_bound -= 1
      value_area_volume += volume_at_price[lower_bound]
    else:
      upper_bound += 1
      value_area_volume += volume_at_price[upper_bound]
  
  VAH = price_max - upper_bound * bin_size
  VAL = price_min + lower_bound * bin_size
  
  # Shape classification
  poc_volume = volume_at_price[POC]
  va_volume = sum(volume_at_price[lower_bound:upper_bound+1])
  total_va_pct = va_volume / total_volume
  
  # Shape metrics
  poc_to_total_ratio = poc_volume / total_volume   # POC concentration
  
  # Position of POC within the profile
  poc_position = (POC - lower_bound) / (upper_bound - lower_bound)  # 0 = at VAL, 1 = at VAH
  
  # Volume distribution skew
  lower_half_volume = sum(volume_at_price[lower_bound:POC])
  upper_half_volume = sum(volume_at_price[POC:upper_bound+1])
  skew = (upper_half_volume - lower_half_volume) / (upper_half_volume + lower_half_volume)
  
  # Shape classification
  if poc_to_total_ratio > 0.15 and abs(poc_position - 0.5) < 0.2:
    shape = "D"  # bell-shaped / balanced
  elif poc_position < 0.3:
    shape = "b"  # heavy at top, thin at bottom (distribution)
  elif poc_position > 0.7:
    shape = "P"  # heavy at bottom, thin at top (accumulation)
  elif poc_to_total_ratio < 0.05:
    shape = "thin"  # elongated, low concentration (directional)
  else:
    shape = "B"  # bimodal (two high-volume nodes)

Outputs:
  VPSC: shape code + metrics (POC, VAH, VAL, skew, concentration)
```

### Novelty Justification

Standard volume profile analysis requires the trader to visually identify the shape (P, b, D, etc.). VPSC automates this classification with quantitative metrics. The composition is: volume profile computation + shape classification rules. The novelty is in the automated shape detection.

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_volume_profile(df: pd.DataFrame, window: int = 100, num_bins: int = 50):
    """Compute volume profile over a rolling window."""
    if len(df) < window:
        return None
    
    window_df = df.iloc[-window:]
    price_min = window_df['low'].min()
    price_max = window_df['high'].max()
    bin_size = (price_max - price_min) / num_bins
    
    bins = np.linspace(price_min, price_max, num_bins + 1)
    volume_at_price = np.zeros(num_bins)
    
    for _, row in window_df.iterrows():
        # Distribute bar's volume across price range it covered
        low_bin = int((row['low'] - price_min) / bin_size)
        high_bin = int((row['high'] - price_min) / bin_size)
        low_bin = max(0, min(num_bins - 1, low_bin))
        high_bin = max(0, min(num_bins - 1, high_bin))
        
        if high_bin == low_bin:
            volume_at_price[low_bin] += row['volume']
        else:
            per_bin = row['volume'] / (high_bin - low_bin + 1)
            for b in range(low_bin, high_bin + 1):
                volume_at_price[b] += per_bin
    
    return volume_at_price, price_min, bin_size


def classify_profile_shape(volume_at_price: np.ndarray, value_area_pct: float = 0.70) -> dict:
    """Classify volume profile shape."""
    poc_bin = np.argmax(volume_at_price)
    total_volume = volume_at_price.sum()
    poc_volume = volume_at_price[poc_bin]
    poc_concentration = poc_volume / total_volume if total_volume > 0 else 0
    
    # Expand value area
    lower = poc_bin
    upper = poc_bin
    va_volume = poc_volume
    
    while (va_volume / total_volume < value_area_pct and
           (lower > 0 or upper < len(volume_at_price) - 1)):
        lower_vol = volume_at_price[lower - 1] if lower > 0 else -1
        upper_vol = volume_at_price[upper + 1] if upper < len(volume_at_price) - 1 else -1
        
        if lower_vol >= upper_vol:
            lower -= 1
            va_volume += max(0, lower_vol)
        else:
            upper += 1
            va_volume += max(0, upper_vol)
    
    # POC position within value area (0 = at VAL, 1 = at VAH)
    poc_position = (poc_bin - lower) / (upper - lower) if upper > lower else 0.5
    
    # Volume distribution skew
    lower_half = volume_at_price[lower:poc_bin].sum()
    upper_half = volume_at_price[poc_bin:upper + 1].sum()
    skew = (upper_half - lower_half) / (upper_half + lower_half) if (upper_half + lower_half) > 0 else 0
    
    # Shape classification
    if poc_concentration > 0.15 and abs(poc_position - 0.5) < 0.2:
        shape = "D"  # bell-shaped
    elif poc_position < 0.3:
        shape = "b"  # distribution
    elif poc_position > 0.7:
        shape = "P"  # accumulation
    elif poc_concentration < 0.05:
        shape = "thin"  # directional
    else:
        shape = "B"  # bimodal
    
    return {
        'shape': shape,
        'poc_bin': poc_bin,
        'poc_concentration': poc_concentration,
        'poc_position': poc_position,
        'skew': skew,
        'lower_bin': lower,
        'upper_bin': upper,
    }
```

### Interpretation Guide

- **Shape "P"**: Heavy volume at lower prices, thin at top. Accumulation. Bullish.
- **Shape "b"**: Heavy volume at top, thin at bottom. Distribution. Bearish.
- **Shape "D"**: Bell-shaped, balanced. Range-bound, no clear directional pressure.
- **Shape "thin"**: Elongated with low POC concentration. Directional day — trend-following favored.
- **Shape "B"**: Bimodal — two high-volume zones. Often a transition between ranges.

---

## 4. Novel Indicator: Smart Money Footprint (SMF)

### Mathematical Definition

```
Inputs:
  OHLCV data
  window = 50

Computation:
  For each bar, compute:
    close_position = (close - low) / (high - low)   # 0 = closed at low, 1 = closed at high
    volume_per_atr = volume / ATR(14)                # volume relative to volatility
    body_size = |close - open| / ATR(14)             # body relative to volatility
    upper_wick = high - max(open, close) / ATR(14)
    lower_wick = min(open, close) - low / ATR(14)
    
    # Smart money characteristics:
    # - Large volume relative to ATR (position building)
    # - Close near the high (for accumulation) or low (for distribution)
    # - Small body (absorption, not momentum)
    # - Long lower wick (accumulation) or upper wick (distribution)
    
    accumulation_score_t = 
        0.4 * (volume_per_atr > 2.0 ? 1.0 : volume_per_atr / 2.0)    # volume factor
      + 0.3 * close_position                                          # close near high
      + 0.2 * (1 - body_size)                                         # small body
      + 0.1 * (lower_wick > upper_wick ? lower_wick : 0)              # long lower wick
    
    distribution_score_t = 
        0.4 * (volume_per_atr > 2.0 ? 1.0 : volume_per_atr / 2.0)
      + 0.3 * (1 - close_position)                                    # close near low
      + 0.2 * (1 - body_size)
      + 0.1 * (upper_wick > lower_wick ? upper_wick : 0)
    
    SMF_t = accumulation_score_t - distribution_score_t   # range: -1 to +1

  # Smoothed SMF for trend
  SMF_smoothed_t = EMA(SMF_t, window / 4)

Outputs:
  SMF: positive = accumulation footprint, negative = distribution footprint
```

### Novelty Justification

Standard volume analysis treats all volume equally. SMF scores volume based on *how* the bar closed — volume with a close near the high (accumulation) is weighted positively; volume with a close near the low (distribution) is weighted negatively. This is a composition: volume × close position × bar shape. The result is a footprint of institutional activity.

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Smart Money Footprint (SMF)", overlay=false)

window = input.int(50, "Smoothing Window")
atr_period = input.int(14, "ATR Period")

atr = ta.atr(atr_period)
hl_range = high - low
hl_range := hl_range == 0 ? 0.0001 : hl_range

close_position = (close - low) / hl_range
volume_per_atr = atr > 0 ? volume / atr : 0
body_size = atr > 0 ? math.abs(close - open) / atr : 0
upper_wick = atr > 0 ? (high - math.max(open, close)) / atr : 0
lower_wick = atr > 0 ? (math.min(open, close) - low) / atr : 0

vol_factor = volume_per_atr > 2.0 ? 1.0 : volume_per_atr / 2.0
body_factor = 1.0 - math.min(body_size, 1.0)

accumulation = 0.4 * vol_factor + 0.3 * close_position + 0.2 * body_factor + 0.1 * (lower_wick > upper_wick ? lower_wick : 0)
distribution = 0.4 * vol_factor + 0.3 * (1 - close_position) + 0.2 * body_factor + 0.1 * (upper_wick > lower_wick ? upper_wick : 0)

smf = accumulation - distribution
smf_smoothed = ta.ema(smf, window / 4)

plot(smf, "SMF", color=color.new(color.gray, 50))
plot(smf_smoothed, "SMF Smoothed", color=color.blue, linewidth=2)
hline(0.3, "Accumulation", color=color.green, linestyle=hline.style_dashed)
hline(-0.3, "Distribution", color=color.red, linestyle=hline.style_dashed)
hline(0, "Neutral", color=color.gray)

alertcondition(ta.crossover(smf_smoothed, 0.3), "SMF: Accumulation Detected", "Smart money footprint shows accumulation")
alertcondition(ta.crossunder(smf_smoothed, -0.3), "SMF: Distribution Detected", "Smart money footprint shows distribution")
```

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_smf(df: pd.DataFrame, window: int = 50, atr_period: int = 14) -> pd.DataFrame:
    """Compute Smart Money Footprint."""
    df = df.copy()
    
    # ATR
    tr = pd.concat([
        df['high'] - df['low'],
        (df['high'] - df['close'].shift()).abs(),
        (df['low'] - df['close'].shift()).abs()
    ], axis=1).max(axis=1)
    df['atr'] = tr.ewm(alpha=1/atr_period, adjust=False).mean()
    
    # Bar metrics
    hl_range = (df['high'] - df['low']).replace(0, 1e-10)
    df['close_position'] = (df['close'] - df['low']) / hl_range
    df['volume_per_atr'] = df['volume'] / df['atr'].replace(0, np.nan)
    df['body_size'] = (df['close'] - df['open']).abs() / df['atr'].replace(0, np.nan)
    df['upper_wick'] = (df['high'] - df[['open', 'close']].max(axis=1)) / df['atr'].replace(0, np.nan)
    df['lower_wick'] = (df[['open', 'close']].min(axis=1) - df['low']) / df['atr'].replace(0, np.nan)
    
    # Volume factor (caps at 2 ATR volume)
    df['vol_factor'] = np.where(df['volume_per_atr'] > 2.0, 1.0, df['volume_per_atr'] / 2.0)
    df['body_factor'] = 1.0 - df['body_size'].clip(0, 1)
    
    # Scores
    df['accumulation'] = (
        0.4 * df['vol_factor'] +
        0.3 * df['close_position'] +
        0.2 * df['body_factor'] +
        0.1 * np.where(df['lower_wick'] > df['upper_wick'], df['lower_wick'], 0)
    )
    df['distribution'] = (
        0.4 * df['vol_factor'] +
        0.3 * (1 - df['close_position']) +
        0.2 * df['body_factor'] +
        0.1 * np.where(df['upper_wick'] > df['lower_wick'], df['upper_wick'], 0)
    )
    
    df['smf'] = df['accumulation'] - df['distribution']
    df['smf_smoothed'] = df['smf'].ewm(span=max(1, window // 4), adjust=False).mean()
    
    return df
```

### Interpretation Guide

- **SMF > 0.3**: Accumulation footprint — institutional buying. Bullish bias.
- **SMF < -0.3**: Distribution footprint — institutional selling. Bearish bias.
- **SMF smoothing**: Use the smoothed version for trend; raw SMF for individual bars.

---

## 5. Strategy Integration Patterns

### Pattern 1: DDD + SMF confluence reversal

```
Long entry when:
  DDD > 1.5 (bullish delta divergence)
  AND SMF_smoothed > 0.2 (accumulation footprint)
  AND price at support / OB
```

### Pattern 2: VPSC for session bias

Use VPSC shape at the end of the session (or daily close) to determine next-session bias:
- "P" shape today → bullish bias tomorrow
- "b" shape today → bearish bias tomorrow
- "D" shape → expect range-bound; mean-reversion strategies favored

### Pattern 3: SMF for trend confirmation

In an established uptrend, SMF should remain positive on pullbacks (accumulation continues). If SMF turns negative during an uptrend pullback, the trend is weakening — consider exit.

---

## Final notes

The three novel volume indicators (DDD, VPSC, SMF) demonstrate different composition patterns:

- **DDD**: combines CVD with z-scoring for automated divergence detection
- **VPSC**: combines volume profile with shape classification rules
- **SMF**: combines volume with bar-shape metrics for institutional footprint detection

The next file (`references/05-funding-oi-indicators.md`) covers crypto-specific indicators based on funding, OI, and liquidations — data streams that exist only in crypto futures markets.
