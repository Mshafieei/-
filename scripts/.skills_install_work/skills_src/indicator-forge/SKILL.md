---
name: indicator-forge
description: >-
  Quant-academic system for designing, inventing, and writing novel trading indicators and complete strategies for crypto futures. Outputs production-ready Pine Script v5 (for TradingView) AND Python (for backtesting and automation). Ships a unique Innovation Framework that produces genuinely novel indicators — not just reparameterizations of existing ones — by transferring mathematical structures from physics, signal processing, information theory, and machine learning into price analysis. Covers six indicator families: Trend/Momentum, SMC/ICT, Volume/OrderFlow, Funding/OI (crypto-specific), Risk-based, and ML/Math. Every indicator ships with its mathematical derivation, parameter rationale, Pine Script v5 implementation, Python implementation, and integration into a complete strategy (entry/exit/management/backtest). Use this skill whenever the user mentions designing, inventing, building, coding, writing, or creating an indicator, oscillator, signal, strategy, trading system, Pine Script, trading bot, or quantitative model — even if they only say "I want a new way to measure momentum" or "build me a custom indicator for crypto futures" or "I have an idea for a strategy, help me code it."
---

# Indicator Forge — The Quant's Workshop for Novel Trading Indicators

This skill is a workshop, not a catalog. It does not list existing indicators for you to copy — it teaches you how to *invent* new ones, formalize them mathematically, implement them in Pine Script v5 and Python, and validate them through rigorous backtesting. Every output is production-ready code with full mathematical derivation.

## Why this skill exists

The TradingView community has tens of thousands of public indicators. 99% are reparameterizations of the same five formulas: SMA, EMA, RSI, MACD, Bollinger Bands. Genuine novelty — a new way of looking at price — is rare. The traders who produce it (Keltner, Hurst, Wilder, Ehlers, Carter) did so by transferring mathematical structures from outside finance into price analysis. This skill systematizes that process.

The core insight: **an indicator is a function from price history to a real number.** The space of all such functions is infinite. Most are useless. The useful ones are found by (a) borrowing mathematical structures from disciplines that study time series (signal processing, information theory, physics, biology), (b) decomposing price into meaningful components (trend / cycle / noise), (c) measuring properties of those components that predict future returns. This skill teaches the transfer methodology.

## Scope — what this skill covers and what it does not

**In scope:**
- Crypto perpetual futures on Binance, Bybit, OKX, Hyperliquid
- BTC, ETH, and major altcoin perps
- Indicator design across 6 families (Trend, SMC, Volume, Funding/OI, Risk, ML/Math)
- Strategy design (entry, exit, position sizing, management)
- Code generation in Pine Script v5 (TradingView) and Python
- Backtesting with proper fee/funding/slippage modeling
- Walk-forward analysis for robustness validation

**Out of scope (refuse and redirect):**
- Spot trading indicators (funding/OI mechanics do not apply)
- Forex, options, or traditional commodity futures
- "Guaranteed winning indicator" requests — the skill refuses these on principle; no indicator wins all the time
- Pure parameter optimization of existing indicators without structural innovation — use a different tool
- Live trading signals ("should I buy now?") — this skill produces tools, not calls

## The Forge Workflow

Every indicator or strategy produced by this skill follows a six-stage workflow. Skipping stages produces broken output.

```
1. IDEATE      — Apply the Innovation Framework (references/01) to
                 generate a candidate mathematical structure
2. FORMALIZE  — Write the math: definition, parameters, computation
                 algorithm, edge cases
3. PROTOTYPE  — Implement in Python first (faster iteration), validate
                 that the math behaves as expected
4. TRANSLATE  — Port to Pine Script v5, handle Pine-specific constraints
                 (no lookahead, bar-close-only updates, limited libraries)
5. BACKTEST   — Run through strategy_backtester.py + walk_forward_analyzer.py
                 to verify the indicator has predictive value
6. DOCUMENT   — Generate README + parameter explanation + use cases via
                 indicator_doc_generator.py
```

