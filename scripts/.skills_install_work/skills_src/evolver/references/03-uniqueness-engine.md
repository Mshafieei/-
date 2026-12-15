# 03 — Uniqueness Engine: Novelty Generation, Structure Variation, and Scoring

Stage 3 of the evolver pipeline distinguishes each version from every previous version. Uniqueness is what separates evolver from a linter: a linter makes code correct, but evolver makes code correct **and** different. This reference documents the four mechanisms that produce uniqueness — novel naming, structure variation, concept combinations, and version tracking — and the algorithm that computes the novelty score.

## Table of Contents

1. Why Uniqueness Matters
2. Novel Naming Generation
3. Structure Variation
4. New Concept Combinations
5. Version Tracking
6. Novelty Score Computation
7. Naming Generator Algorithm (Python)
8. Combination Engine (Python)
9. Uniqueness Engine Execution Order

---

## 1. Why Uniqueness Matters

Every previous version of a file is preserved in the evolution log. Without an explicit uniqueness stage, the engine would converge to a single "best" form and stop producing useful evolution. Uniqueness forces divergence: each version must differ from the closest previous version by at least a configurable novelty threshold (default `0.5`).

```
Without uniqueness          With uniqueness
─────────────────────       ──────────────────────
v1.0 → v1.1 → v1.2 → …     v1.0 → v1.1 → v1.2 → …
  ↑      ↑      ↑             ↑      ↑      ↑
  Same   Same   Same          Novel   Novel  Novel
  shape  shape  shape         name   struct combo
```

Uniqueness is not randomization. It is constrained variation: the new version must preserve semantics (still compute the same indicator) while varying surface form (naming, structure, docstring style, parameter ordering).

---

## 2. Novel Naming Generation

### 2.1 Naming vocabulary

The naming generator draws from four vocabularies:

| Vocabulary | Examples | Purpose |
|---|---|---|
| Domain terms | `momentum`, `reversal`, `resonance`, `spectral`, `adaptive`, `stochastic`, `volatility`, `regime`, `drift`, `mean-reverting` | Trading-domain specificity |
| Greek letters | `alpha`, `beta`, `gamma`, `delta`, `sigma`, `theta`, `omega`, `kappa`, `rho` | Quantitative flavor |
| Scientific references | `Fourier`, `Hurst`, `Shannon`, `Wiener`, `Kalman`, `Markov`, `Euler`, `Gauss`, `Black-Scholes` | Cross-domain transfer |
| Action verbs | `adaptive`, `harmonic`, `resonant`, `spectral`, `kinetic`, `dynamical` | Movement and dynamics |

### 2.2 Naming template

```
[Adjective] [Scientific-Reference] [Domain-Term] ([Acronym]) [Indicator/Strategy]
```

Examples produced by this template:

- `Adaptive Fourier Momentum Index (AFMI)`
- `Spectral Hurst Reversal Strategy (SHRS)`
- `Stochastic Wiener Volatility Band (SWVB)`
- `Resonant Shannon Mean-Reversion (RSMR)`

### 2.3 Acronym generation

The acronym is the uppercase first letter of each significant word in the name:

```python
def generate_acronym(name: str) -> str:
    """Generate uppercase acronym from a name string."""
    words = [w for w in name.split() if w[0].isupper() or w[0].isalpha()]
    return "".join(w[0].upper() for w in words)
```

### 2.4 Naming constraints

The generator rejects any name that:

1. Appears in `overused_names` in the evolution log.
2. Has a Levenshtein distance < 3 from any previously used name.
3. Contains a Greek letter already used in the previous version.
4. Produces an acronym already used.

---

## 3. Structure Variation

Beyond renaming, the engine varies the structural form of the code while preserving behavior. Structural variation is what makes the novelty score high even when the underlying math is identical.

### 3.1 Vary function order

```python
# BEFORE
def compute_rsi(close): ...
def compute_macd(close): ...
def generate_signals(close): ...

# AFTER — reorder for readability
def generate_signals(close): ...
def compute_macd(close): ...
def compute_rsi(close): ...
```

