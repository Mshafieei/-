# 04 — Risk and Position Sizing: The Math That Keeps You Alive

This file covers the mathematical core of futures trading: position sizing, the Kelly criterion, R-multiples, expectancy, drawdown, and risk of ruin. **If you read only one reference file, read this one.** Most futures traders fail not because their analysis is wrong, but because their position sizing is wrong. The math is unforgiving and the math is right.

## Table of Contents

1. The Central Principle — Risk First, Leverage Second
2. Position Sizing Formulas
3. Leverage as a Consequence, Not a Choice
4. The R-Multiple Framework
5. Expectancy and Edge
6. Kelly Criterion — Full, Fractional, and Why You Use Fractional
7. Portfolio Heat and Correlation-Adjusted Sizing
8. Stop Placement Principles
9. Scaling In and Out
10. Risk of Ruin — The Brutal Math
11. Asymmetric Risk:Reward — Why 1:1 Is a Slow Death

---

## 1. The Central Principle — Risk First, Leverage Second

The single most common mistake in futures trading: deciding leverage first, then sizing the position to fit the leverage. This is backwards. It kills accounts.

**Correct order of operations:**

1. Define your risk per trade as a percentage of account equity (typically 0.5% - 2%)
2. Define your entry and stop prices (from technical analysis)
3. Calculate position size: `size = (account × risk%) / (entry − stop) per unit`
4. Calculate required margin: `margin = size × entry / leverage`
5. Choose the leverage that gives a comfortable margin buffer (typically 2-4x the minimum required)

Leverage is the *result* of position size and margin allocation. It is not a decision variable. A trader who says "I'll use 10x" has not made a sizing decision — they have made a margin efficiency decision, which is unrelated to risk.

### Why this matters

Two traders with the same $50,000 account and the same trade idea (long BTC at $60,000, stop at $59,000) can have radically different outcomes:

- Trader A: "10x leverage, max size." Position = $500,000 / $60,000 = 8.33 BTC. Stop at $59,000 = loss of $8,333 = 16.7% of account.
- Trader B: "Risk 1%." Position = ($50,000 × 0.01) / $1,000 = 0.5 BTC. Stop at $59,000 = loss of $500 = 1% of account.

Trader A is one bad day from a 50% drawdown. Trader B can be wrong 20 times in a row before drawing down 20%. Same trade idea, radically different survivability.

---

## 2. Position Sizing Formulas

### The basic fixed-fractional formula

```
position_size = (account_equity × risk_per_trade) / (entry_price - stop_price)

For a long:
position_size = (account_equity × risk_per_trade) / (entry_price - stop_price)
                  = (account_equity × risk_per_trade) / stop_distance_in_price

For a short:
position_size = (account_equity × risk_per_trade) / (stop_price - entry_price)
```

**Worked example:**
- Account: $50,000
- Risk per trade: 1% = $500
- BTC long entry: $60,000
- Stop: $59,000
- Stop distance: $1,000
- Position size = $500 / $1,000 = 0.5 BTC
- Notional = 0.5 × $60,000 = $30,000
- Required margin (at 5x leverage) = $30,000 / 5 = $6,000

The trader holds 0.5 BTC. If price hits $59,000, they lose $500 (1%). If price hits $64,000 (target), they make $2,000 (4%) — a 4R winner.

### Risk per trade — the parameter that defines your career

| Risk per trade | Trades to ruin (10 losses in a row) | Long-term survivability |
|---|---|---|
| 0.5% | 5% drawdown | Very safe; can lose 100 in a row and still have 60% of account |
| 1% | 10% drawdown | Standard professional level |
| 2% | 20% drawdown | Aggressive; acceptable for proven systems only |
| 5% | 50% drawdown | Gambling; one bad streak ruins the year |
| 10% | Total loss | Suicide; do not do this |

**1% is the most common professional standard.** Traders running systematic strategies with high win rates sometimes push to 1.5-2%. Discretionary traders should stay at 0.5-1%.

### Why 1% and not 0.1%?

At 0.1% risk per trade, even a 100-trade winning streak produces only a 10% gain. The strategy becomes unprofitable on a time-cost basis. At 1%, the same streak produces 100%+ gains (with compounding). 1% is the sweet spot: meaningful enough to grow the account, small enough to survive a 20-trade losing streak (which most traders will experience at some point).

### Notional vs risk — the often-confused distinction

- **Notional** = position size × entry price = the total market exposure
- **Risk** = position size × stop distance = the maximum loss if stop is hit

