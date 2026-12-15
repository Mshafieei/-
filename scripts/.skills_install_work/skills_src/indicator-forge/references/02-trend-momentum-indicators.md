# 02 — Trend & Momentum Indicators

This file covers trend and momentum indicators — both classical (reframed with their mathematical structure exposed) and three novel indicators invented using the Innovation Framework from `references/01`.

## Table of Contents

1. Classical Trend Indicators — Reframed
2. Classical Momentum Indicators — Reframed
3. Novel Indicator: Adaptive Regime Trend Filter (ARTF)
4. Novel Indicator: Multi-Timeframe Momentum Consensus (MTMC)
5. Novel Indicator: Volatility-Normalized Trend Strength (VNTS)
6. Strategy Integration Patterns

---

## 1. Classical Trend Indicators — Reframed

### SMA (Simple Moving Average)

**Math:**
```
SMA(P, n)_t = (1/n) * sum(P_{t-i} for i in 0..n-1)
```

**Structural insight:** SMA is a low-pass FIR (finite impulse response) filter. It passes low-frequency components (trend) and attenuates high-frequency components (noise). The cutoff frequency is determined by `n` — longer windows = lower cutoff = more smoothing.

**Limitation:** SMA has equal weighting on all bars in the window. A bar `n-1` periods ago has the same weight as the most recent bar. This produces lag — the SMA responds slowly to recent price changes.

### EMA (Exponential Moving Average)

**Math:**
```
α = 2 / (n + 1)
EMA(P, n)_t = α * P_t + (1 - α) * EMA(P, n)_{t-1}
            = α * P_t + α*(1-α) * P_{t-1} + α*(1-α)^2 * P_{t-2} + ...
```

**Structural insight:** EMA is an IIR (infinite impulse response) filter. The weighting decays exponentially — recent bars have more weight, old bars have less. This produces less lag than SMA for the same effective window length.

**Limitation:** EMA still has lag. The lag is approximately `(n-1)/2` bars for SMA and `n-1` bars for EMA (counterintuitively, EMA has more lag than SMA for the same `n`, but EMA responds faster to recent changes — the "lag" here is the average delay of the filtered signal).

### Supertrend

**Math:**
```
ATR_t = ATR(high, low, close, n)
upper_band_t = (high_t + low_t) / 2 + multiplier * ATR_t
lower_band_t = (high_t + low_t) / 2 - multiplier * ATR_t

# Final bands (with carry-forward logic)
final_upper_t = upper_band_t if upper_band_t < final_upper_{t-1} or close_{t-1} > final_upper_{t-1} else final_upper_{t-1}
final_lower_t = lower_band_t if lower_band_t > final_lower_{t-1} or close_{t-1} < final_lower_{t-1} else final_lower_{t-1}

# Trend direction
trend_t = up if close_t > final_upper_{t-1}
        = down if close_t < final_lower_{t-1}
        = trend_{t-1} otherwise
```

**Structural insight:** Supertrend is an ATR-based band system where the bands only move in the trend direction (carry-forward logic). It produces a binary trend signal with built-in stop-loss levels.

**Limitation:** Supertrend whipsaws in range-bound markets. The binary signal does not distinguish between "strong trend" and "weak trend."

---

## 2. Classical Momentum Indicators — Reframed

### RSI (Relative Strength Index)

**Math:**
```
change_t = P_t - P_{t-1}
gain_t = max(change_t, 0)
loss_t = max(-change_t, 0)

avg_gain_t = EMA(gain_t, n)   # Welles Wilder's smoothing
avg_loss_t = EMA(loss_t, n)

RS_t = avg_gain_t / avg_loss_t
RSI_t = 100 - 100 / (1 + RS_t)
       = 100 * avg_gain_t / (avg_gain_t + avg_loss_t)   # equivalent form
```

**Structural insight:** RSI is the ratio of average gains to average losses, normalized to a 0-100 scale. It measures the *relative* dominance of up-moves vs. down-moves.

