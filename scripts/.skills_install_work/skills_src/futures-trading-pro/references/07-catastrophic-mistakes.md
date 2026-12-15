# 07 — The Catastrophic Mistakes Catalog

This is the signature file of the skill. It is an A-Z catalog of every fatal error a futures trader can make. **This is the file you read after a loss, not before a trade.**

Each entry has the same five-part structure:
1. **What it is** — the precise definition
2. **Why it happens** — the psychological or structural driver
3. **The mathematical consequence** — what it does to your account over time
4. **Diagnostic signature** — how to detect it in your own journal
5. **The remedy** — the specific intervention

Read this file end-to-end once. Then come back to specific entries when you have made the mistake. You will make several of these. Every futures trader does. The difference between traders who survive and traders who blow up is not whether they make these mistakes — it is whether they recognize them and stop repeating them.

---

## Mistake #1 — Leverage-First Sizing

**What it is:** Deciding position size from a leverage target ("I'll use 20x") rather than from a risk target ("I'll risk 1% if my stop hits"). The trader thinks about leverage as the decision variable; sizing falls out of it.

**Why it happens:** Leverage is the visible, exciting knob on a futures exchange UI. Risk is invisible and boring. Leverage feels like a control; risk feels like a constraint. The trader reaches for the exciting knob.

**The mathematical consequence:** At 20x leverage on BTC, a 5% adverse move = 100% loss (liquidation). A 1% adverse move = 20% of margin. Even a 0.5% adverse wick = 10% of margin. The trader has no room for normal market noise. They get stopped out or liquidated on what would be, for a properly-sized position, a non-event.

**Diagnostic signature:** Review your journal. For each trade, compute (stop distance in %) × (leverage used). If the product is consistently above 5% of margin, you are leverage-first sizing. If you cannot reduce leverage without "feeling like the trade is too small," you are leverage-first sizing.

**The remedy:** Before entering any trade, write down: "I am risking $X (Y% of account) if my stop at $Z hits." Leverage is whatever falls out of the math. Use `scripts/position_sizer.py` to enforce this. If you cannot articulate the dollar risk, you cannot enter.

---

## Mistake #2 — No Stop Loss

**What it is:** Entering a position without a defined stop-loss order, or with a stop-loss order that is "mental" (not actually placed on the exchange).

**Why it happens:**
- "I'll just hold and see" — denial that the trade can go against you
- "Stops get hunted" — misunderstanding of liquidation mechanics (see `references/01-market-structure.md` §10)
- "I'll exit when I see what happens" — illusion that you can read the market in real time better than you can pre-commit
- Cost-cutting on stop-loss fees — refusal to pay the taker fee for the stop order

**The mathematical consequence:** Without a stop, the loss on a bad trade is theoretically unbounded. In practice, the position is closed at the liquidation price (catastrophic loss of margin + liquidation fees), or the trader exits manually at a much worse level than the original stop would have been (typically 2-3x worse due to emotional delay).

**Diagnostic signature:** Your journal shows trades where the loss exceeded the planned risk by 2x or more. Or your journal has no "stop price" field for some trades.

**The remedy:** Every trade must have a stop-loss order placed on the exchange at the moment of entry. Not after entry. Not "if it goes against me." At entry. If you cannot define the stop, you cannot enter. Use the OCO (One-Cancels-Other) order type if your exchange supports it, so the stop is paired with your take-profit.

---

## Mistake #3 — Averaging Down on Losers

**What it is:** Adding to a position that has moved against you, in order to "bring the average down" and reduce the break-even price.

**Why it happens:**
- "I'm right, the market is just early" — denial that the thesis might be wrong
- "If I add here, I only need a small bounce to break even" — the seductive math of averaging down
- "I have more capital, I should deploy it" — capital-driven rather than thesis-driven trading
- Revenge against the market — wanting to "win" the trade

**The mathematical consequence:** Averaging down doubles your risk on a losing trade. If the original thesis was wrong (which is the most likely reason the position is losing), you have now doubled the size of a wrong bet. The break-even moves closer to current price, but the loss if the trade continues against you is now 2x the original. Most catastrophic account blow-ups involve averaging down on at least one position.

