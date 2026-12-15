---
name: evolver
description: >-
  Continuous improvement engine for trading code and skill packages. Every time it runs, it: (1) DEBUGS — finds and fixes syntax errors, runtime errors, logic errors (look-ahead bias, off-by-one), and edge cases (empty data, NaN, division by zero); (2) UPGRADES — refactors code for clarity, optimizes performance (vectorization, caching), adds features, improves documentation; (3) MAKES UNIQUE — generates novel naming using domain terms and scientific references, varies structure, creates new concept combinations, and assigns a unique version identifier; (4) LEARNS — remembers what improvements worked and applies them next time, never repeats the same upgrade twice, and progressively increases complexity. Produces a complete evolution report with before/after diff, bug summary, upgrade summary, uniqueness score, and next-step suggestions. Works on both Python code files (strategies, indicators, bots) and skill packages (SKILL.md, references, scripts). Integrates with the 7-skill ecosystem as the maintenance and evolution layer. Use this skill whenever the user mentions debugging, upgrading, improving, evolving, making unique, refactoring, optimizing, or enhancing their code or skills — even if they only say "make this better" or "debug my code" or "upgrade this skill" or "evolve my bot."
---

# Evolver — The Continuous Improvement Engine

This skill is an evolution engine. It does not write code from scratch — it takes existing code or skills and makes them better. Every run produces a new version that is debugged, upgraded, unique, and learned-from. The evolution never stops; each version is more sophisticated than the last.

## Why this skill exists

Code and skills degrade over time:
- **Bugs accumulate** — edge cases discovered in production, look-ahead bias in trading code, NaN propagation
- **Code becomes stale** — naming conventions evolve, better patterns emerge, performance can be improved
- **Skills lose uniqueness** — as more skills are created, they start to look similar
- **Knowledge is lost** — each debugging session teaches something, but without memory, the lesson is forgotten

Evolver solves all four:
1. **Debugs** every file it touches
2. **Upgrades** code quality, performance, and features
3. **Makes unique** every version it produces
4. **Learns** from each run and applies lessons next time

## Scope — what this skill covers and what it does not

**In scope:**
- Python code files (strategies, indicators, risk managers, bots)
- Skill packages (SKILL.md, references, scripts, self-eval)
- Debugging: syntax, runtime, logic, bias, edge cases, performance
- Upgrading: refactoring, optimization, features, documentation
- Uniqueness: novel naming, structure variation, concept combinations
- Memory: evolution log, pattern learning, progressive complexity
- Reports: before/after diff, bug summary, upgrade summary, novelty score

**Out of scope:**
- Writing code from scratch (use bot-builder-swarm or indicator-forge)
- Testing code (use backtest-forge)
- Designing new skills (use skill-creator)

## The 4-Stage Evolution Pipeline

Every run of evolver follows this pipeline:

```
┌─────────────────────────────────────────────────────────┐
│ STAGE 1: DEBUG                                          │
│   Scan for bugs:                                        │
│   - Syntax errors (AST parsing)                        │
│   - Runtime errors (type, division, NaN)               │
│   - Logic errors (look-ahead bias, off-by-one)          │
│   - Edge cases (empty data, single bar, extremes)       │
│   - Performance issues (loops, redundancy)             │
│   Fix all critical and high-severity bugs              │
├─────────────────────────────────────────────────────────┤
│ STAGE 2: UPGRADE                                        │
│   Improve code quality:                                │
│   - Refactor (extract functions, reduce duplication)   │
│   - Optimize (vectorize, cache, lazy eval)             │
│   - Add features (new params, new functions)            │
│   - Improve docs (docstrings, README, examples)        │
├─────────────────────────────────────────────────────────┤
│ STAGE 3: MAKE UNIQUE                                   │
│   Distinguish from previous versions:                  │
│   - Generate novel naming (domain terms, Greek letters)│
│   - Vary structure (function signatures, file layout)  │
│   - Create new combinations (merge concepts)           │
│   - Assign version identifier                         │
│   - Compute novelty score                             │
├─────────────────────────────────────────────────────────┤
│ STAGE 4: LEARN & REPORT                                │
│   Learn from this run:                                 │
│   - Save to evolution log                              │
│   - Record what worked                                 │
│   - Update pattern database                            │
│   Generate report:                                     │
│   - Bug summary (found, fixed, severity)              │
│   - Upgrade summary (improvements, before/after)      │
│   - Uniqueness summary (novelty score, what's new)    │
│   - Diff report (line-by-line changes)                │
│   - Next evolution suggestions                        │
└─────────────────────────────────────────────────────────┘
```