### 3.2 Rename functions (keeping semantics)

```python
# BEFORE
def compute_rsi(close, period=14): ...

# AFTER — rename with novel prefix
def compute_spectral_momentum(close: pd.Series, period: int = 14) -> pd.Series:
    """Compute the Spectral Momentum Index (formerly RSI).

    Same formula as Wilder's RSI, renamed for branding consistency
    with the Adaptive Momentum Reversal family.
    """
    ...
```

### 3.3 Change parameter names

```python
# BEFORE
def compute_rsi(close, period=14): ...

# AFTER — domain-specific parameter names
def compute_rsi(price: pd.Series, lookback: int = 14,
                 smoothing: str = "wilder") -> pd.Series:
    ...
```

### 3.4 Vary docstring style

```python
# BEFORE — Google style
def compute_rsi(close):
    """Compute RSI.

    Args:
        close: Close prices.
    Returns:
        RSI series.
    """

# AFTER — NumPy style
def compute_rsi(price):
    """Compute the Relative Strength Index.

    Parameters
    ----------
    price : pd.Series
        Close prices.
    Returns
    -------
    pd.Series
        RSI values in [0, 100].
    """
```

### 3.5 Restructure file layout

```python
# BEFORE — flat module
# strategy.py
import pandas as pd
import numpy as np

def compute_rsi(close): ...
def compute_macd(close): ...
def generate_signals(close): ...

# AFTER — class-based module
# strategy.py
from dataclasses import dataclass
import pandas as pd
import numpy as np

@dataclass
class AdaptiveMomentumStrategy:
    base_period: int = 14

    def compute_momentum(self, close: pd.Series) -> pd.Series: ...
    def compute_signal(self, close: pd.Series) -> pd.Series: ...
    def generate_signals(self, close: pd.Series) -> pd.Series: ...
```

---

## 4. New Concept Combinations

The most powerful uniqueness mechanism is **concept combination**: merge two existing indicators or models into a single hybrid. This produces genuinely novel indicators, not just renamed ones.

### 4.1 RSI + Wavelet decomposition

```python
import pywt

def compute_wavelet_rsi(close: pd.Series, period: int = 14,
                         wavelet: str = "db4", level: int = 3) -> pd.Series:
    """RSI computed on the low-frequency wavelet component of price.

    Wavelet decomposition separates price into trend (low freq) and
    noise (high freq). RSI on the trend component is smoother and
    more stable than RSI on raw price.
    """
    coeffs = pywt.wavedec(close.values, wavelet, level=level)
    # Zero out detail coefficients, keep only approximation
    filtered = [coeffs[0]] + [np.zeros_like(c) for c in coeffs[1:]]
    trend = pywt.waverec(filtered, wavelet)[:len(close)]
    trend_series = pd.Series(trend, index=close.index)
    return compute_rsi(trend_series, period=period)
```

### 4.2 Kelly + HMM (Hidden Markov Model)

```python
from hmmlearn.hmm import GaussianHMM

def compute_kelly_hmm_position(returns: pd.Series, n_states: int = 2) -> pd.Series:
    """Position size = Kelly fraction × probability of bullish regime.

    The HMM classifies each bar into a regime (bull/bear). Within each
    regime, the Kelly fraction is computed from regime-conditional
    returns. The final position is the regime probability times the
    Kelly fraction.
    """
    hmm = GaussianHMM(n_components=n_states, covariance_type="full")
    hmm.fit(returns.values.reshape(-1, 1))
    posteriors = pd.DataFrame(
        hmm.predict_proba(returns.values.reshape(-1, 1)),
        index=returns.index,
    )
    bull_state = posteriors.mean().idxmax()
    bull_prob = posteriors[bull_state]
    bull_returns = returns[bull_prob > 0.5]
    if len(bull_returns) < 10 or bull_returns.var() == 0:
        return pd.Series(0, index=returns.index)
    kelly_fraction = bull_returns.mean() / bull_returns.var()
    return (bull_prob * kelly_fraction).clip(0, 1)
```

### 4.3 MACD + Shannon entropy

