# 01 — Feature Engineering: Transforming Market Data into ML Features

This file is the foundation of the entire AI Trade Brain. Without proper feature engineering, no ML model — no matter how sophisticated — will produce useful predictions. The core insight: **raw indicator values are not features.** A model trained on "RSI = 47" learns nothing. A model trained on "RSI crossed above 30 in the last 3 bars while in a trending-up regime" learns something.

## Table of Contents

1. Why Feature Engineering Matters
2. Indicator-Derived Features
3. Price-Derived Features
4. Volume/OrderFlow Features
5. Funding/OI Features (Crypto-Specific)
6. Trade History Features
7. Macro Context Features
8. Feature Scaling and Normalization
9. Feature Selection
10. Bias Prevention: Look-Ahead and Survivorship

---

## 1. Why Feature Engineering Matters

In traditional ML (image recognition, NLP), the model does feature extraction automatically via deep learning. In trading, this approach fails because:

1. **Signal-to-noise ratio is extremely low.** Markets are 99% noise, 1% signal. Deep learning on raw OHLCV learns the noise.
2. **Data is limited.** 5 years of 1-hour bars = 44,000 samples. Image models train on millions. Without explicit features, the model overfits.
3. **Domain knowledge matters.** Traders know that "RSI crossing 30" is meaningful. The model does not know this unless we tell it.

The fix: engineer features that capture domain knowledge. The model's job is to learn the *combination* of features that predicts returns, not to learn what the features mean.

---

## 2. Indicator-Derived Features

### RSI features

Raw RSI is a number 0-100. The model needs to know:

```python
def rsi_features(rsi_series, lookback=14):
    """Engineer RSI features."""
    features = pd.DataFrame(index=rsi_series.index)
    
    # State (categorical — one-hot encoded later)
    features['rsi_state'] = pd.cut(rsi_series, bins=[0, 30, 70, 100],
                                    labels=['oversold', 'neutral', 'overbought'])
    
    # Crossover signals (binary)
    features['rsi_cross_above_30'] = (rsi_series > 30) & (rsi_series.shift(1) <= 30)
    features['rsi_cross_below_70'] = (rsi_series < 70) & (rsi_series.shift(1) >= 70)
    features['rsi_cross_above_50'] = (rsi_series > 50) & (rsi_series.shift(1) <= 50)
    
    # Slope (momentum of RSI)
    features['rsi_slope_3bar'] = rsi_series - rsi_series.shift(3)
    features['rsi_slope_5bar'] = rsi_series - rsi_series.shift(5)
    
    # Distance to extreme (mean-reversion signal)
    features['rsi_dist_to_30'] = rsi_series - 30
    features['rsi_dist_to_70'] = 70 - rsi_series
    
    # Z-score (normalized RSI)
    features['rsi_z'] = (rsi_series - rsi_series.rolling(50).mean()) / \
                        rsi_series.rolling(50).std()
    
    return features
```

### MACD features

```python
def macd_features(macd_line, signal_line, histogram):
    """Engineer MACD features."""
    features = pd.DataFrame(index=macd_line.index)
    
    # Crossover signals
    features['macd_bullish_cross'] = (macd_line > signal_line) & (macd_line.shift(1) <= signal_line.shift(1))
    features['macd_bearish_cross'] = (macd_line < signal_line) & (macd_line.shift(1) >= signal_line.shift(1))
    
    # Histogram state
    features['hist_positive'] = histogram > 0
    features['hist_slope'] = histogram - histogram.shift(3)
    
    # Divergence from zero (momentum strength)
    features['hist_z'] = (histogram - histogram.rolling(50).mean()) / \
                         histogram.rolling(50).std()
    
    # Distance between MACD and signal
    features['macd_signal_spread'] = (macd_line - signal_line).abs()
    
    return features
```

### EMA features

