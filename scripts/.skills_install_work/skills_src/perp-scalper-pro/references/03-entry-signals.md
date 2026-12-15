# 03 — Entry Signal Code: Pine Script v5 + Python Implementations

This file provides full code for all 6 setups from `references/02-setup-catalog.md`. Each setup has:
- Pine Script v5 implementation (for TradingView alerts)
- Python implementation (for backtesting and automation)
- JSON output schema for the signal

## Table of Contents

1. Setup 1: Imbalance + FVG Fill
2. Setup 2: Liquidity Sweep + CHoCH
3. Setup 3: VWAP Reclaim
4. Setup 4: Volume Spike Breakout
5. Setup 5: Trend Pullback Continuation
6. Setup 6: Range Extreme Fade
7. The Signal Generator (Python)
8. JSON Output Schema

---

## 1. Setup 1: Imbalance + FVG Fill

### Pine Script v5

```pinescript
//@version=5
indicator("Setup 1: Imbalance + FVG Fill", overlay=true, max_boxes_count=10)

atr_period = input.int(14, "ATR Period")
min_fvg_atr = input.float(0.3, "Min FVG Size (ATR)", step=0.1)

atr = ta.atr(atr_period)

// Detect bullish FVG (candle 1 high < candle 3 low)
bull_fvg = high[2] < low[0]
bull_fvg_size = low[0] - high[2]
bull_fvg_valid = bull_fvg and bull_fvg_size > min_fvg_atr * atr

// Detect bearish FVG
bear_fvg = low[2] > high[0]
bear_fvg_size = low[2] - high[0]
bear_fvg_valid = bear_fvg and bear_fvg_size > min_fvg_atr * atr

// Track active FVGs
var float bull_fvg_top = na
var float bull_fvg_bottom = na
var bool bull_fvg_active = false

var float bear_fvg_top = na
var float bear_fvg_bottom = na
var bool bear_fvg_active = false

if bull_fvg_valid
    bull_fvg_top := low[0]
    bull_fvg_bottom := high[2]
    bull_fvg_active := true

if bear_fvg_valid
    bear_fvg_top := low[2]
    bear_fvg_bottom := high[0]
    bear_fvg_active := true

// Check fill (price returns to FVG)
bull_fill = bull_fvg_active and low <= bull_fvg_top and close > bull_fvg_bottom and close > open
bear_fill = bear_fvg_active and high >= bear_fvg_bottom and close < bear_fvg_top and close < open

// Entry signals
long_signal = bull_fill
short_signal = bear_fill

// Deactivate filled FVGs
if bull_fill
    bull_fvg_active := false
if bear_fill
    bear_fvg_active := false

// Stop and targets (computed at signal time)
stop_dist = atr  // 1.0 ATR
entry_price = close
long_stop = bull_fvg_bottom - 0.1 * atr
short_stop = bear_fvg_top + 0.1 * atr

long_tp1 = entry_price + 0.5 * (entry_price - long_stop)
long_tp2 = entry_price + 1.0 * (entry_price - long_stop)
long_tp3 = entry_price + 2.0 * (entry_price - long_stop)

// Plots
plotshape(long_signal, "Long FVG Fill", shape.triangleup, location.belowbar, color.green, size=size.small)
plotshape(short_signal, "Short FVG Fill", shape.triangledown, location.abovebar, color.red, size=size.small)

// Alert
alertcondition(long_signal, "FVG Fill Long", '{"side":"LONG","setup":"fvg_fill","entry":{{close}},"stop":{{long_stop}},"tp1":{{long_tp1}}}')
alertcondition(short_signal, "FVG Fill Short", '{"side":"SHORT","setup":"fvg_fill"}')
```

### Python