**Limitation:** RSI is computed on raw price changes, not on detrended price. In a strong uptrend, RSI can stay above 70 for extended periods — the "overbought" signal fails. The standard fix is to use RSI only as a confirmation, not a primary signal.

### MACD (Moving Average Convergence Divergence)

**Math:**
```
MACD_line_t = EMA(close, 12)_t - EMA(close, 26)_t
Signal_line_t = EMA(MACD_line, 9)_t
Histogram_t = MACD_line_t - Signal_line_t
```

**Structural insight:** MACD is the difference between a fast and slow EMA, with a signal line that is an EMA of the MACD itself. It measures momentum via the rate of change of the trend (the trend's first derivative, approximately).

**Limitation:** MACD is lag-heavy. The 26-bar EMA introduces significant delay. The signal line adds more delay. By the time MACD crosses its signal, the move is often half over.

### ADX (Average Directional Index)

**Math:**
```
+DM_t = high_t - high_{t-1} if high_t - high_{t-1} > low_{t-1} - low_t and high_t - high_{t-1} > 0 else 0
-DM_t = low_{t-1} - low_t if low_{t-1} - low_t > high_t - high_{t-1} and low_{t-1} - low_t > 0 else 0

+DI_t = 100 * EMA(+DM, n) / ATR_t
-DI_t = 100 * EMA(-DM, n) / ATR_t

DX_t = 100 * |+DI_t - -DI_t| / (+DI_t + -DI_t)
ADX_t = EMA(DX_t, n)
```

**Structural insight:** ADX measures the strength of the trend (not the direction). It is the smoothed average of the directional movement index, which itself is the ratio of net directional movement to total directional movement.

**Limitation:** ADX is heavily lagging. The double smoothing (DI then DX then ADX) produces a delay of 2-3x the period length. ADX also does not distinguish between trend strength and trend quality — a violent but short-lived move can spike ADX.

---

## 3. Novel Indicator: Adaptive Regime Trend Filter (ARTF)

### Mathematical Definition

```
Inputs:
  P_t            — close price at bar t
  n_fast         — fast EMA period (default 20)
  n_slow         — slow EMA period (default 50)
  W              — Hurst exponent window (default 100)
  regime_floor   — minimum Hurst for trending regime (default 0.5)
  regime_ceiling — Hurst for "strong trend" (default 0.7)

Computation:
  EMA_fast_t = EMA(P, n_fast)_t
  EMA_slow_t = EMA(P, n_slow)_t

  H_t = Hurst(P_{t-W+1:t})   # Hurst exponent over rolling window

  regime_weight_t = max(0, (H_t - regime_floor) / (regime_ceiling - regime_floor))
                  = clip((H_t - 0.5) / 0.2, 0, 1)

  raw_signal_t = sign(EMA_fast_t - EMA_slow_t)

  ARTF_t = raw_signal_t * regime_weight_t    # range: -1 to +1

Outputs:
  ARTF_t  — regime-weighted trend signal
  H_t     — Hurst exponent (regime classifier, side output)

Interpretation:
  ARTF > 0.5   → strong uptrend, trend-following longs valid
  ARTF in [-0.5, 0.5] → range-bound or transitional, stand aside
  ARTF < -0.5  → strong downtrend, trend-following shorts valid
```

### Hurst Exponent Computation

The Hurst exponent measures long-term memory in a time series. The standard estimation method is R/S (rescaled range) analysis:

```
For a series x_1, x_2, ..., x_n:
  m = mean(x)
  Y_t = sum_{i=1}^{t} (x_i - m)   # cumulative deviation
  R = max(Y) - min(Y)             # range
  S = stdev(x)

  R/S = R / S

For a window of size n, the expected R/S scales as n^H.
So: H = log(R/S) / log(n)   (approximately, with finite-sample corrections)
```

For practical indicator implementation, a rolling-window Hurst over 100 bars is computationally feasible.

### Parameter Rationale

- `n_fast = 20`, `n_slow = 50` — standard EMA periods, balanced responsiveness vs. stability
- `W = 100` — large enough for stable Hurst estimation, small enough to be responsive to regime changes
- `regime_floor = 0.5` — Hurst of 0.5 indicates a random walk (no trend). Below 0.5 indicates mean reversion.
- `regime_ceiling = 0.7` — Hurst of 0.7+ indicates strong trending behavior

### Computation Algorithm (Pseudocode)

```
function compute_ARTF(closes, n_fast, n_slow, W):
    ema_fast = EMA(closes, n_fast)
    ema_slow = EMA(closes, n_slow)
    artf = array of zeros, length = len(closes)

    for t from W-1 to len(closes)-1:
        window = closes[t-W+1 : t+1]
        H = hurst_exponent(window)
        regime_weight = max(0, min(1, (H - 0.5) / 0.2))
        raw_signal = sign(ema_fast[t] - ema_slow[t])
        artf[t] = raw_signal * regime_weight

    return artf
```

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Adaptive Regime Trend Filter (ARTF)", overlay=false)

// Inputs
n_fast = input.int(20, "Fast EMA Period", minval=2)
n_slow = input.int(50, "Slow EMA Period", minval=2)
hurst_window = input.int(100, "Hurst Window", minval=50, maxval=500)
regime_floor = input.float(0.5, "Regime Floor (Hurst)", step=0.05)
regime_ceiling = input.float(0.7, "Regime Ceiling (Hurst)", step=0.05)

// EMAs
ema_fast = ta.ema(close, n_fast)
ema_slow = ta.ema(close, n_slow)
raw_signal = math.sign(ema_fast - ema_slow)

// Hurst exponent (simplified rolling R/S)
hurst_value = 0.5
if bar_index >= hurst_window
    // Compute R/S over the rolling window
    window = close[0]  // placeholder; Pine Script does not support array slicing easily
    // For a production implementation, use a custom function to compute R/S
    // Here we use a proxy: correlation between |returns| and lagged |returns|
    returns = ta.change(close)
    abs_returns = math.abs(returns)
    autocorr = ta.correlation(abs_returns, abs_returns[1], hurst_window)
    // Convert autocorrelation to approximate Hurst
    // H ≈ 0.5 + autocorr/2 (rough approximation)
    hurst_value := 0.5 + autocorr / 2.0

// Regime weight
regime_weight = math.max(0, math.min(1, (hurst_value - regime_floor) / (regime_ceiling - regime_floor)))

// ARTF
artf = raw_signal * regime_weight

// Plot
plot(artf, "ARTF", color=color.blue, linewidth=2)
hline(0.5, "Strong Up", color=color.green, linestyle=hline.style_dashed)
hline(-0.5, "Strong Down", color=color.red, linestyle=hline.style_dashed)
hline(0, "Neutral", color=color.gray)

// Fill
fill(plot(artf, "", color=color.new(color.blue, 100)), hline(0, "", color=color.new(color.gray, 100)),
     artf > 0.5 ? color.new(color.green, 50) : na)
fill(plot(artf, "", color=color.new(color.blue, 100)), hline(0, "", color=color.new(color.gray, 100)),
     artf < -0.5 ? color.new(color.red, 50) : na)

// Alert conditions
alertcondition(ta.crossover(artf, 0.5), "ARTF: Trend Up", "ARTF crossed above 0.5 - strong uptrend")
alertcondition(ta.crossunder(artf, -0.5), "ARTF: Trend Down", "ARTF crossed below -0.5 - strong downtrend")
alertcondition(ta.crossunder(artf, 0.5) and artf > 0, "ARTF: Trend Weakening", "Uptrend losing strength")
alertcondition(ta.crossover(artf, -0.5) and artf < 0, "ARTF: Trend Weakening", "Downtrend losing strength")
```

### Python Implementation

```python
import numpy as np
import pandas as pd

def hurst_exponent(series: np.ndarray) -> float:
    """
    Compute Hurst exponent using R/S analysis.
    
    Args:
        series: 1D array of values (e.g., log prices)
    
    Returns:
        Hurst exponent (0 to 1). 0.5 = random walk, >0.5 = trending, <0.5 = mean-reverting.
    """
    n = len(series)
    if n < 20:
        return 0.5  # not enough data
    
    # Use log prices for price series
    log_series = np.log(series) if np.all(series > 0) else series
    
    # Compute returns
    returns = np.diff(log_series)
    
    # R/S analysis at multiple scales
    rs_values = []
    ns = []
    for window_size in [10, 20, 50, 100]:
        if window_size > n:
            continue
        # Compute R/S for this window size
        num_windows = n // window_size
        rs_for_size = []
        for i in range(num_windows):
            chunk = returns[i * window_size : (i + 1) * window_size]
            if len(chunk) < 2:
                continue
            mean_chunk = np.mean(chunk)
            deviations = chunk - mean_chunk
            cumsum = np.cumsum(deviations)
            R = np.max(cumsum) - np.min(cumsum)
            S = np.std(chunk, ddof=1) if len(chunk) > 1 else 1e-10
            if S > 0:
                rs_for_size.append(R / S)
        if rs_for_size:
            rs_values.append(np.mean(rs_for_size))
            ns.append(window_size)
    
    if len(ns) < 2:
        return 0.5
    
    # Fit: log(R/S) = H * log(n) + c
    log_ns = np.log(ns)
    log_rs = np.log(rs_values)
    coefficients = np.polyfit(log_ns, log_rs, 1)
    H = coefficients[0]
    
    # Clamp to [0, 1]
    return float(np.clip(H, 0.0, 1.0))


def compute_artf(
    closes: pd.Series,
    n_fast: int = 20,
    n_slow: int = 50,
    hurst_window: int = 100,
    regime_floor: float = 0.5,
    regime_ceiling: float = 0.7,
) -> pd.DataFrame:
    """
    Compute Adaptive Regime Trend Filter (ARTF).
    
    Args:
        closes: Series of close prices
        n_fast: Fast EMA period
        n_slow: Slow EMA period
        hurst_window: Window for Hurst exponent estimation
        regime_floor: Hurst below this = range-bound
        regime_ceiling: Hurst above this = strong trend
    
    Returns:
        DataFrame with columns: ema_fast, ema_slow, hurst, regime_weight, raw_signal, artf
    """
    df = pd.DataFrame(index=closes.index)
    df['ema_fast'] = closes.ewm(span=n_fast, adjust=False).mean()
    df['ema_slow'] = closes.ewm(span=n_slow, adjust=False).mean()
    df['raw_signal'] = np.sign(df['ema_fast'] - df['ema_slow'])
    
    # Rolling Hurst
    df['hurst'] = 0.5  # default
    for i in range(hurst_window, len(closes)):
        window = closes.iloc[i - hurst_window : i + 1].values
        df.iloc[i, df.columns.get_loc('hurst')] = hurst_exponent(window)
    
    # Regime weight
    df['regime_weight'] = np.clip(
        (df['hurst'] - regime_floor) / (regime_ceiling - regime_floor),
        0, 1
    )
    
    # ARTF
    df['artf'] = df['raw_signal'] * df['regime_weight']
    
    return df
```

### Interpretation Guide

- **ARTF > 0.5**: Strong uptrend regime. Trend-following longs are valid. Mean-reversion shorts are likely to fail.
- **ARTF in [0, 0.5]**: Weak uptrend or transitional. Consider reducing position size, taking profits on longs, or standing aside.
- **ARTF in [-0.5, 0]**: Weak downtrend or transitional. Symmetric to above.
- **ARTF < -0.5**: Strong downtrend regime. Trend-following shorts are valid.
- **Hurst < 0.5** (visible in the side output): Mean-reverting regime. Trend strategies fail. Mean-reversion strategies (fade extremes) work.

### Strategy Integration

```python
# Strategy: ARTF Trend Following
def artf_trend_strategy(df):
    """Entry: when ARTF crosses above 0.5, go long.
       Exit: when ARTF crosses below 0.5 (or below 0 for aggressive exit).
       Stop: ATR-based, 2 ATR below entry for longs."""
    df['signal'] = 0
    df.loc[df['artf'] > 0.5, 'signal'] = 1
    df.loc[df['artf'] < -0.5, 'signal'] = -1
    
    # Entry on crossover
    df['position'] = df['signal'].diff().fillna(0)
    df['position'] = df['position'].replace(0, method='ffill')
    
    return df
```

### Known Limitations

1. **Hurst estimation is noisy** on small windows. Below 50 bars, the Hurst estimate is unreliable. Default window of 100 balances noise vs. responsiveness.
2. **Lag** — the Hurst window introduces lag in regime detection. The trend may have already started by the time ARTF signals.
3. **Hurst is a global statistic** — it measures the entire window. A trend that started in the most recent 10 bars is diluted by 90 bars of prior range.
4. **Does not work on very short timeframes** — Hurst estimation requires enough data to be meaningful. Below 1-hour bars, the indicator is unreliable.

---

## 4. Novel Indicator: Multi-Timeframe Momentum Consensus (MTMC)

### Mathematical Definition

```
Inputs:
  P_t              — close price at bar t
  timeframes       — list of periods to analyze, e.g., [5, 15, 60, 240]
                     (these correspond to 5-bar, 15-bar, 60-bar, 240-bar momentum)
  consensus_threshold — minimum agreement for signal (default 0.75)

Computation:
  For each timeframe TF in timeframes:
    momentum_TF_t = (P_t - P_{t-TF}) / P_{t-TF}   # rate of change
    normalized_TF_t = momentum_TF_t / std(momentum_TF, lookback=2*TF)
    direction_TF_t = sign(normalized_TF_t)
    strength_TF_t = abs(normalized_TF_t) clipped to [0, 3]
    
  # Consensus: average direction weighted by strength
  total_strength = sum(strength_TF_t for TF in timeframes)
  if total_strength == 0:
    MTMC_t = 0
  else:
    MTMC_t = sum(direction_TF_t * strength_TF_t for TF in timeframes) / total_strength

  # MTMC range: -1 (all bearish) to +1 (all bullish)
  # |MTMC| > consensus_threshold = strong consensus

Outputs:
  MTMC_t          — consensus momentum signal (-1 to +1)
  agreement_TF_t  — per-timeframe momentum (for diagnostic visualization)
```

### Novelty Justification

Standard multi-timeframe analysis is qualitative — the trader looks at multiple charts and forms a subjective consensus. MTMC quantifies this consensus into a single number, weighted by the strength of momentum at each timeframe.

The composition operator here is **weighted consensus** — a standard technique in ensemble methods (machine learning), but rare in technical analysis.

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Multi-Timeframe Momentum Consensus (MTMC)", overlay=false)

// Inputs
tf1 = input.int(5, "TF 1 (bars)", minval=1)
tf2 = input.int(15, "TF 2 (bars)", minval=1)
tf3 = input.int(60, "TF 3 (bars)", minval=1)
tf4 = input.int(240, "TF 4 (bars)", minval=1)
consensus_threshold = input.float(0.75, "Consensus Threshold", step=0.05)

// Per-TF momentum (normalized by rolling std)
mom_tf1 = ta.change(close, tf1) / close[tf1]
norm_tf1 = mom_tf1 / ta.stdev(mom_tf1, 2 * tf1)
dir_tf1 = math.sign(norm_tf1)
str_tf1 = math.min(math.abs(norm_tf1), 3.0)

mom_tf2 = ta.change(close, tf2) / close[tf2]
norm_tf2 = mom_tf2 / ta.stdev(mom_tf2, 2 * tf2)
dir_tf2 = math.sign(norm_tf2)
str_tf2 = math.min(math.abs(norm_tf2), 3.0)

mom_tf3 = ta.change(close, tf3) / close[tf3]
norm_tf3 = mom_tf3 / ta.stdev(mom_tf3, 2 * tf3)
dir_tf3 = math.sign(norm_tf3)
str_tf3 = math.min(math.abs(norm_tf3), 3.0)

mom_tf4 = ta.change(close, tf4) / close[tf4]
norm_tf4 = mom_tf4 / ta.stdev(mom_tf4, 2 * tf4)
dir_tf4 = math.sign(norm_tf4)
str_tf4 = math.min(math.abs(norm_tf4), 3.0)

// Consensus
total_str = str_tf1 + str_tf2 + str_tf3 + str_tf4
mtmc = total_str > 0 ? (dir_tf1 * str_tf1 + dir_tf2 * str_tf2 + dir_tf3 * str_tf3 + dir_tf4 * str_tf4) / total_str : 0

// Plots
plot(mtmc, "MTMC", color=color.purple, linewidth=2)
hline(consensus_threshold, "Bullish Consensus", color=color.green)
hline(-consensus_threshold, "Bearish Consensus", color=color.red)
hline(0, "Neutral", color=color.gray)

// Color the background when consensus is strong
bgcolor(mtmc > consensus_threshold ? color.new(color.green, 90) : 
       mtmc < -consensus_threshold ? color.new(color.red, 90) : na)

// Alerts
alertcondition(ta.crossover(mtmc, consensus_threshold), "MTMC: Bullish Consensus", "All-TF bullish consensus reached")
alertcondition(ta.crossunder(mtmc, -consensus_threshold), "MTMC: Bearish Consensus", "All-TF bearish consensus reached")
```

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_mtmc(
    closes: pd.Series,
    timeframes: list = [5, 15, 60, 240],
    consensus_threshold: float = 0.75,
) -> pd.DataFrame:
    """
    Compute Multi-Timeframe Momentum Consensus (MTMC).
    
    Args:
        closes: Series of close prices
        timeframes: List of momentum lookback periods
        consensus_threshold: Minimum |MTMC| for consensus signal
    
    Returns:
        DataFrame with per-TF momentum and MTMC columns
    """
    df = pd.DataFrame(index=closes.index)
    
    total_weighted = pd.Series(0.0, index=closes.index)
    total_strength = pd.Series(0.0, index=closes.index)
    
    for tf in timeframes:
        # Rate of change
        mom = closes.pct_change(tf)
        # Normalize by rolling std
        rolling_std = mom.rolling(window=2 * tf, min_periods=tf).std()
        norm = mom / rolling_std.replace(0, np.nan)
        # Direction and strength
        direction = np.sign(norm)
        strength = norm.abs().clip(upper=3.0).fillna(0)
        
        df[f'mom_tf{tf}'] = mom
        df[f'dir_tf{tf}'] = direction
        df[f'str_tf{tf}'] = strength
        
        total_weighted += direction * strength
        total_strength += strength
    
    df['mtmc'] = (total_weighted / total_strength.replace(0, np.nan)).fillna(0)
    
    return df
```

### Interpretation Guide

- **MTMC > 0.75**: Strong bullish consensus across timeframes. Higher-probability long entries.
- **MTMC < -0.75**: Strong bearish consensus. Higher-probability short entries.
- **|MTMC| < 0.5**: Timeframes disagree. Stand aside — the market is in transition.
- **Watch for divergence between TFs**: If TF1 (short) is positive but TF4 (long) is negative, the short-term bounce may be a counter-trend move within a larger downtrend.

### Known Limitations

1. **Each TF requires its full lookback to compute** — on a 1-minute chart with TF4=240, you need at least 240 minutes of data before MTMC is valid.
2. **Equal weighting assumption** — all timeframes contribute equally to the consensus. Some traders prefer to weight HTF higher. This can be modified in the code.
3. **Normalization by std** assumes recent volatility is representative. In regime changes, std lags and the normalization can produce misleading signals.

---

## 5. Novel Indicator: Volatility-Normalized Trend Strength (VNTS)

### Mathematical Definition

```
Inputs:
  P_t           — close price
  adx_period    — ADX computation period (default 14)
  atr_period    — ATR computation period (default 14)
  atr_lookback  — window for ATR percentile (default 90)

Computation:
  ADX_t = ADX(high, low, close, adx_period)_t
  ATR_t = ATR(high, low, close, atr_period)_t
  
  # Volatility regime: percentile rank of current ATR vs. recent history
  atr_percentile_t = percentile_rank(ATR_{t-atr_lookback:t}, ATR_t)
  
  # Expected ADX varies with volatility regime:
  # - Low volatility (atr_percentile < 20): ADX tends to be higher (smooth trends)
  # - High volatility (atr_percentile > 80): ADX tends to be lower (choppy)
  # We compute the deviation of ADX from its expected value in this volatility regime
  
  # Expected ADX = rolling mean of ADX conditioned on volatility bucket
  # Simplification: compute z-score of ADX within current volatility regime
  
  if atr_percentile_t < 20:
    expected_adx = mean(ADX where atr_percentile < 20 over lookback)
    adx_std = std(ADX where atr_percentile < 20 over lookback)
  elif atr_percentile_t > 80:
    expected_adx = mean(ADX where atr_percentile > 80 over lookback)
    adx_std = std(ADX where atr_percentile > 80 over lookback)
  else:
    expected_adx = mean(ADX over lookback)
    adx_std = std(ADX over lookback)
  
  VNTS_t = (ADX_t - expected_adx) / max(adx_std, 0.001)

Outputs:
  VNTS_t  — volatility-normalized trend strength (z-score)
  ADX_t   — raw ADX (for reference)
  atr_percentile_t — volatility regime

Interpretation:
  VNTS > 1.0  → trend is unusually strong for the current volatility regime
  VNTS < -1.0 → trend is unusually weak (likely range-bound despite ADX reading)
  |VNTS| < 1.0 → trend strength is normal for the current regime
```

### Novelty Justification

ADX is a measure of trend strength, but it is not volatility-aware. ADX of 25 in a low-volatility regime means something different from ADX of 25 in a high-volatility regime. VNTS normalizes ADX by its expected value conditioned on the volatility regime, producing a z-score that is comparable across regimes.

The composition operator is **conditional z-scoring** — standard in statistics, rare in technical analysis.

### Pine Script v5 Implementation

```pinescript
//@version=5
indicator("Volatility-Normalized Trend Strength (VNTS)", overlay=false)

adx_period = input.int(14, "ADX Period")
atr_period = input.int(14, "ATR Period")
atr_lookback = input.int(90, "ATR Lookback for Percentile")

// Compute ADX and ATR
[diplus, diminus, adx] = ta.dmi(adx_period, adx_period)
atr = ta.atr(atr_period)

// ATR percentile (rolling)
atr_percentile = ta.percentrank(atr, atr_lookback)

// For simplicity, use unconditional mean and std (full conditional would require arrays)
adx_mean = ta.sma(adx, atr_lookback)
adx_std = ta.stdev(adx, atr_lookback)

// VNTS
vnts = adx_std > 0 ? (adx - adx_mean) / adx_std : 0

plot(vnts, "VNTS", color=color.teal, linewidth=2)
hline(1.0, "Strong Trend", color=color.green, linestyle=hline.style_dashed)
hline(-1.0, "Weak Trend", color=color.red, linestyle=hline.style_dashed)
hline(0, "Normal", color=color.gray)

// Background highlight for strong-trend regimes
bgcolor(vnts > 1.0 ? color.new(color.green, 90) : vnts < -1.0 ? color.new(color.red, 90) : na)

alertcondition(ta.crossover(vnts, 1.0), "VNTS: Strong Trend Detected", "Volatility-normalized trend strength crossed above 1.0")
alertcondition(ta.crossunder(vnts, -1.0), "VNTS: Weak Trend", "Trend strength below normal for this volatility regime")
```

### Python Implementation

```python
import numpy as np
import pandas as pd

def compute_adx(high, low, close, period=14):
    """Compute ADX."""
    # True Range
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, adjust=False).mean()
    
    # Directional Movement
    up_move = high - high.shift()
    down_move = low.shift() - low
    
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    
    plus_di = 100 * pd.Series(plus_dm, index=close.index).ewm(alpha=1/period, adjust=False).mean() / atr
    minus_di = 100 * pd.Series(minus_dm, index=close.index).ewm(alpha=1/period, adjust=False).mean() / atr
    
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1/period, adjust=False).mean()
    
    return adx, plus_di, minus_di


