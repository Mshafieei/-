# 01 — Architecture: The Parallel Subagent Swarm

This file covers the architecture of the Bot Builder Swarm — why parallel subagents, the orchestrator pattern, data flow, and fault tolerance.

## Table of Contents

1. Why Parallel Subagents
2. The Orchestrator Pattern
3. The 6 Subagent Roles
4. Data Flow Between Subagents
5. Execution Phases
6. Fault Tolerance

---

## 1. Why Parallel Subagents

### The problem with sequential building

Building a trading bot sequentially:
1. Design indicators (5 min)
2. Design strategy (10 min)
3. Design risk management (5 min)
4. Backtest (10 min)
5. Code review (5 min)
6. Documentation (5 min)

Total: 40 minutes. Most of this time is spent waiting — each step depends on the previous.

### The parallel solution

By running independent tasks simultaneously:
- Phase 1: Indicators + Strategy run in parallel (10 min, not 15)
- Phase 2: Risk + Backtest run after Phase 1 (10 min)
- Phase 3: Code Review + Doc run after Phase 2 (5 min)

Total: ~25 minutes — 37% faster.

### Beyond speed: specialization

Each subagent has a specialized prompt that focuses on one domain. A general-purpose agent trying to do everything produces mediocre results in all areas. A specialized agent produces excellent results in its domain.

### Fault isolation