```python
import numpy as np
import pandas as pd

def detect_fvg_fill_setup(df: pd.DataFrame, atr_period: int = 14, min_fvg_atr: float = 0.3) -> pd.DataFrame:
    """Detect Imbalance + FVG Fill setup.
    
    Returns DataFrame with columns: fvg_fill_long, fvg_fill_short, entry, stop, tp1, tp2, tp3
    """
    df = df.copy()
    df['atr'] = (df['high'] - df['low']).rolling(atr_period).mean()
    
    # Bullish FVG: candle 1 high < candle 3 low
    df['bull_fvg'] = df['high'].shift(2) < df['low']
    df['bull_fvg_size'] = df['low'] - df['high'].shift(2)
    df['bull_fvg_valid'] = df['bull_fvg'] & (df['bull_fvg_size'] > min_fvg_atr * df['atr'])
    
    # Track active FVGs
    df['bull_fvg_active'] = False
    df['bull_fvg_top'] = np.nan
    df['bull_fvg_bottom'] = np.nan
    
    active = False
    top = bottom = 0
    for i in range(len(df)):
        if df['bull_fvg_valid'].iloc[i]:
            top = df['low'].iloc[i]
            bottom = df['high'].shift(2).iloc[i]
            active = True
        
        df.iloc[i, df.columns.get_loc('bull_fvg_active')] = active
        df.iloc[i, df.columns.get_loc('bull_fvg_top')] = top
        df.iloc[i, df.columns.get_loc('bull_fvg_bottom')] = bottom
        
        # Check fill
        if active and df['low'].iloc[i] <= top and df['close'].iloc[i] > bottom and df['close'].iloc[i] > df['open'].iloc[i]:
            df.iloc[i, df.columns.get_loc('fvg_fill_long')] = True
            active = False
    
    df['fvg_fill_long'] = False
    # Re-run with correct column
    active = False
    top = bottom = 0
    for i in range(len(df)):
        if df['bull_fvg_valid'].iloc[i]:
            top = df['low'].iloc[i]
            bottom = df['high'].shift(2).iloc[i]
            active = True
        
        df.iloc[i, df.columns.get_loc('bull_fvg_active')] = active
        df.iloc[i, df.columns.get_loc('bull_fvg_top')] = top
        df.iloc[i, df.columns.get_loc('bull_fvg_bottom')] = bottom
        
        if active and df['low'].iloc[i] <= top and df['close'].iloc[i] > bottom and df['close'].iloc[i] > df['open'].iloc[i]:
            df.iloc[i, df.columns.get_loc('fvg_fill_long')] = True
            active = False
    
    # Compute TP/SL for long signals
    df.loc[df['fvg_fill_long'], 'entry'] = df.loc[df['fvg_fill_long'], 'close']
    df.loc[df['fvg_fill_long'], 'stop'] = df.loc[df['fvg_fill_long'], 'bull_fvg_bottom'] - 0.1 * df.loc[df['fvg_fill_long'], 'atr']
    stop_dist = df['entry'] - df['stop']
    df.loc[df['fvg_fill_long'], 'tp1'] = df['entry'] + 0.5 * stop_dist
    df.loc[df['fvg_fill_long'], 'tp2'] = df['entry'] + 1.0 * stop_dist
    df.loc[df['fvg_fill_long'], 'tp3'] = df['entry'] + 2.0 * stop_dist
    
    # Bearish (symmetric — omitted for brevity, same logic mirrored)
    
    return df
```

---

## 2. Setup 2: Liquidity Sweep + CHoCH

### Pine Script v5

