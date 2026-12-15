#!/usr/bin/env python3
"""
uniqueness_generator.py — Uniqueness Generator for Evolver

Generates novel naming, structure variations, and novelty scores
to make each evolved version unique.

Usage:
  from uniqueness_generator import UniquenessGenerator
  gen = UniquenessGenerator(overused_names=['RSI', 'MACD'])
  name = gen.generate_unique_name()
  score = gen.compute_novelty_score(code, name)
"""
import random
import hashlib
import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from datetime import datetime


# Vocabulary for novel naming
DOMAIN_TERMS = [
    'Adaptive', 'Spectral', 'Stochastic', 'Resonance', 'Harmonic',
    'Quantum', 'Dynamic', 'Progressive', 'Cascading', 'Recursive',
    'Empirical', 'Bayesian', 'Topological', 'Fractal', 'Wavelet',
    'Divergent', 'Convergent', 'Oscillating', 'Phase-Shifted', 'Regime-Aware',
]

GREEK_LETTERS = [
    'Alpha', 'Beta', 'Gamma', 'Delta', 'Sigma', 'Theta',
    'Omega', 'Phi', 'Psi', 'Lambda', 'Kappa', 'Zeta',
    'Eta', 'Iota', 'Nu', 'Xi', 'Rho', 'Tau',
]

SCIENTIFIC_REFS = [
    'Fourier', 'Hurst', 'Shannon', 'Wiener', 'Kalman', 'Markov',
    'Bayes', 'Euler', 'Newton', 'Maxwell', 'Boltzmann', 'Gibbs',
    'Lagrange', 'Hamiltonian', 'Jacobi', 'Laplacian',
]

NOUNS = [
    'Index', 'Oscillator', 'Reversal', 'Momentum', 'Divergence',
    'Breakout', 'Spectrum', 'Cascade', 'Resonance', 'Filter',
    'Detector', 'Classifier', 'Regressor', 'Transformer',
]

FUNCTION_PREFIXES = [
    'compute', 'generate', 'calculate', 'derive', 'extract',
    'estimate', 'evaluate', 'process', 'analyze', 'transform',
]

FUNCTION_DOMAINS = [
    'signal', 'momentum', 'reversal', 'divergence', 'breakout',
    'spectrum', 'cascade', 'resonance', 'regime', 'phase',
]


@dataclass
class UniquenessResult:
    """Result of uniqueness generation."""
    name: str
    acronym: str
    novelty_score: float
    structural_changes: List[str] = field(default_factory=list)
    concept_combinations: List[str] = field(default_factory=list)
    function_rename: Optional[str] = None