```python
def ema_features(ema_fast, ema_slow, close):
    """Engineer EMA crossover features."""
    features = pd.DataFrame(index=ema_fast.index)
    
    # Alignment (binary)
    features['ema_bullish_alignment'] = ema_fast > ema_slow
    features['ema_bearish_alignment'] = ema_fast < ema_slow
    
    # Distance (continuous — how far apart)
    features['ema_spread_pct'] = (ema_fast - ema_slow) / ema_slow * 100
    
    # Recent crossover (within N bars)
    features['ema_cross_within_5'] = (
        ((ema_fast > ema_slow) & (ema_fast.shift(5) <= ema_slow.shift(5))) |
        ((ema_fast < ema_slow) & (ema_fast.shift(5) >= ema_slow.shift(5)))
    )
    
    # Price relative to EMAs
    features['price_above_ema_fast'] = close > ema_fast
    features['price_above_ema_slow'] = close > ema_slow
    features['price_dist_from_ema_fast_pct'] = (close - ema_fast) / ema_fast * 100
    
    # EMA slope (trend direction)
    features['ema_fast_slope'] = (ema_fast - ema_fast.shift(5)) / ema_fast.shift(5)
    features['ema_slow_slope'] = (ema_slow - ema_slow.shift(5)) / ema_slow.shift(5)
    
    return features
```

### ATR features

```python
def atr_features(atr, lookback=90):
    """Engineer ATR (volatility) features."""
    features = pd.DataFrame(index=atr.index)
    
    # Volatility regime (percentile rank)
    features['atr_percentile_90d'] = atr.rolling(lookback).rank(pct=True) * 100
    
    # State (categorical)
    features['vol_regime'] = pd.cut(features['atr_percentile_90d'],
                                     bins=[0, 20, 80, 100],
                                     labels=['low_vol', 'normal_vol', 'high_vol'])
    
    # ATR change (volatility expanding or compressing)
    features['atr_change_5bar'] = atr.pct_change(5)
    
    # ATR z-score
    features['atr_z'] = (atr - atr.rolling(50).mean()) / atr.rolling(50).std()
    
    return features
```

---

## 3. Price-Derived Features

### Returns at multiple horizons

```python
def return_features(close):
    """Returns at multiple horizons."""
    features = pd.DataFrame(index=close.index)
    
    for horizon in [1, 3, 5, 10, 20, 50]:
        features[f'return_{horizon}bar'] = close.pct_change(horizon)
    
    # Log returns (better for statistical properties)
    for horizon in [1, 5, 20]:
        features[f'log_return_{horizon}bar'] = np.log(close / close.shift(horizon))
    
    # Cumulative return over recent window
    features['cum_return_20bar'] = close.pct_change(20)
    
    return features
```

### Candle pattern features

```python
def candle_features(df):
    """Engineer candle pattern features."""
    features = pd.DataFrame(index=df.index)
    
    body = (df['close'] - df['open']).abs()
    range_ = df['high'] - df['low']
    range_ = range_.replace(0, np.nan)
    
    # Body ratio (how much of the range was the body)
    features['body_ratio'] = body / range_
    
    # Upper wick ratio
    features['upper_wick_ratio'] = (df['high'] - df[['open', 'close']].max(axis=1)) / range_
    
    # Lower wick ratio
    features['lower_wick_ratio'] = (df[['open', 'close']].min(axis=1) - df['low']) / range_
    
    # Direction
    features['bullish_candle'] = df['close'] > df['open']
    features['bearish_candle'] = df['close'] < df['open']
    
    # Doji (small body)
    features['is_doji'] = features['body_ratio'] < 0.1
    
    # Hammer (long lower wick, small body)
    features['is_hammer'] = (features['lower_wick_ratio'] > 0.6) & (features['body_ratio'] < 0.3)
    
    # Engulfing patterns
    prev_bullish = df['close'].shift(1) > df['open'].shift(1)
    features['bullish_engulfing'] = (
        prev_bullish & 
        (df['close'] > df['open']) & 
        (df['close'] > df['close'].shift(1)) & 
        (df['open'] < df['open'].shift(1))
    )
    
    return features
```

### Swing high/low features

