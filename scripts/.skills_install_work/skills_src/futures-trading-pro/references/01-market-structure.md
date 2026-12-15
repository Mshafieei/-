# 01 — Market Structure: How Crypto Futures Actually Work

This file covers the mechanics of crypto perpetual and dated futures markets. You cannot trade what you do not understand at the structural level — the same price action on two different exchanges with two different funding regimes means two different things.

## Table of Contents

1. Perpetual vs Dated Futures
2. Funding Rate Mechanics
3. Open Interest — What It Is, What It Is Not
4. Liquidation Cascades
5. Basis and Contango / Backwardation
6. Exchange-Specific Mechanics (Binance, Bybit, OKX, Hyperliquid)
7. Fees, Slippage, and Order Book Depth
8. Mark vs Index vs Last Price
9. Insurance Funds and Auto-Deleveraging
10. The Liquidation Engine — How It Actually Works

---

## 1. Perpetual vs Dated Futures

Crypto futures come in two flavors:

**Dated futures** — expire on a specific date, settle against a reference index price at expiry. CME BTC futures (monthly expiries) are the canonical traditional example. In crypto-native venues, dated futures are rare today because perpetuals dominate.

**Perpetual swaps (perps)** — never expire. The contract tracks the spot index via the funding rate mechanism. Invented by BitMEX in 2016, now the dominant product on every major crypto exchange.

The practical difference for a trader: dated futures have a known expiry, so basis (the spread between futures price and spot) converges to zero at expiry — a tradable arbitrage. Perps have no expiry, so basis is held near zero by the funding rate, which transfers money between longs and shorts every funding interval (typically every 8 hours, but Hyperliquid uses hourly).

**Why this matters:** A perp trader's PnL is *not* just (exit − entry) × size. It is (exit − entry) × size − cumulative funding paid (or + cumulative funding received). On a multi-day position, funding can be larger than the price move. The PnL line on the exchange UI is post-funding — many traders do not realize this and are confused why their "winning" trade shows a small profit.

### Reading the perp spec sheet

Before trading a perp on a new venue, find these five numbers:
- Tick size (minimum price increment) — affects where you place stops and limits
- Contract size (1 contract = how many USD? how many coin?) — Binance BTC perp = 1 contract = $100 notional, Bybit BTC perp = 1 contract = 0.001 BTC
- Maximum leverage — affects risk limits
- Funding interval and funding cap — see §2
- Maintenance margin rate — affects liquidation price (see §10)

Without these numbers, sizing is guesswork.

---

## 2. Funding Rate Mechanics

The funding rate is the mechanism that keeps perp price tethered to spot. When perp trades above spot (longs are aggressive), funding is positive — longs pay shorts every funding interval. When perp trades below spot, funding is negative — shorts pay longs.

### The standard formula (Binance, Bybit, OKX)

```
Funding rate = Premium Index + Interest Rate, clamped to [-cap, +cap]

Premium Index  = (perp price − index price) / index price, time-averaged
Interest Rate  = a small fixed component (typically 0.01% per 8h on Binance = 0.03%/day)
Cap            = typically ±0.75% per 8h on Binance (varies by venue and volatility)
```

Funding payment = position notional × funding rate. Long pays short if positive; short pays long if negative.

### Hyperliquid's hourly funding

Hyperliquid (a Layer-2 on-chain perp venue) uses continuous hourly funding rather than discrete 8-hour intervals. This changes the trading style: funding accumulates faster when overcrowding is severe, so position endurance is shorter. Hyperliquid funding updates every hour based on the same premium-index logic.

### Reading funding as a trader

Funding rate is **not a directional signal**. It is a **positioning indicator** — it tells you who is overcrowded, not which direction price will move next.

- **Funding > 0.05% per 8h annualized to ~55%/yr** — longs are paying heavily to hold. This is overcrowded-long territory. Expect mean reversion or sharp downside if a catalyst hits.
- **Funding < −0.03% per 8h annualized to ~−33%/yr** — shorts are paying heavily to hold. Overcrowded-short territory.
- **Funding near zero with high OI** — balanced positioning, often a coiled market ready to break either way.
- **Funding spikes for 1-2 intervals then normalizes** — usually noise. Persistently elevated funding for 5+ intervals is the actionable signal.

