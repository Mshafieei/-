#!/usr/bin/env python3
"""
daily_pnl_tracker.py — Daily P&L Tracker for Perp Scalper Pro

Tracks today's closed trades and computes daily P&L.
Used by the Daily DD Filter to enforce the 5% daily loss limit.

Usage:
  python daily_pnl_tracker.py --trades trades.json --equity 50000
  python daily_pnl_tracker.py --add-trade '{"side":"LONG","pnl_dollars":-500,"r_multiple":-1.0}'
  python daily_pnl_tracker.py --reset
"""
import argparse
import sys
import json
import os
from datetime import datetime, timezone
from typing import List, Dict


DEFAULT_TRADES_FILE = 'today_trades.json'


def load_trades(path: str = DEFAULT_TRADES_FILE) -> List[Dict]:
    """Load today's trades from JSON file."""
    if not os.path.exists(path):
        return []
    
    with open(path, 'r') as f:
        data = json.load(f)
    
    # Filter to today's trades only
    today = datetime.now(timezone.utc).date()
    today_trades = []
    
    for trade in data:
        if 'close_time' in trade:
            try:
                close_time = datetime.fromisoformat(trade['close_time'].replace('Z', '+00:00'))
                if close_time.date() == today:
                    today_trades.append(trade)
            except (ValueError, TypeError):
                # If we can't parse, include it
                today_trades.append(trade)
        else:
            today_trades.append(trade)
    
    return today_trades


def save_trades(trades: List[Dict], path: str = DEFAULT_TRADES_FILE):
    """Save trades to JSON file."""
    with open(path, 'w') as f:
        json.dump(trades, f, indent=2, default=str)


def add_trade(trade: Dict, path: str = DEFAULT_TRADES_FILE) -> List[Dict]:
    """Add a trade to today's list."""
    trades = load_trades(path)
    
    # Add timestamp if not present
    if 'close_time' not in trade:
        trade['close_time'] = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    
    trades.append(trade)
    save_trades(trades, path)
    
    return trades


def compute_daily_pnl(trades: List[Dict], account_equity: float) -> Dict:
    """Compute daily P&L statistics."""
    if not trades:
        return {
            'n_trades': 0,
            'total_pnl_dollars': 0.0,
            'total_pnl_pct': 0.0,
            'win_rate': 0.0,
            'avg_win_R': 0.0,
            'avg_loss_R': 0.0,
            'expectancy_R': 0.0,
            'wins': 0,
            'losses': 0,
            'largest_win': 0.0,
            'largest_loss': 0.0,
            'consecutive_losses': 0,
            'max_consecutive_losses': 0,
        }
    
    pnls = [t.get('pnl_dollars', 0) for t in trades]
    rs = [t.get('r_multiple', 0) for t in trades]
    
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    
    win_rs = [r for r in rs if r > 0]
    loss_rs = [r for r in rs if r < 0]
    
    total_pnl = sum(pnls)
    total_pnl_pct = (total_pnl / account_equity) * 100 if account_equity > 0 else 0
    
    # Consecutive losses
    consec_losses = 0
    max_consec = 0
    for p in pnls:
        if p < 0:
            consec_losses += 1
            max_consec = max(max_consec, consec_losses)
        else:
            consec_losses = 0
    
    return {
        'n_trades': len(trades),
        'total_pnl_dollars': float(total_pnl),
        'total_pnl_pct': float(total_pnl_pct),
        'win_rate': float(len(wins) / len(trades)) if trades else 0,
        'avg_win_R': float(sum(win_rs) / len(win_rs)) if win_rs else 0,
        'avg_loss_R': float(sum(loss_rs) / len(loss_rs)) if loss_rs else 0,
        'expectancy_R': float(sum(rs) / len(rs)) if rs else 0,
        'wins': len(wins),
        'losses': len(losses),
        'largest_win': float(max(wins)) if wins else 0,
        'largest_loss': float(min(losses)) if losses else 0,
        'consecutive_losses': int(consec_losses),
        'max_consecutive_losses': int(max_consec),
    }