```python
def swing_features(df, lookback=20):
    """Engineer swing level features."""
    features = pd.DataFrame(index=df.index)
    
    features['swing_high_20'] = df['high'].rolling(lookback).max()
    features['swing_low_20'] = df['low'].rolling(lookback).min()
    
    # Distance to swing levels
    features['dist_to_swing_high_pct'] = (features['swing_high_20'] - df['close']) / df['close'] * 100
    features['dist_to_swing_low_pct'] = (df['close'] - features['swing_low_20']) / df['close'] * 100
    
    # Recent sweep (price exceeded swing level then returned)
    features['swept_high_5bar'] = (df['high'] > features['swing_high_20'].shift(1)) & \
                                   (df['close'] < features['swing_high_20'].shift(1))
    features['swept_low_5bar'] = (df['low'] < features['swing_low_20'].shift(1)) & \
                                   (df['close'] > features['swing_low_20'].shift(1))
    
    return features
```

---

## 4. Volume/OrderFlow Features

### Volume features

```python
def volume_features(volume, lookback=20):
    """Engineer volume features."""
    features = pd.DataFrame(index=volume.index)
    
    # Volume z-score
    features['vol_z'] = (volume - volume.rolling(50).mean()) / volume.rolling(50).std()
    
    # Volume ratio (current vs average)
    features['vol_ratio_to_avg'] = volume / volume.rolling(lookback).mean()
    
    # Volume spike (above 2x average)
    features['vol_spike_2x'] = features['vol_ratio_to_avg'] > 2.0
    
    # Volume trend (rising or falling)
    features['vol_trend_5bar'] = volume.pct_change(5)
    
    # Relative volume (current bar vs cumulative distribution)
    features['vol_percentile_90d'] = volume.rolling(90).rank(pct=True) * 100
    
    return features
```

### Delta features (approximate)

```python
def delta_features(df):
    """Engineer volume delta features (approximate)."""
    features = pd.DataFrame(index=df.index)
    
    # Approximate delta using close position in range
    hl_range = (df['high'] - df['low']).replace(0, np.nan)
    close_position = (df['close'] - df['low']) / hl_range
    
    # Per-bar delta approximation
    features['delta_approx'] = df['volume'] * (2 * close_position - 1)
    
    # CVD (cumulative volume delta)
    features['cvd'] = features['delta_approx'].cumsum()
    
    # CVD change
    features['cvd_change_5bar'] = features['cvd'].diff(5)
    
    # Delta divergence (price up but delta down, or vice versa)
    price_change = df['close'].diff(5)
    features['bullish_divergence'] = (price_change < 0) & (features['cvd_change_5bar'] > 0)
    features['bearish_divergence'] = (price_change > 0) & (features['cvd_change_5bar'] < 0)
    
    return features
```

---

## 5. Funding/OI Features (Crypto-Specific)

```python
def funding_oi_features(funding, oi, lookback=30):
    """Engineer funding rate and open interest features."""
    features = pd.DataFrame(index=funding.index)
    
    # Funding z-score
    features['funding_z'] = (funding - funding.rolling(lookback).mean()) / \
                              funding.rolling(lookback).std()
    
    # Funding state (categorical)
    features['funding_state'] = pd.cut(features['funding_z'],
                                       bins=[-float('inf'), -1.5, 1.5, float('inf')],
                                       labels=['extreme_short', 'balanced', 'extreme_long'])
    
    # Annualized yield (for interpretation)
    features['funding_annualized_pct'] = funding * 3 * 365 * 100  # for 8h funding
    
    # OI dynamics
    features['oi_change_5bar'] = oi.pct_change(5)
    features['oi_change_20bar'] = oi.pct_change(20)
    
    # OI percentile (high OI = more positions to liquidate)
    features['oi_percentile_90d'] = oi.rolling(90).rank(pct=True) * 100
    
    # OI acceleration (rate of change of rate of change)
    features['oi_acceleration'] = features['oi_change_5bar'].diff(5)
    
    # Funding-OI composite (overcrowding signal)
    features['overcrowding_long'] = (features['funding_z'] > 1.5) & (features['oi_change_5bar'] > 0)
    features['overcrowding_short'] = (features['funding_z'] < -1.5) & (features['oi_change_5bar'] > 0)
    
    return features
```

---

## 6. Trade History Features

These features use the trader's own history to inform current decisions.

