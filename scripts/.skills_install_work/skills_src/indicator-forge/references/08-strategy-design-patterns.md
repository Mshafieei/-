# 08 — Strategy Design Patterns: Turning Indicators into Trades

This file is the synthesis of the skill. It shows how to combine indicators from all six families into complete, tradeable strategies — with entry rules, exit rules, position sizing, risk management, and backtest code.

## Table of Contents

1. The Strategy Anatomy
2. Strategy Pattern 1: SMC Confluence Reversal
3. Strategy Pattern 2: Funding-Driven Mean Reversion
4. Strategy Pattern 3: Multi-Timeframe Trend Following
5. Strategy Pattern 4: Volume-Weighted Breakout
6. Strategy Pattern 5: Regime-Adaptive Hybrid
7. Backtest Integration
8. The Walk-Forward Discipline

---

## 1. The Strategy Anatomy

Every strategy produced by this skill has seven components:

```
┌─────────────────────────────────────────────────────────┐
│ 1. SETUP DEFINITION     — What conditions must be met   │
│                            for a trade to be considered │
├─────────────────────────────────────────────────────────┤
│ 2. ENTRY RULE           — The exact trigger that        │
│                            opens the position          │
├─────────────────────────────────────────────────────────┤
│ 3. STOP-LOSS RULE       — Where the thesis is          │
│                            invalidated                  │
├─────────────────────────────────────────────────────────┤
│ 4. TAKE-PROFIT RULE     — Where to exit with profit    │
│                            (target, trailing, scale)   │
├─────────────────────────────────────────────────────────┤
│ 5. POSITION SIZING      — How much to risk             │
│                            (per-trade risk %, Kelly,  │
│                            correlation-adjusted)       │
├─────────────────────────────────────────────────────────┤
│ 6. REGIME FILTER        — When to trade, when to       │
│                            stand aside                 │
├─────────────────────────────────────────────────────────┤
│ 7. RISK MANAGEMENT     — Daily loss limits, max       │
│                            drawdown circuit breakers,  │
│                            portfolio heat              │
└─────────────────────────────────────────────────────────┘
```

Skipping any component produces an incomplete strategy that will fail in production.

---

## 2. Strategy Pattern 1: SMC Confluence Reversal

### Setup Definition

A reversal strategy that enters when multiple SMC factors align at a key level, validated by the OBQS, LSI, and SCI indicators from `references/03`.

### Entry Rule

```
Long entry when ALL of:
  1. Price is at or near a bullish OB with OBQS > 0.6
  2. A bullish liquidity sweep occurred within the last 3 bars with LSI > 0.5
  3. SCI > 0.4 (multiple bullish SMC factors aligned)
  4. HTF (4H or daily) trend is up (EMA50 > EMA200 on 4H)
  
Short entry: symmetric (bearish OB, bearish sweep, SCI < -0.4, HTF down)
```

### Stop-Loss Rule

```
Long stop: below the sweep low (the lowest point of the liquidity sweep)
  OR: 1 ATR below the OB low (whichever is lower)
Short stop: above the sweep high OR 1 ATR above the OB high
```

### Take-Profit Rule

```
Take profit in 3 parts:
  1. 1/3 at 1R (lock in some profit)
  2. 1/3 at 2R or the next key level
  3. 1/3 trailing: stop moves to breakeven after 1R, then trails below each new HL (longs) or above each LH (shorts)
```

### Position Sizing

```
Risk per trade: 1% of account (base)
Use ARA from references/06 if you have trade history
Use CAPS if you have multiple open positions
```

### Regime Filter

```
Skip trades when:
  - RHMM state is range-bound AND this is a reversal strategy (reversals work better in trending regimes)
  - VNTS < 0 (trend strength is below average for volatility — reversal may fail)
```

### Risk Management

```
Daily loss limit: 3R
Max drawdown circuit breaker: 20% (stop trading for 7 days)
Max concurrent positions: 3 (with correlation < 0.7 between them)
```

### Pine Script v5 Implementation

