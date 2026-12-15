# Changelog — indicator-forge

## 1.0 — 2026-09-19 (initial release)

First release of `indicator-forge` — a quant-academic system for designing, inventing, and writing novel trading indicators and complete strategies for crypto futures. Outputs production-ready Pine Script v5 and Python code.

### Design Decisions

This skill was designed with five explicit constraints:

1. **Quant-academic tone.** The skill reads like a quant research notebook. Every indicator has a mathematical derivation, parameter rationale, and known limitations. No hand-waving.

2. **Pine Script v5 + Python dual output.** Every indicator ships in both languages. Pine Script for TradingView live trading; Python for backtesting and automation.

3. **Innovation Framework.** The skill teaches a methodology for inventing genuinely novel indicators (not reparameterizations). The framework is based on three sources of true novelty: cross-domain transfer, decomposition, and composition operators.

4. **Six indicator families.** Trend/Momentum, SMC/ICT, Volume/OrderFlow, Funding/OI (crypto-specific), Risk-based, ML/Math. Each family has 3 novel indicators with full math + code, totaling 18 novel indicators.

5. **Five bundled scripts.** All pure Python: generate_pine_template.py, strategy_backtester.py, indicator_novelty_checker.py, indicator_doc_generator.py, walk_forward_analyzer.py.

### File Structure

```
indicator-forge/
├── SKILL.md                            (navigator)
├── CHANGELOG.md                        (this file)
├── references/
│   ├── 01-innovation-framework.md      (methodology for inventing novel indicators)
│   ├── 02-trend-momentum-indicators.md (ARTF, MTMC, VNTS)
│   ├── 03-smc-ict-indicators.md        (OBQS, LSI, SCI)
│   ├── 04-volume-orderflow-indicators.md (DDD, VPSC, SMF)
│   ├── 05-funding-oi-indicators.md     (PSI, LCP, CRS)
│   ├── 06-risk-indicators.md           (ARA, CAPS, DRP)
│   ├── 07-ml-math-indicators.md        (RHMM, WTD, ICI)
│   └── 08-strategy-design-patterns.md   (5 complete strategy templates)
├── scripts/
│   ├── generate_pine_template.py
│   ├── strategy_backtester.py
│   ├── indicator_novelty_checker.py
│   ├── indicator_doc_generator.py
│   └── walk_forward_analyzer.py
└── self-eval/
    ├── README.md
    └── golden-set.json                  (10-case dogfooding set)
```

### The 18 Novel Indicators

Each of the 18 novel indicators has a full mathematical derivation, Pine Script v5 implementation, Python implementation, interpretation guide, strategy integration, and known limitations.

**Trend/Momentum (references/02):**
- ARTF — Adaptive Regime Trend Filter (Hurst exponent × EMA crossover)
- MTMC — Multi-Timeframe Momentum Consensus (weighted TF consensus)
- VNTS — Volatility-Normalized Trend Strength (ADX z-scored by vol regime)

**SMC/ICT (references/03):**
- OBQS — Order Block Quality Score (5-factor OB validity scoring)
- LSI — Liquidity Sweep Intensity (sweep penetration + reversal + volume)
- SCI — Structural Confluence Index (multi-factor SMC alignment score)

**Volume/OrderFlow (references/04):**
- DDD — Delta Divergence Detector (automated price-delta divergence with z-scoring)
- VPSC — Volume Profile Shape Classifier (P/b/D/B/thin classification)
- SMF — Smart Money Footprint (volume × close position × bar shape)

**Funding/OI (references/05):**
- PSI — Positioning Stress Index (funding + OI + price-OI divergence composite)
- LCP — Liquidation Cascade Predictor (4-precursor cascade probability)
- CRS — Crowding Reversal Signal (persistent funding + OI trend + momentum decay)

**Risk-based (references/06):**
- ARA — Adaptive Risk Allocator (rolling Kelly × drawdown penalty)
- CAPS — Correlation-Adjusted Position Size (portfolio risk with correlation matrix)
- DRP — Drawdown Recovery Probability (Monte Carlo recovery estimation)

**ML/Math (references/07):**
- RHMM — Regime Hidden Markov Model (3-state probabilistic regime classifier)
- WTD — Wavelet Trend Decomposition (DWT separating trend/cycle/noise)
- ICI — Information Coefficient Indicator (rolling IC with stability and significance)

### Why this skill exists

Most "new" indicators in the public domain are reparameterizations of the same five formulas. Genuine novelty — a new way of looking at price — is rare. This skill systematizes the process of inventing novel indicators by teaching the cross-domain transfer methodology used by Welles Wilder, J.M. Hurst, John Ehlers, and other innovators.

### Compatibility

- Works with GLM-4.5, GLM-4.6, and other models that respect the Skill format.
- Scripts require Python 3.8+ with numpy/pandas (and optionally scipy, hmmlearn, PyWavelets for advanced indicators).
- Pine Script implementations target TradingView's Pine Script v5.

### Known Limitations

- The Pine Script implementations of advanced indicators (RHMM, WTD, ICI) are simplified approximations because Pine lacks native ML/signal processing libraries. Use Python for full implementations.
- The strategy backtester is intentionally minimal — for production backtesting, use vectorbt or backtrader.
- The 18 novel indicators have not been independently validated. Each requires the user's own empirical testing before live trading.

### Future Roadmap (not in this release)

- Description optimization via skill-creator's run_loop.py after user feedback
- Additional indicator families (e.g., sentiment, on-chain whale tracking)
- More complete Pine Script implementations of the ML/math indicators
- Integration with the futures-trading-pro skill for end-to-end trading system design

### Acknowledgments

The structure of this skill was inspired by the `prompt-engineering` and `subagent-skill-creator` skills (v2.0) and the sibling `futures-trading-pro` skill. The innovation framework was influenced by John Ehlers' work on signal processing in trading and the broader quantitative finance literature on factor research.
