# 02 — Technical Analysis: Reading Structure, Not Indicators

This file covers advanced technical analysis for crypto futures. The thesis of this file is that **indicators are derivatives of price; price is the primary signal**. The advanced trader reads price structure first, indicators only as confirmation. If you find yourself trading indicator signals without a structural thesis, you are trading noise.

## Table of Contents

1. Market Structure — The Primary Language
2. ICT / Smart Money Concepts (SMC)
3. Volume Profile
4. Multi-Timeframe Confluence
5. Key Levels Framework
6. Mean Reversion vs Trend Continuation Context
7. The Invalidation Discipline
8. What This File Does NOT Cover

---

## 1. Market Structure — The Primary Language

Market structure is the sequence of higher highs (HH), higher lows (HL), lower highs (LH), and lower lows (LL) that defines whether a market is in an uptrend, downtrend, or range. It is the most fundamental technical signal — every other pattern or indicator is downstream of structure.

### The three structural states

- **Uptrend** — sequence of HH and HL. Longs are in control.
- **Downtrend** — sequence of LH and LL. Shorts are in control.
- **Range** — price oscillates between a defined support and resistance without a clear directional bias. Both sides are fighting.

### Structural events

- **Break of Structure (BOS)** — price breaks above the prior HH (in an uptrend continuation) or below the prior LL (in a downtrend continuation). Confirms trend continuation.
- **Change of Character (CHoCH)** — price breaks the most recent HL (in an uptrend, signaling potential reversal to downtrend) or the most recent LH (in a downtrend, signaling potential reversal to uptrend). First warning that the trend is tiring.
- **Market Structure Shift (MSS)** — a confirmed CHoCH that holds. The trend has reversed. Often the highest-probability entry point.

### How to actually draw structure on a chart

Most traders fail at structure because they draw it inconsistently. The rule:

1. **Pick the timeframe you are trading on.** That is your primary timeframe (PTF).
2. **Identify the most recent obvious swing high and swing low on the PTF.** Obvious = visible on a chart at standard zoom without squinting.
3. **Mark them.** They are your structural references.
4. **Wait for price to do something to one of them.** Break, reject, hold — that is the structural event.
5. **Re-mark.** The new swing high/low becomes the new reference.

This sounds trivial. It is not. The discipline of marking structure consistently — and accepting that structure changes when price breaks a level — is the difference between a structural trader and a vibes trader.

### The trap of "internal structure"

Advanced SMC traders distinguish between *external structure* (major swings visible on a higher timeframe) and *internal structure* (minor swings on the PTF). The danger is that internal structure noise can produce false CHoCH signals during a strong trend. Always confirm a CHoCH against the higher timeframe structure first.

---

## 2. ICT / Smart Money Concepts (SMC)

ICT (Inner Circle Trader) and the broader "Smart Money Concepts" framework describe a model of how large participants (algorithms, institutional flow) leave footprints in price action. The framework is controversial in academic finance but empirically useful for crypto futures, where liquidity-driven moves dominate.

### Core concepts

#### Order Blocks (OB)

An order block is the last opposite-color candle before a strong directional move that creates a BOS. The thesis: institutional orders were placed in that candle, and price tends to return to it to fill remaining orders before continuing.

- **Bullish OB** — the last down-candle before a strong up-move that breaks structure. Price returning to this zone is a long opportunity.
- **Bearish OB** — the last up-candle before a strong down-move that breaks structure. Price returning to this zone is a short opportunity.

**Validity filter:** An OB is only valid if the move it produced was *impulsive* (multiple consecutive same-direction candles, ideally with gaps) and *broke structure*. A weak move does not produce a valid OB.

#### Fair Value Gaps (FVG)

A fair value gap is a three-candle pattern where the wicks of candle 1 and candle 3 do not overlap, leaving a "gap" in price action. The thesis: the market inefficiently priced the move, and price tends to return to fill the gap before continuing.

- **Bullish FVG** — candle 1 high < candle 3 low (gap above). Price returning to fill is a long opportunity.
- **Bearish FVG** — candle 1 low > candle 3 high (gap below). Price returning to fill is a short opportunity.

**Validity filter:** Not every gap is tradable. The most actionable FVGs are those that align with an OB on the same timeframe, or with a higher-timeframe key level.

#### Liquidity and Liquidity Sweeps

