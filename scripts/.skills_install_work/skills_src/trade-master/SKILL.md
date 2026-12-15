---
name: trade-master
description: >-
  Smart Router and Master Orchestrator for the 5-skill crypto futures trading ecosystem. Detects user intent from natural language and routes to the appropriate sibling skill(s): futures-trading-pro (general trading discipline), indicator-forge (novel indicator design), ai-trade-brain (ML predictions), perp-scalper-pro (1m/5m scalping), backtest-forge (testing and validation). Supports 5 workflows: Build Bot (full pipeline from idea to tested strategy), Test Bot (validate existing strategy code), Improve Strategy (diagnose and fix problems), Live Analysis (real-time market signals), Learning (educational content). Uses combined intent detection (automatic keyword matching + wizard clarification for ambiguous requests). Interactive pipeline with user confirmation at each stage. Maintains project state across sessions (save/resume capability). Use this skill whenever the user mentions building a trading bot, creating a strategy, testing code, improving a strategy, getting live signals, or learning to trade — even if they only say "help me build a bot" or "I want to create a trading system" or "test my strategy" or "what should I trade now" — this skill routes them to the right specialized skill.
---

# Trade Master — The Smart Router for the 5-Skill Ecosystem

This skill is the conductor of the orchestra. It does not play any instrument itself — it detects what the user wants and directs them to the right specialized skill(s). Without Trade Master, the user must know which of the 5 skills to invoke for each task. With Trade Master, they just describe what they want, and the routing happens automatically.

## Why this skill exists

The 5-skill ecosystem is powerful but complex:

1. **futures-trading-pro** — General trading discipline, risk math, journal, mistakes catalog
2. **indicator-forge** — Novel indicator design (18 indicators across 6 families)
3. **ai-trade-brain** — ML-based decision engine with calibrated probabilities
4. **perp-scalper-pro** — 1m/5m scalping specialist with 6 setups and 5 filters
5. **backtest-forge** — Complete testing suite (4 test types, 5 validation methods)

Most users do not know which skill to use when. They say:
- "I want to build a trading bot" → Which skill? All of them, in sequence.
- "Test my strategy" → backtest-forge
- "I'm losing money, what's wrong?" → futures-trading-pro (mistakes catalog)
- "Give me a signal for BTC now" → perp-scalper-pro (if scalping) or futures-trading-pro (if swing)
- "I want a new way to measure momentum" → indicator-forge

Trade Master makes this routing automatic. The user describes their goal in natural language; Trade Master detects the intent and routes to the right skill(s).

## Scope — what this skill covers and what it does not

**In scope:**
- Intent detection from natural language
- Routing to the appropriate sibling skill(s)
- 5 workflow types (Build Bot, Test Bot, Improve Strategy, Live Analysis, Learning)
- Interactive pipeline with user confirmation
- Project state management (save/resume across sessions)
- Orchestration of multi-skill workflows

**Out of scope:**
- The actual trading logic (handled by sibling skills)
- The actual indicator design (handled by indicator-forge)
- The actual ML modeling (handled by ai-trade-brain)
- The actual backtesting (handled by backtest-forge)

Trade Master is the router, not the executor. It tells you which skill to use and manages the workflow — it does not replace the specialized skills.

## The 5-Skill Ecosystem