## The Memory System

Evolver maintains an evolution log — a JSON file that records every run:

```json
{
  "evolution_log": [
    {
      "version": "v1.0",
      "timestamp": "2024-09-19T10:00:00Z",
      "input_hash": "a3f2e1...",
      "bugs_found": 3,
      "bugs_fixed": 3,
      "upgrades_applied": ["refactored compute_rsi", "added type hints"],
      "novelty_score": 0.85,
      "naming": "Adaptive Momentum Reversal Index (AMRI)",
      "performance_change": "+12% faster"
    },
    {
      "version": "v1.1",
      "timestamp": "2024-09-19T14:00:00Z",
      "input_hash": "b4g3f2...",
      "bugs_found": 1,
      "bugs_fixed": 1,
      "upgrades_applied": ["vectorized loop", "added edge case handling"],
      "novelty_score": 0.92,
      "naming": "Spectral Momentum Reversal Index (SMRI)",
      "performance_change": "+8% faster"
    }
  ],
  "patterns_learned": {
    "common_bugs": ["division by zero in volume", "look-ahead with close[0]"],
    "effective_upgrades": ["vectorization", "type hints", "docstrings"],
    "overused_names": ["RSI", "MACD", "ATR"],
    "version_count": 2
  }
}
```

### What the memory enables

1. **No repeated upgrades** — evolver never applies the same upgrade to the same file twice
2. **Pattern recognition** — common bugs are flagged faster in future runs
3. **Progressive complexity** — each version builds on the previous, adding sophistication
4. **Rollback** — any previous version can be restored
5. **Naming diversity** — evolver avoids names it has already used

## The Uniqueness Engine

Every evolution run produces a unique version:

### Novel Naming

```python
# Version 1: "RSI Indicator"
# Version 2: "Adaptive Momentum Reversal Index (AMRI)"
# Version 3: "Spectral Momentum Reversal Index (SMRI)"
# Version 4: "Stochastic Resonance Momentum Index (SRMI)"

# Each name is generated from:
# - Domain terms (momentum, reversal, resonance, spectral)
# - Greek letters (alpha, beta, gamma, delta)
# - Scientific references (Fourier, Hurst, Shannon)
# - Combinations that haven't been used before
```

### Structure Variation

Each version may:
- Reorganize function order
- Add/remove helper functions
- Change parameter names (while keeping semantics)
- Vary docstring style
- Restructure file layout

### Novelty Score

```
novelty_score = 1 - similarity_to_closest_previous_version

> 0.8: Highly unique — significantly different from all previous
0.5-0.8: Moderately unique — some new elements
< 0.5: Low uniqueness — too similar to a previous version (evolver retries)
```

## Reference Routing Table

| When the user wants… | Read this |
|---|---|
| Understand the debug methodology | `references/01-debug-methodology.md` |
| Understand the upgrade methodology | `references/02-upgrade-methodology.md` |
| Understand the uniqueness engine | `references/03-uniqueness-engine.md` |
| Understand the memory system | `references/04-memory-system.md` |
| Evolve a skill package (not just code) | `references/05-skill-evolution.md` |
| See what the evolution report contains | `references/06-evolution-report.md` |
| How evolver integrates with the ecosystem | `references/07-ecosystem-integration.md` |

## Anti-Patterns to Refuse on Sight

1. **"Evolve without debugging"** — Refuse. Debugging is always the first stage.
2. **"Make it the same as before"** — Refuse. Each version must be unique.
3. **"Don't save to memory"** — Refuse. Memory is what makes evolver improve over time.
4. **"Evolve without a report"** — Refuse. The report is how the user knows what changed.
5. **"Skip the uniqueness stage"** — Refuse. Uniqueness is what distinguishes evolver from a simple linter.

## Bundled Scripts

