# Changelog — futures-trading-pro

## 1.0 — 2026-09-19 (initial release)

First release of `futures-trading-pro` — a comprehensive, advanced-only trading system for crypto perpetual futures on Binance, Bybit, OKX, and Hyperliquid.

### Design Decisions

This skill was designed with five explicit constraints, chosen to make it distinct from generic "trading advice" content:

1. **Advanced-only audience.** No re-explanation of basics (what is a long, what is leverage). The skill assumes the user already knows the fundamentals and is looking for the operational discipline that separates professionals from gamblers. This is documented in the scope section of `SKILL.md` and enforced in `references/07-catastrophic-mistakes.md` (Mistake #23: Trading Without Understanding the Mechanics).

2. **Crypto-futures-only focus.** The mechanics of crypto perps (funding, OI, liquidation cascades, on-chain flows) are materially different from traditional commodity/index futures. The skill covers Binance, Bybit, OKX, and Hyperliquid specifically. Traditional CME/ICE futures are out of scope and explicitly redirected.

3. **Practitioner-rigorous tone.** The skill reads like a professional trader's journal, not a motivational book. No emojis in the body content (only in script outputs where they serve as visual status indicators). No filler. Every claim is operational.

4. **Five signature features.** These are the tools that distinguish this skill from any other trading content:
   - The 3-Second Trading Decision Framework (`references/08-decision-frameworks.md` §1)
   - The Catastrophic Mistakes Catalog — 30 entries (`references/07-catastrophic-mistakes.md`)
   - The Pre-Trade Checklist — 12 points (`references/08-decision-frameworks.md` §2)
   - The Daily Market Briefing Protocol (`references/08-decision-frameworks.md` §3)
   - The Trader's Journal Schema (`references/08-decision-frameworks.md` §4)

5. **Six runnable Python scripts.** All deterministic, all pure-Python (numpy/pandas only where needed), all CLI + importable:
   - `scripts/position_sizer.py` — risk-first position sizing with liquidation price estimate
   - `scripts/kelly_calculator.py` — Kelly criterion with fractional Kelly recommendations
   - `scripts/risk_of_ruin.py` — Monte Carlo risk-of-ruin simulator (10k runs)
   - `scripts/backtest_engine.py` — minimal-but-rigorous backtesting with funding + slippage modeling
   - `scripts/journal_validator.py` — enforces the Journal Schema on entry JSON
   - `scripts/funding_analyzer.py` — cross-exchange funding rate puller with anomaly detection

### File Structure

```
futures-trading-pro/
├── SKILL.md                            (navigator, ~250 lines)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-market-structure.md          (perps, funding, OI, liquidation, exchange-specifics)
│   ├── 02-technical-analysis.md        (market structure, ICT/SMC, volume profile, MTF confluence)
│   ├── 03-fundamentals-and-onchain.md  (funding as positioning, OI dynamics, on-chain flows, macro)
│   ├── 04-risk-and-position-sizing.md  (Kelly, R-multiples, expectancy, risk of ruin)
│   ├── 05-trading-psychology.md        (tilt, FOMO, revenge, drawdown, discipline protocols)
│   ├── 06-algo-and-automation.md       (API integration, backtesting, Pine Script, regime detection)
│   ├── 07-catastrophic-mistakes.md     (SIGNATURE: 30-entry A-Z mistake catalog)
│   └── 08-decision-frameworks.md       (SIGNATURE: 4 operational frameworks)
├── scripts/
│   ├── position_sizer.py
│   ├── kelly_calculator.py
│   ├── risk_of_ruin.py
│   ├── backtest_engine.py
│   ├── journal_validator.py
│   └── funding_analyzer.py
└── self-eval/
    ├── README.md
    └── golden-set.json                  (12-case dogfooding set)
```

### Why this skill exists

Most trading content stops at "use a stop loss" and "risk 1% per trade." Real futures traders blow up for subtler reasons: they size positions on notional instead of risk; they treat leverage as a strategy choice rather than a function of stop distance; they read funding rate as a directional signal without context; they cut winners because the position feels heavy; they refuse to journal because the losses are too painful to look at; they hop strategies because the last one had a drawdown.

Every one of those failures has a name, a diagnosis, and a fix. This skill gives the trader the vocabulary to name what is going wrong and the frameworks to fix it.

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format (YAML frontmatter + markdown body + bundled resources).
- Scripts require Python 3.8+ and standard library only (with optional numpy/pandas for some scripts).
- No external API keys required for any bundled script — all use public endpoints or local computation.

### Future Roadmap (not in this release)

- Description optimization via the skill-creator's `run_loop.py` after user feedback
- Optional addition of `references/09-advanced-setups.md` for specific trade patterns (ICT OB+MSS, FVG fill, liquidity sweep+CHoCH) with worked examples
- Optional addition of `scripts/portfolio_optimizer.py` for multi-asset position sizing with correlation matrix
- Optional addition of `scripts/regime_classifier.py` for automated regime detection from OHLCV + funding + OI data

### Known Limitations

- The `scripts/backtest_engine.py` is intentionally minimal — for production backtesting, use a more complete framework (e.g., vectorbt, backtrader, or a custom engine with proper tick-level modeling).
- The `scripts/funding_analyzer.py` makes live API calls and may be rate-limited or temporarily blocked by exchanges. The script degrades gracefully (warns and continues).
- The `references/02-technical-analysis.md` does not cover Elliott Wave or Fibonacci in depth — these are mentioned only as deprecated approaches. If users want them, a separate reference file can be added.
- The Catastrophic Mistakes Catalog has 30 entries. More could be added (Mistake #31+, etc.) based on user feedback. The self-eval golden set has 12 cases covering routing, math, diagnosis, validation, checklist, decision, regime, and refusal.

### Acknowledgments

The structure of this skill was inspired by the `prompt-engineering` and `subagent-skill-creator` skills (v2.0) — specifically their use of:
- A SKILL.md navigator with decision trees and reference routing tables
- Reference files organized by domain
- Bundled scripts for deterministic operations
- Self-eval golden sets for dogfooding
- CHANGELOG for tracking design decisions

The trading content itself is original, derived from established futures trading literature and practitioner experience. No external content was copied.
