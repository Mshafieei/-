#!/usr/bin/env python3
"""
debug_engine.py — Bug detection and auto-fix engine for Python code.

Detects seven classes of bug:

    1. Syntax errors        (ast.parse failures)
    2. Look-ahead bias      (``close[0]``, ``shift(-1)``)
    3. Division by zero     (``/ 0``, ``% 0`` literals)
    4. Missing imports      (names used but never imported/defined)
    5. NaN propagation       (``.rolling(...)`` without ``min_periods``)
    6. Performance issues   (``df.iterrows()`` / ``df.apply``)
    7. Security             (hard-coded secrets, ``eval`` / ``exec``)

Auto-fixes:
    * Look-ahead bias:  ``close[0]`` -> ``close[1]``
    * Missing imports:  append ``import <name>`` at the top of the module

Returns ``(fixed_code, bugs_list)`` where each bug has: type, severity,
line, description, fix, auto_fixed.

Usage (CLI):
    python debug_engine.py --input strategy.py --fix --json

Usage (module):
    from debug_engine import DebugEngine
    fixed, bugs = DebugEngine().run(open("strategy.py").read())
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

SEVERITIES = ("critical", "high", "medium", "low")


@dataclass
class Bug:
    """A detected bug."""
    type: str
    severity: str
    line: Optional[int]
    description: str
    fix: str
    auto_fixed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the bug to a dictionary."""
        return asdict(self)


