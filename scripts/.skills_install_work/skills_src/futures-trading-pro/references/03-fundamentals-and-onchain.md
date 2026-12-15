# 03 — Fundamentals and On-Chain: Reading Positioning, Not Just Price

This file covers the fundamental data of crypto futures markets: funding rates, open interest, long/short ratios, liquidation data, and on-chain flows. The thesis: **price tells you what is happening; fundamentals tell you why and what is likely next.** A technical trader who ignores fundamentals is trading with one eye closed.

## Table of Contents

1. Funding Rate as a Positioning Indicator
2. Open Interest — Reading the Dynamics
3. Long/Short Ratio — Caveats and Uses
4. Liquidation Heatmaps and Clustering
5. On-Chain Flows — Stablecoins, Exchange Flows, Whales
6. Macro Catalysts — The Calendar That Moves Crypto
7. Basis Trade Opportunities
8. The Funding Rate Anomaly Detection Framework
9. Putting It Together — The Multi-Signal Read

---

## 1. Funding Rate as a Positioning Indicator

Funding rate is the most underused high-quality signal in crypto futures. It is a direct, real-time, quantitative measure of how the market is positioned — and how much pain overcrowded traders are paying to hold.

### The signal hierarchy

Funding rate is meaningful in tiers, not in absolutes. The annualized yield converts the per-interval rate into a context traders can compare across assets and timeframes.

**Annualized yield formula (8h funding):**
```
Annualized yield = funding_rate × 3 × 365 = funding_rate × 1095

Example: 0.05% per 8h = 0.0005 × 1095 = 54.75% annualized
```

For Hyperliquid (1h funding):
```
Annualized yield = funding_rate × 24 × 365 = funding_rate × 8760

Example: 0.001% per 1h = 0.00001 × 8760 = 8.76% annualized
```

### The signal tiers (annualized)

| Annualized yield | Positioning read | Trade implication |
|---|---|---|
| < -33% (negative) | Extreme short crowding | Watch for short squeeze on any bullish catalyst. Do NOT add new shorts. |
| -33% to -10% | Moderate short crowding | Cautious on new shorts; longs slightly favored if structure supports |
| -10% to +10% | Balanced | Neutral signal. Trade the technicals. |
| +10% to +33% | Moderate long crowding | Cautious on new longs; shorts slightly favored if structure supports |
| +33% to +55% | Heavy long crowding | Longs paying hard to hold. Watch for flush on any bearish catalyst. Do NOT add new longs. |
| > +55% | Extreme long crowding | Positioning is unsustainable. Mean reversion or sharp flush imminent. Existing longs should consider taking profit or tightening stops. |

### The persistence filter

A single funding interval at +50% annualized is *not* a signal. Funding rates are noisy on short timescales. The actionable signal is *persistence* — funding sustained above +33% annualized for 3+ consecutive intervals (24+ hours on an 8h venue, 3+ hours on Hyperliquid).

The longer funding persists at extreme levels, the more fuel there is for the unwind. A market that has been funding at +50% annualized for 5 days is a coiled spring. The trigger can be anything — a CPI print, a whale liquidation, a hack, an exchange outage — but the move, when it comes, tends to be violent in the direction that relieves the crowding (i.e., down for overcrowded longs).

### The funding-rate reversal pattern

A common high-probability pattern:
1. Funding is extreme (e.g., +50% annualized for 3+ days)
2. Price makes a new local high but funding does not accelerate further (exhaustion)
3. Price reverses — usually with a sweep of recent highs followed by a sharp rejection
4. Funding collapses rapidly as overcrowded longs are liquidated or exit
5. The reversal tends to be 2-3x the size of the prior trend leg

The funding-rate reversal pattern is one of the most reliable contrarian signals in crypto. It is contrarian because it requires *fading* the obvious trend — which is psychologically difficult. But the math is sound: when longs are paying 50%+ annualized to hold, they are bleeding capital; eventually they fold.

### What funding is NOT

