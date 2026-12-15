---
name: backtest-forge
description: >-
  Comprehensive testing and backtesting system for crypto futures trading bot code. Input: Python strategy file. Output: complete test suite (unit + integration + backtest + forward) with HTML/JSON/Markdown reports. Models all real-world costs: taker fees (0.05%), maker fees (0.02%), slippage (volume-proportional), funding rate (8h intervals), liquidation fees. Computes advanced metrics: CAGR, Sharpe, Sortino, Max DD, Calmar, Profit Factor, Expectancy, Win Rate + Monte Carlo risk-of-ruin (10,000 simulations) + Walk-forward analysis + Per-regime breakdown. Runs 5 validation methods: Walk-Forward Analysis (gold standard for overfit prevention), Monte Carlo Simulation (risk-of-ruin estimation), Purged K-Fold CV (time-series-aware cross-validation), Parameter Stability Analysis (overfit detection), Regime-Stratified Backtest (does it work in all market conditions). Integrates with the 4-skill ecosystem: validates strategies from futures-trading-pro, indicators from indicator-forge, ML models from ai-trade-brain, and scalping signals from perp-scalper-pro. Use this skill whenever the user mentions backtesting, testing strategy code, validating a trading bot, walk-forward analysis, Monte Carlo, parameter optimization, overfit detection, risk of ruin, strategy validation, or any "test my bot" / "backtest this strategy" / "is my strategy overfit" request — even if they only say "does this code work?" or "will this strategy make money?"
---

# Backtest Forge — The Complete Testing System for Futures Bot Code

This skill is a forge, not a strategy. It does not produce trading decisions — it tests the code that produces trading decisions. Every Python strategy file you give it goes through a 4-type test suite (unit + integration + backtest + forward) with 5 validation methods (walk-forward + Monte Carlo + purged K-fold + parameter stability + regime-stratified). The output is a comprehensive report that tells you: does this strategy actually work, or is it curve-fit garbage?

## Why this skill exists

Most "backtests" in the wild are fantasy:

1. **No fee modeling** — A strategy that returns 50% gross might return 5% net after 0.10% taker fees on every round-trip.
2. **No slippage** — Market orders push price against you. Most backtests assume you fill at the close — a fantasy.
3. **No walk-forward** — Train on all data, test on the same data. The result is curve-fit and fails in live trading.
4. **No regime awareness** — A strategy that works in trending markets fails in ranges. Aggregate metrics hide this.
5. **No parameter stability** — A strategy with 10 parameters tuned to historical data is almost certainly overfit.

This skill fixes all five. It produces honest, rigorous, deployment-ready test reports.

## Scope — what this skill covers and what it does not

**In scope:**
- Crypto perp futures on Binance, Bybit, OKX, Hyperliquid
- Python strategy files (the standard interface for algorithmic trading)
- 4 test types: Unit, Integration, Backtest, Forward
- 5 validation methods: Walk-Forward, Monte Carlo, Purged K-Fold, Parameter Stability, Regime-Stratified
- Full cost modeling: taker + maker + slippage + funding + liquidation fees
- Advanced metrics: CAGR, Sharpe, Sortino, Max DD, Calmar, Profit Factor, Expectancy + risk-of-ruin
- Reports in HTML, JSON, and Markdown

**Out of scope (redirect to sibling skills):**
- Designing strategies → `futures-trading-pro` or `perp-scalper-pro`
- Designing indicators → `indicator-forge`
- ML models → `ai-trade-brain`
- Live execution → use a separate trading bot; this skill validates, does not execute

## The 4-Type Testing Pyramid

Every strategy file goes through 4 levels of testing. Each level catches different bugs.