class DebugEngine:
    """Finds and fixes bugs in Python source code."""

    _RE_LOOKAHEAD_BRACKET = re.compile(r'([A-Za-z_]\w*)\[0\]')
    _RE_SHIFT_NEG = re.compile(r'\.shift\(\s*-\s*\d+\s*\)')
    _RE_DIV_ZERO = re.compile(r'/\s*0(?!\d)')
    _RE_MOD_ZERO = re.compile(r'%\s*0(?!\d)')
    _RE_ROLLING = re.compile(r'\.rolling\([^)]*\)')
    _RE_ITERROWS = re.compile(r'\.iterrows\(\)')
    _RE_APPLY = re.compile(r'\.apply\(')
    _RE_EVAL_EXEC = re.compile(r'\b(eval|exec)\s*\(')
    _RE_SECRET = re.compile(
        r'(api_key|secret|password|token|passwd)\s*=\s*[\'"][^\'"]{6,}[\'"]',
        re.IGNORECASE,
    )

    def __init__(self, apply_fixes: bool = False) -> None:
        self.apply_fixes = apply_fixes

    def run(self, code: str, filepath: str = "<unknown>"
            ) -> Tuple[str, List[Bug]]:
        """Debug Python source; returns (fixed_code, bugs_found).

        Args:
            code: Source code to debug.
            filepath: Filename used for reporting only.

        Returns:
            Tuple of (fixed_code, bugs_list).
        """
        bugs: List[Bug] = []
        fixed = code
        syntax_bug = self._check_syntax(fixed, filepath)
        if syntax_bug is not None:
            bugs.append(syntax_bug)
            return fixed, bugs  # cannot proceed without a parseable tree
        fixed, b = self._detect_lookahead(fixed); bugs.extend(b)
        fixed, b = self._detect_divzero(fixed); bugs.extend(b)
        fixed, b = self._detect_missing_imports(fixed); bugs.extend(b)
        fixed, b = self._detect_nan_propagation(fixed); bugs.extend(b)
        fixed, b = self._detect_performance(fixed); bugs.extend(b)
        fixed, b = self._detect_security(fixed); bugs.extend(b)
        return fixed, bugs

    def _check_syntax(self, code: str, filepath: str) -> Optional[Bug]:
        """Validate syntax with ast.parse; return a Bug if invalid."""
        try:
            ast.parse(code)
            return None
        except SyntaxError as exc:
            return Bug("syntax_error", "critical", exc.lineno,
                      f"SyntaxError: {exc.msg}",
                      "Manually correct the syntax error before re-running.")

    def _detect_lookahead(self, code: str) -> Tuple[str, List[Bug]]:
        """Detect ``close[0]`` and ``.shift(-N)`` look-ahead-bias patterns."""
        bugs: List[Bug] = []
        new_lines: List[str] = []
        for idx, line in enumerate(code.splitlines(keepends=True), start=1):
            if self._RE_SHIFT_NEG.search(line):
                bugs.append(Bug("lookahead_bias", "critical", idx,
                                "Negative shift (.shift(-N)) peeks at future data.",
                                "Replace with .shift(N) (positive) or remove."))
            matches = list(self._RE_LOOKAHEAD_BRACKET.finditer(line))
            for m in matches:
                bugs.append(Bug("lookahead_bias", "high", idx,
                                f"Look-ahead bias: '{m.group(0)}' uses index 0 "
                                "(current/future bar); use [1] for previous bar.",
                                f"Changed '{m.group(0)}' -> '{m.group(1)}[1]'",
                                auto_fixed=self.apply_fixes))
            if matches and self.apply_fixes:
                line = self._RE_LOOKAHEAD_BRACKET.sub(
                    lambda m: f"{m.group(1)}[1]", line)
            new_lines.append(line)
        return "".join(new_lines), bugs

    def _detect_divzero(self, code: str) -> Tuple[str, List[Bug]]:
        """Detect literal division/modulo by zero."""
        bugs: List[Bug] = []
        for idx, line in enumerate(code.splitlines(), start=1):
            if self._RE_DIV_ZERO.search(line):
                bugs.append(Bug("division_by_zero", "high", idx,
                                "Literal division by zero (/ 0).",
                                "Guard divisor or use try/except ZeroDivisionError."))
            if self._RE_MOD_ZERO.search(line):
                bugs.append(Bug("division_by_zero", "high", idx,
                                "Literal modulo by zero (% 0).",
                                "Guard divisor before modulo operation."))
        return code, bugs

    @staticmethod
    def _collect_names(target: ast.expr, sink: set[str]) -> None:
        """Recursively collect bound names from an assignment target."""
        if isinstance(target, ast.Name):
            sink.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                DebugEngine._collect_names(elt, sink)
        elif isinstance(target, ast.Starred):
            DebugEngine._collect_names(target.value, sink)

    def _detect_missing_imports(self, code: str) -> Tuple[str, List[Bug]]:
        """Detect names used but never imported, defined, or bound in scope."""
        bugs: List[Bug] = []
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return code, bugs

        defined: set[str] = set()
        imported: List[str] = []
        used: Dict[str, int] = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
                defined.add(node.name)
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        defined.add(tgt.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(
                    node.target, ast.Name):
                defined.add(node.target.id)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    defined.add(alias.asname or alias.name.split(".")[0])
                    imported.append(f"import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for alias in node.names:
                    defined.add(alias.asname or alias.name)
                    imported.append(f"from {mod} import {alias.name}")

        # Collect in-scope local bindings to avoid false positives.
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                a = node.args
                for arg in list(a.args) + list(a.posonlyargs) + \
                        list(a.kwonlyargs) + ([a.vararg] if a.vararg else []) \
                        + ([a.kwarg] if a.kwarg else []):
                    if arg is not None:
                        defined.add(arg.arg)
            elif isinstance(node, ast.For):
                self._collect_names(node.target, defined)
            elif isinstance(node, ast.comprehension):
                self._collect_names(node.target, defined)
            elif isinstance(node, ast.With):
                for item in node.items:
                    if item.optional_vars is not None:
                        self._collect_names(item.optional_vars, defined)
            elif isinstance(node, ast.NamedExpr):
                self._collect_names(node.target, defined)

        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used[node.id] = getattr(node, "lineno", 0)

        builtin_like = set(dir(__builtins__)) if isinstance(
            __builtins__, dict) else set(dir(__builtins__))
        missing = sorted(
            n for n in used
            if n not in defined and n not in builtin_like and not n.startswith("_"))

        if not missing:
            return code, bugs
        existing = {stmt.split()[-1].split(".")[-1] for stmt in imported}
        truly_missing = [n for n in missing if n not in existing]
        for name in truly_missing:
            bugs.append(Bug("missing_import", "medium", used.get(name, 0) or None,
                            f"Name '{name}' is used but never imported or defined.",
                            f"Add 'import {name}' at the top of the module.",
                            auto_fixed=self.apply_fixes))
        if self.apply_fixes and truly_missing:
            code = "\n".join(f"import {n}" for n in truly_missing) + "\n" + code
        return code, bugs

    def _detect_nan_propagation(self, code: str) -> Tuple[str, List[Bug]]:
        """Flag ``.rolling(...)`` calls without ``min_periods``."""
        bugs: List[Bug] = []
        for idx, line in enumerate(code.splitlines(), start=1):
            for m in self._RE_ROLLING.finditer(line):
                inner = m.group(0)
                if "min_periods" not in inner:
                    bugs.append(Bug("nan_propagation", "medium", idx,
                                    f"'{inner}' omits min_periods; early values are NaN.",
                                    "Add min_periods= to the rolling() call."))
        return code, bugs

    def _detect_performance(self, code: str) -> Tuple[str, List[Bug]]:
        """Flag row-wise iteration / .apply on DataFrames."""
        bugs: List[Bug] = []
        for idx, line in enumerate(code.splitlines(), start=1):
            if self._RE_ITERROWS.search(line):
                bugs.append(Bug("performance", "medium", idx,
                                "iterrows() is slow; prefer vectorized operations.",
                                "Replace with vectorized pandas/numpy ops."))
            if self._RE_APPLY.search(line):
                bugs.append(Bug("performance", "low", idx,
                                ".apply() may be slow; consider vectorization.",
                                "Replace with vectorized ops where possible."))
        return code, bugs

    def _detect_security(self, code: str) -> Tuple[str, List[Bug]]:
        """Flag eval/exec and hard-coded secrets."""
        bugs: List[Bug] = []
        for idx, line in enumerate(code.splitlines(), start=1):
            m = self._RE_EVAL_EXEC.search(line)
            if m:
                bugs.append(Bug("security", "critical", idx,
                                f"Unsafe call '{m.group(1)}()' detected.",
                                f"Replace {m.group(1)}() with a safe parser."))
            if self._RE_SECRET.search(line):
                bugs.append(Bug("security", "high", idx,
                                "Hard-coded secret credential detected.",
                                "Move the secret to an environment variable."))
        return code, bugs


def debug_code(code: str, apply_fixes: bool = False) -> Tuple[str, List[Bug]]:
    """One-shot helper: returns (fixed_code, bugs)."""
    return DebugEngine(apply_fixes=apply_fixes).run(code)


def _build_parser() -> argparse.ArgumentParser:
    """Construct the argparse CLI parser."""
    parser = argparse.ArgumentParser(
        prog="debug_engine",
        description="Detect and auto-fix bugs in Python source.",
    )
    parser.add_argument("--input", required=True, help="Python file to debug.")
    parser.add_argument("--fix", action="store_true",
                        help="Apply auto-fixes to the source.")
    parser.add_argument("--json", dest="as_json", action="store_true",
                        help="Emit bug report as JSON.")
    parser.add_argument("--output", default=None,
                        help="Optional path for fixed output.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point; returns exit code (0 success, 1 error)."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not os.path.isfile(args.input):
        print(f"Error: input file not found: {args.input}",
              file=sys.stderr, flush=True)
        return 1
    try:
        with open(args.input, "r", encoding="utf-8") as fh:
            source = fh.read()
    except OSError as exc:
        print(f"Error reading file: {exc}", file=sys.stderr, flush=True)
        return 1

    engine = DebugEngine(apply_fixes=args.fix)
    fixed, bugs = engine.run(source, args.input)

    if args.as_json:
        report = {"file": args.input, "bug_count": len(bugs),
                  "bugs": [b.to_dict() for b in bugs]}
        print(json.dumps(report, indent=2, default=str))
    else:
        print(f"Found {len(bugs)} bug(s) in {args.input}:")
        for b in bugs:
            tag = "[FIXED]" if b.auto_fixed else "[BUG] "
            print(f"  {tag} L{b.line or '?':>4} {b.severity:<8} "
                  f"{b.type:<16} {b.description}")
            if b.fix:
                print(f"         fix: {b.fix}")

    if args.fix and args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(fixed)
            print(f"Fixed code written to {args.output}", flush=True)
        except OSError as exc:
            print(f"Error writing fixed output: {exc}", file=sys.stderr, flush=True)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