- **A directional timing signal** — Funding tells you *who is overcrowded*, not *when* the unwind happens. The unwind can take hours or weeks.
- **A spot price predictor** — Funding is a perp-specific signal. Spot price depends on spot market dynamics, which are correlated but not identical.
- **Tradable as a "funding rate strategy" by retail** — The funding arbitrage (long spot + short perp) is real but requires infrastructure (spot + perp accounts, capital on both legs, slippage management) and has tail risks. Retail traders should *read* funding, not trade it directly.

---

## 2. Open Interest — Reading the Dynamics

Open interest (OI) was introduced in `references/01-market-structure.md` §3. Here we cover how to *read* OI dynamics in real time.

### The OI-Price quadrant (revisited)

The four-quadrant matrix (price up/down × OI up/down) gives a high-level read of market dynamics. Advanced traders add three more dimensions:

1. **The rate of change of OI** — Not just direction but speed. OI rising 5% in an hour is a different signal from OI rising 5% in a day.
2. **The absolute level of OI relative to history** — Is current OI at a 30-day high? 30-day low? The percentile matters.
3. **The relationship to spot volume** — If OI is rising but spot volume is falling, the perp market is decoupling from spot. Often precedes a perp-driven move.

### OI reset detection

An "OI reset" is a sharp drop in OI (typically >10% in a single move) accompanied by a sharp price move. This usually marks a local extreme — either a top or a bottom.

**Long-side reset (cascade down):** Price drops sharply, long positions are liquidated, OI drops 15-25%. The forced selling is exhausted. Often marks a local low — price tends to bounce 30-60% of the drop within hours.

**Short-side reset (cascade up):** Price rises sharply, short positions are liquidated, OI drops 15-25%. Often marks a local high.

### How to use OI in trading

1. **Confirm trend strength** — A trend with rising OI is fueled by new positions. A trend with falling OI is fueled by short covering / long capitulation. The former has more follow-through.
2. **Detect wash-out extremes** — A price spike with a sharp OI drop is a wash-out. Counter-trend entries in the wash-out zone have elevated probability.
3. **Avoid overcrowded entries** — If OI is at a multi-month high and funding is extreme, do not pile into the same trade. The market is overcrowded; new entries at this point are late.
4. **Detect regime changes** — A shift from rising OI to falling OI (or vice versa) marks a regime change. Reassess the trend.

### Sources of OI data

- **Coinglass** — aggregated OI across all venues. Free tier sufficient for most traders.
- **Laevitas** — derivatives analytics with OI + funding + Greek analytics for options.
- **Exchange APIs** — directly query Binance/Bybit/OKX/Hyperliquid for venue-specific OI.
- **On-chain analytics** — Glassnode, CryptoQuant for OI-related on-chain metrics.

Always verify whether the OI figure is for one venue or aggregated. A "Binance OI spike" might be different from a "Coinglass aggregated OI spike."

---

## 3. Long/Short Ratio — Caveats and Uses

The long/short ratio (L/S ratio) measures the ratio of long positions to short positions on a venue. It is one of the most commonly cited and most commonly *misread* metrics in crypto.

### The two L/S ratios

1. **Account-based L/S** — counts how many trader *accounts* are long vs short. Heavily skewed toward retail sentiment.
2. **Position-based L/S** — measures total long open interest vs total short open interest. More meaningful.

For a perpetual swap, total long OI must equal total short OI (every long has a counterparty short). So "position-based L/S" is technically always 1:1 — what exchanges report is a *subset* of positions, typically those held by "top traders" (largest accounts by margin).

### Top traders L/S

The most actionable L/S metric. Binance, Bybit, and OKX all publish the L/S ratio of their top traders (typically top 20% by margin). The thesis: top traders are more sophisticated than retail; their positioning is more informative.

- **Top trader L/S rising** (longs increasing among top traders) — bullish-leaning sentiment
- **Top trader L/S falling** (longs decreasing, shorts increasing) — bearish-leaning sentiment

But: top traders are not infallible. They can be wrong, they can be hedged, they can be running basis trades (long spot + short perp) that look like "short" in this metric but are not directional.

### Retail L/S (the contrarian signal)

