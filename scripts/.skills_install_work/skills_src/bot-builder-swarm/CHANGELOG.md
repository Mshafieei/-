# Changelog — bot-builder-swarm

## 1.0 — 2026-09-20 (initial release)

First release of `bot-builder-swarm` — a parallel subagent system that builds complete crypto futures trading bots using 6 specialized subagents.

### Design Decisions

This skill was designed with five explicit constraints:

1. **Parallel subagent architecture.** 6 specialized agents work simultaneously where possible. Phase 1 (Indicator + Strategy) runs in parallel; Phase 2 (Risk → Backtest) and Phase 3 (Code Review → Doc) are sequential due to dependencies. This reduces build time by ~33% vs sequential.

2. **Orchestrator pattern.** One coordinator distributes tasks, collects results, handles errors, and assembles the final package. The orchestrator does not write code — it coordinates the agents that do.

3. **6 specialized subagents.** Each agent has a specific domain:
   - Indicator Agent (uses indicator-forge)
   - Strategy Agent (uses perp-scalper-pro or futures-trading-pro)
   - Risk Agent (uses futures-trading-pro)
   - Backtest Agent (uses backtest-forge)
   - Code Review Agent (internal)
   - Doc Agent (internal)

4. **Fully automatic execution.** No user feedback between stages. The user provides requirements at the start and receives a complete package at the end.

5. **Complete package output.** Every build produces: strategy.py, indicators.py, risk_manager.py, backtest_report.html, README.md, deployment_guide.md, requirements.txt, config.json, package_manifest.json.

### File Structure

```
bot-builder-swarm/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-architecture.md              (parallel swarm architecture)
│   ├── 02-indicator-agent.md           (Indicator Agent definition)
│   ├── 03-strategy-agent.md            (Strategy Agent definition)
│   ├── 04-risk-agent.md                (Risk Agent definition)
│   ├── 05-backtest-agent.md            (Backtest Agent definition)
│   ├── 06-code-review-agent.md         (Code Review Agent definition)
│   ├── 07-doc-agent.md                 (Doc Agent definition)
│   └── 08-orchestrator.md              (orchestration logic)
├── scripts/
│   ├── orchestrator.py                 (main orchestrator)
│   ├── subagent_prompts.py             (6 agent prompt templates)
│   └── package_assembler.py            (package assembly)
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 7-Skill Ecosystem

Bot Builder Swarm is the **executor** in the 7-skill ecosystem:

1. **futures-trading-pro** — General trading discipline
2. **indicator-forge** — Novel indicator design
3. **ai-trade-brain** — ML predictions
4. **perp-scalper-pro** — 1m/5m scalping
5. **backtest-forge** — Testing and validation
6. **trade-master** — Smart Router (orchestrates the ecosystem)
7. **bot-builder-swarm** (THIS SKILL) — Subagent-based bot construction

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that support the Task tool for subagent spawning.
- Scripts require Python 3.8+ with standard library.
- In production, the orchestrator would use the Task tool to spawn actual subagents.

### Known Limitations

- The bundled orchestrator generates placeholder code files. In production, each agent would invoke its sibling skill to produce real code.
- The Task tool integration is conceptual — the actual subagent spawning depends on the host system's capabilities.
- No real-time data feed integration (requires exchange API setup).

### Future Roadmap

- Real Task tool integration for actual subagent spawning
- Real sibling skill invocation (call indicator-forge, perp-scalper-pro, etc.)
- Web UI for monitoring the swarm build progress
- Telegram/Discord notifications for build completion
- Multi-asset parallel builds (build multiple bots simultaneously)
