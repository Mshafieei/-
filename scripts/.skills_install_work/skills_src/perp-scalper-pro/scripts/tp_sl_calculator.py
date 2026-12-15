#!/usr/bin/env python3
"""
tp_sl_calculator.py — TP/SL Calculator for Perp Scalper Pro

Computes stop loss and 3 take-profit targets from:
  - Entry price
  - ATR (current volatility)
  - Side (LONG/SHORT)
  - Setup type (determines stop multiplier)
  - ATR percentile (determines TP structure)
  - Optional structural level (invalidation level)

Usage:
  python tp_sl_calculator.py --entry 60150 --atr 130 --side LONG \\
      --setup sweep_choch --atr-percentile 65
"""
import argparse
import sys
import json
from typing import Optional


# Setup-specific stop multipliers
STOP_MULTIPLIERS = {
    'fvg_fill': 1.0,
    'sweep_choch': 1.5,
    'vwap_reclaim': 1.0,
    'volume_breakout': 1.0,
    'trend_pullback': 1.5,
    'range_fade': 2.0,
}


def get_stop_multiplier(setup_type: str) -> float:
    """Get ATR multiplier for stop placement by setup type."""
    return STOP_MULTIPLIERS.get(setup_type, 1.5)


def get_tp_structure(atr_percentile: float) -> dict:
    """Get TP R-multiples based on volatility regime.
    
    Low vol (percentile < 40): tighter TPs (0.5R, 1.0R, 1.5R)
    Normal vol (40-70): standard TPs (0.5R, 1.0R, 2.0R)
    High vol (> 70): wider TPs (0.5R, 1.5R, 3.0R)
    """
    if atr_percentile < 40:
        return {
            'tp1_r': 0.5, 'tp2_r': 1.0, 'tp3_r': 1.5,
            'trailing_atr_mult': 1.0,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
            'regime': 'low_volatility',
        }
    elif atr_percentile > 70:
        return {
            'tp1_r': 0.5, 'tp2_r': 1.5, 'tp3_r': 3.0,
            'trailing_atr_mult': 2.0,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
            'regime': 'high_volatility',
        }
    else:
        return {
            'tp1_r': 0.5, 'tp2_r': 1.0, 'tp3_r': 2.0,
            'trailing_atr_mult': 1.5,
            'tp1_size_pct': 33, 'tp2_size_pct': 33, 'tp3_size_pct': 34,
            'regime': 'normal_volatility',
        }