```pinescript
//@version=5
strategy("SMC Confluence Reversal", overlay=true, initial_capital=10000, default_qty_type=strategy.percent_of_equity, default_qty_value=10)

// Reuse indicator computations from references/03
// (Simplified here — see the full implementations in the reference files)

// Inputs
risk_pct = input.float(1.0, "Risk per Trade (%)")
min_obqs = input.float(0.6, "Min OBQS")
min_lsi = input.float(0.5, "Min LSI")
min_sci = input.float(0.4, "Min SCI (absolute)")
htf_period = input.timeframe("240", "HTF Timeframe")

// Compute HTF trend
htf_close = request.security(syminfo.tickerid, htf_period, close)
htf_ema50 = request.security(syminfo.tickerid, htf_period, ta.ema(close, 50))
htf_ema200 = request.security(syminfo.tickerid, htf_period, ta.ema(close, 200))
htf_uptrend = htf_ema50 > htf_ema200
htf_downtrend = htf_ema50 < htf_ema200

// Placeholder: would call OB detection + OBQS from references/03
obqs_bullish = input.float(0.7, "Current OBQS (bullish OB)")  # placeholder
obqs_bearish = input.float(0.5, "Current OBQS (bearish OB)")   # placeholder

// Placeholder: LSI from references/03
lsi_bullish = input.float(0.6, "Current LSI (bullish sweep)")  # placeholder

// Placeholder: SCI from references/03
sci = input.float(0.5, "Current SCI")  # placeholder

// Entry conditions
long_condition = obqs_bullish > min_obqs and lsi_bullish > min_lsi and sci > min_sci and htf_uptrend
short_condition = obqs_bearish > min_obqs and lsi_bullish > min_lsi and sci < -min_sci and htf_downtrend

// ATR for stop placement
atr = ta.atr(14)

// Execute trades
if long_condition and strategy.position_size == 0
    stop_price = low - 0.5 * atr
    risk_amount = strategy.equity * risk_pct / 100
    position_size = risk_amount / (close - stop_price)
    strategy.entry("Long", strategy.long, qty=position_size)
    strategy.exit("Exit Long", "Long", stop=stop_price, limit=close + 2 * (close - stop_price))

if short_condition and strategy.position_size == 0
    stop_price = high + 0.5 * atr
    risk_amount = strategy.equity * risk_pct / 100
    position_size = risk_amount / (stop_price - close)
    strategy.entry("Short", strategy.short, qty=position_size)
    strategy.exit("Exit Short", "Short", stop=stop_price, limit=close - 2 * (stop_price - close))

// Plot entry markers
plotshape(long_condition, "Long Entry", shape.triangleup, location.belowbar, color.green)
plotshape(short_condition, "Short Entry", shape.triangledown, location.abovebar, color.red)
```

### Python Implementation (Backtest Module)

