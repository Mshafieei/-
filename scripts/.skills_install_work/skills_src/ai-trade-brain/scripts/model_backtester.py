#!/usr/bin/env python3
"""
model_backtester.py — Backtests a Trained Model's Decisions

Loads a trained model, runs it on historical data, simulates trades,
and produces a comprehensive performance report with regime-stratified metrics.

Usage:
  python model_backtester.py --data ohlcv.csv --model ./models/model_unknown.pkl \\
      --initial-capital 10000 --output report.html
"""
import argparse
import sys
import json
import pickle
import numpy as np
import pandas as pd
import math
import statistics
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional


@dataclass
class BacktestResult:
    initial_capital: float
    final_equity: float
    total_return_pct: float
    cagr_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown_pct: float
    win_rate: float
    expectancy_r: float
    profit_factor: float
    n_trades: int
    n_wins: int
    n_losses: int
    total_fees: float
    regime_performance: Dict[str, Dict]
    
    def summary(self) -> str:
        lines = [
            "=== MODEL BACKTEST RESULTS ===",
            "",
            f"Initial capital:      ${self.initial_capital:,.2f}",
            f"Final equity:         ${self.final_equity:,.2f}",
            f"Total return:         {self.total_return_pct:.2f}%",
            f"CAGR:                 {self.cagr_pct:.2f}%",
            f"Sharpe ratio:         {self.sharpe_ratio:.2f}",
            f"Sortino ratio:        {self.sortino_ratio:.2f}",
            f"Max drawdown:         {self.max_drawdown_pct:.2f}%",
            f"Win rate:             {self.win_rate*100:.2f}%",
            f"Expectancy:           {self.expectancy_r:.3f}R per trade",
            f"Profit factor:        {self.profit_factor:.2f}",
            f"Number of trades:     {self.n_trades}",
            f"Wins / Losses:        {self.n_wins} / {self.n_losses}",
            f"Total fees paid:      ${self.total_fees:,.2f}",
            "",
            "=== REGIME-STRATIFIED PERFORMANCE ===",
        ]
        
        for regime, metrics in self.regime_performance.items():
            lines.append(f"  {regime}:")
            lines.append(f"    Trades: {metrics.get('n_trades', 0)}")
            lines.append(f"    Win rate: {metrics.get('win_rate', 0)*100:.1f}%")
            lines.append(f"    Expectancy: {metrics.get('expectancy_r', 0):.3f}R")
            lines.append(f"    Sharpe: {metrics.get('sharpe', 0):.2f}")
        
        return "\n".join(lines)