### The funding arbitrage

When funding is extremely positive (e.g., 0.10% per 8h = ~110%/yr annualized), you can construct a delta-neutral carry trade: long spot + short perp, collect funding, no directional exposure. This is a real strategy with real risk: if the perp decouples from spot for a sustained period and your short perp gets liquidated by a parabolic move, you can lose principal before your spot hedge catches up. The trade also requires capital on both legs and has execution slippage.

**Practical note:** This is not a beginner strategy. Most retail traders should read funding as a *context* indicator, not trade it directly.

---

## 3. Open Interest — What It Is, What It Is Not

Open interest (OI) is the total number of open perp contracts (longs + shorts counted once, since every long has a counterparty short). It is a measure of capital deployed, not direction.

### The four-quadrant OI-price matrix

| Price ↑, OI ↑ | New longs entering, momentum likely real | Trend continuation probable, watch for exhaustion |
| Price ↑, OI ↓ | Short covering rally, momentum is borrowed | Trend often fades, mean reversion likely |
| Price ↓, OI ↑ | New shorts entering, downtrend has fuel | Trend continuation probable |
| Price ↓, OI ↓ | Long capitulation, the wash-out phase | Often marks local bottoms |

This matrix is your friend. A 5% rally with rising OI is a different animal from a 5% rally with falling OI.

### What OI does NOT tell you

- Who is long vs short specifically (the long/short ratio does that, and even then with caveats — see `references/03-fundamentals-and-onchain.md` §3)
- The conviction of the positions (a $100M OI built by 50,000 retail traders is different from a $100M OI built by 5 whales)
- Whether the OI is hedged or naked

### OI reset events

Sharp OI drops on price spikes (in either direction) are liquidation events — forced position closures. These often mark local extremes. A 5% drop with a 15% OI drop is a wash-out, and wash-outs frequently reverse within hours.

The CME publishes a similar concept called "Open Interest" for traditional futures. Coinglass and Laevitas track crypto OI across venues. Always check whether the OI figure is for one venue or aggregated.

---

## 4. Liquidation Cascades

A liquidation cascade is a self-reinforcing loop where falling prices trigger forced liquidations of long positions (margin calls), which push prices further down, triggering more liquidations. The mirror image happens on the upside during short squeezes.

### Anatomy of a cascade

1. **Setup phase** — Market is overcrowded in one direction. Funding is extreme. OI is high. Leverage is elevated.
2. **Trigger** — A catalyst (or sometimes nothing visible) starts price moving against the overcrowded side.
3. **Cascade** — Long positions hit their liquidation prices. The exchange's liquidation engine market-sells the position. This pushes price down further, triggering the next tier of liquidations.
4. **Wick** — Price overshoots dramatically, often 5-10% in minutes, forming a long wick.
5. **Recovery** — Once the forced sellers are flushed, price snaps back. Often 50-80% of the wick recovers within an hour.

### Why this matters for sizing

If your stop is sitting in the liquidation zone of overcrowded longs, your stop will be slippage-killed. Price will gap through it. This is why advanced traders place stops *beyond* obvious liquidation levels (just below recent swing lows for longs), not at them.

### The Liquidation Heatmap

Tools like Coinglass and Hyblock Capital produce liquidation heatmaps — visualizations of where liquidation orders cluster. These are estimates (based on OI and leverage assumptions, not real order data), but they are directionally useful. The bright zones on the heatmap are price levels where cascades are likely to terminate.

### Reading the post-cascade environment

After a 5-10% wick with a 20%+ OI drop, the market is usually *de-risked*. Positioning is reset. This is often a high-probability mean-reversion window — but only if you have a thesis for the *original* direction. Trading the post-cascade bounce without a thesis is gambling on momentum.