```python
import pandas as pd
import numpy as np

def smc_confluence_reversal_strategy(df: pd.DataFrame, obqs_threshold=0.6, 
                                      lsi_threshold=0.5, sci_threshold=0.4) -> pd.DataFrame:
    """SMC Confluence Reversal strategy for backtesting."""
    df = df.copy()
    
    # Assume df already has columns: obqs_bullish, obqs_bearish, lsi_bullish, lsi_bearish, sci, htf_uptrend, htf_downtrend, atr
    
    # Entry signals
    df['long_signal'] = (
        (df.get('obqs_bullish', 0) > obqs_threshold) &
        (df.get('lsi_bullish', 0) > lsi_threshold) &
        (df.get('sci', 0) > sci_threshold) &
        (df.get('htf_uptrend', False))
    )
    
    df['short_signal'] = (
        (df.get('obqs_bearish', 0) > obqs_threshold) &
        (df.get('lsi_bearish', 0) > lsi_threshold) &
        (df.get('sci', 0) < -sci_threshold) &
        (df.get('htf_downtrend', False))
    )
    
    # Compute stops
    df['long_stop'] = df['low'] - 0.5 * df['atr']
    df['short_stop'] = df['high'] + 0.5 * df['atr']
    
    return df


def backtest_strategy(df: pd.DataFrame, initial_capital=10000, risk_pct=1.0):
    """Simple backtest engine for the strategy."""
    equity = initial_capital
    position = None  # dict with entry, stop, target, size, side
    trades = []
    
    for i, row in df.iterrows():
        # Check for exit on open position
        if position:
            should_exit = False
            exit_price = None
            exit_reason = None
            
            if position['side'] == 'long':
                if row['low'] <= position['stop']:
                    should_exit = True
                    exit_price = position['stop']
                    exit_reason = 'stop'
                elif row['high'] >= position['target']:
                    should_exit = True
                    exit_price = position['target']
                    exit_reason = 'target'
            else:  # short
                if row['high'] >= position['stop']:
                    should_exit = True
                    exit_price = position['stop']
                    exit_reason = 'stop'
                elif row['low'] <= position['target']:
                    should_exit = True
                    exit_price = position['target']
                    exit_reason = 'target'
            
            if should_exit:
                # Compute PnL
                if position['side'] == 'long':
                    pnl = (exit_price - position['entry']) * position['size']
                else:
                    pnl = (position['entry'] - exit_price) * position['size']
                
                # Subtract fees (0.05% taker × 2 sides)
                fees = position['size'] * exit_price * 0.001 + position['size'] * position['entry'] * 0.0005
                pnl -= fees
                equity += pnl
                
                trades.append({
                    'entry_time': position['entry_time'],
                    'exit_time': i,
                    'side': position['side'],
                    'entry_price': position['entry'],
                    'exit_price': exit_price,
                    'size': position['size'],
                    'pnl': pnl,
                    'exit_reason': exit_reason,
                    'r_multiple': pnl / (equity * risk_pct / 100) if equity > 0 else 0,
                })
                position = None
        
        # Check for entry
        if position is None:
            if row.get('long_signal', False):
                stop = row['long_stop']
                risk_amount = equity * risk_pct / 100
                size = risk_amount / (row['close'] - stop) if row['close'] > stop else 0
                if size > 0:
                    position = {
                        'side': 'long',
                        'entry': row['close'],
                        'stop': stop,
                        'target': row['close'] + 2 * (row['close'] - stop),
                        'size': size,
                        'entry_time': i,
                    }
            elif row.get('short_signal', False):
                stop = row['short_stop']
                risk_amount = equity * risk_pct / 100
                size = risk_amount / (stop - row['close']) if stop > row['close'] else 0
                if size > 0:
                    position = {
                        'side': 'short',
                        'entry': row['close'],
                        'stop': stop,
                        'target': row['close'] - 2 * (stop - row['close']),
                        'size': size,
                        'entry_time': i,
                    }
    
    return trades, equity
```

---

## 3. Strategy Pattern 2: Funding-Driven Mean Reversion

### Setup Definition

A contrarian strategy that fades extreme funding rates when the PSI and CRS indicators signal overcrowding.

### Entry Rule

```
Long entry when ALL of:
  1. PSI < -2.0 (extreme short crowding)
  2. CRS > 0.7 (crowding reversal signal — bullish)
  3. Price at a support level (recent swing low or OB)
  4. ATR percentile > 30 (not in compressed volatility — fades work better with some vol)
  
Short entry: symmetric (PSI > 2.0, CRS < -0.7, at resistance, ATR percentile > 30)
```

### Stop-Loss Rule

```
Long stop: 1.5 ATR below entry (wider than usual — mean reversion can have adverse excursion)
Short stop: 1.5 ATR above entry
```

### Take-Profit Rule

```
Take profit at the mean (VWAP or 20-period SMA)
No trailing — mean reversion targets are specific
```

### Position Sizing

```
Risk per trade: 0.75% (lower than trend-following because mean reversion has lower win rate)
Use ARA if available
```

### Regime Filter

```
Skip trades when:
  - RHMM state is strongly trending (0 or 2 with high confidence) — mean reversion fails in trends
  - LCP > 0.5 in either direction — cascade risk is high, mean reversion will get run over
```

### Risk Management

```
Daily loss limit: 2R
Max concurrent positions: 2 (this is a contrarian strategy — too many bets against the trend is risky)
```

---

## 4. Strategy Pattern 3: Multi-Timeframe Trend Following

### Setup Definition

A trend-following strategy that uses ARTF, MTMC, and VNTS to identify and ride strong trends.

