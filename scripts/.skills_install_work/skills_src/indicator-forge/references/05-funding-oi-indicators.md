# 05 — Funding & OI Indicators (Crypto-Specific)

This file covers indicators built from crypto-specific derivatives data: funding rates, open interest, and liquidations. These data streams exist only in perpetual futures markets and provide unique signals about market positioning.

## Table of Contents

1. The Crypto-Specific Data Landscape
2. Classical Funding/OI Indicators — Reframed
3. Novel Indicator: Positioning Stress Index (PSI)
4. Novel Indicator: Liquidation Cascade Predictor (LCP)
5. Novel Indicator: Crowding Reversal Signal (CRS)
6. Strategy Integration Patterns

---

## 1. The Crypto-Specific Data Landscape

Crypto perp markets produce three data streams that traditional markets lack:

- **Funding rate** — periodic payments between longs and shorts to keep perp price near spot. Indicates positioning pressure.
- **Open interest (OI)** — total number of open contracts. Indicates capital deployment.
- **Liquidations** — forced closures when positions hit their liquidation price. Indicates pain points.

These three streams, combined with price, form a richer dataset than what traditional futures traders have access to. The indicators in this file exploit this richness.

### Data sources

- **Binance Futures API**: `/fapi/v1/premiumIndex` (current funding), `/futures/data/openInterestHist` (OI history), `/futures/data/topLongShortPositionRatio` (top trader positioning)
- **Bybit V5 API**: `/v5/market/tickers` (funding + OI)
- **OKX API**: `/api/v5/public/funding-rate` and `/api/v5/public/open-interest`
- **Hyperliquid**: `metaAndAssetCtxs` endpoint (hourly funding)
- **Coinglass**: aggregated data across all venues (paid API for some endpoints)
- **Laevitas**: derivatives analytics

---

## 2. Classical Funding/OI Indicators — Reframed

### Funding Rate Z-Score

**Math:**
```
f_t = funding rate at bar t (per-interval, e.g., per 8h)
f_mean = SMA(f, window)   # default window 30 intervals
f_std = stdev(f, window)
funding_z_t = (f_t - f_mean) / max(f_std, 0.001)
```

**Structural insight:** The z-score normalizes funding to a comparable scale across assets and time periods. Z > 2 = extreme positive funding (overcrowded longs). Z < -2 = extreme negative funding (overcrowded shorts).

### OI-Price Divergence

**Math:**
```
oi_change_t = (OI_t - OI_{t-window}) / OI_{t-window}
price_change_t = (P_t - P_{t-window}) / P_{t-window}

divergence_t = sign(price_change_t) * (-sign(oi_change_t))
            = +1 if price up and OI down (short covering)
            = +1 if price down and OI up (new shorts)
            = -1 if price and OI move together (trend continuation)
```

**Structural insight:** The four-quadrant OI-price matrix (see `references/01-market-structure.md` §3 in futures-trading-pro skill). Divergence signals exhaustion of the current move.

### Long/Short Ratio as Sentiment

**Math:**
```
ls_ratio_t = longs_t / (longs_t + shorts_t)   # from exchange's top trader data
ls_z_t = (ls_ratio_t - mean(ls_ratio, 30)) / std(ls_ratio, 30)
```

**Structural insight:** The L/S ratio measures positioning. Extreme values (>0.7 or <0.3) indicate overcrowding. The z-score normalizes the absolute level to recent history.

---

## 3. Novel Indicator: Positioning Stress Index (PSI)

### Mathematical Definition