"Liquidity" in SMC refers to clusters of stop-loss orders resting at obvious levels — typically just above equal highs (long stops) or just below equal lows (short stops). Large participants are theorized to push price into these zones to fill their own large orders against the stops.

A **liquidity sweep** (also called a "stop hunt" or "judas swing") is when price briefly penetrates an obvious level (taking the stops), then reverses sharply. The sweep is the entry trigger.

```
Classic sweep pattern (long-side sweep):
            |
      ======|         <- equal highs (long stops resting above)
            |
            |          <- sweep: price spikes above, takes stops
            |
       <--- reversal candle (closes back below equal highs)
            |
       Long entry here, stop below sweep low
```

#### Breaker Blocks

A breaker block is a failed order block — a zone that *should* have acted as support/resistance based on the OB pattern, but price broke through it instead. Once broken, the OB becomes a breaker: the role flips (former support becomes resistance, or vice versa).

#### Premium and Discount Zones

In any range, the upper half is "premium" (expensive — better to sell), the lower half is "discount" (cheap — better to buy). This is a simplification but useful for entry placement: in a range-bound market, longs are taken from discount, shorts from premium. Mid-range entries are the lowest-probability.

### The ICT playbook

The full ICT playbook combines these concepts in sequence:
1. Identify the higher-timeframe (HTF) bias.
2. Wait for a liquidity sweep at an HTF level.
3. Wait for a CHoCH on a lower timeframe (LTF) at that level.
4. Enter on a retest of the order block / FVG created by the CHoCH.
5. Target the next liquidity pool in the direction of the bias.

This is a high-probability but low-frequency pattern. It might set up once a week per asset. Traders who try to force it daily burn out.

### SMC criticisms and defenses

The framework is criticized for:
- **Hindsight bias** — patterns are easier to see in retrospect
- **Subjectivity** — what counts as an "order block" or "valid sweep" is judgment-based
- **Cult-like following** — some ICT practitioners are zealots who dismiss other approaches

The defense: empirically, sweeps at obvious levels *do* reverse disproportionately often. The framework provides a vocabulary for describing what is happening, even if the "smart money" causal theory is unverifiable. Use the vocabulary, but verify with structure and context.

---

## 3. Volume Profile

Volume profile is a histogram showing how much volume traded at each price level over a defined period. Unlike time-based volume (which shows volume per time interval), volume profile shows volume per *price*. This reveals where price actually spent time and where the most capital changed hands.

### Key volume profile levels

- **POC (Point of Control)** — the price level with the highest volume in the period. A magnet for price.
- **VAH (Value Area High)** — the upper boundary of the value area (the range containing 70% of volume by default).
- **VAL (Value Area Low)** — the lower boundary of the value area.
- **HVN (High Volume Node)** — a price level with above-average volume. Acts as support/resistance; price tends to spend time here.
- **LVN (Low Volume Node)** — a price level with below-average volume. Price tends to move quickly through these zones; they can act as "vacuums."

### Trading with volume profile

- **POC as magnet** — In a trending day, price often reverts to the day's POC. If price is far above POC late in the day, reversion is likely.
- **VAH/VAL as range boundaries** — Within the value area, price oscillates between VAH and VAL. Breakouts beyond these levels often fail and revert.
- **LVN as fast-move zones** — When price enters an LVN, expect fast movement to the next HVN. Stops placed inside an LVN are at high risk of being slippage-killed.
- **Naked POC** — A POC from a prior session that has not been retested. Price tends to revisit it.

### Profile shapes

- **Bell-shaped (normal)** — balanced session, no clear trend. Range-trading favored.
- **P-shape** — heavy volume at the bottom (long accumulation), then a move up. Bullish.
- **b-shape** — heavy volume at the top (distribution), then a move down. Bearish.
- **D-shape** — heavy volume in the middle, thin at extremes. Range-bound.
- **Thin/elongated** — directional day, strong trend. Trend-trading favored.

### Volume profile vs order flow

Volume profile is *historical* — it tells you where price has been. Order flow (covered in `references/03-fundamentals-and-onchain.md`) is *current* — it tells you what is happening now. They are complementary: profile shows you the levels that matter, order flow shows you how price is interacting with them in real time.

---

## 4. Multi-Timeframe Confluence

A setup that aligns across multiple timeframes has higher probability than a setup on a single timeframe. This is the most reliable edge in technical trading.

### The three-timeframe model

