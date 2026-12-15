#!/usr/bin/env python3
"""
kelly_calculator.py — Kelly Criterion Calculator for Trading

Given a trade history (list of wins/losses with sizes), computes:
  - Win rate
  - Payoff ratio (avg win / avg loss)
  - Full Kelly fraction
  - Half Kelly
  - Quarter Kelly
  - Geometric growth rate at each Kelly level
  - Expected drawdown at each Kelly level

Warns when sample size is too small (< 30 trades).

Usage:
  python kelly_calculator.py --trades trades.json
  python kelly_calculator.py --wins 45 --losses 55 --avg-win 1250 --avg-loss 500

Where trades.json is a list of objects:
  [{"pnl": 1250}, {"pnl": -500}, {"pnl": 800}, ...]
"""
import argparse
import json
import sys
import math
from typing import List, Tuple


MIN_SAMPLE_SIZE = 30  # Below this, Kelly is unreliable


def load_trades_from_file(path: str) -> List[float]:
    """Load list of PnL values from JSON file."""
    with open(path, "r") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list, got {type(data).__name__}")
    pnls = []
    for entry in data:
        if isinstance(entry, dict):
            if "pnl" not in entry:
                raise ValueError("Each trade object must have a 'pnl' field")
            pnls.append(float(entry["pnl"]))
        elif isinstance(entry, (int, float)):
            pnls.append(float(entry))
        else:
            raise ValueError(f"Cannot parse trade entry: {entry}")
    return pnls


def compute_kelly(pnls: List[float]) -> dict:
    """
    Compute Kelly criterion statistics from a list of PnL values.

    Args:
        pnls: List of trade PnLs (positive for wins, negative for losses)

    Returns:
        Dict with Kelly statistics
    """
    if not pnls:
        raise ValueError("Empty trade list")

    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    breakeven = [p for p in pnls if p == 0]

    n_wins = len(wins)
    n_losses = len(losses)
    n_breakeven = len(breakeven)

    if n_wins + n_losses == 0:
        raise ValueError("No winning or losing trades — cannot compute Kelly")

    # Effective trade count (excluding breakeven for win-rate calculation)
    n_effective = n_wins + n_losses
    win_rate = n_wins / n_effective
    loss_rate = n_losses / n_effective

    avg_win = sum(wins) / n_wins if wins else 0.0
    avg_loss_abs = abs(sum(losses) / n_losses) if losses else 0.0

    # Payoff ratio (avg win / avg loss, both as positive numbers)
    if avg_loss_abs == 0:
        payoff_ratio = float("inf") if avg_win > 0 else 0.0
    else:
        payoff_ratio = avg_win / avg_loss_abs

    # Kelly fraction = win_rate - (loss_rate / payoff_ratio)
    if payoff_ratio == 0:
        kelly = -loss_rate  # All losses, no wins
    elif payoff_ratio == float("inf"):
        kelly = win_rate  # All wins, no losses
    else:
        kelly = win_rate - (loss_rate / payoff_ratio)

    half_kelly = kelly / 2
    quarter_kelly = kelly / 4

    # Geometric growth rate per trade (assuming continuous compounding approximation)
    # g(p) = p * ln(1 + b*f) + (1-p) * ln(1 - f)
    # where f = fraction bet, b = payoff ratio, p = win rate
    # This is the log-growth; we return it as percentage growth per trade
    def growth_rate(f):
        if f <= 0:
            return 0.0
        if f >= 1:
            return float("-inf")  # Ruin
        win_term = win_rate * math.log(1 + payoff_ratio * f) if payoff_ratio != float("inf") else win_rate * math.log(1 + 100 * f)
        loss_term = loss_rate * math.log(1 - f)
        return win_term + loss_term

    g_full = growth_rate(kelly) if 0 < kelly < 1 else float("-inf")
    g_half = growth_rate(half_kelly) if 0 < half_kelly < 1 else float("-inf")
    g_quarter = growth_rate(quarter_kelly) if 0 < quarter_kelly < 1 else float("-inf")

    # Expected maximum drawdown (rough estimate based on growth rate variance)
    # For a more rigorous calc, see risk_of_ruin.py
    # Approximation: max DD ≈ -2 * sigma / growth_rate
    # We use a simpler heuristic: expected DD at full Kelly ≈ 50%, at half ≈ 25%, at quarter ≈ 12%
    dd_full = 0.50 if kelly > 0 else 1.0
    dd_half = 0.25 if kelly > 0 else 1.0
    dd_quarter = 0.12 if kelly > 0 else 1.0

    return {
        "n_trades": n,
        "n_wins": n_wins,
        "n_losses": n_losses,
        "n_breakeven": n_breakeven,
        "win_rate": win_rate,
        "loss_rate": loss_rate,
        "avg_win_dollars": avg_win,
        "avg_loss_dollars": -avg_loss_abs,
        "payoff_ratio": payoff_ratio,
        "kelly_full": kelly,
        "kelly_half": half_kelly,
        "kelly_quarter": quarter_kelly,
        "growth_rate_full": g_full,
        "growth_rate_half": g_half,
        "growth_rate_quarter": g_quarter,
        "expected_max_drawdown_full": dd_full,
        "expected_max_drawdown_half": dd_half,
        "expected_max_drawdown_quarter": dd_quarter,
        "expectancy_per_trade_r": win_rate * payoff_ratio - loss_rate,
        "small_sample_warning": n < MIN_SAMPLE_SIZE,
    }