```python
def compute_macd_entropy(close: pd.Series, fast: int = 12,
                          slow: int = 26, signal: int = 9,
                          bins: int = 10) -> pd.Series:
    """MACD signal weighted by Shannon entropy of recent returns.

    High entropy (uncertain market) → reduce MACD signal strength.
    Low entropy (trending market) → amplify MACD signal strength.
    """
    macd = compute_macd(close, fast, slow)
    macd_signal = macd.ewm(span=signal).mean()
    macd_hist = macd - macd_signal
    returns = close.pct_change()
    rolling_entropy = returns.rolling(slow).apply(
        lambda x: _shannon_entropy(x, bins), raw=True
    )
    # Normalize entropy to [0, 1], invert so high entropy → low weight
    weight = 1 - (rolling_entropy / np.log(bins))
    return macd_hist * weight
```

### 4.4 Cross-domain transfer

Concepts from other domains imported into trading:

| Source domain | Concept | Trading application |
|---|---|---|
| Signal processing | Fourier transform | Cycle detection in price |
| Information theory | Shannon entropy | Market regime uncertainty |
| Physics | Resonance | Indicator frequency matching |
| Biology | Genetic algorithm | Strategy parameter search |
| Linguistics | N-gram models | Price sequence patterns |
| Thermodynamics | Entropy | Market disorder measurement |

---

## 5. Version Tracking

### 5.1 Semantic versioning

Every evolution produces a new version following semantic versioning:

| Version bump | When | Example |
|---|---|---|
| `MAJOR` (v1.0 → v2.0) | Breaking change to public API | Renamed public function, changed return type |
| `MINOR` (v1.0 → v1.1) | New feature, backward compatible | Added parameter, added function |
| `PATCH` (v1.0.0 → v1.0.1) | Bug fix, no new features | Fixed look-ahead bias |

### 5.2 Version identifiers

In addition to semantic version, each version receives a unique identifier combining the version number and a content hash:

```python
def compute_version_id(version: str, source: str) -> str:
    """Generate version identifier like 'v1.1-a3f2e1'."""
    content_hash = hashlib.sha256(source.encode()).hexdigest()[:6]
    return f"{version}-{content_hash}"
```

### 5.3 Changelog

Every version writes a changelog entry:

```markdown
## [v1.1] - 2024-09-19

### Added
- `compute_adaptive_rsi` function with volatility-scaled period
- `detect_rsi_divergence` for bullish/bearish divergence signals
- `smoothing` parameter to `compute_rsi` (values: "wilder", "sma")

### Changed
- Refactored `compute_macd` to use `ewm` instead of `rolling`
- Vectorized `compute_signals` (125ms → 0.8ms per 1000 bars)

### Fixed
- Look-ahead bias in `generate_signals` (close[0] → close.shift(1))
- Division by zero in `compute_vwap` when volume is zero

### Renamed
- Module renamed: `strategy.py` → `adaptive_momentum_strategy.py`
- Class renamed: `Strategy` → `AdaptiveMomentumStrategy`
```

---

## 6. Novelty Score Computation

The novelty score quantifies how different the new version is from the closest previous version. Two methods are supported: edit distance and embedding-based cosine similarity.

### 6.1 Definition

```
novelty_score = 1 - similarity_to_closest_previous_version

Where similarity ∈ [0, 1]:
  1 = identical to a previous version
  0 = completely different from every previous version
```

Interpretation:

| Score | Meaning | Action |
|---|---|---|
| `> 0.8` | Highly unique | Accept |
| `0.5 - 0.8` | Moderately unique | Accept |
| `0.3 - 0.5` | Low uniqueness | Retry with more variation |
| `< 0.3` | Too similar | Reject, regenerate |

### 6.2 Method 1: Edit distance (Levenshtein)

```python
from Levenshtein import ratio as levenshtein_ratio

def novelty_via_edit_distance(new_source: str, previous_sources: list[str]) -> float:
    """Compute novelty as 1 - max Levenshtein ratio to previous versions."""
    if not previous_sources:
        return 1.0
    max_similarity = max(
        levenshtein_ratio(new_source, prev) for prev in previous_sources
    )
    return 1.0 - max_similarity
```

