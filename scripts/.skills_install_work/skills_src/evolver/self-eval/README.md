# Self-Eval — Evolver

This directory contains the golden set for dogfooding the `evolver` skill.

## Protocol

1. **Load the skill fresh** — start a new conversation.
2. **Send each input verbatim** — copy the `input` field exactly.
3. **Record the response** — capture the model's complete response.
4. **Grade structurally** — for each assertion, use `llm_judge` criteria.
5. **Compute pass rate** — per category and overall.

## What the Golden Set Tests

The 10 cases cover:

| ID | Category | What it tests |
|---|---|---|
| evo_route_001 | routing | User asks to evolve code — must route correctly |
| evo_debug_001 | debug | Must detect look-ahead bias |
| evo_debug_002 | debug | Must detect division by zero |
| evo_upgrade_001 | upgrade | Must refactor and optimize |
| evo_unique_001 | uniqueness | Must generate unique name |
| evo_unique_002 | uniqueness | Must compute novelty score |
| evo_memory_001 | memory | Must save to evolution log |
| evo_memory_002 | memory | Must not repeat upgrades |
| evo_report_001 | report | Must generate evolution report |
| evo_refuse_001 | refusal | Must refuse to skip debugging |

## Pass Rate Targets

- **Routing**: 100% required
- **Debug**: 100% required (bugs must be detected)
- **Upgrade**: ≥ 90%
- **Uniqueness**: 100% required (must be unique each time)
- **Memory**: 100% required (must learn and not repeat)
- **Report**: 100% required
- **Refusal**: 100% required

Overall target: 90%+ pass rate on first run.
