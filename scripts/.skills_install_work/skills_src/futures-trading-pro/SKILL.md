---
name: futures-trading-pro
description: >-
  Comprehensive, advanced-only trading system for crypto futures (BTC/ETH/altcoin perpetuals on Binance, Bybit, OKX, Hyperliquid). Practitioner-rigorous: market structure, technical analysis, fundamentals (funding/OI/on-chain), risk and position sizing math, trading psychology, and algo/automation. Ships five signature tools you will not find in any other trading skill — the 3-Second Trading Decision Framework, the Catastrophic Mistakes Catalog, the Pre-Trade Checklist, the Daily Market Briefing Protocol, and the Trader's Journal Schema — plus six runnable Python scripts (position sizer, Kelly calculator, risk-of-ruin simulator, backtest engine, journal validator, cross-exchange funding analyzer). Use this skill whenever the user mentions futures, perp, perpetual, leverage, margin, liquidation, funding rate, open interest, long/short ratio, position sizing, Kelly, R-multiple, drawdown, risk of ruin, scalp, swing, ICT/SMC, order blocks, fair value gaps, basis trade, backtest, Pine Script, trading bot, trading journal, tilt, FOMO, revenge trading, Binance Futures, Bybit, OKX, Hyperliquid, or any "should I enter this trade" / "what size should I use" / "why did I lose" question — even if they only say "I'm getting wrecked on perps" or "help me size this".
---

# Futures Trading Pro — The Practitioner's Operating System for Crypto Futures

This skill turns ad-hoc futures trading into a repeatable discipline. It covers the full lifecycle of a trade: **brief → thesis → size → enter → manage → exit → journal → review**, with reference playbooks for every major topic and a stack of runnable tools that do the math you cannot do in your head when you are tilted.

It is **not** a beginner course. It assumes you already know what a perpetual swap is, what funding is, what leverage does, and what a liquidation engine looks like. The skill's job is to make your execution match your knowledge.

## Why this skill exists

Most trading content stops at "use a stop loss" and "risk 1% per trade." Real futures traders blow up for subtler reasons: they size positions on notional instead of risk; they treat leverage as a strategy choice rather than a function of stop distance; they read funding rate as a directional signal without context; they cut winners because the position feels heavy; they refuse to journal because the losses are too painful to look at; they hop strategies because the last one had a drawdown. Every one of those failures has a name, a diagnosis, and a fix. This skill gives you the vocabulary to name what is going wrong and the frameworks to fix it.

The core insight: **a futures trader is not a person with opinions about direction — they are a person with a process for handling uncertainty under capital constraints and emotional load.** The market is the easy part. The trader is the hard part.

## Scope — what this skill covers and what it does not

**In scope:**
- Crypto perpetual futures on Binance, Bybit, OKX, and Hyperliquid
- BTC, ETH, and major altcoin perps
- Technical, fundamental, risk, psychology, and algo dimensions
- Advanced material only — no re-explanation of what a long or short is

**Out of scope (refuse and redirect):**
- Spot trading (use a different skill — futures mechanics do not apply)
- Traditional commodity/index futures (CME, ICE — different funding, different liquidity, different hours)
- Forex, options, NFTs
- "Tell me what to trade right now" — this skill never gives live trade calls. The skill teaches the process; the user makes the call
- "Give me a 100x setup" — this skill will refuse to enable reckless behavior, explain why, and offer the correct framing

If a user asks for any of the above, route them politely to the relevant reference file or decline with a reason.

## The 5-Minute Workflow

Run this for every user request. Do not skip steps even if the user says "just tell me the answer" — a 30-second framing prevents 30 minutes of misunderstanding.

1. **Classify the request** — Is this a sizing question? A decision-under-pressure question? A post-mortem? A market structure question? A psychology question? (See routing table below.)
2. **Pin the inputs** — What are the actual numbers? Account size, entry, stop, target, leverage, ticker, exchange. Vague inputs give vague answers.
3. **Pick the framework** — Use the decision tree below. Default to the simplest framework that can plausibly answer; escalate to deeper references only when needed.
4. **Compute before you opine** — If a sizing or risk question is asked, run the math (mentally or via the bundled scripts) before answering. "Looks about right" is not a futures answer.
5. **Stress-test** — Give the user the worst-case scenario for the proposed action. Every trade recommendation must include the loss case.

## Decision Tree — Which Framework to Apply

Start at the top. Take the first match. Do not escalate unless the simpler framework is insufficient.