### 6.3 Method 2: Cosine similarity on code embeddings

```python
from sentence_transformers import SentenceTransformer
import numpy as np

_model = None

def _get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model

def novelty_via_embedding(new_source: str, previous_sources: list[str]) -> float:
    """Compute novelty as 1 - max cosine similarity on embeddings."""
    if not previous_sources:
        return 1.0
    model = _get_model()
    new_emb = model.encode([new_source], normalize_embeddings=True)
    prev_emb = model.encode(previous_sources, normalize_embeddings=True)
    similarities = prev_emb @ new_emb.T  # Cosine because L2-normalized
    return float(1.0 - similarities.max())
```

### 6.4 Method 3: AST-based structural similarity

```python
import ast
from difflib import SequenceMatcher

def novelty_via_ast(new_source: str, previous_sources: list[str]) -> float:
    """Compare AST structure (ignoring identifiers and literals)."""
    def normalize(tree: ast.AST) -> str:
        # Replace all Name nodes with placeholder "X" so similarity is structural
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                node.id = "X"
            elif isinstance(node, ast.Constant):
                node.value = "C"
        return ast.dump(tree)
    try:
        new_tree = normalize(ast.parse(new_source))
    except SyntaxError:
        return 0.0
    max_sim = 0.0
    for prev in previous_sources:
        try:
            prev_tree = normalize(ast.parse(prev))
        except SyntaxError:
            continue
        sim = SequenceMatcher(None, new_tree, prev_tree).ratio()
        max_sim = max(max_sim, sim)
    return 1.0 - max_sim
```

### 6.5 Ensemble novelty

The final novelty score is a weighted combination of all three methods:

```python
def compute_novelty_score(new_source: str, previous_sources: list[str]) -> float:
    """Ensemble novelty score combining edit distance, embedding, and AST."""
    if not previous_sources:
        return 1.0
    edit = novelty_via_edit_distance(new_source, previous_sources)
    embedding = novelty_via_embedding(new_source, previous_sources)
    structural = novelty_via_ast(new_source, previous_sources)
    # Weighted ensemble — embedding is most informative
    return 0.5 * embedding + 0.3 * structural + 0.2 * edit
```

---

## 7. Naming Generator Algorithm (Python)