```pinescript
//@version=5
indicator("Setup 2: Liquidity Sweep + CHoCH", overlay=true)

atr_period = input.int(14, "ATR Period")
swing_lookback = input.int(20, "Swing Lookback")
penetration_mult = input.float(0.2, "Min Penetration (ATR)")

atr = ta.atr(atr_period)

// Swing levels
swing_high = ta.highest(high, swing_lookback)
swing_low = ta.lowest(low, swing_lookback)

// Sweep detection
bullish_sweep = low < swing_low[1] - penetration_mult * atr and close > swing_low[1]
bearish_sweep = high > swing_high[1] + penetration_mult * atr and close < swing_high[1]

// CHoCH detection (simplified: break of recent lower high for bullish)
recent_lower_high = ta.highest(high, 5)[1]
bullish_choch = close > recent_lower_high and bullish_sweep[1] or bullish_sweep[2]

recent_higher_low = ta.lowest(low, 5)[1]
bearish_choch = close < recent_higher_low and bearish_sweep[1] or bearish_sweep[2]

// Entry signal
long_signal = bullish_choch and (bullish_sweep[1] or bullish_sweep[2] or bullish_sweep[3])
short_signal = bearish_choch and (bearish_sweep[1] or bearish_sweep[2] or bearish_sweep[3])

// Stop and targets
long_stop = ta.valuewhen(bullish_sweep, low, 0) - 0.1 * atr
short_stop = ta.valuewhen(bearish_sweep, high, 0) + 0.1 * atr

long_stop_dist = close - long_stop
short_stop_dist = short_stop - close

plotshape(long_signal, "Long Sweep+CHoCH", shape.triangleup, location.belowbar, color.green, size=size.small)
plotshape(short_signal, "Short Sweep+CHoCH", shape.triangledown, location.abovebar, color.red, size=size.small)

alertcondition(long_signal, "Sweep+CHoCH Long", '{"side":"LONG","setup":"sweep_choch","entry":{{close}},"stop":{{long_stop}}}')
alertcondition(short_signal, "Sweep+CHoCH Short", '{"side":"SHORT","setup":"sweep_choch"}')
```

### Python

```python
def detect_sweep_choch_setup(df: pd.DataFrame, atr_period: int = 14, 
                              swing_lookback: int = 20,
                              penetration_mult: float = 0.2) -> pd.DataFrame:
    """Detect Liquidity Sweep + CHoCH setup."""
    df = df.copy()
    df['atr'] = (df['high'] - df['low']).rolling(atr_period).mean()
    
    # Swing levels
    df['swing_high'] = df['high'].rolling(swing_lookback).max()
    df['swing_low'] = df['low'].rolling(swing_lookback).min()
    
    # Sweep detection
    df['bullish_sweep'] = (df['low'] < df['swing_low'].shift(1) - penetration_mult * df['atr']) & \
                          (df['close'] > df['swing_low'].shift(1))
    df['bearish_sweep'] = (df['high'] > df['swing_high'].shift(1) + penetration_mult * df['atr']) & \
                          (df['close'] < df['swing_high'].shift(1))
    
    # CHoCH: break of recent 5-bar high/low
    df['recent_lower_high'] = df['high'].rolling(5).max().shift(1)
    df['recent_higher_low'] = df['low'].rolling(5).min().shift(1)
    
    df['bullish_choch'] = df['close'] > df['recent_lower_high']
    df['bearish_choch'] = df['close'] < df['recent_higher_low']
    
    # Sweep within last 3 bars
    df['recent_bullish_sweep'] = df['bullish_sweep'].rolling(3).max() > 0
    df['recent_bearish_sweep'] = df['bearish_sweep'].rolling(3).max() > 0
    
    # Entry signals
    df['sweep_choch_long'] = df['bullish_choch'] & df['recent_bullish_sweep']
    df['sweep_choch_short'] = df['bearish_choch'] & df['recent_bearish_sweep']
    
    # Compute TP/SL
    df.loc[df['sweep_choch_long'], 'entry'] = df.loc[df['sweep_choch_long'], 'close']
    # Find the most recent sweep low
    sweep_lows = df[df['bullish_sweep']]['low']
    for idx in df[df['sweep_choch_long']].index:
        prior_sweeps = sweep_lows.loc[:idx]
        if len(prior_sweeps) > 0:
            sweep_low = prior_sweeps.iloc[-1]
            df.loc[idx, 'stop'] = sweep_low - 0.1 * df.loc[idx, 'atr']
    
    stop_dist = df['entry'] - df['stop']
    df.loc[df['sweep_choch_long'], 'tp1'] = df['entry'] + 0.5 * stop_dist
    df.loc[df['sweep_choch_long'], 'tp2'] = df['entry'] + 1.0 * stop_dist
    df.loc[df['sweep_choch_long'], 'tp3'] = df['entry'] + 2.0 * stop_dist
    
    return df
```

