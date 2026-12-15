# Changelog — trade-master

## 1.0 — 2026-09-20 (initial release)

First release of `trade-master` — the Smart Router and Master Orchestrator for the 5-skill crypto futures trading ecosystem.

### Design Decisions

This skill was designed with five explicit constraints:

1. **Smart Router role.** Trade Master detects user intent from natural language and routes to the appropriate sibling skill(s). It is the conductor of the orchestra, not a player.

2. **Combined intent detection.** Automatic keyword matching first (fast, handles 80% of requests). If ambiguous, wizard-style clarifying questions kick in (handles the remaining 20%).

3. **5 workflows.** Build Bot (full pipeline), Test Bot (validate existing code), Improve Strategy (diagnose and fix), Live Analysis (real-time signals), Learning (educational content). Each has a defined stage sequence.

4. **Interactive pipeline.** User confirmation at each stage. The user stays in control — Trade Master never proceeds without explicit confirmation.

5. **Project state management.** Save/resume across sessions. Users can start a project, leave, and come back without losing progress.

### File Structure

```
trade-master/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-intent-detection.md          (how to detect user intent)
│   ├── 02-workflow-build-bot.md        (6-stage bot building pipeline)
│   ├── 03-workflow-test-bot.md         (testing existing code)
│   ├── 04-workflow-improve-strategy.md (diagnosing and fixing)
│   ├── 05-workflow-live-analysis.md    (real-time signals)
│   ├── 06-workflow-learning.md         (educational content)
│   ├── 07-project-state.md            (save/resume state)
│   └── 08-sibling-skill-registry.md   (detailed skill info)
├── scripts/
│   ├── trade_master_router.py          (main router)
│   ├── intent_detector.py              (intent classification)
│   ├── project_manager.py              (project state)
│   └── workflow_executor.py            (workflow execution)
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 5-Skill Ecosystem

Trade Master orchestrates 5 sibling skills:

1. **futures-trading-pro** — General trading discipline, risk math, psychology
2. **indicator-forge** — Novel indicator design (18 indicators, 6 families)
3. **ai-trade-brain** — ML predictions with explainability
4. **perp-scalper-pro** — 1m/5m scalping specialist
5. **backtest-forge** — Complete testing and validation

### The 5 Workflows

1. **Build Bot** — 6-stage pipeline: Requirements → Indicators → Strategy → ML → Test → Deploy
2. **Test Bot** — 4-stage: Receive → Test → Interpret → Recommend
3. **Improve Strategy** — 4-stage: Diagnose → Identify Fix → Apply → Re-test
4. **Live Analysis** — 3-stage: Determine Style → Generate Signals → Present
5. **Learning** — 4-stage: Determine Level → Identify Topic → Recommend Path → Track

### Intent Detection

Combined approach:
- **Layer 1 (Automatic):** Keyword matching + pattern recognition against 5 workflow keyword sets
- **Layer 2 (Wizard):** If confidence < 0.5, ask clarifying questions with 5 options

### Project State

Saved as JSON with:
- project_id, name, type
- current_stage, stages_completed
- requirements, artifacts, history
- created_at, updated_at, status

Users can: save, load, list, delete, resume projects.

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format.
- Scripts require Python 3.8+ (standard library only).
- Designed to orchestrate the 5 sibling skills.

### Known Limitations

- The workflow executor uses placeholder outputs for sibling skill calls. In production, each stage would actually invoke the sibling skill's scripts.
- Intent detection is keyword-based. For more sophisticated NLU, integrate with an LLM API.
- Project state is saved as JSON files. For multi-user or cloud deployment, use a database.

### Future Roadmap (not in this release)

- Real sibling skill invocation (call indicator-forge, perp-scalper-pro, etc. directly)
- LLM-based intent detection for more natural language understanding
- Web UI for project management
- Integration with Telegram/Discord for notifications
- Multi-user support with authentication

### Acknowledgments

Trade Master was designed to unify the 5-skill ecosystem (futures-trading-pro, indicator-forge, ai-trade-brain, perp-scalper-pro, backtest-forge) into a single, accessible system. The routing logic is inspired by microservices orchestration patterns, and the project state management follows standard project management practices.
