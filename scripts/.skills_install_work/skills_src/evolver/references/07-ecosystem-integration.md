# Reference 07 — Ecosystem Integration

> This reference specifies how `evolver` integrates with the 7-skill trading
> ecosystem. Evolver is the maintenance and evolution layer: it consumes
> artifacts produced by other skills, returns evolved versions to them, and
> queries sibling skills for measurement and judgment during the evolution
> loop. This document is the contract between evolver and the rest of the
> ecosystem.

## Table of Contents

1. [The 7-Skill Ecosystem](#1-the-7-skill-ecosystem)
2. [Inbound: How Evolver Receives Work](#2-inbound-how-evolver-receives-work)
3. [Outbound: How Evolver Returns Work](#3-outbound-how-evolver-returns-work)
4. [Integration with backtest-forge](#4-integration-with-backtest-forge)
5. [Integration with indicator-forge](#5-integration-with-indicator-forge)
6. [Integration with ai-trade-brain](#6-integration-with-ai-trade-brain)
7. [The Evolution Loop](#7-the-evolution-loop)
8. [Ecosystem Integration Diagram](#8-ecosystem-integration-diagram)
9. [Decision Tree: When to Use Evolver](#9-decision-tree-when-to-use-evolver)
10. [The Monthly Evolution Protocol](#10-the-monthly-evolution-protocol)
11. [Cross-References](#11-cross-references)

---

## 1. The 7-Skill Ecosystem

Evolver operates inside a coordinated set of eight skills (the seven sibling
skills plus evolver itself). Each skill has a single, well-defined role.

| Skill | Role | Produces |
|---|---|---|
| `trade-master` | Orchestrator and router | Routes user requests to the correct skill |
| `bot-builder-swarm` | Strategy/bot construction | New `.py` strategy files |
| `indicator-forge` | Indicator construction + uniqueness | New `.py` indicator files, novelty reports |
| `backtest-forge` | Performance validation | Backtest reports, equity curves, metrics |
| `ai-trade-brain` | ML enhancement + intelligence | ML-enhanced strategies, regime detectors |
| `risk-guardian` | Risk validation + position sizing | Risk reports, position-size overrides |
| `skill-creator` | Skill package authoring | New `SKILL.md` + references + scripts |
| `evolver` | Continuous improvement (this skill) | Evolved artifacts + evolution reports |

**Composition invariant.** Every artifact in the system has a single owner
that produced it, but every artifact may be evolved by evolver. Evolution
does not transfer ownership: a strategy created by `bot-builder-swarm`
remains a `bot-builder-swarm` strategy, even after 12 evolver runs.

---

## 2. Inbound: How Evolver Receives Work

Evolver accepts work from three inbound channels. Each channel has a
distinct contract.

### 2.1 From `trade-master` (Routing)

`trade-master` is the orchestrator. When the user says *"improve my strategy"*
or *"debug my indicator"* or *"evolve this bot"*, `trade-master`:

1. Classifies the user intent into one of: `debug`, `upgrade`, `evolve`,
   `make_unique`.
2. Resolves the target artifact (file path or skill directory).
3. Calls `scripts/evolver.py` with the appropriate flags.

**Invocation contract:**

```bash
python scripts/evolver.py <target> \
    --intent <debug|upgrade|evolve|make_unique> \
    --caller trade-master \
    --json
```

**Example:**

```bash
python scripts/evolver.py strategies/my_strategy.py \
    --intent evolve \
    --caller trade-master \
    --json
```

`--caller trade-master` signals to evolver that the request is routed and
that an evolution report should be emitted on stdout as JSON for
`trade-master` to forward to the user.

### 2.2 From `bot-builder-swarm` (Post-Build)

`bot-builder-swarm` produces new strategy files. After a successful build,
it invokes evolver in **post-build** mode to:

1. Run a debug pass (catch bugs introduced during construction).
2. Run a single optimization pass (apply the most impactful upgrade from the catalog).
3. Skip the uniqueness stage (the strategy is brand-new; nothing to be unique *from* yet).

**Invocation contract:**

```bash
python scripts/evolver.py <new_strategy.py> \
    --intent debug,upgrade \
    --caller bot-builder-swarm \
    --no-uniqueness \
    --json
```

The `--no-uniqueness` flag is set because there is no evolution log for a
brand-new file; the novelty score would be trivially 1.0 and uninformative.

### 2.3 From Direct User Request

The user may invoke evolver directly:

```bash
python scripts/evolver.py my_strategy.py
python scripts/evolver.py /path/to/skill_dir --intent evolve
```

Direct invocation defaults to `--intent evolve` (all four stages) and emits
a Markdown report to `<input>_evolution_report.md` next to the input, plus a
JSON report to stdout if `--json` is passed.

### 2.4 Inbound Channel Summary

| Channel | Intent | Uniqueness stage? | Output | Caller field |
|---|---|---|---|---|
| `trade-master` | `evolve` | Yes | JSON on stdout | `trade-master` |
| `bot-builder-swarm` | `debug,upgrade` | No (`--no-uniqueness`) | JSON on stdout | `bot-builder-swarm` |
| Direct | `evolve` | Yes | Markdown + JSON | `direct` |

---

## 3. Outbound: How Evolver Returns Work

Evolver returns three artifacts to the caller:

1. **The evolved file** — written next to the input with a `_evolved_vX.Y.Z`
   suffix, unless `--in-place` is set (in which case the original is
   overwritten after a backup is made).
2. **The evolution report** — Markdown and/or JSON, per
   `references/06-evolution-report.md`.
3. **The evolution log entry** — appended to `evolution_log.json` (always;
   cannot be skipped unless `--no-memory` is set, which is itself an
   anti-pattern per `SKILL.md`).

---

## 4. Integration with backtest-forge

`backtest-forge` is the source of truth for performance. Evolver uses it in
two ways.

### 4.1 Before/After Comparison

For every upgrade that targets a `.py` strategy or indicator file, evolver:

1. Runs `backtest-forge` on the **original** file → records `metrics_before`.
2. Applies the upgrade.
3. Runs `backtest-forge` on the **evolved** file → records `metrics_after`.
4. Computes the delta and emits it in the upgrade entry (see
   `references/06-evolution-report.md` §4.2).

**Invocation:**

```python
import subprocess, json

def run_backtest(strategy_path: str, config: dict) -> dict:
    """Invoke backtest-forge and return parsed metrics."""
    result = subprocess.run(
        ["python", "-m", "backtest_forge",
         "--strategy", strategy_path,
         "--config", config["config_path"],
         "--json"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)

def compare_before_after(original: str, evolved: str, config: dict) -> dict:
    before = run_backtest(original, config)
    after = run_backtest(evolved, config)
    return {
        "sharpe": {"before": before["sharpe"], "after": after["sharpe"],
                    "delta": after["sharpe"] - before["sharpe"]},
        "max_drawdown": {"before": before["max_drawdown"],
                          "after": after["max_drawdown"],
                          "delta": after["max_drawdown"] - before["max_drawdown"]},
        "win_rate": {"before": before["win_rate"], "after": after["win_rate"],
                      "delta": after["win_rate"] - before["win_rate"]},
    }
```

### 4.2 Regression Guard

If the evolved version is *worse* than the original on the primary metric
(Sharpe ratio by default, configurable via `--primary-metric`), evolver:

1. Marks the upgrade as `REGRESSION` in the report.
2. Logs the regression in the evolution log.
3. Restores the original file (unless `--keep-regressions` is set).
4. Suggests investigating the upgrade in the next-evolution suggestions.

```python
def guard_against_regression(before: dict, after: dict,
                               primary: str = "sharpe") -> bool:
    """Return True if evolution is acceptable (no regression)."""
    if after[primary] < before[primary] * 0.95:
        return False
    return True
```

### 4.3 Configuration Contract

Evolver passes a deterministic config to `backtest-forge` to ensure
comparability:

| Field | Value |
|---|---|
| `symbol` | `BTCUSDT` |
| `timeframe` | `1m` |
| `date_range` | `2024-01-01` to `2024-09-30` |
| `initial_capital` | `10000` |
| `fee_bps` | `2` |
| `slippage_bps` | `1` |

These are overridable via `--backtest-config <path>`.

---

## 5. Integration with indicator-forge

`indicator-forge` exposes a **novelty checker** that evolver uses to verify
that an evolved indicator is sufficiently different from all existing
indicators in the registry.

### 5.1 The Novelty Check

After evolver's stage-3 uniqueness generator produces a candidate name and
structure, evolver calls `indicator-forge` to verify:

```python
def verify_uniqueness(candidate: dict, registry_path: str) -> dict:
    """Call indicator-forge's novelty checker."""
    result = subprocess.run(
        ["python", "-m", "indicator_forge",
         "--action", "check-novelty",
         "--candidate", json.dumps(candidate),
         "--registry", registry_path,
         "--json"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)
```

The returned object contains:

```json
{
  "is_novel": true,
  "novelty_score": 0.87,
  "closest_match": {
    "name": "Adaptive Momentum Reversal Index",
    "similarity": 0.13,
    "registry_id": "IND-0023"
  },
  "recommendation": "accept"
}
```

If `is_novel` is `false` or `novelty_score` is below the target (default 0.80,
per `references/03-uniqueness-engine.md`), evolver retries stage 3 with a
different name/structure combination, up to 5 attempts. After 5 failed
attempts, the run fails with `UNIQUENESS_EXHAUSTED`.

### 5.2 Two-Stage Novelty

Evolver has its own internal novelty scorer (see
`references/03-uniqueness-engine.md` §4). The `indicator-forge` check is a
**second, independent** measurement against the global registry. This
two-stage approach prevents overfitting to evolver's own log: a name can be
novel *within* evolver's history but collide with a sibling skill's existing
indicator. The global registry check is the source of truth.

### 5.3 Registry Update

When an evolved indicator passes both novelty checks, evolver calls
`indicator-forge` again to register the new version:

```bash
python -m indicator_forge \
    --action register \
    --indicator <evolved_path> \
    --name "Spectral Momentum Reversal Index (SMRI)" \
    --source "evolver:v1.3.0" \
    --json
```

---

## 6. Integration with ai-trade-brain

`ai-trade-brain` provides ML-based suggestions. Evolver uses it during stage
2 (UPGRADE) to identify ML enhancements that would be valuable.

### 6.1 The Suggestion Query

```python
def suggest_ml_enhancements(strategy_path: str,
                             backtest_metrics: dict) -> list:
    """Ask ai-trade-brain for ML enhancement candidates."""
    result = subprocess.run(
        ["python", "-m", "ai_trade_brain",
         "--action", "suggest-enhancements",
         "--strategy", strategy_path,
         "--metrics", json.dumps(backtest_metrics),
         "--json"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)["suggestions"]
```

### 6.2 Suggestion Schema

Each suggestion returned by `ai-trade-brain` has the form:

```json
{
  "id": "ML-007",
  "category": "regime_detection",
  "description": "Add a HMM-based regime classifier to switch between trending and mean-reverting parameter sets",
  "expected_impact": {"sharpe": +0.3, "max_drawdown": -0.02},
  "implementation_cost": "medium",
  "dependencies": ["hmmlearn", "numpy"],
  "code_sketch": "..."
}
```

### 6.3 How Evolver Uses Suggestions

Evolver does **not** auto-apply ML suggestions (they require new
dependencies and may change behavior fundamentally). Instead:

1. Suggestions are recorded in the report under `Next Evolution Suggestions`
   with `source = "ai-trade-brain"`.
2. The top suggestion by `expected_impact.sharpe` is added to the evolution
   log's `pending_features` queue.
3. If the user later runs `evolver --apply-pending`, the top suggestion is
   implemented in the next evolution cycle.

### 6.4 Example: Regime-Aware RSI

```python
# ai-trade-brain suggested adding regime detection.
# Evolver's next run implements it as follows:

import numpy as np
from hmmlearn.hmm import GaussianHMM

def compute_regime_aware_rsi(close: pd.Series,
                              period: int = 14,
                              n_regimes: int = 2) -> pd.Series:
    """RSI with regime-aware parameter weighting.

    Suggested by ai-trade-brain (ML-007). The HMM classifies each bar
    into a regime; RSI is then computed with regime-specific smoothing.
    """
    returns = np.log(close / close.shift(1)).dropna().values.reshape(-1, 1)
    model = GaussianHMM(n_components=n_regimes, covariance_type="full",
                        n_iter=100, random_state=42)
    model.fit(returns)
    regimes = model.predict(returns)
    regime_weights = np.where(regimes == 0, 1.0, 0.5)  # trending vs choppy
    rsi = compute_rsi(close, period)
    return rsi * pd.Series(regime_weights, index=close.index[-len(regimes):])
```

---

## 7. The Evolution Loop

The full evolution loop is the composition of the four stages plus the
ecosystem calls. It is the canonical control flow of every evolver run.

```
┌───────────────────────────────────────────────────────────────────────┐
│                  THE EVOLUTION LOOP                                  │
│                                                                       │
│  START                                                                │
│    │                                                                  │
│    ▼                                                                  │
│  [1] Load input + evolution log                                       │
│    │                                                                  │
│    ▼                                                                  │
│  [2] DEBUG                                                            │
│    │   - AST parse, scan for bugs                                     │
│    │   - Fix CRITICAL and HIGH bugs                                  │
│    │                                                                  │
│    ▼                                                                  │
│  [3] UPGRADE                                                          │
│    │   - Refactor, optimize, add features                             │
│    │   - Call ai-trade-brain for ML suggestions (record, don't apply) │
│    │   - Call backtest-forge BEFORE → metrics_before                  │
│    │   - Apply upgrades                                               │
│    │   - Call backtest-forge AFTER → metrics_after                    │
│    │   - If regression: rollback, log, suggest                        │
│    │                                                                  │
│    ▼                                                                  │
│  [4] MAKE UNIQUE                                                      │
│    │   - Generate candidate name + structure                          │
│    │   - Compute internal novelty score (evolver log)                 │
│    │   - Call indicator-forge novelty checker (global registry)       │
│    │   - If both pass: accept                                         │
│    │   - Else: retry up to 5 times                                    │
│    │                                                                  │
│    ▼                                                                  │
│  [5] TEST (via backtest-forge)                                       │
│    │   - Final acceptance backtest on evolved version                 │
│    │   - Verify no regressions vs. metrics_before                    │
│    │                                                                  │
│    ▼                                                                  │
│  [6] SAVE                                                             │
│    │   - Write evolved file                                           │
│    │   - Append evolution log entry                                    │
│    │   - Update CHANGELOG.md                                          │
│    │   - Register with indicator-forge (if indicator)                 │
│    │                                                                  │
│    ▼                                                                  │
│  [7] LEARN                                                            │
│    │   - Update patterns_learned                                      │
│    │   - Update overused_names                                        │
│    │   - Update pending_features                                      │
│    │                                                                  │
│    ▼                                                                  │
│  [8] REPORT                                                           │
│    │   - Emit Markdown + JSON report                                   │
│    │   - Return to caller                                             │
│    │                                                                  │
│    ▼                                                                  │
│  END                                                                  │
└───────────────────────────────────────────────────────────────────────┘
```

### 7.1 Loop Invariants

The following invariants hold at every iteration of the loop:

1. **No silent failure.** If any external call (`backtest-forge`,
   `indicator-forge`, `ai-trade-brain`) fails, the loop halts and the
   failure is recorded in the report.
2. **No regression unflagged.** A regression in the primary metric
   triggers a rollback unless `--keep-regressions` is set.
3. **No duplicate upgrade.** An upgrade already applied in a previous run
   (per the evolution log) is skipped, not re-applied.
4. **No uniqueness below threshold.** A version with novelty below the
   target (default 0.80) is never released.

### 7.2 Loop Pseudocode

```python
def evolution_loop(target: str, log: EvolutionLog) -> dict:
    original = load(target)
    metrics_before = run_backtest(target) if is_strategy(target) else None

    debug_result = debug_stage(original)
    upgraded = upgrade_stage(debug_result.fixed,
                             suggest_ml=target if is_strategy(target) else None)
    metrics_after = run_backtest(upgraded) if is_strategy(target) else None

    if metrics_before and metrics_after:
        if not guard_against_regression(metrics_before, metrics_after):
            return rollback_and_report(target, upgraded, log)

    for attempt in range(5):
        candidate = uniqueness_stage(upgraded, log)
        internal_score = internal_novelty(candidate, log)
        if internal_score < NOVELTY_TARGET:
            continue
        external = indicator_forge_check_novelty(candidate)
        if external["is_novel"]:
            break
    else:
        raise UniquenessExhausted("5 attempts failed")

    final_metrics = run_backtest(candidate) if is_strategy(target) else None
    save(target, candidate)
    log.append(candidate, debug_result, metrics_before, final_metrics)
    learn(log, candidate, debug_result)
    return render_report(candidate, debug_result, metrics_before,
                          final_metrics, log)
```

---

## 8. Ecosystem Integration Diagram

The diagram below shows all eight skills and the data flows between them.
Solid arrows are producer→consumer flows. Dashed arrows are query/response
flows.

```
                        ┌──────────────────┐
                        │   trade-master    │  ◄── user input
                        │   (orchestrator)  │
                        └────────┬─────────┘
                                 │ routes
        ┌────────────────────────┼─────────────────────────┐
        │                        │                         │
        ▼                        ▼                         ▼
┌───────────────┐       ┌─────────────────┐       ┌─────────────────┐
│bot-builder-   │       │  indicator-forge│       │  skill-creator  │
│   swarm       │       │                  │       │                 │
│ (build code)  │       │ (build indic.)   │       │ (build skills)  │
└───────┬───────┘       └────────┬────────┘       └────────┬────────┘
        │ post-build              │ novelty check            │
        │                         │                         │
        ▼                         ▼                         ▼
        │                  ┌──────────────┐                  │
        │                  │   evolver    │ ◄────────────────┘
        │  queries         │  (this skill)│
        │  ┌──────────────►│              │◄───────┐
        │  │                └──┬──┬──┬─────┘        │
        │  │                   │  │  │              │
        │  │      ┌────────────┘  │  └─────────┐    │
        │  │      │               │            │    │
        │  │      ▼               ▼            ▼    │
        │  │ ┌─────────┐  ┌──────────────┐ ┌──────────────┐
        │  │ │backtest-│  │indicator-forge│ │ai-trade-brain│
        │  │ │ forge   │  │ (registry)    │ │              │
        │  │ │         │  │               │ │  ML suggest. │
        │  │ └─────────┘  └───────────────┘ └──────────────┘
        │  │
        ▼  ▼
┌──────────────┐
│risk-guardian │ ◄── evolved strategies pass through risk check
└──────────────┘
```

### 8.1 Flow Catalog

| From | To | Channel | Purpose |
|---|---|---|---|
| User | `trade-master` | natural language | Initial request |
| `trade-master` | `evolver` | CLI invocation | Route evolve intent |
| `bot-builder-swarm` | `evolver` | CLI invocation | Post-build debug+upgrade |
| `evolver` | `backtest-forge` | subprocess | Before/after metrics |
| `evolver` | `indicator-forge` | subprocess | Novelty check, registry update |
| `evolver` | `ai-trade-brain` | subprocess | ML enhancement suggestions |
| `evolver` | `risk-guardian` | subprocess | Validate evolved strategy's risk profile |
| `evolver` | user / `trade-master` | Markdown + JSON | Evolution report |

---

## 9. Decision Tree: When to Use Evolver

Use this tree to decide whether evolver is the right skill for a given
request, or whether another skill is more appropriate.

```
User request
    │
    ▼
Is the user asking to create something new?
│   YES → Is it a strategy/bot?
│       YES → bot-builder-swarm
│   NO  → Is it an indicator?
│       YES → indicator-forge
│   NO  → Is it a skill package?
│       YES → skill-creator
│
NO (user is asking to change existing work)
    │
    ▼
Is the user asking to test or measure performance?
│   YES → backtest-forge
│
NO
    │
    ▼
Is the user asking to validate risk?
│   YES → risk-guardian
│
NO
    │
    ▼
Is the user asking to add ML intelligence?
│   YES → ai-trade-brain
│
NO
    │
    ▼
Is the user asking to debug, upgrade, refactor, optimize,
evolve, make unique, or "make this better"?
│   YES → evolver  ◄── THIS SKILL
│
NO
    │
    ▼
Default → trade-master (re-route)
```

### 9.1 Boundary Cases

| Request | Right skill | Rationale |
|---|---|---|
| "Add a new ML model to my strategy" | `ai-trade-brain` | New ML component, not refactor |
| "Add a new indicator to my strategy" | `indicator-forge` then `evolver` | Forge creates, evolver integrates |
| "My strategy throws NaN" | `evolver` | Debug is a primary evolver stage |
| "Make my strategy 2× faster" | `evolver` | Optimization is a primary evolver stage |
| "Make my indicator unique" | `evolver` | Uniqueness is a primary evolver stage |
| "Test my strategy on 2023 data" | `backtest-forge` | Testing, not evolving |
| "Evolve all my skills" | `evolver` (monthly protocol, §10) | Batch evolution |

---

## 10. The Monthly Evolution Protocol

Evolver is designed to be run periodically on **all** skills in the
ecosystem. The monthly protocol is the canonical batch-evolution procedure.

### 10.1 Schedule

| Day of month | Action |
|---|---|
| 1st | Run audit on all 8 skills; produce audit dashboard. |
| 2nd | Evolve `bot-builder-swarm` (foundational). |
| 3rd | Evolve `indicator-forge`. |
| 4th | Evolve `backtest-forge`. |
| 5th | Evolve `ai-trade-brain`. |
| 6th | Evolve `risk-guardian`. |
| 7th | Evolve `skill-creator`. |
| 8th | Evolve `trade-master`. |
| 9th | Evolve `evolver` (self-evolution; requires double-check by user). |
| 10th | Cross-skill integration tests; backtest all evolved strategies on a standard basket. |
| 11th | Review evolution reports; promote or rollback. |
| 12th | Publish changelog digest to user. |

### 10.2 Batch Invocation

```bash
# Day 1: audit
for skill in trade-master bot-builder-swarm indicator-forge \
             backtest-forge ai-trade-brain risk-guardian \
             skill-creator evolver; do
    python evolver/scripts/evolver.py "$SKILLS_DIR/$skill" \
        --intent audit --json \
        >> "$LOGS_DIR/audit_$(date +%Y%m%d).jsonl"
done

# Days 2–9: evolve
for skill in bot-builder-swarm indicator-forge backtest-forge \
             ai-trade-brain risk-guardian skill-creator \
             trade-master evolver; do
    python evolver/scripts/evolver.py "$SKILLS_DIR/$skill" \
        --intent evolve --json \
        >> "$LOGS_DIR/evolve_$(date +%Y%m%d).jsonl"
done
```

### 10.3 Self-Evolution Guard

When evolver evolves itself (day 9), an additional guard is applied:

1. The evolved evolver is **not** installed in-place.
2. It is installed to a staging directory.
3. A standard test suite of 20 representative evolution scenarios is run
   against the staged version.
4. If all 20 pass and the audit score is ≥ 18/20, the staged version is
   promoted to the live install.
5. Otherwise, the staged version is rolled back and a failure report is
   emitted.

```python
def self_evolve_with_guard(evolver_dir: str) -> dict:
    staged = stage_evolved(evolver_dir)
    test_results = run_self_eval_suite(staged)
    audit = audit_skill(staged)
    if test_results["pass_count"] == 20 and audit["pass_count"] >= 18:
        promote(staged, evolver_dir)
        return {"status": "promoted", "audit": audit}
    else:
        rollback(staged)
        return {"status": "rolled_back",
                "test_results": test_results,
                "audit": audit}
```

### 10.4 Cross-Skill Integration Test (Day 10)

On day 10, a standard basket of strategies is backtested end-to-end through
the evolved ecosystem:

```python
def cross_skill_integration_test(skills_dir: str, basket: list) -> dict:
    """Run each strategy in the basket through the full evolved pipeline."""
    results = []
    for strategy in basket:
        # 1. Build (bot-builder-swarm)
        built = invoke("bot-builder-swarm", strategy)
        # 2. Evolve (evolver)
        evolved = invoke("evolver", built)
        # 3. Risk check (risk-guardian)
        risked = invoke("risk-guardian", evolved)
        # 4. Backtest (backtest-forge)
        metrics = invoke("backtest-forge", risked)
        results.append({"strategy": strategy, "metrics": metrics})
    return {"basket": results,
            "mean_sharpe": np.mean([r["metrics"]["sharpe"] for r in results])}
```

The mean Sharpe of the basket is compared against the previous month's
baseline. A drop of more than 5% triggers a rollback of the most-recently
evolved skill.

### 10.5 Monthly Report

At the end of the protocol, evolver emits a **monthly digest** summarizing:

- Total runs across all skills
- Total bugs fixed (by severity)
- Total upgrades applied (by category)
- Mean novelty score across all skills
- Mean runtime delta across all skills
- Skills that regressed (if any)
- Recommendations for next month

The digest is written to `monthly_digest_YYYY-MM.md` and surfaced to the
user by `trade-master`.

---

## 11. Cross-References

- **`references/01-debug-methodology.md`** — The bug taxonomy applied in stage 1 of the loop (§7).
- **`references/02-upgrade-methodology.md`** — The upgrade catalog applied in stage 2.
- **`references/03-uniqueness-engine.md`** — The internal novelty scorer used in stage 3 before the external `indicator-forge` check (§5).
- **`references/04-memory-system.md`** — The evolution log that records every loop iteration.
- **`references/05-skill-evolution.md`** — The 20-point audit run in the monthly protocol (§10.3).
- **`references/06-evolution-report.md`** — The report format emitted at the end of every loop iteration.

---

## 12. Final Notes

Evolver is not an island. Its value is realized only through integration:

- Without `backtest-forge`, upgrades cannot be measured.
- Without `indicator-forge`, uniqueness cannot be verified globally.
- Without `ai-trade-brain`, ML-enhancement opportunities are missed.
- Without `trade-master`, evolution never gets routed.
- Without `bot-builder-swarm` and `skill-creator`, there is nothing to evolve.

The monthly protocol ensures the ecosystem as a whole improves over time,
not just individual skills in isolation. Each skill gets better, and the
inter-skill contracts get tighter, every cycle.

The evolution never stops. The ecosystem never stagnates. Each month is a
new version of the whole.

*End of reference 07.*