---

## 5. Basis and Contango / Backwardation

Basis = futures price − spot price. When futures trade above spot, the market is in **contango** (positive basis). When futures trade below spot, the market is in **backwardation** (negative basis).

### For dated futures

Basis converges to zero at expiry. A 2-month futures contract trading at $500 premium to spot has a known carry trade: short the future, long spot, collect the $500 at expiry (minus costs). This is a *calendar arbitrage*.

### For perpetual swaps

Basis is held near zero by the funding mechanism (see §2). Persistent contango in a perp means persistent positive funding — longs are paying to hold. Persistent backwardation means negative funding — shorts are paying.

### What basis tells you

- **High contango + rising OI** — market is bullish, leverage is building, fragility is rising
- **Backwardation** — market is bearish, shorts are aggressive, capitulation-style
- **Basis flip from contango to backwardation** — sentiment regime change, often marks a local top
- **Basis flip from backwardation to contango** — capitulation exhausted, often marks a local bottom

The CME futures basis (the "CME gap") is a separate, related concept. CME closes on weekends; the gap between Friday close and Sunday open is a tradable phenomenon because CME futures are settled against a different reference price and have institutional positioning biases. Do not conflate CME basis with perp basis.

---

## 6. Exchange-Specific Mechanics

Each venue has quirks. Trading the same perp on two venues is not the same trade.

### Binance Futures

- **Dual-side position mode** — can hold a long and a short simultaneously on the same perp (hedge mode). Useful for hedging without closing the original.
- **Order types** — Limit, Market, Stop-Market, Stop-Limit, Trailing Stop, Post-Only, IOC, FOK. Has TWAP and iceberg execution algos natively.
- **Funding** — every 8 hours at 00:00, 08:00, 16:00 UTC. Cap ±0.75% per interval.
- **Insurance fund** — substantial, well-capitalized. ADL rarely triggered on major pairs.
- **Tiered margin** — different leverage limits based on position size. Large positions have lower max leverage.
- **API** — robust, well-documented. Rate limits generous. WebSocket depth limited to top 20 levels on the free tier.

### Bybit

