---
name: perp-scalper-pro
description: >-
  Aggressive scalping system specialized for crypto perpetual futures on 1-minute and 5-minute timeframes. Outputs production-ready JSON signals with side (LONG/SHORT), entry, stop_loss, three take-profit targets (TP1=0.5R, TP2=1R, TP3=2R trailing), and position size. Implements 6 high-probability scalping setups (Imbalance+FVG fill, Liquidity sweep+CHoCH, VWAP reclaim, Volume spike breakout, Trend pullback continuation, Range extreme fade) with full Pine Script v5 + Python implementations. Enforces 5 mandatory filters before any signal fires: Volatility Filter (ATR percentile 30-80), Spread Filter (<0.05% spread), News Filter (no trades 5min around scheduled events), Time Filter (avoid low-liquidity hours), Daily DD Filter (5% daily loss limit). Aggressive risk model: 2-3% risk per trade, 5% daily DD limit, max 1 concurrent position. Designed as the execution layer in a 4-skill ecosystem: pairs with futures-trading-pro (general trading discipline), indicator-forge (novel indicator design), and ai-trade-brain (ML-validated decisions). Use this skill whenever the user mentions scalping, 1-minute charts, 5-minute charts, scalp signals, scalp bot, quick trades, fast entries, micro timeframes, fast in-and-out, scalping setups, TP/SL calculation, or any "give me a quick LONG/SHORT signal for BTC perp" request — even if they only say "I want to scalp the 1m chart" or "what's a good 5m setup right now."
---

# Perp Scalper Pro — The 1m/5m Futures Scalping Specialist

This skill is a specialist, not a generalist. It does not work on 1H, 4H, or daily timeframes — those belong to the `futures-trading-pro` skill. Perp Scalper Pro is purpose-built for the micro timeframes (1m and 5m) where execution speed, fee math, and filter discipline matter more than directional analysis.

## Why this skill exists

The 1-minute and 5-minute timeframes are where most retail traders lose money — not because the setups are bad, but because:

1. **Fees dominate.** A round-trip taker order on Binance costs 0.10% (0.05% per side). A 0.2% scalp target loses 50% of its gross profit to fees. The math is unforgiving.
2. **Slippage is real.** A market order on a 1m bar pushes price against you. On illiquid perps, this can be 0.1-0.3% per order.
3. **Noise dominates signal.** 1m bars are 80% noise, 20% signal. Without aggressive filtering, you trade noise.
4. **Time decay is constant.** A scalp that does not move in your favor within 5-15 minutes is probably wrong. Holding losers is fatal.
5. **Filters are mandatory.** A scalper without filters is a gambler. This skill enforces 5 mandatory filters before any signal fires.

This skill provides the discipline — the setups, the math, the filters — that turns 1m/5m scalping from gambling into a structured edge.

## Scope — what this skill covers and what it does not

**In scope:**
- Crypto perp futures on Binance, Bybit, OKX, Hyperliquid
- 1-minute and 5-minute timeframes ONLY
- Aggressive scalping: hold time 1-15 minutes, targets 0.2%-1%
- 6 specific setups (see `references/02-setup-catalog.md`)
- 5 mandatory filters (see `references/05-filters-and-gates.md`)
- 3-tier TP structure (TP1=0.5R, TP2=1R, TP3=2R trailing)
- Aggressive risk: 2-3% per trade, 5% daily DD limit
- Code in Pine Script v5 + Python

**Out of scope (redirect to sibling skills):**
- 1H+ swing trading → `futures-trading-pro` skill
- Designing novel indicators → `indicator-forge` skill
- ML-based predictions → `ai-trade-brain` skill
- "Predict what BTC will do today" → no skill gives predictions; this skill gives setups

## The 4-Skill Ecosystem

This skill is part of a 4-skill ecosystem. Understanding how they fit together is essential:

```
┌─────────────────────────────────────────────────────────┐
│ indicator-forge                                          │
│   Designs and invents novel indicators (DDD, LSI,        │
│   OBQS, VPSC, etc.) for use in any of the other skills   │
└─────────────────────────────────────────────────────────┘
                          ↓ provides indicators
┌─────────────────────────────────────────────────────────┐
│ ai-trade-brain                                           │
│   ML models that produce probabilistic decisions        │
│   (LONG/SHORT/WAIT with calibrated probabilities)        │
└─────────────────────────────────────────────────────────┘
                          ↓ provides ML confluence
┌─────────────────────────────────────────────────────────┐
│ perp-scalper-pro (THIS SKILL)                           │
│   Executes scalping setups on 1m/5m with:               │
│   - 6 specific setups                                    │
│   - 5 mandatory filters                                  │
│   - Aggressive risk model (2-3% per trade)              │
│   - 3-tier TP/SL structure                               │
│   Outputs JSON signals ready for automation             │
└─────────────────────────────────────────────────────────┘
                          ↓ enforces discipline via
┌─────────────────────────────────────────────────────────┐
│ futures-trading-pro                                      │
│   Provides the foundational risk math, journal schema,   │
│   and Catastrophic Mistakes Catalog that all scalpers    │
│   must respect                                           │
└─────────────────────────────────────────────────────────┘
```

When a request comes in, classify which skill it belongs to. If it's about 1m/5m scalping, you are in the right place. If it's about anything else, redirect to the appropriate sibling.

## The Scalping Decision Pipeline

Every signal produced by this skill follows a 4-stage pipeline. No stage can be skipped.

```
┌─────────────────────────────────────────────────────────┐
│ STAGE 1: SETUP DETECTION                                │
│   Scan for one of 6 setups (references/02)              │
│   - Imbalance+FVG fill                                   │
│   - Liquidity sweep+CHoCH                                │
│   - VWAP reclaim                                          │
│   - Volume spike breakout                                 │
│   - Trend pullback continuation                           │
│   - Range extreme fade                                    │
│   If no setup detected → output: WAIT                    │
├─────────────────────────────────────────────────────────┤
│ STAGE 2: FILTER CHECK                                    │
│   Run all 5 filters (references/05)                      │
│   - Volatility Filter (ATR percentile 30-80)             │
│   - Spread Filter (<0.05%)                               │
│   - News Filter (no trades 5min around events)           │
│   - Time Filter (avoid 2-5 AM UTC)                       │
│   - Daily DD Filter (stop if 5% daily loss)              │
│   If any filter fails → output: WAIT (filter reason)    │
├─────────────────────────────────────────────────────────┤
│ STAGE 3: TP/SL CALCULATION                              │
│   Given entry, ATR, and setup type, compute:            │
│   - Stop loss (setup-specific ATR multiplier)            │
│   - TP1 = 0.5R (lock profit, move stop to BE)           │
│   - TP2 = 1.0R (take half remaining)                    │
│   - TP3 = 2.0R (trail with 1.5 ATR)                     │
│   See references/04                                      │
├─────────────────────────────────────────────────────────┤
│ STAGE 4: POSITION SIZING                                 │
│   Aggressive risk: 2-3% of account per trade            │
│   Position size = (account × risk%) / stop_distance    │
│   Leverage falls out of the math (typically 5-10x)      │
│   See references/06                                      │
└─────────────────────────────────────────────────────────┘
                          ↓
              JSON SIGNAL OUTPUT
```

## The Universal Signal Output Format

Every signal produced by this skill follows this JSON schema. Consistency is enforced — no fields are optional.

