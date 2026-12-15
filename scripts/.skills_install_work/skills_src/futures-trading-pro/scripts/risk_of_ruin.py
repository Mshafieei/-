#!/usr/bin/env python3
"""
risk_of_ruin.py — Monte Carlo Risk-of-Ruin Simulator

Given a trading system's parameters (win rate, payoff ratio, risk per trade),
runs N Monte Carlo simulations and reports:
  - Probability of doubling account
  - Probability of ruin (50% drawdown)
  - Probability of ruin (90% drawdown)
  - Median final equity
  - 5th / 95th percentile outcomes
  - Equity curve distribution

Usage:
  python risk_of_ruin.py --win-rate 0.45 --payoff 2.5 --risk-pct 1.0 --trades 200
  python risk_of_ruin.py --win-rate 0.40 --payoff 3.0 --risk-pct 2.0 --trades 500 --target-multiple 3

The script runs 10,000 simulations by default and produces a clear summary.
"""
import argparse
import random
import sys
import json
import statistics
from typing import List


def simulate_one(
    start_equity: float,
    win_rate: float,
    payoff_ratio: float,
    risk_pct: float,
    n_trades: int,
    target_multiple: float = 2.0,
    ruin_threshold: float = 0.5,
) -> dict:
    """
    Run a single Monte Carlo simulation.

    Returns dict with:
      - final_equity: ending equity
      - max_drawdown: maximum drawdown fraction (0-1)
      - hit_target: did equity reach target_multiple × start?
      - hit_ruin: did equity fall below ruin_threshold × start?
    """
    equity = start_equity
    peak = equity
    max_dd = 0.0
    hit_target = False
    hit_ruin = False

    for _ in range(n_trades):
        if hit_target or hit_ruin:
            break

        # Risk per trade as fraction of current equity (compounding)
        risk_amount = equity * (risk_pct / 100.0)

        if random.random() < win_rate:
            # Win
            pnl = risk_amount * payoff_ratio
        else:
            # Loss
            pnl = -risk_amount

        equity += pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        max_dd = max(max_dd, dd)

        if equity >= start_equity * target_multiple:
            hit_target = True
        if equity <= start_equity * (1.0 - ruin_threshold):
            hit_ruin = True

    return {
        "final_equity": equity,
        "max_drawdown": max_dd,
        "hit_target": hit_target,
        "hit_ruin": hit_ruin,
    }


def run_simulations(
    n_sims: int,
    start_equity: float,
    win_rate: float,
    payoff_ratio: float,
    risk_pct: float,
    n_trades: int,
    target_multiple: float = 2.0,
    ruin_threshold: float = 0.5,
    seed: int = 42,
) -> dict:
    """Run N Monte Carlo simulations and aggregate results."""
    random.seed(seed)

    finals = []
    max_dds = []
    n_target = 0
    n_ruin_50 = 0
    n_ruin_90 = 0

    for _ in range(n_sims):
        # Run for 50% ruin threshold
        result = simulate_one(
            start_equity=start_equity,
            win_rate=win_rate,
            payoff_ratio=payoff_ratio,
            risk_pct=risk_pct,
            n_trades=n_trades,
            target_multiple=target_multiple,
            ruin_threshold=0.5,
        )
        finals.append(result["final_equity"])
        max_dds.append(result["max_drawdown"])
        if result["hit_target"]:
            n_target += 1
        if result["hit_ruin"]:
            n_ruin_50 += 1

        # Run for 90% ruin threshold (separate simulation for cleaner stats)
        result_90 = simulate_one(
            start_equity=start_equity,
            win_rate=win_rate,
            payoff_ratio=payoff_ratio,
            risk_pct=risk_pct,
            n_trades=n_trades,
            target_multiple=target_multiple,
            ruin_threshold=0.9,
        )
        if result_90["hit_ruin"]:
            n_ruin_90 += 1

    finals.sort()
    max_dds.sort()

    return {
        "n_simulations": n_sims,
        "n_trades_per_sim": n_trades,
        "start_equity": start_equity,
        "win_rate": win_rate,
        "payoff_ratio": payoff_ratio,
        "risk_per_trade_pct": risk_pct,
        "target_multiple": target_multiple,
        "prob_double": n_target / n_sims,
        "prob_ruin_50pct": n_ruin_50 / n_sims,
        "prob_ruin_90pct": n_ruin_90 / n_sims,
        "median_final_equity": statistics.median(finals),
        "mean_final_equity": statistics.mean(finals),
        "stdev_final_equity": statistics.stdev(finals) if len(finals) > 1 else 0,
        "p5_final_equity": finals[int(0.05 * n_sims)],
        "p95_final_equity": finals[int(0.95 * n_sims)],
        "median_max_drawdown": statistics.median(max_dds),
        "p95_max_drawdown": max_dds[int(0.95 * n_sims)],
    }


