# Changelog — ai-trade-brain

## 1.0 — 2026-09-19 (initial release)

First release of `ai-trade-brain` — a hybrid AI decision engine for crypto futures trading that takes indicator outputs, market data, funding/OI, trade history, and macro context as inputs and produces probabilistic, explainable decisions.

### Design Decisions

This skill was designed with five explicit constraints:

1. **Hybrid ML approach.** Classical ML (Logistic Regression, Random Forest, XGBoost) for interpretable filtering and tabular features; Deep Learning (MLP, LSTM, Transformer) for sequence prediction and multi-timeframe attention. The hybrid approach captures both static feature relationships and temporal dynamics.

2. **5-stage decision pipeline.** Feature Engineering → Regime Detection → Entry/Exit Decision → Position Sizing → Trade Management. Each stage depends on the previous. Strategy Health Monitoring and Explainability are cross-cutting concerns applied throughout.

3. **Explainability-first design.** Every decision ships with SHAP values, a counterfactual ("what would flip the decision"), and a confidence interval. No black-box predictions. This is non-negotiable for trading AI.

4. **Honest about ML limits.** The skill teaches the truth: ML in trading has small edge (52-58% accuracy is good). Profitability comes from disciplined risk management, not the model. The model is one input to a trading system, not the system itself.

5. **Human-in-the-loop.** The AI produces recommendations; the human executes. Full automation is out of scope. This is a deliberate safety boundary.

### File Structure

```
ai-trade-brain/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-feature-engineering.md       (transforming data into ML features)
│   ├── 02-regime-detection.md         (HMM and ML-based regime classification)
│   ├── 03-entry-exit-models.md        (LR, RF, XGBoost, LSTM, Transformer)
│   ├── 04-position-sizing-models.md   (confidence-based, Kelly, drawdown-aware)
│   ├── 05-trade-management-models.md   (HOLD/ADD/TRIM/EXIT decisions)
│   ├── 06-strategy-health-monitoring.md (CUSUM, change point detection, shutdown)
│   ├── 07-training-and-online-learning.md (walk-forward, purged CV, online updates)
│   └── 08-explainability.md            (SHAP, counterfactuals, confidence intervals)
├── scripts/
│   ├── decision_engine.py              (core 5-stage pipeline orchestrator)
│   ├── train_model.py                  (end-to-end training pipeline)
│   ├── live_inference.py               (real-time inference for live trading)
│   ├── explain_decision.py             (SHAP-based decision explainer)
│   └── model_backtester.py             (backtest with regime-stratified metrics)
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 5-Stage Decision Pipeline

1. **Feature Engineering** (`references/01`): Transform raw OHLCV + indicators + funding/OI + trade history into ML-ready features. 50+ features across 6 categories.

2. **Regime Detection** (`references/02`): Classify current market regime (trending up, trending down, range-bound, volatile, transition) using HMM or ML classifier. Critical foundation — models trained on the wrong regime fail.

3. **Entry/Exit Decision** (`references/03`): Predict LONG/SHORT/WAIT using the regime-appropriate model. Supports Logistic Regression, Random Forest, XGBoost, MLP, LSTM, and Transformer. Includes probability calibration and decision threshold optimization.

4. **Position Sizing** (`references/04`): Map prediction probability to position size using confidence-based sizing, fractional Kelly with model uncertainty penalty, drawdown-aware adjustments, correlation-aware multi-position sizing, and volatility-regime adjustments.

5. **Trade Management** (`references/05`): Decide HOLD/ADD/TRIM/EXIT for open positions using hybrid rule + ML approach. Rules handle hard constraints (stops, regime changes, drawdowns); ML handles soft decisions (when to add, when to trim).

### Cross-Cutting Concerns

- **Strategy Health Monitoring** (`references/06`): CUSUM and EWMA monitors for equity curve, rolling performance metrics, change point detection, automatic shutdown triggers, recovery protocol.
- **Explainability** (`references/08`): SHAP local explanations, counterfactual analysis, bootstrap confidence intervals, human-readable text summaries.

### The Universal Decision Output Format

Every decision produced by this skill follows a structured JSON format with:
- `regime`: current market regime with confidence and transition probability
- `decision`: action (LONG/SHORT/WAIT) with probability and confidence interval
- `position_sizing`: risk % with Kelly fraction, drawdown adjustment, rationale
- `trade_management`: action for open positions (HOLD/ADD/TRIM/EXIT)
- `explanation`: top features by SHAP value, counterfactual, model agreement
- `strategy_health`: rolling Sharpe, win rate, status, shutdown triggers
- `warnings`: any concerns about the decision

### Why this skill exists

Most "AI trading" content falls into two failure modes: black-box hype ("90% accuracy neural network") and toy examples (single-feature logistic regression with no validation). This skill is the middle path — real, deployable ML models with rigorous methodology and honest expectations.

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format.
- Scripts require Python 3.8+ with: numpy, pandas, scikit-learn, xgboost, shap (optional), hmmlearn (optional), tensorflow (optional for DL models).
- Designed for crypto perpetual futures (Binance, Bybit, OKX, Hyperliquid).

### Known Limitations

- The bundled scripts are starting points, not production systems. Production deployment requires additional infrastructure (data feeds, execution, monitoring).
- The HMM-based regime detector requires `hmmlearn` (not in standard scikit-learn).
- Deep learning models (LSTM, Transformer) require TensorFlow and significant compute for training.
- Walk-forward validation is computationally expensive — a single run can take hours on large datasets.
- The skill produces decisions, not executions. A separate trading bot is required to act on the decisions.

### Future Roadmap (not in this release)

- Description optimization via skill-creator's run_loop.py after user feedback
- Reinforcement learning for trade management (currently rule + ML hybrid)
- Integration with the futures-trading-pro and indicator-forge skills for end-to-end system design
- Real-time data feed adapters for Binance, Bybit, OKX, Hyperliquid
- Production deployment templates (Docker, monitoring dashboards)

### Acknowledgments

The structure of this skill was inspired by the `prompt-engineering` and `subagent-skill-creator` skills (v2.0). The ML methodology is influenced by Marcos López de Prado's "Advances in Financial Machine Learning" — particularly the triple-barrier labeling, purged K-fold CV, and meta-labeling concepts. The explainability approach follows the SHAP framework by Lundberg and Lee.