A trader with $50k account, 1% risk, and a trade with $1,000 stop distance has a $500 risk and a notional that depends on the position size (which is 0.5 BTC, so notional is $30k). The notional is 60% of the account — which sounds scary. But the *risk* is 1%, which is safe. Confusing notional with risk is the source of much bad sizing.

---

## 3. Leverage as a Consequence, Not a Choice

Leverage is determined by:
```
leverage = position_notional / margin_allocated
```

If you have a $30,000 position and $6,000 of margin allocated, leverage is 5x. If you have $30,000 of position and $15,000 of margin allocated, leverage is 2x. **The position size is the same; only the margin efficiency changes.**

### Why leverage matters

Leverage matters because it determines your **liquidation price** — the price at which the exchange forcibly closes your position. The higher the leverage, the closer the liquidation price to your entry.

For a 1% risk trade with a stop at -1.67% (60,000 entry, 59,000 stop on BTC):
- At 1x leverage: liquidation ≈ entry × (1 - 1.0) ≈ 0 (effectively no liquidation risk)
- At 5x leverage: liquidation ≈ entry × (1 - 0.18) ≈ $49,200 (well below stop)
- At 10x leverage: liquidation ≈ entry × (1 - 0.09) ≈ $54,600 (above stop, stop will trigger first)
- At 50x leverage: liquidation ≈ entry × (1 - 0.018) ≈ $58,920 (very close to stop)
- At 100x leverage: liquidation ≈ entry × (1 - 0.009) ≈ $59,460 (above stop — liquidation triggers before stop)

### The liquidation-stop relationship

Your **stop must be hit before your liquidation price**. If they are too close (within 2x of typical mark-last spread), the exchange might trigger your liquidation before your stop fires — meaning you pay liquidation fees (typically 0.5-1.5% of notional) on top of the loss.

**Rule of thumb:** Liquidation price should be at least 2x further from entry than your stop. If your stop is at -1.67%, your liquidation price should be at -3.3% or further.

### Choosing leverage