```
┌─────────────────────────────────────────────────────────┐
│                                                          │
│  trade-master (THIS SKILL)                              │
│  ─────────────────                                       │
│  Smart Router + Orchestrator                            │
│  Detects intent, routes to sibling skills               │
│  Manages workflows and project state                     │
│                                                          │
│  ↓ routes to ↓                                           │
│                                                          │
│  ┌─────────────────┐  ┌──────────────────┐              │
│  │ futures-trading │  │ indicator-forge  │              │
│  │ -pro             │  │                  │              │
│  │ General trading  │  │ Novel indicator  │              │
│  │ discipline       │  │ design           │              │
│  └─────────────────┘  └──────────────────┘              │
│                                                          │
│  ┌─────────────────┐  ┌──────────────────┐              │
│  │ ai-trade-brain  │  │ perp-scalper-pro │              │
│  │ ML predictions  │  │ 1m/5m scalping   │              │
│  └─────────────────┘  └──────────────────┘              │
│                                                          │
│  ┌─────────────────┐                                    │
│  │ backtest-forge  │                                    │
│  │ Testing &       │                                    │
│  │ validation       │                                    │
│  └─────────────────┘                                    │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

## The 5 Workflows

Trade Master supports 5 workflows. Each is a structured sequence of stages.

### Workflow 1: Build Bot (Full Pipeline)
**Goal:** Build a complete trading bot from scratch.

**Stages:**
1. Requirements gathering (asset, timeframe, risk tolerance)
2. Indicator design → `indicator-forge`
3. Strategy design → `futures-trading-pro` or `perp-scalper-pro`
4. ML enhancement (optional) → `ai-trade-brain`
5. Testing and validation → `backtest-forge`
6. Deployment preparation

**See:** `references/02-workflow-build-bot.md`

### Workflow 2: Test Bot
**Goal:** Test an existing strategy file.

**Stages:**
1. Receive strategy file + OHLCV data
2. Run full test suite → `backtest-forge`
3. Interpret results
4. Recommend: go live / iterate / redesign

**See:** `references/03-workflow-test-bot.md`

### Workflow 3: Improve Strategy
**Goal:** Make an existing strategy better.

**Stages:**
1. Diagnose the problem (poor Sharpe, high DD, regime failure)
2. Identify the fix (which sibling skill to use)
3. Apply the fix
4. Re-test → `backtest-forge`

**See:** `references/04-workflow-improve-strategy.md`

### Workflow 4: Live Analysis
**Goal:** Get real-time market analysis and signals.

**Stages:**
1. Determine trading style (scalping vs swing)
2. Generate live signals → `perp-scalper-pro` or `futures-trading-pro`
3. Present signals to user

**See:** `references/05-workflow-live-analysis.md`

### Workflow 5: Learning
**Goal:** Learn about futures trading.

**Stages:**
1. Determine user level (beginner, intermediate, advanced)
2. Recommend learning path from sibling skills
3. Track progress

**See:** `references/06-workflow-learning.md`

## The Intent Detection Logic

Trade Master uses **combined intent detection**:

1. **Automatic keyword matching** — The user's input is matched against keywords and patterns for each workflow.
2. **Wizard clarification** — If the intent is ambiguous, Trade Master asks clarifying questions.

### The routing decision tree

```
User input
    ↓
┌─────────────────────────────────────────────────────────┐
│ INTENT DETECTION                                         │
│                                                          │
│ Does the user mention "build", "create", "make"?       │
│   → YES → Workflow: Build Bot                           │
│                                                          │
│ Does the user mention "test", "backtest", "validate"?   │
│   → YES → Workflow: Test Bot                            │
│                                                          │
│ Does the user mention "improve", "fix", "better"?      │
│   → YES → Workflow: Improve Strategy                    │
│                                                          │
│ Does the user mention "signal", "now", "live", "trade"? │
│   → YES → Workflow: Live Analysis                       │
│                                                          │
│ Does the user mention "learn", "how", "teach"?          │
│   → YES → Workflow: Learning                            │
│                                                          │
│ None matched?                                           │
│   → Ask clarifying questions                            │
└─────────────────────────────────────────────────────────┘
```

For the full intent detection logic, see `references/01-intent-detection.md`.

## The Interactive Pipeline

Trade Master uses an interactive pipeline — each stage requires user confirmation before proceeding:

```
Stage 1: Requirements
  → Present gathered requirements
  → User confirms or modifies
  → Proceed to Stage 2

Stage 2: Indicator Design
  → Use indicator-forge
  → Present designed indicators
  → User confirms or requests changes
  → Proceed to Stage 3

Stage 3: Strategy Design
  → Use futures-trading-pro or perp-scalper-pro
  → Present strategy
  → User confirms
  → Proceed to Stage 4