def format_result(stats: dict) -> str:
    """Format simulation results for human-readable output."""
    start = stats["start_equity"]
    median = stats["median_final_equity"]
    p5 = stats["p5_final_equity"]
    p95 = stats["p95_final_equity"]

    lines = [
        "=== MONTE CARLO RISK-OF-RUIN SIMULATION ===",
        "",
        f"Simulations:        {stats['n_simulations']:,}",
        f"Trades per sim:    {stats['n_trades_per_sim']}",
        f"Starting equity:   ${start:,.2f}",
        "",
        f"System parameters:",
        f"  Win rate:        {stats['win_rate']*100:.2f}%",
        f"  Payoff ratio:    {stats['payoff_ratio']:.2f}",
        f"  Risk per trade:  {stats['risk_per_trade_pct']:.2f}% of equity",
        f"  Target:          {stats['target_multiple']:.1f}x starting equity",
        "",
        "=== PROBABILITIES ===",
        f"Probability of doubling:   {stats['prob_double']*100:.1f}%",
        f"Probability of ruin (50%): {stats['prob_ruin_50pct']*100:.1f}%",
        f"Probability of ruin (90%): {stats['prob_ruin_90pct']*100:.1f}%",
        "",
        "=== OUTCOMES ===",
        f"Median final equity:       ${median:,.2f} ({median/start:.2f}x)",
        f"Mean final equity:         ${stats['mean_final_equity']:,.2f} ({stats['mean_final_equity']/start:.2f}x)",
        f"5th percentile:            ${p5:,.2f} ({p5/start:.2f}x)   ← unlucky case",
        f"95th percentile:           ${p95:,.2f} ({p95/start:.2f}x)   ← lucky case",
        "",
        "=== DRAWDOWNS ===",
        f"Median max drawdown:       {stats['median_max_drawdown']*100:.1f}%",
        f"95th percentile max DD:    {stats['p95_max_drawdown']*100:.1f}%",
        "",
    ]

    # Interpretation
    if stats['prob_ruin_50pct'] > 0.10:
        lines.append("⚠️  WARNING: Probability of 50% ruin exceeds 10%.")
        lines.append("   Reduce risk per trade or improve system expectancy.")
        lines.append("")
    elif stats['prob_ruin_50pct'] > 0.02:
        lines.append("⚠️  CAUTION: Probability of 50% ruin is between 2-10%.")
        lines.append("   Consider reducing risk per trade.")
        lines.append("")
    else:
        lines.append("✓ Probability of 50% ruin is below 2%. Risk of ruin is acceptable.")
        lines.append("")

    if stats['median_final_equity'] < start:
        lines.append("⚠️  WARNING: Median outcome is below starting equity.")
        lines.append("   The system has negative expectancy. Do not trade this system.")
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Monte Carlo risk-of-ruin simulator for trading systems."
    )
    parser.add_argument("--win-rate", type=float, required=True,
                        help="Win rate as decimal (e.g., 0.45 for 45%)")
    parser.add_argument("--payoff", type=float, required=True,
                        help="Payoff ratio (avg win / avg loss)")
    parser.add_argument("--risk-pct", type=float, default=1.0,
                        help="Risk per trade as %% of equity (default: 1.0)")
    parser.add_argument("--trades", type=int, default=200,
                        help="Number of trades per simulation (default: 200)")
    parser.add_argument("--target-multiple", type=float, default=2.0,
                        help="Target multiple of starting equity (default: 2.0)")
    parser.add_argument("--start-equity", type=float, default=10000.0,
                        help="Starting equity in dollars (default: 10000)")
    parser.add_argument("--n-sims", type=int, default=10000,
                        help="Number of simulations to run (default: 10000)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed for reproducibility (default: 42)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    if not (0 < args.win_rate < 1):
        print("ERROR: --win-rate must be between 0 and 1", file=sys.stderr)
        sys.exit(1)
    if args.payoff <= 0:
        print("ERROR: --payoff must be positive", file=sys.stderr)
        sys.exit(1)
    if args.risk_pct <= 0:
        print("ERROR: --risk-pct must be positive", file=sys.stderr)
        sys.exit(1)

    stats = run_simulations(
        n_sims=args.n_sims,
        start_equity=args.start_equity,
        win_rate=args.win_rate,
        payoff_ratio=args.payoff,
        risk_pct=args.risk_pct,
        n_trades=args.trades,
        target_multiple=args.target_multiple,
        seed=args.seed,
    )

    if args.json:
        print(json.dumps(stats, indent=2))
    else:
        print(format_result(stats))


if __name__ == "__main__":
    main()
