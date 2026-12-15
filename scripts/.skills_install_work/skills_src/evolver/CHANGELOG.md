# Changelog — evolver

## 1.0 — 2026-09-20 (initial release)

First release of `evolver` — a continuous improvement engine for trading code and skill packages.

### Design Decisions

This skill was designed with five explicit constraints:

1. **Full-scope debugging.** Syntax errors, runtime errors, logic errors (look-ahead bias, off-by-one), edge cases (empty data, NaN, division by zero), performance issues, and security. Every bug type has a detection method and fix pattern.

2. **Complete upgrade.** Refactoring (extract functions, improve naming, add type hints), performance optimization (vectorization, caching), feature addition (new parameters, new functions), and documentation improvement (docstrings, README). Every upgrade has before/after examples.

3. **Uniqueness every run.** Novel naming (domain terms + Greek letters + scientific references), structure variation (function renaming, parameter naming), concept combinations (RSI + wavelet, Kelly + HMM). Each version gets a novelty score. Names are checked against overused list to ensure uniqueness.

4. **Memory system.** Evolution log records every run (version, timestamp, bugs, upgrades, novelty score, naming). Pattern learning identifies common bugs and effective upgrades. Never repeats the same upgrade to the same file. Progressive complexity — each version is more sophisticated.

5. **Full report.** Debug summary, upgrade summary, uniqueness summary, diff report, version history, and next evolution suggestions. Both Markdown (human-readable) and JSON (programmatic access).

### File Structure

```
evolver/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-debug-methodology.md         (bug detection and fixing)
│   ├── 02-upgrade-methodology.md        (code improvement)
│   ├── 03-uniqueness-engine.md         (novel naming and structure)
│   ├── 04-memory-system.md             (evolution log and learning)
│   ├── 05-skill-evolution.md            (improving skill packages)
│   ├── 06-evolution-report.md           (report format)
│   └── 07-ecosystem-integration.md     (7-skill ecosystem)
├── scripts/
│   ├── evolver.py                      (main evolution engine)
│   ├── debug_engine.py                 (bug detection and fixing)
│   └── uniqueness_generator.py         (novel naming and scoring)
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 4-Stage Pipeline

1. **Debug** — Find and fix syntax, runtime, logic, edge case, performance, and security bugs
2. **Upgrade** — Refactor, optimize, add features, improve documentation
3. **Make Unique** — Novel naming, structure variation, novelty score
4. **Learn & Report** — Save to evolution log, generate report, update patterns

### The 8-Skill Ecosystem

Evolver is the **maintenance layer** in the 8-skill ecosystem:

1. futures-trading-pro — General trading discipline
2. indicator-forge — Novel indicator design
3. ai-trade-brain — ML predictions
4. perp-scalper-pro — 1m/5m scalping
5. backtest-forge — Testing and validation
6. trade-master — Smart Router
7. bot-builder-swarm — Subagent-based bot construction
8. **evolver** (THIS SKILL) — Continuous improvement engine

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format.
- Scripts require Python 3.8+ with standard library.
- Evolution memory is stored as JSON (portable, debuggable).

### Known Limitations

- The debug engine uses regex-based detection. For more robust analysis, use AST-based transformation (future enhancement).
- The uniqueness generator uses random combinations. For more sophisticated naming, integrate with an LLM API.
- The evolution memory is a single JSON file. For multi-user or concurrent access, use a database.

### Future Roadmap

- AST-based code transformation (not just regex)
- LLM-powered naming generation (more creative names)
- Integration with backtest-forge for performance measurement before/after
- Batch evolution (evolve all 7 skills in one run)
- Web UI for viewing evolution history