### Entry Rule

```
Long entry when ALL of:
  1. ARTF > 0.5 (regime is trending up)
  2. MTMC > 0.6 (multi-timeframe consensus is bullish)
  3. VNTS > 0 (trend strength is above average for volatility)
  4. Price pulls back to the 20 EMA (entry on pullback, not breakout)
  
Short entry: symmetric
```

### Stop-Loss Rule

```
Long stop: below the most recent swing low (structure-based trailing)
  Initial stop: 2 ATR below entry
  After 1R profit: trail to breakeven
  After 2R profit: trail below each new HL
```

### Take-Profit Rule

```
No fixed target — let the trend run
Exit when ARTF drops below 0.3 (regime no longer trending)
  OR when MTMC drops below 0.3 (timeframe consensus breaks down)
```

### Position Sizing

```
Risk per trade: 1.5% (higher than mean reversion because trend following has high payoff ratio)
Scale in: add 50% more size when trade reaches 1R (pyramid on winners)
```

### Regime Filter

```
This strategy IS a regime filter — ARTF and VNTS ensure we only trade in trending regimes.
Additional filter: skip if RHMM says range-bound
```

---

## 5. Strategy Pattern 4: Volume-Weighted Breakout

### Setup Definition

A breakout strategy that uses DDD, VPSC, and SMF to identify high-probability breakouts.

### Entry Rule

```
Long entry when ALL of:
  1. Price breaks above the prior session high (or 20-bar high)
  2. Volume on the breakout bar is > 1.5x average
  3. SMF_smoothed > 0.2 (accumulation footprint — institutional buying)
  4. DDD > 0 (no bearish delta divergence — volume confirms price)
  5. VPSC shape from prior session is "P" (accumulation) or "thin" (directional)
  
Short entry: symmetric (break below prior low, volume confirmation, SMF < -0.2, DDD < 0, VPSC "b" or "thin")
```

### Stop-Loss Rule

```
Long stop: below the breakout bar's low
Short stop: above the breakout bar's high
```

### Take-Profit Rule

```
Take profit at:
  1. 2R (initial target)
  2. Or the next key level (resistance/support)
  3. Trail with 1.5 ATR trailing stop after 1R
```

### Position Sizing

```
Risk per trade: 1.0%
Standard sizing — breakouts have moderate win rate but good payoff
```

---

## 6. Strategy Pattern 5: Regime-Adaptive Hybrid

### Setup Definition

A meta-strategy that switches between trend-following and mean-reversion based on the RHMM regime classification.

### Entry Rule

```
If RHMM state == 0 (trending up):
  Use Strategy Pattern 3 (Multi-Timeframe Trend Following) — longs only
If RHMM state == 2 (trending down):
  Use Strategy Pattern 3 — shorts only
If RHMM state == 1 (range-bound):
  Use Strategy Pattern 2 (Funding-Driven Mean Reversion)
```

### Stop-Loss Rule

```
Inherited from the active sub-strategy
```

### Take-Profit Rule

```
Inherited from the active sub-strategy
```

### Position Sizing

```
Base risk: 1.0%
Adjust by ARA multiplier
```

### Regime Filter

```
The strategy IS the regime filter. RHMM determines which sub-strategy is active.
```

### Risk Management

```
Daily loss limit: 3R
If RHMM confidence < 0.6: reduce position size by 50% (regime is unclear)
```

### Python Implementation (Skeleton)

