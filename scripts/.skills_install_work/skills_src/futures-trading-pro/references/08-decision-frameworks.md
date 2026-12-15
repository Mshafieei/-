# 08 — Decision Frameworks: The Four Operational Tools

This is the second signature file of the skill. It contains four frameworks that turn the knowledge in the other reference files into action:

1. **The 3-Second Trading Decision Framework** — for live-market decisions
2. **The Pre-Trade Checklist (12-Point)** — for pre-entry validation
3. **The Daily Market Briefing Protocol** — for pre-market preparation
4. **The Trader's Journal Schema** — for post-trade learning

These four tools cover the four phases of a trading day: brief → check → execute → journal. Together they form the operational core of the skill.

---

## §1 — The 3-Second Trading Decision Framework

This framework is for the moment when price is moving and your emotions are louder than your analysis. It collapses "what do I do right now" into a 3-second answer: **ENTER / EXIT / WAIT / CUT**.

### When to use it

Use this framework when:
- You are in a position and price is approaching your stop or target
- You are considering entering a trade and the setup is forming live
- You feel the urge to act and want to check whether the action is justified
- You are mid-trade and need to decide whether to add, trim, or hold

Do NOT use this framework for:
- Initial trade planning (use the Pre-Trade Checklist instead)
- Post-trade review (use the Journal Schema instead)
- Daily preparation (use the Daily Briefing instead)

### The framework

The decision tree has four possible outputs. The conditions for each:

```
IS THE THESIS STILL VALID?
│
├── NO (price has hit invalidation, or the structural reason for the trade is gone)
│   → CUT. Close the position. Now. Do not "wait for a bounce." Do not "see what happens."
│     The thesis was the only reason to be in the trade. Without it, you are gambling.
│
├── YES (price has not hit invalidation, structural reason is intact)
│   │
│   ├── AM I IN THE TRADE?
│   │   │
│   │   ├── YES
│   │   │   → HOLD. No action needed. The trade is doing what it should.
│   │   │      Let the stop or target do the work. Do not interfere.
│   │   │
│   │   └── NO (I am considering entry)
│   │       │
│   │       ├── IS PRICE AT A VALID ENTRY LEVEL?
│   │       │   │
│   │       │   ├── YES → ENTER. Place the order. Set the stop. Journal the thesis.
│   │       │   │
│   │       │   └── NO (price is in between levels, chasing) → WAIT. Do not enter in space.
│   │       │       Set an alert at the next valid entry level.
│   │       │
│   │       └── AM I TILTED?
│   │           │
│   │           ├── YES → WAIT (and enforce the 24-hour rule). Do not enter.
│   │           │      Tilted entries lose.
│   │           │
│   │           └── NO → continue with the level check above
│
└── UNCLEAR (the thesis is in question but not invalidated)
    → WAIT. Reduce position if it is large. Re-evaluate at the next level.
      Do not add. Do not remove the stop. The uncertainty is information.
```

### How to use it in 3 seconds

When you feel the urge to act:
1. Ask: "Is my thesis still valid?" (One second. You know the answer.)
2. Ask: "Am I in the trade?" (Half a second.)
3. Ask: "Is price at a valid entry level?" (One second, if applicable.)
4. Ask: "Am I tilted?" (Half a second. Be honest.)

The answer falls out: ENTER / EXIT / WAIT / CUT.

### Why this works

The framework externalizes the decision. Instead of asking "what should I do" (which invites emotional reasoning), you ask four yes/no questions whose answers determine the action. The framework is faster than your emotions because it has fewer branches.

The framework also forces you to consider your thesis. Most traders in real-time forget their thesis and react to price. The framework demands: "What was your thesis?" If you cannot answer in one sentence, you did not have a thesis — you had a punt.

### Common errors when using the framework

**Error 1: Rationalizing thesis validity.** The thesis is invalidated by a clear price level (the stop). If price has hit the stop, the thesis is invalid — full stop. Do not reason "well, the wick was just liquidity taking, the thesis is still valid." If you placed the stop there, you committed to it being the invalidation. Respect your own pre-commitment.