```json
{
  "timestamp": "2024-09-19T14:30:00Z",
  "symbol": "BTCUSDT",
  "exchange": "binance",
  "timeframe": "1m",
  "side": "LONG",
  "setup_type": "liquidity_sweep_choch",
  "entry_price": 60150.0,
  "stop_loss": 59950.0,
  "take_profits": {
    "tp1": { "price": 60250.0, "r_multiple": 0.5, "size_pct": 33 },
    "tp2": { "price": 60350.0, "r_multiple": 1.0, "size_pct": 33 },
    "tp3": { "price": 60550.0, "r_multiple": 2.0, "size_pct": 34, "trailing": true }
  },
  "position_sizing": {
    "account_equity": 50000.0,
    "risk_pct": 2.0,
    "risk_dollars": 1000.0,
    "stop_distance": 200.0,
    "position_size_coin": 5.0,
    "position_notional": 300750.0,
    "leverage": 6.0,
    "margin_required": 50125.0
  },
  "filters_passed": {
    "volatility": { "atr_percentile": 65, "passed": true },
    "spread": { "spread_pct": 0.012, "passed": true },
    "news": { "next_event_minutes": 45, "passed": true },
    "time": { "utc_hour": 14, "passed": true },
    "daily_dd": { "daily_pnl_pct": -1.2, "passed": true }
  },
  "confidence": 0.72,
  "rationale": "Bullish liquidity sweep below 60,000 followed by 1m MSS. ATR in normal range. No news for 45min. Funding neutral.",
  "invalidation": "1m close below 59,900 invalidates the sweep."
}
```

If the output is not this format, it is wrong. Every field is mandatory.

## Decision Tree — Which Setup

Start at the top. Take the first match.

```
Did price just fill a Fair Value Gap with an imbalance signal?
  → YES → Setup: Imbalance+FVG fill (references/02 §1)

Did price sweep a recent session high/low, then produce a CHoCH on 1m?
  → YES → Setup: Liquidity sweep+CHoCH (references/02 §2)

Did price reclaim the session VWAP with above-average volume?
  → YES → Setup: VWAP reclaim (references/02 §3)

Did price break a consolidation range with >3x average volume?
  → YES → Setup: Volume spike breakout (references/02 §4)

Is price pulling back to 20 EMA in a strong trend (ADX > 25)?
  → YES → Setup: Trend pullback continuation (references/02 §5)

Is price at the session range extreme with mean-reversion confluence?
  → YES → Setup: Range extreme fade (references/02 §6)

None of the above?
  → Output: WAIT (no setup detected)
```

## Reference Routing Table

| When the user wants… | Read this |
|---|---|
| Why 1m/5m scalping is different, fee math, session timing | `references/01-scalping-mechanics.md` |
| The 6 setups with entry triggers and invalidations | `references/02-setup-catalog.md` |
| Pine Script v5 and Python code for each setup | `references/03-entry-signals.md` |
| How to compute stop and 3 TPs from entry + ATR + setup | `references/04-tp-sl-management.md` |
| The 5 mandatory filters and their thresholds | `references/05-filters-and-gates.md` |
| Aggressive risk model: 2-3% per trade, position sizing | `references/06-aggressive-risk-model.md` |
| How this skill integrates with futures-trading-pro, indicator-forge, ai-trade-brain | `references/07-integration-with-ecosystem.md` |

## Anti-Patterns to Refuse on Sight

1. **No filter check** — Refuse. A scalping signal without all 5 filters passing is gambling.
2. **Single TP** — Refuse. The 3-tier TP structure (TP1=0.5R, TP2=1R, TP3=2R trailing) is mandatory for scalping psychology.
3. **Stop too tight** — Refuse. Stops < 0.3 ATR will be killed by noise. Minimum 0.5 ATR for any setup.
4. **Stop at round number** — Refuse. Stops at $60,000, $61,000 etc. will be hunted. Place stops beyond structural levels.
5. **Trading illiquid perps** — Refuse. If OI < $100M or spread > 0.05%, the perp is not scalping-eligible.
6. **Holding through news** — Refuse. Close positions 5 minutes before scheduled CPI/FOMC/NFP.
7. **Multiple concurrent positions** — Refuse. Max 1 concurrent position in scalping — correlation risk is too high.
8. **Risk > 3% per trade** — Refuse. Aggressive does not mean suicidal. 3% is the hard cap.
9. **"Just give me a signal"** — Refuse. The skill produces signals only when a setup is detected AND all filters pass. No setup = WAIT.

## Bundled Scripts

This skill ships four Python scripts in `scripts/`. All are pure Python (numpy/pandas where needed).

