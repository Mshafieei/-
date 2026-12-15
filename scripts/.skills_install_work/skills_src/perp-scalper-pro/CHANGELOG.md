# Changelog — perp-scalper-pro

## 1.0 — 2026-09-19 (initial release)

First release of `perp-scalper-pro` — an aggressive scalping system specialized for crypto perpetual futures on 1-minute and 5-minute timeframes.

### Design Decisions

This skill was designed with five explicit constraints:

1. **1m/5m specialization.** The skill does not work on 1H+ timeframes — those belong to `futures-trading-pro`. Perp Scalper Pro is purpose-built for the micro timeframes where execution speed, fee math, and filter discipline matter more than directional analysis.

2. **6 specific setups.** No improvisation — if a setup does not match one of the 6 (Imbalance+FVG fill, Liquidity sweep+CHoCH, VWAP reclaim, Volume spike breakout, Trend pullback continuation, Range extreme fade), it is not a trade.

3. **5 mandatory filters.** Volatility, Spread, News, Time, Daily DD. All 5 must pass for a signal to fire. A scalper without filters is a gambler.

4. **3-tier TP structure.** TP1 = 0.5R (lock profit, move stop to BE), TP2 = 1.0R (take half remaining), TP3 = 2.0R (trailing with 1.5 ATR). This is non-negotiable — it is the psychological structure that allows scalpers to let winners run.

5. **Aggressive risk model.** 2-3% risk per trade (vs 1% standard), justified by the scalping context (quick exits, frequent trades, small R per trade). Requires the 5% daily DD limit to be survivable.

### File Structure

```
perp-scalper-pro/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-scalping-mechanics.md       (fee math, sessions, asset selection)
│   ├── 02-setup-catalog.md            (6 setups with entry triggers)
│   ├── 03-entry-signals.md            (Pine Script + Python code)
│   ├── 04-tp-sl-management.md         (3-tier TP, ATR-based stops)
│   ├── 05-filters-and-gates.md        (5 mandatory filters)
│   ├── 06-aggressive-risk-model.md    (2-3% risk, daily DD limit)
│   └── 07-integration-with-ecosystem.md (relationship with sibling skills)
├── scripts/
│   ├── scalping_signal_generator.py   (main signal generator)
│   ├── tp_sl_calculator.py            (TP/SL computation)
│   ├── filter_check.py                (5 filters)
│   └── daily_pnl_tracker.py           (daily P&L tracking)
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 4-Stage Pipeline

1. **Setup Detection** (`references/02`): Scan for one of 6 setups. If no setup detected → WAIT.
2. **Filter Check** (`references/05`): Run all 5 filters. If any fails → WAIT (filter reason).
3. **TP/SL Calculation** (`references/04`): Compute stop (setup-specific ATR multiplier) and 3 TPs (0.5R, 1.0R, 2.0R trailing).
4. **Position Sizing** (`references/06`): Risk-first sizing: position_size = (equity × risk%) / stop_distance. Leverage is a consequence.

### The 4-Skill Ecosystem

This skill is part of a 4-skill ecosystem:

1. **futures-trading-pro** — Foundational discipline (risk math, journal, mistakes catalog)
2. **indicator-forge** — Novel indicator design (18 indicators across 6 families)
3. **ai-trade-brain** — ML-validated decisions (hybrid Classical ML + Deep Learning)
4. **perp-scalper-pro** (THIS SKILL) — Scalping execution on 1m/5m

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format.
- Scripts require Python 3.8+ with numpy/pandas.
- Pine Script v5 implementations target TradingView.
- Designed for crypto perp futures on Binance, Bybit, OKX, Hyperliquid.

### Known Limitations

- The 6 setups are not exhaustive — some market conditions produce none of them, resulting in WAIT.
- The Spread Filter requires real-time order book data, which is not available in backtesting.
- The News Filter requires a news calendar API (not bundled).
- Aggressive risk (2-3%) is not suitable for all traders. Reduce to 1% if you cannot tolerate the drawdowns.
- The skill produces signals, not executions. A separate trading bot is required.

### Future Roadmap (not in this release)

- Description optimization via skill-creator's run_loop.py after user feedback
- Real-time data feed adapters for Binance, Bybit, OKX, Hyperliquid
- Telegram bot integration for signal delivery
- Backtest module specific to scalping (with fee/spread modeling)
- Integration with ai-trade-brain's ML predictions as confluence

### Acknowledgments

The structure of this skill was inspired by the sibling skills (futures-trading-pro, indicator-forge, ai-trade-brain). The scalping methodology draws from ICT/SMC concepts (sweeps, CHoCH, FVGs), volume analysis (VWAP, volume spikes), and classical technical analysis (EMA pullbacks, range fades). The aggressive risk model is informed by professional scalping practice and the 5% daily DD limit is a standard retail-prop boundary.