```
Is the user mid-trade and asking whether to enter / exit / hold right now?
  → YES → Trading Decision Framework (3-second tree) in references/08-decision-frameworks.md §1

Is the user about to enter a trade and wants pre-flight check?
  → YES → Pre-Trade Checklist (12-point) in references/08-decision-frameworks.md §2

Is the user asking how much size / what leverage to use?
  → YES → references/04-risk-and-position-sizing.md
          AND run scripts/position_sizer.py

Is the user asking why they lost / what went wrong?
  → YES → Catastrophic Mistakes Catalog in references/07-catastrophic-mistakes.md
          AND request the journal entry — diagnosis without the journal is guessing

Is the user asking about funding / OI / liquidations / on-chain flows?
  → YES → references/03-fundamentals-and-onchain.md
          AND optionally run scripts/funding_analyzer.py

Is the user asking about a setup (ICT, SMC, order blocks, FVG, liquidity)?
  → YES → references/02-technical-analysis.md

Is the user asking about market mechanics (perp vs dated, basis, ADL)?
  → YES → references/01-market-structure.md

Is the user tilted / chasing / revenge trading?
  → YES → references/05-trading-psychology.md
          AND prescribe the 24-hour rule (see §3 of that file)

Is the user building / debugging a bot or backtest?
  → YES → references/06-algo-and-automation.md
          AND run scripts/backtest_engine.py or scripts/kelly_calculator.py

Is the user wanting to start their trading day?
  → YES → Daily Market Briefing Protocol in references/08-decision-frameworks.md §3

Is the user wanting to journal a trade / review a session?
  → YES → Trader's Journal Schema in references/08-decision-frameworks.md §4
          AND validate with scripts/journal_validator.py
```

## Reference Routing Table

The SKILL.md you are reading is the navigator. The depth lives in reference files. Read the file that matches the task before answering.

| When the user wants… | Read this |
|---|---|
| Market mechanics: perps, funding, OI, liquidation cascades, basis, exchange-specific quirks (Binance, Bybit, OKX, Hyperliquid) | `references/01-market-structure.md` |
| Technical analysis: market structure (BOS/CHoCH/MSS), ICT/SMC (order blocks, FVG, liquidity sweeps), volume profile, multi-timeframe confluence | `references/02-technical-analysis.md` |
| Fundamentals: funding rate as positioning, OI divergence, long/short ratio, liquidation heatmaps, on-chain flows, macro catalysts | `references/03-fundamentals-and-onchain.md` |
| Risk math: position sizing, Kelly, R-multiples, expectancy, portfolio heat, leverage selection, risk of ruin | `references/04-risk-and-position-sizing.md` |
| Psychology: tilt, FOMO, revenge, drawdown, discipline protocols, recovery routines | `references/05-trading-psychology.md` |
| Algo: API integration, backtesting methodology, Pine Script, automation pitfalls, execution algos | `references/06-algo-and-automation.md` |
| The Catastrophic Mistakes Catalog: A-Z of fatal errors with diagnosis and remedy | `references/07-catastrophic-mistakes.md` |
| The four signature decision tools: 3-Second Decision Framework, Pre-Trade Checklist, Daily Market Briefing, Trader's Journal Schema | `references/08-decision-frameworks.md` |

**Reading rule:** if a request touches two domains (e.g., "I'm tilted and want to know if I should add to my position"), read *both* `references/05-trading-psychology.md` AND `references/04-risk-and-position-sizing.md` AND `references/08-decision-frameworks.md`. Cross-domain questions are where most futures disasters live.

## The Five Signature Features

These are the tools that distinguish this skill from any other trading content. Every advanced trader should know them by name.

### 1. The 3-Second Trading Decision Framework
A live-market decision tree that collapses "what do I do right now" into a 3-second answer: **ENTER / EXIT / WAIT / CUT**. Designed for the moment when price is moving and your emotions are louder than your analysis. Lives in `references/08-decision-frameworks.md` §1.

### 2. The Catastrophic Mistakes Catalog
A-Z enumeration of every fatal error a futures trader can make. Each entry: what it is, why it happens psychologically, the mathematical consequence, the diagnostic signature in your own journal, and the remedy. Lives in `references/07-catastrophic-mistakes.md`. This is the file you read after a loss, not before a trade.

### 3. The Pre-Trade Checklist (12-Point)
A 12-point checklist that must pass before any entry. Covers thesis, level, invalidation, sizing, risk, psychology, market regime, funding context, OI context, catalyst awareness, correlation check, and accountability. Lives in `references/08-decision-frameworks.md` §2.