The output of the workflow is a complete package: mathematical specification, Pine Script v5 file, Python module, backtest report, and documentation. Anything less is not shippable.

## Decision Tree — Which Indicator Family

Start at the top. Take the first match.

```
Does the user want to measure trend direction or momentum?
  → YES → references/02-trend-momentum-indicators.md

Does the user want to detect institutional footprints (OB, FVG, liquidity)?
  → YES → references/03-smc-ict-indicators.md

Does the user want to analyze volume, order flow, or bid/ask imbalance?
  → YES → references/04-volume-orderflow-indicators.md

Does the user want to use crypto-specific data (funding, OI, liquidations)?
  → YES → references/05-funding-oi-indicators.md

Does the user want risk management or position sizing indicators?
  → YES → references/06-risk-indicators.md

Does the user want advanced math (Fourier, Wavelet, HMM, ML)?
  → YES → references/07-ml-math-indicators.md

Does the user want a complete strategy (not just an indicator)?
  → YES → references/08-strategy-design-patterns.md
  (Always read this alongside the indicator family — strategies are built
  FROM indicators, not in isolation)

Is the user asking to invent something truly new?
  → YES → ALWAYS start with references/01-innovation-framework.md first
```

## Reference Routing Table

| When the user wants… | Read this |
|---|---|
| The methodology for inventing novel indicators (cross-domain transfer, decomposition, composition operators) | `references/01-innovation-framework.md` |
| Trend/momentum indicators (classical reframed + 3 novel: ARTF, MTMC, VNTS) | `references/02-trend-momentum-indicators.md` |
| SMC/ICT indicators (OB, FVG, liquidity + 3 novel: OBQS, LSI, SCI) | `references/03-smc-ict-indicators.md` |
| Volume/orderflow indicators (Volume Profile, CVD + 3 novel: DDD, VPSC, SMF) | `references/04-volume-orderflow-indicators.md` |
| Funding/OI indicators (crypto-specific + 3 novel: PSI, LCP, CRS) | `references/05-funding-oi-indicators.md` |
| Risk-based indicators (ATR, Kelly + 3 novel: ARA, CAPS, DRP) | `references/06-risk-indicators.md` |
| ML/math indicators (Fourier, Wavelet, HMM + 3 novel: RHMM, WTD, ICI) | `references/07-ml-math-indicators.md` |
| Complete strategy templates (5 fully worked strategies with code) | `references/08-strategy-design-patterns.md` |

**Reading rule:** if the user wants a complete strategy, ALWAYS read the matching indicator family file AND the strategy design patterns file. Strategies are built from indicators — the indicator's math determines what strategy patterns are valid.

## The Six Indicator Families

Every indicator in this skill belongs to one of six families. Each family has a distinct mathematical signature and serves a distinct purpose.

### 1. Trend/Momentum (`references/02`)
Measures the direction and strength of price movement over time. Mathematical signature: functions of price differences or ratios over a window. Examples: SMA, EMA, MACD, RSI, ADX. Novel indicators in this skill: ARTF, MTMC, VNTS.

### 2. SMC/ICT (`references/03`)
Detects institutional footprints in price action — order blocks, fair value gaps, liquidity pools. Mathematical signature: pattern-based detection with validity scoring. Examples: OB, FVG, liquidity sweeps. Novel indicators in this skill: OBQS, LSI, SCI.

### 3. Volume/OrderFlow (`references/04`)
Analyzes the relationship between price movement and trading volume. Mathematical signature: joint functions of price and volume. Examples: Volume Profile, VWAP, CVD. Novel indicators in this skill: DDD, VPSC, SMF.

### 4. Funding/OI (`references/05`) — Crypto-specific
Measures positioning and crowding in crypto perpetual futures markets. Mathematical signature: functions of derivatives data (funding rate, open interest, liquidations). Examples: Funding Z-score, OI-Price divergence. Novel indicators in this skill: PSI, LCP, CRS.