The account-based L/S ratio is heavily skewed toward retail sentiment and is often a *contrarian* indicator. When retail is overwhelmingly long (L/S > 2.5), the market is overcrowded long and at risk of a flush. When retail is overwhelmingly short (L/S < 0.5), the market is overcrowded short and at risk of a squeeze.

### The uses and abuses

**Use it as:** a *positioning* confirmation. If you are considering a long entry, check the L/S. If top traders are also long and retail is balanced, the positioning supports the trade. If retail is at 3:1 longs and funding is extreme, the positioning warns against the trade.

**Do not use it as:** a primary signal. L/S ratios are lagging, exchange-specific, and subject to revision. They confirm; they do not lead.

---

## 4. Liquidation Heatmaps and Clustering

A liquidation heatmap is a visualization of where forced liquidations would occur if price moves to various levels. The "hot" zones on the heatmap are price levels where many stop-loss orders (and thus liquidation orders) are clustered.

### How heatmaps are constructed

Liquidation heatmaps are *estimates* — they are not based on real order data (which is private). They are constructed from:
- Open interest data
- Assumed leverage distributions (often based on exchange-published "long/short ratio by leverage tier")
- Position entry price estimates (often based on volume-weighted average)

The heatmap is therefore a model, not ground truth. Different vendors produce different heatmaps for the same market. Treat them as directional guides, not gospel.

### The bright-zone pattern

The classic liquidation heatmap pattern in a trending market:
- A dense bright zone at the recent swing high (long stops just above)
- A dense bright zone at the recent swing low (short stops just below)
- A "liquidity vacuum" between them — price moves quickly through this zone

The "liquidity gravity" effect: price tends to move toward the bright zones because that is where liquidity rests. Algorithms and large participants often push price into these zones to fill their own orders.

### Reading the heatmap for trade placement

- **Stops should be placed beyond bright zones, not at them** — If your stop is at the obvious bright-zone level, you are at high risk of being hunted. Place the stop *beyond* the zone, where stops are less likely to be triggered.
- **Targets should be at bright zones** — If you are long and there is a dense bright zone above (short stops), your target should be that zone. Price tends to gravitate there.
- **Avoid entering market orders when price is in a vacuum** — Slippage is highest in vacuums. Wait for price to reach the next bright zone and execute there.

### Limitations

Heatmaps are static snapshots. They change as new positions open and old positions close. A heatmap from 12 hours ago is stale. Always check the timestamp.

---

## 5. On-Chain Flows — Stablecoins, Exchange Flows, Whales

On-chain data provides a view of capital flows that derivatives markets cannot. This is the *fundamental* layer — what is happening with actual coins and stablecoins moving between wallets and exchanges.

### Stablecoin supply

The total supply of USDT, USDC, and other stablecoins is a proxy for "capital available to deploy into crypto." When stablecoin supply is growing rapidly, new capital is entering the ecosystem — bullish for crypto prices broadly. When stablecoin supply is shrinking (redemptions), capital is leaving — bearish.

**Stablecoin supply ratio (SSR):** SSR = BTC market cap / stablecoin supply. Low SSR = lots of dry powder relative to BTC market cap (bullish). High SSR = stablecoins are small relative to BTC (bearish, limited buying power).

### Exchange inflows / outflows

- **Exchange inflow of BTC** — BTC moving from private wallets to exchange wallets. Often a precursor to selling. A spike in BTC exchange inflow often precedes a price drop.
- **Exchange outflow of BTC** — BTC moving from exchange wallets to private wallets. Often indicates accumulation (long-term holding). A sustained outflow trend is bullish.
- **Stablecoin exchange inflow** — Stablecoins moving to exchanges. Often a precursor to buying. Bullish signal.
- **Stablecoin exchange outflow** — Stablecoins leaving exchanges. Often indicates traders withdrawing capital. Bearish signal.

### Whale activity

Whale wallets (typically defined as >1,000 BTC or >10,000 ETH) are tracked by services like Whale Alert, Glassnode, and CryptoQuant. Whale movements are leading indicators — they often move before the broader market.

