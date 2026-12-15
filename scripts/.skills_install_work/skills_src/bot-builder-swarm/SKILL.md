---
name: bot-builder-swarm
description: >-
  Parallel subagent system that builds complete crypto futures trading bots using 6 specialized subagents coordinated by an orchestrator. The 6 subagents: (1) Indicator Agent — designs indicators using indicator-forge, (2) Strategy Agent — designs entry/exit rules using perp-scalper-pro or futures-trading-pro, (3) Risk Agent — computes position sizing and risk management using futures-trading-pro, (4) Backtest Agent — runs full test suite using backtest-forge, (5) Code Review Agent — reviews code for bugs and look-ahead bias, (6) Doc Agent — generates README and deployment guide. The Orchestrator distributes tasks in parallel, collects results, and assembles a complete bot package: strategy.py + indicators.py + risk_manager.py + backtest_report.html + README.md + deployment_guide.md. Fully automatic — no user feedback between stages. Integrates with the 6-skill ecosystem (futures-trading-pro, indicator-forge, ai-trade-brain, perp-scalper-pro, backtest-forge, trade-master). Use this skill whenever the user wants to build a trading bot using subagents, create a bot with multiple specialized agents, parallelize bot construction, or any "build me a bot using agents" / "use subagents to create my strategy" / "swarm build my trading bot" request.
---

# Bot Builder Swarm — Parallel Subagent System for Bot Construction

This skill is a swarm coordinator. It does not write trading code itself — it spawns 6 specialized subagents that each handle one aspect of bot construction. The subagents work in parallel where possible, and the orchestrator assembles their outputs into a complete, tested, documented bot package.

## Why this skill exists

Building a trading bot is a multi-disciplinary task:
- **Indicator design** requires mathematical expertise (indicator-forge domain)
- **Strategy design** requires market structure knowledge (perp-scalper-pro / futures-trading-pro domain)
- **Risk management** requires statistical expertise (Kelly, position sizing)
- **Backtesting** requires rigorous validation methodology (backtest-forge domain)
- **Code review** requires software engineering expertise
- **Documentation** requires technical writing skill

No single agent can do all of these well. The swarm pattern solves this by spawning specialized subagents for each task, running them in parallel, and assembling the results.

### Why parallel?

1. **Speed** — 6 agents working simultaneously complete in ~1/3 the time of sequential execution
2. **Specialization** — Each agent focuses on its domain, producing higher-quality output
3. **Fault isolation** — If one agent fails, others continue; the orchestrator handles retries
4. **Modularity** — Each agent's output is independent and can be regenerated without affecting others

## Scope — what this skill covers and what it does not

**In scope:**
- Spawning 6 specialized subagents via the Task tool
- Parallel task distribution and result collection
- Orchestrating the swarm to produce a complete bot package
- Error handling and retries
- Integration with the 6-skill ecosystem

**Out of scope:**
- The actual indicator design (done by Indicator Agent using indicator-forge)
- The actual strategy design (done by Strategy Agent using perp-scalper-pro / futures-trading-pro)
- The actual backtesting (done by Backtest Agent using backtest-forge)
- User interaction during execution (fully automatic)

## The 6 Subagents

```
┌─────────────────────────────────────────────────────────┐
│                  ORCHESTRATOR                            │
│  (distributes tasks, collects results, assembles)       │
└──────────┬──────────┬──────────┬──────────┬───────────┘
           │          │          │          │
     ┌─────▼──┐ ┌────▼───┐ ┌──▼─────┐ ┌──▼──────┐
     │Indicator│ │Strategy│ │  Risk  │ │Backtest │
     │ Agent   │ │ Agent  │ │ Agent  │ │ Agent   │
     │         │ │        │ │        │ │         │
     │Uses:    │ │Uses:   │ │Uses:   │ │Uses:    │
     │indicator│ │perp-   │ │futures-│ │backtest-│
     │-forge   │ │scalper │ │trading-│ │forge    │
     │         │ │-pro or │ │pro     │ │         │
     │         │ │futures-│ │        │ │         │
     │         │ │trading-│ │        │ │         │
     │         │ │pro     │ │        │ │         │
     └────┬────┘ └────┬───┘ └───┬────┘ └────┬────┘
          │           │         │           │
          └─────┬─────┘         │           │
                │               │           │
          ┌─────▼─────┐         │           │
          │Code Review│◄────────┘           │
          │  Agent    │◄────────────────────┘
          │(reviews   │
          │ all code) │
          └─────┬─────┘
                │
          ┌─────▼─────┐
          │  Doc Agent │
          │(generates  │
          │README etc) │
          └───────────┘
```