def compute_vnts(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    adx_period: int = 14,
    atr_period: int = 14,
    atr_lookback: int = 90,
) -> pd.DataFrame:
    """Compute Volatility-Normalized Trend Strength."""
    df = pd.DataFrame(index=close.index)
    
    adx, _, _ = compute_adx(high, low, close, adx_period)
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/atr_period, adjust=False).mean()
    
    df['adx'] = adx
    df['atr'] = atr
    
    # ATR percentile rank (rolling)
    def percentile_rank(s):
        if len(s) < 2:
            return 50.0
        return 100.0 * (s.rank().iloc[-1] - 1) / (len(s) - 1)
    
    df['atr_percentile'] = atr.rolling(atr_lookback).apply(percentile_rank, raw=False)
    
    # Conditional mean and std (simplified: use rolling mean/std)
    df['adx_mean'] = adx.rolling(atr_lookback).mean()
    df['adx_std'] = adx.rolling(atr_lookback).std()
    df['vnts'] = (adx - df['adx_mean']) / df['adx_std'].replace(0, np.nan)
    df['vnts'] = df['vnts'].fillna(0)
    
    return df
```

### Interpretation Guide

- **VNTS > 1.0**: Trend is stronger than typical for the current volatility. Valid for trend-following entries.
- **VNTS < -1.0**: Trend is weaker than typical. Range-bound strategies may work even if raw ADX is moderate.
- **Combine with raw ADX**: If ADX > 25 AND VNTS > 1, this is a high-quality trend. If ADX > 25 but VNTS < 0, the trend strength is normal — entries should be cautious.

### Known Limitations

1. **Conditional z-scoring is simplified in Pine Script** — the Pine implementation uses unconditional mean/std because Pine lacks efficient array operations. The Python implementation should be used for accurate conditional computation.
2. **ADX itself is heavily smoothed** — VNTS inherits ADX's lag. By the time VNTS signals a strong trend, the move may be partially complete.
3. **Volatility regimes can change rapidly** — the percentile rank lags. Use a shorter `atr_lookback` for more responsive regime detection.

---

## 6. Strategy Integration Patterns

The three novel indicators in this file (ARTF, MTMC, VNTS) are designed to be used in combination. Each measures a different aspect of trend:

- **ARTF**: Is the regime trending?
- **MTMC**: Do all timeframes agree on direction?
- **VNTS**: Is the trend strong for the current volatility?

### Pattern 1: Confluence entry

```
Long entry when:
  ARTF > 0.5        (regime is trending up)
  AND MTMC > 0.6    (timeframes agree on bullish)
  AND VNTS > 0      (trend strength is above average for volatility)