- **Unified account** — cross-margin across all positions in the account. Capital efficient but contagion risk if multiple positions hit drawdown simultaneously.
- **Funding** — every 8 hours. Cap ±0.10% per interval (much tighter than Binance — Bybit's funding is more conservative).
- **Insurance fund** — well-capitalized.
- **Copy trading** — built-in feature, relevant only if you are being copied.
- **API** — solid. Slightly different from Binance's; CCXT abstracts most of it.

### OKX

- **Cross margin tiers** — flexible, you can choose which assets cross-margin with which.
- **Funding** — every 8 hours. Cap varies by volatility, generally ±0.50% per interval.
- **Multi-asset mode** — can use multiple coins as collateral. Complicates liquidation math because collateral value fluctuates.
- **API** — robust, well-documented, slightly different conventions.

### Hyperliquid

- **On-chain perp venue** — runs as a Layer-2 (Arbitrum-based). Settlement on-chain.
- **Hourly funding** — accumulates faster than 8h venues; positioning must be more dynamic.
- **No KYC for trading** — only requires an L1 wallet (Arbitrum or other EVM-compatible).
- **Decentralized order book** — order matching happens on-chain. Latency higher than CEX but improving.
- **Insurance vault** — different model from CEXes; backstopped by HL token holders.
- **Liquidity** — thinner than Binance on major pairs, much thinner on long-tail perps. Slippage matters more here.
- **API** — REST + WebSocket. Generally good but the venue is younger; expect more breaking changes than Binance.

### Choosing a venue

For most traders: Binance or Bybit for major perps (BTC, ETH, top 10 alts). Hyperliquid for on-chain exposure or for traders who specifically want hourly funding dynamics. OKX for multi-asset margin strategies. Never trade a long-tail perp on a venue without checking the OI and order book depth — a $5M OI perp can be manipulated by a single whale.

---

## 7. Fees, Slippage, and Order Book Depth

### Maker vs Taker fees

- **Maker** — provides liquidity (limit order that gets filled by someone else). Fees are typically negative (rebate) on Hyperliquid (-0.001% to -0.0125%), small positive on Bybit (0.02%), small positive on Binance (0.02-0.04% depending on tier).
- **Taker** — takes liquidity (market order, or limit order that crosses the book immediately). Fees are typically 0.05-0.07% on Binance and Bybit, slightly lower on Hyperliquid.

A scalper paying 0.05% taker fees round-trip is paying 0.10% per round trip. On a 1% move, that is 10% of the move. On a 0.2% scalp target, fees consume 50% of edge. **Fees are a primary edge killer for short-timeframe strategies.**

### Slippage

Slippage is the difference between expected fill price and actual fill price. It is a function of order book depth and your order size.

A market order to buy 10 BTC on Binance BTC perp will eat through several price levels of the order book. The first 1-2 BTC might fill at the best ask; the next 5 BTC at progressively worse prices; the last 3 BTC at prices 5-20 bps worse than the best ask.

**Practical rule:** Never market-order more than 1% of the visible order book depth on either side. If the top 20 levels of the book show 100 BTC of asks, your max market order is ~1 BTC.

### Order book depth indicators

- **Top-of-book bid/ask size** — the visible quote. Indicates immediate liquidity.
- **Depth at 5 bps, 10 bps, 25 bps from mid** — how much size you can move before paying X in slippage.
- **Bid-ask spread** — narrower = more liquid. Spreads widen during volatility; do not assume the spread you see in calm markets is the spread you will get in a cascade.

### TWAP and iceberg

For orders above 1% of book depth, use TWAP (time-weighted average price) execution or iceberg orders (slice a large order into many smaller visible orders). Binance and Bybit offer native TWAP and iceberg; on Hyperliquid you must implement them yourself.

---

## 8. Mark vs Index vs Last Price

Three different prices, three different purposes. Confusing them is a common cause of stop-loss errors.

- **Last price** — the last traded price. Used for the chart. Volatile, jumps around during fast markets.
- **Index price** — the weighted average of spot prices across multiple exchanges (Binance Spot, Coinbase, Kraken, OKX Spot, etc.). Used as the funding reference. More stable than last price.
- **Mark price** — the exchange's fair-value estimate, typically = index price + (a smoothed fraction of the perp−index premium). Used for liquidation calculations.

**Why this matters:** Stops trigger on mark price (not last price) on Binance and Bybit. During a fast wick, last price might hit your stop, but mark price (smoothed) might not. Conversely, mark price can hit your stop even when last price has bounced back.

If you place a stop at the same level as your liquidation price, you have a problem — the liquidation engine uses mark price, and your stop is also on mark price. They can fire simultaneously, causing chaos. Always leave meaningful distance between your manual stop and the liquidation price — minimum 2x the typical mark-last spread.

---

## 9. Insurance Funds and Auto-Deleveraging (ADL)

When a trader's position is liquidated and the liquidation engine takes over the position, the engine tries to sell it into the market. If the market gaps and the engine cannot sell at a price better than the bankrupt price (the price at which the trader's margin is exactly zero), the exchange's insurance fund covers the loss.

If the insurance fund is depleted (rare on major pairs, more common on long-tail perps during extreme events), the exchange triggers **Auto-Deleveraging (ADL)** — it forcibly closes the *profitable* positions on the opposite side of the market, in order of leverage (highest leverage first), until the loss is covered.

### Practical implications

1. **ADL risk** — If you are highly leveraged and profitable on the opposite side of a liquidation cascade, you can be auto-deleveraged at the bankrupt price (worse than market). This is rare but happens during extreme events. Keep an eye on the ADL indicator (a small meter on Binance Futures UI showing your position in the queue).
2. **Insurance fund health** — Before trading a long-tail perp, check the insurance fund size. A small insurance fund on an illiquid perp is a red flag.
3. **Bankrupt price awareness** — Your liquidation price is *worse* than your bankrupt price. The maintenance margin is the buffer between them. If you hit liquidation, you have already lost more than your initial margin by the time the engine sells.