### 5. Risk-based (`references/06`)
Measures and manages portfolio risk. Mathematical signature: functions of historical trade outcomes or volatility estimates. Examples: ATR-based stops, Kelly fraction. Novel indicators in this skill: ARA, CAPS, DRP.

### 6. ML/Math (`references/07`)
Applies advanced mathematical techniques (signal processing, machine learning) to price analysis. Mathematical signature: requires libraries beyond basic arithmetic. Examples: Fourier, Wavelet, HMM. Novel indicators in this skill: RHMM, WTD, ICI.

## The Universal Indicator Anatomy

Every indicator produced by this skill has these eight components. Skipping any produces an incomplete indicator.

```
┌─────────────────────────────────────────────────────────┐
│ 1. MATHEMATICAL DEFINITION — the formula, in math       │
│                            notation, with all variables │
│                            defined                      │
├─────────────────────────────────────────────────────────┤
│ 2. PARAMETER RATIONALE  — what each parameter means,   │
│                            its valid range, default     │
│                            value, and sensitivity       │
├─────────────────────────────────────────────────────────┤
│ 3. COMPUTATION ALGORITHM — step-by-step pseudocode     │
│                            for computing the indicator  │
│                            from OHLCV data              │
├─────────────────────────────────────────────────────────┤
│ 4. PINE SCRIPT v5       — production-ready TradingView │
│                            code                         │
├─────────────────────────────────────────────────────────┤
│ 5. PYTHON IMPLEMENTATION — Python module with the      │
│                            same math, importable        │
├─────────────────────────────────────────────────────────┤
│ 6. INTERPRETATION GUIDE — how to read the indicator    │
│                            (what values mean, what      │
│                            crosses/signals indicate)    │
├─────────────────────────────────────────────────────────┤
│ 7. STRATEGY INTEGRATION — example entry/exit rules     │
│                            using this indicator         │
├─────────────────────────────────────────────────────────┤
│ 8. KNOWN LIMITATIONS   — what the indicator does NOT   │
│                            capture, edge cases,         │
│                            regime dependencies          │
└─────────────────────────────────────────────────────────┘
```

Component 1 (mathematical definition) is the most underused in the broader indicator community. Most public indicators have no math derivation — just code. This makes them impossible to reason about, modify, or extend. Every indicator in this skill starts with the math.

## Anti-Patterns to Refuse on Sight

1. **"Guaranteed winning indicator"** — Refuse. No indicator wins all the time. The skill teaches the math and the backtest; the user accepts the risk.
2. **No math derivation** — Refuse. An indicator without a math derivation is not an indicator; it is a chart annotation. Always produce the math first.
3. **Lookahead bias in Pine Script** — Refuse. Pine Script indicators that use `close[0]` or future bars in their computation are invalid. The skill enforces bar-close-only computation.
4. **Parameter over-fitting** — Refuse. Strategies with 10+ parameters are overfit. Limit to 3-5 parameters per indicator, 5-7 per strategy.
5. **No backtest** — Refuse. An indicator that has not been backtested is a hypothesis, not a tool. Run the backtest before claiming the indicator works.
6. **No walk-forward** — Refuse for production strategies. A backtest without walk-forward analysis is curve-fit. Walk-forward is mandatory for any strategy the user intends to trade live.
7. **Repainting indicators** — Refuse. Indicators that change historical values when new bars arrive are useless for live trading. The skill enforces non-repainting computation.
8. **"This indicator is the best"** — Refuse. No indicator is universally best. Every indicator has regimes where it works and regimes where it fails. The skill documents both.

## Bundled Scripts

This skill ships five Python scripts in `scripts/`. All are pure Python (numpy/pandas where needed).

