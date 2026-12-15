# Changelog — code-master-pro

## 1.0 — 2026-09-20 (initial release)

First release of `code-master-pro` — a Python code specialist that writes, tests, and debugs any type of Python code.

### Design Decisions

This skill was designed with five explicit constraints:

1. **General-purpose Python specialist.** Not limited to trading — writes any type of Python code: scripts, bots, pipelines, analysis tools, monitoring systems. The specialty is in code quality, not domain expertise.

2. **6 code types.** Trading strategies, custom indicators, trading bots, analysis scripts, data pipelines, monitoring systems. Each type has a defined interface, common pitfalls, and example implementation.

3. **Full debug pipeline.** Syntax errors (AST), runtime errors (type, division, NaN, KeyError), logic errors (look-ahead bias, off-by-one), edge cases (empty, NaN, extreme values), performance (loops, redundancy), security (secrets, injection, unsafe ops). 8 layers of debugging.

4. **Comprehensive testing.** Unit tests (each function), integration tests (modules together), edge case tests (empty, NaN, zero, negative, extreme), error condition tests (invalid input, failure). All with pytest. Coverage target > 80%.

5. **Complete packages.** Every code request produces: main.py + test_main.py + README.md + requirements.txt + config.json + package_info.json. Production-ready, no exceptions.

### File Structure

```
code-master-pro/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-code-writing-methodology.md   (production code patterns)
│   ├── 02-testing-methodology.md        (pytest testing)
│   ├── 03-debug-methodology.md          (bug detection and fixing)
│   ├── 04-code-types-trading.md         (strategies, indicators, bots)
│   ├── 05-code-types-analysis.md        (scripts, pipelines, monitoring)
│   └── 06-code-quality-standards.md     (50-point checklist)
├── scripts/
│   ├── code_generator.py                (generates production code)
│   ├── test_generator.py                (generates pytest tests)
│   ├── debug_engine.py                  (finds and fixes bugs)
│   └── package_builder.py               (assembles complete packages)
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 4-Stage Pipeline

1. **Requirements Analysis** — What must the code do? Inputs, outputs, constraints, edge cases.
2. **Code Generation** — Production-quality code with type hints, docstrings, error handling, logging, config.
3. **Test Generation** — Comprehensive pytest tests: unit, integration, edge cases, error conditions.
4. **Debug & Validate** — 8-layer debug: syntax, runtime, logic, edge cases, performance, security.

### The 6 Code Types

1. **Trading Strategies** — `generate_signals(df, params) -> DataFrame`
2. **Custom Indicators** — `compute_indicator(data, **params) -> Series`
3. **Trading Bots** — `TradingBot.run()` with API integration
4. **Analysis Scripts** — `analyze(data, config) -> dict`
5. **Data Pipelines** — `run_pipeline(config)` with fetch/clean/transform/store
6. **Monitoring Systems** — `Monitor.check()` with metrics and alerts

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format.
- Scripts require Python 3.8+ with standard library.
- Generated code uses numpy/pandas where appropriate (listed in requirements.txt).
- Standalone skill — no dependency on other ecosystem skills.
