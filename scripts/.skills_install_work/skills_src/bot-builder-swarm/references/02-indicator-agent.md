# 02 — Indicator Agent

This file defines the Indicator Agent — the subagent that designs and implements trading indicators using the indicator-forge skill.

## Agent Role

**Name:** Indicator Agent
**Skill used:** indicator-forge
**Phase:** 1 (Parallel with Strategy Agent)

## Input

```json
{
  "requirements": {
    "asset": "BTCUSDT",
    "exchange": "binance",
    "timeframe": "1m",
    "style": "scalping",
    "risk_tolerance": "aggressive",
    "capital": 50000
  },
  "task_id": "indicator_agent_001"
}
```

## Output

```json
{
  "status": "success",
  "artifacts": {
    "indicators_py": "path/to/indicators.py",
    "indicators_pine": "path/to/indicators.pine",
    "math_definitions": "path/to/indicator_math.md"
  },
  "indicators_designed": [
    {
      "name": "Liquidity Sweep Intensity (LSI)",
      "type": "smc_ict",
      "description": "Scores the intensity of liquidity sweeps",
      "file": "indicators.py",
      "function": "compute_lsi"
    },
    {
      "name": "Order Block Quality Score (OBQS)",
      "type": "smc_ict",
      "description": "5-factor OB quality scoring",
      "file": "indicators.py",
      "function": "compute_obqs"
    },
    {
      "name": "Delta Divergence Detector (DDD)",
      "type": "volume_orderflow",
      "description": "Automated price-delta divergence detection",
      "file": "indicators.py",
      "function": "compute_ddd"
    },
    {
      "name": "Volume Profile Shape Classifier (VPSC)",
      "type": "volume_orderflow",
      "description": "Session profile shape classification",
      "file": "indicators.py",
      "function": "compute_vpsc"
    }
  ]
}
```

## Agent Prompt Template

```
You are the Indicator Agent, a specialized subagent in the Bot Builder Swarm.

Your task: Design and implement trading indicators for a {style} strategy on {asset} {timeframe}.

Use the indicator-forge skill to:
1. Read references/01-innovation-framework.md for the design methodology
2. Read the appropriate family reference file based on the strategy style:
   - For scalping: references/03-smc-ict-indicators.md + references/04-volume-orderflow-indicators.md
   - For swing: references/02-trend-momentum-indicators.md + references/03-smc-ict-indicators.md
3. Select 3-5 indicators appropriate for the strategy style
4. Implement each indicator in Python (with full mathematical derivation)
5. Also implement in Pine Script v5 if applicable

Requirements:
- Asset: {asset}
- Timeframe: {timeframe}
- Style: {style}
- Risk tolerance: {risk_tolerance}

Output:
1. indicators.py — Python module with all indicator functions
2. indicators.pine — Pine Script v5 implementations (if applicable)
3. Mathematical definitions for each indicator

Each indicator must include:
- Mathematical definition (formula)
- Parameter rationale (why these defaults)
- Computation algorithm (pseudocode)
- Python implementation
- Interpretation guide (what values mean)
- Known limitations

Quality requirements:
- No look-ahead bias (use only past data)
- Handle edge cases (empty data, NaN, division by zero)
- Pure Python (numpy/pandas only, no exotic dependencies)

Write all files to: {output_dir}/

Return a JSON summary of the indicators designed.
```

## Indicator Selection Logic

The agent selects indicators based on the strategy style:

### For Scalping (1m, 5m)

Primary indicators:
1. **LSI** (Liquidity Sweep Intensity) — from references/03-smc-ict-indicators.md
2. **OBQS** (Order Block Quality Score) — from references/03
3. **DDD** (Delta Divergence Detector) — from references/04-volume-orderflow-indicators.md
4. **VPSC** (Volume Profile Shape Classifier) — from references/04

Why these: Scalping relies on SMC patterns (sweeps, OBs) and volume confirmation. These 4 indicators cover both domains.

### For Swing Trading (1h, 4h, 1D)

Primary indicators:
1. **ARTF** (Adaptive Regime Trend Filter) — from references/02-trend-momentum-indicators.md
2. **MTMC** (Multi-Timeframe Momentum Consensus) — from references/02
3. **OBQS** (Order Block Quality Score) — from references/03
4. **PSI** (Positioning Stress Index) — from references/05-funding-oi-indicators.md

Why these: Swing trading benefits from regime awareness, multi-timeframe consensus, and funding/OI positioning.

## Integration with Strategy Agent

The Indicator Agent's output is used by the Strategy Agent:

1. The Strategy Agent reads `indicators.py` to understand available indicators
2. The Strategy Agent incorporates indicator calls into the `generate_signals()` function
3. The Strategy Agent's `config.json` includes indicator parameters

## Error Handling

If the Indicator Agent fails:
- The orchestrator retries once
- If retry fails, the Strategy Agent uses default indicators (RSI, MACD, EMA, ATR)
- The final report indicates that custom indicators were not available

---

## Final notes

The Indicator Agent is the foundation of the swarm — it produces the indicators that the Strategy Agent uses. Without good indicators, the strategy cannot have an edge.