**Error 2: Confusing tilt with insight.** Tilt feels like conviction. "I just know this is the one." That feeling is biochemical, not analytical. The framework asks "am I tilted" because tilt is the #1 cause of bad entries. If you are tilted, the answer is WAIT, regardless of how convinced you feel.

**Error 3: Treating WAIT as failure.** WAIT is the most common output of the framework. Most of the time, the correct action is to do nothing. Professional traders spend most of their time waiting. WAIT is not inaction; it is the discipline of not acting when action is not warranted.

**Error 4: Treating CUT as defeat.** CUT is victory over your ego. Cutting a losing trade at the invalidation is the highest-quality action a trader can take. The loss is in the past; the cut is in the present; the next trade is in the future. The cut is how you preserve capital for the next trade.

### The "I cannot decide" case

If you genuinely cannot answer the framework questions in 3 seconds, the answer is WAIT. Indecision is information. If you do not know whether your thesis is valid, you did not have a clear thesis — which means you should not be in the trade. CUT or WAIT, depending on whether you are in.

---

## §2 — The Pre-Trade Checklist (12-Point)

A 12-point checklist that must pass before any entry. The checklist takes 2-5 minutes. The trade can wait.

### The checklist

Before placing any trade, answer each of the following 12 questions. If any answer is "no" or "I don't know," do not enter.

#### 1. Thesis: Can I state my thesis in one sentence?

Example: "I am long BTC because the 4H MSS is valid, price has retested the OB at $59,500, and funding has normalized."

If you cannot state it in one sentence, you do not have a thesis — you have a vibe. Do not enter.

#### 2. Setup: Does this match a setup I have documented and traded before?

If this is a "new" setup you have not documented, you are experimenting with live capital. Experiment in paper trading first.

#### 3. Levels: Are entry, stop, and target all defined?

- Entry: at what price do you enter?
- Stop: at what price is the thesis invalid (and you exit at a loss)?
- Target: at what price do you take profit (or where do you start trailing)?

All three must be specific prices, not "around $X."

#### 4. Invalidation: Is the stop at a structural level (not a round number)?

The stop should be at a structural invalidation — the price that proves the thesis wrong. Not at "$60,000 because it is a round number." Not at "5% below entry." At the structural level.

#### 5. Sizing: Have I computed the position size from risk %, not leverage?

Risk per trade = 0.5% to 2% of account. Position size = (account × risk%) / (entry − stop). Leverage is what falls out. Use `scripts/position_sizer.py` to verify.

#### 6. Risk: Is the dollar risk within my daily loss limit?

If you have already lost 2R today, this trade would push you to 3R, which exceeds a 3R daily limit. Do not enter.

#### 7. Psychology: Am I calm and disciplined (not tilted, not FOMO)?

If you are tilted (any 2 of: elevated heart rate, clenched jaw, constant PnL checking, desire to "make it back"), do not enter. Enforce the 24-hour rule.

#### 8. Regime: Is the market regime appropriate for this setup?

- Trend-following setup in a range-bound market? Do not enter.
- Mean-reversion setup in a trending market? Do not enter.
- Breakout setup with no catalyst? Do not enter.

If you have not classified the regime, do not enter. See `references/06-algo-and-automation.md` §7.

#### 9. Funding: Is funding extreme (> ±33% annualized)?

If yes, you are likely on the wrong side of overcrowded positioning. Either flip your bias (if the structure supports) or stand aside. See `references/03-fundamentals-and-onchain.md` §1.

#### 10. Open Interest: Is OI at an extreme (multi-week high/low)?

If OI is at a multi-week high with extreme funding, the market is overcrowded. New entries on the overcrowded side are late.

#### 11. Catalyst: Is there a scheduled macro catalyst in the next 24 hours?

CPI, FOMC, NFP, etc. If yes, either:
- Wait until after the catalyst to enter
- Enter with reduced size (50% of normal) and accept the catalyst risk

Do not enter at full size with a catalyst imminent.

#### 12. Accountability: Have I journaled my last trade?

If your last trade is not journaled, do not enter this one. The journal is non-negotiable.

### Scoring

- **12 yes:** Enter the trade.
- **11 yes:** Do not enter. Investigate the no.
- **10 or fewer yes:** Do not enter. Stand aside and reassess.