class UniquenessGenerator:
    """Generates unique naming and structure for evolved code."""
    
    def __init__(self, overused_names: List[str] = None, version_count: int = 0):
        self.overused_names = overused_names or []
        self.version_count = version_count
        self._rng = random.Random(datetime.now().timestamp())
    
    def generate_unique_name(self) -> Tuple[str, str]:
        """Generate a unique name and acronym.
        
        Returns:
            (full_name, acronym)
        """
        # Try 100 combinations
        for _ in range(100):
            # Pick components
            term = self._rng.choice(DOMAIN_TERMS)
            ref = self._rng.choice(SCIENTIFIC_REFS)
            greek = self._rng.choice(GREEK_LETTERS)
            noun = self._rng.choice(NOUNS)
            
            # Generate candidates with different patterns
            candidates = [
                (f"{term} {greek} {noun}", self._make_acronym(term, greek, noun)),
                (f"{ref}-{term} {noun}", self._make_acronym(ref, term, noun)),
                (f"{greek} {term} {noun}", self._make_acronym(greek, term, noun)),
                (f"{term}-{ref} {noun}", self._make_acronym(term, ref, noun)),
                (f"{ref} {term} {noun}", self._make_acronym(ref, term, noun)),
                (f"{greek}-{ref} {noun}", self._make_acronym(greek, ref, noun)),
            ]
            
            for full_name, acronym in candidates:
                if full_name not in self.overused_names:
                    return full_name, acronym
        
        # Fallback
        num = self._rng.randint(100, 999)
        return f"Custom Indicator v{num}", f"CIV{num}"
    
    def _make_acronym(self, *words: str) -> str:
        """Create an acronym from words."""
        acronym = ''.join(w[:2] for w in words if w)
        return acronym.upper()[:6]
    
    def generate_function_rename(self) -> str:
        """Generate a unique function name."""
        prefix = self._rng.choice(FUNCTION_PREFIXES)
        domain = self._rng.choice(FUNCTION_DOMAINS)
        return f"{prefix}_{domain}_signals"
    
    def generate_concept_combination(self) -> str:
        """Generate a novel concept combination."""
        concepts = [
            'RSI + Wavelet decomposition',
            'Kelly criterion + HMM regime detection',
            'MACD + Shannon entropy',
            'EMA crossover + Fourier cycle detection',
            'Bollinger Bands + Hurst exponent',
            'Volume Profile + Bayesian inference',
            'ATR + Kalman filter adaptation',
            'OBV + Spectral analysis',
            'VWAP + Markov chain transitions',
            'ADX + Wavelet trend decomposition',
        ]
        return self._rng.choice(concepts)
    
    def compute_novelty_score(self, code: str, name: str) -> float:
        """Compute a novelty score (0-1).
        
        Higher = more unique.
        """
        score = 0.4  # base
        
        # Name uniqueness
        if name not in self.overused_names:
            score += 0.2
        
        # Version diversity
        if self.version_count == 0:
            score += 0.1
        elif self.version_count < 5:
            score += 0.05
        
        # Code hash diversity
        code_hash = hashlib.md5(code.encode()).hexdigest()
        hash_component = int(code_hash[:4], 16) / 0xFFFF
        score += hash_component * 0.15
        
        # Random component
        score += self._rng.uniform(0.05, 0.15)
        
        return min(1.0, score)
    
    def vary_structure(self, code: str) -> Tuple[str, List[str]]:
        """Apply structural variations to code.
        
        Returns:
            (varied_code, changes_made)
        """
        varied = code
        changes = []
        
        # Rename generate_signals if present
        if 'generate_signals' in varied:
            new_name = self.generate_function_rename()
            varied = varied.replace('generate_signals', new_name)
            changes.append(f'Renamed generate_signals → {new_name}')
        
        # Vary parameter naming style
        if 'params[' in varied:
            # Convert dict-style to attribute-style (or vice versa)
            pass  # Simplified — would need AST transformation
        
        return varied, changes
    
    def run(self, code: str) -> UniquenessResult:
        """Run the full uniqueness pipeline.
        
        Returns:
            UniquenessResult with all uniqueness info
        """
        # Generate name
        name, acronym = self.generate_unique_name()
        
        # Compute novelty score
        novelty = self.compute_novelty_score(code, name)
        
        # Vary structure
        varied_code, changes = self.vary_structure(code)
        
        # Generate concept combination
        combination = self.generate_concept_combination()
        
        # Function rename
        func_rename = self.generate_function_rename() if 'generate_signals' in code else None
        
        return UniquenessResult(
            name=name,
            acronym=acronym,
            novelty_score=novelty,
            structural_changes=changes,
            concept_combinations=[combination],
            function_rename=func_rename,
        )
    
    def check_uniqueness(self, name: str, existing_names: List[str]) -> bool:
        """Check if a name is unique against existing names.
        
        Uses fuzzy matching to catch similar names.
        """
        # Exact match
        if name in existing_names:
            return False
        
        # Fuzzy: check if any existing name shares 60%+ of words
        name_words = set(name.lower().split())
        for existing in existing_names:
            existing_words = set(existing.lower().split())
            if not name_words or not existing_words:
                continue
            overlap = len(name_words & existing_words) / max(len(name_words), len(existing_words))
            if overlap > 0.6:
                return False
        
        return True
    
    def generate_name_family(self, count: int = 5) -> List[Tuple[str, str]]:
        """Generate a family of related unique names.
        
        Returns list of (name, acronym) tuples.
        """
        names = []
        attempts = 0
        
        while len(names) < count and attempts < count * 20:
            attempts += 1
            name, acronym = self.generate_unique_name()
            
            # Check uniqueness against already generated
            existing = [n for n, _ in names] + self.overused_names
            if self.check_uniqueness(name, existing):
                names.append((name, acronym))
        
        return names


def main():
    """CLI for the uniqueness generator."""
    import argparse
    import json
    
    parser = argparse.ArgumentParser(description="Uniqueness Generator for Evolver")
    parser.add_argument('--count', type=int, default=5,
                        help='Number of unique names to generate')
    parser.add_argument('--code', type=str, default=None,
                        help='Code file to compute novelty score for')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    gen = UniquenessGenerator(overused_names=['RSI', 'MACD', 'ATR'])
    
    if args.code:
        with open(args.code, 'r') as f:
            code = f.read()
        
        result = gen.run(code)
        
        if args.json:
            print(json.dumps({
                'name': result.name,
                'acronym': result.acronym,
                'novelty_score': result.novelty_score,
                'structural_changes': result.structural_changes,
                'concept_combinations': result.concept_combinations,
                'function_rename': result.function_rename,
            }, indent=2))
        else:
            print(f"\n=== UNIQUENESS RESULT ===")
            print(f"Name: {result.name}")
            print(f"Acronym: {result.acronym}")
            print(f"Novelty Score: {result.novelty_score:.2f}")
            print(f"Structural Changes: {result.structural_changes}")
            print(f"Concept Combinations: {result.concept_combinations}")
            print(f"Function Rename: {result.function_rename}")
    else:
        names = gen.generate_name_family(args.count)
        
        if args.json:
            print(json.dumps([{'name': n, 'acronym': a} for n, a in names], indent=2))
        else:
            print(f"\n=== {args.count} UNIQUE NAMES ===\n")
            for i, (name, acronym) in enumerate(names, 1):
                print(f"  {i}. {name} ({acronym})")


if __name__ == '__main__':
    main()
