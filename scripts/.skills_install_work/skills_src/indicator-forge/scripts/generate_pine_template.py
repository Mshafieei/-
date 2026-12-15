#!/usr/bin/env python3
"""
generate_pine_template.py — Pine Script v5 Indicator Template Generator

Generates a complete Pine Script v5 indicator file from a JSON specification.
Handles boilerplate: study declaration, input declarations, plot setup, alert conditions.

Usage:
  python generate_pine_template.py --spec indicator_spec.json --output my_indicator.pine

Example spec JSON:
{
    "name": "My Custom RSI",
    "short_name": "myRSI",
    "overlay": false,
    "inputs": [
        {"name": "length", "type": "int", "default": 14, "minval": 2, "title": "RSI Length"},
        {"name": "src", "type": "source", "default": "close", "title": "Source"}
    ],
    "plots": [
        {"name": "rsi", "expression": "ta.rsi(src, length)", "color": "color.purple", "linewidth": 2},
        {"name": "ob", "expression": "70", "color": "color.red", "style": "hline"}
    ],
    "alerts": [
        {"name": "RSI Overbought", "condition": "ta.crossover(rsi, 70)", "message": "RSI crossed above 70"},
        {"name": "RSI Oversold", "condition": "ta.crossunder(rsi, 30)", "message": "RSI crossed below 30"}
    ]
}
"""
import argparse
import json
import sys
from typing import Dict, List, Any


def generate_pine_script(spec: Dict) -> str:
    """Generate Pine Script v5 code from a specification."""
    lines = []
    
    # Header
    name = spec.get('name', 'Custom Indicator')
    short_name = spec.get('short_name', 'custom_indicator')
    overlay = spec.get('overlay', False)
    
    lines.append('//@version=5')
    lines.append(f'indicator("{name}", shorttitle="{short_name}", overlay={str(overlay).lower()})')
    lines.append('')
    
    # Inputs
    inputs = spec.get('inputs', [])
    if inputs:
        lines.append('// Inputs')
        for inp in inputs:
            inp_name = inp['name']
            inp_type = inp['type']
            inp_default = inp.get('default', '')
            inp_title = inp.get('title', inp_name)
            inp_minval = inp.get('minval')
            inp_step = inp.get('step')
            
            if inp_type == 'int':
                args = [str(inp_default), f'"{inp_title}"']
                if inp_minval is not None:
                    args.append(f'minval={inp_minval}')
                if inp_step is not None:
                    args.append(f'step={inp_step}')
                lines.append(f'{inp_name} = input.int({", ".join(args)})')
            elif inp_type == 'float':
                args = [str(inp_default), f'"{inp_title}"']
                if inp_minval is not None:
                    args.append(f'minval={inp_minval}')
                if inp_step is not None:
                    args.append(f'step={inp_step}')
                lines.append(f'{inp_name} = input.float({", ".join(args)})')
            elif inp_type == 'bool':
                lines.append(f'{inp_name} = input.bool({str(inp_default).lower()}, "{inp_title}")')
            elif inp_type == 'source':
                lines.append(f'{inp_name} = input.source({inp_default}, "{inp_title}")')
            elif inp_type == 'string':
                lines.append(f'{inp_name} = input.string("{inp_default}", "{inp_title}")')
            elif inp_type == 'color':
                lines.append(f'{inp_name} = input.color({inp_default}, "{inp_title}")')
            elif inp_type == 'timeframe':
                lines.append(f'{inp_name} = input.timeframe("{inp_default}", "{inp_title}")')
        lines.append('')
    
    # Computations (user-provided expressions)
    computations = spec.get('computations', [])
    if computations:
        lines.append('// Computations')
        for comp in computations:
            lines.append(f"{comp['name']} = {comp['expression']}")
        lines.append('')
    
    # Plots
    plots = spec.get('plots', [])
    if plots:
        lines.append('// Plots')
        for plot in plots:
            plot_name = plot['name']
            expr = plot['expression']
            color = plot.get('color', 'color.blue')
            linewidth = plot.get('linewidth', 1)
            style = plot.get('style', 'plot')
            
            if style == 'hline':
                # Hline is used for constant values (e.g., 70, 30)
                lines.append(f'hline({expr}, "{plot_name}", color={color}, linestyle=hline.style_dashed)')
            elif style == 'histogram':
                lines.append(f'plot({expr}, "{plot_name}", color={color}, style=plot.style_columns)')
            elif style == 'area':
                lines.append(f'plot({expr}, "{plot_name}", color={color}, style=plot.style_area)')
            elif style == 'cross':
                lines.append(f'plot({expr}, "{plot_name}", color={color}, style=plot.style_cross)')
            else:  # default: line
                lines.append(f'plot({expr}, "{plot_name}", color={color}, linewidth={linewidth})')
        lines.append('')
    
    # Background colors
    backgrounds = spec.get('backgrounds', [])
    if backgrounds:
        lines.append('// Background highlights')
        for bg in backgrounds:
            condition = bg['condition']
            color = bg.get('color', 'color.new(color.blue, 90)')
            lines.append(f'bgcolor({condition} ? {color} : na)')
        lines.append('')
    
    # Alerts
    alerts = spec.get('alerts', [])
    if alerts:
        lines.append('// Alerts')
        for alert in alerts:
            alert_name = alert['name']
            condition = alert['condition']
            message = alert.get('message', alert_name)
            lines.append(f'alertcondition({condition}, title="{alert_name}", message="{message}")')
        lines.append('')
    
    # Footer
    lines.append('// Generated by indicator-forge/scripts/generate_pine_template.py')
    
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Generate Pine Script v5 indicator from JSON specification."
    )
    parser.add_argument('--spec', type=str, required=True,
                        help='Path to JSON specification file')
    parser.add_argument('--output', '-o', type=str, default=None,
                        help='Output .pine file path (default: print to stdout)')
    args = parser.parse_args()
    
    try:
        with open(args.spec, 'r') as f:
            spec = json.load(f)
    except (IOError, json.JSONDecodeError) as e:
        print(f"ERROR: Could not load spec: {e}", file=sys.stderr)
        sys.exit(1)
    
    try:
        pine_code = generate_pine_script(spec)
    except Exception as e:
        print(f"ERROR: Could not generate Pine Script: {e}", file=sys.stderr)
        sys.exit(1)
    
    if args.output:
        try:
            with open(args.output, 'w') as f:
                f.write(pine_code)
            print(f"Generated Pine Script: {args.output}", file=sys.stderr)
            print(f"Lines: {len(pine_code.splitlines())}", file=sys.stderr)
        except IOError as e:
            print(f"ERROR: Could not write output: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        print(pine_code)


if __name__ == '__main__':
    main()
