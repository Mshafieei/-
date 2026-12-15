# 01 — Scalping Mechanics: Why 1m/5m Is Different

This file covers the structural differences between scalping (1m/5m) and swing trading (1H+). If you do not understand these differences, you will lose money scalping even with good setups — the math kills you before the market does.

## Table of Contents

1. The Fee Math That Kills Most Scalpers
2. Slippage on Micro Timeframes
3. Funding Rate on Scalps (Usually Irrelevant)
4. Best Trading Sessions for Scalping
5. Asset Selection for Scalping
6. Risk Profile: Why 2-3% Is Aggressive But Survivable
7. The 1m vs 5m Decision

---

## 1. The Fee Math That Kills Most Scalpers

On Binance USD-M futures, taker fees are 0.05% per side. Round-trip (entry + exit) = 0.10%. This sounds small. It is not.

### The break-even calculation

For a scalp with target = 0.3% and stop = 0.3%:
- Gross win: +0.3%
- Gross loss: -0.3%
- Win rate to break even: 50% (without fees)

With fees (0.10% round-trip):
- Net win: +0.3% - 0.10% = +0.20%
- Net loss: -0.3% - 0.10% = -0.40%
- Win rate to break even: 0.40 / (0.20 + 0.40) = 66.7%

A scalper with a 0.3% target needs a **66.7% win rate** just to break even. Most retail scalpers have 50-55% win rates. They lose.

### The fix

Two options:
1. **Larger targets** — Target 0.5-1.0% per trade. Break-even win rate drops to 56-60%.
2. **Maker fees** — Use limit orders for entries. Maker fee on Binance = 0.02% (vs 0.05% taker). Round-trip drops to 0.07%. Break-even win rate for 0.3% target drops to 60%.

The perp-scalper-pro skill targets 0.5-1.0% per trade (R-multiples of 0.5R to 2R with ATR-based stops typically 0.15-0.3%). This keeps the break-even win rate achievable.

### The fee-to-volatility ratio

A more useful metric: **fee as a percentage of average bar range**.

```
fee_ratio = round_trip_fee / avg_1m_bar_range

If avg 1m bar range = 0.1% and fee = 0.10%:
  fee_ratio = 1.0 (fees eat 100% of the average bar!)

If avg 1m bar range = 0.3% and fee = 0.10%:
  fee_ratio = 0.33 (fees eat 33% of the average bar — manageable)
```

**Rule:** Do not scalp when fee_ratio > 0.5. The math is against you. This is why the Volatility Filter (ATR percentile > 30) is mandatory — it ensures bars are big enough to overcome fees.

---

## 2. Slippage on Micro Timeframes

Slippage is the difference between your expected fill price and actual fill price. It is a function of your order size relative to order book depth.

### The 1% rule

On 1m bars, never market-order more than 1% of the visible order book depth. If the top 20 levels show 50 BTC of asks, your max market order is 0.5 BTC. Larger orders push price against you.

### Slippage estimation

```
slippage_estimate = (order_size / top_of_book_size) × tick_size × 5

Example: order 2 BTC, top of book = 5 BTC, tick = $1
  slippage = (2/5) × $1 × 5 = $2 per BTC
```

On a 0.3% scalp (BTC at $60,000 = $180 target), $2 slippage is 1.1% of the target — significant.

### The fix: use limit orders when possible

- **Entry:** Limit order at the setup trigger level. If it fills, you got maker fees (-0.02% rebate on Hyperliquid) and zero slippage.
- **Stop:** Stop-market orders always slip (they execute at market when triggered). Use stop-limit orders if your exchange supports them, but only if the stop is at a level with sufficient liquidity.
- **TPs:** Limit orders at target levels. Zero slippage.

The perp-scalper-pro skill assumes limit entries and limit TPs, with stop-market as the only slippage source.

---

## 3. Funding Rate on Scalps (Usually Irrelevant)

Funding on Binance is paid every 8 hours (00:00, 08:00, 16:00 UTC). For a scalp held 5-15 minutes, funding is almost never paid — unless the position is open exactly at a funding boundary.

### When funding matters for scalps

- **Hold across 8h boundary** — A position open from 07:55 to 08:05 UTC pays/receives funding. For BTC perp at typical 0.01% per 8h, this is $6 per BTC on a $60,000 position. On a 5 BTC position, that's $30 — small but not negligible.
- **Extreme funding** — If funding is > 0.05% per 8h (extreme long crowding), the scalp cost-benefit shifts. A long scalp held across funding pays 0.05% × position notional — can wipe out the entire trade profit.

### The fix

- **Avoid holding across funding boundaries** unless the setup is too good to pass.
- **Check funding before entry** — if funding > 0.03% per 8h and you are scalping long, the funding cost must be added to the trade cost in your expectancy calculation.

The skill's funding filter (part of the News Filter's market context check) flags extreme funding before entry.

---

## 4. Best Trading Sessions for Scalping

Crypto trades 24/7, but liquidity is not uniform. The best scalping windows:

### Tier 1: High liquidity, high opportunity

- **London open** (07:00-10:00 UTC) — European institutions come online. Volatility picks up, spreads tighten.
- **NY open** (13:00-16:00 UTC) — US institutions. Highest volume of the day.
- **London/NY overlap** (13:00-16:00 UTC, same as NY open) — the golden window for scalping.

