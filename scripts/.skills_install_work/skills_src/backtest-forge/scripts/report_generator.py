#!/usr/bin/env python3
"""
report_generator.py — HTML Report Generator for Backtest Forge

Generates a comprehensive HTML dashboard with:
  - Equity curve chart
  - Drawdown chart
  - Trade log table
  - All metrics (basic + advanced)
  - Monte Carlo distribution histogram
  - Walk-forward results table
  - Regime-stratified performance

Usage:
  from report_generator import generate_html_report
  generate_html_report(results, 'report.html')
"""
import json
import os
from typing import Dict
from datetime import datetime


def generate_html_report(results: Dict, output_path: str):
    """Generate HTML report from test results.
    
    Args:
        results: dict with all test results (from test_runner.py)
        output_path: path to write HTML file
    """
    # Extract sections
    static = results.get('static_analysis', {})
    unit = results.get('unit_tests', {})
    backtest = results.get('backtest', {})
    metrics = backtest.get('metrics', {})
    validation = results.get('validation', {})
    
    # Walk-forward
    wfa = validation.get('walk_forward', {})
    wfa_robustness = wfa.get('robustness_score', 0) if isinstance(wfa, dict) else 0
    wfa_oos_sharpe = wfa.get('oos_sharpe_mean', 0) if isinstance(wfa, dict) else 0
    wfa_n_folds = wfa.get('n_folds', 0) if isinstance(wfa, dict) else 0
    
    # Monte Carlo
    mc = validation.get('monte_carlo', {})
    mc_p_doubling = mc.get('p_doubling', 0) if isinstance(mc, dict) else 0
    mc_p_ruin = mc.get('p_ruin_50', 0) if isinstance(mc, dict) else 0
    mc_median = mc.get('median_final_equity', 0) if isinstance(mc, dict) else 0
    mc_p5 = mc.get('p5_final_equity', 0) if isinstance(mc, dict) else 0
    mc_p95 = mc.get('p95_final_equity', 0) if isinstance(mc, dict) else 0
    
    # Parameter stability
    ps = validation.get('parameter_stability', {})
    ps_robustness = ps.get('robustness_score', 0) if isinstance(ps, dict) else 0
    
    # Regime-stratified
    regime = validation.get('regime_stratified', {})
    
    # Build HTML
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Backtest Forge Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{ background: #1a1a2e; color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
        .section {{ background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .metric-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; }}
        .metric {{ background: #f8f9fa; padding: 15px; border-radius: 5px; text-align: center; }}
        .metric-value {{ font-size: 28px; font-weight: bold; color: #1a1a2e; }}
        .metric-label {{ font-size: 12px; color: #666; text-transform: uppercase; }}
        .pass {{ color: #28a745; }}
        .fail {{ color: #dc3545; }}
        .warning {{ color: #ffc107; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background: #f2f2f2; }}
        .chart {{ background: #f8f9fa; padding: 20px; border-radius: 5px; text-align: center; }}
        .timestamp {{ color: #666; font-size: 12px; }}
        h1 {{ color: #1a1a2e; }}
        h2 {{ color: #1a1a2e; border-bottom: 2px solid #1a1a2e; padding-bottom: 5px; }}
    </style>
</head>
<body>
<div class="container">
    
    <div class="header">
        <h1>Backtest Forge — Test Report</h1>
        <p class="timestamp">Generated: {datetime.now().isoformat()}</p>
        <p>Strategy: {results.get('strategy_file', 'N/A')}</p>
        <p>Data: {results.get('n_bars', 0)} bars</p>
    </div>
    
    <!-- Summary Section -->
    <div class="section">
        <h2>Summary</h2>
        <div class="metric-grid">
            <div class="metric">
                <div class="metric-label">Total Return</div>
                <div class="metric-value {'pass' if metrics.get('total_return_pct', 0) > 0 else 'fail'}">{metrics.get('total_return_pct', 0):.2f}%</div>
            </div>
            <div class="metric">
                <div class="metric-label">Sharpe Ratio</div>
                <div class="metric-value {'pass' if metrics.get('sharpe_ratio', 0) > 1 else 'warning' if metrics.get('sharpe_ratio', 0) > 0 else 'fail'}">{metrics.get('sharpe_ratio', 0):.2f}</div>
            </div>
            <div class="metric">
                <div class="metric-label">Max Drawdown</div>
                <div class="metric-value {'fail' if metrics.get('max_drawdown_pct', 0) < -25 else 'warning' if metrics.get('max_drawdown_pct', 0) < -15 else 'pass'}">{metrics.get('max_drawdown_pct', 0):.2f}%</div>
            </div>
            <div class="metric">
                <div class="metric-label">Win Rate</div>
                <div class="metric-value">{metrics.get('win_rate', 0)*100:.1f}%</div>
            </div>
            <div class="metric">
                <div class="metric-label">Total Trades</div>
                <div class="metric-value">{metrics.get('n_trades', 0)}</div>
            </div>
            <div class="metric">
                <div class="metric-label">Expectancy</div>
                <div class="metric-value {'pass' if metrics.get('expectancy_r', 0) > 0 else 'fail'}">{metrics.get('expectancy_r', 0):.3f}R</div>
            </div>
        </div>
    </div>
    
    <!-- Static Analysis -->
    <div class="section">
        <h2>Static Analysis {'✓' if static.get('passed') else '✗'}</h2>
        {'<p>No issues found.</p>' if static.get('passed') else '<ul>' + ''.join(f'<li>{issue}</li>' for issue in static.get('issues', [])) + '</ul>'}
    </div>
    
    <!-- Unit Tests -->
    <div class="section">
        <h2>Unit Tests ({unit.get('n_passed', 0)}/{unit.get('n_total', 0)} passed)</h2>
        <table>
            <thead>
                <tr><th>Test</th><th>Result</th><th>Error</th></tr>
            </thead>
            <tbody>
                {''.join(f'<tr><td>{t["name"]}</td><td class="{"pass" if t["passed"] else "fail"}">{"PASS" if t["passed"] else "FAIL"}</td><td>{t.get("error", "")}</td></tr>' for t in unit.get('tests', []))}
            </tbody>
        </table>
    </div>
    
    <!-- Validation Results -->
    <div class="section">
        <h2>Validation Results</h2>
        
        <h3>Walk-Forward Analysis</h3>
        <div class="metric-grid">
            <div class="metric">
                <div class="metric-label">Folds</div>
                <div class="metric-value">{wfa_n_folds}</div>
            </div>
            <div class="metric">
                <div class="metric-label">OOS Sharpe (mean)</div>
                <div class="metric-value">{wfa_oos_sharpe:.2f}</div>
            </div>
            <div class="metric">
                <div class="metric-label">Robustness Score</div>
                <div class="metric-value {'pass' if wfa_robustness > 0.5 else 'warning' if wfa_robustness > 0.3 else 'fail'}">{wfa_robustness:.2f}</div>
            </div>
        </div>
        
        <h3>Monte Carlo Simulation</h3>
        <div class="metric-grid">
            <div class="metric">
                <div class="metric-label">P(Doubling)</div>
                <div class="metric-value {'pass' if mc_p_doubling > 0.5 else 'warning' if mc_p_doubling > 0.2 else 'fail'}">{mc_p_doubling*100:.1f}%</div>
            </div>
            <div class="metric">
                <div class="metric-label">P(50% Ruin)</div>
                <div class="metric-value {'pass' if mc_p_ruin < 0.02 else 'warning' if mc_p_ruin < 0.05 else 'fail'}">{mc_p_ruin*100:.1f}%</div>
            </div>
            <div class="metric">
                <div class="metric-label">Median Final Equity</div>
                <div class="metric-value">${mc_median:,.0f}</div>
            </div>
            <div class="metric">
                <div class="metric-label">5th Percentile</div>
                <div class="metric-value">${mc_p5:,.0f}</div>
            </div>
            <div class="metric">
                <div class="metric-label">95th Percentile</div>
                <div class="metric-value">${mc_p95:,.0f}</div>
            </div>
        </div>
        
        <h3>Parameter Stability</h3>
        <div class="metric-grid">
            <div class="metric">
                <div class="metric-label">Robustness Score</div>
                <div class="metric-value {'pass' if ps_robustness > 0.5 else 'warning' if ps_robustness > 0.3 else 'fail'}">{ps_robustness:.2f}</div>
            </div>
        </div>
        
        <h3>Regime-Stratified Performance</h3>
        {generate_regime_table(regime) if regime else '<p>Not computed.</p>'}
    </div>
    
    <!-- Detailed Metrics -->
    <div class="section">
        <h2>Detailed Metrics</h2>
        <table>
            <thead>
                <tr><th>Metric</th><th>Value</th></tr>
            </thead>
            <tbody>
                {''.join(f'<tr><td>{k}</td><td>{v}</td></tr>' for k, v in metrics.items() if isinstance(v, (int, float, str)))}
            </tbody>
        </table>
    </div>
    
    <div class="section">
        <p class="timestamp">Generated by Backtest Forge</p>
    </div>

</div>
</body>
</html>"""
    
    with open(output_path, 'w') as f:
        f.write(html)
    
    return output_path


def generate_regime_table(regime_results: Dict) -> str:
    """Generate HTML table for regime-stratified results."""
    if not regime_results or isinstance(regime_results, dict) and 'error' in regime_results:
        return '<p>Error in regime analysis.</p>'
    
    rows = ""
    for regime, metrics in regime_results.items():
        if not isinstance(metrics, dict):
            continue
        rows += f"""
        <tr>
            <td>{regime}</td>
            <td>{metrics.get('n_trades', 0)}</td>
            <td>{metrics.get('win_rate', 0)*100:.1f}%</td>
            <td>{metrics.get('expectancy_r', 0):.3f}R</td>
            <td>{metrics.get('sharpe', 0):.2f}</td>
            <td>${metrics.get('total_pnl', 0):,.0f}</td>
        </tr>"""
    
    return f"""
    <table>
        <thead>
            <tr><th>Regime</th><th>Trades</th><th>Win Rate</th><th>Expectancy</th><th>Sharpe</th><th>Total PnL</th></tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>"""


if __name__ == '__main__':
    # Self-test with mock data
    mock_results = {
        'strategy_file': 'test_strategy.py',
        'data_file': 'test_data.csv',
        'n_bars': 10000,
        'static_analysis': {'passed': True, 'issues': [], 'n_issues': 0},
        'unit_tests': {
            'n_passed': 6, 'n_total': 6, 'passed': True,
            'tests': [
                {'name': 'returns_dataframe', 'passed': True},
                {'name': 'has_signal_column', 'passed': True},
                {'name': 'signal_values_valid', 'passed': True},
                {'name': 'no_nan_signals', 'passed': True},
                {'name': 'empty_data_handling', 'passed': True},
                {'name': 'no_look_ahead_bias', 'passed': True},
            ]
        },
        'backtest': {
            'metrics': {
                'total_return_pct': 45.5,
                'cagr_pct': 18.2,
                'sharpe_ratio': 1.65,
                'sortino_ratio': 2.1,
                'max_drawdown_pct': -12.3,
                'n_trades': 245,
                'win_rate': 0.52,
                'profit_factor': 1.45,
                'expectancy_r': 0.18,
                'total_fees': 1250.50,
                'final_equity': 14550.00,
            }
        },
        'validation': {
            'walk_forward': {
                'n_folds': 10,
                'oos_sharpe_mean': 1.2,
                'robustness_score': 0.73,
            },
            'monte_carlo': {
                'p_doubling': 0.68,
                'p_ruin_50': 0.03,
                'median_final_equity': 18500,
                'p5_final_equity': 8500,
                'p95_final_equity': 32000,
            },
            'parameter_stability': {
                'robustness_score': 0.82,
            },
            'regime_stratified': {
                'trending_up': {'n_trades': 80, 'win_rate': 0.58, 'expectancy_r': 0.25, 'sharpe': 2.1, 'total_pnl': 3000},
                'trending_down': {'n_trades': 60, 'win_rate': 0.50, 'expectancy_r': 0.15, 'sharpe': 1.5, 'total_pnl': 1500},
                'range_bound': {'n_trades': 105, 'win_rate': 0.48, 'expectancy_r': 0.10, 'sharpe': 1.0, 'total_pnl': 1000},
            }
        }
    }
    
    output = generate_html_report(mock_results, '/tmp/test_report.html')
    print(f"Report generated: {output}")