1. Calculate position size from risk
2. Calculate minimum leverage required to fit position in your account (margin = notional / leverage; if you don't have enough margin, you need more leverage)
3. Add a buffer: aim for liquidation price 2x+ beyond your stop
4. Use isolated margin so the rest of your account is protected if the position blows through the stop

If you cannot achieve the buffer with available leverage, **reduce position size**, not increase leverage. The math is the math.

---

## 4. The R-Multiple Framework

The R-multiple is the unit of account for trade outcomes. It expresses profit or loss as a multiple of the initial risk.

### Definition

```
R = (exit_price - entry_price) / (entry_price - stop_price)   [for a long]
R = (entry_price - exit_price) / (stop_price - entry_price)   [for a short]

Where R = 1 means you made your risk amount
      R = -1 means you lost your risk amount (stop hit)
      R = 3 means you made 3x your risk (a great trade)
```

### Why R-multiples matter

Comparing trades in dollar terms is misleading because position sizes vary. A $500 profit on a $500 risk is a 1R win. A $500 profit on a $5,000 risk is a 0.1R win — barely a profit at all. The R-multiple normalizes for sizing.

### The R-distribution

Over a series of trades, plot the R-multiples. The shape of this distribution tells you everything about your edge:

- **Mean R > 0** — you have an edge (positive expectancy)
- **Mean R = 0** — no edge (you are paying fees to break even)
- **Mean R < 0** — negative edge (you should stop trading)

The standard distribution shows:
- A large cluster at R = -1 (stop hits)
- A smaller cluster at R = 1 to 3 (winners)
- A few outliers at R = 5+ (big winners that define the year)

### The Kelly-breathing expectancy

A typical profitable discretionary trader has:
- Win rate: 40-50%
- Average winner: 2-3R
- Average loser: -1R
- Expectancy: 0.3-0.6R per trade

At 0.4R expectancy per trade and 100 trades per year, that is 40R per year. With 1% risk per trade, that is 40% account growth per year — a strong year.

If your expectancy is negative, the size of your edge is irrelevant — you will lose money. Fix the expectancy first (better setups, better invalidations) before worrying about sizing.

---

## 5. Expectancy and Edge

Expectancy is the average R-multiple per trade. It is the single most important number in trading.

### The formula

```
Expectancy = (win_rate × average_winner_R) - (loss_rate × average_loser_R)

Where win_rate + loss_rate = 1
      average_loser_R is typically -1 (assuming stops are hit cleanly)
```

### Worked example

- Win rate: 45%
- Average winner: 2.5R
- Average loser: -1R
- Expectancy = (0.45 × 2.5) - (0.55 × 1) = 1.125 - 0.55 = 0.575R

A trader with this expectancy, taking 200 trades per year at 1% risk, expects to make 200 × 0.575 × 1% = 115% per year (before compounding). Realistically, with drawdowns and bad streaks, net returns are lower — but the math says the system is profitable.

### The four quadrants of trading

| Win rate | Payoff (avg win / avg loss) | Strategy type |
|---|---|---|
| High (60%+) | Low (1:1 or less) | Scalping / market making |
| Medium (40-50%) | Medium (1.5:1 to 3:1) | Swing trading (most common) |
| Low (30-40%) | High (3:1+) | Trend following |
| Very low (20%) | Very high (10:1+) | Asymmetric / black-swan hunting |

There is no "best" win rate. The question is whether your expectancy is positive given your win rate and payoff. A 30% win rate trader with 4:1 payoff has expectancy of (0.3 × 4) - (0.7 × 1) = 0.5R per trade — profitable. A 60% win rate trader with 0.5:1 payoff has expectancy of (0.6 × 0.5) - (0.4 × 1) = -0.1R — unprofitable despite the high win rate.

### The "high win rate" trap

Traders naturally prefer high win rates — losing feels bad. But a high win rate with a poor payoff can be negative-expectancy. Many "winning" strategies that worked for years (Grid trading, martingale, etc.) have high win rates but catastrophic tail losses that wipe out years of gains in a single event. **Win rate is not the goal. Expectancy is the goal.**

---

## 6. Kelly Criterion — Full, Fractional, and Why You Use Fractional

The Kelly criterion calculates the optimal position size for long-run growth given a known edge. It is theoretically beautiful and practically dangerous.

### The formula

```
Kelly_fraction = win_rate - (loss_rate / payoff_ratio)

Where:
  win_rate = probability of winning
  loss_rate = 1 - win_rate
  payoff_ratio = average_win / average_loss
```

### Worked example

- Win rate: 45%
- Average win: $1,250
- Average loss: $500
- Payoff ratio: 2.5
- Kelly = 0.45 - (0.55 / 2.5) = 0.45 - 0.22 = 0.23 = 23%

Full Kelly says: bet 23% of your account on each trade. This maximizes long-run geometric growth.

### Why you never use full Kelly

Full Kelly is mathematically optimal *for the long run* given known edge. In practice:

1. **Your edge is not known with certainty.** You are estimating win rate and payoff from a finite sample. If your true win rate is 40% (not 45%), Kelly says bet 4% — but you are betting 23%. Disaster.
2. **Markets are fat-tailed.** The Kelly formula assumes a normal-ish distribution of outcomes. Real markets have fat tails — single outlier losses can wipe out years of optimal betting.
3. **Psychologically, full Kelly drawdowns are unbearable.** A 50% drawdown is statistically normal under full Kelly. Most traders cannot continue executing through a 50% drawdown — they abandon the strategy at the bottom.

### Fractional Kelly

The standard practice is **half Kelly** or **quarter Kelly** — bet half or a quarter of the Kelly fraction. This:
- Reduces drawdowns dramatically (50% Kelly has roughly 25% of full Kelly's drawdown)
- Sacrifices only a small amount of growth (50% Kelly has roughly 75% of full Kelly's growth rate)
- Provides a margin of safety against estimation error in your edge

For crypto futures specifically, **quarter Kelly** is more appropriate due to fat tails and parameter uncertainty. If your edge calculation says 23% Kelly, bet 5-6%.

### The anti-Kelly case for beginners

For traders who have not yet established a multi-hundred-trade sample of documented results, **Kelly is dangerous to even calculate**. The estimation error dwarfs the answer. Use fixed-fractional (1% risk per trade) until you have 200+ documented trades. Then calculate Kelly from your actual stats. Until then, you do not have an edge to bet on.

### When Kelly says "bet zero or negative"

If Kelly calculates to ≤ 0, you do not have an edge. Stop trading. Refine your setup. Kelly is your truth-teller: it tells you when your "system" is actually profitable versus when you are fooling yourself with hindsight.

---

## 7. Portfolio Heat and Correlation-Adjusted Sizing

When you have multiple open positions, the *total* risk matters as much as the per-trade risk.

### Portfolio heat

Portfolio heat = sum of all open position risks, expressed as a percentage of account.

If you have 3 open positions each risking 1%, your portfolio heat is 3%. If a correlated market event causes all three stops to hit on the same day, you lose 3% in one session — survivable but painful.

**Standard guideline:** portfolio heat should not exceed 5-6% of account at any time. If you are at 5% heat, do not add new positions until one closes.

### Correlation-aware sizing

The 5-6% guideline assumes positions are uncorrelated. If your three positions are BTC perp long, ETH perp long, and SOL perp long, they are *highly correlated* — a single bearish event will hit all three. Your effective portfolio heat in a correlated crash is not 3% but closer to 6-9% (because all three stop-loss zones will likely be hit in the same move, often with slippage beyond the stop).

**Correlation-adjusted rule:** Treat highly correlated positions as a single position for sizing purposes. Three correlated longs at 1% each = treat as a single 3% position, which is above the standard 1% guideline. Reduce each to 0.33%, or take only one position.

### The BTC-ETH-altcoin correlation trap

In crypto, BTC, ETH, and most altcoins are highly correlated (0.7-0.9 correlation coefficient in normal markets, rising to 0.95+ in crashes). "Diversification" by holding 5 different perp longs is not diversification — it is 5x exposure to the same risk factor.

True diversification in crypto requires:
- Long BTC perp + short ETH perp (a relative value trade, not directional)
- Long spot + short perp (basis trade, no directional exposure)
- Long crypto + short a traditional asset (cross-asset hedge)

If you are holding directional positions in multiple correlated assets, you are not diversified. You are concentrated.

---

## 8. Stop Placement Principles

The stop is where the thesis is wrong. It is not a "pain tolerance" level. It is not a "round number near where I think price might bounce." It is the price at which your thesis is invalidated.

### Where to place stops

- **Beyond the OB / FVG / structural level** — If your long thesis is "OB at $59,500 will hold," your stop is at $59,400 (a clear close below the OB, accounting for wicks).
- **Beyond the recent swing** — If your thesis is "the uptrend continues after this pullback," your stop is below the prior swing low.
- **At the structural invalidation** — If your thesis is "the MSS is valid," your stop is below the MSS low.

### Where NOT to place stops

- **At obvious round numbers** ($60,000, $50,000) — Stops cluster here, get hunted
- **Just beyond recent swing high/low** — Stops cluster here too, get hunted
- **At "affordable" loss levels** — A stop that loses $300 because $300 is what you can afford to lose has no thesis. It is gambling.

### Stop size and risk per trade

If your structural stop is 5% away and you want to risk 1%, your position size is small. If your structural stop is 0.5% away and you want to risk 1%, your position size is large. Both are valid. The point is: **stop placement determines thesis validity; position size determines risk. They are independent variables.**

Do not widen your stop to "fit" a larger position. If the structural stop is at 0.5%, your position is large but risk is still 1%. If you widen the stop to 2% to make the position smaller, you have *also* changed your thesis (you are now willing to lose 2% on a thesis that invalidated at 0.5%).

### The trailing stop

A trailing stop moves with price in the direction of profit, never against. Two common methods:

- **Structure-based trailing** — As price makes a new HH (in an uptrend), move stop to just below the prior HL.
- **ATR-based trailing** — Stop = current price - (ATR × multiplier). Common multiplier: 2-3x ATR.

Trailing stops are how you let winners run. Without them, traders tend to take profit too early ("I'm up 2R, let me lock it in") and leave 5R on the table.

---

## 9. Scaling In and Out

Scaling is the practice of entering or exiting a position in multiple pieces rather than all at once.

### Scaling in

- **Pros** — Improves average entry price; reduces timing risk
- **Cons** — Increases complexity; can lead to "averaging down" (a catastrophic mistake, see `references/07-catastrophic-mistakes.md`)

**Valid scaling in:** Pre-planned. Example: "I will deploy 50% of my position at the OB retest, and 50% more if price retraces further to the FVG below." Both entries are part of the original thesis, with the same stop and target.

**Invalid scaling in (averaging down):** Reactive. "Price went against me, I'll add more to bring my average down." This is doubling down on a losing thesis. Forbidden.

### Scaling out

- **Pros** — Locks in profit at multiple levels; reduces the psychological pressure of a single all-or-nothing exit
- **Cons** — Reduces average exit price; if the trade continues in your favor, you have less size

**Standard scaling out:** Take 1/3 at 1R, 1/3 at 2R, 1/3 at 3R or trailing. This locks in 1R profit early (psychologically satisfying) while keeping size for bigger moves.

**Alternative:** Take 100% at the structural target (e.g., next key level). Simpler, no scaling decisions to make during the trade.

### Breakeven management

Moving stop to breakeven (entry price) once the trade is in profit. Eliminates the risk of losing on a winning trade.

**Pros:** Psychological comfort; guarantees no loss on the trade.
**Cons:** Often causes you to be stopped out of trades that would have eventually worked. The market frequently retests the entry before continuing.

**Best practice:** Do not move stop to breakeven until the trade has reached 1R. Before 1R, the trade is still in the "proving" phase; breakeven stop is premature.

---

## 10. Risk of Ruin — The Brutal Math

Risk of ruin is the probability that a series of losses will draw the account down to a point where trading becomes impossible (typically defined as 50% drawdown or 90% drawdown).

### The simple formula (equal wins/losses)

```
Risk_of_ruin = ((1 - edge) / (1 + edge))^N

Where:
  edge = win_rate × payoff_ratio - loss_rate (i.e., expectancy per trade in R)
  N = number of "units" of risk in your account = (1 / risk_per_trade)
```

### Worked example

- Risk per trade: 1% (N = 100)
- Win rate: 45%
- Payoff: 2.5
- Edge = (0.45 × 2.5) - 0.55 = 0.575
- Risk of ruin = ((1 - 0.575) / (1 + 0.575))^100 = (0.27)^100 ≈ 0

The trader with positive expectancy and 1% risk per trade has effectively zero risk of ruin over any reasonable horizon.

### Compare with the gambler

- Risk per trade: 10% (N = 10)
- Win rate: 45%
- Payoff: 2.5
- Edge = 0.575 (same)
- Risk of ruin = (0.27)^10 = 0.0000021

Even at 10% risk per trade with positive expectancy, risk of ruin is low *if the expectancy holds*. The problem: at 10% risk per trade, a 5-trade losing streak produces a 50% drawdown. The trader typically abandons the strategy (or their exchange liquidates them) before the expectancy can play out. **The mathematical risk of ruin understates the practical risk of ruin.**

### Monte Carlo reality

The formula assumes edge is known and constant. In practice, edge is estimated and varying. The actual risk of ruin is higher than the formula says. The bundled `scripts/risk_of_ruin.py` runs Monte Carlo simulations that account for parameter uncertainty and produce more honest estimates.

### The "drawdown tolerance" question

The real question is not "what is my risk of ruin" but "what drawdown can I tolerate psychologically before abandoning my strategy." Most traders overestimate this. They say "I can handle a 30% drawdown" but abandon after 15%. The journal is where you discover your true tolerance.

**Practical guidance:** Set max drawdown limit at 20%. If you hit 20%, stop trading for a week. Re-evaluate. The market will be here when you come back.

---

## 11. Asymmetric Risk:Reward — Why 1:1 Is a Slow Death

The 1:1 risk:reward ratio (risk $1 to make $1) is a slow death for most traders because fees and slippage turn the math negative.

### The fee drag

Round-trip taker fees on Binance are ~0.10% (0.05% per side). On a trade with 1% stop and 1% target:
- Win: +1% - 0.10% fees = +0.90% net
- Loss: -1% - 0.10% fees = -1.10% net

A 50% win rate (which is what 1:1 R:R requires to break even before fees) produces:
- Expected value per trade = (0.5 × 0.90) + (0.5 × -1.10) = 0.45 - 0.55 = -0.10%

Negative expectancy. A 50% win rate at 1:1 R:R loses money over time due to fees. To break even at 1:1, you need 55% win rate (most traders cannot sustain this).

### The asymmetric fix

Aim for asymmetric R:R — risk 1 to make 2 or more. This shifts the math:

- Win: +2% - 0.10% = +1.90% net
- Loss: -1% - 0.10% = -1.10% net
- Breakeven win rate: 1.10 / (1.90 + 1.10) = 36.7%

A trader who can win 40% of the time with 1:2 R:R has positive expectancy. Most traders can sustain 40% win rate; few can sustain 55%.

### The "let winners run" principle

The simplest way to achieve asymmetric R:R is to let winners run to the next key level, while cutting losers at the structural invalidation. This naturally produces 2:1, 3:1, or even 5:1 R:R trades without needing to be "right" about predicting targets.

The psychological challenge: holding a winner is harder than cutting a loser. The urge to "lock in profit" before the trade reaches target is overwhelming. This is where the trailing stop and the journal help — the journal shows you the cost of premature profit-taking over time, and the trailing stop automates the discipline.

---

## Final notes

The math in this file is the foundation of every surviving futures trader's career. Internalize it. Run `scripts/position_sizer.py` before every trade. Run `scripts/kelly_calculator.py` on your trade history quarterly. Run `scripts/risk_of_ruin.py` whenever you consider increasing risk per trade.

The market does not care about your feelings. The math does not care about your feelings. The math is right. Respect the math.

The next file (`references/05-trading-psychology.md`) covers the harder problem: how to actually execute this math when you are tilted, when you are losing, when the trade you should not have taken is the trade you most want to take. The math is necessary but not sufficient. Psychology is where the math goes to die.