---

## 3. Setup 3: VWAP Reclaim

### Pine Script v5

```pinescript
//@version=5
indicator("Setup 3: VWAP Reclaim", overlay=true)

vwap_source = input.source(hlc3, "VWAP Source")
vol_mult = input.float(1.5, "Volume Multiplier")

// Session VWAP (resets daily)
vwap = ta.vwap(hlc3)

// Volume average
vol_avg = ta.sma(volume, 20)

// Track time below VWAP
var int bars_below_vwap = 0
if close < vwap
    bars_below_vwap := bars_below_vwap + 1
else
    bars_below_vwap := 0

var int bars_above_vwap = 0
if close > vwap
    bars_above_vwap := bars_above_vwap + 1
else
    bars_above_vwap := 0

// Reclaim signal
long_reclaim = bars_below_vwap >= 5 and close > vwap and volume > vol_mult * vol_avg
short_reclaim = bars_above_vwap >= 5 and close < vwap and volume > vol_mult * vol_avg

// Stop and targets
atr = ta.atr(14)
long_stop = close - atr
short_stop = close + atr

plot(vwap, "VWAP", color.blue, linewidth=2)
plotshape(long_reclaim, "Long VWAP Reclaim", shape.triangleup, location.belowbar, color.green)
plotshape(short_reclaim, "Short VWAP Reclaim", shape.triangledown, location.abovebar, color.red)

alertcondition(long_reclaim, "VWAP Reclaim Long", '{"side":"LONG","setup":"vwap_reclaim","entry":{{close}},"stop":{{long_stop}}}')
```

### Python

```python
def detect_vwap_reclaim_setup(df: pd.DataFrame, vol_mult: float = 1.5) -> pd.DataFrame:
    """Detect VWAP Reclaim setup."""
    df = df.copy()
    df['atr'] = (df['high'] - df['low']).rolling(14).mean()
    
    # VWAP (cumulative since start of data — in production, reset daily)
    typical_price = (df['high'] + df['low'] + df['close']) / 3
    df['vwap'] = (typical_price * df['volume']).cumsum() / df['volume'].cumsum()
    
    # Bars below/above VWAP
    df['below_vwap'] = df['close'] < df['vwap']
    df['above_vwap'] = df['close'] > df['vwap']
    
    # Count consecutive bars
    df['bars_below'] = df['below_vwap'].astype(int).groupby(
        (~df['below_vwap']).cumsum()
    ).cumsum()
    df['bars_above'] = df['above_vwap'].astype(int).groupby(
        (~df['above_vwap']).cumsum()
    ).cumsum()
    
    # Volume average
    df['vol_avg'] = df['volume'].rolling(20).mean()
    
    # Reclaim signal
    df['vwap_reclaim_long'] = (df['bars_below'].shift(1) >= 5) & \
                               (df['close'] > df['vwap']) & \
                               (df['volume'] > vol_mult * df['vol_avg'])
    
    df['vwap_reclaim_short'] = (df['bars_above'].shift(1) >= 5) & \
                                (df['close'] < df['vwap']) & \
                                (df['volume'] > vol_mult * df['vol_avg'])
    
    # TP/SL
    df.loc[df['vwap_reclaim_long'], 'entry'] = df.loc[df['vwap_reclaim_long'], 'close']
    df.loc[df['vwap_reclaim_long'], 'stop'] = df.loc[df['vwap_reclaim_long'], 'vwap']  # stop at VWAP
    stop_dist = df['entry'] - df['stop']
    df.loc[df['vwap_reclaim_long'], 'tp1'] = df['entry'] + 0.5 * stop_dist
    df.loc[df['vwap_reclaim_long'], 'tp2'] = df['entry'] + 1.0 * stop_dist
    df.loc[df['vwap_reclaim_long'], 'tp3'] = df['entry'] + 2.0 * stop_dist
    
    return df
```