Pick three timeframes with a 4-6x ratio between them:
- **Higher timeframe (HTF)** — sets the bias (e.g., daily)
- **Primary timeframe (PTF)** — sets the trade (e.g., 4-hour)
- **Execution timeframe (ETF)** — sets the entry (e.g., 1-hour or 15-min)

Example: HTF = 1D, PTF = 4H, ETF = 1H. Or HTF = 4H, PTF = 1H, ETF = 15m.

### The confluence rule

A trade is only valid if all three timeframes agree on direction:
- HTF shows the higher-order trend (or clear range)
- PTF shows a setup aligned with HTF
- ETF shows an entry trigger aligned with both

If HTF says uptrend but PTF shows a CHoCH down, you wait. The PTF signal is "against" HTF — it might be a correction or it might be a reversal, but you do not short into an HTF uptrend without a confirmed MSS on the HTF itself.

### The error of "scalping against the trend"

A common retail error: shorting the 5-minute chart because there is a bearish engulfing candle, while the daily chart is in a strong uptrend. This is "fading the trend on a lower timeframe" and is one of the most reliable ways to lose money. The trend is your friend until the HTF says otherwise.

### When the timeframes disagree

If HTF and PTF disagree, the rule is: **stand aside**. The market is in transition. Wait for clarity. Trading in transition is trading on noise.

---

## 5. Key Levels Framework

A "key level" is a price level that has historical significance — a place where price has reversed multiple times, or a major swing high/low from a higher timeframe. Key levels are the most important technical information on a chart.

### Types of key levels

- **Prior swing high/low** — the most recent obvious pivot on the timeframe you are trading.
- **HTF swing high/low** — pivots from a higher timeframe (e.g., weekly levels visible on a 4H chart).
- **Round numbers** — $50,000, $60,000, $100,000 for BTC. Stops and limit orders cluster here. Often act as magnets.
- **Daily/weekly open** — the price at the start of the daily or weekly candle. Often acts as a pivot.
- **Prior day high/low (PDH/PDL)** — yesterday's extremes. Stops cluster just beyond them.
- **Equal highs / equal lows** — multiple touches at the same price. The "double top" or "double bottom" extended. High-liquidity zones.
- **Funding rate extremes** — the price level at which funding recently went extreme (see `references/03-fundamentals-and-onchain.md`).

### How to use key levels

1. **Mark them all** — at the start of each session (see Daily Market Briefing in `references/08-decision-frameworks.md` §3), mark every relevant key level on your chart.
2. **Plan entries at levels, not in space** — A limit order at a key level with a structural thesis is a trade. A market order in the middle of the range is a punt.
3. **Stops beyond levels, not at them** — A stop just below an obvious support is the most likely stop to get hunted. Place stops beyond the level (further from current price) or use a structural invalidation (the level that proves the thesis wrong).
4. **Targets at the next level** — Targets should be at the next key level, not at arbitrary round numbers. "Take profit at the next HTF resistance" is a trade plan; "take profit at 5%" is a guess.

### The "magnet" effect

Key levels act as magnets — price tends to revisit them. If price is far above all key levels with no overhead supply, it is "in space" and mean reversion is unlikely. If price is between two key levels, it tends to oscillate between them. If price is approaching a key level from a distance, expect a reaction (either rejection or breakout).

---

## 6. Mean Reversion vs Trend Continuation Context

The same setup means different things in different contexts. The advanced trader classifies the market regime before deploying a setup.

### Mean reversion regime

- Price is range-bound
- OI is stable or rising
- Funding is moderate
- Volume is average
- Key levels are holding

In this regime: fade the extremes. Longs at the bottom of the range, shorts at the top. Targets are the opposite side of the range. Stops are beyond the range boundary.

### Trend continuation regime

- Price is making HH-HL (uptrend) or LH-LL (downtrend)
- OI is rising
- Funding is moderate (in trend direction — positive for uptrend)
- Volume is above average on directional moves
- Key levels are being broken

In this regime: buy pullbacks (longs) or sell rallies (shorts) in the direction of the trend. Targets are the next key level beyond the prior extreme. Stops are beyond the most recent swing.

### Volatility expansion regime

- Price has been range-bound for an extended period
- OI is elevated (built up during the range)
- Funding is near zero (balanced)
- ATR is low (compressed volatility)
- A catalyst is approaching (CPI, FOMC, etc.)

In this regime: wait for the breakout. Trade the breakout with the direction of the break. Expect follow-through. Stops are tight (the range boundary, with a small buffer).

### Regime misclassification is the #1 setup-killer