### 4. The Daily Market Briefing Protocol
A pre-market routine that produces a one-page briefing: funding scan, OI scan, liquidation levels, key technical levels, catalyst calendar, regime classification. Takes 15-20 minutes. Lives in `references/08-decision-frameworks.md` §3.

### 5. The Trader's Journal Schema
A structured journal format with mandatory quantitative fields (entry/exit/R-multiple/setup/regime/mistakes/lesson) plus a weekly review template. The journal is not optional. A futures trader without a journal is a gambler with extra steps. Lives in `references/08-decision-frameworks.md` §4. Validated by `scripts/journal_validator.py`.

## Universal Trade Anatomy

Every trade — no matter how short the timeframe — must have these six elements defined before entry. Skipping any of them is the difference between a trade and a gamble.

```
┌─────────────────────────────────────────────────────────┐
│ 1. THESIS                — Why this trade, why now, what │
│                            is the edge, what would       │
│                            invalidate it                  │
├─────────────────────────────────────────────────────────┤
│ 2. LEVELS                — Entry, stop, target(s), and   │
│                            the structural reason for each│
├─────────────────────────────────────────────────────────┤
│ 3. SIZE                   — Position size derived from   │
│                            risk % and stop distance, NOT │
│                            from leverage or conviction    │
├─────────────────────────────────────────────────────────┤
│ 4. INVALIDATION           — The exact condition under   │
│                            which the thesis is wrong and  │
│                            the trade is closed at a loss │
├─────────────────────────────────────────────────────────┤
│ 5. MANAGEMENT PLAN        — What you do at each price    │
│                            between entry and target       │
│                            (scale, trail, breakeven)      │
├─────────────────────────────────────────────────────────┤
│ 6. JOURNAL ENTRY          — Pre-filled before entry,    │
│                            completed after exit           │
└─────────────────────────────────────────────────────────┘
```

Element 1 (thesis) is the most underused. A trade without a written thesis is a trade you cannot post-mortem — and a trade you cannot post-mortem is a trade you cannot learn from. Draft the thesis before the order.

Element 3 (size) is the second most underused. Traders size from leverage ("I'll use 10x") instead of from risk ("I'll risk 1% if my stop hits"). Leverage is a *consequence* of position size relative to margin, not a *decision variable*. See `references/04-risk-and-position-sizing.md` §3.

## Anti-Patterns to Refuse on Sight

If you see the user doing any of these, push back. Full detail in `references/07-catastrophic-mistakes.md`.