```
┌─────────────────────────────────────────────────────────┐
│ LEVEL 4: FORWARD TEST                                    │
│   Live data, no execution (shadow trading)              │
│   Purpose: validate that backtest matches reality       │
│   Duration: 50+ trades or 30+ days                       │
├─────────────────────────────────────────────────────────┤
│ LEVEL 3: BACKTEST                                        │
│   Historical data replay with full fee modeling         │
│   Purpose: measure performance and validate edge        │
│   Duration: 1-3 years of historical data                │
├─────────────────────────────────────────────────────────┤
│ LEVEL 2: INTEGRATION TEST                                 │
│   Full pipeline test: data → indicators → signal →      │
│   execution → PnL, with realistic data flow             │
│   Purpose: catch pipeline bugs (data leaks, look-ahead) │
├─────────────────────────────────────────────────────────┤
│ LEVEL 1: UNIT TEST                                       │
│   Individual functions tested in isolation              │
│   Purpose: catch logic bugs (wrong math, edge cases)   │
└─────────────────────────────────────────────────────────┘
```

Most traders skip levels 1-2 and go straight to 3. This is why their backtests pass but live trading fails — the bugs are in the pipeline, not the strategy.

## The 5 Validation Methods

A passing backtest is necessary but not sufficient. These 5 validation methods catch what a single backtest misses:

### 1. Walk-Forward Analysis (WFA)

**Purpose:** Prevent overfitting by testing on data the strategy has never seen.

**Method:**
1. Train/optimize on bars 1 to N (e.g., 6 months)
2. Test on bars N+1 to N+M (e.g., 1 month)
3. Roll forward: train on bars M+1 to N+M, test on N+M+1 to N+2M
4. Repeat for 10+ windows
5. Aggregate out-of-sample results

**Pass criterion:** Out-of-sample Sharpe ≥ 70% of in-sample Sharpe.

### 2. Monte Carlo Simulation

**Purpose:** Estimate the probability of catastrophic outcomes (ruin) by simulating thousands of trade sequences.

**Method:**
1. Take the backtest's trade log (R-multiples)
2. Reshuffle the order randomly 10,000 times
3. For each shuffle, simulate an equity curve
4. Compute: P(doubling), P(50% drawdown), median final equity, 5th/95th percentile

**Pass criterion:** P(50% drawdown) < 5%.

### 3. Purged K-Fold Cross-Validation

**Purpose:** Time-series-aware cross-validation that prevents label leakage.

**Method:**
1. Split data into K folds (time-ordered)
2. For each fold: train on the other K-1 folds, test on this fold
3. **Purge:** Remove `gap` bars around each train/test boundary to prevent label leakage (critical for overlapping labels like 5-bar forward returns)

**Pass criterion:** Mean accuracy across folds > 50% (for classification), or positive expectancy across folds.

### 4. Parameter Stability Analysis

**Purpose:** Detect overfit by measuring how sensitive results are to parameter changes.

**Method:**
1. Identify the strategy's key parameters
2. For each parameter, vary it by ±10%, ±20%
3. Re-run the backtest for each variation
4. Measure performance change

**Pass criterion:** Performance change < 30% for ±20% parameter change. If a 20% parameter change causes a 50%+ performance drop, the strategy is curve-fit.

### 5. Regime-Stratified Backtest

**Purpose:** Verify the strategy works in all market conditions, not just the average.

**Method:**
1. Classify each bar into a regime (trending up, trending down, range-bound, volatile, transition)
2. Run the backtest separately for each regime
3. Compute per-regime metrics: Sharpe, win rate, expectancy

**Pass criterion:** No regime has negative expectancy worse than -0.5R per trade.

## The Testing Pipeline

