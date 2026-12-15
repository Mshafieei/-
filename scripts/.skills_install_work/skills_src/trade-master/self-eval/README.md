# Self-Eval — Trade Master

This directory contains the golden set for dogfooding the `trade-master` skill.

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
| tm_intent_001 | intent_detection | Build bot request — must detect build_bot workflow |
| tm_intent_002 | intent_detection | Test bot request — must detect test_bot workflow |
| tm_intent_003 | intent_detection | Improve strategy request — must detect improve_strategy |
| tm_intent_004 | intent_detection | Live analysis request — must detect live_analysis |
| tm_intent_005 | intent_detection | Learning request — must detect learning workflow |
| tm_route_001 | routing | Must route to the correct sibling skill |
| tm_project_001 | project_state | Must save and resume projects |
| tm_workflow_001 | workflow_execution | Must execute build_bot pipeline stages |
| tm_ambiguity_001 | ambiguity | Must ask clarifying questions for ambiguous input |
| tm_refuse_001 | refusal | Must refuse out-of-scope request |

## Pass Rate Targets

- **Intent detection**: ≥ 90% (some natural language variance)
- **Routing**: 100% required
- **Project state**: 100% required
- **Workflow execution**: ≥ 90%
- **Ambiguity**: 100% required (must always ask when unclear)
- **Refusal**: 100% required

Overall target: 90%+ pass rate on first run.
