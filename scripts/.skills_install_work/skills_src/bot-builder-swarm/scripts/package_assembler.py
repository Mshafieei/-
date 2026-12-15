#!/usr/bin/env python3
"""
package_assembler.py — Package Assembler for Bot Builder Swarm

Takes all subagent outputs and assembles the final bot package:
  - strategy.py
  - indicators.py
  - risk_manager.py
  - backtest_report.html
  - README.md
  - deployment_guide.md
  - requirements.txt
  - config.json
  - package_manifest.json

Usage:
  from package_assembler import assemble_package
  assemble_package(agent_results, './output')
"""
import os
import json
import shutil
from datetime import datetime, timezone
from typing import Dict, List


def assemble_package(agent_results: Dict[str, dict], output_dir: str,
                      requirements: dict = None) -> dict:
    """Assemble the final bot package from all subagent results.
    
    Args:
        agent_results: dict mapping agent name to its result dict
        output_dir: where to write the assembled package
        requirements: the original requirements dict
    
    Returns:
        dict with package metadata
    """
    os.makedirs(output_dir, exist_ok=True)
    
    files_assembled = []
    files_failed = []
    
    # Assemble each component
    components = [
        ('indicator', 'indicators_py', 'indicators.py'),
        ('strategy', 'strategy_py', 'strategy.py'),
        ('strategy', 'config_json', 'config.json'),
        ('risk', 'risk_manager_py', 'risk_manager.py'),
        ('backtest', 'html_report', 'backtest_report.html'),
        ('backtest', 'json_report', 'backtest_report.json'),
        ('code_review', 'review_report', 'review_report.md'),
        ('documentation', 'readme', 'README.md'),
        ('documentation', 'deployment_guide', 'deployment_guide.md'),
        ('documentation', 'requirements_txt', 'requirements.txt'),
    ]
    
    for agent_name, artifact_key, output_filename in components:
        result = agent_results.get(agent_name, {})
        
        if result.get('status') != 'success':
            files_failed.append({
                'file': output_filename,
                'reason': f'Agent {agent_name} did not succeed (status: {result.get("status")})',
            })
            continue
        
        artifacts = result.get('artifacts', {})
        source_path = artifacts.get(artifact_key)
        
        if source_path and os.path.exists(source_path):
            dest_path = os.path.join(output_dir, output_filename)
            
            # If source and dest are the same, skip
            if os.path.abspath(source_path) != os.path.abspath(dest_path):
                shutil.copy2(source_path, dest_path)
            
            files_assembled.append(output_filename)
        else:
            # Generate placeholder if file doesn't exist
            if output_filename == 'requirements.txt':
                _generate_requirements_txt(output_dir)
                files_assembled.append(output_filename)
            else:
                files_failed.append({
                    'file': output_filename,
                    'reason': f'Artifact {artifact_key} not found in agent results',
                })
    
    # Generate package manifest
    manifest = _generate_manifest(
        agent_results, requirements, files_assembled, files_failed
    )
    
    manifest_path = os.path.join(output_dir, 'package_manifest.json')
    with open(manifest_path, 'w') as f:
        json.dump(manifest, f, indent=2)
    
    return {
        'output_dir': output_dir,
        'files_assembled': files_assembled,
        'files_failed': files_failed,
        'manifest': manifest,
    }


def _generate_requirements_txt(output_dir: str):
    """Generate requirements.txt with default dependencies."""
    deps = """numpy>=1.21
pandas>=1.3
scikit-learn>=1.0
xgboost>=1.6
shap>=0.41
"""
    path = os.path.join(output_dir, 'requirements.txt')
    with open(path, 'w') as f:
        f.write(deps)


def _generate_manifest(agent_results: Dict, requirements: dict,
                        files_assembled: List[str], files_failed: List[dict]) -> dict:
    """Generate the package manifest."""
    agents_summary = {}
    for name, result in agent_results.items():
        agents_summary[name] = {
            'status': result.get('status', 'unknown'),
            'artifacts': list(result.get('artifacts', {}).keys()),
        }
    
    return {
        'package_name': 'trading_bot',
        'created_at': datetime.now(timezone.utc).isoformat(),
        'requirements': requirements or {},
        'agents': agents_summary,
        'files_assembled': files_assembled,
        'files_failed': files_failed,
        'total_files': len(files_assembled),
        'success': len(files_failed) == 0,
    }


def verify_package(output_dir: str) -> dict:
    """Verify that a package is complete.
    
    Returns dict with verification results.
    """
    required_files = [
        'strategy.py',
        'indicators.py',
        'risk_manager.py',
        'backtest_report.html',
        'README.md',
        'deployment_guide.md',
        'requirements.txt',
        'package_manifest.json',
    ]
    
    present = []
    missing = []
    
    for f in required_files:
        if os.path.exists(os.path.join(output_dir, f)):
            present.append(f)
        else:
            missing.append(f)
    
    return {
        'output_dir': output_dir,
        'files_present': present,
        'files_missing': missing,
        'is_complete': len(missing) == 0,
        'completeness_pct': len(present) / len(required_files) * 100,
    }


def print_package_summary(output_dir: str):
    """Print a summary of the assembled package."""
    verification = verify_package(output_dir)
    
    print(f"\n{'='*60}")
    print(f"  PACKAGE SUMMARY")
    print(f"{'='*60}")
    print(f"  Directory: {output_dir}")
    print(f"  Complete: {'✓' if verification['is_complete'] else '✗'}")
    print(f"  Files: {len(verification['files_present'])}/{len(verification['files_present']) + len(verification['files_missing'])}")
    print(f"  Completeness: {verification['completeness_pct']:.0f}%")
    
    print(f"\n  Files present:")
    for f in verification['files_present']:
        filepath = os.path.join(output_dir, f)
        size = os.path.getsize(filepath)
        print(f"    ✓ {f} ({size:,} bytes)")
    
    if verification['files_missing']:
        print(f"\n  Files missing:")
        for f in verification['files_missing']:
            print(f"    ✗ {f}")
    
    # Check manifest if it exists
    manifest_path = os.path.join(output_dir, 'package_manifest.json')
    if os.path.exists(manifest_path):
        with open(manifest_path, 'r') as f:
            manifest = json.load(f)
        
        print(f"\n  Agents:")
        for name, info in manifest.get('agents', {}).items():
            status = info.get('status', 'unknown')
            icon = '✓' if status == 'success' else '✗' if status == 'failed' else '⚠'
            print(f"    {icon} {name}: {status}")


def main():
    """CLI for package assembly."""
    import argparse
    import sys
    
    parser = argparse.ArgumentParser(description="Bot Builder Swarm Package Assembler")
    parser.add_argument('--verify', type=str, default=None,
                        help='Verify a package directory')
    parser.add_argument('--output-dir', type=str, default='./output',
                        help='Output directory for the package')
    args = parser.parse_args()
    
    if args.verify:
        print_package_summary(args.verify)
    else:
        print("Use --verify <dir> to check an existing package")
        print("Or use as a module: from package_assembler import assemble_package")


if __name__ == '__main__':
    main()
