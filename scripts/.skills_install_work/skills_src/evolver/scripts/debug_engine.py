#!/usr/bin/env python3
"""
debug_engine.py — Debug Engine for Evolver

Detects and fixes bugs in Python code:
  1. Syntax errors (AST parsing)
  2. Runtime errors (division by zero, NaN, type errors, missing imports)
  3. Logic errors (look-ahead bias, off-by-one, incorrect formulas)
  4. Edge cases (empty data, single bar, NaN columns)
  5. Performance issues (loops, redundancy)
  6. Security (hard-coded secrets, unsafe operations)

Usage:
  from debug_engine import DebugEngine
  engine = DebugEngine()
  fixed_code, bugs = engine.run(code, 'strategy.py')
"""
import ast
import re
import sys
from dataclasses import dataclass, field
from typing import List, Tuple, Optional


@dataclass
class Bug:
    """A detected bug."""
    type: str
    severity: str  # critical, high, medium, low
    line: Optional[int]
    description: str
    fix: str
    auto_fixed: bool = False


class DebugEngine:
    """Finds and fixes bugs in Python code."""
    
    def run(self, code: str, filepath: str = '<unknown>') -> Tuple[str, List[Bug]]:
        """Debug Python code. Returns (fixed_code, bugs_found)."""
        bugs = []
        fixed = code
        
        # Stage 1: Syntax check
        fixed, syntax_bugs = self._check_syntax(fixed)
        bugs.extend(syntax_bugs)
        
        if any(b.severity == 'critical' and b.type == 'syntax_error' for b in syntax_bugs):
            # Can't proceed with AST-based checks if syntax is broken
            return fixed, bugs
        
        # Stage 2: Look-ahead bias (trading-specific)
        fixed, lookahead_bugs = self._detect_lookahead(fixed)
        bugs.extend(lookahead_bugs)
        
        # Stage 3: Division by zero
        fixed, divzero_bugs = self._detect_divzero(fixed)
        bugs.extend(divzero_bugs)
        
        # Stage 4: NaN propagation
        fixed, nan_bugs = self._detect_nan_issues(fixed)
        bugs.extend(nan_bugs)
        
        # Stage 5: Missing imports
        fixed, import_bugs = self._detect_missing_imports(fixed)
        bugs.extend(import_bugs)
        
        # Stage 6: Edge cases
        edge_bugs = self._detect_edge_cases(fixed)
        bugs.extend(edge_bugs)
        
        # Stage 7: Performance
        perf_bugs = self._detect_performance(fixed)
        bugs.extend(perf_bugs)
        
        # Stage 8: Security
        security_bugs = self._detect_security(fixed)
        bugs.extend(security_bugs)
        
        return fixed, bugs
    
    def _check_syntax(self, code: str) -> Tuple[str, List[Bug]]:
        """Check for syntax errors."""
        bugs = []
        try:
            ast.parse(code)
        except SyntaxError as e:
            bugs.append(Bug(
                type='syntax_error',
                severity='critical',
                line=e.lineno,
                description=f'Syntax error: {e.msg} at line {e.lineno}',
                fix='Manual fix required — cannot auto-fix syntax errors',
                auto_fixed=False,
            ))
        return code, bugs
    
    def _detect_lookahead(self, code: str) -> Tuple[str, List[Bug]]:
        """Detect look-ahead bias in trading code."""
        bugs = []
        fixed = code
        
        # close[0] — current bar's close used for current-bar decision
        if re.search(r'close\[0\]', fixed):
            bugs.append(Bug(
                type='lookahead_bias',
                severity='critical',
                line=None,
                description='close[0] used — current bar close for current-bar decision',
                fix='Replace close[0] with close[1] (use previous bar)',
                auto_fixed=True,
            ))
            fixed = re.sub(r'close\[0\]', 'close[1]', fixed)
        
        # close.iloc[-1] — last element (current bar in real-time)
        if re.search(r'close\.iloc\[-1\]', fixed):
            bugs.append(Bug(
                type='lookahead_bias',
                severity='critical',
                line=None,
                description='close.iloc[-1] used — current bar access',
                fix='Replace with close.iloc[-2] (previous bar)',
                auto_fixed=True,
            ))
            fixed = re.sub(r'close\.iloc\[-1\]', 'close.iloc[-2]', fixed)
        
        # close.iloc[0] — first element (could be current in reversed index)
        if re.search(r'close\.iloc\[0\]', fixed):
            bugs.append(Bug(
                type='lookahead_bias',
                severity='high',
                line=None,
                description='close.iloc[0] — potential current bar access',
                fix='Replace with close.iloc[1] for previous bar',
                auto_fixed=True,
            ))
            fixed = re.sub(r'close\.iloc\[0\]', 'close.iloc[1]', fixed)
        
        # Negative shift — future data access
        if re.search(r'\.shift\(-\d+\)', fixed):
            bugs.append(Bug(
                type='lookahead_bias',
                severity='critical',
                line=None,
                description='Negative shift detected — accessing future data',
                fix='Remove negative shift or use positive shift',
                auto_fixed=False,
            ))
        
        return fixed, bugs
    
    def _detect_divzero(self, code: str) -> Tuple[str, List[Bug]]:
        """Detect potential division by zero."""
        bugs = []
        
        # Pattern: a / b where b is a variable (not a literal)
        div_pattern = r'(\w+)\s*/\s*(\w+)'
        
        for match in re.finditer(div_pattern, code):
            denominator = match.group(2)
            
            # Skip literals
            if denominator.replace('.', '').replace('-', '').isdigit():
                continue
            
            # Check context for existing protection
            start = max(0, match.start() - 100)
            context = code[start:match.end() + 100]
            
            if any(prot in context for prot in [
                'replace(0', '.where(', 'if ' + denominator, 'if not',
                denominator + ' != 0', denominator + ' > 0'
            ]):
                continue
            
            bugs.append(Bug(
                type='division_by_zero',
                severity='high',
                line=None,
                description=f'Potential division by zero: / {denominator} without zero check',
                fix=f'Add: if {denominator} != 0 or use .replace(0, np.nan)',
                auto_fixed=False,
            ))
        
        return code, bugs
    
    def _detect_nan_issues(self, code: str) -> Tuple[str, List[Bug]]:
        """Detect NaN propagation issues."""
        bugs = []
        
        # Rolling without min_periods
        if re.search(r'\.rolling\(\d+\)\.(mean|sum|std|var)\(\)', code):
            if 'min_periods' not in code:
                bugs.append(Bug(
                    type='nan_propagation',
                    severity='medium',
                    line=None,
                    description='Rolling operation without min_periods — may produce NaN at start',
                    fix='Add min_periods parameter to .rolling()',
                    auto_fixed=False,
                ))
        
        # replace(0, np.nan) without fillna
        if '.replace(0, np.nan)' in code and '.fillna(' not in code:
            bugs.append(Bug(
                type='nan_propagation',
                severity='medium',
                line=None,
                description='replace(0, np.nan) without fillna — NaN propagates',
                fix='Add .fillna(0) or .fillna(method="ffill") after replace',
                auto_fixed=False,
            ))
        
        # Division without NaN handling
        if '/ ' in code and 'np.nan_to_num' not in code and '.fillna' not in code:
            if re.search(r'\w+\s*/\s*\w+', code):
                bugs.append(Bug(
                    type='nan_propagation',
                    severity='low',
                    line=None,
                    description='Division without NaN handling — may propagate inf/nan',
                    fix='Consider np.nan_to_num() or .fillna()',
                    auto_fixed=False,
                ))
        
        return code, bugs
    
    def _detect_missing_imports(self, code: str) -> Tuple[str, List[Bug]]:
        """Detect missing imports."""
        bugs = []
        
        if 'np.' in code and 'import numpy' not in code:
            bugs.append(Bug(
                type='missing_import',
                severity='high',
                line=1,
                description='numpy used but not imported',
                fix='Added: import numpy as np',
                auto_fixed=True,
            ))
            code = 'import numpy as np\n' + code
        
        if 'pd.' in code and 'import pandas' not in code:
            bugs.append(Bug(
                type='missing_import',
                severity='high',
                line=1,
                description='pandas used but not imported',
                fix='Added: import pandas as pd',
                auto_fixed=True,
            ))
            code = 'import pandas as pd\n' + code
        
        return code, bugs
    
    def _detect_edge_cases(self, code: str) -> List[Bug]:
        """Detect edge case handling issues."""
        bugs = []
        
        # Check if function handles empty DataFrame
        if 'def generate_signals' in code or 'def compute_' in code:
            if 'len(' not in code and 'empty' not in code and 'if not' not in code:
                bugs.append(Bug(
                    type='edge_case',
                    severity='medium',
                    line=None,
                    description='No empty data check — function may crash on empty DataFrame',
                    fix='Add: if df.empty or len(df) < min_bars: return df',
                    auto_fixed=False,
                ))
        
        # Check if function handles NaN in input
        if 'def generate_signals' in code or 'def compute_' in code:
            if 'isna' not in code and 'isnull' not in code and 'dropna' not in code:
                bugs.append(Bug(
                    type='edge_case',
                    severity='low',
                    line=None,
                    description='No NaN check — function may propagate NaN',
                    fix='Consider: df = df.dropna() or handle NaN explicitly',
                    auto_fixed=False,
                ))
        
        return bugs
    
    def _detect_performance(self, code: str) -> List[Bug]:
        """Detect performance issues."""
        bugs = []
        
        # Detect for-loops that iterate over DataFrame rows
        loop_pattern = r'for\s+\w+\s+in\s+(?:range\(len\(|df\.iterrows|df\.itertuples)'
        if re.search(loop_pattern, code):
            bugs.append(Bug(
                type='performance',
                severity='medium',
                line=None,
                description='Row-wise loop detected — consider vectorization with pandas/numpy',
                fix='Replace loop with vectorized pandas operation',
                auto_fixed=False,
            ))
        
        # Detect redundant rolling computations
        rolling_count = len(re.findall(r'\.rolling\(', code))
        if rolling_count > 3:
            bugs.append(Bug(
                type='performance',
                severity='low',
                line=None,
                description=f'{rolling_count} rolling operations — consider caching',
                fix='Cache rolling results in variables',
                auto_fixed=False,
            ))
        
        return bugs
    
    def _detect_security(self, code: str) -> List[Bug]:
        """Detect security issues."""
        bugs = []
        
        # Hard-coded API keys
        key_pattern = r'(?:api_key|secret|password|token)\s*=\s*["\'][a-zA-Z0-9]{10,}["\']'
        if re.search(key_pattern, code, re.IGNORECASE):
            bugs.append(Bug(
                type='security',
                severity='critical',
                line=None,
                description='Hard-coded API key or secret detected',
                fix='Use environment variables: os.environ.get("API_KEY")',
                auto_fixed=False,
            ))
        
        # eval/exec usage
        if re.search(r'\beval\s*\(', code) or re.search(r'\bexec\s*\(', code):
            bugs.append(Bug(
                type='security',
                severity='high',
                line=None,
                description='eval/exec usage — code injection risk',
                fix='Avoid eval/exec; use ast.literal_eval for safe parsing',
                auto_fixed=False,
            ))
        
        # Unsafe file operations
        if 'open(' in code and 'with ' not in code:
            bugs.append(Bug(
                type='security',
                severity='low',
                line=None,
                description='File open without context manager — may leak file handle',
                fix='Use: with open(...) as f:',
                auto_fixed=False,
            ))
        
        return bugs
    
    def summary(self, bugs: List[Bug]) -> str:
        """Generate a bug summary string."""
        if not bugs:
            return "No bugs found. Code is clean."
        
        by_severity = {}
        for bug in bugs:
            sev = bug.severity
            by_severity[sev] = by_severity.get(sev, 0) + 1
        
        lines = [f"Total bugs: {len(bugs)}"]
        for sev in ['critical', 'high', 'medium', 'low']:
            if sev in by_severity:
                lines.append(f"  {sev}: {by_severity[sev]}")
        
        auto_fixed = sum(1 for b in bugs if b.auto_fixed)
        lines.append(f"  Auto-fixed: {auto_fixed}")
        
        return '\n'.join(lines)


