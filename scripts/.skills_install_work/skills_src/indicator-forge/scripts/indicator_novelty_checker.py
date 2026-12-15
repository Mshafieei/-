#!/usr/bin/env python3
"""
indicator_novelty_checker.py — Novelty Assessment for Proposed Indicators

Assesses whether a proposed indicator is truly novel. Computes:
  - Novelty assessment (new combination? new formula? new application domain?)
  - Similarity to known indicators
  - Suggested name
  - Suggested use cases
  - Honest feedback on whether the indicator adds value

Usage:
  python indicator_novelty_checker.py --description "RSI computed on detrended price"
  python indicator_novelty_checker.py --spec spec.json
  python indicator_novelty_checker.py --formula "EMA(close - SMA(close, 50), 14)"
"""
import argparse
import json
import sys
import re
from typing import Dict, List, Tuple


# Database of known indicators with their key mathematical signatures
KNOWN_INDICATORS = {
    'sma': {
        'name': 'Simple Moving Average',
        'formula': 'SMA(P, n) = (1/n) * sum(P[i] for i in 0..n-1)',
        'key_features': ['mean', 'rolling', 'equal weight'],
        'parameters': ['period'],
    },
    'ema': {
        'name': 'Exponential Moving Average',
        'formula': 'EMA(P, n) = α * P + (1-α) * EMA_prev, α = 2/(n+1)',
        'key_features': ['mean', 'rolling', 'exponential weighting'],
        'parameters': ['period'],
    },
    'rsi': {
        'name': 'Relative Strength Index',
        'formula': 'RSI = 100 - 100/(1+RS), RS = avg_gain/avg_loss',
        'key_features': ['momentum', 'oscillator', 'ratio', 'bounded 0-100'],
        'parameters': ['period'],
    },
    'macd': {
        'name': 'Moving Average Convergence Divergence',
        'formula': 'MACD = EMA(12) - EMA(26), Signal = EMA(MACD, 9)',
        'key_features': ['momentum', 'difference', 'signal line'],
        'parameters': ['fast', 'slow', 'signal'],
    },
    'bollinger_bands': {
        'name': 'Bollinger Bands',
        'formula': 'Upper = SMA + 2*std, Lower = SMA - 2*std',
        'key_features': ['volatility', 'bands', 'standard deviation'],
        'parameters': ['period', 'std_dev'],
    },
    'atr': {
        'name': 'Average True Range',
        'formula': 'ATR = EMA(TR, n), TR = max(H-L, |H-C_prev|, |L-C_prev|)',
        'key_features': ['volatility', 'range', 'true range'],
        'parameters': ['period'],
    },
    'adx': {
        'name': 'Average Directional Index',
        'formula': 'ADX = EMA(DX, n), DX = 100*|+DI - -DI|/(+DI + -DI)',
        'key_features': ['trend strength', 'directional movement', 'oscillator'],
        'parameters': ['period'],
    },
    'stochastic': {
        'name': 'Stochastic Oscillator',
        'formula': '%K = 100 * (C - L_n) / (H_n - L_n)',
        'key_features': ['oscillator', 'range position', 'bounded 0-100'],
        'parameters': ['period', 'smoothing'],
    },
    'vwap': {
        'name': 'Volume Weighted Average Price',
        'formula': 'VWAP = cumsum(P*V) / cumsum(V)',
        'key_features': ['volume weighted', 'cumulative', 'intraday'],
        'parameters': [],
    },
    'supertrend': {
        'name': 'Supertrend',
        'formula': 'ATR-based bands with carry-forward logic',
        'key_features': ['volatility', 'bands', 'trend direction', 'ATR'],
        'parameters': ['atr_period', 'multiplier'],
    },
    'ichimoku': {
        'name': 'Ichimoku Cloud',
        'formula': 'Multiple SMAs at different periods forming cloud',
        'key_features': ['trend', 'support/resistance', 'cloud', 'multi-period'],
        'parameters': ['conversion', 'base', 'span'],
    },
    'volume_profile': {
        'name': 'Volume Profile',
        'formula': 'Histogram of volume at each price level',
        'key_features': ['volume', 'price-organized', 'POC', 'value area'],
        'parameters': ['period', 'value_area_pct'],
    },
    'obv': {
        'name': 'On Balance Volume',
        'formula': 'OBV += V if close > close_prev else OBV -= V',
        'key_features': ['cumulative volume', 'directional volume'],
        'parameters': [],
    },
    'mfi': {
        'name': 'Money Flow Index',
        'formula': 'MFI = 100 - 100/(1+money_flow_ratio)',
        'key_features': ['volume-weighted RSI', 'oscillator'],
        'parameters': ['period'],
    },
    'cci': {
        'name': 'Commodity Channel Index',
        'formula': 'CCI = (typical_price - SMA) / (0.015 * mean_deviation)',
        'key_features': ['oscillator', 'mean deviation'],
        'parameters': ['period'],
    },
    'williams_r': {
        'name': 'Williams %R',
        'formula': '%R = -100 * (H_n - C) / (H_n - L_n)',
        'key_features': ['oscillator', 'range position', 'bounded'],
        'parameters': ['period'],
    },
}


