#!/usr/bin/env python3
"""
filter_check.py — 5 Mandatory Filters for Perp Scalper Pro

Checks all 5 filters before a signal can fire:
  1. Volatility Filter (ATR percentile 30-80)
  2. Spread Filter (< 0.05%)
  3. News Filter (no trades 5min around high-impact events)
  4. Time Filter (avoid 2-5 AM UTC, Friday late NY)
  5. Daily DD Filter (5% daily loss limit)

Usage:
  python filter_check.py --atr-csv atr_history.csv --best-bid 60000 \\
      --best-ask 60005 --news-calendar news.json --equity 50000 --today-trades trades.json
"""
import argparse
import sys
import json
import pandas as pd
import numpy as np
from datetime import datetime, timezone
from typing import List, Dict


def check_all_filters(market_state: dict, account_state: dict) -> dict:
    """Run all 5 filters and return aggregated result.
    
    Returns:
        {
            'all_passed': bool,
            'failed_filter': str or None,
            'filters': {per-filter results}
        }
    """
    results = {}
    
    # Filter 1: Volatility
    results['volatility'] = volatility_filter(market_state.get('atr'))
    
    # Filter 2: Spread
    results['spread'] = spread_filter(
        market_state.get('best_bid', 0),
        market_state.get('best_ask', 0),
        market_state.get('mid_price', 1)
    )
    
    # Filter 3: News
    results['news'] = news_filter(
        market_state.get('news_calendar', []),
        market_state.get('current_time', datetime.now(timezone.utc))
    )
    
    # Filter 4: Time
    results['time'] = time_filter(market_state.get('current_time', datetime.now(timezone.utc)))
    
    # Filter 5: Daily DD
    results['daily_dd'] = daily_dd_filter(
        account_state.get('today_trades', []),
        account_state.get('account_equity', 10000)
    )
    
    # Aggregate
    all_passed = all(r['passed'] for r in results.values())
    
    failed_filter = None
    if not all_passed:
        for name, result in results.items():
            if not result['passed']:
                failed_filter = name
                break
    
    return {
        'all_passed': all_passed,
        'failed_filter': failed_filter,
        'filters': results,
    }


def volatility_filter(atr: pd.Series, lookback: int = 90) -> dict:
    """Filter 1: Volatility must be in 30-80 percentile.
    
    Below 30: market too dead (fee ratio too high)
    Above 80: market too volatile (stops killed by noise)
    """
    if atr is None:
        return {'atr_percentile': 50.0, 'passed': True, 'reason': 'no_atr_data_assumed_ok'}
    
    if isinstance(atr, pd.Series):
        if len(atr) < lookback:
            return {'atr_percentile': 50.0, 'passed': True, 'reason': 'insufficient_history'}
        
        percentile = atr.rolling(lookback).rank(pct=True).iloc[-1] * 100
    else:
        # Single value — assume normal
        return {'atr_percentile': 50.0, 'passed': True, 'reason': 'single_atr_value'}
    
    if pd.isna(percentile):
        return {'atr_percentile': 50.0, 'passed': True, 'reason': 'percentile_nan'}
    
    percentile = float(percentile)
    
    if percentile < 30:
        return {
            'atr_percentile': percentile,
            'passed': False,
            'reason': f'volatility_too_low ({percentile:.0f}th percentile, need >=30)',
        }
    elif percentile > 80:
        return {
            'atr_percentile': percentile,
            'passed': False,
            'reason': f'volatility_too_high ({percentile:.0f}th percentile, need <=80)',
        }
    else:
        return {
            'atr_percentile': percentile,
            'passed': True,
            'reason': f'volatility_normal ({percentile:.0f}th percentile)',
        }


def spread_filter(best_bid: float, best_ask: float, mid_price: float) -> dict:
    """Filter 2: Spread must be < 0.05%.
    
    Spread + fees = round-trip cost. If spread > 0.05%, the math is against scalping.
    """
    if mid_price <= 0:
        return {'spread_pct': float('inf'), 'passed': False, 'reason': 'invalid_price'}
    
    spread = best_ask - best_bid
    spread_pct = (spread / mid_price) * 100
    
    if spread_pct >= 0.05:
        return {
            'spread_pct': float(spread_pct),
            'passed': False,
            'reason': f'spread_too_wide ({spread_pct:.3f}%, need <0.05%)',
        }
    else:
        return {
            'spread_pct': float(spread_pct),
            'passed': True,
            'reason': f'spread_ok ({spread_pct:.3f}%)',
        }


def news_filter(news_calendar: List[Dict], current_time: datetime,
                buffer_minutes: int = 5) -> dict:
    """Filter 3: No trades 5 minutes before/after high-impact news.
    
    High-impact events: CPI, FOMC, NFP, PCE, FOMC Minutes, major speeches.
    """
    if not news_calendar:
        return {
            'next_event_minutes': 999.0,
            'passed': True,
            'reason': 'no_news_calendar',
        }
    
    high_impact = [e for e in news_calendar if e.get('impact') == 'high']
    
    for event in high_impact:
        event_time = event['time'] if isinstance(event['time'], datetime) else \
                     datetime.fromisoformat(event['time'])
        
        # Make timezone-aware if needed
        if event_time.tzinfo is None:
            event_time = event_time.replace(tzinfo=timezone.utc)
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)
        
        time_to_event = (event_time - current_time).total_seconds() / 60
        
        # Within buffer before or after event
        if -buffer_minutes <= time_to_event <= buffer_minutes:
            return {
                'next_event_minutes': float(time_to_event),
                'event_name': event.get('event', 'unknown'),
                'passed': False,
                'reason': f'news_window ({event.get("event")}, {abs(time_to_event):.0f}min)',
            }
    
    # Find next event for reporting
    future_events = []
    for e in high_impact:
        event_time = e['time'] if isinstance(e['time'], datetime) else \
                     datetime.fromisoformat(e['time'])
        if event_time.tzinfo is None:
            event_time = event_time.replace(tzinfo=timezone.utc)
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)
        if event_time > current_time:
            future_events.append((event_time, e))
    
    if future_events:
        future_events.sort(key=lambda x: x[0])
        next_time, next_event = future_events[0]
        minutes_to_next = (next_time - current_time).total_seconds() / 60
    else:
        minutes_to_next = 999.0
        next_event = None
    
    return {
        'next_event_minutes': float(minutes_to_next),
        'event_name': next_event.get('event', 'none') if next_event else 'none',
        'passed': True,
        'reason': f'no_news_imminent (next: {minutes_to_next:.0f}min)',
    }