---

## 10. The Liquidation Engine — How It Actually Works

Understanding the liquidation engine is not optional for futures traders. It is the closest thing to a "game over" button in trading.

### The math

For an isolated-margin long position:
```
Liquidation price ≈ Entry × (1 − Initial Margin / Notional + Maintenance Margin Buffer)

Example: 5x long at $60,000
- Initial margin = 20% of notional
- Maintenance margin ≈ 1% of notional (varies by tier)
- Liquidation price ≈ $60,000 × (1 − 0.20 + 0.01) = $60,000 × 0.81 = $48,600
```

The exact formula varies by exchange and tier, but the principle is consistent: liquidation price is where your maintenance margin falls below the required level.

### What happens at liquidation

1. **Trigger** — Mark price touches liquidation price. Position is taken over by the liquidation engine.
2. **Forced market order** — The engine places a market order in the opposite direction to close your position.
3. **Slippage** — In a fast market, this market order pushes price further against you.
4. **Bankrupt price breach** — If the engine cannot fill at a price above your bankrupt price, the insurance fund covers the gap.
5. **Fee deduction** — Liquidation fees (typically 0.5-1.5% of notional) are deducted from any remaining margin.
6. **ADL (rare)** — If the insurance fund is depleted, profitable counterparties are auto-deleveraged.

**The brutal truth:** When you are liquidated, you do not just lose your margin — you also pay a liquidation fee, and you forfeit any remaining margin above the bankrupt price (some exchanges return this, but most do not, and it is a small amount).

### How to never get liquidated

1. **Use a stop loss** — Always. The stop is your voluntary exit at a known price. The liquidation is the exchange's forced exit at a price they choose.
2. **Place the stop meaningfully above the liquidation price** — At least 2x the typical mark-last spread, more if the asset is volatile.
3. **Use isolated margin for high-leverage trades** — Cross margin risks your entire account; isolated margin risks only the position's allocated margin.
4. **Reduce leverage, not stop distance** — If your stop needs to be far away, reduce position size, not leverage. Leverage just determines the margin required.

### Cross-margin contagion

If you use cross margin and have multiple positions, a liquidation on one position can cascade:
- Position A gets liquidated → engine takes over → sells into the market → price moves
- Price movement triggers margin call on Position B → which gets liquidated too
- The engine sells Position B → pushes correlated asset prices further
- Etc.

This is how traders lose their entire account on a single bad day even when "only one position was bad." Use isolated margin unless you specifically want cross-margin hedging behavior.

---

## Quick reference: Exchange comparison

| Feature | Binance | Bybit | OKX | Hyperliquid |
|---|---|---|---|---|
| Funding interval | 8h | 8h | 8h | 1h |
| Funding cap (typical) | ±0.75% | ±0.10% | ±0.50% | ±0.05% |
| Maker fee | 0.02% | 0.02% | 0.02% | -0.001% to -0.0125% (rebate) |
| Taker fee | 0.05% | 0.05% | 0.05% | 0.025% to 0.035% |
| Hedge mode | Yes | Yes | Yes | Yes |
| Cross margin | Yes | Yes (unified) | Yes (multi-tier) | Yes (single account) |
| Insurance fund | Large | Large | Large | Smaller, decentralized |
| ADL risk (major pairs) | Very low | Very low | Very low | Low |

---

## Final notes

This file covered the *mechanics* of the market. Mechanics are necessary but not sufficient — they tell you what the game is, not how to win it. The next files cover the *analysis* (technical, fundamental), the *risk math*, the *psychology*, and the *decision frameworks* that turn mechanics into trades.

If you find yourself surprised by something in the market — a sudden liquidation, an unexpected funding charge, a stop that did not trigger where you thought it would — come back to this file. The mechanics explain the surprise. Understanding mechanics is how you stop being surprised by the same thing twice.
