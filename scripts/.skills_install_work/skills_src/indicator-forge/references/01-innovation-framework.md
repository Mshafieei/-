# 01 — The Innovation Framework: How to Invent Novel Indicators

This file is the philosophical core of the skill. It teaches the methodology for inventing genuinely novel indicators — not reparameterizations of existing ones. If you read only one reference file, read this one.

## Table of Contents

1. What Makes an Indicator "Novel"
2. Cross-Domain Transfer — The Primary Source of Innovation
3. Decomposition Patterns — Separating Signal from Noise
4. Composition Operators — Building New from Old
5. The Novelty Test
6. Three Fully Worked Novel Indicator Inventions
7. Common Innovation Pitfalls

---

## 1. What Makes an Indicator "Novel"

Most "new" indicators in the public domain are not new. They are one of three things:

1. **Reparameterization** — Same formula, different default parameters. E.g., "Fast RSI" with period 7 instead of 14. Not novel.
2. **Linear combination** — Weighted sum of existing indicators. E.g., "RSI × 0.4 + MACD × 0.6." Mildly novel but trivial; anyone can combine.
3. **Cosmetic variant** — Same math, different visualization. E.g., RSI plotted as a histogram instead of a line. Not novel.

True novelty requires **structural innovation** — a new mathematical operation on price data, or a new way of decomposing price into components, or a transfer of a mathematical structure from outside finance into price analysis.

### The three sources of true novelty

1. **Cross-domain transfer** — Borrow a mathematical structure from physics, signal processing, information theory, biology, or another discipline that studies time series.
2. **Decomposition** — Separate price into components (trend / cycle / noise) and measure a property of one component that was not previously measured.
3. **Composition operators** — Apply a higher-order operation (convolution, wavelet decomposition, empirical mode decomposition) to existing indicators.

Every novel indicator in this skill comes from one of these three sources. The rest of this file teaches each.

---

## 2. Cross-Domain Transfer — The Primary Source of Innovation

The history of technical analysis is largely a history of cross-domain transfer:

- **Welles Wilder** transferred statistical concepts (averages, ratios) to price → RSI, ATR, ADX
- **J. M. Hurst** transferred engineering concepts (cyclic analysis) → Hurst Cycles
- **John Ehlers** transferred signal processing (digital filters, Hilbert transform) → MESA, RSMAs
- **John Bollinger** transferred statistical process control (standard deviation bands) → Bollinger Bands
- **Marc Chaikin** transferred volume analysis from equity market-making → Chaikin Money Flow

The pattern: someone learns a mathematical structure from outside finance, recognizes an analogy to price data, and applies it. The result is a genuinely new way of seeing the market.

### Domains to borrow from

| Domain | Mathematical structures available | Example application |
|---|---|---|
| **Signal Processing** | Fourier transform, wavelet decomposition, Hilbert transform, Kalman filter, digital filters (FIR, IIR) | Cycle detection, multi-scale trend separation |
| **Information Theory** | Shannon entropy, mutual information, Kullback-Leibler divergence | Measuring predictability, regime detection |
| **Physics** | Hamiltonians, oscillators, resonance, damping | Trend exhaustion, momentum decay |
| **Biology** | Predator-prey dynamics, neural networks, genetic algorithms | Order flow imbalance, adaptive indicators |
| **Statistics** | Bayesian inference, hidden Markov models, Kalman filtering | Probabilistic regime classification |
| **Topology** | Persistent homology, fractal dimension | Pattern recognition, complexity measurement |
| **Number Theory** | Fibonacci, golden ratio, modular arithmetic | Cycle period detection (already overused — be cautious) |

### The transfer process

To invent an indicator via cross-domain transfer:

1. **Identify the market property you want to measure.** Example: "I want to know when a trend is exhausting."
2. **Identify a domain where this property is measured.** Example: exhaustion = deceleration; deceleration is measured in physics as the second derivative of position.
3. **Map the analogy.** Position → price. Time → bar index. Velocity → price change rate. Acceleration → change in price change rate.
4. **Apply the math.** Compute the second derivative of a smoothed price series, normalized for volatility.
5. **Validate empirically.** Does the indicator actually signal exhaustion? Backtest it.
6. **Document the analogy.** The mathematical derivation should make the cross-domain source explicit.

### Worked example: Trend Acceleration Indicator

