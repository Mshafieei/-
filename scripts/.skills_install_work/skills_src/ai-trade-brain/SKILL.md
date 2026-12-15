---
name: ai-trade-brain
description: >-
  Hybrid AI decision engine for crypto futures trading that takes indicator outputs, market data, funding/OI, trade history, and macro context as inputs and produces probabilistic, explainable decisions. Covers the full decision pipeline: regime detection → entry/exit prediction → position sizing → trade management → strategy health monitoring. Uses a hybrid of Classical ML (Random Forest, Gradient Boosting, Logistic Regression) for interpretable filtering and Deep Learning (LSTM, Transformer) for sequence prediction. Supports both batch training (walk-forward) and online learning (incremental updates from each new trade). Every decision ships with a probability, a confidence interval, and a SHAP-based explanation of which features drove the decision. Use this skill whenever the user mentions AI for trading, machine learning models, neural networks for trading decisions, automated decision systems, trade classification, position sizing AI, regime detection ML, strategy health monitoring, model training, or any "should the AI tell me to enter this trade" question — even if they only say "build me an AI trader" or "can ML predict my entries."
---

# AI Trade Brain — The Hybrid Decision Engine for Crypto Futures

This skill is a decision engine, not a trading bot. It produces decisions (LONG / SHORT / WAIT) with probabilities and explanations. It does not execute trades. The user remains in the loop — they receive the AI's recommendation and decide whether to act on it. This design choice is deliberate: AI in trading should augment human judgment, not replace it.

## Why this skill exists

Most "AI trading" content falls into two failure modes:

1. **Black-box hype** — "Our neural network predicts the market with 90% accuracy." This is marketing, not engineering. Real ML models in trading have accuracies of 52-58% (anything higher is curve-fit). The skill teaches the honest math: predictive edge is small, must be calibrated, and must be combined with disciplined risk management to be profitable.

2. **Toy examples** — A scikit-learn logistic regression on RSI as a single feature, with no walk-forward validation, no fee modeling, no regime awareness. This is ML-as-tutorial, not ML-as-trading. The skill enforces rigorous practice: feature engineering, walk-forward, fee/slippage modeling, regime stratification.

This skill is the middle path. It produces real, deployable ML models that have been trained and validated properly. It is honest about the limits of ML in markets (no guaranteed predictions, edge is small, regimes shift). It is rigorous about methodology (purged K-fold CV, probability calibration, walk-forward). It is explainable (every decision comes with SHAP values and counterfactuals).

## Scope — what this skill covers and what it does not

**In scope:**
- Crypto perpetual futures (Binance, Bybit, OKX, Hyperliquid)
- Hybrid ML: Classical (LR, RF, XGBoost) + Deep Learning (MLP, LSTM, Transformer)
- 5 decision types: Entry/Exit, Position Sizing, Trade Management, Regime Detection, Strategy Health
- Feature engineering from indicators, OHLCV, funding/OI, trade history, macro context
- Walk-forward training and online learning
- Decision explainability (SHAP, LIME, counterfactuals)
- Model monitoring and strategy shutdown protocols

**Out of scope (refuse and redirect):**
- "Build me a guaranteed profitable AI" — Refuse. No ML model guarantees profit. The skill teaches the honest math.
- Fully autonomous trading without human oversight — Refuse. The skill produces decisions; the human executes. This is a deliberate safety boundary.
- High-frequency trading (sub-second) — The skill is for decisions on 1-minute to daily timeframes. HFT requires infrastructure beyond this skill.
- "Predict the price of BTC tomorrow" as a number — Refuse. The skill produces probabilistic decisions (LONG/SHORT/WAIT with probabilities), not point predictions.
- Trading without a documented system — Refuse. ML amplifies the underlying system. Without a system, ML amplifies noise.

## The 5-Stage Decision Pipeline

Every decision produced by this skill follows a five-stage pipeline. Skipping stages produces broken output.

```
┌─────────────────────────────────────────────────────────┐
│ STAGE 1: FEATURE ENGINEERING                            │
│   Transform raw data (OHLCV, indicators, funding/OI,   │
│   trade history) into ML-ready features                 │
│   See references/01-feature-engineering.md              │
├─────────────────────────────────────────────────────────┤
│ STAGE 2: REGIME DETECTION                               │
│   Classify current market regime (trending/ranging/     │
│   volatile/transition) using HMM or ML classifier     │
│   See references/02-regime-detection.md                 │
├─────────────────────────────────────────────────────────┤
│ STAGE 3: ENTRY/EXIT DECISION                            │
│   Predict LONG/SHORT/WAIT using the model trained for   │
│   the current regime (different models per regime)     │
│   See references/03-entry-exit-models.md                │
├─────────────────────────────────────────────────────────┤
│ STAGE 4: POSITION SIZING                                │
│   Map prediction probability to position size using     │
│   confidence-based sizing, fractional Kelly, and        │
│   drawdown-aware adjustments                            │
│   See references/04-position-sizing-models.md           │
├─────────────────────────────────────────────────────────┤
│ STAGE 5: TRADE MANAGEMENT (if position open)            │
│   Decide HOLD/ADD/TRIM/EXIT for open positions using    │
│   Q-learning or rule-based hybrid                       │
│   See references/05-trade-management-models.md         │
└─────────────────────────────────────────────────────────┘
```