def load_model(path: str):
    """Load trained model."""
    with open(path, 'rb') as f:
        return pickle.load(f)


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute features for backtesting."""
    features = pd.DataFrame(index=df.index)
    close = df['close']
    
    features['return_1bar'] = close.pct_change(1)
    features['return_5bar'] = close.pct_change(5)
    features['return_20bar'] = close.pct_change(20)
    
    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = -delta.where(delta < 0, 0).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    features['rsi'] = 100 - (100 / (1 + rs))
    
    # ATR
    tr = pd.concat([
        df['high'] - df['low'],
        (df['high'] - close.shift()).abs(),
        (df['low'] - close.shift()).abs()
    ], axis=1).max(axis=1)
    features['atr'] = tr.rolling(14).mean()
    
    # Volume
    features['vol_ratio'] = df['volume'] / df['volume'].rolling(20).mean()
    
    # EMAs
    features['ema_20'] = close.rolling(20).mean()
    features['ema_50'] = close.rolling(50).mean()
    features['ema_bullish'] = (features['ema_20'] > features['ema_50']).astype(int)
    
    return features


def detect_regime_simple(returns: pd.Series, window: int = 100) -> pd.Series:
    """Simple regime detection without HMM."""
    rolling_mean = returns.rolling(window).mean()
    rolling_std = returns.rolling(window).std()
    
    regime = pd.Series('unknown', index=returns.index)
    
    regime[rolling_mean > rolling_std] = 'trending_up'
    regime[rolling_mean < -rolling_std] = 'trending_down'
    regime[(rolling_mean.abs() <= rolling_std) & (rolling_std < rolling_std.median())] = 'range_bound'
    regime[rolling_std > rolling_std.quantile(0.8)] = 'volatile'
    
    return regime


def backtest_model(model, df: pd.DataFrame, features: pd.DataFrame,
                   initial_capital: float = 10000, risk_pct: float = 1.0,
                   taker_fee: float = 0.0005, slippage: float = 1.0) -> BacktestResult:
    """Backtest a trained model."""
    
    # Detect regime (simple)
    returns = df['close'].pct_change()
    regime = detect_regime_simple(returns)
    
    # Align features with model's expected input
    # (In production, would use the same feature engineering as training)
    
    # Get model predictions
    # Drop NaN rows
    mask = ~features.isna().any(axis=1)
    X = features[mask]
    
    try:
        # Try to predict
        if hasattr(model, 'predict_proba'):
            probs = model.predict_proba(X)
            preds = np.argmax(probs, axis=1)
            pred_probs = np.max(probs, axis=1)
        else:
            preds = model.predict(X)
            pred_probs = np.ones(len(preds))
    except Exception as e:
        print(f"ERROR during prediction: {e}", file=sys.stderr)
        return None
    
    # Simulate trades
    equity = initial_capital
    position = None
    trades = []
    equity_curve = [equity]
    total_fees = 0
    
    # Map predictions to actions
    # 0 = WAIT, 1 = LONG, 2 = SHORT
    
    for i, (idx, pred, prob) in enumerate(zip(X.index, preds, pred_probs)):
        bar = df.loc[idx]
        
        # Check exit on open position
        if position:
            should_exit = False
            exit_price = None
            exit_reason = None
            
            # Stop loss
            if position['side'] == 'long' and bar['low'] <= position['stop']:
                should_exit = True
                exit_price = position['stop']
                exit_reason = 'stop'
            elif position['side'] == 'short' and bar['high'] >= position['stop']:
                should_exit = True
                exit_price = position['stop']
                exit_reason = 'stop'
            
            # Target
            if not should_exit and position.get('target'):
                if position['side'] == 'long' and bar['high'] >= position['target']:
                    should_exit = True
                    exit_price = position['target']
                    exit_reason = 'target'
                elif position['side'] == 'short' and bar['low'] <= position['target']:
                    should_exit = True
                    exit_price = position['target']
                    exit_reason = 'target'
            
            # Wait signal (exit on opposite signal)
            if not should_exit:
                if position['side'] == 'long' and pred == 2:
                    should_exit = True
                    exit_price = bar['close']
                    exit_reason = 'signal'
                elif position['side'] == 'short' and pred == 1:
                    should_exit = True
                    exit_price = bar['close']
                    exit_reason = 'signal'
            
            if should_exit:
                if position['side'] == 'long':
                    pnl = (exit_price - position['entry']) * position['size']
                else:
                    pnl = (position['entry'] - exit_price) * position['size']
                
                exit_fee = exit_price * position['size'] * taker_fee
                pnl -= exit_fee
                equity += pnl
                total_fees += exit_fee
                
                stop_dist = abs(position['entry'] - position['stop'])
                r_mult = pnl / (stop_dist * position['size']) if stop_dist > 0 else 0
                
                trades.append({
                    'entry_time': position['entry_time'],
                    'exit_time': idx,
                    'side': position['side'],
                    'entry_price': position['entry'],
                    'exit_price': exit_price,
                    'size': position['size'],
                    'pnl': pnl,
                    'r_multiple': r_mult,
                    'exit_reason': exit_reason,
                    'regime': position.get('regime', 'unknown'),
                })
                position = None
        
        # Check entry
        if position is None and prob > 0.55:
            atr = features.loc[idx, 'atr'] if 'atr' in features.columns else bar['close'] * 0.01
            
            if pred == 1:  # LONG
                entry = bar['close'] + slippage
                stop = entry - 1.5 * atr
                if entry > stop:
                    risk_amount = equity * risk_pct / 100
                    size = risk_amount / (entry - stop)
                    entry_fee = entry * size * taker_fee
                    equity -= entry_fee
                    total_fees += entry_fee
                    position = {
                        'side': 'long',
                        'entry': entry,
                        'stop': stop,
                        'target': entry + 2 * (entry - stop),
                        'size': size,
                        'entry_time': idx,
                        'regime': regime.loc[idx] if idx in regime.index else 'unknown',
                    }
            
            elif pred == 2:  # SHORT
                entry = bar['close'] - slippage
                stop = entry + 1.5 * atr
                if stop > entry:
                    risk_amount = equity * risk_pct / 100
                    size = risk_amount / (stop - entry)
                    entry_fee = entry * size * taker_fee
                    equity -= entry_fee
                    total_fees += entry_fee
                    position = {
                        'side': 'short',
                        'entry': entry,
                        'stop': stop,
                        'target': entry - 2 * (stop - entry),
                        'size': size,
                        'entry_time': idx,
                        'regime': regime.loc[idx] if idx in regime.index else 'unknown',
                    }
        
        equity_curve.append(equity)
    
    # Close remaining position
    if position:
        last_bar = df.iloc[-1]
        exit_price = last_bar['close']
        if position['side'] == 'long':
            pnl = (exit_price - position['entry']) * position['size']
        else:
            pnl = (position['entry'] - exit_price) * position['size']
        exit_fee = exit_price * position['size'] * taker_fee
        pnl -= exit_fee
        equity += pnl
        total_fees += exit_fee
        
        trades.append({
            'entry_time': position['entry_time'],
            'exit_time': df.index[-1],
            'side': position['side'],
            'entry_price': position['entry'],
            'exit_price': exit_price,
            'size': position['size'],
            'pnl': pnl,
            'r_multiple': pnl / (abs(position['entry'] - position['stop']) * position['size']),
            'exit_reason': 'end',
            'regime': position.get('regime', 'unknown'),
        })
    
    # Compute metrics
    return _compute_metrics(trades, equity, initial_capital, total_fees, equity_curve, df, regime)


def _compute_metrics(trades, final_equity, initial_capital, total_fees, equity_curve, df, regime):
    total_return = (final_equity - initial_capital) / initial_capital
    
    n_bars = len(df)
    years = n_bars / 8760 if n_bars > 0 else 1
    cagr = ((final_equity / initial_capital) ** (1 / years) - 1) * 100 if years > 0 and final_equity > 0 else 0
    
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
    
    peak = equity_curve[0] if equity_curve else initial_capital
    max_dd = 0
    for eq in equity_curve:
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
    
    n_trades = len(trades)
    n_wins = sum(1 for t in trades if t['pnl'] > 0)
    n_losses = sum(1 for t in trades if t['pnl'] < 0)
    win_rate = n_wins / n_trades if n_trades > 0 else 0
    
    gross_profit = sum(t['pnl'] for t in trades if t['pnl'] > 0)
    gross_loss = abs(sum(t['pnl'] for t in trades if t['pnl'] < 0))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else 999.0
    
    avg_r = sum(t['r_multiple'] for t in trades) / n_trades if n_trades > 0 else 0
    
    # Regime-stratified metrics
    regime_perf = {}
    for r_name in set(t['regime'] for t in trades):
        r_trades = [t for t in trades if t['regime'] == r_name]
        if r_trades:
            r_wins = sum(1 for t in r_trades if t['pnl'] > 0)
            r_pnls = [t['pnl'] for t in r_trades]
            r_rs = [t['r_multiple'] for t in r_trades]
            
            regime_perf[r_name] = {
                'n_trades': len(r_trades),
                'win_rate': r_wins / len(r_trades),
                'expectancy_r': sum(r_rs) / len(r_rs),
                'total_pnl': sum(r_pnls),
                'sharpe': (statistics.mean(r_pnls) / statistics.stdev(r_pnls)) if len(r_pnls) > 1 and statistics.stdev(r_pnls) > 0 else 0,
            }
    
    return BacktestResult(
        initial_capital=initial_capital,
        final_equity=final_equity,
        total_return_pct=total_return * 100,
        cagr_pct=cagr,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        max_drawdown_pct=max_dd * 100,
        win_rate=win_rate,
        expectancy_r=avg_r,
        profit_factor=profit_factor,
        n_trades=n_trades,
        n_wins=n_wins,
        n_losses=n_losses,
        total_fees=total_fees,
        regime_performance=regime_perf,
    )


def generate_html_report(result: BacktestResult, output_path: str):
    """Generate HTML report."""
    regime_rows = ""
    for regime, metrics in result.regime_performance.items():
        regime_rows += f"""
        <tr>
            <td>{regime}</td>
            <td>{metrics['n_trades']}</td>
            <td>{metrics['win_rate']*100:.1f}%</td>
            <td>{metrics['expectancy_r']:.3f}R</td>
            <td>{metrics['sharpe']:.2f}</td>
            <td>${metrics['total_pnl']:.2f}</td>
        </tr>
        """
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Model Backtest Report</title>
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
    <h1>Model Backtest Report</h1>
    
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
        <div class="metric-label">Expectancy</div>
        <div class="metric-value {'profit' if result.expectancy_r > 0 else 'loss'}">{result.expectancy_r:.3f}R</div>
    </div>
    <div class="metric">
        <div class="metric-label">Profit Factor</div>
        <div class="metric-value">{result.profit_factor:.2f}</div>
    </div>
    <div class="metric">
        <div class="metric-label">Total Trades</div>
        <div class="metric-value">{result.n_trades}</div>
    </div>
    <div class="metric">
        <div class="metric-label">Total Fees</div>
        <div class="metric-value">${result.total_fees:,.2f}</div>
    </div>
    
    <h2>Regime-Stratified Performance</h2>
    <table>
        <thead>
            <tr>
                <th>Regime</th>
                <th>Trades</th>
                <th>Win Rate</th>
                <th>Expectancy</th>
                <th>Sharpe</th>
                <th>Total PnL</th>
            </tr>
        </thead>
        <tbody>
            {regime_rows}
        </tbody>
    </table>
</body>
</html>"""
    
    with open(output_path, 'w') as f:
        f.write(html)