```python
def trade_history_features(trade_history_df, current_time):
    """Engineer features from trade history."""
    features = {}
    
    if len(trade_history_df) < 10:
        # Insufficient history
        return {
            'recent_win_rate': 0.5,
            'recent_avg_r': 0.0,
            'current_drawdown_pct': 0.0,
            'days_since_last_loss': 0,
            'recent_streak': 0,
        }
    
    # Last 30 trades
    recent = trade_history_df.tail(30)
    features['recent_win_rate'] = (recent['pnl'] > 0).mean()
    features['recent_avg_r'] = recent['r_multiple'].mean()
    
    # Rolling expectancy
    features['rolling_expectancy_50'] = trade_history_df.tail(50)['r_multiple'].mean()
    
    # Current drawdown
    cumulative = trade_history_df['pnl'].cumsum()
    peak = cumulative.expanding().max()
    current_dd = (peak.iloc[-1] - cumulative.iloc[-1]) / peak.iloc[-1] if peak.iloc[-1] > 0 else 0
    features['current_drawdown_pct'] = current_dd
    
    # Days since last loss (for tilt detection)
    last_loss_idx = (recent['pnl'] < 0).values[::-1].argmax()
    features['days_since_last_loss'] = last_loss_idx if last_loss_idx < len(recent) else 30
    
    # Streak (consecutive wins or losses)
    streak = 0
    last_was_win = None
    for pnl in recent['pnl'].values[::-1]:
        is_win = pnl > 0
        if last_was_win is None:
            last_was_win = is_win
            streak = 1
        elif is_win == last_was_win:
            streak += 1
        else:
            break
    features['recent_streak'] = streak if last_was_win else -streak
    
    # Time of day pattern (do you trade better at certain hours?)
    recent['hour'] = pd.to_datetime(recent['entry_time']).dt.hour
    hourly_win_rate = recent.groupby('hour')['pnl'].apply(lambda x: (x > 0).mean())
    current_hour = pd.to_datetime(current_time).hour
    features['hourly_win_rate'] = hourly_win_rate.get(current_hour, 0.5)
    
    return features
```

---

## 7. Macro Context Features

```python
def macro_features(timestamp, events_calendar):
    """Engineer macro context features."""
    features = {}
    
    dt = pd.to_datetime(timestamp)
    
    # Time of day (crypto has intra-day patterns)
    features['hour_of_day'] = dt.hour
    features['is_asia_session'] = 0 <= dt.hour < 8
    features['is_europe_session'] = 8 <= dt.hour < 16
    features['is_us_session'] = 16 <= dt.hour < 24
    
    # Day of week
    features['day_of_week'] = dt.dayofweek
    features['is_weekend'] = dt.dayofweek >= 5
    
    # Days to/from FOMC
    if events_calendar:
        next_fomc = find_next_event(events_calendar, 'FOMC', dt)
        if next_fomc:
            features['days_to_fomc'] = (next_fomc - dt).days
            features['is_fomc_day'] = features['days_to_fomc'] == 0
            features['is_pre_fomc_24h'] = features['days_to_fomc'] == 1
    
    # CPI release flag
    features['is_cpi_day'] = check_cpi_release(dt, events_calendar)
    
    # End of month / quarter (institutional rebalancing)
    features['is_month_end'] = dt.day == dt.days_in_month
    features['is_quarter_end'] = dt.month in [3, 6, 9, 12] and dt.day == dt.days_in_month
    
    return features
```

---

## 8. Feature Scaling and Normalization

ML models perform better with scaled features. Different models need different scaling:

```python
def scale_features(train_features, val_features, test_features, model_type='tree'):
    """Scale features appropriately for the model type."""
    from sklearn.preprocessing import StandardScaler, MinMaxScaler, RobustScaler
    
    if model_type == 'tree':
        # Tree-based models (RF, XGBoost) do not need scaling
        return train_features, val_features, test_features
    
    elif model_type == 'linear':
        # Linear models need standardization
        scaler = StandardScaler()
        train_scaled = scaler.fit_transform(train_features)
        val_scaled = scaler.transform(val_features)
        test_scaled = scaler.transform(test_features)
        return train_scaled, val_scaled, test_scaled
    
    elif model_type == 'neural':
        # Neural networks prefer MinMax scaling
        scaler = MinMaxScaler()
        train_scaled = scaler.fit_transform(train_features)
        val_scaled = scaler.transform(val_features)
        test_scaled = scaler.transform(test_features)
        return train_scaled, val_scaled, test_scaled
    
    elif model_type == 'robust':
        # Robust to outliers
        scaler = RobustScaler()
        train_scaled = scaler.fit_transform(train_features)
        val_scaled = scaler.transform(val_features)
        test_scaled = scaler.transform(test_features)
        return train_scaled, val_scaled, test_scaled
```