```
Inputs:
  funding_rates (series, per-interval, e.g., per 8h)
  open_interest (series, per bar)
  close prices (series, per bar)
  ATR period (default 14)
  funding window (default 30)  — for funding z-score
  oi window (default 30)       — for OI change z-score

Computation:
  # Component 1: Funding stress (z-scored)
  f_mean = SMA(funding_rates, funding_window)
  f_std = stdev(funding_rates, funding_window)
  funding_stress_t = (f_t - f_mean) / max(f_std, 0.001)
  
  # Component 2: OI dynamics (z-scored % change)
  oi_change_t = (OI_t - OI_{t-5}) / OI_{t-5}   # 5-bar % change
  oi_mean = SMA(oi_change, oi_window)
  oi_std = stdev(oi_change, oi_window)
  oi_stress_t = (oi_change_t - oi_mean) / max(oi_std, 0.001)
  
  # Component 3: Price-OI divergence (smoothed)
  price_change_t = sign(close_t - close_{t-5})
  oi_sign_t = sign(oi_change_t)
  raw_divergence_t = price_change_t * (-oi_sign_t)   # +1 if diverging
  divergence_smoothed_t = EMA(raw_divergence, 5)
  
  # Composite (weights sum to 1.0)
  PSI_t = 0.4 * funding_stress_t + 0.3 * oi_stress_t + 0.3 * divergence_smoothed_t * 2

Outputs:
  PSI: composite z-score
  PSI > 2.0 → extreme long crowding (reversal risk)
  PSI < -2.0 → extreme short crowding (reversal risk)
  |PSI| < 1.0 → balanced
```

### Novelty Justification

Standard funding analysis looks at funding alone. Standard OI analysis looks at OI alone. PSI combines three signals (funding, OI dynamics, price-OI divergence) into a single composite stress measure. The composition is the novelty — no standard indicator does this combination.

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_psi(
    closes: pd.Series,
    funding_rates: pd.Series,
    open_interest: pd.Series,
    funding_window: int = 30,
    oi_window: int = 30,
    atr_period: int = 14,
) -> pd.DataFrame:
    """Compute Positioning Stress Index."""
    df = pd.DataFrame({
        'close': closes,
        'funding': funding_rates,
        'oi': open_interest,
    })
    
    # Component 1: Funding stress
    df['f_mean'] = df['funding'].rolling(funding_window).mean()
    df['f_std'] = df['funding'].rolling(funding_window).std()
    df['funding_stress'] = (df['funding'] - df['f_mean']) / df['f_std'].replace(0, np.nan)
    
    # Component 2: OI dynamics
    df['oi_change'] = df['oi'].pct_change(5)
    df['oi_mean'] = df['oi_change'].rolling(oi_window).mean()
    df['oi_std'] = df['oi_change'].rolling(oi_window).std()
    df['oi_stress'] = (df['oi_change'] - df['oi_mean']) / df['oi_std'].replace(0, np.nan)
    
    # Component 3: Price-OI divergence
    df['price_sign'] = np.sign(df['close'].diff(5))
    df['oi_sign'] = np.sign(df['oi_change'])
    df['raw_div'] = df['price_sign'] * (-df['oi_sign'])
    df['div_smoothed'] = df['raw_div'].ewm(span=5, adjust=False).mean()
    
    # Composite
    df['psi'] = 0.4 * df['funding_stress'].fillna(0) + \
                0.3 * df['oi_stress'].fillna(0) + \
                0.3 * df['div_smoothed'].fillna(0) * 2
    
    return df
```

### Pine Script v5 Implementation

Note: Pine Script cannot easily fetch funding rate or OI data from external APIs in real-time. The implementation below assumes these values are provided via `request.security` or external data feeds.

```pinescript
//@version=5
indicator("Positioning Stress Index (PSI)", overlay=false)

funding_window = input.int(30, "Funding Window")
oi_window = input.int(30, "OI Window")

// These would be fetched from external data feeds
// For demonstration, we use syminfo or external inputs
funding_rate = input.float(0.0001, "Current Funding Rate (per interval)", step=0.0001)
oi_current = input.float(1000000, "Current Open Interest")
oi_5_bars_ago = input.float(990000, "OI 5 bars ago")

// Component 1: Funding stress (simplified - assumes you have funding history)
// In production, use request.security to fetch funding history
f_mean = ta.sma(funding_rate, funding_window)  # placeholder
f_std = ta.stdev(funding_rate, funding_window)
funding_stress = f_std > 0 ? (funding_rate - f_mean) / f_std : 0

// Component 2: OI stress
oi_change = (oi_current - oi_5_bars_ago) / oi_5_bars_ago
oi_mean = ta.sma(oi_change, oi_window)  # placeholder
oi_std = ta.stdev(oi_change, oi_window)
oi_stress = oi_std > 0 ? (oi_change - oi_mean) / oi_std : 0