| Script | What it does |
|---|---|
| `scripts/evolver.py` | The main evolver. Input: file or directory. Output: evolved version + report. Runs the 4-stage pipeline. |
| `scripts/debug_engine.py` | Debug engine. Detects and fixes syntax, runtime, logic, and edge case bugs. |
| `scripts/uniqueness_generator.py` | Uniqueness generator. Produces novel naming, structure variations, and novelty scores. |

## Workflow Example (end-to-end)

User says: *"Evolve my strategy.py file."*

What evolver does:

1. **Load the file** — Read strategy.py, compute its hash, check evolution log for previous runs.

2. **Stage 1: Debug**
   - Parse with AST — check for syntax errors
   - Scan for: `close[0]` (look-ahead), `volume.replace(0, np.nan)` (missing), division by zero
   - Found 2 bugs:
     - Line 45: `close[0]` used for current-bar decision (look-ahead bias)
     - Line 78: `ratio = a / b` without zero check
   - Fix both bugs

3. **Stage 2: Upgrade**
   - Refactor: extract `compute_entry_signal()` from inline code
   - Optimize: replace for-loop with vectorized pandas operation
   - Add: type hints, docstrings, error handling
   - Add: new parameter `adaptive_period` for regime-aware RSI

4. **Stage 3: Make Unique**
   - Check evolution log — previous names: "RSI Strategy", "Momentum Reversal"
   - Generate new name: "Stochastic Resonance Momentum Index (SRMI) Strategy"
   - Vary structure: rename `generate_signals` to `generate_srmi_signals`
   - Compute novelty score: 0.87 (highly unique)

5. **Stage 4: Learn & Report**
   - Save to evolution log: version v1.1, bugs fixed, upgrades applied, novelty score
   - Update patterns: "look-ahead bias found in 3/5 files — add to common_bugs"
   - Generate report:

   ```
   === EVOLUTION REPORT ===
   Version: v1.0 → v1.1
   File: strategy.py

   DEBUG SUMMARY:
     Bugs found: 2
     Bugs fixed: 2
     - [CRITICAL] Look-ahead bias at line 45 (close[0] → close[1])
     - [HIGH] Division by zero at line 78 (added zero check)

   UPGRADE SUMMARY:
     - Refactored: extracted compute_entry_signal() function
     - Optimized: vectorized RSI loop (+15% faster)
     - Added: type hints, docstrings, error handling
     - Added: adaptive_period parameter

   UNIQUENESS SUMMARY:
     New name: Stochastic Resonance Momentum Index (SRMI) Strategy
     Novelty score: 0.87 (highly unique)
     Structural changes: function renamed, new parameter added

   DIFF:
     45 lines changed (12 added, 8 modified, 5 removed)

   PERFORMANCE:
     Before: 125ms per 1000 bars
     After: 106ms per 1000 bars (+15% faster)

   NEXT EVOLUTION SUGGESTIONS:
     1. Add walk-forward validation (currently missing)
     2. Consider adding regime detection (see ai-trade-brain)
     3. Add unit tests for edge cases

   Files:
     - strategy_evolved_v1.1.py (evolved version)
     - evolution_report_v1.1.md (this report)
     - evolution_log.json (updated)
   ```

## Integration with the 7-Skill Ecosystem

Evolver is the **maintenance layer** in the ecosystem:

```
User creates code/skill (via bot-builder-swarm, indicator-forge, etc.)
    ↓
Code/skill works but may have bugs or could be better
    ↓
evolver (THIS SKILL)
    ↓ (debugs, upgrades, makes unique, learns)
    ↓
Improved, unique, learned-from version
    ↓
Tested by backtest-forge
    ↓
Deployed
```

### When to use evolver

- After creating code with bot-builder-swarm → evolve to improve quality
- After writing an indicator with indicator-forge → evolve to add uniqueness
- After a strategy fails in backtest-forge → evolve to fix bugs
- Periodically (monthly) → evolve all skills to keep them fresh
- When skills feel "stale" → evolve to add new features and uniqueness

## Final reminder

Evolver is the engine of continuous improvement. It does not replace the specialized skills — it maintains and evolves them. Every run makes the ecosystem a little better, a little more unique, a little more sophisticated.

The evolution never stops. Each version is better than the last. The code improves, the skills sharpen, the uniqueness grows. This is the engine that keeps the ecosystem alive.

Evolve relentlessly. Debug thoroughly. Upgrade fearlessly. Make unique always. Learn forever.
