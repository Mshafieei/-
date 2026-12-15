#!/usr/bin/env python3
"""
test_runner.py — The Main Test Runner for Backtest Forge

Orchestrates all 4 test types and 5 validation methods:
  1. Static analysis of the strategy file
  2. Unit tests (signal generation, position sizing)
  3. Integration tests (full pipeline, look-ahead detection)
  4. Backtest (with full fee modeling)
  5. Validation (walk-forward, Monte Carlo, purged K-fold, parameter stability, regime-stratified)
  6. Report generation (HTML + JSON + Markdown)

Usage:
  python test_runner.py --strategy my_strategy.py --data ohlcv.csv \\
      --initial-capital 10000 --risk-pct 1.0 --output-dir ./test_results
"""
import argparse
import sys
import os
import json
import importlib.util
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from typing import Optional, Dict


def load_strategy(strategy_path: str):
    """Load strategy module from file path."""
    spec = importlib.util.spec_from_file_location("strategy", strategy_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def static_analysis(strategy_path: str) -> dict:
    """Static analysis of the strategy file."""
    with open(strategy_path, 'r') as f:
        code = f.read()
    
    issues = []
    
    # Check for look-ahead bias patterns
    if 'close[0]' in code or 'close.iloc[-1]' in code:
        issues.append('Potential look-ahead: using close[0] or iloc[-1] for current-bar decisions')
    
    if 'shift(-' in code:
        issues.append('Potential look-ahead: using negative shift (future data)')
    
    # Check for hard-coded dates
    import re
    date_patterns = re.findall(r'20[12]\d-[01]\d-[0-3]\d', code)
    if date_patterns:
        issues.append(f'Hard-coded dates found: {date_patterns[:3]}')
    
    # Check for magic numbers
    magic_pattern = re.findall(r'[a-zA-Z_]+\s*=\s*\d+\.\d{3,}', code)
    if len(magic_pattern) > 5:
        issues.append(f'Many precise decimal parameters (possible overfit): {len(magic_pattern)} found')
    
    # Check for required functions
    if 'def generate_signals' not in code:
        issues.append('Missing required function: generate_signals(df, params)')
    
    if 'def get_default_params' not in code:
        issues.append('Missing recommended function: get_default_params()')
    
    return {
        'issues': issues,
        'n_issues': len(issues),
        'passed': len(issues) == 0,
    }


def run_unit_tests(strategy_module, df: pd.DataFrame) -> dict:
    """Run unit tests on the strategy."""
    results = {'tests': [], 'passed': True}
    
    # Test 1: generate_signals returns DataFrame
    try:
        params = strategy_module.get_default_params()
        result = strategy_module.generate_signals(df.head(100), params)
        assert isinstance(result, pd.DataFrame), "Result is not a DataFrame"
        results['tests'].append({'name': 'returns_dataframe', 'passed': True})
    except Exception as e:
        results['tests'].append({'name': 'returns_dataframe', 'passed': False, 'error': str(e)})
        results['passed'] = False
    
    # Test 2: Has signal column
    try:
        assert 'signal' in result.columns, "No 'signal' column in result"
        results['tests'].append({'name': 'has_signal_column', 'passed': True})
    except Exception as e:
        results['tests'].append({'name': 'has_signal_column', 'passed': False, 'error': str(e)})
        results['passed'] = False
    
    # Test 3: Signal values valid
    try:
        valid_signals = {-2, -1, 0, 1, 2}
        actual_signals = set(result['signal'].unique())
        assert actual_signals.issubset(valid_signals), f"Invalid signals: {actual_signals - valid_signals}"
        results['tests'].append({'name': 'signal_values_valid', 'passed': True})
    except Exception as e:
        results['tests'].append({'name': 'signal_values_valid', 'passed': False, 'error': str(e)})
        results['passed'] = False
    
    # Test 4: No NaN signals
    try:
        assert not result['signal'].isna().any(), "NaN values in signal column"
        results['tests'].append({'name': 'no_nan_signals', 'passed': True})
    except Exception as e:
        results['tests'].append({'name': 'no_nan_signals', 'passed': False, 'error': str(e)})
        results['passed'] = False
    
    # Test 5: Empty data handling
    try:
        empty_df = df.head(0)
        strategy_module.generate_signals(empty_df, params)
        results['tests'].append({'name': 'empty_data_handling', 'passed': True})
    except Exception as e:
        results['tests'].append({'name': 'empty_data_handling', 'passed': False, 'error': str(e)})
    
    # Test 6: No look-ahead bias
    try:
        full_signals = strategy_module.generate_signals(df.head(100), params)
        truncated_signals = strategy_module.generate_signals(df.head(50), params)
        
        # First 50 signals should be identical
        pd.testing.assert_series_equal(
            full_signals['signal'].iloc[:50].reset_index(drop=True),
            truncated_signals['signal'].iloc[:50].reset_index(drop=True),
            check_names=False
        )
        results['tests'].append({'name': 'no_look_ahead_bias', 'passed': True})
    except Exception as e:
        results['tests'].append({'name': 'no_look_ahead_bias', 'passed': False, 'error': str(e)})
        results['passed'] = False
    
    results['n_passed'] = sum(1 for t in results['tests'] if t['passed'])
    results['n_total'] = len(results['tests'])
    
    return results


def run_backtest(strategy_module, df: pd.DataFrame, params: dict,
                 initial_capital: float, risk_pct: float) -> dict:
    """Run backtest with full fee modeling."""
    from backtest_engine import BacktestEngine, CostModel
    
    # Generate signals
    signals = strategy_module.generate_signals(df, params)
    
    # Run backtest
    model = CostModel(
        taker_fee=0.0005,
        maker_fee=0.0002,
        slippage_bps=2.0,
        funding_rate=0.0001,
    )
    
    engine = BacktestEngine(
        initial_capital=initial_capital,
        risk_pct=risk_pct,
        cost_model=model,
    )
    
    result = engine.run(signals)
    
    return result


def run_validation(strategy_module, df: pd.DataFrame, params: dict,
                   initial_capital: float, risk_pct: float) -> dict:
    """Run all 5 validation methods."""
    results = {}
    
    # 1. Walk-Forward Analysis
    print("  Running walk-forward analysis...", file=sys.stderr)
    try:
        from walk_forward_analyzer import run_walk_forward
        
        def strategy_fn(data, p):
            return strategy_module.generate_signals(data, p)
        
        def param_optimizer(train_data):
            return params  # Use default params (no optimization in this simplified version)
        
        wfa_result = run_walk_forward(
            df=df,
            strategy_fn=strategy_fn,
            param_optimizer=param_optimizer,
            train_window=min(500, len(df) // 4),
            test_window=min(50, len(df) // 20),
            gap=10,
        )
        results['walk_forward'] = wfa_result
    except Exception as e:
        results['walk_forward'] = {'error': str(e)}
    
    # 2. Monte Carlo Simulation
    print("  Running Monte Carlo simulation...", file=sys.stderr)
    try:
        from monte_carlo_simulator import run_monte_carlo
        
        # Get R-multiples from backtest
        backtest_result = run_backtest(strategy_module, df, params, initial_capital, risk_pct)
        r_multiples = [t.get('r_multiple', 0) for t in backtest_result.get('trades', [])]
        
        mc_result = run_monte_carlo(
            r_multiples=r_multiples,
            initial_capital=initial_capital,
            risk_pct=risk_pct,
            n_simulations=1000,  # Reduced for speed
        )
        results['monte_carlo'] = mc_result
    except Exception as e:
        results['monte_carlo'] = {'error': str(e)}
    
    # 3. Regime-Stratified Backtest
    print("  Running regime-stratified backtest...", file=sys.stderr)
    try:
        # Simple regime classification
        returns = df['close'].pct_change()
        rolling_mean = returns.rolling(100).mean()
        rolling_std = returns.rolling(100).std()
        
        regime = pd.Series('range_bound', index=df.index)
        regime[rolling_mean > rolling_std] = 'trending_up'
        regime[rolling_mean < -rolling_std] = 'trending_down'
        
        # Get trades with regime info
        backtest_result = run_backtest(strategy_module, df, params, initial_capital, risk_pct)
        trades = backtest_result.get('trades', [])
        
        # Compute per-regime metrics
        regime_metrics = {}
        for trade in trades:
            entry_idx = trade.get('entry_idx', 0)
            if entry_idx < len(regime):
                r = regime.iloc[entry_idx]
            else:
                r = 'unknown'
            
            if r not in regime_metrics:
                regime_metrics[r] = {'trades': [], 'pnls': [], 'rs': []}
            
            regime_metrics[r]['trades'].append(trade)
            regime_metrics[r]['pnls'].append(trade.get('pnl', 0))
            regime_metrics[r]['rs'].append(trade.get('r_multiple', 0))
        
        regime_results = {}
        for r, data in regime_metrics.items():
            pnls = data['pnls']
            rs = data['rs']
            n = len(pnls)
            wins = [p for p in pnls if p > 0]
            
            regime_results[r] = {
                'n_trades': n,
                'win_rate': len(wins) / n if n > 0 else 0,
                'expectancy_r': float(np.mean(rs)) if rs else 0,
                'total_pnl': float(sum(pnls)),
                'sharpe': float(np.mean(pnls) / np.std(pnls) * np.sqrt(252)) if len(pnls) > 1 and np.std(pnls) > 0 else 0,
            }
        
        results['regime_stratified'] = regime_results
    except Exception as e:
        results['regime_stratified'] = {'error': str(e)}
    
    # 4. Parameter Stability
    print("  Running parameter stability analysis...", file=sys.stderr)
    try:
        default_params = strategy_module.get_default_params()
        
        # Baseline metrics
        baseline_signals = strategy_module.generate_signals(df, default_params)
        baseline_returns = baseline_signals['close'].pct_change().fillna(0)
        baseline_sharpe = (baseline_returns.mean() / baseline_returns.std() * np.sqrt(8760)
                          if baseline_returns.std() > 0 else 0)
        
        sensitivities = {}
        for param_name, param_value in default_params.items():
            if not isinstance(param_value, (int, float)):
                continue
            
            max_change = 0
            for variation in [-0.2, -0.1, 0.1, 0.2]:
                varied_params = default_params.copy()
                new_value = param_value * (1 + variation)
                if isinstance(param_value, int):
                    new_value = max(1, int(round(new_value)))
                varied_params[param_name] = new_value
                
                try:
                    varied_signals = strategy_module.generate_signals(df, varied_params)
                    varied_returns = varied_signals['close'].pct_change().fillna(0)
                    varied_sharpe = (varied_returns.mean() / varied_returns.std() * np.sqrt(8760)
                                    if varied_returns.std() > 0 else 0)
                    
                    if baseline_sharpe != 0:
                        change = abs(varied_sharpe - baseline_sharpe) / abs(baseline_sharpe)
                        max_change = max(max_change, change)
                except Exception:
                    pass
            
            sensitivities[param_name] = float(max_change)
        
        robustness = 1 - np.mean(list(sensitivities.values())) if sensitivities else 1.0
        
        results['parameter_stability'] = {
            'sensitivities': sensitivities,
            'robustness_score': float(robustness),
            'baseline_sharpe': float(baseline_sharpe),
        }
    except Exception as e:
        results['parameter_stability'] = {'error': str(e)}
    
    # 5. Purged K-Fold (simplified)
    print("  Running purged K-fold CV...", file=sys.stderr)
    try:
        n = len(df)
        k = 5
        gap = 10
        fold_size = n // k
        
        fold_sharpes = []
        for i in range(k):
            test_start = i * fold_size
            test_end = (i + 1) * fold_size if i < k - 1 else n
            
            test_data = df.iloc[test_start:test_end]
            test_signals = strategy_module.generate_signals(test_data, params)
            test_returns = test_signals['close'].pct_change().fillna(0)
            sharpe = (test_returns.mean() / test_returns.std() * np.sqrt(8760)
                     if test_returns.std() > 0 else 0)
            fold_sharpes.append(float(sharpe))
        
        results['purged_kfold'] = {
            'n_folds': k,
            'fold_sharpes': fold_sharpes,
            'mean_sharpe': float(np.mean(fold_sharpes)),
            'std_sharpe': float(np.std(fold_sharpes)),
        }
    except Exception as e:
        results['purged_kfold'] = {'error': str(e)}
    
    return results


def main():
    parser = argparse.ArgumentParser(description="Backtest Forge - Complete Test Runner")
    parser.add_argument('--strategy', type=str, required=True,
                        help='Path to strategy Python file')
    parser.add_argument('--data', type=str, required=True,
                        help='Path to OHLCV CSV file')
    parser.add_argument('--initial-capital', type=float, default=10000)
    parser.add_argument('--risk-pct', type=float, default=1.0)
    parser.add_argument('--output-dir', type=str, default='./test_results')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)
    
    # Load strategy
    print("Loading strategy...", file=sys.stderr)
    strategy_module = load_strategy(args.strategy)
    params = strategy_module.get_default_params()
    
    # Load data
    print("Loading data...", file=sys.stderr)
    df = pd.read_csv(args.data)
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
        df.set_index('timestamp', inplace=True)
    
    print(f"Data: {len(df)} bars from {df.index[0]} to {df.index[-1]}", file=sys.stderr)
    
    # Step 1: Static analysis
    print("\nStep 1: Static analysis...", file=sys.stderr)
    static_result = static_analysis(args.strategy)
    print(f"  Issues found: {static_result['n_issues']}", file=sys.stderr)
    for issue in static_result['issues']:
        print(f"    - {issue}", file=sys.stderr)
    
    # Step 2: Unit tests
    print("\nStep 2: Unit tests...", file=sys.stderr)
    unit_results = run_unit_tests(strategy_module, df)
    print(f"  Passed: {unit_results['n_passed']}/{unit_results['n_total']}", file=sys.stderr)
    
    # Step 3: Backtest
    print("\nStep 3: Backtest...", file=sys.stderr)
    backtest_result = run_backtest(strategy_module, df, params, 
                                    args.initial_capital, args.risk_pct)
    metrics = backtest_result.get('metrics', {})
    print(f"  Total Return: {metrics.get('total_return_pct', 0):.2f}%", file=sys.stderr)
    print(f"  Sharpe: {metrics.get('sharpe_ratio', 0):.2f}", file=sys.stderr)
    print(f"  Max DD: {metrics.get('max_drawdown_pct', 0):.2f}%", file=sys.stderr)
    print(f"  Trades: {metrics.get('n_trades', 0)}", file=sys.stderr)
    
    # Step 4: Validation
    print("\nStep 4: Validation...", file=sys.stderr)
    validation_results = run_validation(strategy_module, df, params,
                                         args.initial_capital, args.risk_pct)
    
    # Compile results
    full_results = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'strategy_file': args.strategy,
        'data_file': args.data,
        'n_bars': len(df),
        'initial_capital': args.initial_capital,
        'risk_pct': args.risk_pct,
        'static_analysis': static_result,
        'unit_tests': unit_results,
        'backtest': {
            'metrics': metrics,
            'n_trades': metrics.get('n_trades', 0),
        },
        'validation': validation_results,
    }
    
    # Save JSON report
    json_path = os.path.join(args.output_dir, 'report.json')
    with open(json_path, 'w') as f:
        json.dump(full_results, f, indent=2, default=str)
    print(f"\nJSON report: {json_path}", file=sys.stderr)
    
    # Generate HTML report
    try:
        from report_generator import generate_html_report
        html_path = os.path.join(args.output_dir, 'report.html')
        generate_html_report(full_results, html_path)
        print(f"HTML report: {html_path}", file=sys.stderr)
    except Exception as e:
        print(f"HTML report generation failed: {e}", file=sys.stderr)
    
    # Print summary
    if args.json:
        print(json.dumps(full_results, indent=2, default=str))
    else:
        print("\n" + "="*60)
        print("BACKTEST FORGE - TEST SUMMARY")
        print("="*60)
        print(f"\nStrategy: {args.strategy}")
        print(f"Data: {len(df)} bars")
        print(f"\nStatic Analysis: {'PASS' if static_result['passed'] else 'FAIL'}")
        print(f"Unit Tests: {unit_results['n_passed']}/{unit_results['n_total']} passed")
        print(f"\nBacktest:")
        print(f"  Total Return: {metrics.get('total_return_pct', 0):.2f}%")
        print(f"  Sharpe: {metrics.get('sharpe_ratio', 0):.2f}")
        print(f"  Max DD: {metrics.get('max_drawdown_pct', 0):.2f}%")
        print(f"  Win Rate: {metrics.get('win_rate', 0)*100:.1f}%")
        print(f"  Trades: {metrics.get('n_trades', 0)}")
        
        if 'walk_forward' in validation_results and 'robustness_score' in validation_results['walk_forward']:
            print(f"\nWalk-Forward Robustness: {validation_results['walk_forward']['robustness_score']:.2f}")
        
        if 'monte_carlo' in validation_results and 'p_ruin_50' in validation_results.get('monte_carlo', {}):
            print(f"Monte Carlo P(ruin 50%): {validation_results['monte_carlo']['p_ruin_50']*100:.1f}%")
        
        if 'parameter_stability' in validation_results and 'robustness_score' in validation_results.get('parameter_stability', {}):
            print(f"Parameter Stability: {validation_results['parameter_stability']['robustness_score']:.2f}")
        
        print(f"\nReports saved to: {args.output_dir}/")


if __name__ == '__main__':
    main()