```python
"""Uniqueness engine: novel naming generator."""
from __future__ import annotations
import itertools
import random
from dataclasses import dataclass, field
from typing import Iterable

DOMAIN_TERMS = [
    "momentum", "reversal", "resonance", "spectral", "adaptive",
    "stochastic", "volatility", "regime", "drift", "mean-reverting",
    "kinetic", "harmonic", "fractal", "cyclical", "waveform",
]
GREEK_LETTERS = [
    "alpha", "beta", "gamma", "delta", "sigma", "theta",
    "omega", "kappa", "rho", "zeta", "lambda", "epsilon",
]
SCIENTIFIC_REFERENCES = [
    "Fourier", "Hurst", "Shannon", "Wiener", "Kalman", "Markov",
    "Euler", "Gauss", "Black-Scholes", "Mandelbrot", "Lorenz",
]
ACTION_ADJECTIVES = [
    "adaptive", "harmonic", "resonant", "spectral", "kinetic",
    "dynamical", "stochastic", "fractal", "emergent", "nonlinear",
]
INDICATOR_SUFFIXES = ["Index", "Oscillator", "Strategy", "Band", "Channel", "Signal"]


@dataclass
class NamingConstraints:
    """Constraints applied to the naming generator."""
    overused_names: set[str] = field(default_factory=set)
    overused_acronyms: set[str] = field(default_factory=set)
    min_levenshtein_distance: int = 3
    max_attempts: int = 200


def _generate_acronym(name: str) -> str:
    """Generate uppercase acronym from significant words."""
    words = [w for w in name.replace("-", " ").replace("(", " ").split()
             if w and w[0].isalpha()]
    return "".join(w[0].upper() for w in words)


def _levenshtein(a: str, b: str) -> int:
    """Compute Levenshtein distance between two strings."""
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            insertions = previous[j] + 1
            deletions = current[j - 1] + 1
            substitutions = previous[j - 1] + (ca != cb)
            current.append(min(insertions, deletions, substitutions))
        previous = current
    return previous[-1]


def _candidate_name(rng: random.Random) -> str:
    """Generate a single candidate name from the vocabularies."""
    adjective = rng.choice(ACTION_ADJECTIVES).capitalize()
    ref = rng.choice(SCIENTIFIC_REFERENCES)
    domain = rng.choice(DOMAIN_TERMS).capitalize()
    suffix = rng.choice(INDICATOR_SUFFIXES)
    name = f"{adjective} {ref} {domain} {suffix}"
    acronym = _generate_acronym(name)
    return f"{name} ({acronym})"


def generate_unique_name(
    constraints: NamingConstraints,
    rng: random.Random | None = None,
) -> str:
    """Generate a unique name that satisfies all constraints.

    Args:
        constraints: Naming constraints from the memory system.
        rng: Optional random source for deterministic tests.

    Returns:
        A unique name string with acronym, e.g.
        ``"Adaptive Fourier Momentum Index (AFMI)"``.

    Raises:
        RuntimeError: If no name satisfying constraints can be found
            within ``max_attempts`` tries.
    """
    rng = rng or random.Random()
    for _ in range(constraints.max_attempts):
        name = _candidate_name(rng)
        acronym = _generate_acronym(name)
        if acronym in constraints.overused_acronyms:
            continue
        if name in constraints.overused_names:
            continue
        too_close = any(
            _levenshtein(name, prev) < constraints.min_levenshtein_distance
            for prev in constraints.overused_names
        )
        if too_close:
            continue
        return name
    raise RuntimeError(
        f"Could not generate unique name after {constraints.max_attempts} attempts. "
        "Consider expanding the vocabulary or relaxing constraints."
    )


def generate_name_family(
    constraints: NamingConstraints,
    count: int = 5,
    rng: random.Random | None = None,
) -> list[str]:
    """Generate a family of mutually-unique names."""
    rng = rng or random.Random()
    names: list[str] = []
    local_constraints = NamingConstraints(
        overused_names=set(constraints.overused_names),
        overused_acronyms=set(constraints.overused_acronyms),
    )
    for _ in range(count):
        name = generate_unique_name(local_constraints, rng)
        names.append(name)
        local_constraints.overused_names.add(name)
        local_constraints.overused_acronyms.add(_generate_acronym(name))
    return names
```

---

## 8. Combination Engine (Python)