**Diagnostic signature:** Your journal shows trades where you added to a position after the entry price moved adversely. The break-even price after the add is closer to current price than the original entry. The final loss on the trade is > 2R.

**The remedy:** Pre-commit to *never* averaging down on losers. Write this rule on a sticky note on your monitor. If you find yourself wanting to add to a loser, recognize this as the tilt cascade (`references/05-trading-psychology.md` §1) and enforce the 24-hour rule.

The valid form of scaling in: pre-planned, where you allocate the full position size at entry but execute it in multiple pieces at multiple levels (e.g., "50% here, 50% on a retest lower"). This is different from averaging down — the position size is fixed in advance, and the additions are at *better* prices, not worse.

---

## Mistake #4 — Moving the Stop

**What it is:** Moving the stop-loss order further away from entry after the position has moved adversely, in order to "give it more room."

**Why it happens:**
- "It just needs a little more room" — denial that the thesis is wrong
- Fear of taking the loss — the loss is not yet realized, moving the stop keeps the option open
- Sunk cost fallacy — "I've already waited this long"

**The mathematical consequence:** Every time you move the stop, you increase the risk on the trade. A trade that started at 1R risk becomes 1.5R, then 2R, then 3R. The final loss is often 3-5x the original risk.

**Diagnostic signature:** Your journal shows the stop price for a trade changing during the trade. The final stop is further from entry than the original stop.

**The remedy:** The stop is placed at entry and not moved — except in the direction of profit (trailing). Write this rule down. Enforce it. If you find yourself wanting to move the stop, recognize this as the tilt cascade and enforce the 24-hour rule.

The valid form of stop movement: trailing the stop in the direction of profit (e.g., moving the stop to breakeven after the trade reaches 1R, or trailing it below each new higher low in an uptrend). This is risk *reduction*, not risk *expansion*.

---

## Mistake #5 — Cutting Winners Early

**What it is:** Closing a winning position before it reaches the target, typically at a small profit, because the position "feels heavy" or you want to "lock in" the gain.

**Why it happens:**
- Fear of giving back the profit — the open profit feels fragile
- "I'll re-enter if it continues" — illusion that you can re-enter at a similar price
- Lack of conviction in the original thesis — closing the position because you are not sure why you are in it
- Impatience — wanting to be done with the trade

**The mathematical consequence:** Cutting winners early destroys the asymmetric R:R that makes trading profitable. If you cut winners at 1R but let losers run to -1R (because you moved the stop), your expectancy is 0 (or negative with fees). The math:
- Win rate: 50%
- Average win: 1R (cut early)
- Average loss: -1R (or worse, if stops are moved)
- Expectancy: 0R per trade (break-even before fees, losing after)

**Diagnostic signature:** Your journal shows winning trades closing well before the planned target. The average winning R-multiple is < 1.5R.

**The remedy:** Use trailing stops to let winners run. The trailing stop automates the discipline — you cannot "lock in" profit prematurely because the stop is doing the management for you. Specify in your trade plan: "I will close this position only at the target, or at the trailing stop, whichever comes first." Pre-commit.

---

## Mistake #6 — Funding Rate Blindness

**What it is:** Holding a position across funding intervals without considering the funding payment, or interpreting funding as a directional signal without context.

**Why it happens:**
- The funding payment is small per interval (~0.01% on Binance) and feels negligible
- Most exchange UIs show post-funding PnL, so the trader does not see the deduction as a discrete event
- Funding rates are not visually prominent on most chart platforms

**The mathematical consequence:** A multi-day position can accumulate funding payments equal to 20-50% of the price move. A "winning" trade with 5% price gain can produce a 0% net PnL after funding costs. Over many trades, funding drag compounds.

**Diagnostic signature:** Your journal does not have a "funding paid/received" field. Or: your gross PnL (entry-to-exit price × size) does not match your net PnL (what the exchange says you made).

**The remedy:** Always include funding in trade planning. For positions held > 8 hours, calculate the expected funding cost. Include "funding paid" as a field in your journal. Use `scripts/funding_analyzer.py` to monitor funding rates before entering overnight positions. If funding is extreme (> ±33% annualized), consider whether the position is on the right side of the overcrowding.