def format_result(stats: dict) -> str:
    """Format Kelly stats for human-readable output."""
    lines = [
        "=== KELLY CRITERION ANALYSIS ===",
        "",
        f"Sample size:     {stats['n_trades']} trades "
        f"({stats['n_wins']} wins, {stats['n_losses']} losses, {stats['n_breakeven']} breakeven)",
        f"Win rate:        {stats['win_rate']*100:.2f}%",
        f"Loss rate:        {stats['loss_rate']*100:.2f}%",
        f"Avg win:         ${stats['avg_win_dollars']:,.2f}",
        f"Avg loss:        ${stats['avg_loss_dollars']:,.2f}",
        f"Payoff ratio:    {stats['payoff_ratio']:.2f}" if stats['payoff_ratio'] != float('inf') else f"Payoff ratio:    infinite (no losses)",
        f"Expectancy:      {stats['expectancy_per_trade_r']:.3f}R per trade",
        "",
        "=== KELLY FRACTIONS ===",
        f"Full Kelly:      {stats['kelly_full']*100:.2f}% of account per trade",
        f"Half Kelly:      {stats['kelly_half']*100:.2f}% of account per trade",
        f"Quarter Kelly:   {stats['kelly_quarter']*100:.2f}% of account per trade",
        "",
        "=== GROWTH RATES (per-trade log growth) ===",
        f"Full Kelly:      {stats['growth_rate_full']*100:.4f}%" if stats['growth_rate_full'] != float('-inf') else f"Full Kelly:      -infinity (ruin)",
        f"Half Kelly:      {stats['growth_rate_half']*100:.4f}%" if stats['growth_rate_half'] != float('-inf') else f"Half Kelly:      -infinity (ruin)",
        f"Quarter Kelly:   {stats['growth_rate_quarter']*100:.4f}%" if stats['growth_rate_quarter'] != float('-inf') else f"Quarter Kelly:   -infinity (ruin)",
        "",
        "=== EXPECTED MAX DRAWDOWN (heuristic) ===",
        f"Full Kelly:      ~{stats['expected_max_drawdown_full']*100:.0f}% drawdown",
        f"Half Kelly:      ~{stats['expected_max_drawdown_half']*100:.0f}% drawdown",
        f"Quarter Kelly:   ~{stats['expected_max_drawdown_quarter']*100:.0f}% drawdown",
    ]

    if stats['kelly_full'] <= 0:
        lines.extend([
            "",
            "⚠️  WARNING: Kelly is zero or negative.",
            "   You do NOT have a positive expectancy edge.",
            "   Do not trade this strategy until you have a documented edge.",
        ])

    if stats['small_sample_warning']:
        lines.extend([
            "",
            f"⚠️  WARNING: Sample size ({stats['n_trades']}) is below {MIN_SAMPLE_SIZE}.",
            "   Kelly calculations from small samples are unreliable.",
            "   Collect more trades before trusting these numbers.",
        ])

    if stats['kelly_full'] > 0.20 and not stats['small_sample_warning']:
        lines.extend([
            "",
            "⚠️  WARNING: Full Kelly is above 20% per trade.",
            "   This is a very aggressive bet size with high drawdown risk.",
            "   Strongly recommended to use Quarter Kelly (5% or less).",
        ])

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Kelly Criterion calculator for trading."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--trades", type=str, help="Path to JSON file with trade PnLs")
    group.add_argument("--stats", action="store_true",
                       help="Use --wins --losses --avg-win --avg-loss to specify stats directly")
    parser.add_argument("--wins", type=int, help="Number of winning trades (with --stats)")
    parser.add_argument("--losses", type=int, help="Number of losing trades (with --stats)")
    parser.add_argument("--avg-win", type=float, help="Average win in dollars (with --stats)")
    parser.add_argument("--avg-loss", type=float, help="Average loss in dollars (positive number, with --stats)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    if args.stats:
        if args.wins is None or args.losses is None or args.avg_win is None or args.avg_loss is None:
            print("ERROR: --stats requires --wins --losses --avg-win --avg-loss", file=sys.stderr)
            sys.exit(1)
        # Generate synthetic PnL list
        pnls = [args.avg_win] * args.wins + [-args.avg_loss] * args.losses
    else:
        try:
            pnls = load_trades_from_file(args.trades)
        except (ValueError, IOError) as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(1)

    try:
        stats = compute_kelly(pnls)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        # Convert infs to strings for JSON
        def clean(o):
            if isinstance(o, dict):
                return {k: clean(v) for k, v in o.items()}
            if isinstance(o, list):
                return [clean(v) for v in o]
            if isinstance(o, float):
                if o == float('inf'):
                    return "Infinity"
                if o == float('-inf'):
                    return "-Infinity"
            return o
        print(json.dumps(clean(stats), indent=2))
    else:
        print(format_result(stats))


if __name__ == "__main__":
    main()