// Component 3: Price-OI divergence
price_sign = math.sign(close - close[5])
oi_sign = math.sign(oi_change)
raw_div = price_sign * (-oi_sign)
div_smoothed = ta.ema(raw_div, 5)

psi = 0.4 * funding_stress + 0.3 * oi_stress + 0.3 * div_smoothed * 2

plot(psi, "PSI", color=color.red, linewidth=2)
hline(2.0, "Long Crowding", color=color.red, linestyle=hline.style_dashed)
hline(-2.0, "Short Crowding", color=color.green, linestyle=hline.style_dashed)
hline(0, "Neutral", color=color.gray)

bgcolor(psi > 2.0 ? color.new(color.red, 80) : psi < -2.0 ? color.new(color.green, 80) : na)

alertcondition(psi > 2.0, "PSI: Extreme Long Crowding", "Positioning stress > 2.0 — long reversal risk")
alertcondition(psi < -2.0, "PSI: Extreme Short Crowding", "Positioning stress < -2.0 — short reversal risk")
```

### Interpretation Guide

- **PSI > 2.0**: Extreme long crowding. Longs are paying excessive funding, OI is rising fast, and price-OI are diverging. Reversal risk is high.
- **PSI < -2.0**: Extreme short crowding. Symmetric.
- **|PSI| < 1.0**: Balanced positioning. Trade the technicals.

---

## 4. Novel Indicator: Liquidation Cascade Predictor (LCP)

### Mathematical Definition

```
Inputs:
  OHLCV data
  funding_rates (series)
  open_interest (series)
  ATR period (default 14)

Computation:
  # Cascade precursors:
  # 1. Extreme funding (>2 std from mean)
  # 2. OI at multi-day high (lots of positions to liquidate)
  # 3. Price approaching key level (where stops cluster)
  # 4. Volatility compressed (ATR percentile < 30)
  
  # Funding extremity
  f_z = (f_t - mean(f, 30)) / std(f, 30)
  funding_extreme = abs(f_z) > 1.5
  
  # OI extremity (percentile rank over 90 bars)
  oi_percentile = percentile_rank(OI, 90)
  oi_extreme = oi_percentile > 80
  
  # Volatility compression
  atr_percentile = percentile_rank(ATR(14), 90)
  vol_compressed = atr_percentile < 30
  
  # Distance to nearest key level (using recent swing high/low)
  swing_high = highest(high, 50)
  swing_low = lowest(low, 50)
  dist_to_high = (swing_high - close) / ATR
  dist_to_low = (close - swing_low) / ATR
  near_level = min(dist_to_high, dist_to_low) < 2.0
  
  # Cascade probability (heuristic composite)
  cascade_score = 0
  cascade_score += 0.35 if funding_extreme else 0
  cascade_score += 0.30 if oi_extreme else 0
  cascade_score += 0.20 if vol_compressed else 0
  cascade_score += 0.15 if near_level else 0
  
  # Direction: opposite to the overcrowded side
  cascade_direction = sign(f_z) * -1   # if funding positive (overcrowded longs), cascade direction is down
  
  LCP_t = cascade_score * cascade_direction
        # range: -1 to +1
        # negative = downside cascade risk (longs getting liquidated)
        # positive = upside cascade risk (shorts getting liquidated)

Outputs:
  LCP: cascade probability with direction
  |LCP| > 0.7 = high cascade risk
