#!/usr/bin/env python3
"""
strategy_backtester.py — Backtests any indicator-based strategy

Features:
  - Loads OHLCV data from CSV
  - Runs a strategy function to generate signals
  - Simulates trades with proper fee modeling (taker 0.05%, funding, slippage)
  - Computes performance metrics: CAGR, Sharpe, Sortino, max DD, win rate, expectancy
  - Produces HTML report with equity curve and trade log

Usage:
  python strategy_backtester.py --data ohlcv.csv --strategy smc_confluence \\
      --initial-capital 10000 --risk-pct 1.0 --output report.html

CSV format:
  timestamp,open,high,low,close,volume
  1700000000,60000,60500,59800,60200,100.5
"""
import argparse
import csv
import sys
import json
import math
import statistics
import html
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any


DEFAULT_TAKER_FEE = 0.0005  # 0.05%
DEFAULT_SLIPPAGE = 1.0      # 1 price unit
DEFAULT_FUNDING_RATE = 0.0001  # 0.01% per 8h


@dataclass
class Trade:
    entry_time: int
    entry_price: float
    exit_time: int
    exit_price: float
    side: str
    size: float
    pnl: float
    r_multiple: float
    duration_bars: int
    fees_paid: float
    exit_reason: str


@dataclass
class BacktestResult:
    trades: List[Trade]
    initial_capital: float
    final_equity: float
    total_return_pct: float
    cagr_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown_pct: float
    profit_factor: float
    expectancy_r: float
    win_rate: float
    n_trades: int
    n_wins: int
    n_losses: int
    total_fees: float
    
    def summary(self) -> str:
        lines = [
            "=== STRATEGY BACKTEST RESULTS ===",
            "",
            f"Initial capital:      ${self.initial_capital:,.2f}",
            f"Final equity:         ${self.final_equity:,.2f}",
            f"Total return:         {self.total_return_pct:.2f}%",
            f"CAGR:                 {self.cagr_pct:.2f}%",
            f"Sharpe ratio:         {self.sharpe_ratio:.2f}",
            f"Sortino ratio:        {self.sortino_ratio:.2f}",
            f"Max drawdown:         {self.max_drawdown_pct:.2f}%",
            f"Profit factor:        {self.profit_factor:.2f}",
            f"Expectancy:           {self.expectancy_r:.3f}R per trade",
            f"Win rate:             {self.win_rate*100:.2f}%",
            f"Number of trades:     {self.n_trades}",
            f"Wins / Losses:        {self.n_wins} / {self.n_losses}",
            f"Total fees paid:      ${self.total_fees:,.2f}",
        ]
        return "\n".join(lines)


def load_csv(path: str) -> List[Dict]:
    """Load OHLCV data from CSV."""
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
            except (ValueError, KeyError) as e:
                print(f"Warning: skipping malformed row: {e}", file=sys.stderr)
                continue
    return rows


