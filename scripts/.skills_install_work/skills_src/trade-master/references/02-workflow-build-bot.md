# 02 — Workflow: Build Bot (Full Pipeline)

This file covers the Build Bot workflow — the complete pipeline for building a trading bot from scratch. This is the most complex workflow, involving multiple sibling skills in sequence.

## Table of Contents

1. Workflow Overview
2. Stage 1: Requirements Gathering
3. Stage 2: Indicator Design (indicator-forge)
4. Stage 3: Strategy Design (perp-scalper-pro or futures-trading-pro)
5. Stage 4: ML Enhancement (ai-trade-brain, optional)
6. Stage 5: Testing and Validation (backtest-forge)
7. Stage 6: Deployment Preparation
8. Final Report

---

## 1. Workflow Overview

The Build Bot workflow has 6 stages, each requiring user confirmation before proceeding:

```
Stage 1: Requirements
  ↓ (user confirms)
Stage 2: Indicator Design → indicator-forge
  ↓ (user confirms)
Stage 3: Strategy Design → perp-scalper-pro OR futures-trading-pro
  ↓ (user confirms)
Stage 4: ML Enhancement → ai-trade-brain (optional)
  ↓ (user confirms)
Stage 5: Testing → backtest-forge
  ↓ (user reviews results)
Stage 6: Deployment Preparation
  ↓
Final Report
```

---

## 2. Stage 1: Requirements Gathering

### What happens

Trade Master collects the user's requirements for the bot:

```python
requirements = {
    'asset': 'BTCUSDT',           # What to trade
    'exchange': 'binance',        # Which exchange
    'timeframe': '1m',            # What timeframe
    'style': 'scalping',          # scalping, day_trading, swing
    'risk_tolerance': 'aggressive', # conservative, balanced, aggressive
    'capital': 50000,             # Account size
    'max_daily_dd': 5,            # Max daily drawdown %
    'use_ml': True,               # Whether to use ML enhancement
}
```

### How to gather

Ask the user structured questions:

1. **What asset do you want to trade?** (BTC, ETH, SOL, etc.)
2. **Which exchange?** (Binance, Bybit, OKX, Hyperliquid)
3. **What timeframe?** (1m, 5m, 15m, 1h, 4h, 1D)
4. **What trading style?** (scalping, day trading, swing)
5. **What's your risk tolerance?** (conservative, balanced, aggressive)
6. **What's your account size?** (in USD)
7. **Do you want ML enhancement?** (yes/no)

### Output

A requirements summary presented to the user for confirmation:

```
=== REQUIREMENTS SUMMARY ===

Asset: BTCUSDT perp
Exchange: Binance
Timeframe: 1m
Style: Scalping
Risk: Aggressive (2-3% per trade)
Capital: $50,000
Max Daily DD: 5%
ML Enhancement: Yes

Required Skills:
  - indicator-forge (for scalping indicators)
  - perp-scalper-pro (for 1m scalping setup)
  - ai-trade-brain (for ML enhancement)
  - backtest-forge (for testing)

Confirm these requirements? (y/n)
```

---

## 3. Stage 2: Indicator Design (indicator-forge)

### What happens

Trade Master routes to `indicator-forge` to design the indicators for the strategy.

### How to route

```
Trade Master → indicator-forge

"Design scalping-appropriate indicators for BTCUSDT 1m:
- Liquidity Sweep Intensity (LSI) — for sweep detection
- Order Block Quality Score (OBQS) — for OB filtering
- Delta Divergence Detector (DDD) — for volume confirmation
- Volume Profile Shape Classifier (VPSC) — for session bias"

indicator-forge produces:
  - indicators.py (Python implementations)
  - indicators.pine (Pine Script v5 implementations)
  - indicator READMEs
```

### Output

A set of designed indicators with full code:

```
=== INDICATOR DESIGN COMPLETE ===

Designed 4 indicators:

1. Liquidity Sweep Intensity (LSI)
   - Detects liquidity sweeps with intensity scoring
   - Pine Script: indicators/lsi.pine
   - Python: indicators/lsi.py

2. Order Block Quality Score (OBQS)
   - 5-factor OB quality scoring
   - Pine Script: indicators/obqs.pine
   - Python: indicators/obqs.py

3. Delta Divergence Detector (DDD)
   - Automated price-delta divergence detection
   - Pine Script: indicators/ddd.pine
   - Python: indicators/ddd.py

4. Volume Profile Shape Classifier (VPSC)
   - Session profile shape classification
   - Python: indicators/vpsc.py

Confirm these indicators? (y/n)
```