```

### Novelty Justification

Standard liquidation analysis is reactive — traders look at liquidation data after the cascade has happened. LCP is predictive — it identifies the conditions (extreme funding, high OI, compressed volatility, proximity to key levels) that precede cascades. The composition of four precursor signals is the novelty.

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_lcp(
    df: pd.DataFrame,
    funding_rates: pd.Series,
    open_interest: pd.Series,
    atr_period: int = 14,
    funding_window: int = 30,
    oi_window: int = 90,
) -> pd.DataFrame:
    """Compute Liquidation Cascade Predictor."""
    df = df.copy()
    df['funding'] = funding_rates
    df['oi'] = open_interest
    
    # ATR
    tr = pd.concat([
        df['high'] - df['low'],
        (df['high'] - df['close'].shift()).abs(),
        (df['low'] - df['close'].shift()).abs()
    ], axis=1).max(axis=1)
    df['atr'] = tr.ewm(alpha=1/atr_period, adjust=False).mean()
    
    # Funding extremity
    df['f_mean'] = df['funding'].rolling(funding_window).mean()
    df['f_std'] = df['funding'].rolling(funding_window).std()
    df['f_z'] = (df['funding'] - df['f_mean']) / df['f_std'].replace(0, np.nan)
    df['funding_extreme'] = df['f_z'].abs() > 1.5
    
    # OI percentile
    df['oi_percentile'] = df['oi'].rolling(oi_window).rank(pct=True) * 100
    df['oi_extreme'] = df['oi_percentile'] > 80
    
    # Volatility compression
    df['atr_percentile'] = df['atr'].rolling(oi_window).rank(pct=True) * 100
    df['vol_compressed'] = df['atr_percentile'] < 30
    
    # Distance to key levels
    df['swing_high'] = df['high'].rolling(50).max()
    df['swing_low'] = df['low'].rolling(50).min()
    df['dist_to_high'] = (df['swing_high'] - df['close']) / df['atr']
    df['dist_to_low'] = (df['close'] - df['swing_low']) / df['atr']
    df['near_level'] = df[['dist_to_high', 'dist_to_low']].min(axis=1) < 2.0
    
    # Cascade score
    cascade_score = (
        df['funding_extreme'].astype(float) * 0.35 +
        df['oi_extreme'].astype(float) * 0.30 +
        df['vol_compressed'].astype(float) * 0.20 +
        df['near_level'].astype(float) * 0.15
    )
    
    # Direction
    cascade_direction = -np.sign(df['f_z'].fillna(0))
    df['lcp'] = cascade_score * cascade_direction
    
    return df
```

### Interpretation Guide

- **LCP < -0.7**: High risk of downside cascade. Long positions are at risk of liquidation.
- **LCP > 0.7**: High risk of upside cascade (short squeeze). Short positions are at risk.
- **|LCP| < 0.4**: Low cascade risk. Normal trading conditions.

---

## 5. Novel Indicator: Crowding Reversal Signal (CRS)

### Mathematical Definition

```
Inputs:
  funding_rates (series, per-interval)
  open_interest (series, per bar)
  close prices (series)
  persistence_threshold = 3 (number of intervals funding must remain extreme)

Computation:
  # Step 1: Identify extreme funding (|z| > 1.5)
  f_z = (f_t - mean(f, 30)) / std(f, 30)
  extreme = abs(f_z) > 1.5
  
  # Step 2: Check persistence (funding has been extreme for N intervals)
  persistence = count_consecutive(extreme, lookback=persistence_threshold)
  is_persistent = persistence >= persistence_threshold
  
  # Step 3: Check OI trend (rising in overcrowded direction confirms)
  oi_rising = OI_t > OI_{t-3}
  oi_falling = OI_t < OI_{t-3}
  
  # Step 4: Price momentum deceleration
  price_mom = (close_t - close_{t-5}) / close_{t-5}
  mom_decelerating = abs(price_mom) < abs(price_mom_{t-5})  # momentum fading
  
  # Step 5: Composite
  if is_persistent and funding_z > 1.5:  # overcrowded longs
    if oi_rising:  # crowding is intensifying
      crs_strength = 1.0
    elif oi_falling:  # crowding is unwinding (already started)
      crs_strength = 0.5
    else:
      crs_strength = 0.7
    CRS = -crs_strength if mom_decelerating else -0.5 * crs_strength
        # negative = bearish reversal signal
  
  elif is_persistent and funding_z < -1.5:  # overcrowded shorts
    ... (symmetric, CRS = +crs_strength)
  
  else:
    CRS = 0

Outputs:
  CRS: range -1 to +1
  CRS < -0.7 = strong bearish reversal signal (longs about to unwind)
  CRS > 0.7 = strong bullish reversal signal (shorts about to unwind)
```

### Novelty Justification

