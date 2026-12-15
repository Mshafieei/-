# 08 — Sibling Skill Registry

This file provides detailed information about each of the 5 sibling skills that Trade Master routes to. For each skill: name, description, when to use, what it produces, key references, and how to invoke.

## Table of Contents

1. futures-trading-pro
2. indicator-forge
3. ai-trade-brain
4. perp-scalper-pro
5. backtest-forge
6. Skill Dependency Graph
7. Skill Capability Matrix

---

## 1. futures-trading-pro

### Description
General trading discipline for crypto futures. Provides the foundational risk math, trading psychology, journal schema, and Catastrophic Mistakes Catalog that all traders need.

### When to Use
- Learning futures trading fundamentals
- Swing trading (1H, 4H, 1D timeframes)
- Risk management and position sizing
- Trading psychology and discipline
- Post-trade journaling and review
- Diagnosing trading mistakes

### What It Produces
- Daily Market Briefing (pre-market routine)
- Trading journal entries (structured)
- Risk management rules
- Mistake diagnosis (from the 30-entry catalog)

### Key References
- `references/01-market-structure.md` — How perps work
- `references/02-technical-analysis.md` — Chart analysis
- `references/03-fundamentals-and-onchain.md` — Funding, OI, on-chain
- `references/04-risk-and-position-sizing.md` — Risk math
- `references/05-trading-psychology.md` — Discipline
- `references/07-catastrophic-mistakes.md` — 30 fatal errors
- `references/08-decision-frameworks.md` — Daily routine + journal

### Bundled Scripts
- `scripts/position_sizer.py` — Position sizing calculator
- `scripts/kelly_calculator.py` — Kelly criterion
- `scripts/risk_of_ruin.py` — Monte Carlo risk of ruin
- `scripts/journal_validator.py` — Journal schema validator
- `scripts/funding_analyzer.py` — Cross-exchange funding

### When Trade Master Routes Here
- User wants to learn fundamentals
- User is swing trading (1H+)
- User needs risk management help
- User wants to journal a trade
- User is diagnosing a losing streak

---

## 2. indicator-forge

### Description
Designs and invents novel trading indicators. Provides 18 novel indicators across 6 families, each with full mathematical derivation, Pine Script v5, and Python implementations.

### When to Use
- Designing a new indicator
- Enhancing existing setups with novel confluence
- Generating Pine Script or Python indicator code
- Assessing if an indicator idea is truly novel

### What It Produces
- Novel indicators with math + Pine Script + Python
- Indicator documentation (README, test cases)
- Novelty assessment reports

### Key References
- `references/01-innovation-framework.md` — How to invent novel indicators
- `references/02-trend-momentum-indicators.md` — ARTF, MTMC, VNTS
- `references/03-smc-ict-indicators.md` — OBQS, LSI, SCI
- `references/04-volume-orderflow-indicators.md` — DDD, VPSC, SMF
- `references/05-funding-oi-indicators.md` — PSI, LCP, CRS
- `references/06-risk-indicators.md` — ARA, CAPS, DRP
- `references/07-ml-math-indicators.md` — RHMM, WTD, ICI
- `references/08-strategy-design-patterns.md` — 5 complete strategies

### Bundled Scripts
- `scripts/generate_pine_template.py` — Pine Script generator
- `scripts/strategy_backtester.py` — Strategy backtester
- `scripts/indicator_novelty_checker.py` — Novelty assessment
- `scripts/indicator_doc_generator.py` — Documentation generator
- `scripts/walk_forward_analyzer.py` — Walk-forward analysis

### When Trade Master Routes Here
- User wants to create a new indicator
- User wants to enhance a strategy with novel confluence
- User asks "is this indicator novel?"
- Build Bot workflow, Stage 2 (Indicator Design)

---

## 3. ai-trade-brain

### Description
Hybrid AI decision engine that produces probabilistic, explainable trading decisions. Uses Classical ML (RF, XGBoost) + Deep Learning (LSTM, Transformer).

### When to Use
- ML-based trade predictions
- Regime detection (HMM)
- Position sizing based on model confidence
- Trade management (HOLD/ADD/TRIM/EXIT)
- Strategy health monitoring
- Explainable AI decisions (SHAP)

