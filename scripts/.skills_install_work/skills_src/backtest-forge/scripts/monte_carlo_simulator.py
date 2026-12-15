#!/usr/bin/env python3
"""
monte_carlo_simulator.py — Monte Carlo Simulation for Risk-of-Ruin Estimation

Reshuffles trade order 10,000 times to estimate:
  - Probability of doubling the account
  - Probability of 50% drawdown (ruin)
  - Probability of 90% drawdown
  - Distribution of final equity (5th, 50th, 95th percentile)
  - Median max drawdown

Usage:
  from monte_carlo_simulator import run_monte_carlo
  result = run_monte_carlo(r_multiples=[0.5, -1.0, 1.5, ...], initial_capital=10000)
"""
import numpy as np
import json
from dataclasses import dataclass, asdict
from typing import List, Optional


@dataclass
class MonteCarloResult:
    """Monte Carlo simulation results."""
    n_simulations: int
    n_trades: int
    p_doubling: float
    p_ruin_50: float
    p_ruin_90: float
    median_final_equity: float
    mean_final_equity: float
    p5_final_equity: float
    p25_final_equity: float
    p75_final_equity: float
    p95_final_equity: float
    median_max_drawdown: float
    p95_max_drawdown: float
    risk_level: str
    recommendation: str
    
    def to_dict(self) -> dict:
        return asdict(self)


def run_monte_carlo(
    r_multiples: List[float],
    initial_capital: float = 10000,
    risk_pct: float = 1.0,
    n_simulations: int = 10000,
    n_trades: Optional[int] = None,
    seed: int = 42,
) -> MonteCarloResult:
    """Run Monte Carlo simulation.
    
    Args:
        r_multiples: list of R-multiples from backtest
        initial_capital: starting capital
        risk_pct: risk per trade as % of equity
        n_simulations: number of simulations to run
        n_trades: trades per simulation (default: len(r_multiples))
        seed: random seed for reproducibility
    
    Returns:
        MonteCarloResult with all statistics
    """
    np.random.seed(seed)
    
    if n_trades is None:
        n_trades = len(r_multiples)
    
    if not r_multiples or n_trades == 0:
        return MonteCarloResult(
            n_simulations=0, n_trades=0,
            p_doubling=0, p_ruin_50=0, p_ruin_90=0,
            median_final_equity=initial_capital,
            mean_final_equity=initial_capital,
            p5_final_equity=initial_capital,
            p25_final_equity=initial_capital,
            p75_final_equity=initial_capital,
            p95_final_equity=initial_capital,
            median_max_drawdown=0, p95_max_drawdown=0,
            risk_level='NO_DATA', recommendation='No trades to simulate'
        )
    
    final_equities = []
    max_drawdowns = []
    n_doublings = 0
    n_ruins_50 = 0
    n_ruins_90 = 0
    
    for _ in range(n_simulations):
        # Reshuffle the R-multiples
        shuffled = np.random.choice(r_multiples, size=n_trades, replace=True)
        
        # Simulate equity curve
        equity = initial_capital
        peak = equity
        max_dd = 0
        ruined_50 = False
        ruined_90 = False
        
        for r in shuffled:
            # Risk per trade is risk_pct of current equity
            risk_amount = equity * risk_pct / 100
            pnl = r * risk_amount
            equity += pnl
            
            if equity > peak:
                peak = equity
            
            if peak > 0:
                dd = (peak - equity) / peak
                if dd > max_dd:
                    max_dd = dd
            
            # Check ruin conditions
            if equity <= initial_capital * 0.5 and not ruined_50:
                ruined_50 = True
            if equity <= initial_capital * 0.1 and not ruined_90:
                ruined_90 = True
            
            # Stop if equity goes to zero or negative
            if equity <= 0:
                equity = 0
                break
        
        final_equities.append(equity)
        max_drawdowns.append(max_dd)
        
        if equity >= initial_capital * 2:
            n_doublings += 1
        if ruined_50:
            n_ruins_50 += 1
        if ruined_90:
            n_ruins_90 += 1
    
    # Compute statistics
    p_doubling = n_doublings / n_simulations
    p_ruin_50 = n_ruins_50 / n_simulations
    p_ruin_90 = n_ruins_90 / n_simulations
    
    final_equities = np.array(final_equities)
    max_drawdowns = np.array(max_drawdowns)
    
    # Determine risk level
    if p_ruin_50 > 0.10:
        risk_level = 'DANGEROUS'
        recommendation = 'Do not deploy — risk of 50% drawdown exceeds 10%'
    elif p_ruin_50 > 0.05:
        risk_level = 'RISKY'
        recommendation = 'Deploy with reduced position size (0.5x)'
    elif p_ruin_50 > 0.02:
        risk_level = 'ACCEPTABLE'
        recommendation = 'Deploy with caution, monitor drawdown closely'
    else:
        risk_level = 'SAFE'
        recommendation = 'Safe to deploy at full size'
    
    return MonteCarloResult(
        n_simulations=n_simulations,
        n_trades=n_trades,
        p_doubling=float(p_doubling),
        p_ruin_50=float(p_ruin_50),
        p_ruin_90=float(p_ruin_90),
        median_final_equity=float(np.median(final_equities)),
        mean_final_equity=float(np.mean(final_equities)),
        p5_final_equity=float(np.percentile(final_equities, 5)),
        p25_final_equity=float(np.percentile(final_equities, 25)),
        p75_final_equity=float(np.percentile(final_equities, 75)),
        p95_final_equity=float(np.percentile(final_equities, 95)),
        median_max_drawdown=float(np.median(max_drawdowns)),
        p95_max_drawdown=float(np.percentile(max_drawdowns, 95)),
        risk_level=risk_level,
        recommendation=recommendation,
    )