### Agent Roles

| Agent | Role | Skill Used | Input | Output |
|---|---|---|---|---|
| Indicator Agent | Design indicators | indicator-forge | Requirements | indicators.py, indicators.pine |
| Strategy Agent | Design strategy | perp-scalper-pro / futures-trading-pro | Indicators + Requirements | strategy.py |
| Risk Agent | Risk management | futures-trading-pro | Strategy + Account config | risk_manager.py |
| Backtest Agent | Test and validate | backtest-forge | Strategy + Risk + Data | backtest_report.html |
| Code Review Agent | Review code | (internal) | All code files | review_report.md |
| Doc Agent | Documentation | (internal) | All artifacts | README.md, deployment_guide.md |

### Execution Order

The swarm executes in 3 phases:

**Phase 1 (Parallel):** Indicator Agent + Strategy Agent (both start simultaneously — they have independent inputs)

**Phase 2 (Sequential):** Risk Agent (needs strategy from Phase 1) + Backtest Agent (needs strategy + risk from Phase 1)

**Phase 3 (Sequential):** Code Review Agent (reviews all code) → Doc Agent (documents everything)

```
Phase 1 (Parallel):
  [Indicator Agent] ──┐
  [Strategy Agent] ────┤
                       │
Phase 2 (Sequential):  │
  [Risk Agent] ◄───────┤ (needs strategy)
  [Backtest Agent] ◄───┤ (needs strategy + risk)
                       │
Phase 3 (Sequential):  │
  [Code Review Agent] ◄┘ (reviews all code)
  [Doc Agent] ◄───────── (documents everything)
```

## The Complete Bot Package

The swarm produces a complete package in the output directory:

```
output/
├── strategy.py              # Main strategy with generate_signals()
├── indicators.py            # Indicator implementations
├── risk_manager.py          # Position sizing + risk management
├── backtest_report.html     # Full backtest report
├── README.md               # Documentation
├── deployment_guide.md      # How to deploy
├── requirements.txt         # Python dependencies
└── config.json             # Strategy configuration
```

## The Orchestrator Pattern

The orchestrator:
1. **Receives requirements** from the user (asset, timeframe, style, risk, capital)
2. **Spawns Phase 1 agents** in parallel (Indicator + Strategy)
3. **Collects Phase 1 results**
4. **Spawns Phase 2 agents** (Risk, then Backtest — sequentially because Backtest needs Risk)
5. **Spawns Phase 3 agents** (Code Review, then Doc)
6. **Assembles the final package**
7. **Reports completion** with summary and file paths

### Error Handling

If any agent fails:
- The orchestrator logs the error
- It retries the agent once with the same input
- If retry fails, it marks that component as "failed" and continues with other agents
- The final report indicates which components succeeded and which failed

## Integration with the 6-Skill Ecosystem

Bot Builder Swarm is the **executor** in the ecosystem:

```
User Request
    ↓
trade-master (Smart Router)
    ↓ (detects "build bot" workflow)
    ↓
bot-builder-swarm (THIS SKILL)
    ↓ (spawns 6 subagents)
    ↓
┌─────────────────────────────────────────┐
│ Indicator Agent → indicator-forge       │
│ Strategy Agent → perp-scalper-pro       │
│ Risk Agent → futures-trading-pro        │
│ Backtest Agent → backtest-forge         │
│ Code Review Agent → (internal)          │
│ Doc Agent → (internal)                   │
└─────────────────────────────────────────┘
    ↓
Complete Bot Package
```

## Reference Routing Table

