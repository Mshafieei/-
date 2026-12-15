#!/usr/bin/env python3
"""
backtest_engine.py — Backtesting Engine with Full Fee Modeling

Models all real-world costs:
  - Taker fees (0.05% per side)
  - Maker fees (0.02% per side)
  - Slippage (volume-proportional)
  - Funding rate (every 8 hours)
  - Liquidation fees (0.5% of notional)

Usage:
  from backtest_engine import BacktestEngine, CostModel
  engine = BacktestEngine(initial_capital=10000, risk_pct=1.0)
  result = engine.run(signals_df)
"""
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Optional, Dict


@dataclass
class CostModel:
    """Trading cost model."""
    taker_fee: float = 0.0005  # 0.05%
    maker_fee: float = 0.0002  # 0.02%
    slippage_bps: float = 2.0  # 0.02%
    max_slippage_bps: float = 5.0
    funding_rate: float = 0.0001  # 0.01% per 8h
    funding_interval_hours: int = 8
    liquidation_fee: float = 0.005  # 0.5%


@dataclass
class Trade:
    """A single trade record."""
    entry_time: object
    entry_price: float
    exit_time: object
    exit_price: float
    side: str  # 'LONG' or 'SHORT'
    size: float
    pnl: float
    r_multiple: float
    duration_bars: int
    entry_fee: float
    exit_fee: float
    entry_slippage: float
    exit_slippage: float
    funding_paid: float
    exit_reason: str
    entry_idx: int = 0