### What It Produces
- JSON decisions with probability + explanation
- Trained ML models (pickle files)
- SHAP explanations
- Strategy health reports

### Key References
- `references/01-feature-engineering.md` — Transform data into ML features
- `references/02-regime-detection.md` — HMM-based regime classification
- `references/03-entry-exit-models.md` — LR, RF, XGBoost, LSTM
- `references/04-position-sizing-models.md` — Confidence-based sizing
- `references/05-trade-management-models.md` — HOLD/ADD/TRIM/EXIT
- `references/06-strategy-health-monitoring.md` — Detect broken systems
- `references/07-training-and-online-learning.md` — Walk-forward + online
- `references/08-explainability.md` — SHAP, counterfactuals

### Bundled Scripts
- `scripts/decision_engine.py` — Core 5-stage pipeline
- `scripts/train_model.py` — Training pipeline
- `scripts/live_inference.py` — Real-time inference
- `scripts/explain_decision.py` — SHAP explainer
- `scripts/model_backtester.py` — Backtest with metrics

### When Trade Master Routes Here
- User wants ML predictions
- User wants regime detection
- Build Bot workflow, Stage 4 (ML Enhancement, optional)
- Improve Strategy workflow (regime failure diagnosis)

---

## 4. perp-scalper-pro

### Description
Aggressive scalping system specialized for 1m/5m timeframes. 6 setups, 5 mandatory filters, 3-tier TP structure, aggressive risk model.

### When to Use
- Scalping on 1m or 5m charts
- Quick in-and-out trades (5-15 min hold)
- Aggressive risk (2-3% per trade)
- Generating JSON signals for automation

### What It Produces
- JSON signals with side, entry, stop, 3 TPs, position size
- Filter status (all 5 must pass)
- Setup type identification

### Key References
- `references/01-scalping-mechanics.md` — Fee math, sessions
- `references/02-setup-catalog.md` — 6 setups
- `references/03-entry-signals.md` — Pine + Python code
- `references/04-tp-sl-management.md` — 3-tier TP structure
- `references/05-filters-and-gates.md` — 5 mandatory filters
- `references/06-aggressive-risk-model.md` — 2-3% risk
- `references/07-integration-with-ecosystem.md` — Sibling integration

### Bundled Scripts
- `scripts/scalping_signal_generator.py` — Main signal generator
- `scripts/tp_sl_calculator.py` — TP/SL computation
- `scripts/filter_check.py` — 5 filters
- `scripts/daily_pnl_tracker.py` — Daily P&L

### When Trade Master Routes Here
- User wants scalping signals (1m/5m)
- Build Bot workflow, Stage 3 (Strategy Design, if scalping)
- Live Analysis workflow (if scalping style)

---

## 5. backtest-forge

### Description
Complete testing and backtesting system. 4 test types, 5 validation methods, full fee modeling, advanced metrics. The final gate before going live.

### When to Use
- Testing a strategy file
- Backtesting with realistic fee modeling
- Walk-forward analysis
- Monte Carlo risk-of-ruin estimation
- Parameter stability analysis
- Regime-stratified backtesting
- Forward test (shadow trading)

### What It Produces
- HTML/JSON/Markdown reports
- Test results (unit, integration, backtest, forward)
- Validation results (WFA, Monte Carlo, K-fold, stability, regime)
- Go/No-Go recommendation

### Key References
- `references/01-testing-methodology.md` — 4-type testing pyramid
- `references/02-fee-slippage-modeling.md` — Full cost modeling
- `references/03-advanced-metrics.md` — Sharpe, Sortino, Monte Carlo
- `references/04-walk-forward-analysis.md` — Overfit prevention
- `references/05-monte-carlo-and-cv.md` — Risk-of-ruin
- `references/06-regime-stratified-backtest.md` — Per-regime metrics
- `references/07-parameter-stability.md` — Overfit detection
- `references/08-forward-testing.md` — Shadow trading

### Bundled Scripts
- `scripts/test_runner.py` — Main test orchestrator
- `scripts/backtest_engine.py` — Backtesting with fees
- `scripts/monte_carlo_simulator.py` — 10,000 simulations
- `scripts/walk_forward_analyzer.py` — WFA
- `scripts/report_generator.py` — HTML reports