---

## 4. Stage 3: Strategy Design

### What happens

Based on the trading style, Trade Master routes to:
- `perp-scalper-pro` for scalping (1m, 5m)
- `futures-trading-pro` for swing trading (1h, 4h, 1D)

### Routing logic

```python
if requirements['style'] == 'scalping' and requirements['timeframe'] in ['1m', '5m']:
    route_to('perp-scalper-pro')
elif requirements['style'] in ['day_trading', 'swing'] and requirements['timeframe'] in ['1h', '4h', '1D']:
    route_to('futures-trading-pro')
else:
    # Ask user to clarify
    ask("Scalping works best on 1m/5m. Swing works best on 1h+. Which would you prefer?")
```

### perp-scalper-pro output

If routed to perp-scalper-pro:

```
=== STRATEGY DESIGN COMPLETE ===

Strategy: Perp Scalper Pro

Setups (6):
1. Imbalance + FVG Fill
2. Liquidity Sweep + CHoCH
3. VWAP Reclaim
4. Volume Spike Breakout
5. Trend Pullback Continuation
6. Range Extreme Fade

Filters (5):
1. Volatility Filter (ATR 30-80 percentile)
2. Spread Filter (<0.05%)
3. News Filter (5min buffer)
4. Time Filter (avoid 2-5 AM UTC)
5. Daily DD Filter (5% limit)

Risk Model:
- Risk per trade: 2-3% (aggressive)
- Max concurrent positions: 1
- Daily DD limit: 5%

TP/SL Structure:
- TP1: 0.5R (33% size, move stop to BE)
- TP2: 1.0R (33% size)
- TP3: 2.0R trailing (34% size, 1.5 ATR)

Strategy file: strategy.py
Pine Script: strategy.pine

Confirm this strategy? (y/n)
```

---

## 5. Stage 4: ML Enhancement (ai-trade-brain, optional)

### What happens

If the user opted for ML enhancement, Trade Master routes to `ai-trade-brain` to add an ML prediction layer.

### What ai-trade-brain produces

```
=== ML ENHANCEMENT COMPLETE ===

ML Model: XGBoost Classifier
- Predicts: LONG / SHORT / WAIT
- Probability calibration: Platt scaling
- Features: 17 engineered features from indicators + price + volume
- Training: Walk-forward validated (10 folds)
- OOS Sharpe: 1.2 (robustness: 0.75)

Integration:
- The ML model acts as a confluence filter
- Only take signals where ML probability > 0.6
- ML model output is included in the signal JSON

Model artifacts:
- model.pkl (trained model)
- scaler.pkl (feature scaler)
- training_report.json

Confirm ML integration? (y/n)
```

---

## 6. Stage 5: Testing and Validation (backtest-forge)

### What happens

Trade Master routes to `backtest-forge` to run the complete test suite on the strategy.

### What backtest-forge produces

```
=== TESTING COMPLETE ===

4 Test Types:
1. Unit Tests: 6/6 passed ✓
2. Integration Tests: 4/4 passed ✓
3. Backtest (1 year BTCUSDT 1h): 
   - Total Return: 35.2%
   - Sharpe: 1.45
   - Max DD: 18.3%
   - Win Rate: 52%
   - Expectancy: 0.18R
4. Forward Test: Not yet run (pending)

5 Validation Methods:
1. Walk-Forward: Robustness 0.72 (PASS)
2. Monte Carlo: P(ruin 50%) = 3.2% (SAFE)
3. Purged K-Fold: Mean Sharpe 1.1 (PASS)
4. Parameter Stability: 0.78 (STABLE)
5. Regime-Stratified: No failing regimes (PASS)

Go Live Checklist: 11/12 passed
  ⚠ Forward test not yet run

Reports:
- HTML: test_results/report.html
- JSON: test_results/report.json
- Markdown: test_results/report.md

Recommendation: Run forward test (30 days) before going live.
```

---

## 7. Stage 6: Deployment Preparation

### What happens

Trade Master prepares the user for deployment:

```
=== DEPLOYMENT PREPARATION ===

Pre-deployment checklist:

1. Forward Test
   [ ] Run shadow trading for 30 days
   [ ] Verify forward metrics match backtest
   [ ] Complete 50+ forward trades

2. Infrastructure
   [ ] Set up VPS for 24/7 operation
   [ ] Configure exchange API keys
   [ ] Set up Telegram alerts (optional)
   [ ] Configure kill switch

3. Risk Management
   [ ] Set daily DD limit (5%)
   [ ] Configure max concurrent positions (1)
   [ ] Set up account monitoring
   [ ] Prepare withdrawal protocol

4. Documentation
   [ ] Document strategy logic
   [ ] Document emergency procedures
   [ ] Set up journal template

5. Capital
   [ ] Start with 25% of intended capital
   [ ] Scale up after 30 days of profitable live trading
   [ ] Withdraw profits monthly

Project saved: proj_2024_001

Ready for deployment after forward test passes.
```

---

## 8. Final Report

After all stages complete, Trade Master produces a final summary:

```
=== BUILD BOT COMPLETE ===

Project: BTC Scalping Bot (proj_2024_001)
Duration: 6 stages completed

Skills Used:
1. indicator-forge — Designed 4 indicators (LSI, OBQS, DDD, VPSC)
2. perp-scalper-pro — Configured 6 setups + 5 filters + aggressive risk
3. ai-trade-brain — Trained XGBoost classifier (robustness 0.75)
4. backtest-forge — Full test suite (11/12 checklist passed)

Artifacts:
- indicators/ (4 indicator files)
- strategy.py (main strategy)
- strategy.pine (TradingView version)
- model.pkl (ML model)
- test_results/ (HTML + JSON + Markdown reports)

Performance (Backtest):
- Total Return: 35.2%
- Sharpe: 1.45
- Max DD: 18.3%
- Win Rate: 52%
- Expectancy: 0.18R

Validation:
- Walk-Forward: PASS (robustness 0.72)
- Monte Carlo: SAFE (P(ruin) = 3.2%)
- Regime: PASS (no failing regimes)
- Parameter Stability: STABLE (0.78)

Next Steps:
1. Run forward test for 30 days
2. If forward test passes, deploy at 25% capital
3. Scale to full capital after 30 days profitable live

Project saved. Resume with: "Continue project proj_2024_001"
```

---

## Python Implementation

```python
from dataclasses import dataclass, field
from typing import List, Optional, Dict
from datetime import datetime


@dataclass
class BuildBotState:
    """State for the Build Bot workflow."""
    project_id: str
    stage: int = 1
    requirements: Dict = field(default_factory=dict)
    indicators: List[Dict] = field(default_factory=list)
    strategy: Optional[Dict] = None
    ml_model: Optional[Dict] = None
    test_results: Optional[Dict] = None
    stages_completed: List[int] = field(default_factory=list)
    
    STAGES = {
        1: "Requirements Gathering",
        2: "Indicator Design (indicator-forge)",
        3: "Strategy Design (perp-scalper-pro / futures-trading-pro)",
        4: "ML Enhancement (ai-trade-brain) — optional",
        5: "Testing and Validation (backtest-forge)",
        6: "Deployment Preparation",
    }
    
    def next_stage(self) -> Optional[str]:
        """Get the next stage name."""
        if self.stage < 6:
            self.stage += 1
            return self.STAGES[self.stage]
        return None
    
    def summary(self) -> str:
        """Generate a summary of the current state."""
        lines = [
            f"Project: {self.project_id}",
            f"Current Stage: {self.stage} - {self.STAGES[self.stage]}",
            f"Stages Completed: {self.stages_completed}",
            "",
            "Requirements:",
        ]
        for k, v in self.requirements.items():
            lines.append(f"  {k}: {v}")
        
        if self.indicators:
            lines.append(f"\nIndicators: {len(self.indicators)} designed")
        if self.strategy:
            lines.append(f"Strategy: {self.strategy.get('name', 'N/A')}")
        if self.ml_model:
            lines.append(f"ML Model: {self.ml_model.get('type', 'N/A')}")
        if self.test_results:
            lines.append(f"Test Results: {self.test_results.get('status', 'N/A')}")
        
        return "\n".join(lines)
```

---

## Final notes

The Build Bot workflow is the most complex, involving all 5 sibling skills. By breaking it into 6 stages with user confirmation at each step, Trade Master keeps the user in control while leveraging the full power of the ecosystem.

The next file (`references/03-workflow-test-bot.md`) covers the simpler Test Bot workflow.