def main():
    """CLI for Monte Carlo simulation."""
    import argparse
    import sys
    
    parser = argparse.ArgumentParser(description="Monte Carlo Simulator")
    parser.add_argument('--trades', type=str, required=True,
                        help='JSON file with list of R-multiples')
    parser.add_argument('--initial-capital', type=float, default=10000)
    parser.add_argument('--risk-pct', type=float, default=1.0)
    parser.add_argument('--n-simulations', type=int, default=10000)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    # Load R-multiples
    try:
        with open(args.trades, 'r') as f:
            r_multiples = json.load(f)
    except (IOError, json.JSONDecodeError) as e:
        print(f"ERROR loading trades: {e}", file=sys.stderr)
        sys.exit(1)
    
    result = run_monte_carlo(
        r_multiples=r_multiples,
        initial_capital=args.initial_capital,
        risk_pct=args.risk_pct,
        n_simulations=args.n_simulations,
    )
    
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print("\n=== MONTE CARLO SIMULATION ===")
        print(f"Simulations: {result.n_simulations:,}")
        print(f"Trades per sim: {result.n_trades}")
        print(f"\nProbabilities:")
        print(f"  P(doubling):     {result.p_doubling*100:.1f}%")
        print(f"  P(50% ruin):     {result.p_ruin_50*100:.1f}%")
        print(f"  P(90% ruin):     {result.p_ruin_90*100:.1f}%")
        print(f"\nFinal Equity Distribution:")
        print(f"  5th percentile:  ${result.p5_final_equity:,.0f} (unlucky)")
        print(f"  25th percentile:  ${result.p25_final_equity:,.0f}")
        print(f"  Median:           ${result.median_final_equity:,.0f}")
        print(f"  75th percentile:  ${result.p75_final_equity:,.0f}")
        print(f"  95th percentile:  ${result.p95_final_equity:,.0f} (lucky)")
        print(f"\nMax Drawdown:")
        print(f"  Median:           {result.median_max_drawdown*100:.1f}%")
        print(f"  95th percentile:  {result.p95_max_drawdown*100:.1f}%")
        print(f"\nRisk Level: {result.risk_level}")
        print(f"Recommendation: {result.recommendation}")


if __name__ == '__main__':
    main()
