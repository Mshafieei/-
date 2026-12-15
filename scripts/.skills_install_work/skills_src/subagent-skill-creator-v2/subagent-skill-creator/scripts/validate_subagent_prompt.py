#!/usr/bin/env python3
"""
validate_subagent_prompt.py — Lint a subagent prompt against the 8 anti-patterns
from the subagent-skill-creator skill.

Usage:
    python validate_subagent_prompt.py --input prompt.md --mode passing-prompt
    python validate_subagent_prompt.py --input SKILL.md --mode skill
    python validate_subagent_prompt.py --input prompt.md            # auto-detect
    python validate_subagent_prompt.py --input prompt.md --strict

Modes (--mode):
    skill           — full 8-check lint for a subagent SKILL.md. All checks run:
                     done-condition, output contract, failure mode, role
                     boundaries, tool list, and worklog protocol are SKILL-level
                     sections, so they are required here.
    passing-prompt  — lint for the lean per-invocation prompt the PARENT sends.
                     SKILL-level checks (done-condition, output contract,
                     failure mode, role bleeding, tool list) are SKIPPED: per
                     the over-prompting doctrine, those constraints live in the
                     SKILL.md and the passing prompt defers to them ("per your
                     skill"). Only parent-level checks run: implicit context,
                     missing Task ID, over-prompting, worklog pointer.
    auto            — (default) detect by content: YAML frontmatter or a
                     "## Worklog Protocol" heading means skill; otherwise
                     passing-prompt.

The validator checks for (mode-dependent):
1. Implicit context ("as we discussed", "the file from earlier", etc.)
   — matches inside quotation marks or fenced code blocks are skipped, so
   documentation that quotes a bad example as a negative sample is not
   flagged (use --no-skip-quoted to disable this behavior).
2. Missing done-condition (skill mode only)
3. No output contract (skill mode only)
4. Over-prompting (passing prompt >800 tokens; SKILL.md >4000 tokens)
5. Role bleeding (skill mode only)
6. Missing tool list (skill mode only)
7. No failure mode (skill mode only)
8. Worklog neglect (both modes; a warning in passing-prompt mode)
9. Missing Task ID (passing-prompt mode only — required for worklog correlation)

Exit codes (aligned with this docstring):
    0 — no issues found
    1 — warnings found
    2 — errors found (also used for any issue when --strict is set)
    3 — input file not found / unreadable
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
    r"\bper the output contract in your skill\b",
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

TASK_ID_PATTERNS = [
    r"^Task ID:.*",
    r"\btask id\b",
]

OVER_PROMPTING_THRESHOLD_TOKENS = 4000  # skill mode: navigators legitimately run long
PASSING_PROMPT_TOKEN_TARGET = 800       # passing prompts must stay lean


def estimate_tokens(text: str) -> int:
    """Rough token estimate: 1 token ≈ 4 characters."""
    return len(text) // 4


# ─────────────────────────────────────────────────────────────────────────────
# Quoted-span / code-fence masking (R2 fix)
#
# Documentation that QUOTES a bad phrase as a negative example
# (e.g., 'Never write "as we discussed"') is not a violation. We mask
# fenced code blocks and quoted spans before scanning, so matches inside
# them are never reported. Line/character positions are preserved by
# replacing masked characters with a neutral sentinel instead of deleting.
# ─────────────────────────────────────────────────────────────────────────────

MASK_CHAR = "\x00"

CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
QUOTED_SPAN_RES = [
    re.compile(r'"[^"\n]*"'),
    re.compile(r"'[^'\n]*'"),
    re.compile(r"`[^`\n]*`"),
]


def mask_quoted_and_fenced(text: str) -> str:
    """Return a copy of text where fenced blocks and quoted spans are masked."""
    masked = CODE_FENCE_RE.sub(lambda m: MASK_CHAR * len(m.group()), text)
    for qr in QUOTED_SPAN_RES:
        masked = qr.sub(lambda m: MASK_CHAR * len(m.group()), masked)
    return masked


def get_line(text: str, pos: int) -> str:
    """Return the line of text containing position pos."""
    line_start = text.rfind("\n", 0, pos) + 1
    line_end = text.find("\n", pos)
    if line_end == -1:
        line_end = len(text)
    return text[line_start:line_end].strip()


# ─────────────────────────────────────────────────────────────────────────────
# Checks
# ─────────────────────────────────────────────────────────────────────────────

def check_implicit_context(text: str, masked: str) -> list:
    """Check for implicit context references (skipping quoted/fenced spans)."""
    issues = []
    for pattern in IMPLICIT_CONTEXT_PATTERNS:
        for match in re.finditer(pattern, masked, re.IGNORECASE):
            if match.group().startswith(MASK_CHAR) or MASK_CHAR in match.group():
                continue  # inside a quoted span or code fence — documentation
            issues.append({
                "anti_pattern": "Implicit context",
                "severity": "error",
                "match": match.group(),
                "context": get_line(text, match.start()),
                "fix": "Replace with explicit content. Instead of 'as we discussed', paste the actual content. Instead of 'the file from earlier', give the absolute path.",
            })
    return issues


def check_missing_task_id(text: str) -> list:
    """Check for a Task ID (passing-prompt mode only)."""
    issues = []
    has_task_id = any(
        re.search(p, text, re.IGNORECASE | re.MULTILINE) for p in TASK_ID_PATTERNS
    )
    if not has_task_id:
        issues.append({
            "anti_pattern": "Missing Task ID",
            "severity": "error",
            "match": "(no 'Task ID:' line found)",
            "context": "",
            "fix": "Start the passing prompt with 'Task ID: <id>' (e.g., 'Task ID: 3-a'). The ID is used for worklog correlation and sibling coordination.",
        })
    return issues


def check_missing_done_condition(text: str) -> list:
    """Check for explicit done-condition (skill mode only)."""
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
    """Check for output contract (skill mode only)."""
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


def check_over_prompting(text: str, mode: str) -> list:
    """Check if the prompt is over the threshold."""
    issues = []
    tokens = estimate_tokens(text)
    if mode == "passing-prompt":
        threshold = PASSING_PROMPT_TOKEN_TARGET
        target_note = f"Doctrine target is <500 tokens for a passing prompt; warn threshold is {threshold}."
    else:
        threshold = OVER_PROMPTING_THRESHOLD_TOKENS
        target_note = f"Hard fail threshold is {threshold} tokens."
    if tokens > threshold:
        issues.append({
            "anti_pattern": "Over-prompting",
            "severity": "warning",
            "match": f"~{tokens} tokens",
            "context": f"(file is {len(text)} chars, estimated {tokens} tokens)",
            "fix": f"Move stable constraints into the SKILL.md. Keep only per-invocation specifics (Task ID, input artifacts, output path) in the passing prompt. {target_note}",
        })
    return issues


def check_role_bleeding(text: str) -> list:
    """Check for explicit role boundaries (skill mode only)."""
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
    """Check for explicit tool list (skill mode only)."""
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
    """Check for failure mode specification (skill mode only)."""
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


def check_worklog_neglect(text: str, mode: str) -> list:
    """Check for worklog protocol (skill) / worklog pointer (passing prompt)."""
    issues = []
    has_positive = any(
        re.search(p, text, re.IGNORECASE) for p in WORKLOG_PATTERNS
    )
    if not has_positive:
        issues.append({
            "anti_pattern": "Worklog neglect",
            "severity": "warning" if mode == "passing-prompt" else "warning",
            "match": "(no worklog instructions found)",
            "context": "",
            "fix": (
                "Add a worklog pointer line: 'Worklog: Read /home/z/my-project/worklog.md for prior work. Append your work record under Task ID {{task_id}} when done.'"
                if mode == "passing-prompt"
                else "Add a 'Worklog Protocol' section: read /home/z/my-project/worklog.md before starting, append your section under your Task ID when done."
            ),
        })
    return issues


# ─────────────────────────────────────────────────────────────────────────────
# Mode detection & validation
# ─────────────────────────────────────────────────────────────────────────────

def detect_mode(text: str) -> str:
    """Auto-detect skill vs passing-prompt by content markers."""
    if text.lstrip().startswith("---"):
        # YAML frontmatter → a SKILL.md
        return "skill"
    if re.search(r"^##\s+Worklog Protocol", text, re.MULTILINE):
        return "skill"
    return "passing-prompt"


def validate(text: str, mode: str, skip_quoted: bool = True) -> list:
    """Run the checks applicable to the given mode and return a list of issues."""
    masked = mask_quoted_and_fenced(text) if skip_quoted else text
    issues = []

    # Parent-level checks — both modes
    issues.extend(check_implicit_context(text, masked))
    issues.extend(check_over_prompting(text, mode))
    issues.extend(check_worklog_neglect(text, mode))

    if mode == "passing-prompt":
        issues.extend(check_missing_task_id(text))
    else:  # skill mode — SKILL-level checks
        issues.extend(check_missing_done_condition(text))
        issues.extend(check_no_output_contract(text))
        issues.extend(check_role_bleeding(text))
        issues.extend(check_missing_tool_list(text))
        issues.extend(check_no_failure_mode(text))

    # Stable ordering: errors first, then warnings; keep check order within each
    order = {c.__name__: i for i, c in enumerate([
        check_implicit_context, check_missing_task_id, check_missing_done_condition,
        check_no_output_contract, check_over_prompting, check_role_bleeding,
        check_missing_tool_list, check_no_failure_mode, check_worklog_neglect,
    ])}
    key = {"Implicit context": 0, "Missing Task ID": 1, "Missing done-condition": 2,
           "No output contract": 3, "Over-prompting": 4, "Role bleeding risk": 5,
           "Missing tool list": 6, "No failure mode": 7, "Worklog neglect": 8}
    issues.sort(key=lambda i: (i["severity"] != "error", key.get(i["anti_pattern"], 99)))
    del order
    return issues


def format_issues(issues: list, mode: str) -> str:
    """Format issues for display."""
    if not issues:
        if mode == "passing-prompt":
            return ("No issues found. The passing prompt passes all parent-level checks "
                    "(implicit context, Task ID, over-prompting, worklog pointer). "
                    "SKILL-level checks were skipped — they belong in the SKILL.md, not here.")
        return "No issues found. The prompt passes all 8 anti-pattern checks."

    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]

    lines = []
    lines.append(f"Mode: {mode}")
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
        "--mode",
        choices=["skill", "passing-prompt", "auto"],
        default="auto",
        help=("What kind of file is being linted? 'skill' runs all 8 checks; "
              "'passing-prompt' runs only parent-level checks (the SKILL.md owns "
              "done-condition/output-contract/failure-mode); 'auto' detects "
              "(default)"),
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors (exit code 2)",
    )
    parser.add_argument(
        "--no-skip-quoted",
        action="store_true",
        help=("Report matches inside quotation marks and code fences too "
              "(default: skip them, since quoted bad examples are documentation, "
              "not violations)"),
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: input file {input_path} not found.", file=sys.stderr)
        sys.exit(3)

    try:
        text = input_path.read_text(encoding="utf-8")
    except OSError as e:
        print(f"Error: cannot read {input_path}: {e}", file=sys.stderr)
        sys.exit(3)

    mode = args.mode
    if mode == "auto":
        mode = detect_mode(text)

    issues = validate(text, mode, skip_quoted=not args.no_skip_quoted)

    print(format_issues(issues, mode))

    if not issues:
        sys.exit(0)

    has_errors = any(i["severity"] == "error" for i in issues)
    has_warnings = any(i["severity"] == "warning" for i in issues)

    # Exit codes aligned with the docstring:
    #   0 = clean, 1 = warnings, 2 = errors (or any issue with --strict)
    if args.strict:
        sys.exit(2)
    if has_errors:
        sys.exit(2)
    if has_warnings:
        sys.exit(1)


if __name__ == "__main__":
    main()