If the Strategy Agent fails (e.g., can't find a valid setup), the Indicator Agent's work is not lost. The orchestrator can retry just the Strategy Agent, or deliver the indicators with a note that strategy design failed.

---

## 2. The Orchestrator Pattern

### What the orchestrator does

1. **Receives requirements** — asset, timeframe, style, risk, capital
2. **Spawns subagents** — uses the Task tool to launch each agent
3. **Distributes tasks** — each agent gets its specific input
4. **Collects results** — waits for all agents to complete
5. **Handles errors** — retries failed agents, continues with partial results
6. **Assembles package** — combines all outputs into the final directory

### What the orchestrator does NOT do

- Does not write trading code (that's the agents' job)
- Does not make design decisions (agents decide based on requirements)
- Does not interact with the user during execution (fully automatic)

### The orchestrator as a project manager

Think of the orchestrator as a project manager who:
- Assigns tasks to specialists
- Tracks progress
- Collects deliverables
- Handles problems
- Delivers the final product

---

## 3. The 6 Subagent Roles

### Agent 1: Indicator Agent

**Skill used:** indicator-forge

**Responsibility:** Design and implement indicators for the strategy.

**Input:** Requirements (asset, timeframe, style)

**Output:**
- `indicators.py` — Python implementations
- `indicators.pine` — Pine Script v5 implementations (optional)
- Mathematical definitions for each indicator

**Typical indicators produced:**
- For scalping: LSI, OBQS, DDD, VPSC
- For swing: ARTF, MTMC, VNTS

### Agent 2: Strategy Agent

**Skill used:** perp-scalper-pro (for scalping) or futures-trading-pro (for swing)

**Responsibility:** Design the entry/exit rules, setup detection, and trade management.

**Input:** Requirements + indicators from Agent 1

**Output:**
- `strategy.py` — with `generate_signals(df, params)` function
- `config.json` — strategy parameters

**Typical output:**
- For scalping: 6 setups, 5 filters, 3-tier TP
- For swing: OB/FVG/MSS setups, risk management rules

### Agent 3: Risk Agent

**Skill used:** futures-trading-pro

**Responsibility:** Design the risk management module.

**Input:** Strategy from Agent 2 + account config

**Output:**
- `risk_manager.py` — position sizing, Kelly, drawdown protocol
- Risk parameters in `config.json`

**Typical output:**
- Position sizing formula (risk-first, not leverage-first)
- Kelly fraction calculation
- Drawdown circuit breaker
- Daily DD limit

### Agent 4: Backtest Agent

**Skill used:** backtest-forge

**Responsibility:** Run the full test suite on the assembled strategy.

**Input:** strategy.py + risk_manager.py + OHLCV data

**Output:**
- `backtest_report.html` — full dashboard
- `backtest_report.json` — machine-readable results
- Go/No-Go recommendation

**Typical tests run:**
- Unit tests (signal generation, position sizing)
- Integration tests (pipeline, look-ahead detection)
- Backtest (1-3 years historical, full fee modeling)
- Walk-forward analysis (10+ folds)
- Monte Carlo (10,000 simulations)
- Regime-stratified backtest

### Agent 5: Code Review Agent

**Skill used:** Internal (software engineering expertise)

**Responsibility:** Review all code for bugs, look-ahead bias, and best practices.

**Input:** All .py files from Agents 1-3

**Output:**
- `review_report.md` — issues found, fixes applied
- Updated code files (if fixes were applied)

**Typical checks:**
- Look-ahead bias (using `close[0]` for current-bar decisions)
- Division by zero
- NaN handling
- Type safety
- Performance issues

### Agent 6: Documentation Agent

**Skill used:** Internal (technical writing)

**Responsibility:** Generate complete documentation.

**Input:** All artifacts from Agents 1-5

**Output:**
- `README.md` — project overview, usage, configuration
- `deployment_guide.md` — how to deploy and run
- `requirements.txt` — Python dependencies

---

## 4. Data Flow Between Subagents

```
Requirements
    │
    ├──────────────────┐
    │                  │
    ▼                  ▼
[Indicator Agent]  [Strategy Agent]
    │                  │
    │    indicators    │
    │──────────────────┤ strategy
    │                  │
    │                  ▼
    │           [Risk Agent]
    │                  │
    │           risk_manager
    │                  │
    │                  ▼
    │          [Backtest Agent]
    │                  │
    │           backtest_report
    │                  │
    ▼                  ▼
[Code Review Agent] ◄──┘ (reviews all code)
    │
    ▼
[Doc Agent] (documents everything)
    │
    ▼
Final Package
```

### Key dependencies

- **Strategy Agent** depends on **Indicator Agent** (needs to know which indicators are available)
- **Risk Agent** depends on **Strategy Agent** (needs to know the stop distance for position sizing)
- **Backtest Agent** depends on **Strategy + Risk Agents** (needs the complete strategy + risk module)
- **Code Review Agent** depends on **all code-producing agents** (Indicators, Strategy, Risk)
- **Doc Agent** depends on **all agents** (documents everything)

### Independence

- **Indicator Agent** and **Strategy Agent** can start simultaneously (Phase 1 parallel)
  - The Strategy Agent can begin with default indicators and incorporate the Indicator Agent's output later

---

## 5. Execution Phases

### Phase 1: Parallel Design (Indicator + Strategy)

```
┌─────────────────┐     ┌─────────────────┐
│ Indicator Agent │     │ Strategy Agent  │
│                 │     │                 │
│ Input:          │     │ Input:          │
│  - Requirements │     │  - Requirements │
│                 │     │  - Default ind. │
│ Output:         │     │ Output:         │
│  - indicators.py│     │  - strategy.py  │
│  - math defs    │     │  - config.json  │
└────────┬────────┘     └────────┬────────┘
         │                       │
         └───────────┬───────────┘
                     │
                     ▼
              Phase 2 starts
```

### Phase 2: Sequential Implementation (Risk → Backtest)

```
         ┌─────────────────┐
         │   Risk Agent    │
         │                 │
         │ Input:          │
         │  - strategy.py  │
         │  - account cfg  │
         │                 │
         │ Output:         │
         │  - risk_mgr.py │
         └────────┬────────┘
                  │
                  ▼
         ┌─────────────────┐
         │ Backtest Agent  │
         │                 │
         │ Input:          │
         │  - strategy.py │
         │  - risk_mgr.py │
         │  - OHLCV data  │
         │                 │
         │ Output:         │
         │  - report.html  │
         └────────┬────────┘
                  │
                  ▼
           Phase 3 starts
```

### Phase 3: Review and Document (Code Review → Doc)

```
         ┌─────────────────┐
         │ Code Review Agt │
         │                 │
         │ Input:          │
         │  - indicators   │
         │  - strategy     │
         │  - risk_mgr     │
         │                 │
         │ Output:         │
         │  - review.md    │
         │  - fixed code   │
         └────────┬────────┘
                  │
                  ▼
         ┌─────────────────┐
         │   Doc Agent     │
         │                 │
         │ Input:          │
         │  - all files    │
         │  - review       │
         │  - backtest     │
         │                 │
         │ Output:         │
         │  - README.md    │
         │  - deploy_guide │
         │  - req.txt      │
         └────────┬────────┘
                  │
                  ▼
           Final Package
```

---

## 6. Fault Tolerance

### What happens when an agent fails

Each agent is independent. If one fails:

1. **Orchestrator logs the error**
2. **Orchestrator retries once** with the same input
3. **If retry fails**, the agent is marked as "failed"
4. **Other agents continue** (if they don't depend on the failed agent)
5. **Final report indicates** which components succeeded and which failed

### Dependency handling

- If **Indicator Agent** fails → Strategy Agent uses default indicators
- If **Strategy Agent** fails → Risk Agent and Backtest Agent cannot proceed (they depend on strategy)
- If **Risk Agent** fails → Backtest Agent uses default risk settings
- If **Backtest Agent** fails → Package is delivered without backtest report (with warning)
- If **Code Review Agent** fails → Package is delivered without review (with warning)
- If **Doc Agent** fails → Package is delivered with minimal documentation

### Retry strategy

```python
def run_agent_with_retry(agent_name: str, prompt: str, max_retries: int = 1) -> dict:
    """Run an agent with retry on failure."""
    for attempt in range(max_retries + 1):
        try:
            result = run_subagent(agent_name, prompt)
            if result['status'] == 'success':
                return result
        except Exception as e:
            print(f"Agent {agent_name} attempt {attempt+1} failed: {e}")
    
    return {'status': 'failed', 'error': f'Agent failed after {max_retries+1} attempts'}
```

---

## Final notes

The parallel subagent architecture is what makes Bot Builder Swarm efficient. By running independent agents simultaneously and handling failures gracefully, the swarm produces complete bot packages in minimal time with maximum quality.