- **Whales accumulating** (BTC flowing into whale wallets from exchanges) — bullish
- **Whales distributing** (BTC flowing from whale wallets to exchanges) — bearish
- **Whale-to-whale transfers** — often OTC deals, less market impact but worth tracking for context

### Caveats

On-chain data is *lagging* — it captures flows that have already happened. It does not predict future flows. The signal is in the *trend* and the *acceleration*, not the absolute level.

Also: not all exchange flows are trading-related. Some are internal exchange rebalancing, some are treasury movements. Filter for "net flow" (inflow minus outflow) over a meaningful window (24h, 7d) rather than spot movements.

---

## 6. Macro Catalysts — The Calendar That Moves Crypto

Crypto is increasingly correlated with macroeconomic conditions. The major catalysts:

### Scheduled macro events

- **FOMC meetings** (8 per year) — Federal Reserve interest rate decisions. Crypto is highly sensitive to rate expectations. Hawkish surprise = bearish for crypto; dovish surprise = bullish.
- **CPI prints** (monthly) — Consumer Price Index. Higher-than-expected inflation = bearish for crypto (Fed likely to hike); lower = bullish.
- **Non-farm payrolls** (monthly) — Employment data. Strong labor market = Fed has room to hike = bearish for crypto.
- **GDP** (quarterly) — Growth data. Strong growth with low inflation = bullish.
- **PCE** (monthly) — Personal Consumption Expenditures, the Fed's preferred inflation measure. Same directionality as CPI.

These events cause extreme volatility in the 30-60 minutes after release. **Most traders should not be in positions during the print.** Either close positions before the print or reduce size to half-normal. The volatility can blow through stops in milliseconds.

### Crypto-specific catalysts

- **ETF flows** (daily) — Spot Bitcoin ETF inflows/outflows drive BTC price. Major ETF issuers (BlackRock IBIT, Fidelity FBTC, etc.) publish daily flow data.
- **Network upgrades** — Ethereum EIPs, Bitcoin halvings (every ~4 years), chain forks. Major events can move prices 5-20%.
- **Large liquidations / hacks / exploits** — A hack of a major exchange or DeFi protocol can cascade into broader market weakness.
- **Regulatory news** — SEC actions, CFTC rulings, country-specific bans or legalizations. High-impact but unpredictable.
- **Major unlocks** — Token vesting unlocks (e.g., OP, ARB, APT) increase circulating supply. Often bearish for the specific token.

### The catalyst calendar discipline

Maintain a personal calendar with the next 2 weeks of scheduled events. Do not enter swing positions that would be open during a major scheduled catalyst unless you specifically intend to trade the catalyst. The Daily Market Briefing protocol (`references/08-decision-frameworks.md` §3) includes this as a required step.

---

## 7. Basis Trade Opportunities

The basis trade exploits the spread between perp price and spot price. When funding is extreme (positive or negative), the basis becomes wide enough to support a delta-neutral carry trade.

### The classic basis trade (positive funding)

When funding is +50% annualized:
1. Buy $100k of BTC spot
2. Short $100k of BTC perp
3. Net exposure: zero (delta-neutral)
4. Collect funding: $50k/year on $200k deployed = 25% annualized yield (on capital deployed)

**Risks:**
- **Perp liquidation** — If BTC rallies 30%+, your short perp can get liquidated before your spot hedge catches up. Mitigation: maintain excess margin on the perp side, or use low leverage.
- **Exchange risk** — Your capital is on an exchange. Exchange hack or insolvency wipes you out.
- **Funding collapse** — If funding normalizes, the yield disappears. You are not locked in.
- **Capital efficiency** — You are tying up $200k to earn $50k/year. The opportunity cost matters.

### When basis trades make sense

For most retail traders, basis trades do not make sense. They are capital-intensive, execution-heavy, and have tail risks. They make sense for:
- Professional traders with significant capital (> $250k deployed)
- Traders with infrastructure for spot + perp execution
- Traders who can monitor funding continuously and exit when it normalizes

For retail traders, *reading* the basis is more useful than trading it. A wide positive basis is a signal that longs are overcrowded — a directional cue for your discretionary trades.