... and so on
```

This ensures the user stays in control. The pipeline never proceeds without confirmation.

## Project State Management

Trade Master saves project state to disk, allowing users to resume work later:

```json
{
  "project_id": "proj_2024_001",
  "name": "BTC Scalping Bot",
  "type": "build_bot",
  "current_stage": 3,
  "stages_completed": [1, 2],
  "artifacts": {
    "indicators": "./artifacts/indicators.py",
    "strategy": "./artifacts/strategy.py"
  },
  "created_at": "2024-09-19T10:00:00Z",
  "updated_at": "2024-09-19T11:30:00Z"
}
```

Users can:
- Save the current project
- List all saved projects
- Resume a project
- Delete a project

See `references/07-project-state.md` for details.

## Reference Routing Table

| When the user wants… | Read this |
|---|---|
| Understand how intent detection works | `references/01-intent-detection.md` |
| Build a complete trading bot | `references/02-workflow-build-bot.md` |
| Test an existing strategy file | `references/03-workflow-test-bot.md` |
| Improve an existing strategy | `references/04-workflow-improve-strategy.md` |
| Get live market signals | `references/05-workflow-live-analysis.md` |
| Learn about futures trading | `references/06-workflow-learning.md` |
| Save and resume projects | `references/07-project-state.md` |
| Detailed info about each sibling skill | `references/08-sibling-skill-registry.md` |

## Anti-Patterns to Refuse on Sight

1. **"Just build me a profitable bot"** — Refuse. Trade Master routes and orchestrates; it does not guarantee profitability. The user must participate in the design decisions.

2. **Bypassing the interactive pipeline** — Refuse. The user confirmation at each stage is mandatory. Without it, the user loses control of the design.

3. **Routing to a sibling skill when the intent is ambiguous** — Refuse. Always ask clarifying questions when the intent is unclear.

4. **Executing sibling skill tasks directly** — Refuse. Trade Master routes to sibling skills; it does not replace them. If a task is purely within one skill's domain, route to that skill.

5. **Ignoring project state** — Refuse. Always save project state after each stage. The user may want to resume later.

## Bundled Scripts

This skill ships four Python scripts in `scripts/`.

| Script | What it does |
|---|---|
| `scripts/trade_master_router.py` | The main router. Input: natural language request. Output: detected workflow, required sibling skills, execution plan. |
| `scripts/intent_detector.py` | Intent classification. Input: natural language. Output: workflow_type, required_skills, confidence, clarifying_questions. |
| `scripts/project_manager.py` | Project state manager. Save/load/list/delete projects. |
| `scripts/workflow_executor.py` | Workflow executor. Runs the workflow stages, calling sibling skills at each stage. |

## Workflow Example (end-to-end)

User says: *"I want to build a scalping bot for BTC on 1m chart."*

What Trade Master does:

1. **Intent Detection:**
   - Keywords: "build", "scalping", "bot", "1m"
   - Detected workflow: **Build Bot**
   - Required skills: indicator-forge, perp-scalper-pro, backtest-forge

2. **Stage 1: Requirements Gathering**
   - Asset: BTCUSDT perp
   - Timeframe: 1m
   - Style: scalping
   - Risk: (ask user)
   - Present summary, get confirmation

3. **Stage 2: Indicator Design → indicator-forge**
   - Route to indicator-forge
   - Design scalping-appropriate indicators (LSI, DDD, OBQS)
   - Present to user, get confirmation

4. **Stage 3: Strategy Design → perp-scalper-pro**
   - Route to perp-scalper-pro
   - Configure 6 setups + 5 filters
   - Present strategy, get confirmation

5. **Stage 4: ML Enhancement (optional) → ai-trade-brain**
   - Ask user if they want ML enhancement
   - If yes, route to ai-trade-brain
   - Present ML layer, get confirmation

6. **Stage 5: Testing → backtest-forge**
   - Route to backtest-forge
   - Run full test suite (4 test types, 5 validation methods)
   - Present results, recommend next steps

7. **Stage 6: Deployment Preparation**
   - Present deployment checklist
   - Save project state

8. **Final Report:**
   - Summary of what was built
   - Which skills were used at each stage
   - Test results
   - Next steps

## When the user brings an ambiguous request

If the intent is unclear, Trade Master asks clarifying questions:

```
User: "I want to trade BTC."

Trade Master: "I'd like to help you with BTC trading. Could you clarify what you want to do?

1. Build a new trading bot from scratch
2. Test an existing strategy you have
3. Improve a strategy that's not working
4. Get live trading signals right now
5. Learn more about futures trading

Which of these best describes what you need?"
```

## When the user wants to resume a project

```
User: "Continue my BTC scalping bot project."

Trade Master:
1. Loads project state from disk
2. Identifies the current stage (e.g., Stage 3: Strategy Design)
3. Summarizes what's been completed
4. Asks: "Ready to continue from Stage 3?"
5. Resumes the pipeline
```

## Final reminder

Trade Master is the conductor, not the orchestra. Its job is to route the user to the right specialized skill and manage the workflow. It does not replace the specialized skills — it makes them accessible.

A user who internalizes Trade Master does not need to memorize which skill does what. They just describe their goal, and Trade Master handles the routing. The 5-skill ecosystem becomes a single, cohesive system.

Route intelligently. Confirm at each stage. Save state. The user's goal is the destination; Trade Master is the navigator.
