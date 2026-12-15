#!/usr/bin/env python3
"""
grade_eval.py — Assertion runner for subagent evals.

Automatically grades the assertions in an eval's eval_metadata.json against
the subagent's actual outputs (return value + written files), and writes
grading.json in the run directory. This replaces hand-grading.

Usage:
    python grade_eval.py --eval-dir path/to/eval-0-easy-case \\
        --run with_skill \\
        --return-file path/to/return_value.md

    python grade_eval.py --eval-dir path/to/eval-0-easy-case \\
        --run with_skill \\
        --return-string "STATUS: SUCCESS
FILE: /tmp/out.md
TL;DR:
- a
- b
- c"

Supported assertion types (see references/06-evaluation.md):
    regex        {"pattern": "...", ["path": "file to scan instead of return value"]}
    file_exists  {"path": "..."}
    file_nonempty{"path": "..."}
    regex_count  {"path": "...", "pattern": "...", "min": N}
    bullet_count {"section": "TL;DR", "expected": N}   # counts "- " bullets after the section header in the return value
    contains     {"value": "...", ["path": ...]}       # substring check
    not_contains {"value": "...", ["path": ...]}
    json_valid   {"path": "..."} or return value       # output parses as JSON

Output: grading.json in <eval-dir>/<run>/grading.json with the schema:
    {
      "expectations": [
        {"text": "...", "passed": true, "evidence": "..."}
      ]
    }

Exit codes:
    0 — all assertions passed
    1 — one or more assertions failed
    2 — usage / IO error (eval dir or metadata missing)
"""

import argparse
import json
import re
import sys
from pathlib import Path


def read_text_safe(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def count_bullets_after_section(text: str, section: str) -> int:
    """Count '- ' bullets after the first 'section:' header line."""
    lines = text.splitlines()
    in_section = False
    count = 0
    for line in lines:
        stripped = line.strip()
        if not in_section:
            if re.match(rf"^\**\s*{re.escape(section)}\s*::?\s*\**\s*$", stripped, re.IGNORECASE):
                in_section = True
            continue
        # A bullet, possibly indented
        if re.match(r"^[-*]\s+\S", line):
            count += 1
        elif stripped == "":
            continue
        else:
            # First non-bullet, non-blank line after the section ends it
            break
    return count


def grade_assertion(assertion: dict, return_value: str) -> dict:
    """Grade a single assertion. Returns the expectation record."""
    text = assertion.get("text", json.dumps(assertion, ensure_ascii=False))
    atype = assertion.get("type", "")
    path = assertion.get("path")
    target = read_text_safe(Path(path)) if path else return_value
    evidence = ""
    passed = False

    if atype == "regex":
        pattern = assertion.get("pattern", "")
        m = re.search(pattern, target, re.MULTILINE)
        passed = m is not None
        evidence = f"match: {m.group()[:120]!r}" if m else f"no match for /{pattern}/ in {'file ' + path if path else 'return value'}"

    elif atype == "contains":
        value = assertion.get("value", "")
        passed = value in target
        evidence = f"found {value!r}" if passed else f"missing {value!r} in {'file ' + path if path else 'return value'}"

    elif atype == "not_contains":
        value = assertion.get("value", "")
        passed = value not in target
        evidence = f"correctly absent: {value!r}" if passed else f"forbidden {value!r} present in {'file ' + path if path else 'return value'}"

    elif atype == "file_exists":
        p = Path(path) if path else None
        passed = p is not None and p.exists()
        evidence = f"exists: {path}" if passed else f"missing: {path}"

    elif atype == "file_nonempty":
        p = Path(path) if path else None
        passed = p is not None and p.exists() and p.stat().st_size > 0
        evidence = f"{p.stat().st_size if p and p.exists() else 0} bytes at {path}"

    elif atype == "regex_count":
        pattern = assertion.get("pattern", "")
        minimum = assertion.get("min", 1)
        found = len(re.findall(pattern, target, re.MULTILINE))
        passed = found >= minimum
        evidence = f"found {found} matches (min {minimum}) for /{pattern}/"

    elif atype == "bullet_count":
        section = assertion.get("section", "TL;DR")
        expected = assertion.get("expected", 3)
        found = count_bullets_after_section(return_value, section)
        passed = found == expected
        evidence = f"found {found} bullets in section '{section}' (expected {expected})"

    elif atype == "json_valid":
        try:
            json.loads(target)
            passed = True
            evidence = "parses as JSON"
        except (json.JSONDecodeError, ValueError) as e:
            passed = False
            evidence = f"JSON parse error: {e}"

    else:
        passed = False
        evidence = f"unknown assertion type: {atype!r} — grade by hand"

    return {"text": text, "passed": passed, "evidence": evidence}


def main():
    parser = argparse.ArgumentParser(
        description="Grade an eval's assertions against actual subagent outputs."
    )
    parser.add_argument("--eval-dir", required=True, help="Path to the eval directory (contains eval_metadata.json)")
    parser.add_argument("--run", default="with_skill", choices=["with_skill", "without_skill", "old_skill"],
                        help="Which run variant to grade (default: with_skill)")
    parser.add_argument("--return-file", default=None,
                        help="Path to a file containing the subagent's return value")
    parser.add_argument("--return-string", default=None,
                        help="The subagent's return value passed inline")
    args = parser.parse_args()

    eval_dir = Path(args.eval_dir).resolve()
    metadata_path = eval_dir / "eval_metadata.json"
    if not metadata_path.exists():
        print(f"Error: {metadata_path} not found.", file=sys.stderr)
        sys.exit(2)

    if args.return_file:
        return_value = read_text_safe(Path(args.return_file))
        if not return_value:
            print(f"Error: cannot read return value file {args.return_file}", file=sys.stderr)
            sys.exit(2)
    elif args.return_string is not None:
        return_value = args.return_string
    else:
        # Convention: the return value was saved as return_value.md inside the run dir
        default = eval_dir / args.run / "return_value.md"
        if default.exists():
            return_value = read_text_safe(default)
        else:
            print(f"Error: no return value. Pass --return-file or --return-string, "
                  f"or save the return value to {default}", file=sys.stderr)
            sys.exit(2)

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assertions = metadata.get("assertions", [])

    if not assertions:
        print(f"Warning: eval_metadata.json has no assertions. Nothing to grade — "
              f"fill the assertions array first (see references/06-evaluation.md).", file=sys.stderr)

    expectations = [grade_assertion(a, return_value) for a in assertions]

    grading = {
        "eval_id": metadata.get("eval_id"),
        "eval_name": metadata.get("eval_name"),
        "run": args.run,
        "expectations": expectations,
        "summary": {
            "total": len(expectations),
            "passed": sum(1 for e in expectations if e["passed"]),
            "failed": sum(1 for e in expectations if not e["passed"]),
        },
    }

    run_dir = eval_dir / args.run
    run_dir.mkdir(parents=True, exist_ok=True)
    out_path = run_dir / "grading.json"
    out_path.write_text(json.dumps(grading, indent=2, ensure_ascii=False), encoding="utf-8")

    s = grading["summary"]
    print(f"Graded {s['total']} assertion(s) for {eval_dir.name} [{args.run}]: "
          f"{s['passed']} passed, {s['failed']} failed")
    print(f"  Written: {out_path}")
    for e in expectations:
        icon = "PASS" if e["passed"] else "FAIL"
        print(f"  [{icon}] {e['text']}")
        if not e["passed"]:
            print(f"         evidence: {e['evidence']}")

    sys.exit(0 if s["failed"] == 0 and s["total"] > 0 else 1)


if __name__ == "__main__":
    main()