### The discipline of the checklist

The checklist works only if you actually run it. The temptation, especially after a series of winners, is to skip it: "I know this one is right." This is when the checklist matters most. The checklist is not for the trades you are unsure about — it is for the trades you are sure about, because certainty is when discipline fails.

Pre-commit to the checklist. Write it on a card next to your monitor. Run it for every trade, no exceptions. After 100 trades, the checklist becomes automatic — but only if you enforce it for the first 100.

---

## §3 — The Daily Market Briefing Protocol

A 15-20 minute pre-market routine that produces a one-page briefing. The briefing tells you: what is the market doing, what are the key levels, what catalysts are coming, and what regime are we in. It is the foundation of every trade decision.

### When to run it

Run the briefing at the start of your trading day, before you look at any individual charts. For most traders, this is 30-60 minutes before the US market open (or before the Asian session open, depending on your timezone and trading style).

Do NOT trade before running the briefing. Trading without context is gambling.

### The protocol (15-20 minutes)

#### Step 1: Funding scan (3 minutes)

Run `scripts/funding_analyzer.py`. Review:
- Top 5 most positive funding (annualized) — overcrowded longs
- Top 5 most negative funding (annualized) — overcrowded shorts
- Top 5 funding changes in the last 24 hours — regime shifts

Note any ticker with funding > ±33% annualized. These are the candidates for contrarian setups today.

#### Step 2: Open Interest scan (3 minutes)

For the tickers you trade, check:
- Current OI vs 7-day average (rising, falling, stable)
- Current OI vs 30-day high/low (where in the range)
- OI change in the last 24 hours (significant moves flag regime changes)

#### Step 3: Liquidation levels (2 minutes)

Check Coinglass or your preferred liquidation heatmap tool. Identify:
- The nearest major liquidation cluster above current price (long stops)
- The nearest major liquidation cluster below current price (short stops)
- These levels are magnets — price tends to revisit them

#### Step 4: Key technical levels (5 minutes)

For each ticker you trade, mark on your chart:
- Yesterday's high, low, open, close
- The most recent HTF swing high and low (from the daily or 4H chart)
- The most recent PTF swing high and low (from the 1H or 15m chart)
- Major round numbers nearby
- Any naked POCs from prior sessions (see `references/02-technical-analysis.md` §3)
- The liquidation clusters from Step 3

These are your key levels for the day. Entries should be at these levels; stops should be beyond them.

#### Step 5: Catalyst calendar (2 minutes)

Check the economic calendar for the next 24 hours:
- Macro events (CPI, FOMC, NFP, etc.)
- Crypto-specific events (ETF flows, major unlocks, network upgrades)
- Earnings (for traditional markets that may correlate with crypto)

Mark high-impact events on your chart with vertical lines.

#### Step 6: Regime classification (3 minutes)

For each ticker you trade, classify the regime:
- **Trend** (trending up, trending down, range-bound, transition)
- **Volatility** (high, normal, low — based on ATR percentile)
- **Positioning** (overcrowded long, overcrowded short, balanced — based on funding)

See `references/06-algo-and-automation.md` §7 for the regime classification framework.

#### Step 7: Trade plan for the day (2 minutes)

Based on the briefing:
- What setups are you watching today? (1-3 setups max)
- What is your bias for each ticker? (long, short, neutral)
- What is your max loss for the day? (in dollars and R-multiples)

Write down the answers. One line per setup.

### The briefing output

Your briefing is a single page (or a single screen) containing:

```
=== DAILY MARKET BRIEFING — [Date] ===

FUNDING:
- BTC: +18% annualized (moderate long crowding)
- ETH: +12% (balanced)
- SOL: +45% (heavy long crowding — contrarian short candidate if structure supports)

OPEN INTEREST:
- BTC: OI stable, near 30-day high
- ETH: OI rising 5% in 24h (regime shift)
- SOL: OI stable, high

KEY LEVELS (BTC):
- Resistance: $64,500 (recent swing high), $65,000 (round number)
- Support: $62,800 (recent swing low), $62,000 (round number)
- Liquidation cluster above: $64,700 (long stops)
- Liquidation cluster below: $62,500 (short stops)

CATALYSTS:
- 14:30 UTC: US CPI print (high impact)

REGIME:
- BTC: Range-bound, normal volatility, moderate long crowding
- ETH: Trending up, normal volatility, balanced
- SOL: Range-bound, high volatility, heavy long crowding

TRADE PLAN:
1. BTC: Neutral bias. Watch for break of $64,500 (long) or $62,800 (short).
   No trade before CPI print. Reduce size for any post-CPI entry.
2. ETH: Long bias. Watch for retest of $3,400 OB.
3. SOL: Short bias (contrarian). Watch for sweep of $145 (recent high) + CHoCH.

MAX LOSS TODAY: $500 (1R equivalent, given current account)
```

### Why this works

The briefing externalizes your market view. Instead of reacting to price moves as they happen, you have pre-identified the levels, the catalysts, and the regimes. When price moves, you compare what is happening to your briefing — you are acting on a plan, not reacting to noise.

The briefing also catches mistakes. If you find yourself wanting to long SOL during the day, but your briefing said "contrarian short bias due to extreme funding," the briefing reminds you of the higher-probability trade.

### Discipline

The briefing takes 15-20 minutes. Do not skip it. Do not "do it later." Do not "I'll just check the chart first." The briefing is the foundation. Without it, every other tool in this skill is degraded.

---

## §4 — The Trader's Journal Schema

A structured journal format with mandatory quantitative fields. The journal is not optional. A futures trader without a journal is a gambler with extra steps.

### Why journal

The journal serves four purposes:
1. **Accountability** — every trade is documented; you cannot hide from your decisions
2. **Learning** — patterns emerge over 50+ trades that are invisible in any single trade
3. **Statistics** — your expectancy, win rate, R-distribution come from the journal
4. **Psychological processing** — writing the trade out forces you to confront what happened

### The schema

Each journal entry has the following fields. Required fields must be filled. Optional fields are recommended but not enforced.

#### Pre-trade section (filled before entry)

**Required:**
- `trade_id`: Unique identifier (e.g., 2024-001)
- `timestamp_entry`: Entry time (UTC)
- `ticker`: Trading symbol (e.g., BTCUSDT)
- `exchange`: Exchange (Binance, Bybit, OKX, Hyperliquid)
- `side`: long | short
- `entry_price`: Entry price
- `stop_price`: Stop-loss price
- `target_price`: Take-profit price
- `position_size`: Position size in contracts or coin
- `position_notional`: Position size in USD
- `leverage`: Leverage used
- `risk_amount`: Dollar amount at risk (loss if stop hits)
- `risk_percent`: Risk as % of account
- `r_multiple_target`: Target R-multiple (e.g., 2.5R)
- `thesis`: One-sentence statement of why this trade
- `setup_type`: Categorical (e.g., "OB retest", "FVG fill", "MSS", "sweep+CHoCH")
- `regime`: Categorical (e.g., "trending_up", "range", "volatility_expansion")
- `timeframe`: Primary timeframe (e.g., "4H")
- `pre_trade_checklist_passed`: Boolean (true if all 12 points passed)

**Optional:**
- `funding_rate_at_entry`: Funding rate at entry (annualized %)
- `oi_at_entry`: Open interest at entry
- `catalysts_next_24h`: Any scheduled catalysts
- `mood`: 1-5 scale (1=terrible, 5=excellent)
- `sleep_hours_last_night`: Number
- `news_events`: Any relevant news

#### Post-trade section (filled after exit)

**Required:**
- `timestamp_exit`: Exit time (UTC)
- `exit_price`: Exit price
- `exit_reason`: stop | target | manual | trailing | liquidation | other
- `pnl_dollars`: Profit/loss in dollars (after fees)
- `pnl_percent`: Profit/loss as % of account
- `r_multiple`: Realized R-multiple
- `fees_paid`: Total fees paid (entry + exit + funding)
- `funding_paid`: Total funding paid/received during position
- `duration_minutes`: Time in trade
- `mistakes`: List of mistakes from `references/07-catastrophic-mistakes.md` that apply
- `lessons`: One lesson from this trade (one sentence)