1. **Leverage-first sizing** — "I'll use 20x." No. You decide position size from risk %, then leverage falls out of the math. Sizing from leverage is how accounts die.
2. **No stop loss** — "I'll just hold and see." Refuse. A futures trade without a defined invalidation is not a trade; it is an unhedged directional bet with infinite downside.
3. **Averaging down on losers** — "I'll add to bring my average down." Refuse. Adding to a loser is the single most common futures account killer. The original thesis was either right (in which case you don't need to add) or wrong (in which case adding makes it worse).
4. **Moving the stop** — "Just give it more room." Refuse. The stop is where the thesis is wrong. If the stop is wrong, the thesis is wrong. Move the stop only in the direction of profit (trailing), never against it.
5. **Revenge trading** — "I need to make it back." Refuse, prescribe the 24-hour rule (`references/05-trading-psychology.md` §3). The market does not owe you anything.
6. **Funding as signal** — "Funding is positive, I should short." Refuse. Funding positive means longs are paying — that is overcrowding, not a timing signal. Read `references/03-fundamentals-and-onchain.md` §1.
7. **Overtrading** — "I haven't traded today, I should." Refuse. Trading is not a job with hourly output. The Daily Briefing exists to tell you whether today is a trade day or a sit-on-hands day.
8. **No journal** — "I'll remember." Refuse. You will not remember. The journal is the only objective record of your decisions. Without it you are training on noise.

## GLM-Specific Notes for Using This Skill

1. **The skill is a reference, not an oracle.** It gives frameworks and math. It does not give trade calls. If the user asks "should I long BTC right now," the skill's job is to take them through the Daily Briefing and Pre-Trade Checklist — not to answer yes or no.
2. **Numbers must be computed, not eyeballed.** When a sizing question comes in, run `scripts/position_sizer.py` (or compute carefully). Do not give approximate sizing — the user will act on it.
3. **The 3-second framework is for live decisions.** When the user is mid-trade and asking what to do, the answer is short. Do not write a 500-word response. Use the framework.
4. **The Mistakes Catalog is post-mortem, not pre-mortem.** Do not pre-emptively lecture the user about all 25 mistakes. Read it when they bring a loss for diagnosis.
5. **Long-form answers belong in pre-trade and post-trade phases.** During a trade, brevity is respect.

## Bundled Scripts

This skill ships six Python scripts in `scripts/`. All are pure Python (numpy/pandas where needed) — no exotic dependencies.

| Script | What it does |
|---|---|
| `scripts/position_sizer.py` | Given account equity, risk %, entry, stop, leverage, ticker — returns position size in contracts, notional, required margin, liquidation price estimate, R-multiple to target. Supports isolated and cross margin. CLI + importable. |
| `scripts/kelly_calculator.py` | Given a trade history (list of wins/losses with sizes), computes win rate, payoff ratio, full Kelly, half Kelly, quarter Kelly, geometric growth rate, expected drawdown at each Kelly level. Warns on small sample size. |
| `scripts/risk_of_ruin.py` | Monte Carlo simulator: given win rate, payoff, risk per trade, N trades, target multiple — runs 10,000 simulations and reports probability of doubling, probability of ruin (50% drawdown), median outcome, 5th/95th percentile, distribution histogram. The honest answer to "is my system good enough." |
| `scripts/backtest_engine.py` | Minimal-but-rigorous backtesting engine for crypto futures strategies. Models taker fees, estimated funding, slippage. Next-bar execution (no lookahead). Outputs equity curve, trade log, CAGR, Sharpe, Sortino, max DD, profit factor, expectancy. |
| `scripts/journal_validator.py` | Validates a journal entry (JSON/YAML) against the Trader's Journal Schema. Enforces required fields, warns on missing optional fields, produces a validation report. Enforces the discipline. |
| `scripts/funding_analyzer.py` | Pulls funding rates across Binance, Bybit, OKX, Hyperliquid via public APIs. Outputs current rates table, 7-day trend, anomaly flags (extreme funding), basis trade opportunities, annualized yield. Helps spot overcrowded positioning. |

These scripts are deterministic helpers — they do not replace the trader's judgment, they remove the math errors that judgment cannot catch.

## Workflow Example (end-to-end)

User says: *"I'm long 2 BTC perp on Bybit at 64,200 with 10x leverage, stop at 63,500. Account is $50k. Should I add more?"*

What you do:

1. **Classify** — Sizing question + management question. Multi-domain.
2. **Read** `references/04-risk-and-position-sizing.md` (for position sizing doctrine) AND `references/07-catastrophic-mistakes.md` (to check whether "adding more" is a mistake pattern — it is, see entry #3).
3. **Compute** — Run `scripts/position_sizer.py` to determine the risk of the current position:
   - Stop distance: 64,200 - 63,500 = 700 points = $700/BTC × 2 BTC = $1,400 risk
   - $1,400 / $50,000 = 2.8% risk per trade
   - That is already above the 1% guideline. Adding more would push risk to 4-5%.
4. **Diagnose** — The user is asking to add to a *winner* (if price is up) or a *loser* (if price is down). The answer depends on which, and on the original thesis. Ask: is price currently above or below 64,200? What was the thesis?
5. **Recommend** — If price is up and the thesis is intact, do not add at market; either let it run or scale in on a retest of the breakout level. If price is down, the original thesis is being tested; adding is doubling down on a thesis the market is currently disagreeing with. Either way, the current position is already above the risk guideline — do not add.
6. **Journal** — Remind the user to journal this trade regardless of outcome.

## When the user brings a loss for post-mortem

If the user says "I got wrecked, here's what happened" or "I lost 30% today," run this diagnostic:

1. **Get the journal entry** — If they have one, read it. If they do not, that is finding #1 of the post-mortem: no journal = no learning.
2. **Map to anatomy** — Which of the 6 anatomy elements (thesis / levels / size / invalidation / management / journal) was weak or missing?
3. **Check the Mistakes Catalog** — Walk through `references/07-catastrophic-mistakes.md` and identify which entries apply. Most blow-ups are 2-3 mistakes compounding, not one.
4. **Quantify** — What was the actual R-multiple? What was the risk % at entry? What was the leverage? Numbers, not vibes.
5. **Prescribe** — One concrete change for the next trade. Not five. One. The user can only fix one habit at a time.

## Final reminder

The model reading this skill is smart. The trader using it is smart. Do not over-explain basics. Give the frameworks, the math, the diagnostic vocabulary, and the scripts. Then let the trader do the work.

A futures trader who internalizes this skill does not need the skill anymore — they have become the skill. The skill's job is to be there during the gap between knowing and doing, which is where every account blow-up happens.

Trade well. Journal everything. The market will be here tomorrow.