**Market property to measure:** Trend exhaustion (the trend is still up, but losing steam).

**Domain:** Physics (kinematics).

**Analogy:**
- Position `x(t)` → log price `log(P_t)`
- Velocity `v(t) = dx/dt` → log return `r_t = log(P_t) - log(P_{t-1})`
- Acceleration `a(t) = dv/dt` → change in log return `a_t = r_t - r_{t-1}`

**Math:**
```
Let P_t = close price at bar t
Let r_t = log(P_t) - log(P_{t-1})   # log return
Let v_t = EMA(r_t, n_v)             # smoothed velocity
Let a_t = EMA(v_t - v_{t-1}, n_a)   # smoothed acceleration
Let normalized_a_t = a_t / ATR(n_atr)  # volatility-normalized

Exhaustion signal: v_t > 0 (trend up) AND normalized_a_t < -threshold
```

**Validation:** Backtest whether exiting longs when the exhaustion signal fires improves returns vs. hold-to-stop. If yes, the indicator has predictive value.

**Documentation:** The README explicitly states the cross-domain source (kinematics) and the analogy mapping. This makes the indicator extensible — anyone can see how to modify it (e.g., adding "jerk" — the third derivative — for even earlier exhaustion signals).

---

## 3. Decomposition Patterns — Separating Signal from Noise

Price is a composite signal. It contains:
- **Trend** — the long-term directional component
- **Cycle** — the oscillating component (mean-reverting)
- **Noise** — the random component

Most indicators measure properties of the composite signal. Novel indicators measure properties of *individual components* after decomposition.

### Decomposition methods

#### 3.1. Moving average subtraction

The simplest decomposition:
```
trend_t = SMA(close, 50)
cycle_t = close - trend_t    # the detrended series
noise_t = cycle_t - EMA(cycle_t, 5)  # high-frequency residual
```

Once decomposed, you can measure properties of `cycle_t` (amplitude, period) that are invisible in the raw price. Many "novel" indicators are just statistics computed on the detrended series.

#### 3.2. Empirical Mode Decomposition (EMD)

A more sophisticated decomposition that adapts to the data. EMD iteratively extracts "intrinsic mode functions" (IMFs) — components that are locally oscillating. The math is complex (see references/07-ml-math-indicators.md for implementation), but the result is a multi-scale decomposition that captures trends at multiple timescales simultaneously.

#### 3.3. Wavelet decomposition

A wavelet transform decomposes a signal into components at different frequency bands with localization in time. Unlike Fourier (which is global), wavelets are local — they reveal when each frequency component is active. The result: you can see "the 32-bar cycle is strong right now" and "the 4-bar cycle is weak right now" simultaneously.

#### 3.4. Hodrick-Prescott filter

Borrowed from macroeconomics. Separates a time series into trend and cyclical components with a smoothness penalty. The parameter λ controls the trade-off: high λ = smoother trend, lower λ = more responsive trend.

```
minimize sum((y_t - τ_t)^2) + λ * sum((τ_{t+1} - τ_t) - (τ_t - τ_{t-1}))^2

Where y_t = original series, τ_t = trend component
```

The HP filter produces a trend component that is smoother than an SMA and a cycle component that is mean-reverting. Indicators built on the HP cycle (e.g., z-score of the cycle) measure how "stretched" price is from its trend.

### Measuring decomposed components

Once you have decomposed price into trend + cycle + noise, you can measure:

- **Cycle amplitude** — How far is price from its trend? (Mean reversion signal)
- **Cycle period** — How long is the current oscillation? (Position sizing — longer cycles = wider stops)
- **Trend slope** — How fast is the trend component growing? (Momentum signal)
- **Noise ratio** — What fraction of total variance is noise? (Regime classification — high noise = range-bound)

Each of these is a candidate novel indicator. The decomposition itself is not novel (it is standard signal processing), but the *measurement* applied to the components often is.

---

## 4. Composition Operators — Building New from Old

Composition operators take existing indicators as inputs and produce new indicators as outputs. They are higher-order functions: `operator(indicator_1, indicator_2, ...) → new_indicator`.

### 4.1. Convolution

Convolution combines two functions to produce a third. In indicator design, convolution with a kernel function can smooth, sharpen, or filter an existing indicator:

```
smoothed_indicator_t = sum(kernel[i] * indicator[t-i] for i in range(kernel_length))

Example: Gaussian kernel smooths RSI without lag
         Derivative kernel sharpens RSI turning points
```

