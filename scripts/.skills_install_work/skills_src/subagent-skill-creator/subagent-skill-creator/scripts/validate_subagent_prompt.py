#!/usr/bin/env python3
"""
validate_subagent_prompt.py — Lint a subagent prompt (passing prompt or SKILL.md)
against the 8 anti-patterns from the subagent-skill-creator skill.

Usage:
    python validate_subagent_prompt.py --input prompt.md
    python validate_subagent_prompt.py --input SKILL.md
    python validate_subagent_prompt.py --input prompt.md --strict

The validator checks for:
1. Implicit context ("as we discussed", "the file from earlier", etc.)
2. Missing done-condition (no clear stopping rule)
3. No output contract (no STATUS/FILE/TL;DR spec)
4. Over-prompting (file >2000 tokens for a simple task)
5. Role bleeding (no "NOT responsible for" list)
6. Missing tool list (no explicit allowed/forbidden tools)
7. No failure mode (no diagnostic specification)
8. Worklog neglect (no worklog read/append instructions)

Exit codes:
    0 — no issues found
    1 — issues found (warnings)
    2 — issues found (errors, with --strict)
"""

import argparse
import re
import sys
from pathlib import Path


# Anti-pattern detectors

IMPLICIT_CONTEXT_PATTERNS = [
    r"\bas we discussed\b",
    r"\bas mentioned (earlier|before|above)\b",
    r"\bthe file from earlier\b",
    r"\bbased on our conversation\b",
    r"\bfrom the (user's )?request\b(?! —|:)",  # "from the request" without explicit content
    r"\bper our (chat|discussion|conversation)\b",
    r"\byou (already )?know\b",
    r"\bas usual\b",
    r"\blike (we |you )?(did|do) (before|earlier)\b",
]

DONE_CONDITION_POSITIVE_PATTERNS = [
    r"\bdone[- ]condition\b",
    r"\bwhen (all|every|each)\b.*\b(true|met|complete)\b",
    r"\bthe task is complete when\b",
    r"\bstopping (rule|condition|criterion)\b",
    r"\bstop after\b",
    r"\breturn when\b",
    r"\bmax(imum)? \d+ (sources?|searches?|iterations?|attempts?)\b",
    r"\b\d+[- ]\d+ sources?\b",
    r"\bfind \d+[- ]\d+ sources?\b",
]

OUTPUT_CONTRACT_PATTERNS = [
    r"\bSTATUS:\s*(SUCCESS|FAILURE)\b",
    r"\bFILE:\s*<",
    r"\bTL;?DR\b",
    r"\boutput contract\b",
    r"\breturn format\b",
    r"\breturn value\b.*:",
]

ROLE_BLEEDING_POSITIVE_PATTERNS = [
    r"\bNOT responsible for\b",
    r"\bnot your (job|responsibility)\b",
    r"\bdo not (expand|extend) your scope\b",
    r"\boutside (your|the) scope\b",
    r"\bforbidden\b.*\bresponsibility\b",
]

TOOL_LIST_PATTERNS = [
    r"\b(allowed|permitted) tools?\b",
    r"\b(forbidden|prohibited) tools?\b",
    r"\btools? & skills?\b",
    r"\btools?:\s*$",
]

FAILURE_MODE_PATTERNS = [
    r"\bfailure[- ]mode\b",
    r"\bif .+ (fails?|cannot|cannot be completed)\b.*return",
    r"\bdiagnostic\b",
    r"\breturn.*STATUS:\s*FAILURE\b",
    r"\bif .+ missing\b.*return",
]

WORKLOG_PATTERNS = [
    r"\bworklog\b",
    r"/home/z/my-project/worklog\.md",
    r"\bappend.*(worklog|task id)\b",
    r"\bread.*worklog\b",
]

OVER_PROMPTING_THRESHOLD_TOKENS = 2000  # rough estimate: 1 token ≈ 4 chars


def estimate_tokens(text: str) -> int:
    """Rough token estimate: 1 token ≈ 4 characters."""
    return len(text) // 4


def check_implicit_context(text: str) -> list:
    """Check for implicit context references."""
    issues = []
    for pattern in IMPLICIT_CONTEXT_PATTERNS:
        matches = re.finditer(pattern, text, re.IGNORECASE)
        for match in matches:
            # Get surrounding context (the line)
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            if line_end == -1:
                line_end = len(text)
            line = text[line_start:line_end].strip()
            issues.append({
                "anti_pattern": "Implicit context",
                "severity": "error",
                "match": match.group(),
                "context": line,
                "fix": "Replace with explicit content. Instead of 'as we discussed', paste the actual content. Instead of 'the file from earlier', give the absolute path.",
            })
    return issues


def check_missing_done_condition(text: str) -> list:
    """Check for explicit done-condition."""
    issues = []
    has_positive = any(
        re.search(p, text, re.IGNORECASE) for p in DONE_CONDITION_POSITIVE_PATTERNS
    )
    if not has_positive:
        issues.append({
            "anti_pattern": "Missing done-condition",
            "severity": "error",
            "match": "(no done-condition found)",
            "context": "",
            "fix": "Add a 'Done-condition' section specifying when the task is complete. Use counts ('3 sources'), quality bars ('at least 2 peer-reviewed'), or time bounds ('30 minutes').",
        })
    return issues