**Rule:** Fit scaler ONLY on training data, then apply to validation and test. Fitting on all data causes look-ahead bias.

---

## 9. Feature Selection

After engineering 50+ features, many will be useless or redundant. Feature selection reduces overfitting and improves model speed.

### Mutual information

```python
def select_features_mutual_info(X, y, top_k=20):
    """Select top-k features by mutual information with target."""
    from sklearn.feature_selection import mutual_info_classif
    
    mi_scores = mutual_info_classif(X, y, random_state=42)
    feature_scores = pd.Series(mi_scores, index=X.columns)
    selected = feature_scores.nlargest(top_k).index.tolist()
    
    return selected
```

### Recursive Feature Elimination (RFE)

```python
def select_features_rfe(X, y, n_features=15):
    """Select features using recursive feature elimination."""
    from sklearn.feature_selection import RFECV
    from sklearn.ensemble import RandomForestClassifier
    
    estimator = RandomForestClassifier(n_estimators=100, random_state=42)
    selector = RFECV(estimator, min_features_to_select=n_features, cv=5)
    selector.fit(X, y)
    
    selected = X.columns[selector.support_].tolist()
    return selected
```

### Permutation importance (post-training)

```python
def compute_permutation_importance(model, X_val, y_val):
    """Compute permutation importance on validation data."""
    from sklearn.inspection import permutation_importance
    
    result = permutation_importance(model, X_val, y_val, n_repeats=10, random_state=42)
    
    importance_df = pd.DataFrame({
        'feature': X_val.columns,
        'importance_mean': result.importances_mean,
        'importance_std': result.importances_std
    }).sort_values('importance_mean', ascending=False)
    
    return importance_df
```

---

## 10. Bias Prevention: Look-Ahead and Survivorship

Two biases that silently destroy ML trading models:

### Look-ahead bias

Using information that would not have been available at the time of the decision.

**Common sources:**
- Using `close[0]` (current bar's close) to compute features used for entering on the current bar
- Using normalized features that include future data (e.g., z-score computed on full dataset)
- Using current funding rate as a feature for predicting current-bar return

**Prevention:**
```python
# WRONG: uses full-sample mean/std
df['feature_z'] = (df['indicator'] - df['indicator'].mean()) / df['indicator'].std()

# RIGHT: uses rolling window
df['feature_z'] = (df['indicator'] - df['indicator'].rolling(50).mean()) / \
                   df['indicator'].rolling(50).std()

# WRONG: uses close[0] to predict close[0]
df['feature'] = df['close'] > df['open']
df['label'] = df['close'].shift(-1) > df['close']  # next bar direction

# RIGHT: uses past data only
df['feature'] = df['close'].shift(1) > df['open'].shift(1)
df['label'] = df['close'].shift(-1) > df['close']
```

### Survivorship bias

Backtesting on assets that exist today excludes assets that delisted (often because they crashed 90%+).

**Prevention:**
- Use historical universe snapshots — at each point in time, only include assets that were actively traded then
- For crypto: include delisted perps in the backtest universe (they failed for a reason)

### The label horizon bias

Labels are typically "return over next N bars." If N is too short, the model learns noise. If N is too long, the model's predictions are not actionable.

**Recommendation:** Use triple-barrier labeling (see `references/07-training-and-online-learning.md` §3) with barriers set at ±1R and a time horizon based on your target trade duration.

---

## Final notes

Feature engineering is 80% of the work in ML trading. The model choice is 20%. A well-engineered feature set with a simple Logistic Regression will outperform a poorly-engineered feature set with a deep neural network.

The next file (`references/02-regime-detection.md`) covers how to detect the market regime — the critical first step in the decision pipeline, because models trained on the wrong regime fail.