### When Trade Master Routes Here
- User wants to test/backtest a strategy
- Build Bot workflow, Stage 5 (Testing)
- Test Bot workflow (entire workflow)
- Improve Strategy workflow, Stage 4 (Re-test)

---

## 6. Skill Dependency Graph

```
                    ┌─────────────────┐
                    │  trade-master   │
                    │  (orchestrator) │
                    └────────┬────────┘
                             │
        ┌────────┬───────────┼───────────┬────────┐
        ↓        ↓           ↓           ↓        ↓
┌───────────┐ ┌──────────┐ ┌──────────┐ ┌──────┐ ┌──────────┐
│ indicator │ │ ai-trade │ │ perp-    │ │fut-  │ │backtest- │
│ -forge    │ │ -brain   │ │ scalper  │ │trades│ │forge     │
│           │ │          │ │ -pro     │ │-pro  │ │          │
│ Creates   │ │ ML       │ │ 1m/5m    │ │Disci-│ │ Tests    │
│ indicators│ │ models   │ │ scalping │ │pline │ │ strategies│
└───────────┘ └──────────┘ └──────────┘ └──────┘ └──────────┘
      │              │            │           │          │
      │              ↓            │           │          │
      │         Uses indicators   │           │          │
      │              │            ↓           ↓          │
      └──────────────┴──→ Provides confluence & discipline │
                                       │                  │
                                       ↓                  │
                                  Strategies ←────────────┘
                                       │
                                       ↓
                                  backtest-forge
                                  (validates)
```

### Dependencies

- **ai-trade-brain** can use indicators from **indicator-forge**
- **perp-scalper-pro** can use indicators from **indicator-forge**
- **perp-scalper-pro** enforces discipline from **futures-trading-pro**
- **backtest-forge** validates strategies from any skill
- **trade-master** routes to all 5 skills

---

## 7. Skill Capability Matrix

| Task | futures-trading-pro | indicator-forge | ai-trade-brain | perp-scalper-pro | backtest-forge |
|---|---|---|---|---|---|
| Design indicators | ✗ | ✓ | ✗ | ✗ | ✗ |
| Design strategies | ✓ (swing) | ✗ | ✗ | ✓ (scalp) | ✗ |
| ML predictions | ✗ | ✗ | ✓ | ✗ | ✗ |
| 1m/5m scalping | ✗ | ✗ | ✗ | ✓ | ✗ |
| Swing trading | ✓ | ✗ | ✗ | ✗ | ✗ |
| Backtesting | ✗ | ✗ | ✗ | ✗ | ✓ |
| Walk-forward analysis | ✗ | ✗ | ✗ | ✗ | ✓ |
| Monte Carlo | ✗ | ✗ | ✗ | ✗ | ✓ |
| Risk management | ✓ | ✗ | ✓ (sizing) | ✓ (aggressive) | ✗ |
| Trading psychology | ✓ | ✗ | ✗ | ✗ | ✗ |
| Journal schema | ✓ | ✗ | ✗ | ✗ | ✗ |
| Regime detection | ✗ | ✗ | ✓ | ✗ | ✗ |
| Fee modeling | ✗ | ✗ | ✗ | ✗ | ✓ |
| Pine Script generation | ✗ | ✓ | ✗ | ✓ | ✗ |
| HTML reports | ✗ | ✗ | ✗ | ✗ | ✓ |
| Explainability (SHAP) | ✗ | ✗ | ✓ | ✗ | ✗ |
| Forward testing | ✗ | ✗ | ✗ | ✗ | ✓ |
| Education (beginner) | ✓ | ✗ | ✗ | ✗ | ✗ |
| Education (advanced) | ✓ | ✓ | ✓ | ✓ | ✓ |

### How to use this matrix

When Trade Master detects a user's intent, it checks this matrix to determine which skill(s) can handle the task:

1. If only one skill can handle it → route directly
2. If multiple skills can handle it → route to the most specialized one
3. If no skill can handle it → inform the user

---

## Final notes

The Sibling Skill Registry is the reference Trade Master uses for routing. By knowing each skill's capabilities, Trade Master can make intelligent routing decisions and avoid sending users to the wrong skill.

The skill is now complete. Trade Master is the conductor that orchestrates the 5-skill ecosystem, making it accessible through natural language intent detection and structured workflows.