---

## Mistake #7 — Liquidation Cascade Ignorance

**What it is:** Placing a stop-loss order at an obvious price level (recent swing low, round number) where many other traders have their stops, ensuring your stop will be hit by a sweep.

**Why it happens:** Obvious levels are obvious. The trader puts the stop "just below the recent low" because that is where the thesis is invalidated. They do not realize that every other trader has the same stop placement.

**The mathematical consequence:** When price approaches the obvious level, the liquidation engine and the stop orders cascade through it, producing a sharp wick that takes your stop with significant slippage. Your stop at $59,000 fills at $58,700 — a 0.5% additional loss on top of the planned loss.

**Diagnostic signature:** Your journal shows stops filled at prices significantly worse than the stop level. The wick at the stop level is sharp and reversed quickly.

**The remedy:** Place stops *beyond* obvious levels, at structural invalidations rather than at obvious round numbers or recent swing extremes. Account for the typical sweep depth (often 0.2-0.5% beyond the obvious level) when setting the stop.

---

## Mistake #8 — Correlated Positions

**What it is:** Holding multiple positions in correlated assets (e.g., long BTC, long ETH, long SOL) and treating them as separate risk units.

**Why it happens:**
- Each position is sized correctly in isolation (1% risk each)
- The trader does not realize that the positions are highly correlated
- Diversification feels prudent — "I am not putting all my eggs in one basket"

**The mathematical consequence:** In a correlated adverse move (a market-wide crypto dump), all positions stop out simultaneously. Effective portfolio heat is 3-5% (sum of correlated risks), not 1%. The 5% max drawdown rule is breached in a single session.

**Diagnostic signature:** Your journal shows multiple positions stopping out on the same day. The losses are correlated — they all happened during the same market move.

**The remedy:** Treat correlated positions as a single position for sizing purposes. If you want to hold 3 long positions in correlated crypto assets, size each at 0.33% risk (so total correlated risk = 1%). Or take only one position. See `references/04-risk-and-position-sizing.md` §7.

---

## Mistake #9 — Exchange Risk Concentration

**What it is:** Holding significant capital or significant open positions on a single exchange, without considering the exchange's solvency or operational risk.

**Why it happens:**
- Convenience — one account, one UI, one API key
- Lower fees / VIP tiers for higher volume
- Trust in major exchanges ("Binance is too big to fail")

**The mathematical consequence:** In the event of an exchange hack, insolvency (e.g., FTX in November 2022), or operational failure (e.g., prolonged outage during high volatility), the trader loses access to their capital and their positions. Forced closures at unfavorable prices, complete loss of deposited funds in the worst case.

**Diagnostic signature:** Your journal does not have an "exchange" field, or shows 90%+ of capital on one exchange.

**The remedy:** Diversify across at least 2-3 exchanges. Do not keep more than 50% of trading capital on any single venue. Withdraw profits regularly. Consider self-custody for long-term holdings (do not leave spot holdings on an exchange if you are not actively trading them).

---

## Mistake #10 — Withdrawal Neglect

**What it is:** Leaving profits on the exchange, treating the exchange as a bank. Building up account equity over months or years without withdrawing.

**Why it happens:**
- Convenience — capital is ready to deploy
- Fear of missing the next trade if capital is on a self-custody wallet
- Neglect — "I'll withdraw when I hit $X"

**The mathematical consequence:** In the event of an exchange failure, all unrealized profits are lost. Months or years of trading gains wiped out by an event unrelated to your trading skill.

**Diagnostic signature:** Your account equity has grown > 30% from initial deposit, and you have not withdrawn any profits in the past 3 months.

**The remedy:** Establish a withdrawal rule. Example: "Withdraw 50% of monthly profits to self-custody." Treat the exchange as a transactional venue, not a savings account. The capital you need for trading stays on the exchange; the profits you have earned do not.

---

## Mistake #11 — Identity Attached to Position

**What it is:** Believing that being long (or short) is part of your identity. "I am a bull" or "I am a bear." Taking a position counter to your identity feels like betrayal.