---

## 8. The Funding Rate Anomaly Detection Framework

This is a structured framework for detecting when funding rates are signaling an actionable regime.

### Step 1: Daily funding scan (5 minutes)

Run `scripts/funding_analyzer.py` once per day. The script pulls current funding rates across all major venues and flags anomalies. The trader reviews:

- **Top 5 most positive funding** (annualized) — overcrowded longs
- **Top 5 most negative funding** (annualized) — overcrowded shorts
- **Top 5 widest perp-spot basis** — potential basis trades
- **Tickers with funding rate change > 20% in 24h** — regime shifts in progress

### Step 2: Persistence check (5 minutes)

For each anomaly, check whether funding has been at this level for 3+ intervals (24h+ on 8h venues, 3h+ on Hyperliquid). If yes, the signal is actionable. If no, the signal is noise.

### Step 3: OI confirmation (5 minutes)

For each persistent anomaly, check the OI:
- **Extreme funding + rising OI** — overcrowding is intensifying. Higher-conviction contrarian signal.
- **Extreme funding + falling OI** — overcrowding is already unwinding. The signal has fired; you are late.
- **Extreme funding + stable OI** — overcrowding is sustained. Signal is live but not yet triggered.

### Step 4: Price structure check (5 minutes)

For each remaining candidate, check the price structure:
- **Making new highs with decelerating funding growth** — exhaustion. High-probability short setup.
- **Making new lows with decelerating funding decline** — exhaustion. High-probability long setup.
- **Range-bound with extreme funding** — wait for the range break. The break direction is likely against the overcrowded side.

### Step 5: Trade plan

For confirmed anomalies, formulate a trade plan:
- **Entry** — at the next key technical level (per `references/02-technical-analysis.md`)
- **Stop** — beyond the recent extreme (the level where the overcrowded side capitulated)
- **Target** — the next liquidity zone in the reversal direction (typically the opposite side of the range, or the prior swing high/low)
- **Size** — standard risk sizing, no increase for "high-conviction" trades (overconfidence is the enemy)

### Step 6: Journal

Every funding-rate anomaly trade is journaled with the funding context at entry. Over time, this builds a personal database of which anomaly signals work for which tickers — invaluable edge.

---

## 9. Putting It Together — The Multi-Signal Read

A trade thesis that combines technical and fundamental signals has higher probability than a single-signal trade. The confluence model:

### Tier 1 signals (each alone is a context signal, not a trade)
- Funding rate extreme (> ±33% annualized, persistent)
- OI at multi-week high/low
- Price at HTF key level
- Macro catalyst in next 24h

### Tier 2 signals (entry triggers)
- CHoCH on the PTF
- Liquidity sweep at key level
- FVG/OB formation
- Order flow divergence (per `references/06-algo-and-automation.md`)

### Tier 3 signals (confirmation)
- Top trader L/S ratio agrees with direction
- On-chain flows support direction (e.g., exchange outflow for longs)
- Multiple timeframe structure agrees

### The confluence rule

A trade with:
- 1 Tier 1 signal + 1 Tier 2 trigger = standard size, standard risk
- 2 Tier 1 signals + 1 Tier 2 trigger + 1 Tier 3 confirmation = +50% size (still standard risk per unit)
- 0 Tier 1 signals = stand aside (you are trading without context)

This is a *framework*, not a rigid formula. The trader's judgment about which signals carry the most weight for which assets is what develops over time. The journal is where that learning accumulates.

---

## Final notes

Fundamental data in crypto is richer and more accessible than in any traditional market. Every on-chain transaction is public; every funding payment is visible; every OI change is tracked in real time. The advanced trader uses this abundance.

But: more data does not equal more signal. The discipline is in *filtering* — knowing which signals matter for which situations, and ignoring the rest. The Funding Rate Anomaly Detection Framework (§8) is one such filter. Build your own variations for the signals that matter to your style.

The next file (`references/04-risk-and-position-sizing.md`) covers the math of how much to risk. Without that math, all the fundamental analysis in the world will not save you from one bad position sized too large.