A mean-reversion setup deployed in a trend continuation regime fails. A breakout setup deployed in a mean-reversion regime fails (it becomes a fakeout). Before deploying any setup, classify the regime. If the regime is unclear, stand aside.

---

## 7. The Invalidation Discipline

Every technical setup must have a defined invalidation — the price level at which the thesis is wrong. Without an invalidation, you are not trading; you are hoping.

### Where to place invalidations

- **Long at OB retest** — invalidation = a clear close below the OB (wick-throughs don't count; close-based invalidations are more reliable)
- **Short at OB retest** — invalidation = a clear close above the OB
- **Long at FVG fill** — invalidation = a close below the FVG's lower bound
- **Short at FVG fill** — invalidation = a close above the FVG's upper bound
- **Long after MSS** — invalidation = a close below the MSS low (the sweep low)
- **Short after MSS** — invalidation = a close above the MSS high

### The "invalidation as thesis" principle

The invalidation is not just a stop-loss level — it is the *thesis expressed as a price*. If your thesis is "this OB will hold and price will reverse up," the invalidation is "price closes below this OB." The stop is the implementation of the invalidation in your order management system. They are conceptually the same thing.

### Why traders move their stops

The temptation to move a stop further away when price approaches it is universal. The psychological driver: "If I just give it a little more room, it might come back." This is wrong, and it kills accounts. See `references/07-catastrophic-mistakes.md` entry #4.

The defense: write down the invalidation *before* entering. Do not move it. If price hits the invalidation, the thesis was wrong. Accept the loss. Move on. There is always another trade.

### The "right-side invalidation"

A useful discipline: when you place a stop, also place a "mental" invalidation on the opposite side — the price at which you would consider the trade *right* and consider scaling in. This forces you to think about both sides of the trade before entry, which is the hallmark of a non-emotional trader.

---

## 8. What This File Does NOT Cover

For completeness, here is what this file deliberately does not include:

### Indicators (RSI, MACD, Bollinger Bands, etc.)

Indicators are derivatives of price and volume. They add no new information beyond what price action already shows. The advanced trader uses price as the primary signal. If you must use indicators, use them as *confirmation* of a structural thesis, never as the thesis itself.

The one exception is the **Volume Profile** (covered in §3), which is a price-organized view of volume — not a derivative but a reorganization. This is a legitimate analytical tool.

### Chart patterns (head and shoulders, triangles, flags, etc.)

Classic Western chart patterns are descriptions of structural events using different vocabulary. A "head and shoulders" is a CHoCH after a BOS. A "flag" is a continuation pullback. The SMC vocabulary is more precise because it specifies the *mechanism* (which level broke, where the OB is, where the FVG is). Use the structural vocabulary.

### Elliott Wave and Fibonacci

Elliott Wave is subjective to the point of unfalsifiability — any count can be re-counted in hindsight. Fibonacci ratios (38.2%, 61.8%, etc.) have weak statistical backing in crypto markets. They are not useless, but they are not primary tools. If you use them, use them as confluence (a level where multiple methods agree), not as primary signals.

### Astrology, numerology, and other pseudoscience

There are traders who use planetary cycles, "Gann angles," sacred geometry, etc. to make trading decisions. The skill takes no position on whether these are valid in some metaphysical sense, but they are not actionable technical analysis. Do not deploy them in this skill's framework.

### Live chart reading

This file teaches the *framework* for reading charts. It does not read live charts — that requires real-time data and judgment. The skill's role is to give the trader the vocabulary and the discipline to read charts themselves.

---

## Final notes

Technical analysis is a tool for organizing your perception of the market. It is not a crystal ball. Every setup has a probability, not a certainty. The advanced trader's edge is not in being right more often than chance — it is in:

1. **Risking less when wrong** (smaller size on lower-probability setups)
2. **Winning more when right** (letting winners run to the next key level)
3. **Accepting losses quickly** (respecting invalidations)
4. **Trading only when context favors the setup** (regime classification)

If you find yourself trading every setup that looks vaguely right, you are overtrading. If you find yourself refusing to take losses because "the setup is still valid," you are in denial. Both are catastrophic. The discipline is harder than the analysis. See `references/05-trading-psychology.md`.

The next file (`references/03-fundamentals-and-onchain.md`) covers the *fundamental* drivers that context technical setups — funding, OI, on-chain flows. Technical analysis without fundamental context is chart-reading in a vacuum.