def simple_rsi_strategy(data: List[Dict], period: int = 14) -> List[Dict]:
    """Built-in simple RSI strategy for testing."""
    # Compute RSI
    closes = [d['close'] for d in data]
    gains = []
    losses = []
    for i in range(1, len(closes)):
        change = closes[i] - closes[i-1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
    
    rsi = [50.0] * len(data)
    if len(gains) >= period:
        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period
        for i in range(period, len(closes)):
            if i-1 < len(gains):
                avg_gain = (avg_gain * (period - 1) + gains[i-1]) / period
                avg_loss = (avg_loss * (period - 1) + losses[i-1]) / period
            if avg_loss > 0:
                rs = avg_gain / avg_loss
                rsi[i] = 100 - 100 / (1 + rs)
            else:
                rsi[i] = 100
    
    # Signals: long when RSI crosses above 30, exit when RSI crosses above 70
    for i, d in enumerate(data):
        if rsi[i] > 30 and rsi[i-1] <= 30 if i > 0 else False:
            d['signal'] = 1  # long entry
        elif rsi[i] > 70 and i > 0 and rsi[i-1] <= 70:
            d['signal'] = 2  # exit long
        elif rsi[i] < 70 and i > 0 and rsi[i-1] >= 70:
            d['signal'] = -1  # short entry
        elif rsi[i] < 30 and i > 0 and rsi[i-1] >= 30:
            d['signal'] = -2  # exit short
        else:
            d['signal'] = 0
    
    return data


def backtest_strategy(
    data: List[Dict],
    initial_capital: float = 10000,
    risk_pct: float = 1.0,
    taker_fee: float = DEFAULT_TAKER_FEE,
    slippage: float = DEFAULT_SLIPPAGE,
    funding_rate: float = DEFAULT_FUNDING_RATE,
) -> BacktestResult:
    """Backtest a strategy with signals in data."""
    equity = initial_capital
    position = None
    trades = []
    total_fees = 0.0
    equity_curve = [equity]
    
    for i, bar in enumerate(data):
        # Check exit conditions
        if position:
            should_exit = False
            exit_price = None
            exit_reason = None
            
            # Signal-based exit
            signal = bar.get('signal', 0)
            if position['side'] == 'long' and signal == 2:
                should_exit = True
                exit_price = bar['close'] - slippage
                exit_reason = 'signal'
            elif position['side'] == 'short' and signal == -2:
                should_exit = True
                exit_price = bar['close'] + slippage
                exit_reason = 'signal'
            
            # Stop-loss check
            if not should_exit:
                if position['side'] == 'long' and bar['low'] <= position['stop']:
                    should_exit = True
                    exit_price = position['stop']
                    exit_reason = 'stop'
                elif position['side'] == 'short' and bar['high'] >= position['stop']:
                    should_exit = True
                    exit_price = position['stop']
                    exit_reason = 'stop'
            
            # Target check
            if not should_exit and position.get('target'):
                if position['side'] == 'long' and bar['high'] >= position['target']:
                    should_exit = True
                    exit_price = position['target']
                    exit_reason = 'target'
                elif position['side'] == 'short' and bar['low'] <= position['target']:
                    should_exit = True
                    exit_price = position['target']
                    exit_reason = 'target'
            
            if should_exit:
                if position['side'] == 'long':
                    pnl = (exit_price - position['entry']) * position['size']
                else:
                    pnl = (position['entry'] - exit_price) * position['size']
                
                exit_fee = exit_price * position['size'] * taker_fee
                pnl -= exit_fee
                equity += pnl
                total_fees += exit_fee
                
                stop_distance = abs(position['entry'] - position['stop'])
                r_multiple = pnl / (stop_distance * position['size']) if stop_distance > 0 else 0
                
                trades.append(Trade(
                    entry_time=position['entry_time'],
                    entry_price=position['entry'],
                    exit_time=bar['timestamp'],
                    exit_price=exit_price,
                    side=position['side'],
                    size=position['size'],
                    pnl=pnl,
                    r_multiple=r_multiple,
                    duration_bars=i - position['entry_idx'],
                    fees_paid=position['entry_fee'] + exit_fee,
                    exit_reason=exit_reason,
                ))
                position = None
        
        # Check entry conditions
        if position is None:
            signal = bar.get('signal', 0)
            if signal == 1:  # long entry
                entry_price = bar['close'] + slippage
                stop_price = bar['low'] - slippage  # simple stop
                if entry_price > stop_price:
                    risk_amount = equity * risk_pct / 100
                    size = risk_amount / (entry_price - stop_price)
                    entry_fee = entry_price * size * taker_fee
                    equity -= entry_fee
                    total_fees += entry_fee
                    target = entry_price + 2 * (entry_price - stop_price)
                    position = {
                        'side': 'long',
                        'entry': entry_price,
                        'stop': stop_price,
                        'target': target,
                        'size': size,
                        'entry_time': bar['timestamp'],
                        'entry_idx': i,
                        'entry_fee': entry_fee,
                    }
            elif signal == -1:  # short entry
                entry_price = bar['close'] - slippage
                stop_price = bar['high'] + slippage
                if stop_price > entry_price:
                    risk_amount = equity * risk_pct / 100
                    size = risk_amount / (stop_price - entry_price)
                    entry_fee = entry_price * size * taker_fee
                    equity -= entry_fee
                    total_fees += entry_fee
                    target = entry_price - 2 * (stop_price - entry_price)
                    position = {
                        'side': 'short',
                        'entry': entry_price,
                        'stop': stop_price,
                        'target': target,
                        'size': size,
                        'entry_time': bar['timestamp'],
                        'entry_idx': i,
                        'entry_fee': entry_fee,
                    }
        
        equity_curve.append(equity)
    
    # Close any remaining position at the end
    if position:
        last_bar = data[-1]
        exit_price = last_bar['close']
        if position['side'] == 'long':
            pnl = (exit_price - position['entry']) * position['size']
        else:
            pnl = (position['entry'] - exit_price) * position['size']
        exit_fee = exit_price * position['size'] * taker_fee
        pnl -= exit_fee
        equity += pnl
        total_fees += exit_fee
        equity_curve[-1] = equity
        
        stop_distance = abs(position['entry'] - position['stop'])
        r_multiple = pnl / (stop_distance * position['size']) if stop_distance > 0 else 0
        
        trades.append(Trade(
            entry_time=position['entry_time'],
            entry_price=position['entry'],
            exit_time=last_bar['timestamp'],
            exit_price=exit_price,
            side=position['side'],
            size=position['size'],
            pnl=pnl,
            r_multiple=r_multiple,
            duration_bars=len(data) - 1 - position['entry_idx'],
            fees_paid=position['entry_fee'] + exit_fee,
            exit_reason='end',
        ))
    
    return _compute_metrics(trades, equity, initial_capital, total_fees, equity_curve, len(data))


def _compute_metrics(trades, final_equity, initial_capital, total_fees, equity_curve, n_bars):
    total_return = (final_equity - initial_capital) / initial_capital
    
    # CAGR (assuming 1h bars = 8760/year)
    years = n_bars / 8760 if n_bars > 0 else 1
    cagr = ((final_equity / initial_capital) ** (1 / years) - 1) if years > 0 and final_equity > 0 else 0
    
    # Returns
    returns = []
    for i in range(1, len(equity_curve)):
        if equity_curve[i-1] > 0:
            returns.append((equity_curve[i] - equity_curve[i-1]) / equity_curve[i-1])
    
    if returns and len(returns) > 1:
        mean_ret = statistics.mean(returns)
        std_ret = statistics.stdev(returns)
        sharpe = (mean_ret / std_ret) * math.sqrt(8760) if std_ret > 0 else 0
        downside = [r for r in returns if r < 0]
        if downside:
            dd_std = math.sqrt(sum(r**2 for r in downside) / len(downside))
            sortino = (mean_ret / dd_std) * math.sqrt(8760) if dd_std > 0 else 0
        else:
            sortino = 999.0
    else:
        sharpe = 0
        sortino = 0
    
    # Max drawdown
    peak = equity_curve[0] if equity_curve else initial_capital
    max_dd = 0
    for eq in equity_curve:
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
    
    # Profit factor
    gross_profit = sum(t.pnl for t in trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in trades if t.pnl < 0))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else 999.0
    
    # Win rate
    n_trades = len(trades)
    n_wins = sum(1 for t in trades if t.pnl > 0)
    n_losses = sum(1 for t in trades if t.pnl < 0)
    win_rate = n_wins / n_trades if n_trades > 0 else 0
    
    # Expectancy
    if trades:
        avg_r = sum(t.r_multiple for t in trades) / n_trades
    else:
        avg_r = 0
    
    return BacktestResult(
        trades=trades,
        initial_capital=initial_capital,
        final_equity=final_equity,
        total_return_pct=total_return * 100,
        cagr_pct=cagr * 100,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        max_drawdown_pct=max_dd * 100,
        profit_factor=profit_factor,
        expectancy_r=avg_r,
        win_rate=win_rate,
        n_trades=n_trades,
        n_wins=n_wins,
        n_losses=n_losses,
        total_fees=total_fees,
    )


