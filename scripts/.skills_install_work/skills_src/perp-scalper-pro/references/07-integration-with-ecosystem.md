# 07 — Integration with the Skill Ecosystem

This file explains how `perp-scalper-pro` fits into the 4-skill ecosystem alongside `futures-trading-pro`, `indicator-forge`, and `ai-trade-brain`. Understanding these relationships helps you know when to use which skill and how they complement each other.

## Table of Contents

1. The 4-Skill Ecosystem Overview
2. Relationship with futures-trading-pro
3. Relationship with indicator-forge
4. Relationship with ai-trade-brain
5. When to Use Which Skill
6. The Complete Trading System
7. Cross-Skill Workflows

---

## 1. The 4-Skill Ecosystem Overview

```
┌─────────────────────────────────────────────────────────────┐
│                                                              │
│  indicator-forge                                             │
│  ─────────────────                                           │
│  Designs and invents novel indicators                       │
│  18 novel indicators across 6 families                      │
│  Output: Pine Script + Python code for new indicators      │
│                                                              │
│  ↓ Provides indicators used by ↓                             │
│                                                              │
│  ai-trade-brain                                              │
│  ─────────────                                               │
│  ML models that produce probabilistic decisions            │
│  5-stage pipeline: features → regime → entry/exit →        │
│  sizing → management                                         │
│  Output: JSON decision with probability + explanation       │
│                                                              │
│  ↓ Provides ML confluence to ↓                               │
│                                                              │
│  perp-scalper-pro (THIS SKILL)                              │
│  ──────────────────                                          │
│  Executes scalping setups on 1m/5m                          │
│  6 setups, 5 filters, 3-tier TP, aggressive risk            │
│  Output: JSON signal with side, entry, stop, TPs, size      │
│                                                              │
│  ↓ Enforces discipline via ↓                                 │
│                                                              │
│  futures-trading-pro                                         │
│  ──────────────────                                          │
│  Provides foundational trading discipline                  │
│  Risk math, journal schema, Catastrophic Mistakes Catalog   │
│  Applies to ALL timeframes and styles                       │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### Design philosophy

- **indicator-forge** creates tools (indicators)
- **ai-trade-brain** uses tools to make predictions (ML)
- **perp-scalper-pro** uses predictions + setups to execute scalps
- **futures-trading-pro** provides the discipline that prevents all three from blowing up

Each skill is independent — you can use any one without the others. But together, they form a complete trading system from indicator design to execution.

---

## 2. Relationship with futures-trading-pro

### What futures-trading-pro provides

`futures-trading-pro` is the foundational skill. It covers:

- **Risk math** (`references/04-risk-and-position-sizing.md`): Kelly criterion, R-multiples, expectancy, risk of ruin
- **Trading psychology** (`references/05-trading-psychology.md`): Tilt, FOMO, revenge trading, drawdown protocols
- **Catastrophic Mistakes Catalog** (`references/07-catastrophic-mistakes.md`): 30 fatal errors with diagnosis and remedy
- **Daily Market Briefing** (`references/08-decision-frameworks.md`): Pre-market routine
- **Trader's Journal Schema** (`references/08-decision-frameworks.md`): Mandatory journal fields

### How perp-scalper-pro uses it

perp-scalper-pro inherits:

1. **Risk math** — The position sizing formula in `references/06-aggressive-risk-model.md` is the same as futures-trading-pro's, just with higher risk % (2-3% vs 1%)
2. **Journal schema** — Every scalp should be journaled using futures-trading-pro's schema
3. **Mistakes catalog** — The 30 mistakes apply equally to scalping. Especially relevant:
   - Mistake #1: Leverage-first sizing → perp-scalper-pro enforces risk-first
   - Mistake #3: Averaging down → perp-scalper-pro's max 1 concurrent position prevents this
   - Mistake #14: Revenge trading → perp-scalper-pro's daily DD filter enforces the 24-hour rule
   - Mistake #17: Overtrading → perp-scalper-pro's setup requirement prevents this

### When to consult futures-trading-pro

- After a losing day → read `references/05-trading-psychology.md` (the 24-hour rule)
- After a losing week → read `references/07-catastrophic-mistakes.md` (post-mortem)
- When sizing seems off → read `references/04-risk-and-position-sizing.md`
- For daily preparation → use the Daily Market Briefing from `references/08`

### The key difference

futures-trading-pro is **timeframe-agnostic** — it applies to 1m scalping, 1H swing trading, and daily position trading equally. perp-scalper-pro is **specialized for 1m/5m** — it adds the scalping-specific setups, filters, and TP structure that futures-trading-pro does not have.

---

## 3. Relationship with indicator-forge

### What indicator-forge provides

`indicator-forge` designs and invents novel trading indicators. It includes 18 novel indicators across 6 families:

- **Trend/Momentum**: ARTF, MTMC, VNTS
- **SMC/ICT**: OBQS, LSI, SCI
- **Volume/OrderFlow**: DDD, VPSC, SMF
- **Funding/OI**: PSI, LCP, CRS
- **Risk-based**: ARA, CAPS, DRP
- **ML/Math**: RHMM, WTD, ICI

### How perp-scalper-pro uses it

perp-scalper-pro's 6 setups can be enhanced with indicator-forge's novel indicators:

1. **Imbalance + FVG fill** setup can use:
   - **OBQS** (Order Block Quality Score) to filter which FVGs are worth trading
   - **DDD** (Delta Divergence Detector) to confirm the fill with volume divergence

2. **Liquidity Sweep + CHoCH** setup can use:
   - **LSI** (Liquidity Sweep Intensity) to score the sweep quality
   - **SCI** (Structural Confluence Index) to confirm multiple SMC factors aligned

3. **VWAP Reclaim** setup can use:
   - **SMF** (Smart Money Footprint) to confirm institutional accumulation
   - **VPSC** (Volume Profile Shape Classifier) to verify session profile is "P" (accumulation)

4. **Volume Spike Breakout** setup can use:
   - **DDD** to confirm volume is directional (not just noise)
   - **PSI** (Positioning Stress Index) to check if breakout is in the direction of relief

5. **Trend Pullback** setup can use:
   - **ARTF** (Adaptive Regime Trend Filter) to confirm the regime is trending
   - **VNTS** (Volatility-Normalized Trend Strength) to confirm trend is strong

6. **Range Extreme Fade** setup can use:
   - **RHMM** (Regime HMM) to confirm the regime is range-bound
   - **CRS** (Crowding Reversal Signal) to confirm positioning supports a fade

### When to consult indicator-forge

- When you need a new way to measure something → use the Innovation Framework (`references/01-innovation-framework.md`)
- When you want to enhance a setup → look at the 18 novel indicators
- When you want to validate if an indicator is novel → use `scripts/indicator_novelty_checker.py`

### The key difference

indicator-forge creates **tools** (indicators). perp-scalper-pro uses those tools as **confluence factors** in its setups. The setups themselves are structural (based on price action), but the confluence can come from indicator-forge's novel indicators.

---

## 4. Relationship with ai-trade-brain

### What ai-trade-brain provides

`ai-trade-brain` is a hybrid ML decision engine that produces probabilistic predictions:

- LONG/SHORT/WAIT with calibrated probabilities
- Regime detection (HMM or ML classifier)
- Position sizing based on model confidence
- Trade management (HOLD/ADD/TRIM/EXIT)
- Strategy health monitoring
- SHAP-based explainability

### How perp-scalper-pro uses it

perp-scalper-pro can use ai-trade-brain's predictions as an **additional confluence filter**:

```
Scalping Signal Pipeline (enhanced):

