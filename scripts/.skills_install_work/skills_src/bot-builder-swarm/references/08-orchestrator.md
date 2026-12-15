# 08 — The Orchestrator

This file covers the orchestrator — how the swarm is coordinated, how tasks are distributed, how results are collected, and how the final package is assembled.

## Table of Contents

1. Orchestrator Responsibilities
2. Task Distribution
3. Parallel Execution
4. Result Collection
5. Error Handling
6. Package Assembly
7. The Orchestration Flow

---

## 1. Orchestrator Responsibilities

The orchestrator is the coordinator of the swarm. It:

1. **Receives requirements** from the user (via trade-master or direct invocation)
2. **Spawns subagents** using the Task tool
3. **Distributes tasks** — each agent gets its specific input
4. **Monitors progress** — waits for agents to complete
5. **Collects results** — gathers all agent outputs
6. **Handles errors** — retries failed agents, continues with partial results
7. **Assembles the package** — combines all outputs into the final directory
8. **Reports completion** — summary with file paths and next steps

The orchestrator does NOT:
- Write trading code
- Make design decisions
- Interact with the user during execution

---

## 2. Task Distribution

### Phase 1: Parallel Design

The orchestrator spawns two agents simultaneously:

```python
# Phase 1: Spawn Indicator Agent and Strategy Agent in parallel
indicator_task = Task(
    description="Design indicators",
    prompt=indicator_agent_prompt,
    subagent_type="general-purpose"
)

strategy_task = Task(
    description="Design strategy",
    prompt=strategy_agent_prompt,
    subagent_type="general-purpose"
)

# Both tasks run in parallel
indicator_result = indicator_task.run()
strategy_result = strategy_task.run()
```

### Phase 2: Sequential Implementation

After Phase 1 completes, the orchestrator spawns Risk Agent, then Backtest Agent:

```python
# Phase 2a: Risk Agent (needs strategy from Phase 1)
risk_task = Task(
    description="Design risk management",
    prompt=risk_agent_prompt.format(strategy=strategy_result),
    subagent_type="general-purpose"
)
risk_result = risk_task.run()

# Phase 2b: Backtest Agent (needs strategy + risk from above)
backtest_task = Task(
    description="Run backtest",
    prompt=backtest_agent_prompt.format(
        strategy=strategy_result,
        risk=risk_result
    ),
    subagent_type="general-purpose"
)
backtest_result = backtest_task.run()
```

### Phase 3: Review and Document

After Phase 2, the orchestrator spawns Code Review Agent, then Doc Agent:

```python
# Phase 3a: Code Review Agent (reviews all code)
review_task = Task(
    description="Review code",
    prompt=review_agent_prompt.format(
        code_files=[indicator_result, strategy_result, risk_result]
    ),
    subagent_type="general-purpose"
)
review_result = review_task.run()

# Phase 3b: Doc Agent (documents everything)
doc_task = Task(
    description="Generate documentation",
    prompt=doc_agent_prompt.format(
        artifacts=[indicator_result, strategy_result, risk_result, 
                   backtest_result, review_result]
    ),
    subagent_type="general-purpose"
)
doc_result = doc_task.run()
```

---

## 3. Parallel Execution

### Why parallel?

Indicator Agent and Strategy Agent can run in parallel because:
- Indicator Agent only needs requirements (asset, timeframe, style)
- Strategy Agent can start with default indicators and incorporate the Indicator Agent's output later

This reduces Phase 1 time from ~15 min (sequential) to ~10 min (parallel) — a 33% speedup.

### How to implement parallel

In the GLM ecosystem, use the Task tool to spawn subagents:

```python
# Spawn two tasks in the same message (parallel execution)
tasks = [
    Task(description="Indicator Agent", prompt=indicator_prompt, subagent_type="general-purpose"),
    Task(description="Strategy Agent", prompt=strategy_prompt, subagent_type="general-purpose"),
]

# Wait for both to complete
results = [task.run() for task in tasks]
```

---

## 4. Result Collection

After all agents complete, the orchestrator collects results:

```python
results = {
    'indicator': indicator_result,
    'strategy': strategy_result,
    'risk': risk_result,
    'backtest': backtest_result,
    'code_review': review_result,
    'documentation': doc_result,
}
```

Each result contains:
- `status`: success / failed
- `artifacts`: file paths produced
- `summary`: what was done

---

## 5. Error Handling

### Per-agent error handling

```python
def run_agent_with_retry(agent_name, prompt, max_retries=1):
    """Run an agent with retry on failure."""
    for attempt in range(max_retries + 1):
        try:
            result = run_subagent(agent_name, prompt)
            if result['status'] == 'success':
                return result
            else:
                print(f"{agent_name} failed (attempt {attempt+1}): {result.get('error')}")
        except Exception as e:
            print(f"{agent_name} exception (attempt {attempt+1}): {e}")
    
    # All retries failed
    return {
        'status': 'failed',
        'error': f'{agent_name} failed after {max_retries+1} attempts',
        'artifacts': {},
    }
```

### Dependency-aware error handling

If a critical agent fails (Strategy Agent), dependent agents cannot proceed:

```python
if results['strategy']['status'] == 'failed':
    # Strategy is critical — cannot proceed with Risk, Backtest, etc.
    print("Strategy Agent failed — cannot proceed with dependent agents")
    results['risk'] = {'status': 'skipped', 'reason': 'strategy failed'}
    results['backtest'] = {'status': 'skipped', 'reason': 'strategy failed'}
    # Continue with Code Review and Doc (they can document the failure)
```

If a non-critical agent fails (Doc Agent), the package is still delivered:

```python
if results['documentation']['status'] == 'failed':
    print("Doc Agent failed — generating minimal documentation")
    generate_minimal_readme(output_dir)
```

---

## 6. Package Assembly

After all agents complete (or fail gracefully), the orchestrator assembles the final package:

```python
def assemble_package(results, output_dir):
    """Assemble the final bot package."""
    import os
    import shutil
    import json
    
    os.makedirs(output_dir, exist_ok=True)
    
    # Copy strategy.py
    if results['strategy']['status'] == 'success':
        shutil.copy(results['strategy']['artifacts']['strategy_py'], 
                    os.path.join(output_dir, 'strategy.py'))
    
    # Copy indicators.py
    if results['indicator']['status'] == 'success':
        shutil.copy(results['indicator']['artifacts']['indicators_py'],
                    os.path.join(output_dir, 'indicators.py'))
    
    # Copy risk_manager.py
    if results['risk']['status'] == 'success':
        shutil.copy(results['risk']['artifacts']['risk_manager_py'],
                    os.path.join(output_dir, 'risk_manager.py'))
    
    # Copy backtest report
    if results['backtest']['status'] == 'success':
        shutil.copy(results['backtest']['artifacts']['html_report'],
                    os.path.join(output_dir, 'backtest_report.html'))
    
    # Copy documentation
    if results['documentation']['status'] == 'success':
        shutil.copy(results['documentation']['artifacts']['readme'],
                    os.path.join(output_dir, 'README.md'))
        shutil.copy(results['documentation']['artifacts']['deployment_guide'],
                    os.path.join(output_dir, 'deployment_guide.md'))
    
    # Copy code review report
    if results['code_review']['status'] == 'success':
        shutil.copy(results['code_review']['artifacts']['review_report'],
                    os.path.join(output_dir, 'review_report.md'))
    
    # Generate requirements.txt
    with open(os.path.join(output_dir, 'requirements.txt'), 'w') as f:
        f.write("numpy>=1.21\npandas>=1.3\nscikit-learn>=1.0\n")
    
    # Generate package manifest
    manifest = {
        'package_name': 'trading_bot',
        'created_at': datetime.utcnow().isoformat() + 'Z',
        'agents_used': list(results.keys()),
        'agents_succeeded': [k for k, v in results.items() if v['status'] == 'success'],
        'agents_failed': [k for k, v in results.items() if v['status'] == 'failed'],
        'files': os.listdir(output_dir),
    }
    
    with open(os.path.join(output_dir, 'package_manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=2)
    
    return output_dir
```

---

## 7. The Orchestration Flow

```
User Requirements
        │
        ▼
┌───────────────────┐
│   ORCHESTRATOR    │
│                   │
│ 1. Parse reqs     │
│ 2. Prepare prompts│
└───────┬───────────┘
        │
        ▼
┌───────────────────────────────────────┐
│  PHASE 1: PARALLEL DESIGN             │
│                                       │
│  ┌─────────────┐  ┌─────────────┐    │
│  │ Indicator   │  │ Strategy    │    │
│  │ Agent       │  │ Agent       │    │
│  └──────┬──────┘  └──────┬──────┘    │
│         │                │            │
└─────────┼────────────────┼────────────┘
          │                │
          ▼                ▼
┌───────────────────────────────────────┐
│  PHASE 2: SEQUENTIAL IMPLEMENTATION   │
│                                       │
│  ┌─────────────┐                     │
│  │ Risk Agent  │ (needs strategy)    │
│  └──────┬──────┘                     │
│         │                            │
│  ┌──────▼──────┐                     │
│  │ Backtest    │ (needs strat+risk)  │
│  │ Agent       │                     │
│  └──────┬──────┘                     │
└─────────┼────────────────────────────┘
          │
          ▼
┌───────────────────────────────────────┐
│  PHASE 3: REVIEW AND DOCUMENT         │
│                                       │
│  ┌─────────────┐                     │
│  │ Code Review │ (reviews all code)  │
│  │ Agent       │                     │
│  └──────┬──────┘                     │
│         │                            │
│  ┌──────▼──────┐                     │
│  │ Doc Agent   │ (documents all)     │
│  └──────┬──────┘                     │
└─────────┼────────────────────────────┘
          │
          ▼
┌───────────────────────────────────────┐
│  PACKAGE ASSEMBLY                     │
│                                       │
│  Collect all artifacts                │
│  Create output directory              │
│  Generate manifest                    │
│  Report completion                    │
└───────────────────────────────────────┘
          │
          ▼
    Complete Bot Package
    (strategy.py, indicators.py, risk_manager.py,
     backtest_report.html, README.md, deployment_guide.md)
```

---

## Final notes

The orchestrator is the brain of the swarm. It coordinates 6 specialized subagents, handles errors, and assembles the final package. Without the orchestrator, the subagents would produce individual files with no coordination — the orchestrator makes them work as a team.