Plus two cross-cutting concerns:

- **Strategy Health Monitoring** (`references/06`) — Runs continuously to detect when the model has degraded and the strategy should be shut down.
- **Explainability** (`references/08`) — Every decision output includes a SHAP-based explanation of why the model decided what it decided.

## Decision Tree — Which Reference to Read

Start at the top. Take the first match.

```
Is the user asking how to prepare data for ML?
  → YES → references/01-feature-engineering.md

Is the user asking about regime detection?
  → YES → references/02-regime-detection.md

Is the user asking about the core entry/exit model?
  → YES → references/03-entry-exit-models.md

Is the user asking about position sizing based on model confidence?
  → YES → references/04-position-sizing-models.md

Is the user asking about managing an open position with AI?
  → YES → references/05-trade-management-models.md

Is the user asking how to detect if their strategy is broken?
  → YES → references/06-strategy-health-monitoring.md

Is the user asking about training, walk-forward, or online learning?
  → YES → references/07-training-and-online-learning.md

Is the user asking why the model made a specific decision?
  → YES → references/08-explainability.md

Is the user asking to use the bundled scripts?
  → YES → See Bundled Scripts section below
```

## Reference Routing Table

| When the user wants… | Read this |
|---|---|
| Transform indicators and market data into ML features | `references/01-feature-engineering.md` |
| Detect market regime before applying the entry model | `references/02-regime-detection.md` |
| Build the core entry/exit classifier (LONG/SHORT/WAIT) | `references/03-entry-exit-models.md` |
| Size positions based on model confidence | `references/04-position-sizing-models.md` |
| Manage open positions (HOLD/ADD/TRIM/EXIT) with AI | `references/05-trade-management-models.md` |
| Monitor strategy health and detect degradation | `references/06-strategy-health-monitoring.md` |
| Train models with walk-forward and online updates | `references/07-training-and-online-learning.md` |
| Explain AI decisions with SHAP and counterfactuals | `references/08-explainability.md` |

**Reading rule:** If the user wants to build a complete AI trading system, read references 01 through 08 in order. They form a pipeline — each stage depends on the previous.

## The Universal Decision Output Format

Every decision produced by this skill follows this format. Consistency is enforced.

```json
{
  "timestamp": "2024-09-19T14:30:00Z",
  "model_version": "v1.2.3",
  "regime": {
    "label": "trending_up",
    "confidence": 0.78,
    "transition_probability": 0.04
  },
  "decision": {
    "action": "LONG",
    "probability": 0.67,
    "confidence_interval": [0.58, 0.75],
    "threshold_met": true,
    "expected_value_R": 0.42
  },
  "position_sizing": {
    "risk_pct": 1.2,
    "size_multiplier": 1.2,
    "kelly_fraction": 0.18,
    "drawdown_adjustment": 1.0,
    "rationale": "High-confidence trend signal with positive Kelly. No drawdown penalty."
  },
  "trade_management": {
    "action": "ENTER",
    "stop_distance_atr": 1.5,
    "target_r_multiple": 2.5,
    "trailing_trigger_r": 1.0
  },
  "explanation": {
    "top_features": [
      {"name": "rsi_state_oversold_then_reversing", "shap_value": 0.18, "direction": "positive"},
      {"name": "funding_z_score", "shap_value": 0.12, "direction": "positive"},
      {"name": "oi_momentum_5bar", "shap_value": 0.09, "direction": "positive"}
    ],
    "counterfactual": "If funding_z_score were below 1.0 instead of 1.8, the decision would flip to WAIT.",
    "model_agreement": "Both RF and LSTM models agree on LONG (RF: 0.71, LSTM: 0.63)."
  },
  "strategy_health": {
    "rolling_sharpe_30d": 1.4,
    "rolling_win_rate_30d": 0.48,
    "status": "healthy",
    "shutdown_triggers_active": 0
  },
  "warnings": []
}
```

This format is the contract between the AI and the user. Every component is mandatory (though some can be null if not applicable, e.g., `trade_management` when no position is open).

## Anti-Patterns to Refuse on Sight

1. **"Build a guaranteed winning AI"** — Refuse. No ML model guarantees profit. Markets are adversarial; edges are small and decay. The skill teaches the honest math.

2. **Black-box deployment** — Refuse. An AI that produces decisions without explanations is dangerous. Every decision must ship with SHAP values and a counterfactual.

3. **Single-model deployment** — Refuse. A single model has mode collapse risk. Use an ensemble (RF + XGBoost + LSTM) and require agreement.

4. **No walk-forward validation** — Refuse. A model trained on all data and validated on the same data is curve-fit. Walk-forward is mandatory.