def compute_tp_sl(
    entry: float,
    atr: float,
    side: str,
    setup_type: str,
    atr_percentile: float = 50.0,
    structural_level: Optional[float] = None,
    position_size: Optional[float] = None,
) -> dict:
    """Compute stop loss and 3 take-profit targets.
    
    Args:
        entry: entry price
        atr: current ATR (14-period typical)
        side: 'LONG' or 'SHORT'
        setup_type: one of the 6 setup types
        atr_percentile: ATR percentile rank (0-100) for dynamic TP adjustment
        structural_level: optional structural invalidation level
        position_size: position size in coin (for R-value computation)
    
    Returns:
        Dict with stop, tp1, tp2, tp3, and metadata
    """
    if atr <= 0:
        raise ValueError("ATR must be positive")
    if side not in ('LONG', 'SHORT'):
        raise ValueError("side must be 'LONG' or 'SHORT'")
    
    # Get setup-specific stop multiplier
    stop_multiplier = get_stop_multiplier(setup_type)
    
    # Compute ATR-based stop distance
    atr_stop_distance = atr * stop_multiplier
    
    # Compute stop price
    if side == 'LONG':
        atr_stop = entry - atr_stop_distance
        # If structural level is provided, use the more conservative (further) stop
        if structural_level is not None:
            structural_stop = structural_level - 0.1 * atr  # small buffer
            stop = min(atr_stop, structural_stop)  # min for long = further from entry
        else:
            stop = atr_stop
    else:  # SHORT
        atr_stop = entry + atr_stop_distance
        if structural_level is not None:
            structural_stop = structural_level + 0.1 * atr
            stop = max(atr_stop, structural_stop)  # max for short = further from entry
        else:
            stop = atr_stop
    
    # Actual stop distance
    stop_distance = abs(entry - stop)
    
    # Get TP structure based on volatility regime
    tp_config = get_tp_structure(atr_percentile)
    
    # Compute TPs
    if side == 'LONG':
        tp1 = entry + tp_config['tp1_r'] * stop_distance
        tp2 = entry + tp_config['tp2_r'] * stop_distance
        tp3 = entry + tp_config['tp3_r'] * stop_distance
    else:
        tp1 = entry - tp_config['tp1_r'] * stop_distance
        tp2 = entry - tp_config['tp2_r'] * stop_distance
        tp3 = entry - tp_config['tp3_r'] * stop_distance
    
    # R-value (dollar risk if stop hit)
    r_value = stop_distance * position_size if position_size else stop_distance
    
    return {
        'entry': float(entry),
        'stop': float(stop),
        'tp1': float(tp1),
        'tp2': float(tp2),
        'tp3': float(tp3),
        'take_profits': {
            'tp1': {
                'price': float(tp1),
                'r_multiple': float(tp_config['tp1_r']),
                'size_pct': int(tp_config['tp1_size_pct']),
            },
            'tp2': {
                'price': float(tp2),
                'r_multiple': float(tp_config['tp2_r']),
                'size_pct': int(tp_config['tp2_size_pct']),
            },
            'tp3': {
                'price': float(tp3),
                'r_multiple': float(tp_config['tp3_r']),
                'size_pct': int(tp_config['tp3_size_pct']),
                'trailing': True,
                'trailing_atr_mult': float(tp_config['trailing_atr_mult']),
            },
        },
        'stop_distance': float(stop_distance),
        'r_value': float(r_value),
        'regime': tp_config['regime'],
        'setup_type': setup_type,
        'stop_multiplier': float(stop_multiplier),
    }


def main():
    parser = argparse.ArgumentParser(description="TP/SL Calculator for scalping")
    parser.add_argument('--entry', type=float, required=True, help='Entry price')
    parser.add_argument('--atr', type=float, required=True, help='Current ATR')
    parser.add_argument('--side', type=str, required=True, choices=['LONG', 'SHORT'])
    parser.add_argument('--setup', type=str, required=True,
                        choices=list(STOP_MULTIPLIERS.keys()),
                        help='Setup type')
    parser.add_argument('--atr-percentile', type=float, default=50.0,
                        help='ATR percentile rank (0-100)')
    parser.add_argument('--structural-level', type=float, default=None,
                        help='Structural invalidation level')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    try:
        result = compute_tp_sl(
            entry=args.entry,
            atr=args.atr,
            side=args.side,
            setup_type=args.setup,
            atr_percentile=args.atr_percentile,
            structural_level=args.structural_level,
        )
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"\n=== TP/SL CALCULATION ===")
        print(f"Side: {args.side}")
        print(f"Setup: {args.setup} (stop multiplier: {result['stop_multiplier']}x ATR)")
        print(f"Regime: {result['regime']} (ATR percentile: {args.atr_percentile:.0f})")
        print(f"\nEntry:  ${result['entry']:,.2f}")
        print(f"Stop:   ${result['stop']:,.2f} (distance: ${result['stop_distance']:,.2f})")
        print(f"\nTake Profits:")
        tps = result['take_profits']
        print(f"  TP1: ${tps['tp1']['price']:,.2f} ({tps['tp1']['r_multiple']}R, {tps['tp1']['size_pct']}% size)")
        print(f"  TP2: ${tps['tp2']['price']:,.2f} ({tps['tp2']['r_multiple']}R, {tps['tp2']['size_pct']}% size)")
        print(f"  TP3: ${tps['tp3']['price']:,.2f} ({tps['tp3']['r_multiple']}R, {tps['tp3']['size_pct']}% size, trailing {tps['tp3']['trailing_atr_mult']}x ATR)")


if __name__ == '__main__':
    main()
