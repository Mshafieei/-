# 02 — Setup Catalog: The 6 Scalping Setups

This file catalogs the 6 specific setups that perp-scalper-pro detects and trades. Each setup has: definition, entry trigger, invalidation level, ATR-based stop multiplier, target structure, and rationale.

## Table of Contents

1. Imbalance + FVG Fill
2. Liquidity Sweep + CHoCH
3. VWAP Reclaim
4. Volume Spike Breakout
5. Trend Pullback Continuation
6. Range Extreme Fade

---

## 1. Imbalance + FVG Fill

### Definition

A Fair Value Gap (FVG) is a 3-candle pattern where candle 1's high is below candle 3's low (bullish FVG) or candle 1's low is above candle 3's high (bearish FVG). The gap represents market inefficiency — price tends to return to fill it.

An "imbalance" is a stronger version: the FVG is large (> 0.3 ATR) and was created by an impulsive move with above-average volume.

### Entry trigger

**Long entry (bullish FVG fill):**
1. A bullish FVG exists at price level L (gap between candle 1 high and candle 3 low)
2. The FVG size > 0.3 ATR
3. Price returns to fill the gap, touching the upper boundary of the FVG
4. A bullish reaction candle forms (close above the FVG's lower boundary)

**Short entry (bearish FVG fill):** Symmetric.

### Invalidation

- Long: 1m close below the FVG's lower boundary (gap filled and rejected through)
- Short: 1m close above the FVG's upper boundary

### Stop multiplier

**1.0 ATR** — placed just beyond the FVG boundary (or at the recent swing low/high if that is closer).

### Target structure

- TP1 = 0.5R (50% of position)
- TP2 = 1.0R (25% of position)
- TP3 = 2.0R trailing with 1.5 ATR (25% of position)

### Rationale

FVGs represent inefficiency. The market "remembers" them and tends to revisit. When price returns, the reaction (continuation or rejection) is often sharp, providing a quick scalp. The setup is high-probability because the gap itself is a structural reference.

### Pine Script v5 (simplified)

```pinescript
//@version=5
indicator("FVG Fill Setup", overlay=true)

atr = ta.atr(14)

// Detect bullish FVG (candle 1 high < candle 3 low)
bullish_fvg = high[2] < low[0]
fvg_size = low[0] - high[2]
fvg_valid = bullish_fvg and fvg_size > 0.3 * atr

// Track unfilled FVGs
var float fvg_top = na
var float fvg_bottom = na
var bool fvg_active = false

if fvg_valid
    fvg_top := low[0]
    fvg_bottom := high[2]
    fvg_active := true

// Check if price returns to fill
fill_touched = fvg_active and low <= fvg_top and close > fvg_bottom

// Entry signal: fill touched + bullish close
long_signal = fill_touched and close > open and close > fvg_bottom

// Stop and targets
stop_distance = atr  // 1.0 ATR
entry_price = close
stop_loss = fvg_bottom - 0.1 * atr
tp1 = entry_price + 0.5 * (entry_price - stop_loss)
tp2 = entry_price + 1.0 * (entry_price - stop_loss)
tp3 = entry_price + 2.0 * (entry_price - stop_loss)

plotshape(long_signal, "Long FVG Fill", shape.triangleup, location.belowbar, color.green)
```

---

## 2. Liquidity Sweep + CHoCH

### Definition

A liquidity sweep is when price briefly penetrates an obvious level (recent session high/low, equal highs/lows) and then reverses. The sweep "takes the stops" resting at that level.

A CHoCH (Change of Character) is the first structural break in the opposite direction of the prior trend. Combined: a sweep + CHoCH is a high-probability reversal signal.

### Entry trigger

**Long entry (sweep of lows + bullish CHoCH):**
1. Price sweeps below the recent session low (1m low < prior session low)
2. Price reverses sharply (close back above the swept level within 1-3 bars)
3. A bullish CHoCH forms: price breaks above the most recent 1m lower high
4. Entry on the CHoCH break (or on retest of the swept level)

**Short entry (sweep of highs + bearish CHoCH):** Symmetric.

### Invalidation

- Long: 1m close below the sweep low (the sweep was real, not a fakeout)
- Short: 1m close above the sweep high

### Stop multiplier

**1.5 ATR** — placed beyond the sweep low/high. The sweep often has a wick; the stop goes below the wick low (for longs) plus a 0.2 ATR buffer.

### Target structure

- TP1 = 0.5R (33% of position) — quick profit at the nearest structural level
- TP2 = 1.0R (33% of position)
- TP3 = 2.0R trailing with 1.5 ATR (34% of position)

### Rationale

Sweeps are how smart money harvests liquidity. When the sweep fails to continue (price reverses), the trapped breakout traders become fuel for the reversal. The CHoCH confirms the reversal has begun. This is one of the highest-probability scalping setups.

### Code

See `references/03-entry-signals.md` §2 for full implementation.

---

## 3. VWAP Reclaim

### Definition

VWAP (Volume-Weighted Average Price) is the intraday volume-weighted average. Institutional traders use it as a benchmark. When price is above VWAP, buyers are in control; below VWAP, sellers are in control.

A "VWAP reclaim" is when price crosses back above VWAP after being below it, with above-average volume confirming the reclaim.

### Entry trigger

**Long entry (VWAP reclaim):**
1. Price was below session VWAP for at least 5 bars
2. Price crosses above VWAP
3. The breakout bar has volume > 1.5x the 20-bar average volume
4. The breakout bar closes above VWAP (not just a wick)

**Short entry (VWAP loss):** Symmetric — price was above VWAP, crosses below with volume.

### Invalidation

- Long: 1m close below VWAP (the reclaim failed)
- Short: 1m close above VWAP

### Stop multiplier

**1.0 ATR** — placed at the VWAP level (since VWAP is the thesis, breaking it invalidates the trade) or at the recent swing low/high if closer.

### Target structure

- TP1 = 0.5R (33% of position)
- TP2 = 1.0R (33% of position)
- TP3 = 2.0R trailing with 1.5 ATR (34% of position)

### Rationale

VWAP is a self-fulfilling level — many algorithms trade around it. A reclaim with volume is a signal that buyers have taken control. The setup is quick (5-15 minutes typically) and has a clear invalidation (VWAP itself).

### Code

See `references/03-entry-signals.md` §3.

---

## 4. Volume Spike Breakout

### Definition

A breakout from a consolidation range that is confirmed by a volume spike (> 3x the 20-bar average volume). The volume confirms the breakout is real, not a fakeout.

### Entry trigger

**Long entry (bullish breakout):**
1. Price has been in a tight range for at least 10 bars (range < 1.5 ATR)
2. A bar breaks above the range high
3. The breakout bar's volume > 3x the 20-bar average
4. The breakout bar closes above the range high (not just a wick)

**Short entry (bearish breakout):** Symmetric.

### Invalidation

- Long: 1m close back inside the range (below the range high)
- Short: 1m close back inside the range (above the range low)

### Stop multiplier

**1.0 ATR** — placed at the breakout bar's low (for longs) or high (for shorts). The breakout bar's range is the "line in the sand."

### Target structure

- TP1 = 0.5R (33% of position) — quick profit
- TP2 = 1.0R (33% of position)
- TP3 = 2.0R trailing with 1.5 ATR (34% of position)

### Rationale

Consolidation ranges build up energy. Breakouts with volume are the release of that energy. The setup is high-probability because the volume confirms real participation (not just a stop hunt).

### Code

See `references/03-entry-signals.md` §4.

---

## 5. Trend Pullback Continuation

### Definition

In a strong trend (ADX > 25), price pulls back to the 20 EMA. The pullback is shallow (does not break the trend structure). Entry on the first bar that resumes the trend direction.

### Entry trigger

**Long entry (pullback in uptrend):**
1. 5m chart shows ADX > 25 (strong trend)
2. 20 EMA is above 50 EMA (uptrend confirmed)
3. Price pulls back to touch or slightly penetrate the 20 EMA
4. A bullish bar forms at the EMA (close above the EMA, or close above the prior bar's high)
5. Entry on the close of the bullish bar

**Short entry (pullback in downtrend):** Symmetric.

### Invalidation

- Long: 1m close below the 20 EMA by more than 0.5 ATR (pullback too deep, trend weakened)
- Short: 1m close above the 20 EMA by more than 0.5 ATR

### Stop multiplier

**1.5 ATR** — placed below the pullback low (for longs) or above the pullback high (for shorts).

### Target structure

- TP1 = 0.5R (33% of position)
- TP2 = 1.0R (33% of position)
- TP3 = 2.0R trailing with 1.5 ATR (34% of position)

### Rationale

In strong trends, pullbacks to the 20 EMA are buying opportunities. The trend provides the edge; the EMA provides the entry timing. This setup has lower win rate than sweeps but higher R:R because trends persist.

### Code

See `references/03-entry-signals.md` §5.

---

## 6. Range Extreme Fade

### Definition

In a range-bound market (ADX < 20), price reaches the upper or lower boundary of the range. Entry on the first reversal signal at the extreme.

### Entry trigger

**Long entry (fade of range low):**
1. 5m chart shows ADX < 20 (range-bound)
2. Price reaches the lower boundary of the recent range
3. A bullish reversal candle forms (hammer, bullish engulfing, or close above prior bar's high)
4. Volume on the reversal bar is > 1.2x average (some confirmation)

**Short entry (fade of range high):** Symmetric.

### Invalidation

- Long: 1m close below the range low by more than 0.3 ATR (range broken, not a fade)
- Short: 1m close above the range high by more than 0.3 ATR

### Stop multiplier

**2.0 ATR** — wider because range fades have higher adverse excursion (price often wicks beyond the range before reversing).

### Target structure

- TP1 = 0.5R (33% of position) — at the midpoint of the range
- TP2 = 1.0R (33% of position) — at the opposite range boundary
- TP3 = 1.5R trailing with 2.0 ATR (34% of position) — in case of range break

### Rationale

In range-bound markets, fades at extremes are high-probability. The wider stop accounts for the wicks that often precede reversals. This setup has the highest win rate of the 6 but the lowest R:R.

### Code

See `references/03-entry-signals.md` §6.

---

## Setup Priority When Multiple Fire

Sometimes multiple setups fire simultaneously. Priority order:

1. **Liquidity sweep + CHoCH** (highest probability)
2. **Imbalance + FVG fill** (high probability, quick)
3. **Volume spike breakout** (high R:R)
4. **VWAP reclaim** (institutional confirmation)
5. **Trend pullback continuation** (trend-aligned)
6. **Range extreme fade** (highest win rate but lowest R:R)

When two setups fire at the same price, take the higher-priority one. The others serve as confluence.

---

## Final notes

These 6 setups are the complete catalog for perp-scalper-pro. No improvisation — if a setup does not match one of these 6, it is not a trade. The next file (`references/03-entry-signals.md`) provides the full Pine Script v5 and Python implementations for each setup.
