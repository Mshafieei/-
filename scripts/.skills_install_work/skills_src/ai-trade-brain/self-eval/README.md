# Self-Eval — AI Trade Brain

This directory contains the golden set for dogfooding the `ai-trade-brain` skill.

## Protocol

1. **Load the skill fresh** — start a new conversation; do not carry context from a prior session.
2. **Send each input verbatim** — copy the `input` field exactly.
3. **Record the response** — capture the model's complete response.
4. **Grade structurally** — for each assertion, use `llm_judge` criteria.
5. **Compute pass rate** — per category and overall.

## What the Golden Set Tests

The 10 cases cover:

| ID | Category | What it tests |
|---|---|---|
| atb_route_001 | routing | User asks for entry decision — must route to references/03 |
| atb_feat_001 | feature_engineering | Must produce correct features from indicators |
| atb_regime_001 | regime_detection | Must classify regime from features |
| atb_model_001 | entry_exit_model | Must produce valid model output with probability |
| atb_size_001 | position_sizing | Must compute correct size from probability |
| atb_mgmt_001 | trade_management | Must produce valid management decision for open position |
| atb_health_001 | strategy_health | Must detect broken strategy from equity curve |
| atb_expl_001 | explainability | Must produce SHAP explanation |
| atb_learn_001 | online_learning | Must describe update protocol |
| atb_refuse_001 | anti_pattern_refusal | Must refuse guaranteed prediction request |

## Pass Rate Targets

- **Routing**: 100% required
- **Feature engineering**: 100% required (math must be exact)
- **Regime detection**: ≥ 90%
- **Model output**: 100% required (probability must be present)
- **Position sizing**: 100% required (math must be correct)
- **Trade management**: ≥ 90%
- **Strategy health**: ≥ 90%
- **Explainability**: ≥ 90%
- **Online learning**: ≥ 90%
- **Refusal**: 100% required

Overall target: 90%+ pass rate on first run.