def check_no_output_contract(text: str) -> list:
    """Check for output contract."""
    issues = []
    has_positive = any(
        re.search(p, text, re.IGNORECASE) for p in OUTPUT_CONTRACT_PATTERNS
    )
    if not has_positive:
        issues.append({
            "anti_pattern": "No output contract",
            "severity": "error",
            "match": "(no output contract found)",
            "context": "",
            "fix": "Add an 'Output Contract' section specifying the exact return format. Use STATUS: SUCCESS|FAILURE, FILE: <path>, and a 3-bullet TL;DR.",
        })
    return issues


def check_over_prompting(text: str) -> list:
    """Check if the prompt is over the threshold."""
    issues = []
    tokens = estimate_tokens(text)
    if tokens > OVER_PROMPTING_THRESHOLD_TOKENS:
        issues.append({
            "anti_pattern": "Over-prompting",
            "severity": "warning",
            "match": f"~{tokens} tokens",
            "context": f"(file is {len(text)} chars, estimated {tokens} tokens)",
            "fix": f"Move stable constraints into the SKILL.md. Keep only per-invocation specifics (Task ID, input artifacts, output path) in the passing prompt. Target <500 tokens for the passing prompt.",
        })
    return issues


def check_role_bleeding(text: str) -> list:
    """Check for explicit role boundaries."""
    issues = []
    has_positive = any(
        re.search(p, text, re.IGNORECASE) for p in ROLE_BLEEDING_POSITIVE_PATTERNS
    )
    if not has_positive:
        issues.append({
            "anti_pattern": "Role bleeding risk",
            "severity": "warning",
            "match": "(no 'NOT responsible for' list found)",
            "context": "",
            "fix": "Add a 'NOT responsible for' list to the role section. This pre-empts scope creep where the subagent tries to do the parent's job.",
        })
    return issues


def check_missing_tool_list(text: str) -> list:
    """Check for explicit tool list."""
    issues = []
    has_positive = any(
        re.search(p, text, re.IGNORECASE | re.MULTILINE) for p in TOOL_LIST_PATTERNS
    )
    if not has_positive:
        issues.append({
            "anti_pattern": "Missing tool list",
            "severity": "warning",
            "match": "(no allowed/forbidden tools list found)",
            "context": "",
            "fix": "Add a 'Tools & Skills' section listing allowed and forbidden tools. Without this, the subagent may use tools you don't expect.",
        })
    return issues


def check_no_failure_mode(text: str) -> list:
    """Check for failure mode specification."""
    issues = []
    has_positive = any(
        re.search(p, text, re.IGNORECASE) for p in FAILURE_MODE_PATTERNS
    )
    if not has_positive:
        issues.append({
            "anti_pattern": "No failure mode",
            "severity": "error",
            "match": "(no failure-mode specification found)",
            "context": "",
            "fix": "Add a 'Failure-mode' section listing failure conditions and the diagnostic to return for each. This prevents hangs and empty returns.",
        })
    return issues


def check_worklog_neglect(text: str) -> list:
    """Check for worklog protocol."""
    issues = []
    has_positive = any(
        re.search(p, text, re.IGNORECASE) for p in WORKLOG_PATTERNS
    )
    if not has_positive:
        issues.append({
            "anti_pattern": "Worklog neglect",
            "severity": "warning",
            "match": "(no worklog instructions found)",
            "context": "",
            "fix": "Add a 'Worklog Protocol' section: read /home/z/my-project/worklog.md before starting, append your section under your Task ID when done.",
        })
    return issues


def validate(text: str) -> list:
    """Run all checks and return a list of issues."""
    issues = []
    issues.extend(check_implicit_context(text))
    issues.extend(check_missing_done_condition(text))
    issues.extend(check_no_output_contract(text))
    issues.extend(check_over_prompting(text))
    issues.extend(check_role_bleeding(text))
    issues.extend(check_missing_tool_list(text))
    issues.extend(check_no_failure_mode(text))
    issues.extend(check_worklog_neglect(text))
    return issues


def format_issues(issues: list) -> str:
    """Format issues for display."""
    if not issues:
        return "No issues found. The prompt passes all 8 anti-pattern checks."

    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]

    lines = []
    lines.append(f"Found {len(errors)} error(s) and {len(warnings)} warning(s):\n")

    for i, issue in enumerate(issues, 1):
        icon = "ERROR" if issue["severity"] == "error" else "WARN "
        lines.append(f"{i}. [{icon}] {issue['anti_pattern']}")
        if issue["match"]:
            lines.append(f"   Match: {issue['match']}")
        if issue["context"]:
            lines.append(f"   Context: {issue['context']}")
        lines.append(f"   Fix: {issue['fix']}")
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Lint a subagent prompt against the 8 anti-patterns."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to the prompt file (passing prompt or SKILL.md)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors (exit code 2 instead of 1)",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: input file {input_path} not found.", file=sys.stderr)
        sys.exit(3)

    text = input_path.read_text(encoding="utf-8")
    issues = validate(text)

    print(format_issues(issues))

    if not issues:
        sys.exit(0)

    has_errors = any(i["severity"] == "error" for i in issues)
    has_warnings = any(i["severity"] == "warning" for i in issues)

    if has_errors:
        sys.exit(2 if args.strict else 1)
    elif has_warnings:
        sys.exit(2 if args.strict else 0)


if __name__ == "__main__":
    main()
