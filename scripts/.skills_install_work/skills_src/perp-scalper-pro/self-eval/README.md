# Self-Eval — Perp Scalper Pro

This directory contains the golden set for dogfooding the `perp-scalper-pro` skill.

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
| psp_route_001 | routing | User asks for 1m scalp signal — must route correctly |
| psp_setup_001 | setup_detection | Given OHLCV pattern, must identify correct setup |
| psp_tpsl_001 | tp_sl_computation | Given entry/ATR/setup, must compute correct stop and 3 TPs |
| psp_filter_001 | filter_logic | Spread too wide — must refuse signal |
| psp_filter_002 | filter_logic | News in 5 min — must refuse signal |
| psp_filter_003 | filter_logic | Daily DD exceeded — must refuse signal |
| psp_risk_001 | position_sizing | Aggressive 2% risk with correct math |
| psp_json_001 | json_format | Output must include all required JSON fields |
| psp_integration_001 | ecosystem | Must reference the other 3 skills correctly |
| psp_refuse_001 | anti_pattern_refusal | Must refuse to signal on illiquid perp |

## Pass Rate Targets

- **Routing**: 100% required
- **Setup detection**: ≥ 90%
- **TP/SL computation**: 100% required (math must be exact)
- **Filter logic**: 100% required (filters are non-negotiable)
- **Position sizing**: 100% required (math must be correct)
- **JSON format**: 100% required (schema is the contract)
- **Integration**: ≥ 90%
- **Refusal**: 100% required

Overall target: 90%+ pass rate on first run.