**Why it happens:**
- Tribal identity in crypto communities (Bitcoin maximalists, ETH bulls, etc.)
- Social media reinforcement — your followers expect you to be bullish
- Ego investment — being "right" about the long-term direction feels like being smart

**The mathematical consequence:** The trader refuses to take counter-trend trades even when the setup is clearly there. They refuse to close losing longs because "the long-term thesis is intact." They miss the entire bear market because they cannot bring themselves to be short.

**Diagnostic signature:** Your journal shows you have not taken a counter-trend trade in the past 20 trades. You find yourself arguing with the market in your journal ("The market is wrong").

**The remedy:** You are a person who trades. You are not a bull or a bear. Your job is to read the market and deploy capital accordingly. Sometimes that means long, sometimes short, sometimes cash. Identity is for your personal life, not your trading.

---

## Mistake #12 — Drawdown Denial

**What it is:** Refusing to acknowledge the severity of a drawdown, continuing to trade normally when the account is in a danger zone (> 15-20% drawdown).

**Why it happens:**
- "It's just a normal variance" — denial that the system might be broken
- "I'll trade my way out of it" — the gambler's fallacy
- Shame — admitting the drawdown forces admitting mistakes
- Hope — "the next trade will turn it around"

**The mathematical consequence:** Drawdowns compound non-linearly. A 20% drawdown requires 25% to recover. A 30% drawdown requires 43%. A 50% drawdown requires 100%. Continuing to trade normally through a deep drawdown typically produces a deeper drawdown, not a recovery.

**Diagnostic signature:** Your account is down > 15% from recent peak, and you have not changed your trading behavior. You are still trading at full size, still taking every setup.

**The remedy:** The 20% max-drawdown circuit breaker (`references/05-trading-psychology.md` §6). At 20% drawdown, stop trading for 7 days. Re-evaluate. Return at quarter size.

---

## Mistake #13 — Strategy-Hopping

**What it is:** Abandoning a strategy after a normal drawdown and switching to a new strategy, hoping the new strategy will not have drawdowns.