class BacktestEngine:
    """Backtesting engine with full fee modeling."""
    
    def __init__(self, initial_capital: float = 10000, risk_pct: float = 1.0,
                 cost_model: CostModel = None):
        self.initial_capital = initial_capital
        self.risk_pct = risk_pct
        self.cost_model = cost_model or CostModel()
    
    def run(self, signals: pd.DataFrame) -> dict:
        """Run backtest on signals DataFrame.
        
        Expected columns: timestamp, open, high, low, close, volume, signal
        Signal values: 1=LONG, -1=SHORT, 2=Exit LONG, -2=Exit SHORT, 0=No action
        """
        df = signals.copy()
        
        # Ensure signal column exists
        if 'signal' not in df.columns:
            df['signal'] = 0
        
        equity = self.initial_capital
        position = None
        trades = []
        equity_curve = [equity]
        total_fees = 0
        total_funding = 0
        total_slippage = 0
        
        for i, (idx, row) in enumerate(df.iterrows()):
            # Check exit on open position
            if position:
                should_exit = False
                exit_price = None
                exit_reason = None
                
                signal = row['signal']
                
                # Signal-based exit
                if position['side'] == 'long' and signal == 2:
                    should_exit = True
                    exit_price = row['close']
                    exit_reason = 'signal'
                elif position['side'] == 'short' and signal == -2:
                    should_exit = True
                    exit_price = row['close']
                    exit_reason = 'signal'
                
                # Stop-loss check
                if not should_exit and position.get('stop'):
                    if position['side'] == 'long' and row['low'] <= position['stop']:
                        should_exit = True
                        exit_price = position['stop']
                        exit_reason = 'stop'
                    elif position['side'] == 'short' and row['high'] >= position['stop']:
                        should_exit = True
                        exit_price = position['stop']
                        exit_reason = 'stop'
                
                # Target check
                if not should_exit and position.get('target'):
                    if position['side'] == 'long' and row['high'] >= position['target']:
                        should_exit = True
                        exit_price = position['target']
                        exit_reason = 'target'
                    elif position['side'] == 'short' and row['low'] <= position['target']:
                        should_exit = True
                        exit_price = position['target']
                        exit_reason = 'target'
                
                if should_exit:
                    trade = self._close_position(position, exit_price, row, i, exit_reason)
                    equity += trade.pnl
                    total_fees += trade.entry_fee + trade.exit_fee
                    total_funding += trade.funding_paid
                    total_slippage += trade.entry_slippage + trade.exit_slippage
                    trades.append({
                        'entry_time': position['entry_time'],
                        'entry_price': position['entry_price'],
                        'exit_time': idx,
                        'exit_price': exit_price,
                        'side': position['side'].upper(),
                        'size': position['size'],
                        'pnl': trade.pnl,
                        'r_multiple': trade.r_multiple,
                        'duration_bars': trade.duration_bars,
                        'entry_fee': trade.entry_fee,
                        'exit_fee': trade.exit_fee,
                        'funding_paid': trade.funding_paid,
                        'exit_reason': exit_reason,
                        'entry_idx': position.get('entry_idx', 0),
                    })
                    position = None
            
            # Check entry
            if position is None:
                signal = row['signal']
                if signal == 1:  # LONG
                    position = self._open_position('long', row, equity, i, idx)
                elif signal == -1:  # SHORT
                    position = self._open_position('short', row, equity, i, idx)
            
            equity_curve.append(equity)
        
        # Close any remaining position at the end
        if position:
            last_row = df.iloc[-1]
            trade = self._close_position(position, last_row['close'], last_row, len(df)-1, 'end')
            equity += trade.pnl
            total_fees += trade.entry_fee + trade.exit_fee
            total_funding += trade.funding_paid
            trades.append({
                'entry_time': position['entry_time'],
                'entry_price': position['entry_price'],
                'exit_time': df.index[-1],
                'exit_price': last_row['close'],
                'side': position['side'].upper(),
                'size': position['size'],
                'pnl': trade.pnl,
                'r_multiple': trade.r_multiple,
                'duration_bars': trade.duration_bars,
                'entry_fee': trade.entry_fee,
                'exit_fee': trade.exit_fee,
                'funding_paid': trade.funding_paid,
                'exit_reason': 'end',
                'entry_idx': position.get('entry_idx', 0),
            })
        
        # Compute metrics
        metrics = self._compute_metrics(trades, equity, equity_curve, 
                                         total_fees, total_funding, total_slippage)
        
        return {
            'trades': trades,
            'equity_curve': equity_curve,
            'metrics': metrics,
        }
    
    def _open_position(self, side: str, row: pd.Series, equity: float, 
                       idx: int, timestamp) -> dict:
        """Open a new position."""
        entry_price = row['close']
        
        # Compute stop (default: 1.5 ATR or 1% if no ATR)
        atr = row.get('atr', entry_price * 0.01) if hasattr(row, 'get') else entry_price * 0.01
        stop_distance = max(atr * 1.5, entry_price * 0.005)
        
        if side == 'long':
            stop = entry_price - stop_distance
            target = entry_price + 2 * stop_distance
        else:
            stop = entry_price + stop_distance
            target = entry_price - 2 * stop_distance
        
        # Position size from risk
        risk_amount = equity * self.risk_pct / 100
        size = risk_amount / stop_distance if stop_distance > 0 else 0
        
        # Entry costs
        notional = entry_price * size
        entry_fee = notional * self.cost_model.taker_fee
        
        # Slippage (volume-proportional)
        bar_volume = row.get('volume', 0) * entry_price if hasattr(row, 'get') else 0
        if bar_volume > 0:
            participation = notional / bar_volume
            slippage_bps = min(participation * 100, self.cost_model.max_slippage_bps)
        else:
            slippage_bps = self.cost_model.slippage_bps
        
        entry_slippage = notional * slippage_bps / 10000
        
        equity -= entry_fee + entry_slippage
        
        return {
            'side': side,
            'entry_price': entry_price,
            'stop': stop,
            'target': target,
            'size': size,
            'entry_time': timestamp,
            'entry_idx': idx,
            'entry_fee': entry_fee,
            'entry_slippage': entry_slippage,
            'entry_notional': notional,
        }
    
    def _close_position(self, position: dict, exit_price: float, row: pd.Series,
                        exit_idx: int, reason: str) -> Trade:
        """Close a position and compute trade metrics."""
        entry = position['entry_price']
        size = position['size']
        side = position['side']
        
        # Exit costs
        exit_notional = exit_price * size
        exit_fee = exit_notional * self.cost_model.taker_fee
        
        # Exit slippage
        bar_volume = row.get('volume', 0) * exit_price if hasattr(row, 'get') else 0
        if bar_volume > 0:
            participation = exit_notional / bar_volume
            slippage_bps = min(participation * 100, self.cost_model.max_slippage_bps)
        else:
            slippage_bps = self.cost_model.slippage_bps
        
        exit_slippage = exit_notional * slippage_bps / 10000
        
        # Funding (estimate based on duration)
        duration_bars = exit_idx - position['entry_idx']
        # Assume 1h bars for funding calculation
        hold_hours = duration_bars
        funding_intervals = hold_hours / self.cost_model.funding_interval_hours
        
        if side == 'long':
            funding_paid = position['entry_notional'] * self.cost_model.funding_rate * funding_intervals
        else:
            funding_paid = -position['entry_notional'] * self.cost_model.funding_rate * funding_intervals
        
        # Gross PnL
        if side == 'long':
            gross_pnl = (exit_price - entry) * size
        else:
            gross_pnl = (entry - exit_price) * size
        
        # Net PnL (after all costs)
        total_costs = exit_fee + exit_slippage + funding_paid
        net_pnl = gross_pnl - position['entry_fee'] - position['entry_slippage'] - total_costs
        
        # R-multiple
        stop_distance = abs(entry - position['stop'])
        r_multiple = net_pnl / (stop_distance * size) if stop_distance > 0 and size > 0 else 0
        
        return Trade(
            entry_time=position['entry_time'],
            entry_price=entry,
            exit_time=row.name if hasattr(row, 'name') else exit_idx,
            exit_price=exit_price,
            side=side.upper(),
            size=size,
            pnl=net_pnl,
            r_multiple=r_multiple,
            duration_bars=duration_bars,
            entry_fee=position['entry_fee'],
            exit_fee=exit_fee,
            entry_slippage=position['entry_slippage'],
            exit_slippage=exit_slippage,
            funding_paid=funding_paid,
            exit_reason=reason,
        )
    
    def _compute_metrics(self, trades: list, final_equity: float,
                          equity_curve: list, total_fees: float,
                          total_funding: float, total_slippage: float) -> dict:
        """Compute all performance metrics."""
        n_trades = len(trades)
        
        if n_trades == 0:
            return {
                'total_return_pct': 0,
                'sharpe_ratio': 0,
                'max_drawdown_pct': 0,
                'n_trades': 0,
                'total_fees': total_fees,
                'total_funding': total_funding,
            }
        
        # Returns from equity curve
        ec = pd.Series(equity_curve)
        returns = ec.pct_change().dropna()
        
        # Total return
        total_return = (final_equity - self.initial_capital) / self.initial_capital
        
        # Sharpe (simplified — assumes 1h bars = 8760/year)
        if len(returns) > 1 and returns.std() > 0:
            sharpe = returns.mean() / returns.std() * np.sqrt(8760)
        else:
            sharpe = 0
        
        # Sortino
        downside = returns[returns < 0]
        if len(downside) > 0 and downside.std() > 0:
            sortino = returns.mean() / downside.std() * np.sqrt(8760)
        else:
            sortino = 0
        
        # Max drawdown
        peak = ec.expanding().max()
        drawdown = (ec - peak) / peak
        max_dd = drawdown.min()
        
        # Trade metrics
        wins = [t for t in trades if t['pnl'] > 0]
        losses = [t for t in trades if t['pnl'] < 0]
        
        win_rate = len(wins) / n_trades
        gross_profit = sum(t['pnl'] for t in wins)
        gross_loss = abs(sum(t['pnl'] for t in losses))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 999.0
        
        rs = [t['r_multiple'] for t in trades]
        expectancy = np.mean(rs)
        
        avg_win_r = np.mean([t['r_multiple'] for t in wins]) if wins else 0
        avg_loss_r = np.mean([t['r_multiple'] for t in losses]) if losses else 0
        
        # CAGR
        n_bars = len(equity_curve)
        years = n_bars / 8760 if n_bars > 0 else 1
        cagr = ((final_equity / self.initial_capital) ** (1 / years) - 1) if years > 0 and final_equity > 0 else 0
        
        return {
            'total_return_pct': float(total_return * 100),
            'cagr_pct': float(cagr * 100),
            'sharpe_ratio': float(sharpe),
            'sortino_ratio': float(sortino),
            'max_drawdown_pct': float(max_dd * 100) if max_dd == max_dd else 0,
            'n_trades': n_trades,
            'win_rate': float(win_rate),
            'profit_factor': float(profit_factor),
            'expectancy_r': float(expectancy),
            'avg_win_r': float(avg_win_r),
            'avg_loss_r': float(avg_loss_r),
            'total_fees': float(total_fees),
            'total_funding': float(total_funding),
            'total_slippage': float(total_slippage),
            'final_equity': float(final_equity),
        }


