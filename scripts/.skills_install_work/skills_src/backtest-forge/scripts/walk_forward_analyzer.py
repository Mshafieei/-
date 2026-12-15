#!/usr/bin/env python3
"""
walk_forward_analyzer.py — Walk-Forward Analysis for Strategy Validation

Runs walk-forward analysis with configurable train/test windows and gap.
Produces per-fold results and aggregated robustness score.

Usage:
  from walk_forward_analyzer import run_walk_forward
  result = run_walk_forward(df, strategy_fn, param_optimizer, train_window=500, test_window=50)
"""
import numpy as np
import pandas as pd
from dataclasses import dataclass, asdict, field
from typing import List, Callable, Dict


@dataclass
class FoldResult:
    """Result of a single walk-forward fold."""
    fold: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    is_sharpe: float
    oos_sharpe: float
    is_cagr: float
    oos_cagr: float
    is_max_dd: float
    oos_max_dd: float
    is_trades: int
    oos_trades: int


@dataclass
class WFAResult:
    """Aggregated walk-forward results."""
    n_folds: int
    is_sharpe_mean: float
    is_sharpe_std: float
    oos_sharpe_mean: float
    oos_sharpe_std: float
    oos_cagr_mean: float
    robustness_score: float
    worst_oos_sharpe: float
    best_oos_sharpe: float
    folds: List[Dict] = field(default_factory=list)
    interpretation: str = ""
    recommendation: str = ""
    
    def to_dict(self) -> dict:
        return asdict(self)


def compute_simple_metrics(signals: pd.DataFrame, initial_capital: float = 10000) -> dict:
    """Compute simple metrics from signals DataFrame."""
    if 'close' not in signals.columns or len(signals) < 2:
        return {'sharpe': 0, 'cagr': 0, 'max_dd': 0, 'n_trades': 0}
    
    returns = signals['close'].pct_change().fillna(0)
    
    # Sharpe (annualized, assumes 1h bars = 8760/year)
    if returns.std() > 0:
        sharpe = returns.mean() / returns.std() * np.sqrt(8760)
    else:
        sharpe = 0
    
    # CAGR
    cumulative = (1 + returns).cumprod()
    final_equity = cumulative.iloc[-1] * initial_capital
    n_bars = len(signals)
    years = n_bars / 8760 if n_bars > 0 else 1
    
    if years > 0 and final_equity > 0:
        cagr = (final_equity / initial_capital) ** (1 / years) - 1
    else:
        cagr = 0
    
    # Max drawdown
    peak = cumulative.expanding().max()
    drawdown = (cumulative - peak) / peak
    max_dd = drawdown.min() if len(drawdown) > 0 else 0
    
    # Number of trades
    n_trades = 0
    if 'signal' in signals.columns:
        n_trades = (signals['signal'] != 0).sum()
    
    return {
        'sharpe': float(sharpe),
        'cagr': float(cagr * 100),
        'max_dd': float(max_dd * 100) if max_dd == max_dd else 0,
        'n_trades': int(n_trades),
    }