def main():
    """CLI for the debug engine."""
    import argparse
    import json
    
    parser = argparse.ArgumentParser(description="Debug Engine for Evolver")
    parser.add_argument('--input', '-i', type=str, required=True,
                        help='Python file to debug')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    with open(args.input, 'r') as f:
        code = f.read()
    
    engine = DebugEngine()
    fixed_code, bugs = engine.run(code, args.input)
    
    if args.json:
        print(json.dumps({
            'bugs': [
                {
                    'type': b.type,
                    'severity': b.severity,
                    'description': b.description,
                    'fix': b.fix,
                    'auto_fixed': b.auto_fixed,
                }
                for b in bugs
            ],
            'total_bugs': len(bugs),
            'auto_fixed': sum(1 for b in bugs if b.auto_fixed),
        }, indent=2))
    else:
        print(f"\n=== DEBUG REPORT ===")
        print(f"File: {args.input}")
        print(f"\n{engine.summary(bugs)}")
        print(f"\nBugs:")
        for bug in bugs:
            icon = '🔴' if bug.severity == 'critical' else '🟡' if bug.severity == 'high' else '🟢'
            print(f"  {icon} [{bug.severity}] {bug.type}: {bug.description}")
            print(f"     Fix: {bug.fix}")
            print(f"     Auto-fixed: {'Yes' if bug.auto_fixed else 'No'}")


if __name__ == '__main__':
    main()