def tokenize_description(desc: str) -> List[str]:
    """Extract key terms from a description."""
    desc_lower = desc.lower()
    tokens = []
    
    # Mathematical operations
    operations = {
        'ema': ['ema', 'exponential moving average'],
        'sma': ['sma', 'simple moving average', 'moving average'],
        'rsi': ['rsi', 'relative strength'],
        'macd': ['macd'],
        'difference': ['difference', 'subtract', '-'],
        'ratio': ['ratio', 'divide', '/'],
        'product': ['product', 'multiply', '*'],
        'sum': ['sum', 'cumulative'],
        'max': ['max', 'highest', 'maximum'],
        'min': ['min', 'lowest', 'minimum'],
        'std': ['std', 'stdev', 'standard deviation'],
        'correlation': ['correlation', 'corr'],
        'regression': ['regression'],
        'fourier': ['fourier', 'fft', 'spectral'],
        'wavelet': ['wavelet'],
        'hmm': ['hmm', 'hidden markov'],
        'hurst': ['hurst'],
        'entropy': ['entropy'],
        'z-score': ['z-score', 'zscore', 'z score', 'normalized'],
        'percentile': ['percentile', 'rank'],
        'cumulative': ['cumulative', 'cumsum'],
        'rolling': ['rolling', 'window'],
        'detrend': ['detrend', 'detrended'],
        'volatility': ['volatility', 'atr'],
        'volume': ['volume', 'vol'],
        'momentum': ['momentum'],
        'trend': ['trend'],
        'mean_reversion': ['mean reversion', 'reversion'],
        'cycle': ['cycle', 'cyclic'],
        'regime': ['regime'],
    }
    
    for token, patterns in operations.items():
        for pattern in patterns:
            if pattern in desc_lower:
                tokens.append(token)
                break
    
    # Inputs (price components)
    if any(w in desc_lower for w in ['close', 'price']):
        tokens.append('price_input')
    if 'volume' in desc_lower:
        tokens.append('volume_input')
    if 'high' in desc_lower or 'low' in desc_lower:
        tokens.append('hl_input')
    if 'funding' in desc_lower:
        tokens.append('funding_input')
    if 'open interest' in desc_lower or 'oi' in desc_lower:
        tokens.append('oi_input')
    
    return list(set(tokens))


def compute_similarity(tokens: List[str], known_indicator: Dict) -> float:
    """Compute similarity between proposed indicator tokens and a known indicator."""
    known_features = known_indicator.get('key_features', [])
    known_lower = [f.lower() for f in known_features]
    
    matches = 0
    for token in tokens:
        for feature in known_lower:
            if token in feature or feature in token:
                matches += 1
                break
    
    # Normalize by total possible matches
    max_matches = max(len(tokens), len(known_features))
    return matches / max_matches if max_matches > 0 else 0


def assess_novelty(description: str, formula: str = None) -> Dict:
    """Assess the novelty of a proposed indicator."""
    desc = description + (' ' + formula if formula else '')
    tokens = tokenize_description(desc)
    
    if not tokens:
        return {
            'novelty_score': 0.0,
            'assessment': 'insufficient_info',
            'message': 'Could not extract meaningful tokens from the description. Please provide more detail.',
        }
    
    # Compute similarity to each known indicator
    similarities = []
    for key, ind in KNOWN_INDICATORS.items():
        sim = compute_similarity(tokens, ind)
        similarities.append((key, ind['name'], sim))
    
    similarities.sort(key=lambda x: x[2], reverse=True)
    max_sim = similarities[0][2] if similarities else 0
    
    # Novelty score
    novelty_score = 1.0 - max_sim
    
    # Assessment
    if max_sim > 0.7:
        assessment = 'reparameterization'
        message = (f"This indicator is likely a reparameterization of {similarities[0][1]}. "
                  f"Similarity: {max_sim*100:.0f}%. "
                  f"Not novel — same math, different parameters.")
        suggested_name = None
    elif max_sim > 0.4:
        assessment = 'composite_variant'
        message = (f"This indicator is similar to {similarities[0][1]} but with modifications. "
                  f"Similarity: {max_sim*100:.0f}%. "
                  f"Mildly novel — depends on whether the modifications are structural.")
        suggested_name = generate_name(tokens, prefix="Modified")
    elif max_sim > 0.2:
        assessment = 'novel_combination'
        message = (f"This indicator combines elements in a way not seen in standard indicators. "
                  f"Closest match: {similarities[0][1]} (similarity: {max_sim*100:.0f}%). "
                  f"Likely novel — verify empirically.")
        suggested_name = generate_name(tokens, prefix="Custom")
    else:
        assessment = 'truly_novel'
        message = (f"This indicator appears genuinely novel. No close match in the standard indicator database. "
                  f"Closest match: {similarities[0][1] if similarities else 'none'} "
                  f"(similarity: {max_sim*100:.0f}%). "
                  f"Apply the Innovation Framework (references/01) to validate the structural novelty.")
        suggested_name = generate_name(tokens, prefix="Novel")
    
    # Suggested use cases
    use_cases = suggest_use_cases(tokens)
    
    return {
        'novelty_score': novelty_score,
        'max_similarity': max_sim,
        'assessment': assessment,
        'message': message,
        'closest_matches': [
            {'name': name, 'similarity': sim}
            for _, name, sim in similarities[:5]
        ],
        'tokens_detected': tokens,
        'suggested_name': suggested_name,
        'suggested_use_cases': use_cases,
    }