```python
"""Uniqueness engine: concept combination engine."""
from __future__ import annotations
import itertools
from dataclasses import dataclass
from typing import Callable, Iterable

INDICATORS: dict[str, Callable] = {
    "rsi": lambda close: _compute_rsi(close),
    "macd": lambda close: _compute_macd(close, 12, 26),
    "bollinger": lambda close: _compute_bollinger(close, 20),
    "atr": lambda high, low, close: _compute_atr(high, low, close),
    "ema": lambda close: close.ewm(span=20).mean(),
    "fft": lambda close: _compute_fft_dominant_freq(close),
    "wavelet": lambda close: _compute_wavelet_trend(close),
    "entropy": lambda close: _compute_shannon_entropy(close.pct_change()),
    "hurst": lambda close: _compute_hurst_exponent(close),
    "kalman": lambda close: _compute_kalman_filter(close),
}
MODELS: dict[str, Callable] = {
    "kelly": lambda ret: _kelly_fraction(ret),
    "hmm": lambda ret: _hmm_regime_probability(ret),
    "garch": lambda ret: _garch_volatility(ret),
    "var": lambda ret: _value_at_risk(ret),
    "sharpe": lambda ret: _rolling_sharpe(ret),
}


@dataclass
class Combination:
    """A concept combination produced by the combination engine."""
    name: str
    indicator_a: str
    indicator_b: str
    merge_strategy: str
    description: str


def _merge_strategies(ind_a: str, ind_b: str) -> Iterable[tuple[str, str]]:
    """Yield (merge_strategy_name, description) pairs for two indicators."""
    yield (
        "product",
        f"Multiply {ind_a} by normalized {ind_b} to gate signal strength",
    )
    yield (
        "weighted_average",
        f"Compute weighted average of {ind_a} and {ind_b}",
    )
    yield (
        "conditional",
        f"Use {ind_b} to filter when {ind_a} is active",
    )
    yield (
        "regime_switch",
        f"Switch between {ind_a} and {ind_b} based on market regime",
    )
    yield (
        "residual",
        f"Compute {ind_a} of residuals after removing {ind_b} trend",
    )


def enumerate_combinations(
    indicators: dict[str, Callable] | None = None,
    models: dict[str, Callable] | None = None,
) -> list[Combination]:
    """Enumerate all valid combinations of indicators and models."""
    indicators = indicators or INDICATORS
    models = models or MODELS
    combos: list[Combination] = []
    for (name_a, _), (name_b, _) in itertools.product(indicators.items(),
                                                       indicators.items()):
        if name_a >= name_b:
            continue  # Avoid duplicates: only a < b
        for strategy, desc in _merge_strategies(name_a, name_b):
            combo_name = f"{name_a}_{strategy}_{name_b}"
            combos.append(Combination(
                name=combo_name,
                indicator_a=name_a,
                indicator_b=name_b,
                merge_strategy=strategy,
                description=desc,
            ))
    for (ind_name, _), (model_name, _) in itertools.product(
            indicators.items(), models.items()):
        for strategy, desc in _merge_strategies(ind_name, model_name):
            combo_name = f"{ind_name}_{strategy}_{model_name}"
            combos.append(Combination(
                name=combo_name,
                indicator_a=ind_name,
                indicator_b=model_name,
                merge_strategy=strategy,
                description=desc,
            ))
    return combos


def score_combination(combo: Combination, novelty_threshold: float = 0.5,
                       used_names: set[str] | None = None) -> float:
    """Score a combination on novelty and feasibility."""
    used_names = used_names or set()
    novelty = 1.0 if combo.name not in used_names else 0.0
    # Penalize common combinations
    if {combo.indicator_a, combo.indicator_b} <= {"rsi", "macd"}:
        novelty -= 0.3
    # Reward cross-domain (indicator + model)
    if (combo.indicator_a in INDICATORS and combo.indicator_b in MODELS):
        novelty += 0.2
    return max(0.0, min(1.0, novelty))


def select_novel_combinations(
    count: int = 3,
    used_names: set[str] | None = None,
) -> list[Combination]:
    """Select the top-N most novel unused combinations."""
    all_combos = enumerate_combinations()
    scored = [(score_combination(c, used_names=used_names), c) for c in all_combos]
    scored.sort(key=lambda x: -x[0])
    return [c for _, c in scored[:count]]
```

---

## 9. Uniqueness Engine Execution Order

```
1. Load previous versions from evolution log
       ↓
2. Compute current source's preliminary novelty
       ↓
3. If novelty < 0.5:
       ↓
   3a. Generate new name via naming generator
       ↓
   3b. Apply structure variation (rename, reorder, restructure)
       ↓
   3c. Optionally apply concept combination
       ↓
   3d. Recompute novelty
       ↓
   3e. If still < 0.5, retry with stronger variation (max 3 attempts)
       ↓
4. Assign version identifier (semantic version + content hash)
       ↓
5. Write changelog entry
       ↓
6. Return evolved source + novelty score + naming
```

### What the uniqueness engine does NOT do

- It does not invent new mathematics. Combinations re-use existing formulas.
- It does not change behavior. Structure variation preserves semantics.
- It does not generate names that violate constraints. The generator retries until a valid name is found.
- It does not lower the novelty threshold to accept a borderline version. The threshold is fixed.

### Integration with the memory system

The uniqueness engine reads `overused_names` and `overused_acronyms` from the evolution log before generating names. After a version is finalized, the new name and acronym are appended to those sets so that future runs never repeat them. See `04-memory-system.md` for the full schema.