```
User provides: strategy.py (Python file with generate_signals function)
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 1: STATIC ANALYSIS                                 │
│   - Parse the Python file                               │
│   - Check for common bugs (look-ahead, hard-coded dates)│
│   - Extract strategy parameters                         │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 2: UNIT TESTS                                       │
│   - Test signal generation with synthetic data          │
│   - Test position sizing math                           │
│   - Test TP/SL calculation                               │
│   - Test edge cases (empty data, NaN values)            │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 3: INTEGRATION TESTS                                │
│   - Run the full pipeline on synthetic data             │
│   - Verify no look-ahead bias                           │
│   - Verify data flow is correct                         │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 4: BACKTEST                                         │
│   - Load 1-3 years of historical OHLCV data             │
│   - Run strategy through backtest engine                │
│   - Model all fees (taker, maker, slippage, funding)   │
│   - Compute all metrics (basic + advanced)              │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 5: VALIDATION                                       │
│   - Walk-forward analysis (10+ windows)                  │
│   - Monte Carlo simulation (10,000 runs)                │
│   - Purged K-fold CV (5 folds, 10-bar gap)              │
│   - Parameter stability (±10%, ±20% variations)         │
│   - Regime-stratified backtest                          │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 6: REPORT GENERATION                                │
│   - HTML dashboard with equity curve, drawdown, trades  │
│   - JSON file with all metrics for programmatic use     │
│   - Markdown summary for documentation                  │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 7: FORWARD TEST SETUP (Optional)                   │
│   - Configure shadow trading mode                       │
│   - Set up live data feed                               │
│   - Define promotion criteria for live trading          │
└─────────────────────────────────────────────────────────┘
```

## Reference Routing Table

| When the user wants… | Read this |
|---|---|
| Understand the 4 test types and when to use each | `references/01-testing-methodology.md` |
| Model fees, slippage, funding accurately | `references/02-fee-slippage-modeling.md` |
| Compute advanced metrics (Sharpe, Sortino, Monte Carlo) | `references/03-advanced-metrics.md` |
| Run walk-forward analysis to prevent overfit | `references/04-walk-forward-analysis.md` |
| Run Monte Carlo and purged K-fold validation | `references/05-monte-carlo-and-cv.md` |
| Test strategy performance in different market regimes | `references/06-regime-stratified-backtest.md` |
| Check if parameters are stable or curve-fit | `references/07-parameter-stability.md` |
| Set up forward testing (shadow trading) | `references/08-forward-testing.md` |

## The Strategy File Interface

To use this skill, the user's strategy must follow this interface:

```python
# strategy.py

def generate_signals(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    """
    Generate trading signals from OHLCV data.
    
    Args:
        df: DataFrame with columns [timestamp, open, high, low, close, volume]
            Sorted by timestamp ascending.
        params: Strategy parameters dict
    
    Returns:
        df with added 'signal' column:
            1 = LONG entry
           -1 = SHORT entry
            2 = Exit LONG
           -2 = Exit SHORT
            0 = No action
        And optionally: 'stop_price', 'target_price' columns
    """
    # ... strategy logic ...
    return df

def get_default_params() -> dict:
    """Return default parameters for the strategy."""
    return {
        'rsi_period': 14,
        'rsi_oversold': 30,
        'rsi_overbought': 70,
        # ...
    }
```

If the strategy file does not follow this interface, the skill will prompt the user to adapt it.

## Anti-Patterns to Refuse on Sight

1. **No fee modeling** — Refuse. A backtest without taker fees is fantasy. The skill always models fees.
2. **No walk-forward** — Refuse for production strategies. A single backtest on all data is curve-fit. WFA is mandatory.
3. **"The backtest shows 200% return"** — Refuse to take at face value. Check fee modeling, slippage, walk-forward results. Most 200% backtests are 20% live.
4. **Parameter over-fitting** — Refuse to validate a strategy with >7 parameters. It is curve-fit.
5. **No forward test before live** — Refuse to endorse going live without 50+ forward trades confirming the backtest.
6. **Ignoring regime** — Refuse to accept aggregate metrics without per-regime breakdown.
7. **Look-ahead bias** — Refuse to validate a strategy that uses `close[0]` for current-bar entries. Always use `close[1]` for current-bar decisions.
8. **Survivorship bias** — Refuse to backtest on today's universe only. Include assets that delisted.

## Bundled Scripts

This skill ships five Python scripts in `scripts/`. All are pure Python (numpy/pandas/scipy).

