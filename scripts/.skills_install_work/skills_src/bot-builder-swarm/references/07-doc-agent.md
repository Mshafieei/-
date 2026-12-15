# 07 — Doc Agent

This file defines the Documentation Agent — the subagent that generates complete documentation for the bot package.

## Agent Role

**Name:** Doc Agent
**Skill used:** Internal (technical writing)
**Phase:** 3 (After Code Review Agent)

## Input

```json
{
  "artifacts": {
    "strategy": "strategy.py",
    "indicators": "indicators.py",
    "risk_manager": "risk_manager.py",
    "backtest_report": "backtest_report.html",
    "review_report": "review_report.md"
  },
  "requirements": {
    "asset": "BTCUSDT",
    "timeframe": "1m",
    "style": "scalping",
    "capital": 50000
  },
  "task_id": "doc_agent_001"
}
```

## Output

```json
{
  "status": "success",
  "artifacts": {
    "readme": "path/to/README.md",
    "deployment_guide": "path/to/deployment_guide.md",
    "requirements_txt": "path/to/requirements.txt"
  }
}
```

## Agent Prompt Template

```
You are the Documentation Agent, a specialized subagent in the Bot Builder Swarm.

Your task: Generate complete documentation for the trading bot package.

Artifacts to document:
- Strategy: {strategy_file}
- Indicators: {indicators_file}
- Risk Manager: {risk_manager_file}
- Backtest Report: {backtest_report}
- Code Review: {review_report}

Requirements:
- Asset: {asset}
- Timeframe: {timeframe}
- Style: {style}
- Capital: ${capital}

Output:
1. README.md — project overview with:
   - What the bot does
   - Strategy description (setups, filters, TP/SL)
   - Indicators used
   - Risk management model
   - Backtest results summary
   - Installation instructions
   - Usage examples
   - Configuration options
   - Warning/disclaimer

2. deployment_guide.md — step-by-step deployment:
   - Prerequisites (Python version, dependencies)
   - Installation steps
   - Configuration
   - Running the bot
   - Monitoring
   - Emergency procedures
   - Forward test protocol

3. requirements.txt — Python dependencies

Write all files to: {output_dir}/

Return a JSON summary of the documentation generated.
```

## README.md Structure

```markdown
# BTC Scalping Bot

A crypto futures trading bot for BTCUSDT on 1m timeframe using aggressive scalping.

## Overview

This bot implements a scalping strategy with:
- 6 trading setups (FVG fill, Sweep+CHoCH, VWAP reclaim, Volume breakout, Trend pullback, Range fade)
- 5 mandatory filters (Volatility, Spread, News, Time, Daily DD)
- 3-tier take-profit structure (TP1=0.5R, TP2=1R, TP3=2R trailing)
- Aggressive risk model (2-3% risk per trade, 5% daily DD limit)

## Backtest Results

- Total Return: +35.2%
- Sharpe Ratio: 1.45
- Max Drawdown: -18.3%
- Win Rate: 52%
- Walk-Forward Robustness: 0.72

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```python
from strategy import generate_signals, get_default_params
import pandas as pd

# Load OHLCV data
df = pd.read_csv('ohlcv.csv')

# Generate signals
params = get_default_params()
signals = generate_signals(df, params)

# Print signals
print(signals[signals['signal'] != 0])
```

## Configuration

Edit `config.json` to modify strategy parameters.

## Warning

This bot is for educational purposes. Trading futures involves significant risk.
Always forward test before going live. Never risk more than you can afford to lose.
```

## deployment_guide.md Structure

```markdown
# Deployment Guide

## Prerequisites

- Python 3.8+
- pip (Python package manager)
- Exchange API keys (Binance, Bybit, OKX, or Hyperliquid)

## Installation

1. Clone or download the bot package
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure API keys in `config.json`

## Running the Bot

### Backtest mode:
```bash
python run_backtest.py --data ohlcv.csv --capital 50000
```

### Live mode (after forward test):
```bash
python run_live.py --exchange binance --symbol BTCUSDT
```

## Monitoring

- Check `logs/` directory for trade logs
- Monitor daily P&L
- Set up Telegram alerts (optional)

## Emergency Procedures

1. If bot misbehaves: `Ctrl+C` to stop
2. If exchange issues: close all positions manually
3. If drawdown exceeds 10%: stop and review

## Forward Test Protocol

Before going live with real capital:
1. Run shadow trading for 30 days
2. Verify forward metrics match backtest
3. Deploy at 25% capital
4. Scale to full after 30 days profitable live
```

## Error Handling

If the Doc Agent fails:
- The orchestrator generates minimal documentation (file list + basic README)
- The final report indicates "documentation incomplete — manual writing needed"

---

## Final notes

The Doc Agent makes the bot package usable. Without documentation, the user cannot configure, deploy, or maintain the bot. Good documentation is the difference between a bot that gets used and one that sits in a folder.