### 4.2. Conditional gating

Apply one indicator only when another indicator is in a specific state:

```
gated_indicator_t = indicator_A_t if indicator_B_t > threshold else NaN

Example: RSI computed only when ADX > 20 (only in trending markets)
         Volume delta computed only when price is at key level
```

This produces an indicator that is context-aware — it measures something only when the context is appropriate.

### 4.3. Ratio and difference

Compute the ratio or difference between two related indicators:

```
ratio_indicator_t = indicator_A_t / indicator_B_t
diff_indicator_t = indicator_A_t - indicator_B_t

Example: Fast EMA / Slow EMA (more sensitive than MACD)
         Volume on up bars / Volume on down bars (VR ratio)
```

### 4.4. Statistical aggregation

Compute a statistic (mean, median, standard deviation, percentile) of an indicator over a rolling window:

```
aggregated_indicator_t = percentile(indicator, window, 90)

Example: 90th percentile of RSI over 100 bars = adaptive overbought level
         Standard deviation of delta = volatility of order flow
```

### 4.5. Cross-indicator information

Measure the relationship between two indicators (correlation, mutual information, cointegration):

```
info_indicator_t = correlation(indicator_A, indicator_B, window)

Example: Correlation between funding rate and price momentum
         Mutual information between volume delta and next-bar return
```

This produces indicators that measure *relationships* — a richer signal than any single indicator in isolation.

---

## 5. The Novelty Test

When you have invented a candidate indicator, apply this test to determine if it is truly novel:

### Question 1: Is the indicator a reparameterization?

**Test:** Can you produce the same output by changing parameters of an existing indicator?

- If yes → Not novel. Stop.
- If no → Continue.

**Example:** "RSI with period 7" is a reparameterization. "RSI computed on detrended price" is not.

### Question 2: Is the indicator a linear combination?

**Test:** Can you write the indicator as `a * X + b * Y + c * Z` where X, Y, Z are existing indicators?

- If yes → Mildly novel (the combination might be new), but the math is trivial. Document as a "composite" not a "novel" indicator.
- If no → Continue.

**Example:** "0.5 * RSI + 0.5 * StochRSI" is a linear combination. "RSI of (price - VWAP)" is not — it applies RSI to a transformed input, which is a non-linear operation.

### Question 3: Does the indicator use a mathematical structure new to finance?

**Test:** Does the indicator use a formula, transform, or operation that is not commonly applied to price data?

- If yes → Novel. Document the source domain.
- If no → Continue.

**Example:** "Fourier transform of detrended price to extract dominant cycle" uses a structure new to most traders. "EMA of close" does not.

### Question 4: Does the indicator measure a property that no existing indicator measures?

**Test:** What market property does the indicator capture? Is there an existing indicator that captures the same property?

- If no existing indicator captures the same property → Novel.
- If yes → Not novel (or only mildly novel if your approach is structurally different).

**Example:** "Trend acceleration" measures the second derivative of price. No standard indicator measures this directly. "RSI" measures the ratio of up-closes to down-closes — many indicators measure variations of this.

### Question 5: Does the indicator survive empirical validation?

**Test:** Does the indicator have predictive value for future returns, in a backtest with proper fee/slippage modeling and walk-forward analysis?

- If yes → Novel AND useful.
- If no → Novel but useless. Document as an "experimental" indicator.

An indicator can be mathematically novel but practically useless. The novelty test is necessary but not sufficient — the empirical test is the final arbiter.

---

## 6. Three Fully Worked Novel Indicator Inventions

To demonstrate the framework, here are three complete novel indicator inventions with full mathematical derivation. These are the flagship indicators of this skill — they appear in the family reference files with full code, but their *derivation* is here.

### 6.1. Adaptive Regime Trend Filter (ARTF)

**Family:** Trend/Momentum (references/02).

**Market property to measure:** Trend direction with regime awareness — strong trend in trending markets, no signal in range-bound markets.

**Domain borrowed from:** Information theory (Hurst exponent) + signal processing (adaptive filters).

