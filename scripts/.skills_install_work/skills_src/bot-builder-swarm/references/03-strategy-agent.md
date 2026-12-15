# 03 — Strategy Agent

This file defines the Strategy Agent — the subagent that designs the trading strategy.

## Agent Role

**Name:** Strategy Agent
**Skill used:** perp-scalper-pro (for scalping) or futures-trading-pro (for swing)
**Phase:** 1 (Parallel with Indicator Agent)

## Input

```json
{
  "requirements": {
    "asset": "BTCUSDT",
    "timeframe": "1m",
    "style": "scalping",
    "risk_tolerance": "aggressive",
    "capital": 50000
  },
  "indicators": ["LSI", "OBQS", "DDD", "VPSC"],
  "task_id": "strategy_agent_001"
}
```

## Output

```json
{
  "status": "success",
  "artifacts": {
    "strategy_py": "path/to/strategy.py",
    "config_json": "path/to/config.json"
  },
  "strategy_summary": {
    "name": "Perp Scalper Strategy",
    "setups": 6,
    "filters": 5,
    "tp_structure": "3-tier (0.5R, 1R, 2R trailing)",
    "risk_model": "aggressive (2-3%)"
  }
}
```

## Agent Prompt Template

```
You are the Strategy Agent, a specialized subagent in the Bot Builder Swarm.

Your task: Design a trading strategy for {asset} on {timeframe} ({style} style).

Use the {skill} skill to design the strategy:
- For scalping (1m/5m): use perp-scalper-pro
- For swing (1h+): use futures-trading-pro

Available indicators (from Indicator Agent):
{indicators_list}

Requirements:
- Asset: {asset}
- Timeframe: {timeframe}
- Style: {style}
- Risk tolerance: {risk_tolerance}
- Capital: {capital}

Output:
1. strategy.py — with the following interface:

   def generate_signals(df: pd.DataFrame, params: dict) -> pd.DataFrame:
       """Generate trading signals.
       Returns df with 'signal' column: 1=LONG, -1=SHORT, 0=WAIT, 2=Exit LONG, -2=Exit SHORT
       """
   
   def get_default_params() -> dict:
       """Return default parameters."""

2. config.json — strategy parameters

Strategy requirements:
- For scalping: include 4-6 setups, 5 mandatory filters, 3-tier TP structure
- For swing: include setup detection, entry/exit rules, stop/target placement
- Use the available indicators for confluence
- No look-ahead bias (use only past data)
- Handle edge cases (empty data, insufficient history)

Write all files to: {output_dir}/

Return a JSON summary of the strategy designed.
```

## Strategy Selection Logic

### For Scalping

The agent uses perp-scalper-pro to configure:
- 6 setups: FVG fill, Sweep+CHoCH, VWAP reclaim, Volume breakout, Trend pullback, Range fade
- 5 filters: Volatility, Spread, News, Time, Daily DD
- 3-tier TP: TP1=0.5R, TP2=1.0R, TP3=2.0R trailing
- Aggressive risk: 2-3% per trade

### For Swing Trading

The agent uses futures-trading-pro to configure:
- Setup detection: OB retest, FVG fill, MSS, liquidity sweep
- Entry/exit rules based on market structure
- ATR-based stops, structural targets
- Standard risk: 1% per trade

## Code Structure

The strategy.py file follows this structure:

```python
import pandas as pd
import numpy as np

def get_default_params() -> dict:
    return {
        'atr_period': 14,
        'ema_fast': 20,
        'ema_slow': 50,
        'risk_pct': 2.0,
        # ... setup-specific parameters
    }

def generate_signals(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    """Generate trading signals from OHLCV data."""
    df = df.copy()
    df['signal'] = 0
    
    # Compute indicators
    df['atr'] = compute_atr(df, params['atr_period'])
    df['ema_fast'] = df['close'].ewm(span=params['ema_fast']).mean()
    df['ema_slow'] = df['close'].ewm(span=params['ema_slow']).mean()
    
    # Run setup detectors
    df = detect_fvg_fill(df, params)
    df = detect_sweep_choch(df, params)
    df = detect_vwap_reclaim(df, params)
    # ...
    
    # Apply filters
    df = apply_volatility_filter(df)
    df = apply_spread_filter(df, params)
    # ...
    
    # Generate final signal
    df['signal'] = select_best_signal(df)
    
    return df
```

## Error Handling

If the Strategy Agent fails:
- The orchestrator retries once
- If retry fails, the build cannot proceed (strategy is the core)
- The final report indicates "strategy design failed"

---

## Final notes

The Strategy Agent is the core of the bot — it defines when to enter, when to exit, and how to manage trades. The quality of the strategy determines the quality of the bot.