5. **No regime stratification** — Refuse. A model trained on all regimes averages effects. Train per-regime models or include regime as a feature.

6. **Online learning without monitoring** — Refuse. Online updates can drift the model in bad directions if not monitored. Always pair online learning with drift detection.

7. **Trading without human-in-the-loop** — Refuse. The AI produces recommendations; the human executes. Full automation is out of scope for this skill.

8. **Using raw indicator values as features** — Refuse. Raw RSI = 47 means nothing. Features must be engineered: "RSI crossed above 30 in last 3 bars" is a feature.

## Bundled Scripts

This skill ships five Python scripts in `scripts/`. All require Python 3.8+ with numpy/pandas/scikit-learn/xgboost/shap.

| Script | What it does |
|---|---|
| `scripts/decision_engine.py` | The core decision engine. Input: market data + indicators + position state. Output: JSON decision with action, probability, sizing, management, explanation. Orchestrates the 5-stage pipeline. |
| `scripts/train_model.py` | End-to-end training pipeline. Input: historical data + indicator config + labeling method. Output: trained model artifacts + training report. Handles feature engineering, purged K-fold CV, walk-forward, calibration. |
| `scripts/live_inference.py` | Real-time inference for live trading. Subscribes to data feed, computes features, runs model, outputs decisions to a queue. |
| `scripts/explain_decision.py` | SHAP-based decision explainer. Input: model + prediction instance. Output: feature contributions, counterfactual, confidence interval, formatted text explanation. |
| `scripts/model_backtester.py` | Backtests a trained model's decisions. Models fees, slippage, funding. Outputs regime-stratified performance report. |

These scripts are deterministic helpers — they enforce the methodology. The model design and feature engineering remain the human's job.

## Workflow Example (end-to-end)

User says: *"I have RSI, MACD, EMA(20), EMA(50), and ATR on BTC perp 1H. Build me an AI that decides LONG/SHORT/WAIT."*

What you do:

1. **Classify** — Full pipeline. Read all 8 reference files in order.
2. **Feature engineering** — Transform the 5 indicators into ML features:
   - `rsi_state` (categorical: oversold / neutral / overbought)
   - `rsi_slope_3bar` (continuous)
   - `macd_histogram_sign` (categorical: positive / negative)
   - `macd_histogram_slope_3bar` (continuous)
   - `ema_20_above_50` (binary)
   - `ema_distance_pct` (continuous: how far above/below)
   - `atr_percentile_90d` (continuous)
   - Plus price/volume features and funding/OI features (if available)
3. **Labeling** — Apply the triple-barrier method: label a bar as LONG if price hits +2R before -1R or time expiry.
4. **Regime detection** — Train a 3-state HMM (trending up, ranging, trending down) on returns.
5. **Entry/exit model** — Train per-regime Random Forest + XGBoost. Use the regime-appropriate model at inference.
6. **Walk-forward** — Train on 6 months, test on 1 month, roll forward. Report out-of-sample metrics.
7. **Calibration** — Apply Platt scaling to convert RF scores to calibrated probabilities.
8. **Position sizing** — Implement confidence-based sizing with fractional Kelly.
9. **Trade management** — Define HOLD/ADD/TRIM/EXIT rules (rule-based for v1, Q-learning for v2).
10. **Strategy health** — Set up rolling Sharpe monitoring with shutdown at < 0.5 Sharpe for 30 days.
11. **Explainability** — Wire SHAP into every decision output.
12. **Deploy** — Run `scripts/decision_engine.py` in shadow mode for 2 weeks before live trading.

The user receives a working AI trading decision system with calibrated probabilities, regime awareness, and full explainability.

## When the user brings an existing AI model

If the user pastes a model and says "improve this" or "why is this losing money," run this diagnostic:

1. **Check the features** — Are they engineered or raw? Raw indicator values are useless.
2. **Check the labels** — Are they properly labeled (triple-barrier) or just next-bar return?
3. **Check the validation** — Walk-forward? Purged K-fold? Or just train/test split (which leaks data)?
4. **Check for regime awareness** — Does the model know the regime? Or is it averaging across regimes?
5. **Check the calibration** — Are the probabilities calibrated? An uncalibrated RF says "80%" when reality is 55%.
6. **Check the explainability** — Can the model explain its decisions? If not, it is a black box.
7. **Check the monitoring** — Is there drift detection? Strategy health monitoring?

Most failing AI models fail on points 1, 3, or 5. Fix these first.

## Final reminder

The model reading this skill is smart. The trader using it is smart. Do not over-promise. ML in trading has small edge (52-58% accuracy is good). The profitability comes from disciplined risk management, not from the model. The model is one input to a trading system — not the system itself.

A trader who internalizes this skill does not need the skill anymore — they have become the skill. The skill's job is to be there during the gap between knowing ML and deploying it responsibly in adversarial markets.

Calibrate honestly. Walk-forward always. Explain every decision. The market will be here tomorrow.