**Math:**
```
Let P_t = close price at bar t
Let EMA_fast_t = EMA(P_t, n_fast)   # n_fast default 20
Let EMA_slow_t = EMA(P_t, n_slow)   # n_slow default 50

# Compute Hurst exponent over rolling window (default 100 bars)
# Hurst measures long-term memory: H > 0.5 = trending, H < 0.5 = mean-reverting
Let H_t = Hurst(P_{t-W+1:t}, W)   # W default 100

# Regime weight: trending when H > 0.5, mean-reverting when H < 0.5
Let regime_weight_t = max(0, (H_t - 0.5) * 2)   # 0 to 1

# ARTF signal: EMA crossover weighted by regime
Let raw_signal_t = sign(EMA_fast_t - EMA_slow_t)
Let ARTF_t = raw_signal_t * regime_weight_t

# Interpretation:
#   ARTF > 0.5  → strong uptrend, trend-following longs valid
#   ARTF in [-0.5, 0.5] → range-bound, stand aside or mean-revert
#   ARTF < -0.5 → strong downtrend, trend-following shorts valid
```

**Novelty justification:** Standard trend filters (EMA crossover, MACD) do not account for regime. They produce signals in range-bound markets that fail. ARTF explicitly gates trend signals by a regime measurement (Hurst exponent). This is structural innovation, not reparameterization.

**Cross-domain source:** Hurst exponent comes from hydrology (Harold Hurst, 1951, studying Nile river levels). It measures long-term memory in time series. The transfer: river flow → price flow.

### 6.2. Order Block Quality Score (OBQS)

**Family:** SMC/ICT (references/03).

**Market property to measure:** The quality (likelihood of holding) of an order block, beyond simple detection.

**Domain borrowed from:** Multi-criteria decision analysis (weighted scoring models).

**Math:**
```
Let OB = detected order block (per the standard OB detection algorithm)
Let OB_high = top of OB, OB_low = bottom of OB

# Factor 1: Displacement strength (how strong was the move that created the OB?)
Let displacement = |close_after_OB - close_at_OB| / ATR(atr_period)
Let f1 = min(displacement / 3.0, 1.0)   # normalize to 0-1, cap at 3 ATR

# Factor 2: Volume confirmation (was there unusual volume at the OB?)
Let vol_at_OB = volume[OB_index]
Let avg_vol = SMA(volume, 20)[OB_index]
Let f2 = min(vol_at_OB / (2 * avg_vol), 1.0)   # normalize, cap at 2x average

# Factor 3: HTF alignment (is the OB aligned with the higher timeframe trend?)
Let htf_trend = sign(EMA_close_4H - EMA_close_4H[10])  # 4H trend direction
Let ob_direction = sign(close_after_OB - close_at_OB)  # OB direction (bullish/bearish)
Let f3 = 1.0 if htf_trend == ob_direction else 0.0

# Factor 4: Recency (older OBs are less reliable)
Let bars_since_OB = current_bar - OB_index
Let f4 = max(0, 1 - bars_since_OB / 50)   # decays to 0 over 50 bars

# Factor 5: Confluence (is the OB at a key level?)
Let key_level_distance = min(|OB_high - nearest_key_level|, |OB_low - nearest_key_level|) / ATR
Let f5 = max(0, 1 - key_level_distance)   # 1 if at key level, 0 if far

# Weighted sum (weights can be tuned; these are defaults)
Let OBQS = 0.25 * f1 + 0.20 * f2 + 0.30 * f3 + 0.10 * f4 + 0.15 * f5

# Interpretation:
#   OBQS > 0.7  → high-quality OB, valid for entries
#   OBQS 0.4-0.7 → moderate quality, use with caution
#   OBQS < 0.4  → low quality, ignore
```

**Novelty justification:** Standard OB detection produces a binary signal (OB present or not). OBQS produces a continuous quality score. This allows traders to filter OBs by quality, dramatically improving entry selection. The multi-factor scoring is borrowed from decision analysis — common in operations research, rare in technical analysis.

### 6.3. Positioning Stress Index (PSI)

**Family:** Funding/OI (references/05).

**Market property to measure:** The stress level of market positioning — how close is the market to a positioning-driven reversal?

**Domain borrowed from:** Thermodynamics (pressure-volume-temperature relationships) + signal processing (z-scoring).