### Tier 2: Moderate liquidity

- **Asia morning** (00:00-04:00 UTC) — Asian institutions. Lower volume than London/NY but still tradeable.
- **London afternoon** (10:00-13:00 UTC) — Wind-down before NY open.

### Tier 3: Avoid (the Time Filter blocks these)

- **Asia dead zone** (02:00-05:00 UTC) — Lowest liquidity of the day. Spreads widen, slippage increases, setups fail.
- **Friday late NY** (21:00-24:00 UTC Friday) — Weekend positioning. Lower volume, more chop.
- **Sunday open** (00:00-04:00 UTC Monday) — Low liquidity, often a gap from weekend news.

The skill's Time Filter automatically refuses signals during Tier 3 windows.

---

## 5. Asset Selection for Scalping

Not all perps are scalping-eligible. The criteria:

### Liquidity (OI > $100M)

Open interest below $100M means:
- Order book is thin → slippage is high
- Single whales can manipulate price
- Funding can be extreme and volatile

**Eligible perps (as of late 2024):** BTC, ETH, SOL, BNB, XRP, DOGE, ADA, AVAX, LINK, DOT, MATIC, and most top-20 by market cap.

### Spread (< 0.05%)

Bid-ask spread wider than 0.05% means:
- Round-trip cost is too high
- Limit orders may not fill
- Market orders slip excessively

**Rule:** Always check spread before entry. The skill's Spread Filter enforces this.

### Volatility (ATR > 0.1% of price)

ATR below 0.1% of price means:
- Bars are too small to overcome fees
- Setups are not forming
- The market is dead

**Rule:** ATR percentile > 30 (i.e., current ATR is higher than 30% of the last 90 days). The Volatility Filter enforces this.

### Funding (not extreme)

Funding > 0.05% per 8h (annualized ~55%) means longs are paying heavily. Long scalps held across funding boundaries become unprofitable.

**Rule:** Check funding before entry. If extreme, the trade cost must include expected funding.

---

## 6. Risk Profile: Why 2-3% Is Aggressive But Survivable

Standard professional risk is 1% per trade. Perp-scalper-pro uses 2-3% — aggressive but justified by the scalping context.

### Justification for higher risk

1. **Quick exits** — Scalps close in 5-15 minutes. The capital is at risk for a short time. Annualized risk is similar to 1% on swing trades.
2. **Frequent trades** — A scalper takes 5-20 trades per day. With 2% risk, the daily capital at risk is 10-40% of account — but each trade is closed quickly, so the actual drawdown risk per day is bounded by the stop losses, not the notional.
3. **High R:R with small R** — Scalp stops are tight (0.5-1.5 ATR). The dollar risk per trade is small even at 2% of account.

### The math of survivability

At 2% risk per trade with 5% daily DD limit:
- Max trades before daily stop = 5% / 2% = 2.5 consecutive losses → daily stop after 3 losses
- At 50% win rate, the probability of 3 consecutive losses = 12.5% → expected to happen roughly every 8 trading days
- At 3% risk: daily stop after 2 losses (rounded up), probability of 2 consecutive losses at 50% = 25% → every 4 trading days

**The 5% daily DD limit is the safety net.** Without it, 2-3% risk per trade is suicidal. With it, the worst-case daily outcome is bounded.

### Why not standard 1%?

At 1% risk per trade with 0.3% targets, the dollar profit per winning trade is too small to justify the screen time. Scalping at 1% risk produces:
- $500 risk per trade (on $50k account)
- $150 profit on a 0.3% win (after fees)
- Need 10+ wins per day to make a living

At 2% risk:
- $1,000 risk per trade
- $300 profit on a 0.3% win
- Need 5+ wins per day

The higher risk makes the time cost worthwhile. But it requires the discipline of the 5% daily DD limit.

---

## 7. The 1m vs 5m Decision

Both timeframes are valid for scalping. The choice depends on:

### 1m scalping

**Pros:**
- More setups per day (10-20 signals)
- Tighter stops (smaller ATR)
- Faster feedback (you know if the trade worked in 5 minutes)

**Cons:**
- Higher fee ratio (smaller bars)
- More noise (80% of 1m bars are noise)
- Requires constant attention

**Best for:** Full-time scalpers with fast execution and low-fee exchange accounts.

### 5m scalping

**Pros:**
- Better signal-to-noise ratio
- Lower fee ratio (bigger bars)
- Less screen time required
- More reliable setups

**Cons:**
- Fewer setups per day (3-8 signals)
- Wider stops (larger ATR)
- Slower feedback

**Best for:** Part-time scalpers or those who want higher-quality signals.

### The skill supports both

The perp-scalper-pro skill supports both timeframes. The setup detection, filters, and TP/SL logic are timeframe-agnostic — they use ATR-relative calculations that adapt to either 1m or 5m.

**Recommendation:** Start with 5m. Move to 1m only after you have a documented 100-trade track record on 5m with positive expectancy.

---

## Final notes

The mechanics in this file are the foundation of scalping. Without understanding fees, slippage, sessions, and asset selection, even the best setups will lose money. The next file (`references/02-setup-catalog.md`) covers the 6 specific setups that perp-scalper-pro detects and trades.