| Script | What it does |
|---|---|
| `scripts/scalping_signal_generator.py` | The main signal generator. Input: OHLCV data + account config. Output: JSON signal with all fields. Implements all 6 setups, all 5 filters, TP/SL logic, position sizing. CLI + importable. |
| `scripts/tp_sl_calculator.py` | Computes stop and 3 TPs from entry, ATR, and setup type. Handles all 6 setups with their specific multipliers. |
| `scripts/filter_check.py` | Checks all 5 filters given market state. Returns pass/fail with reason. |
| `scripts/daily_pnl_tracker.py` | Tracks today's trades and daily P&L. Used by the DD filter. |

## Workflow Example (end-to-end)

User says: *"Give me a scalp signal for BTCUSDT perp on 1m."*

What you do:

1. **Get current market state** — Pull 1m OHLCV for the last 200 bars. Compute ATR, EMA20, EMA50, VWAP, recent session high/low.
2. **Run setup detection** (Stage 1) — Check each of the 6 setups. Suppose the most recent bars show: price swept below the session low at 59,950, then printed a bullish CHoCH (broke above 60,050). This matches setup #2 (Liquidity sweep+CHoCH).
3. **Run filters** (Stage 2) — Check all 5:
   - Volatility: ATR percentile = 62 → PASS (30-80 range)
   - Spread: 0.012% → PASS (< 0.05%)
   - News: Next CPI in 45 min → PASS (> 5 min away)
   - Time: 14:00 UTC → PASS (not 2-5 AM)
   - Daily DD: Today's P&L = -1.2% → PASS (< 5%)
4. **Compute TP/SL** (Stage 3) — For Liquidity sweep+CHoCH setup, stop multiplier = 1.5 ATR. ATR = 130. Stop = 60,150 - 1.5×130 = 59,955 (round below sweep low at 59,950 → 59,940). TP1 = entry + 0.5R = 60,150 + 0.5×210 = 60,255. TP2 = 60,150 + 210 = 60,360. TP3 = 60,150 + 2×210 = 60,570 (trailing).
5. **Compute position size** (Stage 4) — Account = $50,000. Risk = 2% = $1,000. Stop distance = $210. Position size = 1000/210 = 4.76 BTC. Notional = 4.76 × 60,150 = $286,314. Leverage = 286,314 / 50,000 ≈ 5.7x.
6. **Output JSON** — Assemble the complete signal with all fields, including rationale and invalidation.

The user receives a complete, actionable signal with entry, stop, 3 TPs, size, and the reasoning — ready to execute or pass to a bot.

## When the user brings a chart or setup

If the user describes a setup they see and asks "is this a valid scalp signal?", run this diagnostic:

1. **Identify the setup** — Which of the 6 setups matches? If none, it is not a scalping signal.
2. **Check the filters** — Are all 5 filters passing? If any fails, the signal is invalid regardless of setup quality.
3. **Compute the TP/SL** — Are the stops and targets reasonable for the setup type and ATR?
4. **Check the risk** — Is the position size within the 2-3% aggressive range?
5. **Validate the invalidation** — Is there a clear level where the thesis is wrong?

If all four pass, the signal is valid. If any fails, explain why and what to fix.

## Final reminder

The model reading this skill is smart. The trader using it is aggressive but disciplined. The skill's job is to enforce the discipline that prevents aggressive risk from becoming account death.

Scalping is not about being right often — it is about:
1. **Cutting losers fast** (max 1R loss per trade, enforced by stop)
2. **Letting small winners compound** (3-tier TP structure)
3. **Refusing to trade when filters fail** (5 mandatory filters)
4. **Respecting daily DD limits** (5% hard cap)
5. **Never trading without a setup** (6 specific setups, no improvisation)

A scalper who internalizes this skill does not need the skill anymore — they have become the skill. The skill's job is to be there during the gap between aggression and discipline, which is where every scalp blow-up happens.

Scalp well. Cut fast. Filter everything. The market will give you another signal in 5 minutes.
