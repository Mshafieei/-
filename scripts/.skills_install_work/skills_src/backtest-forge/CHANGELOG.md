# Changelog — backtest-forge

## 1.0 — 2026-09-20 (initial release)

First release of `backtest-forge` — a comprehensive testing and backtesting system for crypto futures trading bot code.

### Design Decisions

This skill was designed with five explicit constraints:

1. **4-type testing pyramid.** Unit + Integration + Backtest + Forward. Each type catches different bugs. Skipping levels produces strategies that pass backtests but fail in live trading.

2. **Full fee modeling.** Taker (0.05%) + Maker (0.02%) + Slippage (volume-proportional) + Funding (8h intervals) + Liquidation (0.5%). A backtest without all these costs is fantasy — it overstates returns by 30-100%.

3. **Advanced metrics.** CAGR, Sharpe, Sortino, Max DD, Calmar, Profit Factor, Expectancy, Win Rate + Monte Carlo risk-of-ruin + Walk-forward out-of-sample metrics + Per-regime breakdown. Beyond simple return.

4. **5 validation methods.** Walk-Forward Analysis, Monte Carlo Simulation, Purged K-Fold CV, Parameter Stability Analysis, Regime-Stratified Backtest. A single backtest is necessary but not sufficient.

5. **Integration with the 4-skill ecosystem.** Validates strategies from futures-trading-pro, indicators from indicator-forge, ML models from ai-trade-brain, and scalping signals from perp-scalper-pro. The final gate before going live.

### File Structure

```
backtest-forge/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-testing-methodology.md       (4-type testing pyramid)
│   ├── 02-fee-slippage-modeling.md     (total cost equation)
│   ├── 03-advanced-metrics.md          (Sharpe, Sortino, Monte Carlo, etc.)
│   ├── 04-walk-forward-analysis.md     (gold standard for overfit prevention)
│   ├── 05-monte-carlo-and-cv.md        (risk-of-ruin estimation)
│   ├── 06-regime-stratified-backtest.md (per-regime performance)
│   ├── 07-parameter-stability.md       (overfit detection)
│   └── 08-forward-testing.md            (shadow trading protocol)
├── scripts/
│   ├── test_runner.py                  (main test orchestrator)
│   ├── backtest_engine.py              (backtesting with full fee modeling)
│   ├── monte_carlo_simulator.py        (10,000 simulation runs)
│   ├── walk_forward_analyzer.py        (walk-forward analysis)
│   └── report_generator.py             (HTML/JSON/Markdown reports)
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 4-Type Testing Pyramid

1. **Unit Tests** — Individual functions tested in isolation. Catches logic bugs.
2. **Integration Tests** — Full pipeline tested with synthetic data. Catches pipeline bugs and look-ahead bias.
3. **Backtest** — Historical data replay with full fee modeling. Measures performance.
4. **Forward Test** — Live data without execution (shadow trading). Confirms backtest matches reality.

### The 5 Validation Methods

1. **Walk-Forward Analysis** — Train on past data, test on future data, roll forward. Prevents overfit.
2. **Monte Carlo Simulation** — Reshuffle trade order 10,000 times. Estimates risk of ruin.
3. **Purged K-Fold CV** — Time-series-aware cross-validation with gap to prevent label leakage.
4. **Parameter Stability** — Vary parameters by ±10%, ±20%. Detects curve-fit parameters.
5. **Regime-Stratified Backtest** — Compute metrics per market regime. Reveals regime-specific failures.

### The "Go Live" Checklist

A strategy is ready for forward testing when ALL pass:
- Positive return (net of fees)
- CAGR > 15%
- Sharpe > 1.0
- Sortino > 1.5
- Max DD < 25%
- Calmar > 0.5
- Profit Factor > 1.3
- Expectancy > 0.1R
- Walk-forward robustness > 0.5
- Monte Carlo P(ruin 50%) < 5%
- All regimes profitable
- Parameters stable

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format.
- Scripts require Python 3.8+ with numpy/pandas.
- Strategy files must follow the standard interface (generate_signals function).
- Designed for crypto perp futures on Binance, Bybit, OKX, Hyperliquid.

### Known Limitations

- The backtest engine uses simplified regime detection (rolling mean/std). For advanced regime detection, use the ai-trade-brain skill's HMM.
- The Monte Carlo simulator assumes trade independence. In reality, trades may be correlated (e.g., multiple trades in the same regime).
- The walk-forward analyzer does not include parameter optimization (uses default params). For full WFA with optimization, extend the param_optimizer function.
- The forward tester is a framework — actual live data feed integration requires exchange-specific implementation.

### Future Roadmap (not in this release)

- Real-time data feed adapters for Binance, Bybit, OKX, Hyperliquid
- Integration with vectorbt for high-performance backtesting
- Bayesian hyperparameter optimization (Optuna)
- Walk-forward with parameter optimization (full WFA)
- Combinatorial Purged Cross-Validation (CPCV)

### Acknowledgments

The structure of this skill was inspired by the sibling skills (futures-trading-pro, indicator-forge, ai-trade-brain, perp-scalper-pro). The testing methodology draws from Marcos López de Prado's "Advances in Financial Machine Learning" — particularly the emphasis on purged cross-validation and the dangers of overfitting in financial ML.