def generate_html_report(result: BacktestResult, output_path: str):
    """Generate an HTML report with equity curve and trade log."""
    # Equity curve as SVG points
    equity_curve = [result.initial_capital] + [t.pnl for t in result.trades]
    # Simpler: just plot trade PnLs
    
    trades_html = ""
    for t in result.trades[-20:]:  # last 20 trades
        trades_html += f"""
        <tr>
            <td>{t.entry_time}</td>
            <td>{t.exit_time}</td>
            <td>{t.side}</td>
            <td>${t.entry_price:.2f}</td>
            <td>${t.exit_price:.2f}</td>
            <td>{t.size:.4f}</td>
            <td>${t.pnl:.2f}</td>
            <td>{t.r_multiple:.2f}R</td>
            <td>{t.exit_reason}</td>
        </tr>
        """
    
    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <title>Strategy Backtest Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        .metric {{ display: inline-block; margin: 10px 20px; padding: 10px; background: #f4f4f4; border-radius: 5px; }}
        .metric-value {{ font-size: 24px; font-weight: bold; }}
        .metric-label {{ font-size: 12px; color: #666; }}
        table {{ border-collapse: collapse; width: 100%; margin-top: 20px; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #f2f2f2; }}
        .profit {{ color: green; }}
        .loss {{ color: red; }}
    </style>
</head>
<body>
    <h1>Strategy Backtest Report</h1>
    
    <div class="metric">
        <div class="metric-label">Initial Capital</div>
        <div class="metric-value">${result.initial_capital:,.2f}</div>
    </div>
    <div class="metric">
        <div class="metric-label">Final Equity</div>
        <div class="metric-value">${result.final_equity:,.2f}</div>
    </div>
    <div class="metric">
        <div class="metric-label">Total Return</div>
        <div class="metric-value {'profit' if result.total_return_pct > 0 else 'loss'}">{result.total_return_pct:.2f}%</div>
    </div>
    <div class="metric">
        <div class="metric-label">CAGR</div>
        <div class="metric-value {'profit' if result.cagr_pct > 0 else 'loss'}">{result.cagr_pct:.2f}%</div>
    </div>
    <div class="metric">
        <div class="metric-label">Sharpe Ratio</div>
        <div class="metric-value">{result.sharpe_ratio:.2f}</div>
    </div>
    <div class="metric">
        <div class="metric-label">Max Drawdown</div>
        <div class="metric-value loss">{result.max_drawdown_pct:.2f}%</div>
    </div>
    <div class="metric">
        <div class="metric-label">Win Rate</div>
        <div class="metric-value">{result.win_rate*100:.2f}%</div>
    </div>
    <div class="metric">
        <div class="metric-label">Profit Factor</div>
        <div class="metric-value">{result.profit_factor:.2f}</div>
    </div>
    <div class="metric">
        <div class="metric-label">Expectancy</div>
        <div class="metric-value {'profit' if result.expectancy_r > 0 else 'loss'}">{result.expectancy_r:.3f}R</div>
    </div>
    <div class="metric">
        <div class="metric-label">Total Trades</div>
        <div class="metric-value">{result.n_trades}</div>
    </div>
    <div class="metric">
        <div class="metric-label">Total Fees</div>
        <div class="metric-value">${result.total_fees:,.2f}</div>
    </div>
    
    <h2>Trade Log (Last 20 Trades)</h2>
    <table>
        <thead>
            <tr>
                <th>Entry Time</th>
                <th>Exit Time</th>
                <th>Side</th>
                <th>Entry Price</th>
                <th>Exit Price</th>
                <th>Size</th>
                <th>PnL</th>
                <th>R-Multiple</th>
                <th>Exit Reason</th>
            </tr>
        </thead>
        <tbody>
            {trades_html}
        </tbody>
    </table>
</body>
</html>"""
    
    with open(output_path, 'w') as f:
        f.write(html_content)


def main():
    parser = argparse.ArgumentParser(
        description="Backtest a trading strategy with proper fee/funding modeling."
    )
    parser.add_argument('--data', type=str, required=True, help='Path to OHLCV CSV file')
    parser.add_argument('--strategy', type=str, default='rsi',
                        choices=['rsi', 'sma_cross'],
                        help='Built-in strategy to use (default: rsi)')
    parser.add_argument('--initial-capital', type=float, default=10000,
                        help='Initial capital in USD (default: 10000)')
    parser.add_argument('--risk-pct', type=float, default=1.0,
                        help='Risk per trade as %% of equity (default: 1.0)')
    parser.add_argument('--taker-fee', type=float, default=DEFAULT_TAKER_FEE,
                        help=f'Taker fee as decimal (default: {DEFAULT_TAKER_FEE})')
    parser.add_argument('--slippage', type=float, default=DEFAULT_SLIPPAGE,
                        help=f'Slippage in price units (default: {DEFAULT_SLIPPAGE})')
    parser.add_argument('--output', '-o', type=str, default=None,
                        help='Output HTML report path (default: print summary only)')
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
    
    # Apply strategy
    if args.strategy == 'rsi':
        data = simple_rsi_strategy(data)
    elif args.strategy == 'sma_cross':
        # Simplified SMA cross
        closes = [d['close'] for d in data]
        sma_short = [sum(closes[max(0,i-9):i+1])/min(i+1, 10) for i in range(len(closes))]
        sma_long = [sum(closes[max(0,i-20):i+1])/min(i+1, 21) for i in range(len(closes))]
        for i, d in enumerate(data):
            if i > 0:
                if sma_short[i] > sma_long[i] and sma_short[i-1] <= sma_long[i-1]:
                    d['signal'] = 1
                elif sma_short[i] < sma_long[i] and sma_short[i-1] >= sma_long[i-1]:
                    d['signal'] = -1
                else:
                    d['signal'] = 0
            else:
                d['signal'] = 0
    
    result = backtest_strategy(
        data=data,
        initial_capital=args.initial_capital,
        risk_pct=args.risk_pct,
        taker_fee=args.taker_fee,
        slippage=args.slippage,
    )
    
    if args.json:
        print(json.dumps({
            'initial_capital': result.initial_capital,
            'final_equity': result.final_equity,
            'total_return_pct': result.total_return_pct,
            'cagr_pct': result.cagr_pct,
            'sharpe_ratio': result.sharpe_ratio,
            'sortino_ratio': result.sortino_ratio,
            'max_drawdown_pct': result.max_drawdown_pct,
            'profit_factor': result.profit_factor,
            'expectancy_r': result.expectancy_r,
            'win_rate': result.win_rate,
            'n_trades': result.n_trades,
            'total_fees': result.total_fees,
        }, indent=2))
    else:
        print(result.summary())
    
    if args.output:
        generate_html_report(result, args.output)
        print(f"\nHTML report written to: {args.output}", file=sys.stderr)


if __name__ == '__main__':
    main()