| When the user wants… | Read this |
|---|---|
| Understand the swarm architecture | `references/01-architecture.md` |
| Indicator Agent details | `references/02-indicator-agent.md` |
| Strategy Agent details | `references/03-strategy-agent.md` |
| Risk Agent details | `references/04-risk-agent.md` |
| Backtest Agent details | `references/05-backtest-agent.md` |
| Code Review Agent details | `references/06-code-review-agent.md` |
| Doc Agent details | `references/07-doc-agent.md` |
| Orchestrator coordination logic | `references/08-orchestrator.md` |

## Bundled Scripts

| Script | What it does |
|---|---|
| `scripts/orchestrator.py` | The main orchestrator. Spawns 6 subagents, distributes tasks, collects results, assembles package. |
| `scripts/subagent_prompts.py` | Contains the 6 agent prompt templates. Each defines role, inputs, task, expected output. |
| `scripts/package_assembler.py` | Assembles all subagent outputs into the final bot package directory. |

## Workflow Example (end-to-end)

User says: *"Build me a scalping bot for BTCUSDT 1m with aggressive risk."*

What the swarm does:

1. **Orchestrator receives requirements:**
   - asset: BTCUSDT, exchange: binance, timeframe: 1m
   - style: scalping, risk: aggressive (2-3%), capital: $50,000

2. **Phase 1 (Parallel):**
   - **Indicator Agent** (via Task tool) → uses indicator-forge → produces `indicators.py` (LSI, OBQS, DDD, VPSC)
   - **Strategy Agent** (via Task tool) → uses perp-scalper-pro → produces `strategy.py` (6 setups, 5 filters, 3-tier TP)

3. **Phase 2 (Sequential):**
   - **Risk Agent** (via Task tool) → uses futures-trading-pro → produces `risk_manager.py` (Kelly, position sizing, drawdown protocol)
   - **Backtest Agent** (via Task tool) → uses backtest-forge → produces `backtest_report.html` (Sharpe, DD, Monte Carlo, walk-forward)

4. **Phase 3 (Sequential):**
   - **Code Review Agent** (via Task tool) → reviews all .py files → produces `review_report.md`
   - **Doc Agent** (via Task tool) → generates documentation → produces `README.md` + `deployment_guide.md`

5. **Package Assembly:**
   - Orchestrator collects all outputs
   - Creates `output/` directory
   - Copies all files
   - Generates `config.json` and `requirements.txt`

6. **Final Report:**
   ```
   === BOT BUILD COMPLETE ===

   Package: ./output/btc_scalping_bot/

   Files:
     - strategy.py (245 lines)
     - indicators.py (180 lines)
     - risk_manager.py (95 lines)
     - backtest_report.html (full dashboard)
     - README.md (documentation)
     - deployment_guide.md (how to deploy)
     - config.json (strategy config)
     - requirements.txt (dependencies)

   Agents Used: 6/6 succeeded
   Build Time: ~3 minutes

   Backtest Results:
     - Total Return: +35.2%
     - Sharpe: 1.45
     - Max DD: -18.3%
     - Walk-Forward Robustness: 0.72

   Next Steps:
     1. Review the code in output/
     2. Run forward test (30 days shadow trading)
     3. Deploy at 25% capital
   ```

## Anti-Patterns to Refuse on Sight

1. **"Build without indicators"** — Refuse. The swarm always includes indicator design. Indicators are the foundation.
2. **"Skip the backtest"** — Refuse. Every bot must be backtested before delivery. No exceptions.
3. **"Skip code review"** — Refuse. Code review catches look-ahead bias and bugs. Always included.
4. **"Build me a guaranteed profitable bot"** — Refuse. The swarm produces tested bots, not guaranteed profits.
5. **"Use only 1 agent"** — Refuse. The swarm's value is in parallelism. Using 1 agent defeats the purpose.

## Final reminder

Bot Builder Swarm is the construction crew. It takes requirements and produces a complete, tested, documented bot package. The 6 subagents specialize in their domains, and the orchestrator coordinates them.

The swarm does not replace the specialized skills — it uses them. Each subagent invokes the appropriate sibling skill for its task. The swarm is the orchestrator that makes the ecosystem work together.

Build in parallel. Review thoroughly. Document everything. The market will test what the swarm built.