---

## 4-6. Setups 4, 5, 6

The implementations for Volume Spike Breakout, Trend Pullback Continuation, and Range Extreme Fade follow the same pattern. Full code is in `scripts/scalping_signal_generator.py`.

### Setup 4: Volume Spike Breakout — Key Logic

```python
# Consolidation detection
range_size = df['high'].rolling(10).max() - df['low'].rolling(10).min()
is_consolidation = range_size < 1.5 * df['atr']

# Breakout with volume
breakout_up = (df['close'] > df['high'].rolling(10).max().shift(1)) & \
               (df['volume'] > 3 * df['vol_avg']) & \
               is_consolidation.shift(1)
```

### Setup 5: Trend Pullback — Key Logic

```python
# ADX > 25 (strong trend) — simplified using EMA alignment
ema20 = df['close'].ewm(span=20).mean()
ema50 = df['close'].ewm(span=50).mean()
strong_uptrend = ema20 > ema50

# Pullback to 20 EMA
pullback = (df['low'] <= ema20) & (df['low'] > ema20 - 0.3 * df['atr'])
bullish_bar = df['close'] > df['open']

long_signal = strong_uptrend & pullback.shift(1) & bullish_bar
```

### Setup 6: Range Extreme Fade — Key Logic

```python
# ADX < 20 (range-bound) — simplified using EMA flatness
ema_flat = abs(ema20 - ema20.shift(10)) < 0.2 * df['atr']
range_low = df['low'].rolling(20).min()
range_high = df['high'].rolling(20).max()

at_range_low = df['low'] <= range_low.shift(1) + 0.1 * df['atr']
bullish_reversal = df['close'] > df['open']  # simplified

long_signal = ema_flat & at_range_low & bullish_reversal
```

---

## 7. The Signal Generator (Python)

The main signal generator combines all 6 setups and applies the filters:

```python
class ScalpingSignalGenerator:
    """Main signal generator for perp-scalper-pro."""
    
    def __init__(self, config: dict):
        self.config = config
        self.atr_period = config.get('atr_period', 14)
        self.risk_pct = config.get('risk_pct', 2.0)
    
    def generate_signal(self, df: pd.DataFrame, symbol: str, exchange: str,
                         timeframe: str, account_equity: float,
                         market_state: dict) -> dict:
        """Generate a scalping signal.
        
        Args:
            df: OHLCV DataFrame
            symbol: e.g., 'BTCUSDT'
            exchange: 'binance', 'bybit', etc.
            timeframe: '1m' or '5m'
            account_equity: current account equity in USD
            market_state: dict with spread, funding, news_calendar, daily_pnl
        
        Returns:
            Signal JSON dict or WAIT signal
        """
        # Stage 1: Setup detection
        setup_result = self._detect_setups(df)
        
        if setup_result is None:
            return self._wait_signal(symbol, "no_setup_detected")
        
        # Stage 2: Filter check
        filter_result = self._check_filters(market_state, df)
        
        if not filter_result['all_passed']:
            return self._wait_signal(symbol, f"filter_failed: {filter_result['failed_filter']}")
        
        # Stage 3: TP/SL calculation
        tp_sl = self._compute_tp_sl(setup_result, df)
        
        # Stage 4: Position sizing
        sizing = self._compute_position_size(account_equity, tp_sl)
        
        # Assemble signal
        signal = {
            'timestamp': pd.Timestamp.utcnow().isoformat() + 'Z',
            'symbol': symbol,
            'exchange': exchange,
            'timeframe': timeframe,
            'side': setup_result['side'],
            'setup_type': setup_result['setup_type'],
            'entry_price': setup_result['entry'],
            'stop_loss': tp_sl['stop'],
            'take_profits': tp_sl['take_profits'],
            'position_sizing': sizing,
            'filters_passed': filter_result,
            'confidence': setup_result.get('confidence', 0.6),
            'rationale': setup_result.get('rationale', ''),
            'invalidation': setup_result.get('invalidation', ''),
        }
        
        return signal
    
    def _detect_setups(self, df: pd.DataFrame) -> dict:
        """Run all 6 setup detectors and return the highest-priority match."""
        # Implementation calls each detect_* function
        # Returns the highest-priority setup, or None
        ...
    
    def _check_filters(self, market_state: dict, df: pd.DataFrame) -> dict:
        """Run all 5 filters."""
        # Implementation in references/05
        ...
    
    def _compute_tp_sl(self, setup: dict, df: pd.DataFrame) -> dict:
        """Compute stop and 3 TPs."""
        # Implementation in references/04
        ...
    
    def _compute_position_size(self, equity: float, tp_sl: dict) -> dict:
        """Compute position size from risk %."""
        risk_dollars = equity * self.risk_pct / 100
        stop_distance = abs(tp_sl['entry'] - tp_sl['stop'])
        position_size = risk_dollars / stop_distance
        notional = position_size * tp_sl['entry']
        leverage = notional / equity
        
        return {
            'account_equity': equity,
            'risk_pct': self.risk_pct,
            'risk_dollars': risk_dollars,
            'stop_distance': stop_distance,
            'position_size_coin': position_size,
            'position_notional': notional,
            'leverage': leverage,
            'margin_required': notional / leverage,
        }
    
    def _wait_signal(self, symbol: str, reason: str) -> dict:
        """Return a WAIT signal."""
        return {
            'timestamp': pd.Timestamp.utcnow().isoformat() + 'Z',
            'symbol': symbol,
            'side': 'WAIT',
            'reason': reason,
        }
```

Full implementation in `scripts/scalping_signal_generator.py`.

---

## 8. JSON Output Schema

```json
{
  "timestamp": "ISO 8601 UTC",
  "symbol": "BTCUSDT",
  "exchange": "binance|bybit|okx|hyperliquid",
  "timeframe": "1m|5m",
  "side": "LONG|SHORT|WAIT",
  "setup_type": "fvg_fill|sweep_choch|vwap_reclaim|volume_breakout|trend_pullback|range_fade",
  "entry_price": "float",
  "stop_loss": "float",
  "take_profits": {
    "tp1": { "price": "float", "r_multiple": 0.5, "size_pct": 33 },
    "tp2": { "price": "float", "r_multiple": 1.0, "size_pct": 33 },
    "tp3": { "price": "float", "r_multiple": 2.0, "size_pct": 34, "trailing": true }
  },
  "position_sizing": {
    "account_equity": "float",
    "risk_pct": "float (2-3)",
    "risk_dollars": "float",
    "stop_distance": "float",
    "position_size_coin": "float",
    "position_notional": "float",
    "leverage": "float",
    "margin_required": "float"
  },
  "filters_passed": {
    "volatility": { "atr_percentile": "float", "passed": "bool" },
    "spread": { "spread_pct": "float", "passed": "bool" },
    "news": { "next_event_minutes": "int", "passed": "bool" },
    "time": { "utc_hour": "int", "passed": "bool" },
    "daily_dd": { "daily_pnl_pct": "float", "passed": "bool" }
  },
  "confidence": "float (0-1)",
  "rationale": "string",
  "invalidation": "string"
}
```

This schema is the contract between the signal generator and any execution bot that consumes it.

---

## Final notes

The code in this file is the implementation layer. The next file (`references/04-tp-sl-management.md`) covers the TP/SL calculation in detail — the mathematical core of the skill.