def time_filter(current_time: datetime) -> dict:
    """Filter 4: Avoid low-liquidity hours.
    
    Block: 02:00-05:00 UTC (Asia dead zone)
    Block: Friday 21:00-24:00 UTC (weekend positioning)
    """
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    
    hour = current_time.hour
    
    # Asia dead zone: 2-5 AM UTC
    if 2 <= hour < 5:
        return {
            'utc_hour': hour,
            'passed': False,
            'reason': f'low_liquidity ({hour}:00 UTC, Asia dead zone)',
        }
    
    # Friday late NY
    if current_time.weekday() == 4 and hour >= 21:
        return {
            'utc_hour': hour,
            'passed': False,
            'reason': f'friday_late ({hour}:00 UTC Friday)',
        }
    
    return {
        'utc_hour': hour,
        'passed': True,
        'reason': f'normal_hours ({hour}:00 UTC)',
    }


def daily_dd_filter(today_trades: List[dict], account_equity: float,
                    daily_dd_limit_pct: float = 5.0) -> dict:
    """Filter 5: Stop trading if daily loss exceeds 5%.
    
    At 2% risk per trade, this is reached after 3 consecutive losses.
    At 3% risk, after 2 consecutive losses.
    """
    if not today_trades:
        return {
            'daily_pnl_pct': 0.0,
            'daily_pnl_dollars': 0.0,
            'n_trades': 0,
            'passed': True,
            'reason': 'no_trades_today',
        }
    
    daily_pnl_dollars = sum(t.get('pnl_dollars', 0) for t in today_trades)
    daily_pnl_pct = (daily_pnl_dollars / account_equity) * 100 if account_equity > 0 else 0
    
    if daily_pnl_pct <= -daily_dd_limit_pct:
        return {
            'daily_pnl_pct': float(daily_pnl_pct),
            'daily_pnl_dollars': float(daily_pnl_dollars),
            'n_trades': len(today_trades),
            'passed': False,
            'reason': f'daily_dd_exceeded ({daily_pnl_pct:.2f}%, limit -{daily_dd_limit_pct}%)',
        }
    
    # Warning at 50% of limit
    if daily_pnl_pct <= -daily_dd_limit_pct / 2:
        return {
            'daily_pnl_pct': float(daily_pnl_pct),
            'daily_pnl_dollars': float(daily_pnl_dollars),
            'n_trades': len(today_trades),
            'passed': True,
            'reason': f'daily_dd_warning ({daily_pnl_pct:.2f}%, approaching limit)',
        }
    
    return {
        'daily_pnl_pct': float(daily_pnl_pct),
        'daily_pnl_dollars': float(daily_pnl_dollars),
        'n_trades': len(today_trades),
        'passed': True,
        'reason': f'daily_pnl_ok ({daily_pnl_pct:.2f}%)',
    }


def main():
    parser = argparse.ArgumentParser(description="5 Mandatory Filters for Perp Scalper Pro")
    parser.add_argument('--atr-csv', type=str, default=None,
                        help='Path to CSV with ATR history (column: atr)')
    parser.add_argument('--best-bid', type=float, default=60000)
    parser.add_argument('--best-ask', type=float, default=60005)
    parser.add_argument('--mid-price', type=float, default=60002.5)
    parser.add_argument('--news-calendar', type=str, default=None,
                        help='JSON file with news events')
    parser.add_argument('--equity', type=float, default=50000)
    parser.add_argument('--today-trades', type=str, default=None,
                        help='JSON file with today\'s trades')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    # Build market_state
    atr = None
    if args.atr_csv:
        atr_df = pd.read_csv(args.atr_csv)
        if 'atr' in atr_df.columns:
            atr = atr_df['atr']
    
    news_calendar = []
    if args.news_calendar:
        with open(args.news_calendar, 'r') as f:
            news_calendar = json.load(f)
    
    today_trades = []
    if args.today_trades:
        with open(args.today_trades, 'r') as f:
            today_trades = json.load(f)
    
    market_state = {
        'atr': atr,
        'best_bid': args.best_bid,
        'best_ask': args.best_ask,
        'mid_price': args.mid_price,
        'news_calendar': news_calendar,
        'current_time': datetime.now(timezone.utc),
    }
    
    account_state = {
        'today_trades': today_trades,
        'account_equity': args.equity,
    }
    
    result = check_all_filters(market_state, account_state)
    
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\n=== FILTER CHECK RESULTS ===")
        print(f"All passed: {'✓' if result['all_passed'] else '✗'}")
        if result['failed_filter']:
            print(f"Failed filter: {result['failed_filter']}")
        print(f"\nPer-filter results:")
        for name, res in result['filters'].items():
            status = '✓' if res['passed'] else '✗'
            print(f"  {status} {name}: {res.get('reason', '')}")


if __name__ == '__main__':
    main()