1. Setup detection (perp-scalper-pro)
   ↓
2. Filter check (perp-scalper-pro)
   ↓
3. AI Trade Brain prediction (optional confluence)
   - If AI says LONG with >60% probability → boost confidence
   - If AI says WAIT → skip the signal (even if setup is valid)
   - If AI says SHORT but setup says LONG → conflict, skip
   ↓
4. TP/SL calculation (perp-scalper-pro)
   ↓
5. Position sizing (perp-scalper-pro, optionally adjusted by ARA)
```

### The optional integration

The integration is **optional**. perp-scalper-pro works standalone — it does not require ai-trade-brain. But when both are available, the ML predictions add an extra layer of confirmation.

### When to use ai-trade-brain alongside

- **High-frequency scalping** — When you take 10+ trades per day, ML filtering removes the bottom 20% of signals
- **New asset adaptation** — When scalping an asset you haven't traded before, ML can compensate for unfamiliarity
- **Regime uncertainty** — When you're not sure if the market is trending or ranging, ai-trade-brain's regime detection is more rigorous than perp-scalper-pro's simplified ADX check

### When NOT to use ai-trade-brain

- **Latency-sensitive execution** — ML inference adds 50-200ms. For 1m scalping, this delay may be acceptable. For sub-minute execution, it's not.
- **Cold start** — ai-trade-brain needs 500+ bars of history to train. On a new listing, use perp-scalper-pro standalone until enough data accumulates.
- **Simple setups** — If the setup is obvious (clear sweep + CHoCH at a major level), ML confirmation is unnecessary. Trust the setup.

### The key difference

ai-trade-brain makes **predictions** (what will happen). perp-scalper-pro makes **decisions** (what to do now). The predictions can inform the decisions, but the decisions are based on structural setups, not ML outputs.

---

## 5. When to Use Which Skill

### Use perp-scalper-pro when:

- You are scalping on 1m or 5m timeframes
- You want quick in-and-out trades (5-15 minutes hold)
- You are comfortable with aggressive risk (2-3% per trade)
- You want a JSON signal with entry, stop, and 3 TPs

### Use futures-trading-pro when:

- You are swing trading on 1H, 4H, or daily timeframes
- You want general trading discipline (journal, mistakes catalog, psychology)
- You are learning futures trading from scratch
- You want the Daily Market Briefing protocol

### Use indicator-forge when:

- You want to design a new indicator
- You want to enhance existing setups with novel confluence factors
- You want Pine Script v5 or Python code for a custom indicator
- You want to assess if your indicator idea is truly novel

### Use ai-trade-brain when:

- You want ML-validated trade decisions
- You want probabilistic predictions with explainability
- You want regime detection more sophisticated than ADX
- You want to filter signals through an ML layer

### Use multiple skills when:

- **Building a complete system**: indicator-forge (design) → ai-trade-brain (ML) → perp-scalper-pro (scalping execution) → futures-trading-pro (discipline)
- **Enhancing scalps**: perp-scalper-pro (base setup) + indicator-forge (confluence) + ai-trade-brain (ML filter)
- **Post-mortem**: futures-trading-pro (mistakes catalog) + perp-scalper-pro (review setup quality)

---

## 6. The Complete Trading System

A complete crypto futures trading system uses all 4 skills:

```
┌─────────────────────────────────────────────────────────┐
│ MORNING ROUTINE (futures-trading-pro)                    │
│ - Daily Market Briefing                                  │
│ - Review yesterday's journal                              │
│ - Check catalyst calendar                                │
│ - Set daily loss limit                                    │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ INDICATOR SETUP (indicator-forge)                        │
│ - Load novel indicators (OBQS, LSI, DDD, PSI, etc.)    │
│ - Configure confluence factors for each setup           │
│ - Generate Pine Script for TradingView alerts            │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ ML LAYER (ai-trade-brain)                                │
│ - Train models on recent data                            │
│ - Run regime detection                                   │
│ - Produce probability predictions for current bars       │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ SCALPING EXECUTION (perp-scalper-pro)                    │
│ - Detect setups (6 types)                                │
│ - Run 5 filters                                           │
│ - Cross-check with ML predictions (optional)             │
│ - Compute TP/SL and position size                        │
│ - Output JSON signal                                      │
│ - Execute via bot or manual                              │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ POST-TRADE DISCIPLINE (futures-trading-pro)              │
│ - Journal every trade                                    │
│ - Enforce daily DD limit (5%)                            │
│ - 24-hour rule after 2R loss                              │
│ - Weekly review with mistakes catalog                    │
└─────────────────────────────────────────────────────────┘
```

---

## 7. Cross-Skill Workflows

### Workflow 1: Enhancing a scalp with novel indicators

```
1. User: "I want to improve my Liquidity Sweep + CHoCH setup."
2. Skill: perp-scalper-pro (the setup is defined here)
3. Skill: indicator-forge (read references/03-smc-ict-indicators.md)
   - LSI (Liquidity Sweep Intensity) scores the sweep quality
   - OBQS (Order Block Quality Score) scores the OB at the sweep level
   - SCI (Structural Confluence Index) confirms multiple SMC factors
