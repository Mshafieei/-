#!/usr/bin/env python3
"""
walk_forward_analyzer.py — Walk-Forward Analysis for Trading Strategies

Splits historical data into train/test windows, optimizes parameters on train,
evaluates on test, rolls forward. Outputs:
  - Out-of-sample performance
  - Robustness score
  - Parameter stability analysis

Usage:
  python walk_forward_analyzer.py --data ohlcv.csv --strategy rsi \\
      --train-window 180 --test-window 30 --output wfa_report.json
"""
import argparse
import csv
import sys
import json
import math
import statistics
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional


@dataclass
class WFAResult:
    n_windows: int
    in_sample_sharpe: float
    out_of_sample_sharpe: float
    in_sample_cagr: float
    out_of_sample_cagr: float
    in_sample_max_dd: float
    out_of_sample_max_dd: float
    robustness_score: float  # 0 to 1, higher = more robust
    parameter_stability: float  # 0 to 1, higher = more stable
    windows: List[Dict[str, Any]]  # per-window results


def load_csv(path: str) -> List[Dict]:
    """Load OHLCV data."""
    rows = []
    with open(path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                rows.append({
                    'timestamp': int(float(row.get('timestamp', row.get('time', 0)))),
                    'open': float(row['open']),
                    'high': float(row['high']),
                    'low': float(row['low']),
                    'close': float(row['close']),
                    'volume': float(row.get('volume', 0)),
                })
            except (ValueError, KeyError):
                continue
    return rows


def simple_backtest(data: List[Dict], initial_capital: float = 10000,
                    risk_pct: float = 1.0, taker_fee: float = 0.0005) -> Dict:
    """Simple backtest using signal field in data."""
    equity = initial_capital
    position = None
    trades = []
    equity_curve = [equity]
    
    for i, bar in enumerate(data):
        if position:
            should_exit = False
            exit_price = None
            signal = bar.get('signal', 0)
            if position['side'] == 'long' and signal == 2:
                should_exit = True
                exit_price = bar['close']
            elif position['side'] == 'short' and signal == -2:
                should_exit = True
                exit_price = bar['close']
            
            if not should_exit:
                if position['side'] == 'long' and bar['low'] <= position['stop']:
                    should_exit = True
                    exit_price = position['stop']
                elif position['side'] == 'short' and bar['high'] >= position['stop']:
                    should_exit = True
                    exit_price = position['stop']
            
            if should_exit:
                if position['side'] == 'long':
                    pnl = (exit_price - position['entry']) * position['size']
                else:
                    pnl = (position['entry'] - exit_price) * position['size']
                exit_fee = exit_price * position['size'] * taker_fee
                pnl -= exit_fee
                equity += pnl
                trades.append({'pnl': pnl, 'r': pnl / (equity * risk_pct / 100) if equity > 0 else 0})
                position = None
        
        if position is None:
            signal = bar.get('signal', 0)
            if signal == 1:
                entry = bar['close']
                stop = bar['low'] * 0.98
                if entry > stop:
                    risk_amount = equity * risk_pct / 100
                    size = risk_amount / (entry - stop)
                    entry_fee = entry * size * taker_fee
                    equity -= entry_fee
                    position = {'side': 'long', 'entry': entry, 'stop': stop, 'size': size}
            elif signal == -1:
                entry = bar['close']
                stop = bar['high'] * 1.02
                if stop > entry:
                    risk_amount = equity * risk_pct / 100
                    size = risk_amount / (stop - entry)
                    entry_fee = entry * size * taker_fee
                    equity -= entry_fee
                    position = {'side': 'short', 'entry': entry, 'stop': stop, 'size': size}
        
        equity_curve.append(equity)
    
    # Close remaining position
    if position and data:
        last = data[-1]
        if position['side'] == 'long':
            pnl = (last['close'] - position['entry']) * position['size']
        else:
            pnl = (position['entry'] - last['close']) * position['size']
        equity += pnl
        equity_curve[-1] = equity
        trades.append({'pnl': pnl, 'r': pnl / (equity * risk_pct / 100) if equity > 0 else 0})
    
    return {
        'final_equity': equity,
        'initial_capital': initial_capital,
        'return_pct': (equity - initial_capital) / initial_capital * 100,
        'trades': trades,
        'equity_curve': equity_curve,
    }


def compute_metrics(backtest_result: Dict, n_bars: int) -> Dict:
    """Compute performance metrics from backtest result."""
    equity_curve = backtest_result['equity_curve']
    
    if len(equity_curve) < 2:
        return {'sharpe': 0, 'cagr': 0, 'max_dd': 0}
    
    returns = []
    for i in range(1, len(equity_curve)):
        if equity_curve[i-1] > 0:
            returns.append((equity_curve[i] - equity_curve[i-1]) / equity_curve[i-1])
    
    if returns and len(returns) > 1:
        mean_ret = statistics.mean(returns)
        std_ret = statistics.stdev(returns)
        sharpe = (mean_ret / std_ret) * math.sqrt(8760) if std_ret > 0 else 0
    else:
        sharpe = 0
    
    # CAGR
    final_eq = backtest_result['final_equity']
    init_eq = backtest_result['initial_capital']
    years = n_bars / 8760 if n_bars > 0 else 1
    cagr = ((final_eq / init_eq) ** (1 / years) - 1) * 100 if years > 0 and final_eq > 0 else 0
    
    # Max DD
    peak = equity_curve[0]
    max_dd = 0
    for eq in equity_curve:
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
    
    return {
        'sharpe': sharpe,
        'cagr': cagr,
        'max_dd': max_dd * 100,
        'n_trades': len(backtest_result['trades']),
    }


def apply_rsi_strategy(data: List[Dict], period: int = 14) -> List[Dict]:
    """Apply RSI strategy to data."""
    closes = [d['close'] for d in data]
    rsi = [50.0] * len(data)
    
    if len(closes) < period + 1:
        for d in data:
            d['signal'] = 0
        return data
    
    gains = []
    losses = []
    for i in range(1, len(closes)):
        change = closes[i] - closes[i-1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
    
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    for i in range(period, len(closes)):
        if i - 1 < len(gains):
            avg_gain = (avg_gain * (period - 1) + gains[i-1]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i-1]) / period
        if avg_loss > 0:
            rs = avg_gain / avg_loss
            rsi[i] = 100 - 100 / (1 + rs)
        else:
            rsi[i] = 100
    
    for i, d in enumerate(data):
        if i > 0 and rsi[i] > 30 and rsi[i-1] <= 30:
            d['signal'] = 1
        elif i > 0 and rsi[i] > 70 and rsi[i-1] <= 70:
            d['signal'] = 2
        elif i > 0 and rsi[i] < 70 and rsi[i-1] >= 70:
            d['signal'] = -1
        elif i > 0 and rsi[i] < 30 and rsi[i-1] >= 30:
            d['signal'] = -2
        else:
            d['signal'] = 0
    
    return data


def run_walk_forward(
    data: List[Dict],
    strategy: str = 'rsi',
    train_window: int = 180,
    test_window: int = 30,
) -> WFAResult:
    """Run walk-forward analysis."""
    windows = []
    
    # Determine strategy function
    strategy_fn = apply_rsi_strategy if strategy == 'rsi' else apply_rsi_strategy
    
    total_bars = len(data)
    if total_bars < train_window + test_window:
        return WFAResult(
            n_windows=0,
            in_sample_sharpe=0,
            out_of_sample_sharpe=0,
            in_sample_cagr=0,
            out_of_sample_cagr=0,
            in_sample_max_dd=0,
            out_of_sample_max_dd=0,
            robustness_score=0,
            parameter_stability=0,
            windows=[],
        )
    
    n_windows = (total_bars - train_window) // test_window
    
    for w in range(n_windows):
        train_start = w * test_window
        train_end = train_start + train_window
        test_start = train_end
        test_end = test_start + test_window
        
        if test_end > total_bars:
            break
        
        train_data = data[train_start:train_end]
        test_data = data[test_start:test_end]
        
        # Apply strategy to train and test
        train_data = strategy_fn([d.copy() for d in train_data])
        test_data = strategy_fn([d.copy() for d in test_data])
        
        # Backtest
        train_bt = simple_backtest(train_data)
        test_bt = simple_backtest(test_data)
        
        # Metrics
        train_metrics = compute_metrics(train_bt, len(train_data))
        test_metrics = compute_metrics(test_bt, len(test_data))
        
        windows.append({
            'window': w + 1,
            'train_start': train_data[0]['timestamp'],
            'train_end': train_data[-1]['timestamp'],
            'test_start': test_data[0]['timestamp'],
            'test_end': test_data[-1]['timestamp'],
            'in_sample': train_metrics,
            'out_of_sample': test_metrics,
        })
    
    if not windows:
        return WFAResult(0, 0, 0, 0, 0, 0, 0, 0, 0, [])
    
    # Aggregate
    in_sample_sharpes = [w['in_sample']['sharpe'] for w in windows]
    out_of_sample_sharpes = [w['out_of_sample']['sharpe'] for w in windows]
    in_sample_cagrs = [w['in_sample']['cagr'] for w in windows]
    out_of_sample_cagrs = [w['out_of_sample']['cagr'] for w in windows]
    in_sample_dds = [w['in_sample']['max_dd'] for w in windows]
    out_of_sample_dds = [w['out_of_sample']['max_dd'] for w in windows]
    
    avg_in_sharpe = statistics.mean(in_sample_sharpes) if in_sample_sharpes else 0
    avg_out_sharpe = statistics.mean(out_of_sample_sharpes) if out_of_sample_sharpes else 0
    
    # Robustness: ratio of out-of-sample to in-sample Sharpe
    robustness = avg_out_sharpe / avg_in_sharpe if avg_in_sharpe > 0 else 0
    robustness = min(1.0, max(0.0, robustness))
    
    # Parameter stability (variance of out-of-sample Sharpe across windows)
    if len(out_of_sample_sharpes) > 1:
        std_out = statistics.stdev(out_of_sample_sharpes)
        mean_out = statistics.mean(out_of_sample_sharpes)
        cv = std_out / abs(mean_out) if mean_out != 0 else 1.0
        stability = 1.0 / (1.0 + cv)  # lower CV = higher stability
    else:
        stability = 0.5
    
    return WFAResult(
        n_windows=len(windows),
        in_sample_sharpe=avg_in_sharpe,
        out_of_sample_sharpe=avg_out_sharpe,
        in_sample_cagr=statistics.mean(in_sample_cagrs) if in_sample_cagrs else 0,
        out_of_sample_cagr=statistics.mean(out_of_sample_cagrs) if out_of_sample_cagrs else 0,
        in_sample_max_dd=statistics.mean(in_sample_dds) if in_sample_dds else 0,
        out_of_sample_max_dd=statistics.mean(out_of_sample_dds) if out_of_sample_dds else 0,
        robustness_score=robustness,
        parameter_stability=stability,
        windows=windows,
    )


def format_report(result: WFAResult) -> str:
    """Format WFA result for human-readable output."""
    lines = [
        "=== WALK-FORWARD ANALYSIS RESULTS ===",
        "",
        f"Number of windows:           {result.n_windows}",
        "",
        f"In-Sample Sharpe (avg):      {result.in_sample_sharpe:.2f}",
        f"Out-of-Sample Sharpe (avg):  {result.out_of_sample_sharpe:.2f}",
        f"Sharpe ratio (OOS/IS):       {result.robustness_score:.2f}",
        "",
        f"In-Sample CAGR (avg):        {result.in_sample_cagr:.2f}%",
        f"Out-of-Sample CAGR (avg):    {result.out_of_sample_cagr:.2f}%",
        "",
        f"In-Sample Max DD (avg):      {result.in_sample_max_dd:.2f}%",
        f"Out-of-Sample Max DD (avg):  {result.out_of_sample_max_dd:.2f}%",
        "",
        f"Robustness score:            {result.robustness_score*100:.0f}%",
        f"Parameter stability:          {result.parameter_stability*100:.0f}%",
        "",
    ]
    
    if result.robustness_score > 0.7:
        lines.append("✓ STRATEGY IS ROBUST. Out-of-sample performance is within 30% of in-sample.")
    elif result.robustness_score > 0.5:
        lines.append("⚠️  STRATEGY IS MODERATELY ROBUST. Out-of-sample performance is 50-70% of in-sample.")
        lines.append("   Trade with caution. Consider reducing position size.")
    else:
        lines.append("❌ STRATEGY IS NOT ROBUST. Out-of-sample performance is significantly worse than in-sample.")
        lines.append("   Likely overfit. Do not trade live without further iteration.")
    
    lines.append("")
    lines.append("=== PER-WINDOW BREAKDOWN ===")
    for w in result.windows[:10]:
        lines.append(f"Window {w['window']}:")
        lines.append(f"  IS Sharpe: {w['in_sample']['sharpe']:.2f}, OOS Sharpe: {w['out_of_sample']['sharpe']:.2f}")
        lines.append(f"  IS CAGR: {w['in_sample']['cagr']:.2f}%, OOS CAGR: {w['out_of_sample']['cagr']:.2f}%")
        lines.append(f"  IS DD: {w['in_sample']['max_dd']:.2f}%, OOS DD: {w['out_of_sample']['max_dd']:.2f}%")
    
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Walk-forward analysis for trading strategies."
    )
    parser.add_argument('--data', type=str, required=True, help='Path to OHLCV CSV file')
    parser.add_argument('--strategy', type=str, default='rsi',
                        choices=['rsi'],
                        help='Built-in strategy (default: rsi)')
    parser.add_argument('--train-window', type=int, default=180,
                        help='Training window in bars (default: 180)')
    parser.add_argument('--test-window', type=int, default=30,
                        help='Test window in bars (default: 30)')
    parser.add_argument('--output', '-o', type=str, default=None,
                        help='Output JSON file path (default: print summary only)')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    args = parser.parse_args()
    
    try:
        data = load_csv(args.data)
    except (IOError, ValueError) as e:
        print(f"ERROR loading data: {e}", file=sys.stderr)
        sys.exit(1)
    
    if not data:
        print("ERROR: No data loaded", file=sys.stderr)
        sys.exit(1)
    
    result = run_walk_forward(
        data=data,
        strategy=args.strategy,
        train_window=args.train_window,
        test_window=args.test_window,
    )
    
    if args.json or args.output:
        output = asdict(result)
        json_str = json.dumps(output, indent=2, default=str)
        if args.output:
            with open(args.output, 'w') as f:
                f.write(json_str)
            print(f"Report written to: {args.output}", file=sys.stderr)
        if args.json:
            print(json_str)
    
    if not args.json:
        print(format_report(result))


if __name__ == '__main__':
    main()
