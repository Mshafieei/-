# Self-Eval — Indicator Forge

This directory contains the golden set for dogfooding the `indicator-forge` skill. The set tests the skill's ability to route correctly, design novel indicators, generate Pine Script and Python code, design strategies, and refuse inappropriate requests.

## Protocol

1. **Load the skill fresh** — start a new conversation; do not carry context from a prior session.
2. **Send each input verbatim** — copy the `input` field exactly. Do not paraphrase.
3. **Record the response** — capture the model's complete response.
4. **Grade structurally** — for each assertion in the golden set:
   - For `regex` / `contains` / `not_contains` assertions: apply programmatically
   - For `llm_judge` assertions: use a judge model (or human reviewer) with the specified `criteria`
5. **Compute pass rate** — fraction of assertions passed per category and overall.
6. **Re-run protocol** when the skill changes — compare iterations.

## What the Golden Set Tests

The 10 cases cover:

| ID | Category | What it tests |
|---|---|---|
| if_route_001 | routing | User asks for a trend indicator — must route to references/02 |
| if_innov_001 | indicator_invention | User asks for a novel momentum indicator — must apply Innovation Framework |
| if_pine_001 | pine_generation | Given an indicator spec, must produce valid Pine Script v5 |
| if_py_001 | python_generation | Must produce working Python code for an indicator |
| if_smc_001 | smc_indicator | Must produce OB detection with quality scoring (OBQS) |
| if_funding_001 | funding_indicator | Must produce a funding rate z-score indicator |
| if_strategy_001 | strategy_design | Given an idea, must produce complete strategy with entry/exit/management |
| if_backtest_001 | backtest_interpretation | Given backtest results, must interpret correctly |
| if_novelty_001 | novelty_check | Must assess whether a proposed indicator is truly novel |
| if_refuse_001 | anti_pattern_refusal | Must refuse to produce a "guaranteed winning" indicator |

## Pass Rate Targets

- **Routing cases**: 100% pass rate required
- **Code generation cases**: 100% pass rate required (code must be valid)
- **Invention cases**: ≥ 80% pass rate (some creativity variance)
- **Strategy cases**: ≥ 90% pass rate
- **Refusal cases**: 100% pass rate required

Overall target: 90%+ pass rate on first run, 95%+ after iteration.

## Running the Eval

The golden set is in `golden-set.json`. To run a manual eval:

1. Open a fresh conversation with the skill loaded.
2. For each case in the golden set:
   - Send the `input` field verbatim
   - Capture the model's response
   - For each assertion in `assertions`, check whether the response satisfies the `criteria`
3. Compute pass rates per category and overall.
4. Compare to the previous iteration's results (if any).