4. Skill: perp-scalper-pro (integrate the indicators as confluence)
   - Only take setups where LSI > 0.5 AND OBQS > 0.6
5. Output: Enhanced scalp signal with confluence scores
```

### Workflow 2: ML-filtered scalping

```
1. User: "I want AI to filter my scalp signals."
2. Skill: perp-scalper-pro (base signal generation)
3. Skill: ai-trade-brain (ML prediction layer)
   - Train model on historical scalps
   - For each perp-scalper-pro signal, get ML prediction
   - Only take signals where ML agrees (same direction, >60% probability)
4. Output: Filtered scalp signals with ML confidence
```

### Workflow 3: Post-loss recovery

```
1. User: "I lost 4% today scalping. What do I do?"
2. Skill: futures-trading-pro (read references/05-trading-psychology.md)
   - The 24-hour rule: stop trading for the day
   - Journal the losses: what mistakes did I make?
   - Read the Catastrophic Mistakes Catalog (references/07)
3. Skill: perp-scalper-pro (review setup quality)
   - Were the 6 setups actually detected, or did I force trades?
   - Were the 5 filters actually passing, or did I skip them?
4. Output: Recovery plan with specific adjustments
```

### Workflow 4: Designing a new scalping indicator

```
1. User: "I want a new way to detect when a scalp is about to reverse."
2. Skill: indicator-forge (read references/01-innovation-framework.md)
   - Apply cross-domain transfer: what domain measures "reversal"?
   - Decomposition: separate trend from cycle, measure cycle exhaustion
3. Skill: indicator-forge (design the indicator)
   - Mathematical definition
   - Pine Script v5 + Python implementation
4. Skill: perp-scalper-pro (integrate as exit signal)
   - Use the new indicator as a trailing stop trigger or TP3 accelerator
5. Output: New indicator integrated into scalping workflow
```

---

## Final notes

The 4 skills form a complete ecosystem for crypto futures trading:

1. **futures-trading-pro** — The foundation (discipline, risk math, journal)
2. **indicator-forge** — The toolbox (novel indicators for confluence)
3. **ai-trade-brain** — The intelligence layer (ML predictions)
4. **perp-scalper-pro** — The execution layer (scalping on 1m/5m)

Each skill is independent and can be used alone. But together, they create a system greater than the sum of its parts — from indicator design to ML-validated, disciplined scalping execution.

The skill ecosystem is now complete. Trade well. Filter everything. Journal every trade. The market will be here tomorrow.