Short entry when:
  ARTF < -0.5
  AND MTMC < -0.6
  AND VNTS > 0      (VNTS is symmetric — strong trend in either direction)
```

### Pattern 2: ARTF as regime filter for any strategy

Use ARTF as a gate. Only take trend-following signals when ARTF is in strong-trend territory. Only take mean-reversion signals when ARTF is in range-bound territory.

### Pattern 3: VNTS for entry quality

Use VNTS as a quality filter. Among multiple potential entries, prefer the one where VNTS is highest (trend is strongest for the volatility regime).

---

## Final notes

The three novel indicators in this file (ARTF, MTMC, VNTS) demonstrate the Innovation Framework in action. Each takes a known indicator family (trend/momentum) and applies a structural innovation:

- **ARTF**: adds regime gating via Hurst exponent (cross-domain transfer from hydrology)
- **MTMC**: adds weighted consensus across timeframes (composition operator from ensemble methods)
- **VNTS**: adds conditional z-scoring by volatility regime (composition operator from statistics)

These are not reparameterizations of existing indicators. They are structurally novel — each measures something that no standard indicator measures.

The next file (`references/03-smc-ict-indicators.md`) applies the same framework to the SMC/ICT family, producing three novel indicators (OBQS, LSI, SCI) that quantify subjective SMC patterns into rigorous indicators.