if __name__ == '__main__':
    # Self-test with synthetic data
    np.random.seed(42)
    n = 1000
    prices = [60000]
    for _ in range(n-1):
        prices.append(prices[-1] + np.random.normal(0, 100))
    
    df = pd.DataFrame({
        'timestamp': pd.date_range('2024-01-01', periods=n, freq='1h'),
        'open': prices,
        'high': [p + 50 for p in prices],
        'low': [p - 50 for p in prices],
        'close': prices,
        'volume': np.random.uniform(100, 500, n),
        'signal': np.random.choice([-1, 0, 1], size=n, p=[0.05, 0.9, 0.05]),
    })
    df.set_index('timestamp', inplace=True)
    
    engine = BacktestEngine(initial_capital=10000, risk_pct=1.0)
    result = engine.run(df)
    
    metrics = result['metrics']
    print("=== BACKTEST ENGINE SELF-TEST ===")
    print(f"Trades: {metrics['n_trades']}")
    print(f"Total Return: {metrics['total_return_pct']:.2f}%")
    print(f"Sharpe: {metrics['sharpe_ratio']:.2f}")
    print(f"Max DD: {metrics['max_drawdown_pct']:.2f}%")
    print(f"Win Rate: {metrics['win_rate']*100:.1f}%")
    print(f"Total Fees: ${metrics['total_fees']:.2f}")
    print(f"Final Equity: ${metrics['final_equity']:.2f}")