**Optional:**
- `emotions_during_trade`: Free text
- `what_would_you_do_differently`: Free text
- `did_you_follow_process`: Boolean

### Worked example

```json
{
  "trade_id": "2024-047",
  "timestamp_entry": "2024-09-19T08:30:00Z",
  "ticker": "BTCUSDT",
  "exchange": "Binance",
  "side": "long",
  "entry_price": 60150,
  "stop_price": 59500,
  "target_price": 62500,
  "position_size": 0.5,
  "position_notional": 30075,
  "leverage": 5,
  "risk_amount": 325,
  "risk_percent": 0.65,
  "r_multiple_target": 2.46,
  "thesis": "4H MSS confirmed at 59,800; price retested OB at 60,000; funding normalized to +12% annualized",
  "setup_type": "MSS+OB retest",
  "regime": "trending_up",
  "timeframe": "4H",
  "pre_trade_checklist_passed": true,
  
  "timestamp_exit": "2024-09-19T18:45:00Z",
  "exit_price": 62400,
  "exit_reason": "target",
  "pnl_dollars": 1080,
  "pnl_percent": 2.16,
  "r_multiple": 2.04,
  "fees_paid": 30,
  "funding_paid": -8,
  "duration_minutes": 615,
  "mistakes": [],
  "lessons": "Held to target despite wanting to take profit at 1.5R; trailing stop discipline paid off."
}
```

### The weekly review

Once per week, aggregate the week's trades and compute:
- Number of trades
- Win rate (%)
- Average winner (R)
- Average loser (R)
- Expectancy (R per trade)
- Largest winner
- Largest loser
- Most common mistake (from the mistakes list)
- Single biggest lesson of the week

### The monthly review

Once per month, compute:
- Monthly P&L (dollars and %)
- Rolling 30-day expectancy
- Sharpe ratio (if you have enough data)
- Max drawdown
- Comparison to prior months

### Why the schema matters

The schema enforces discipline. The required fields force you to articulate:
- The thesis (most traders skip this)
- The invalidation (most traders skip this)
- The mistakes (most traders deny this)
- The lesson (most traders cannot articulate this)

Without the schema, your journal becomes a place to vent emotions. With the schema, your journal becomes a database of your trading — a database you can query, analyze, and learn from.

### Validation

Use `scripts/journal_validator.py` to validate every journal entry against the schema. The validator catches:
- Missing required fields (entry blocked from journal)
- Inconsistent numbers (e.g., position size does not match risk)
- Missing post-trade data (incomplete entries)

Treat validation failures as discipline violations. Fix them immediately.

---

## Putting the four frameworks together

The four frameworks map to the four phases of a trading day:

1. **Morning:** Run the Daily Market Briefing (§3). 15-20 minutes.
2. **Pre-entry:** Run the Pre-Trade Checklist (§2). 2-5 minutes per trade.
3. **During trade:** Use the 3-Second Decision Framework (§1). 3 seconds per decision.
4. **Post-trade:** Fill out the Journal Schema (§4). 5-10 minutes per trade.

Total daily overhead: ~30 minutes for the briefing + 10-15 minutes per trade for checklist + journal. For a trader taking 2 trades per day, that is roughly 1 hour of "overhead" — which produces the discipline that separates professionals from gamblers.

### The compounding effect

These frameworks do not produce immediate results. The first week, they will feel like overhead. The first month, you might not see improvement.

By the third month, you will start to see patterns in your journal — the same setups that work, the same mistakes that cost you. By the sixth month, your expectancy will be measurably better. By the twelfth month, the frameworks will be automatic, and your trading will be unrecognizable from where you started.

The frameworks work because they externalize the work that traders try to do internally — and fail at, because internal discipline breaks down under emotional load. The frameworks are external scaffolding that holds up your trading when your psychology cannot.

---

## Final notes

This file is the operational core of the skill. The other reference files give you the knowledge; this file gives you the actions. Together, they form a complete trading discipline.

If you read only one file from this skill, read this one. If you implement only one tool from this skill, implement the Journal Schema. The journal is the foundation. Everything else builds on it.

The skill is now complete. Read it. Use it. Iterate on it. Trade well. Journal everything. The market will be here tomorrow.