def run_walk_forward(
    df: pd.DataFrame,
    strategy_fn: Callable,
    param_optimizer: Callable,
    train_window: int = 500,
    test_window: int = 50,
    gap: int = 10,
    initial_capital: float = 10000,
) -> WFAResult:
    """Run walk-forward analysis.
    
    Args:
        df: OHLCV data
        strategy_fn: function(data, params) -> signals DataFrame
        param_optimizer: function(train_data) -> best_params dict
        train_window: number of bars for training
        test_window: number of bars for testing
        gap: bars between train and test (purge to prevent label leakage)
        initial_capital: starting capital
    
    Returns:
        WFAResult with all fold results and robustness score
    """
    n = len(df)
    n_folds = max(0, (n - train_window - gap) // test_window)
    
    fold_results = []
    
    for fold in range(n_folds):
        train_start = fold * test_window
        train_end = train_start + train_window
        test_start = train_end + gap
        test_end = test_start + test_window
        
        if test_end > n:
            break
        
        train_data = df.iloc[train_start:train_end]
        test_data = df.iloc[test_start:test_end]
        
        if len(train_data) < 50 or len(test_data) < 10:
            continue
        
        try:
            # Optimize parameters on training data
            best_params = param_optimizer(train_data)
            
            # Run strategy on train and test
            train_signals = strategy_fn(train_data, best_params)
            test_signals = strategy_fn(test_data, best_params)
            
            # Compute metrics
            is_metrics = compute_simple_metrics(train_signals, initial_capital)
            oos_metrics = compute_simple_metrics(test_signals, initial_capital)
            
            fold_result = FoldResult(
                fold=fold,
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                is_sharpe=is_metrics['sharpe'],
                oos_sharpe=oos_metrics['sharpe'],
                is_cagr=is_metrics['cagr'],
                oos_cagr=oos_metrics['cagr'],
                is_max_dd=is_metrics['max_dd'],
                oos_max_dd=oos_metrics['max_dd'],
                is_trades=is_metrics['n_trades'],
                oos_trades=oos_metrics['n_trades'],
            )
            
            fold_results.append(fold_result)
            
            print(f"  Fold {fold}: IS Sharpe={is_metrics['sharpe']:.2f}, "
                  f"OOS Sharpe={oos_metrics['sharpe']:.2f}", file=sys.stderr)
            
        except Exception as e:
            print(f"  Fold {fold} failed: {e}", file=sys.stderr)
            continue
    
    if not fold_results:
        return WFAResult(
            n_folds=0,
            is_sharpe_mean=0, is_sharpe_std=0,
            oos_sharpe_mean=0, oos_sharpe_std=0,
            oos_cagr_mean=0,
            robustness_score=0,
            worst_oos_sharpe=0, best_oos_sharpe=0,
            folds=[],
            interpretation="No folds completed — insufficient data",
            recommendation="Need more historical data",
        )
    
    # Aggregate
    is_sharpes = [r.is_sharpe for r in fold_results]
    oos_sharpes = [r.oos_sharpe for r in fold_results]
    oos_cagrs = [r.oos_cagr for r in fold_results]
    
    is_mean = np.mean(is_sharpes)
    oos_mean = np.mean(oos_sharpes)
    
    robustness = oos_mean / is_mean if is_mean > 0 else 0
    
    # Interpretation
    if robustness > 0.8:
        interpretation = "Highly robust — strategy generalizes well to unseen data"
        recommendation = "Safe to deploy"
    elif robustness > 0.5:
        interpretation = "Moderately robust — some overfit detected"
        recommendation = "Deploy with caution, monitor closely"
    elif robustness > 0.3:
        interpretation = "Weakly robust — significant overfit"
        recommendation = "Reduce size, consider redesign"
    else:
        interpretation = "Not robust — heavily overfit"
        recommendation = "Do not deploy"
    
    return WFAResult(
        n_folds=len(fold_results),
        is_sharpe_mean=float(is_mean),
        is_sharpe_std=float(np.std(is_sharpes)),
        oos_sharpe_mean=float(oos_mean),
        oos_sharpe_std=float(np.std(oos_sharpes)),
        oos_cagr_mean=float(np.mean(oos_cagrs)),
        robustness_score=float(robustness),
        worst_oos_sharpe=float(min(oos_sharpes)),
        best_oos_sharpe=float(max(oos_sharpes)),
        folds=[{
            'fold': r.fold,
            'is_sharpe': r.is_sharpe,
            'oos_sharpe': r.oos_sharpe,
            'is_cagr': r.is_cagr,
            'oos_cagr': r.oos_cagr,
            'is_max_dd': r.is_max_dd,
            'oos_max_dd': r.oos_max_dd,
            'is_trades': r.is_trades,
            'oos_trades': r.oos_trades,
        } for r in fold_results],
        interpretation=interpretation,
        recommendation=recommendation,
    )


import sys

if __name__ == '__main__':
    # Self-test with synthetic data
    np.random.seed(42)
    n = 2000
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
    })
    df.set_index('timestamp', inplace=True)
    
    # Simple strategy for testing
    def strategy_fn(data, params):
        result = data.copy()
        result['signal'] = 0
        # Simple RSI-like strategy
        returns = result['close'].pct_change()
        result.loc[returns < -0.01, 'signal'] = 1  # buy on big drop
        result.loc[returns > 0.01, 'signal'] = -1  # sell on big rise
        return result
    
    def param_optimizer(train_data):
        return {}  # no parameters to optimize
    
    result = run_walk_forward(
        df=df,
        strategy_fn=strategy_fn,
        param_optimizer=param_optimizer,
        train_window=500,
        test_window=100,
        gap=10,
    )
    
    print("\n=== WALK-FORWARD ANALYSIS ===")
    print(f"Folds: {result.n_folds}")
    print(f"IS Sharpe (mean): {result.is_sharpe_mean:.2f} ± {result.is_sharpe_std:.2f}")
    print(f"OOS Sharpe (mean): {result.oos_sharpe_mean:.2f} ± {result.oos_sharpe_std:.2f}")
    print(f"Robustness Score: {result.robustness_score:.2f}")
    print(f"Interpretation: {result.interpretation}")
    print(f"Recommendation: {result.recommendation}")