def check_daily_dd_limit(daily_pnl_pct: float, daily_dd_limit_pct: float = 5.0) -> Dict:
    """Check if daily DD limit has been hit."""
    if daily_pnl_pct <= -daily_dd_limit_pct:
        return {
            'status': 'STOP_TRADING',
            'reason': f'Daily DD limit hit: {daily_pnl_pct:.2f}% (limit: -{daily_dd_limit_pct}%)',
            'action': 'Stop trading for the rest of the day',
        }
    elif daily_pnl_pct <= -daily_dd_limit_pct / 2:
        return {
            'status': 'WARNING',
            'reason': f'Approaching daily DD limit: {daily_pnl_pct:.2f}%',
            'action': 'Reduce position size by 50%, be more selective',
        }
    else:
        return {
            'status': 'OK',
            'reason': f'Daily P&L: {daily_pnl_pct:.2f}%',
            'action': 'Continue normal trading',
        }


def reset_daily(path: str = DEFAULT_TRADES_FILE):
    """Reset today's trades (delete the file or archive)."""
    if os.path.exists(path):
        # Archive to dated file
        archive_path = f"trades_{datetime.now(timezone.utc).strftime('%Y%m%d')}_archived.json"
        os.rename(path, archive_path)
        print(f"Archived today's trades to: {archive_path}")
    else:
        print("No trades file to reset.")


def main():
    parser = argparse.ArgumentParser(description="Daily P&L Tracker for Perp Scalper Pro")
    parser.add_argument('--trades', type=str, default=DEFAULT_TRADES_FILE,
                        help='Path to trades JSON file')
    parser.add_argument('--equity', type=float, default=50000,
                        help='Account equity in USD')
    parser.add_argument('--add-trade', type=str, default=None,
                        help='Add a trade (JSON string)')
    parser.add_argument('--reset', action='store_true',
                        help='Reset today\'s trades (archive)')
    parser.add_argument('--dd-limit', type=float, default=5.0,
                        help='Daily DD limit %% (default: 5.0)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    if args.reset:
        reset_daily(args.trades)
        return
    
    if args.add_trade:
        try:
            trade = json.loads(args.add_trade)
            trades = add_trade(trade, args.trades)
            print(f"Trade added. Total trades today: {len(trades)}", file=sys.stderr)
        except json.JSONDecodeError as e:
            print(f"ERROR: Invalid JSON: {e}", file=sys.stderr)
            sys.exit(1)
    
    # Load and compute
    trades = load_trades(args.trades)
    stats = compute_daily_pnl(trades, args.equity)
    dd_check = check_daily_dd_limit(stats['total_pnl_pct'], args.dd_limit)
    
    if args.json:
        output = {
            'stats': stats,
            'dd_check': dd_check,
            'equity': args.equity,
        }
        print(json.dumps(output, indent=2))
    else:
        print(f"\n=== DAILY P&L TRACKER ===")
        print(f"Account equity: ${args.equity:,.2f}")
        print(f"Trades today: {stats['n_trades']}")
        print(f"\nPerformance:")
        print(f"  Total P&L: ${stats['total_pnl_dollars']:,.2f} ({stats['total_pnl_pct']:+.2f}%)")
        print(f"  Wins: {stats['wins']}, Losses: {stats['losses']}")
        print(f"  Win rate: {stats['win_rate']*100:.1f}%")
        print(f"  Avg win: {stats['avg_win_R']:.2f}R")
        print(f"  Avg loss: {stats['avg_loss_R']:.2f}R")
        print(f"  Expectancy: {stats['expectancy_R']:.3f}R/trade")
        print(f"  Largest win: ${stats['largest_win']:,.2f}")
        print(f"  Largest loss: ${stats['largest_loss']:,.2f}")
        print(f"  Current consecutive losses: {stats['consecutive_losses']}")
        print(f"  Max consecutive losses: {stats['max_consecutive_losses']}")
        
        print(f"\n=== DD CHECK ===")
        print(f"  Status: {dd_check['status']}")
        print(f"  Reason: {dd_check['reason']}")
        print(f"  Action: {dd_check['action']}")


if __name__ == '__main__':
    main()