Standard funding analysis treats funding extremes as static signals. CRS adds three dynamics: persistence (how long has funding been extreme), OI trend (is crowding growing or shrinking), and momentum deceleration (is price losing steam). The composition of these three dynamics makes CRS a much higher-quality reversal signal than raw funding.

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_crs(
    closes: pd.Series,
    funding_rates: pd.Series,
    open_interest: pd.Series,
    persistence_threshold: int = 3,
    funding_window: int = 30,
) -> pd.DataFrame:
    """Compute Crowding Reversal Signal."""
    df = pd.DataFrame({
        'close': closes,
        'funding': funding_rates,
        'oi': open_interest,
    })
    
    # Funding z-score
    df['f_mean'] = df['funding'].rolling(funding_window).mean()
    df['f_std'] = df['funding'].rolling(funding_window).std()
    df['f_z'] = (df['funding'] - df['f_mean']) / df['f_std'].replace(0, np.nan)
    
    # Extremity
    df['extreme'] = df['f_z'].abs() > 1.5
    
    # Persistence (consecutive count of extreme)
    df['persistence'] = 0
    for i in range(1, len(df)):
        if df['extreme'].iloc[i]:
            df.iloc[i, df.columns.get_loc('persistence')] = df['persistence'].iloc[i-1] + 1
        else:
            df.iloc[i, df.columns.get_loc('persistence')] =  0
    df['is_persistent'] = df['persistence'] >= persistence_threshold
    
    # OI trend
    df['oi_trend'] = np.sign(df['oi'].diff(3))
    
    # Price momentum deceleration
    df['mom_5'] = df['close'].pct_change(5)
    df['mom_5_prev'] = df['mom_5'].shift(5)
    df['mom_decel'] = df['mom_5'].abs() < df['mom_5_prev'].abs()
    
    # Composite CRS
    crs = np.zeros(len(df))
    for i in range(len(df)):
        if df['is_persistent'].iloc[i]:
            f_z = df['f_z'].iloc[i]
            if pd.isna(f_z):
                continue
            
            # Strength based on OI trend
            if f_z > 1.5:  # overcrowded longs
                if df['oi_trend'].iloc[i] > 0:
                    strength = 1.0
                elif df['oi_trend'].iloc[i] < 0:
                    strength = 0.5
                else:
                    strength = 0.7
                direction = -1  # bearish reversal
            elif f_z < -1.5:  # overcrowded shorts
                if df['oi_trend'].iloc[i] > 0:
                    strength = 1.0
                elif df['oi_trend'].iloc[i] < 0:
                    strength = 0.5
                else:
                    strength = 0.7
                direction = 1  # bullish reversal
            else:
                continue
            
            # Apply momentum deceleration filter
            if df['mom_decel'].iloc[i]:
                crs[i] = direction * strength
            else:
                crs[i] = direction * 0.5 * strength
    
    df['crs'] = crs
    return df
```

### Interpretation Guide

- **CRS < -0.7**: Strong bearish reversal signal. Longs are overcrowded, persistent, and momentum is decelerating. Consider counter-trend shorts.
- **CRS > 0.7**: Strong bullish reversal signal. Symmetric.
- **|CRS| < 0.4**: No reversal signal. Trade the technicals.

---

## 6. Strategy Integration Patterns

### Pattern 1: PSI for bias

Use PSI to determine market positioning bias:
- PSI > 2.0: avoid new longs, look for short setups
- PSI < -2.0: avoid new shorts, look for long setups
- |PSI| < 1.0: trade the technicals without positioning bias

### Pattern 2: LCP for risk management

When LCP signals high cascade risk, reduce position size or close existing positions:
- LCP < -0.7 and you are long: reduce position by 50% or close
- LCP > 0.7 and you are short: reduce position by 50% or close

### Pattern 3: CRS for contrarian entries

Use CRS as a contrarian entry signal:
- CRS < -0.7: enter short on the next technical confirmation (e.g., CHoCH down)
- CRS > 0.7: enter long on the next technical confirmation (e.g., CHoCH up)

---

## Final notes

The three novel funding/OI indicators (PSI, LCP, CRS) exploit the unique data streams available in crypto perp markets. They combine multiple signals into composite scores — a composition operator pattern that produces higher-quality signals than any single data stream in isolation.

The next file (`references/06-risk-indicators.md`) covers risk management indicators, including three novel indicators (ARA, CAPS, DRP) for adaptive position sizing and drawdown management.
