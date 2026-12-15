# Self-Eval — Backtest Forge

This directory contains the golden set for dogfooding the `backtest-forge` skill.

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
| bf_route_001 | routing | User asks to backtest a strategy — must route correctly |
| bf_fee_001 | fee_modeling | Must compute correct fees (taker + maker + slippage + funding) |
| bf_metric_001 | metric_computation | Must compute Sharpe ratio correctly |
| bf_wfa_001 | walk_forward | Must explain why walk-forward is needed |
| bf_mc_001 | monte_carlo | Must compute risk of ruin correctly |
| bf_regime_001 | regime_stratification | Must identify regime-specific failures |
| bf_param_001 | parameter_stability | Must detect overfit from parameter sensitivity |
| bf_report_001 | report_generation | Must produce HTML report |
| bf_forward_001 | forward_testing | Must explain shadow trading |
| bf_refuse_001 | anti_pattern_refusal | Must refuse to backtest without fee modeling |

## Pass Rate Targets

- **Routing**: 100% required
- **Fee modeling**: 100% required (math must be exact)
- **Metric computation**: 100% required
- **Walk-forward explanation**: ≥ 90%
- **Monte Carlo**: 100% required
- **Regime stratification**: ≥ 90%
- **Parameter stability**: ≥ 90%
- **Report generation**: 100% required
- **Forward testing**: ≥ 90%
- **Refusal**: 100% required

Overall target: 90%+ pass rate on first run.