def main():
    parser = argparse.ArgumentParser(description="Backtest a trained model")
    parser.add_argument('--data', type=str, required=True, help='Path to OHLCV CSV')
    parser.add_argument('--model', type=str, required=True, help='Path to trained model .pkl')
    parser.add_argument('--initial-capital', type=float, default=10000)
    parser.add_argument('--risk-pct', type=float, default=1.0)
    parser.add_argument('--output', '-o', type=str, default=None, help='Output HTML report')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    # Load data
    df = pd.read_csv(args.data)
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
        df.set_index('timestamp', inplace=True)
    
    print(f"Loaded {len(df)} bars", file=sys.stderr)
    
    # Load model
    print("Loading model...", file=sys.stderr)
    model = load_model(args.model)
    
    # Compute features
    print("Computing features...", file=sys.stderr)
    features = compute_features(df)
    
    # Run backtest
    print("Running backtest...", file=sys.stderr)
    result = backtest_model(model, df, features, args.initial_capital, args.risk_pct)
    
    if result is None:
        print("ERROR: Backtest failed", file=sys.stderr)
        sys.exit(1)
    
    # Output
    if args.json:
        print(json.dumps(asdict(result), indent=2, default=str))
    else:
        print(result.summary())
    
    if args.output:
        generate_html_report(result, args.output)
        print(f"\nHTML report written to: {args.output}", file=sys.stderr)


if __name__ == '__main__':
    main()