def generate_name(tokens: List[str], prefix: str = "Custom") -> str:
    """Generate a suggested name from tokens."""
    # Build name from key tokens
    name_parts = []
    for t in tokens:
        if t in ['ema', 'sma']:
            name_parts.append(t.upper())
        elif t == 'rsi':
            name_parts.append('RSI')
        elif t == 'macd':
            name_parts.append('MACD')
        elif t == 'volatility':
            name_parts.append('Vol')
        elif t == 'momentum':
            name_parts.append('Mom')
        elif t == 'volume':
            name_parts.append('Vol')
        elif t == 'trend':
            name_parts.append('Trend')
        elif t == 'cycle':
            name_parts.append('Cyclic')
        elif t == 'regime':
            name_parts.append('Regime')
        elif t == 'fourier':
            name_parts.append('Fourier')
        elif t == 'wavelet':
            name_parts.append('Wavelet')
        elif t == 'hmm':
            name_parts.append('HMM')
        elif t == 'hurst':
            name_parts.append('Hurst')
        elif t == 'entropy':
            name_parts.append('Entropy')
    
    if not name_parts:
        return f"{prefix} Indicator"
    
    return f"{prefix} " + "-".join(name_parts[:3])


def suggest_use_cases(tokens: List[str]) -> List[str]:
    """Suggest use cases based on tokens."""
    use_cases = []
    
    if 'momentum' in tokens or 'trend' in tokens:
        use_cases.append("Trend identification and momentum confirmation")
    if 'volatility' in tokens:
        use_cases.append("Volatility regime detection / position sizing adjustment")
    if 'volume' in tokens:
        use_cases.append("Confirmation of price moves with volume analysis")
    if 'mean_reversion' in tokens or 'cycle' in tokens:
        use_cases.append("Mean reversion entry timing")
    if 'regime' in tokens or 'hmm' in tokens:
        use_cases.append("Regime classification for strategy switching")
    if 'hurst' in tokens:
        use_cases.append("Long-memory / trending-vs-mean-reverting regime detection")
    if 'fourier' in tokens or 'wavelet' in tokens:
        use_cases.append("Cycle period detection and decomposition")
    if 'correlation' in tokens:
        use_cases.append("Cross-asset correlation analysis for portfolio diversification")
    if 'z-score' in tokens:
        use_cases.append("Statistical extreme detection for contrarian entries")
    if 'funding' in tokens or 'oi' in tokens:
        use_cases.append("Positioning analysis for crypto futures")
    
    if not use_cases:
        use_cases.append("General price analysis")
    
    return use_cases


def main():
    parser = argparse.ArgumentParser(
        description="Assess the novelty of a proposed trading indicator."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--description', type=str,
                       help='Natural language description of the indicator')
    group.add_argument('--spec', type=str,
                       help='Path to JSON specification file')
    parser.add_argument('--formula', type=str, default=None,
                        help='Mathematical formula (optional, combined with description)')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    args = parser.parse_args()
    
    if args.spec:
        try:
            with open(args.spec, 'r') as f:
                spec = json.load(f)
            description = spec.get('description', '') + ' ' + spec.get('formula', '')
            formula = spec.get('formula')
        except (IOError, json.JSONDecodeError) as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        description = args.description
        formula = args.formula
    
    result = assess_novelty(description, formula)
    
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("\n=== INDICATOR NOVELTY ASSESSMENT ===\n")
        print(f"Novelty Score: {result['novelty_score']*100:.0f}%")
        print(f"Assessment: {result['assessment']}")
        print(f"\n{result['message']}")
        print(f"\nSuggested Name: {result.get('suggested_name', 'N/A')}")
        print(f"\nSuggested Use Cases:")
        for uc in result.get('suggested_use_cases', []):
            print(f"  - {uc}")
        print(f"\nClosest matches in known indicators:")
        for match in result.get('closest_matches', []):
            print(f"  - {match['name']}: {match['similarity']*100:.0f}% similarity")
        print(f"\nTokens detected: {result.get('tokens_detected', [])}")


if __name__ == '__main__':
    main()
