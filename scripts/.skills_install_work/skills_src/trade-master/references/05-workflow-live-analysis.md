# 05 — Workflow: Live Analysis

This file covers the Live Analysis workflow — getting real-time market analysis and trading signals from the appropriate sibling skill.

## Table of Contents

1. Workflow Overview
2. Stage 1: Determine Trading Style
3. Stage 2: Generate Live Signals
4. Stage 3: Present Signals to User
5. The Signal Output Format
6. Multi-Asset Analysis

---

## 1. Workflow Overview

```
Stage 1: Determine Trading Style
  ↓ (scalping or swing?)
Stage 2: Generate Live Signals
  ↓ (route to perp-scalper-pro OR futures-trading-pro)
Stage 3: Present Signals
  ↓
Done (or continue monitoring)
```

---

## 2. Stage 1: Determine Trading Style

### What happens

Trade Master asks the user about their trading style:

```
What type of analysis do you need?

1. Scalping signal (1m/5m timeframe) — quick in and out
2. Swing trading signal (1h/4h/1D timeframe) — hold for hours/days
3. Market overview — current regime and conditions

Which would you like? (1-3)
```

### Routing logic

```python
if style == 'scalping':
    route_to('perp-scalper-pro')
elif style == 'swing':
    route_to('futures-trading-pro')
elif style == 'overview':
    route_to('futures-trading-pro', mode='briefing')
```

---

## 3. Stage 2: Generate Live Signals

### For scalping signals (perp-scalper-pro)

```
Trade Master → perp-scalper-pro

"Generate a scalping signal for BTCUSDT 1m:
- Exchange: Binance
- Account: $50,000
- Risk: 2% (aggressive)
- Check all 5 filters"

perp-scalper-pro:
1. Fetches live OHLCV data (last 200 bars)
2. Computes indicators (ATR, EMA, VWAP, etc.)
3. Runs 6 setup detectors
4. Runs 5 mandatory filters
5. If setup detected AND all filters pass:
   → Generate JSON signal
6. If no setup OR filter fails:
   → Return WAIT signal
```

### For swing signals (futures-trading-pro)

```
Trade Master → futures-trading-pro

"Generate a swing trading signal for BTCUSDT 4H:
- Use the Daily Market Briefing protocol
- Check funding, OI, key levels
- Identify setups"

futures-trading-pro:
1. Runs the Daily Market Briefing protocol
2. Identifies key levels, regime, catalysts
3. Checks for valid setups (OB, FVG, MSS, etc.)
4. If valid setup found:
   → Generate signal with entry, stop, target
5. If no setup:
   → Return "stand aside" recommendation
```

---

## 4. Stage 3: Present Signals to User

### Signal presentation

Trade Master presents the signal in a clear, actionable format:

```
=== LIVE SIGNAL ===

Time: 2024-09-19 14:30 UTC
Asset: BTCUSDT Perp (Binance)
Timeframe: 1m

SIGNAL: LONG
Setup: Liquidity Sweep + CHoCH
Confidence: 75%

ENTRY: $60,150
STOP:  $59,955 (1.5 ATR below)
TP1:   $60,248 (0.5R) — 33% size, move stop to BE
TP2:   $60,345 (1.0R) — 33% size
TP3:   $60,540 (2.0R) — 34% size, trailing 1.5 ATR

POSITION SIZING:
  Account: $50,000
  Risk: 2% = $1,000
  Size: 5.13 BTC ($308,448 notional)
  Leverage: 6.17x
  Margin: $50,000

FILTERS PASSED:
  ✓ Volatility: ATR 65th percentile (normal)
  ✓ Spread: 0.012% (under 0.05%)
  ✓ News: Next event in 45 min (safe)
  ✓ Time: 14:00 UTC (normal hours)
  ✓ Daily DD: -1.2% (under 5% limit)

RATIONALE:
Bullish liquidity sweep below 60,000 followed by 1m MSS.
ATR in normal range. No news for 45min. Funding neutral.

INVALIDATION:
1m close below 59,900 invalidates the sweep.

⚠️ This is a signal, not financial advice.
   Trade at your own risk. Use proper position sizing.
```

### WAIT signal presentation

When no signal is generated:

```
=== LIVE SIGNAL ===

Time: 2024-09-19 14:30 UTC
Asset: BTCUSDT Perp (Binance)
Timeframe: 1m

SIGNAL: WAIT

Reason: No setup detected
- No FVG fill in progress
- No recent liquidity sweep
- VWAP not reclaimed
- No volume breakout
- Not at trend pullback level
- Not at range extreme

Filters Status:
  ✓ Volatility: Normal (62nd percentile)
  ✓ Spread: 0.015% (OK)
  ⚠ News: CPI in 3 minutes (BLOCKED)
  ✓ Time: Normal hours
  ✓ Daily DD: +0.5% (OK)

Recommendation: Wait for CPI release and 5-minute buffer.
Next possible signal: ~14:38 UTC (after CPI buffer expires)
```

---

## 5. The Signal Output Format

Every live signal follows a standardized JSON format:

```json
{
  "timestamp": "2024-09-19T14:30:00Z",
  "symbol": "BTCUSDT",
  "exchange": "binance",
  "timeframe": "1m",
  "side": "LONG",
  "setup_type": "sweep_choch",
  "entry_price": 60150.0,
  "stop_loss": 59955.0,
  "take_profits": {
    "tp1": {"price": 60248.0, "r_multiple": 0.5, "size_pct": 33},
    "tp2": {"price": 60345.0, "r_multiple": 1.0, "size_pct": 33},
    "tp3": {"price": 60540.0, "r_multiple": 2.0, "size_pct": 34, "trailing": true}
  },
  "position_sizing": {
    "account_equity": 50000,
    "risk_pct": 2.0,
    "risk_dollars": 1000,
    "position_size_coin": 5.13,
    "position_notional": 308448,
    "leverage": 6.17
  },
  "filters_passed": {
    "volatility": {"atr_percentile": 65, "passed": true},
    "spread": {"spread_pct": 0.012, "passed": true},
    "news": {"next_event_minutes": 45, "passed": true},
    "time": {"utc_hour": 14, "passed": true},
    "daily_dd": {"daily_pnl_pct": -1.2, "passed": true}
  },
  "confidence": 0.75,
  "rationale": "Bullish sweep + CHoCH at session low...",
  "invalidation": "1m close below 59,900"
}
```

---

## 6. Multi-Asset Analysis

### Scanning multiple assets

If the user wants to scan multiple assets:

```
User: "Scan BTC, ETH, and SOL for signals."

Trade Master:
1. Route to perp-scalper-pro (or futures-trading-pro)
2. For each asset:
   - Fetch live data
   - Run setup detection
   - Run filters
3. Present results:

=== MULTI-ASSET SCAN ===

BTCUSDT:
  Signal: LONG (sweep_choch)
  Confidence: 75%
  Entry: $60,150

ETHUSDT:
  Signal: WAIT
  Reason: No setup detected

SOLUSDT:
  Signal: SHORT (range_fade)
  Confidence: 65%
  Entry: $145.20

Recommendation: BTC has the highest-confidence signal.
```

### Watchlist monitoring

For continuous monitoring:

```
User: "Monitor BTC, ETH, SOL, BNB and alert me when signals appear."

Trade Master:
1. Set up monitoring loop
2. Check each asset every 1 minute
3. When a signal appears:

ALERT: SOLUSDT signal detected
  Side: SHORT
  Setup: Range fade at $145.20
  Confidence: 65%
  
  Action required: Review and execute within 2 minutes
  (signal expires after 5 minutes)
```

---

## Python Implementation

```python
from dataclasses import dataclass
from typing import Optional, List
from datetime import datetime, timezone


@dataclass
class LiveAnalysisState:
    """State for the Live Analysis workflow."""
    style: str = 'scalping'  # 'scalping' or 'swing'
    assets: List[str] = None
    timeframe: str = '1m'
    account_equity: float = 50000
    risk_pct: float = 2.0
    monitoring: bool = False
    
    def generate_signal(self, asset: str) -> dict:
        """Generate a live signal for one asset."""
        if self.style == 'scalping':
            return self._generate_scalping_signal(asset)
        else:
            return self._generate_swing_signal(asset)
    
    def _generate_scalping_signal(self, asset: str) -> dict:
        """Route to perp-scalper-pro for signal generation."""
        # In practice, this would call perp-scalper-pro
        from perp_scalper_pro.scalping_signal_generator import ScalpingSignalGenerator
        
        generator = ScalpingSignalGenerator(risk_pct=self.risk_pct)
        
        # Fetch live data (placeholder)
        df = self._fetch_live_data(asset, self.timeframe)
        
        signal = generator.generate_signal(
            df=df,
            symbol=asset,
            exchange='binance',
            timeframe=self.timeframe,
            account_equity=self.account_equity,
        )
        
        return signal
    
    def _generate_swing_signal(self, asset: str) -> dict:
        """Route to futures-trading-pro for signal generation."""
        # In practice, this would call futures-trading-pro
        # For now, return a placeholder
        return {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'symbol': asset,
            'signal': 'WAIT',
            'reason': 'No swing setup detected',
        }
    
    def _fetch_live_data(self, asset: str, timeframe: str):
        """Fetch live OHLCV data from exchange."""
        # Placeholder — in practice, use ccxt or exchange API
        import pandas as pd
        import numpy as np
        
        np.random.seed(42)
        n = 200
        prices = [60000]
        for _ in range(n-1):
            prices.append(prices[-1] + np.random.normal(0, 100))
        
        return pd.DataFrame({
            'timestamp': range(n),
            'open': prices,
            'high': [p + 50 for p in prices],
            'low': [p - 50 for p in prices],
            'close': prices,
            'volume': np.random.uniform(100, 500, n),
        })
    
    def scan_multiple(self, assets: List[str]) -> List[dict]:
        """Scan multiple assets for signals."""
        results = []
        for asset in assets:
            signal = self.generate_signal(asset)
            results.append(signal)
        return results
```

---

## Final notes

The Live Analysis workflow provides real-time signals by routing to the appropriate sibling skill. For scalping (1m/5m), it uses perp-scalper-pro with its 6 setups and 5 filters. For swing trading (1h+), it uses futures-trading-pro with its Daily Market Briefing protocol.

The next file (`references/06-workflow-learning.md`) covers the Learning workflow for educational content.