| Script | What it does |
|---|---|
| `scripts/test_runner.py` | The main test runner. Input: strategy file. Output: complete test report. Orchestrates all 4 test types and 5 validation methods. |
| `scripts/backtest_engine.py` | Backtesting engine with full fee modeling (taker, maker, slippage, funding, liquidation). Outputs trade log, equity curve, all metrics. |
| `scripts/monte_carlo_simulator.py` | Monte Carlo simulator. 10,000 runs. Outputs P(doubling), P(ruin), distribution of final equity. |
| `scripts/walk_forward_analyzer.py` | Walk-forward analysis. Configurable train/test windows and gap. Outputs per-fold results and robustness score. |
| `scripts/report_generator.py` | HTML report generator. Produces professional dashboard with equity curve, drawdown, trade log, all metrics, Monte Carlo distribution, walk-forward results. |

## Workflow Example (end-to-end)

User says: *"I have a strategy file called my_strategy.py. Test it."*

What you do:

1. **Parse the file** — Read `my_strategy.py`. Verify it has `generate_signals(df, params)` and `get_default_params()`. Extract the parameter list.

2. **Static analysis** — Check for common bugs:
   - Look-ahead bias (using `close[0]` for current-bar decisions)
   - Hard-coded dates
   - Future data access
   - Parameter count (>7 is suspicious)

3. **Unit tests** — Generate synthetic OHLCV data (trending, ranging, volatile). Run `generate_signals` on each. Verify:
   - Returns a DataFrame with a 'signal' column
   - Signal values are in {-2, -1, 0, 1, 2}
   - No NaN signals
   - Edge cases (empty data, single bar) handled

4. **Integration test** — Run the full pipeline: load CSV → compute signals → simulate execution → compute PnL. Verify no exceptions, data flow is correct.

5. **Backtest** — Load 1-3 years of historical OHLCV data (e.g., BTCUSDT 1h from Binance). Run through `backtest_engine.py` with:
   - Taker fee: 0.05% per side
   - Slippage: 0.02% (linear model)
   - Funding: 0.01% per 8h
   - Initial capital: $10,000
   - Risk per trade: 1%

6. **Validation** — Run all 5 validation methods:
   - Walk-forward: 6-month train, 1-month test, 10+ windows
   - Monte Carlo: 10,000 simulated equity curves
   - Purged K-fold: 5 folds, 10-bar gap
   - Parameter stability: ±10%, ±20% variations
   - Regime-stratified: 4 regimes (trending up/down, range, volatile)

7. **Report generation** — Produce:
   - `report.html` — Professional dashboard with all charts and metrics
   - `report.json` — Machine-readable results
   - `report.md` — Markdown summary for documentation

8. **Interpretation** — Present the key findings:
   - Is the strategy profitable net of fees?
   - Is it robust (walk-forward pass)?
   - What's the risk of ruin?
   - Which regimes does it work in?
   - Are the parameters stable?
   - **Recommendation:** Go live / Forward test first / Redesign

The user receives a complete, honest assessment of their strategy — not just a "200% return" fantasy number.

## Integration with the 4-Skill Ecosystem

This skill is the **validator** in the 4-skill ecosystem:

```
indicator-forge → creates indicators
       ↓
ai-trade-brain → creates ML models
       ↓
perp-scalper-pro → creates scalping signals
       ↓
backtest-forge (THIS SKILL) → validates everything above
       ↓
futures-trading-pro → provides the discipline to execute
```

Whenever a user creates a strategy with any of the other skills, `backtest-forge` is the final gate before going live.

## Final reminder

The model reading this skill is smart. The trader using it is smart. The skill's job is to enforce the rigor that prevents fantasy backtests from destroying real capital.

A backtest without fees is a lie. A backtest without walk-forward is curve-fit. A backtest without Monte Carlo underestimates risk. A backtest without regime analysis hides failures. A backtest without parameter stability is fragile.

Backtest honestly. Validate rigorously. The market will punish any shortcut you take.