| Script | What it does |
|---|---|
| `scripts/generate_pine_template.py` | Generates a Pine Script v5 indicator template from a JSON specification. Handles boilerplate (study declaration, input declarations, plot setup, alert conditions). |
| `scripts/strategy_backtester.py` | Backtests any indicator-based strategy. Models taker fees, funding, slippage. Outputs equity curve, trade log, performance metrics (CAGR, Sharpe, Sortino, max DD, win rate, expectancy). Produces HTML report. |
| `scripts/indicator_novelty_checker.py` | Assesses whether a proposed indicator is truly novel. Computes similarity to known indicators, suggests name and use cases. Helps avoid re-inventing existing work. |
| `scripts/indicator_doc_generator.py` | Generates a complete documentation package for an indicator or strategy: README with math derivation, parameter explanation, use cases, test cases. |
| `scripts/walk_forward_analyzer.py` | Walk-forward analysis: splits data into train/test windows, optimizes on train, evaluates on test, rolls forward. Outputs out-of-sample performance and robustness score. |

These scripts are deterministic helpers — they accelerate the boilerplate. The mathematical invention remains the human's job (or the model's, when using this skill).

## Workflow Example (end-to-end)

User says: *"I want a new way to detect when a trend is exhausting — not RSI, something fresh."*

What you do:

1. **Classify** — Trend/momentum family with an exhaustion focus. The user explicitly wants novelty.
2. **Read** `references/01-innovation-framework.md` (for the methodology) AND `references/02-trend-momentum-indicators.md` (for the family context and existing trend indicators we should not duplicate).
3. **Ideate** — Apply cross-domain transfer. Exhaustion = deceleration. Physics: deceleration is the second derivative of position. So: compute the second derivative of an EMA, normalized by ATR. This produces a "trend acceleration" indicator. When acceleration crosses below zero while the trend is still up, exhaustion is signaled.
4. **Formalize** — Write the math:
   ```
   Let EMA_n = EMA(close, n)
   Let velocity_v = (EMA_n - EMA_n[v_period]) / v_period
   Let acceleration_a = (velocity_v - velocity_v[a_period]) / a_period
   Let normalized_acceleration = acceleration_a / ATR(atr_period)
   Signal exhaustion when: velocity_v > 0 (trend up) AND normalized_acceleration < -threshold
   ```
5. **Prototype in Python** — Implement the math in Python, run on historical BTC data, verify that the indicator produces sensible exhaustion signals (visual inspection).
6. **Translate to Pine Script v5** — Port to Pine Script, handle Pine-specific constraints (no lookahead, bar-close updates, limited library access).
7. **Backtest** — Use `scripts/strategy_backtester.py` to test the indicator as part of a strategy (e.g., "exit longs when exhaustion signal fires").
8. **Walk-forward** — Use `scripts/walk_forward_analyzer.py` to verify the indicator's predictive value holds out-of-sample.
9. **Document** — Use `scripts/indicator_doc_generator.py` to produce the README.
10. **Ship** — Deliver the complete package: math spec, Pine Script file, Python module, backtest report, documentation.

The user receives a genuinely novel indicator — not a reparameterization of RSI — with full mathematical derivation, working code in two languages, and a backtested track record.

## When the user brings an existing indicator

If the user pastes an indicator and says "improve this" or "what's wrong with this," run this diagnostic:

1. **Identify the math** — What is the underlying formula? If the indicator is just code without a clear math definition, that is finding #1.
2. **Check the family** — Which of the 6 families does it belong to? Read the matching reference file.
3. **Check the novelty** — Is this a reparameterization of a known indicator? Run `scripts/indicator_novelty_checker.py`.
4. **Check for anti-patterns** — Repainting? Lookahead? Over-fitting? Parameter bloat?
5. **Propose a structural improvement** — Not just parameter tweaking. Apply the Innovation Framework to suggest a mathematically novel extension.

## Final reminder

The model reading this skill is smart. The trader using it is smart. Do not over-explain basics. Give the math, the code, the diagnostic vocabulary, and the scripts. Then let the trader do the work.

A trader who internalizes this skill does not need the skill anymore — they have become the skill. The skill's job is to be there during the gap between knowing and inventing, which is where every indicator design gets stuck.

Invent well. Backtest honestly. Document everything. The market will be here tomorrow.