**Math:**
```
Let f_t = funding rate at bar t (annualized %)
Let OI_t = open interest at bar t
Let r_t = price return at bar t
Let ATR_t = ATR(14) at bar t

# Component 1: Funding stress (how extreme is funding vs. its recent history?)
Let f_mean = SMA(f, 30)
Let f_std = stdev(f, 30)
Let funding_stress_t = (f_t - f_mean) / max(f_std, 0.001)   # z-score

# Component 2: OI stress (how fast is OI changing?)
Let OI_change_t = (OI_t - OI_{t-5}) / OI_{t-5}   # 5-bar % change
Let oi_mean = SMA(OI_change, 30)
Let oi_std = stdev(OI_change, 30)
Let oi_stress_t = (OI_change_t - oi_mean) / max(oi_std, 0.001)

# Component 3: Price-Positioning divergence
# When price is up but OI is down (or vice versa), positioning is diverging from price
Let price_oi_divergence_t = sign(r_t) * (-sign(OI_change_t))   # +1 if diverging, -1 if confirming
# Smooth it
Let divergence_signal_t = EMA(price_oi_divergence_t, 5)

# Composite PSI (each component is z-scored, then summed)
Let PSI_t = 0.4 * funding_stress_t + 0.3 * oi_stress_t + 0.3 * divergence_signal_t * 2

# Interpretation:
#   PSI > 2.0  → extreme long positioning stress, reversal risk high
#   PSI < -2.0 → extreme short positioning stress, reversal risk high
#   |PSI| < 1.0 → balanced, no positioning-driven signal
```

**Novelty justification:** Standard funding indicators measure funding in isolation. Standard OI indicators measure OI in isolation. PSI combines three positioning signals (funding, OI dynamics, price-OI divergence) into a single composite stress measure. The composition is novel — no standard indicator does this combination.

**Cross-domain source:** Thermodynamics — the composite of pressure (funding), volume (OI), and temperature (price) into a single "state" measurement. The analogy is loose but the math is rigorous.

---

## 7. Common Innovation Pitfalls

### Pitfall 1: Inventing without validating

The most common pitfall: inventing a mathematically beautiful indicator that has no predictive value. Always backtest. If the indicator does not predict future returns (or improve risk-adjusted returns when used in a strategy), it is a curiosity, not a tool.

### Pitfall 2: Over-engineering

Adding complexity for complexity's sake. An indicator with 10 parameters and 5 nested calculations is almost certainly overfit. Simple math with clear rationale beats complex math with murky rationale. The Innovation Framework values *structural* novelty, not mathematical density.

### Pitfall 3: Confusing novelty with utility

A novel indicator that does not predict anything is useless. The novelty test (§5) is necessary but not sufficient. The empirical test (backtest) is the final arbiter. Be willing to abandon a novel indicator if it does not work empirically.

### Pitfall 4: Ignoring regime dependency

Most indicators work in some regimes and fail in others. A novel indicator that works only in trending markets is not wrong — it is regime-specific. Document the regime dependency. Use regime filters (see `references/07-ml-math-indicators.md` RHMM) to gate the indicator's signals.

### Pitfall 5: Reinventing existing work

Before claiming novelty, search the literature. Run `scripts/indicator_novelty_checker.py`. Many "novel" indicators are rediscoveries of work done in the 1970s-1990s. This is not a failure — rediscovery is part of the process — but be honest about it. "I independently derived an indicator similar to Ehlers' MESA" is honest. "I invented a completely new cycle indicator" when you didn't is not.

### Pitfall 6: Mathematical errors

Indicators with bugs in their math produce nonsense signals. Always:
1. Write the math explicitly before coding
2. Test the Python implementation on synthetic data with known properties
3. Verify the Pine Script produces the same output as Python
4. Backtest on data where the expected signal is known (e.g., a clearly trending market should produce trend signals)

Mathematical correctness is non-negotiable. A bug-ridden novel indicator is worse than no indicator.

---

## Final notes

The Innovation Framework is the soul of this skill. Without it, the skill is just a collection of Pine Script snippets — useful but not transformative. With it, the skill becomes a workshop for genuine mathematical invention.

The traders who produced the indicators we still use today (Wilder, Hurst, Ehlers, Bollinger) were not geniuses born with special insight. They were practitioners who learned math from outside finance and applied it to price. This skill systematizes that process. Anyone willing to do the math can invent novel indicators.

The next file (`references/02-trend-momentum-indicators.md`) applies this framework to the trend/momentum family, producing three novel indicators (ARTF, MTMC, VNTS) with full mathematical derivation, Pine Script v5 code, and Python implementations.