**Why it happens:**
- Discomfort with drawdown (see Mistake #12)
- The grass is always greener — every other strategy looks profitable in backtest
- Lack of conviction in the original strategy (because the backtest was insufficient)
- Social media — seeing other traders' "winning" strategies

**The mathematical consequence:** The trader exits the original strategy at its drawdown low, just before it would have recovered. They enter the new strategy at its peak, just before its drawdown. They experience the worst of both — losing on the original strategy's drawdown, then losing on the new strategy's drawdown — without experiencing the recovery of either.

**Diagnostic signature:** Your journal shows 3+ strategy changes in the past 12 months. You have not traded any single strategy for more than 6 months.

**The remedy:** Pre-commit to a strategy for at least 100 trades (or 6 months, whichever is longer) before evaluating. Document the strategy's expected drawdown profile in advance. When the drawdown happens (and it will), compare it to the expected profile. If it is within expected bounds, continue. If it is significantly worse, investigate the cause — but do not abandon the strategy.

---

## Mistake #14 — Revenge Trading

**What it is:** Entering a trade immediately after a loss, typically with larger size, in an attempt to "make it back."

**Why it happens:** See `references/05-trading-psychology.md` §3. The revenge cascade is the #1 cause of single-day account blow-ups.

**The mathematical consequence:** Revenge trades have no edge — they are emotionally driven, not setup-driven. They lose at the base rate (negative expectancy). Worse, they are typically oversized, so the losses are amplified. A 1R loss becomes a 3R revenge loss, becomes a 5R escalated revenge loss, etc.

**Diagnostic signature:** Your journal shows trades entered within 30 minutes of a prior loss, with size larger than the prior trade. The entries lack the standard setup documentation (no thesis, no invalidation, no checklist).

**The remedy:** The 24-hour rule. Close all positions, no charts for 24 hours, journal the trigger, return at half size.

---

## Mistake #15 — FOMO Entries

**What it is:** Entering a trade after the move has already happened, because price is running and you cannot bear to be left behind.

**Why it happens:** See `references/05-trading-psychology.md` §2. The urge to "be in the move" overcomes the discipline to wait for a setup.

**The mathematical consequence:** FOMO entries typically happen at local tops, after the early buyers have taken profit. The trade immediately moves against the FOMO buyer. Without a defined invalidation, the position is held through the reversal, becoming a "hold and hope" loser.

**Diagnostic signature:** Your journal shows entries that occurred 5-30 minutes after a sharp price move, with no setup documentation. The entry price is significantly extended from the prior bar.

**The remedy:** The FOMO refusal protocol (`references/05-trading-psychology.md` §2). Acknowledge the FOMO, look at the chart coldly, set an alert at a valid entry level, walk away.

---

## Mistake #16 — No Journal

**What it is:** Trading without keeping a structured journal of every trade.

**Why it happens:**
- "I'll remember" — overconfidence in memory
- Time — journaling feels like overhead
- Pain — reviewing losses is uncomfortable
- Lack of a template — not knowing what to journal

**The mathematical consequence:** Without a journal, you cannot learn from your trades. You repeat the same mistakes because you do not recognize them. You cannot calculate your expectancy, your win rate, your R-distribution. You are flying blind. Every "lesson" you think you learned is a story your memory tells you, not a fact.

**Diagnostic signature:** You do not have a journal. Or your journal has missing trades. Or your journal has incomplete fields (no R-multiple, no setup type, no mistakes).

**The remedy:** Use the Trader's Journal Schema (`references/08-decision-frameworks.md` §4). Use `scripts/journal_validator.py` to enforce the schema. Journal every trade immediately after closing it — not "later," now. Make journaling a non-negotiable part of your process.

---

## Mistake #17 — Overtrading

**What it is:** Taking more trades than your strategy warrants, often because you have not had a winner recently and feel the need to "make something happen."

**Why it happens:**
- Action addiction — trading is exciting; sitting on hands is boring
- "I haven't caught a winner today" — gamblers' fallacy
- Lack of pre-defined setup criteria — every chart looks tradable
- Recreational trading — treating the market as entertainment

**The mathematical consequence:** Overtrading multiplies your fee drag. Every round-trip costs ~0.10% in fees. At 10 trades per day, that is 1% per day in fees = 365% per year (more than the account). Overtrading is the slow bleed that kills many accounts.

**Diagnostic signature:** Your journal shows > 5 trades per day on a regular basis. Many trades lack a clear setup rationale. Your win rate is lower on high-trade-count days than on low-trade-count days (overtrading correlates with lower-quality setups).

**The remedy:** Set a maximum number of trades per day (e.g., 3 for swing traders, 5 for day traders). Once hit, stop trading. Pre-define your setup criteria — if a chart does not meet the criteria, it is not a trade.

---

## Mistake #18 — Trading Without a Catalyst Filter

**What it is:** Trading through scheduled macro catalysts (CPI, FOMC, etc.) without reducing position size or pausing.

**Why it happens:**
- "I have my stop, I am protected" — underestimating slippage in fast markets
- Not knowing the calendar — ignorance of scheduled events
- Conviction bias — "my trade is right, the catalyst does not matter"

**The mathematical consequence:** Macro catalysts produce 2-5% moves in seconds. Stops fill with massive slippage (often 1-2% beyond the stop level). A 1R planned loss becomes a 2-3R actual loss. Multiple positions can be hit simultaneously.

**Diagnostic signature:** Your journal shows large losses occurring on days of CPI prints, FOMC meetings, or other scheduled macro events. The losses exceed the planned risk by 1.5x or more.

**The remedy:** Maintain a catalyst calendar. The Daily Market Briefing (`references/08-decision-frameworks.md` §3) includes this. Before any scheduled catalyst, either close positions or reduce size to 50%. Do not enter new positions in the 30 minutes before a print.

---

## Mistake #19 — Trading Illiquid Altcoins with Leverage

**What it is:** Opening leveraged perp positions on small-cap altcoins with low OI and thin order books.

**Why it happens:**
- The "100x" allure — small price moves produce large percentage gains
- Pump-and-dump appeal — "I'll catch the next 100% altcoin season"
- Social media — influencers shilling the next "10x altcoin"

**The mathematical consequence:** Illiquid altcoin perps have:
- High slippage (1-5% on moderate orders)
- Easy manipulation by single whales (price can be pushed to your liquidation price)
- Funding rate extremes (often ±100%+ annualized)
- Wider bid-ask spreads

The "100% gain" you are chasing often becomes a 50%+ loss due to slippage, funding, and a single whale's liquidation cascade.

**Diagnostic signature:** Your journal shows trades on perps with < $50M OI. Losses are disproportionate to the size of the move (slippage-dominated).

**The remedy:** Trade only liquid perps (BTC, ETH, top 10 alts with > $500M OI) unless you have a specific edge on an illiquid ticker and have verified your position size is < 1% of OI. Limit altcoin perp trading to capital you can afford to lose entirely.

---

## Mistake #20 — Trading on Tips and Calls

**What it is:** Entering trades based on tips from social media, friends, or signal groups, without independent analysis.

**Why it happens:**
- Laziness — independent analysis is hard work
- Trust — "this person has been right before"
- FOMO — "everyone is making money on this, I should join"
- Lack of confidence — doubting your own analysis, deferring to others

**The mathematical consequence:** Tip-based trades have no defined thesis and no defined invalidation. They are held based on the source's reputation, not on the market's behavior. They typically lose because:
- By the time the tip reaches you, the move is over
- The source is often wrong (no one has a 90% win rate)
- You have no edge — you are trading against people who got the tip earlier

**Diagnostic signature:** Your journal shows trades entered without a documented thesis, attributed to "tip from X" or "signal from Y."

**The remedy:** Only trade setups you have analyzed yourself. If you hear a tip, do your own analysis before entering. If you cannot articulate the thesis in your own words, do not enter. The tip might be the catalyst to look at a chart, but the chart must give the signal.

---

## Mistake #21 — Inadequate Capitalization

**What it is:** Trading with too little capital, such that position sizing constraints (1% risk on $1,000 = $10 risk) make it impossible to take meaningful positions, leading to over-leverage to compensate.

**Why it happens:**
- "I'll grow a small account into a big one" — the allure of the parabolic return
- Underestimating the cost of fees on small accounts
- Marketing — "you can start trading futures with just $100!"

**The mathematical consequence:** A $1,000 account at 1% risk per trade has $10 max risk per trade. BTC perp minimum contract on Binance is $100 notional (cross-margin). Even with isolated margin, fees on small positions consume a large fraction of PnL. The trader is incentivized to over-leverage (use 20x+) to make the positions "feel meaningful," which leads to blow-up.

**Diagnostic signature:** Your account is < $5,000. You are using > 10x leverage on most trades. Fees consume > 10% of gross PnL.

**The remedy:** Trade spot or paper-trade until you have > $5,000 of capital you can afford to lose. Futures trading on small accounts is structurally disadvantaged. Build capital through other means (saving, earning) before trading futures.

---

## Mistake #22 — Not Having a "Stop Trading" Trigger

**What it is:** Continuing to trade through tilt, drawdown, or personal distress without a pre-committed circuit breaker.

**Why it happens:**
- "I can handle it" — overconfidence in emotional regulation
- "The next trade will turn it around" — gambler's fallacy
- No pre-defined rule — deciding in the moment, when judgment is impaired

**The mathematical consequence:** Without a stop-trading trigger, the trader continues through escalating losses. The 24-hour rule (`references/05-trading-psychology.md` §6) is never invoked. Account blow-up results.

**Diagnostic signature:** You do not have a written stop-trading rule. Or you have a rule but have violated it in the past 30 days.

**The remedy:** Write down your stop-trading triggers today. Examples:
- "If I lose > 2R on a single trade, I stop for 24 hours."
- "If I have 3 losing trades in a day, I stop for the day."
- "If account equity drops 20% from peak, I stop for 7 days."
- "If I detect tilt symptoms, I stop immediately."

Pre-commit. Tell someone. Make the rule executable when you cannot think clearly.

---

## Mistake #23 — Trading Without Understanding the Mechanics

**What it is:** Trading perps without understanding funding, liquidation mechanics, mark vs index vs last price, ADL, or other structural features.

**Why it happens:**
- "I'll learn as I go" — underestimating the complexity
- Skipping the foundational reading (`references/01-market-structure.md`)
- Focusing on charts and indicators at the expense of mechanics

**The mathematical consequence:** The trader is surprised by funding charges, by stops triggering at unexpected prices, by liquidations happening before the stop, by ADL events. Each surprise costs money.

**Diagnostic signature:** Your journal shows entries like "I don't understand why I lost more than my stop" or "What is this funding charge?" or "Why was I liquidated when price never hit my liquidation price?"

**The remedy:** Read `references/01-market-structure.md` end-to-end. If anything is unclear, ask. Do not trade live until you understand: funding mechanics, mark/index/last price, liquidation engine, ADL, basis, and the differences between exchanges.

---

## Mistake #24 — Trading Through Exchange Issues

**What it is:** Continuing to place orders when the exchange is experiencing issues — API outages, degraded performance, or wider-than-normal spreads.

**Why it happens:**
- "It will resolve quickly" — optimism
- "I need to be in this trade" — FOMO
- "I cannot tell if it's my connection or the exchange" — diagnostic ambiguity

**The mathematical consequence:** During exchange issues, orders fill with excessive slippage, fail entirely, or fill at prices far from current market. The trader loses money to infrastructure problems they could have avoided by waiting.

**Diagnostic signature:** Your journal shows entries with notes like "API timeout" or "order filled late" or "spread was huge." Losses on these trades are larger than typical.

**The remedy:** Monitor exchange status pages. If the exchange is degraded, do not trade. Wait. The market will be there when the exchange is healthy.

---

## Mistake #25 — Confusing Backtest with Reality

**What it is:** Believing that backtest results will translate directly to live trading, without accounting for slippage, latency, regime change, and psychological factors.

**Why it happens:**
- Backtests look great — the equity curve goes up and to the right
- Confirmation bias — wanting to believe the strategy works
- Lack of experience with the gap between backtest and live

**The mathematical consequence:** A backtest showing 50% annualized returns with 1.5 Sharpe typically produces 20-30% annualized returns with 1.0 Sharpe in live trading (after slippage, latency, fees, and psychological frictions). Some strategies produce worse — many "successful" backtests produce negative live returns.

**Diagnostic signature:** Your live trading results are 50%+ worse than your backtest predicted over a meaningful sample (> 50 trades).

**The remedy:** Discount backtest results by 30-50% for expected live performance. Walk-forward analyze before deploying. Trade live at quarter size for 50+ trades to confirm. If live performance is worse than expected, do not scale up — investigate.

---

## Mistake #26 — Trading Without a Trading Plan

**What it is:** Trading without a written document specifying:
- What setups you trade
- What timeframes you trade on
- What risk per trade you use
- What your daily loss limit is
- What your max drawdown circuit breaker is
- What markets you trade and which you do not

**Why it happens:**
- "I know my plan" — keeping it in your head
- "It's too restrictive" — wanting flexibility to trade whatever looks good
- Never having written one — starting trading without it

**The mathematical consequence:** Without a written plan, your trading drifts. You take setups you would not have planned to take. You trade at sizes you would not have planned to use. You violate your own rules because the rules are not written down.

**Diagnostic signature:** You do not have a written trading plan. Or you have one but have not reviewed it in the past 90 days.

**The remedy:** Write a trading plan today. One page. Specify:
- The setups you trade
- The timeframes you use
- Your risk per trade
- Your daily loss limit
- Your max drawdown circuit breaker
- The markets you will and will not trade
- The conditions under which you will stop trading entirely

Review it monthly. Update it quarterly.

---

## Mistake #27 — Neglecting Self-Care

**What it is:** Trading while sleep-deprived, stressed, sick, or in personal distress.

**Why it happens:**
- "The market does not care about my sleep" — true, but your judgment does
- "I'll miss the trade" — FOMO at the lifestyle level
- Trading as escape — using the market to avoid personal issues

**The mathematical consequence:** Sleep-deprived trading has been measured to degrade decision quality by 30-50% — equivalent to being mildly intoxicated. Trades taken in poor physical or mental condition have lower win rates and larger average losses.

**Diagnostic signature:** Your journal shows trades taken after < 6 hours of sleep, or during illness, or during significant personal stress. The R-multiples on these trades are worse than your average.

**The remedy:** Do not trade when you are not rested and well. The market will be here tomorrow. If you cannot sleep, your body is telling you something — listen to it.

---

## Mistake #28 — Confusing Activity with Productivity

**What it is:** Measuring your trading success by the number of trades you take, not by the profitability of the trades you take.

**Why it happens:**
- Action feels productive — sitting on hands feels lazy
- Daily routines reward activity — "I should be doing something"
- Social media — seeing other traders' active charts

**The mathematical consequence:** Activity for its own sake produces overtrading, fee drag, and lower-quality setups. The trader's actual edge is not improved by taking more trades — it is degraded.

**Diagnostic signature:** You feel guilty on days you do not trade. You judge your trading by trade count, not by expectancy.

**The remedy:** Reframe productivity. Productivity in trading = preserving capital + taking high-quality setups when they appear. Some days, the most productive thing you can do is nothing. The best traders in the world often take fewer trades per year than mediocre traders. Activity is not productivity.

---

## Mistake #29 — Trading Other People's Money Without Alignment

**What it is:** Trading capital from friends, family, or investors without clear alignment on risk tolerance, drawdown expectations, and exit strategy.

**Why it happens:**
- "I can do better with more capital" — true in theory, dangerous in practice
- Ego — wanting to be a "fund manager"
- Friends and family asking you to trade for them

**The mathematical consequence:** Trading other people's money changes your psychology. You take less risk (because it is not yours), or more risk (because you want to impress). You panic in drawdowns (because of the relationship). You cannot enforce the 24-hour rule because the investor is asking what you are doing. The trading degrades.

**Diagnostic signature:** You are trading capital that is not yours, and the relationship with the capital provider is affecting your trade decisions.

**The remedy:** Do not trade other people's money unless you have:
- A written agreement specifying risk parameters, drawdown limits, and exit conditions
- At least 12 months of documented personal trading success
- The emotional maturity to enforce your rules even when the capital provider is upset
- A clear fee structure that aligns incentives

Most traders should not trade other people's money. The psychological burden is too high.

---

## Mistake #30 — Final Mistake: Not Quitting When You Should

**What it is:** Continuing to trade futures when the evidence clearly shows you should stop.

**Why it happens:**
- Sunk cost fallacy — "I have invested too much to quit now"
- Identity — "I am a trader"
- Hope — "the next strategy / the next system / the next mentor will fix it"
- Gambler's addiction — the dopamine cycle of wins and losses has become addictive

**The mathematical consequence:** Continued trading by an unprofitable trader continues to lose money. The losses compound. The account is eventually blown up, or the trader finally quits after losing far more than they would have if they had quit earlier.

**Diagnostic signature:** You have been trading for 2+ years, have a documented negative expectancy, and have not made meaningful progress. You are increasingly stressed about trading. Your personal life is being affected.

**The remedy:** There is no shame in quitting. Most people who try futures trading should not be doing it. The skill requires:
- Capital you can afford to lose
- Emotional regulation under pressure
- Analytical capability
- Discipline to follow rules under stress
- Time to develop (typically 2-5 years)

If after 2 years of disciplined effort you are not profitable, the honest answer might be that futures trading is not for you. That is not a moral failing. It is information. Use it to redirect your energy to something where you have an edge.

The traders who quit at the right time save their capital, their relationships, and their health. The traders who do not quit lose all three.

---

## Final notes

You have just read 30 catastrophic mistakes. You will make several of them. Every futures trader does. The difference between traders who survive and traders who blow up is:

1. **How quickly they recognize the mistake** (diagnostic signature matters)
2. **Whether they stop repeating it** (the remedy matters)
3. **Whether they journal it** (the journal makes the lesson stick)

This file is the post-mortem tool. When you have a loss, come here. Find the mistake. Read the remedy. Apply it. Journal it. Move on.

The next file (`references/08-decision-frameworks.md`) is the pre-mortem tool — the frameworks to use *before* a trade, to prevent the mistakes from happening in the first place. Together, these two files are the operational core of the skill.
