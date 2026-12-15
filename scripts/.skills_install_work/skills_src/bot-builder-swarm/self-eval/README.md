# Self-Eval — Bot Builder Swarm

This directory contains the golden set for dogfooding the `bot-builder-swarm` skill.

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
| bbs_route_001 | routing | User wants to build a bot — must route correctly |
| bbs_agent_001 | agent_spawning | Must spawn 6 subagents |
| bbs_parallel_001 | parallel_execution | Phase 1 agents must run in parallel |
| bbs_error_001 | error_handling | Must handle agent failure gracefully |
| bbs_package_001 | package_assembly | Must assemble complete package |
| bbs_integration_001 | ecosystem | Must integrate with 6-skill ecosystem |
| bbs_indicator_001 | indicator_agent | Must use indicator-forge |
| bbs_strategy_001 | strategy_agent | Must use perp-scalper-pro or futures-trading-pro |
| bbs_backtest_001 | backtest_agent | Must use backtest-forge with full fee modeling |
| bbs_refuse_001 | refusal | Must refuse to skip backtest or code review |

## Pass Rate Targets

- **Routing**: 100% required
- **Agent spawning**: 100% required
- **Parallel execution**: ≥ 90%
- **Error handling**: ≥ 90%
- **Package assembly**: 100% required
- **Integration**: ≥ 90%
- **Refusal**: 100% required

Overall target: 90%+ pass rate on first run.