```python
import pandas as pd
import numpy as np

def regime_adaptive_hybrid(df: pd.DataFrame) -> pd.DataFrame:
    """Regime-adaptive hybrid strategy."""
    df = df.copy()
    
    # Assume df has RHMM state, ARTF, MTMC, VNTS, PSI, CRS, etc.
    
    df['signal'] = 0  # 0 = no trade, 1 = long, -1 = short
    
    for i in range(len(df)):
        state = df['rhmm_state'].iloc[i] if 'rhmm_state' in df.columns else 1
        state_conf = df.get('state_confidence', pd.Series([1.0] * len(df))).iloc[i]
        
        # Reduce size if regime unclear
        size_mult = 1.0 if state_conf > 0.6 else 0.5
        
        if state == 0:  # trending up — trend-following longs
            if (df.get('artf', pd.Series([0]*len(df))).iloc[i] > 0.5 and
                df.get('mtmc', pd.Series([0]*len(df))).iloc[i] > 0.6 and
                df.get('vnts', pd.Series([0]*len(df))).iloc[i] > 0):
                df.iloc[i, df.columns.get_loc('signal')] = 1 * size_mult
        
        elif state == 2:  # trending down — trend-following shorts
            if (df.get('artf', pd.Series([0]*len(df))).iloc[i] < -0.5 and
                df.get('mtmc', pd.Series([0]*len(df))).iloc[i] < -0.6 and
                df.get('vnts', pd.Series([0]*len(df))).iloc[i] > 0):
                df.iloc[i, df.columns.get_loc('signal')] = -1 * size_mult
        
        elif state == 1:  # range-bound — mean reversion
            if (df.get('psi', pd.Series([0]*len(df))).iloc[i] < -2.0 and
                df.get('crs', pd.Series([0]*len(df))).iloc[i] > 0.7):
                df.iloc[i, df.columns.get_loc('signal')] = 1 * size_mult  # contrarian long
            elif (df.get('psi', pd.Series([0]*len(df))).iloc[i] > 2.0 and
                  df.get('crs', pd.Series([0]*len(df))).iloc[i] < -0.7):
                df.iloc[i, df.columns.get_loc('signal')] = -1 * size_mult  # contrarian short
    
    return df
```

---

## 7. Backtest Integration

Every strategy in this file should be backtested using `scripts/strategy_backtester.py`. The backtester:

1. **Loads OHLCV data** from CSV
2. **Runs the strategy function** to generate signals
3. **Simulates trades** with proper fee modeling (taker 0.05%, funding estimated, slippage 1 tick)
4. **Computes performance metrics**: CAGR, Sharpe, Sortino, max DD, win rate, expectancy
5. **Produces an HTML report** with equity curve and trade log

### Required input format

```csv
timestamp,open,high,low,close,volume
1700000000,60000,60500,59800,60200,100.5
...
```

### Calling the backtester

```bash
python scripts/strategy_backtester.py \
    --data ohlcv.csv \
    --strategy smc_confluence_reversal \
    --initial-capital 10000 \
    --risk-pct 1.0 \
    --output report.html
```

---

## 8. The Walk-Forward Discipline

A backtest without walk-forward analysis is curve-fit. Before trading any strategy live:

1. Run `scripts/walk_forward_analyzer.py` on the strategy
2. Verify out-of-sample performance is within 30% of in-sample
3. Check parameter stability — small parameter changes should not drastically change performance
4. Trade at quarter size for 50+ live trades to confirm the backtest matches reality

Only after all four checks pass should the strategy be scaled to full size.

### Walk-forward parameters

```
Training window: 6 months
Test window: 1 month
Step: 1 month
Number of windows: 12+ (for statistical significance)
```

If the strategy fails walk-forward, do not trade it live. Iterate — modify the strategy, re-walk-forward, repeat until robust.

---

## Final notes

This file brings together all the indicators from references 01-07 into complete, tradeable strategies. The five strategy patterns demonstrate different combinations:

- **Pattern 1**: SMC indicators (OBQS, LSI, SCI) for reversal entries
- **Pattern 2**: Funding/OI indicators (PSI, CRS) for contrarian mean reversion
- **Pattern 3**: Trend indicators (ARTF, MTMC, VNTS) for trend following
- **Pattern 4**: Volume indicators (DDD, VPSC, SMF) for breakout confirmation
- **Pattern 5**: ML indicator (RHMM) for regime-adaptive strategy switching

Each pattern is a template — the user customizes the parameters, the assets, the timeframes. The skill provides the structure; the trader provides the judgment.

The skill is now complete. The Innovation Framework (references/01) teaches how to invent novel indicators. The six family files (references/02-07) provide 18 novel indicators with full code. This file (references/08) shows how to combine them into strategies. The scripts (in scripts/) provide the tooling to generate code, backtest, and document.

Invent well. Backtest honestly. Walk-forward always. The market will be here tomorrow.
