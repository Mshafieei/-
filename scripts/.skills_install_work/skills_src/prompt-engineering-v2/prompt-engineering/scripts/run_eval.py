#!/usr/bin/env python3
"""
run_eval.py — Eval runner for prompt-engineering eval sets.

Grades model outputs against the eval-set JSON schema defined in
references/06-evaluation-iteration.md §2. Deterministic assertion types are
graded automatically; `llm_judge` assertions are reported as SKIPPED unless a
judge-results file is supplied (the skill's doctrine: subjective criteria get a
separate, deliberate judge design — see §3).

Usage:
    python run_eval.py --eval-set evals.json --outputs outputs.json
    python run_eval.py --eval-set evals.json --output-dir runs/v1/
    python run_eval.py --eval-set evals.json --outputs outputs.json \\
        --judge-file judge.json

Inputs:
    --eval-set      the eval set JSON:
                    {"eval_set_name": ..., "evals": [{"id", "category",
                    "input", "expected_behavior", "assertions": [...]}]}
    --outputs       JSON object mapping eval id -> model output (string),
                    OR a JSON object mapping eval id -> {"output": "..."}.
    --output-dir    alternative to --outputs: a directory containing one file
                    per eval id (e.g., eval_001.txt with the raw output).
    --judge-file    optional JSON mapping eval id -> judge verdict
                    ({"passed": true/false, "reason": "..."}) used to grade
                    llm_judge assertions.

Supported assertion types (per the skill's schema):
    contains      {"value": "..."}
    not_contains  {"value": "..."}
    regex         {"pattern": "..."}
    json_valid    (no value)
    json_field    {"path": "$.field", "value": expected}
    length_lt     {"value": N}
    language      {"value": "en" | "fa" | "zh" | ...}   (script heuristic)
    llm_judge     {"criteria": "..."}                   (graded via --judge-file)

Output:
    results.json next to the eval set (or --out), plus a console summary with
    per-category pass rates (per §4: overall scores hide category regressions).

Exit codes:
    0 — all graded assertions passed
    1 — one or more failed
    2 — usage / IO error
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Unicode script ranges for the language heuristic
SCRIPT_RANGES = {
    "ar": [(0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)],  # incl. Persian/Arabic
    "he": [(0x0590, 0x05FF)],
    "ru": [(0x0400, 0x04FF)],
    "zh": [(0x4E00, 0x9FFF), (0x3400, 0x4DBF)],
    "ja": [(0x3040, 0x30FF)],
    "ko": [(0xAC00, 0xD7AF), (0x1100, 0x11FF)],
    "devanagari": [(0x0900, 0x097F)],
    "th": [(0x0E00, 0x0E7F)],
}


def detect_language(text: str) -> str:
    """Crude script-based language detection: the dominant non-Latin script, or 'en'."""
    counts = {}
    for lang, ranges in SCRIPT_RANGES.items():
        counts[lang] = sum(1 for ch in text if any(lo <= ord(ch) <= hi for lo, hi in ranges))
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    best = max(counts, key=counts.get)
    if counts[best] > latin:
        return best
    return "en"


def json_field_lookup(obj, path: str):
    """Minimal JSON-path lookup supporting $.a.b and $.a[0].b."""
    if path.startswith("$"):
        path = path[1:]
    tokens = re.findall(r"\.([^.\[\]]+)|\[(\d+)\]", path)
    cur = obj
    for name, idx in tokens:
        if name:
            if isinstance(cur, dict) and name in cur:
                cur = cur[name]
            else:
                return False, None
        else:
            try:
                cur = cur[int(idx)]
            except (IndexError, TypeError, ValueError):
                return False, None
    return True, cur


def grade_assertion(a: dict, output: str, judge_verdicts: dict, eval_id: str) -> dict:
    atype = a.get("type", "")
    text = a.get("text") or a.get("criteria") or json.dumps(a, ensure_ascii=False)
    passed, evidence, skipped = False, "", False

    if atype == "contains":
        passed = a.get("value", "") in output
        evidence = f"found {a.get('value')!r}" if passed else f"missing {a.get('value')!r}"
    elif atype == "not_contains":
        passed = a.get("value", "") not in output
        evidence = f"correctly absent: {a.get('value')!r}" if passed else f"forbidden {a.get('value')!r} present"
    elif atype == "regex":
        m = re.search(a.get("pattern", ""), output, re.MULTILINE)
        passed = m is not None
        evidence = f"match: {m.group()[:100]!r}" if m else "no match"
    elif atype == "json_valid":
        try:
            json.loads(output)
            passed, evidence = True, "parses as JSON"
        except (json.JSONDecodeError, ValueError) as e:
            evidence = f"JSON parse error: {e}"
    elif atype == "json_field":
        try:
            obj = json.loads(output)
        except (json.JSONDecodeError, ValueError) as e:
            evidence = f"output not JSON: {e}"
        else:
            ok, val = json_field_lookup(obj, a.get("path", "$"))
            if not ok:
                evidence = f"path {a.get('path')} not found"
            else:
                passed = val == a.get("value")
                evidence = f"{a.get('path')} = {val!r} (expected {a.get('value')!r})"
    elif atype == "length_lt":
        passed = len(output) < a.get("value", 0)
        evidence = f"length {len(output)} (limit {a.get('value')})"
    elif atype == "language":
        detected = detect_language(output)
        expected = a.get("value", "en")
        # Persian ('fa') shares the Arabic script block — accept both labels
        passed = detected == expected or (expected in ("fa", "ar") and detected == "ar")
        evidence = f"detected {detected}, expected {expected}"
    elif atype == "llm_judge":
        v = judge_verdicts.get(eval_id)
        if v is None:
            skipped = True
            evidence = "no judge verdict supplied (pass --judge-file or design a judge per §3)"
        else:
            passed = bool(v.get("passed"))
            evidence = f"judge: {v.get('reason', '')}"
    else:
        skipped = True
        evidence = f"unknown assertion type {atype!r}"

    return {"text": text, "type": atype, "passed": passed, "skipped": skipped, "evidence": evidence}


def load_outputs(args) -> dict:
    if args.outputs:
        raw = json.loads(Path(args.outputs).read_text(encoding="utf-8"))
        return {k: (v if isinstance(v, str) else v.get("output", "")) for k, v in raw.items()}
    d = Path(args.output_dir)
    out = {}
    for f in sorted(d.iterdir()):
        if f.is_file():
            out[f.stem] = f.read_text(encoding="utf-8", errors="replace")
    return out


def main():
    parser = argparse.ArgumentParser(description="Run an eval set against recorded model outputs.")
    parser.add_argument("--eval-set", required=True, help="Path to the eval set JSON")
    parser.add_argument("--outputs", default=None, help="JSON mapping eval id -> output text")
    parser.add_argument("--output-dir", default=None, help="Directory with one output file per eval id")
    parser.add_argument("--judge-file", default=None, help="JSON mapping eval id -> {'passed': bool, 'reason': str}")
    parser.add_argument("--out", default=None, help="Results output path (default: <eval-set dir>/results.json)")
    args = parser.parse_args()

    if not args.outputs and not args.output_dir:
        print("Error: pass --outputs or --output-dir.", file=sys.stderr)
        sys.exit(2)

    eval_set_path = Path(args.eval_set)
    if not eval_set_path.exists():
        print(f"Error: eval set {eval_set_path} not found.", file=sys.stderr)
        sys.exit(2)

    try:
        eval_set = json.loads(eval_set_path.read_text(encoding="utf-8"))
        outputs = load_outputs(args)
        judge_verdicts = (
            json.loads(Path(args.judge_file).read_text(encoding="utf-8")) if args.judge_file else {}
        )
    except (json.JSONDecodeError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)

    evals = eval_set.get("evals", [])
    results = []
    category_stats = {}

    for ev in evals:
        ev_id = ev.get("id")
        category = ev.get("category", "uncategorized")
        output = outputs.get(ev_id)
        if output is None:
            results.append({"id": ev_id, "category": category, "error": "no output recorded for this eval id"})
            stats = category_stats.setdefault(category, {"total": 0, "passed": 0, "failed": 0, "skipped": 0})
            stats["total"] += 1
            stats["failed"] += 1
            continue
        graded = [grade_assertion(a, output, judge_verdicts, ev_id) for a in ev.get("assertions", [])]
        stats = category_stats.setdefault(category, {"total": 0, "passed": 0, "failed": 0, "skipped": 0})
        for g in graded:
            stats["total"] += 1
            if g["skipped"]:
                stats["skipped"] += 1
            elif g["passed"]:
                stats["passed"] += 1
            else:
                stats["failed"] += 1
        results.append({"id": ev_id, "category": category, "input": ev.get("input", ""),
                        "expected_behavior": ev.get("expected_behavior", ""),
                        "assertions": graded})

    summary = {
        "eval_set_name": eval_set.get("eval_set_name", eval_set_path.stem),
        "total_evals": len(evals),
        "by_category": category_stats,
    }
    out_path = Path(args.out) if args.out else eval_set_path.parent / "results.json"
    out_path.write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False),
                        encoding="utf-8")

    print(f"Eval run complete: {out_path}")
    print(f"\n{'Category':<18} {'Pass':>6} {'Fail':>6} {'Skip':>6} {'Rate':>8}")
    print("-" * 48)
    total_pass = total_fail = total_skip = 0
    for cat, s in sorted(category_stats.items()):
        graded = s["passed"] + s["failed"]
        rate = f"{(s['passed'] / graded * 100):.0f}%" if graded else "n/a"
        print(f"{cat:<18} {s['passed']:>6} {s['failed']:>6} {s['skipped']:>6} {rate:>8}")
        total_pass += s["passed"]; total_fail += s["failed"]; total_skip += s["skipped"]
    graded = total_pass + total_fail
    print("-" * 48)
    print(f"{'TOTAL':<18} {total_pass:>6} {total_fail:>6} {total_skip:>6} "
          f"{(total_pass / graded * 100 if graded else 0):>7.0f}%")
    if total_skip:
        print(f"\n{total_skip} assertion(s) skipped (llm_judge without --judge-file).")
    print("\nFailing assertions:")
    any_fail = False
    for r in results:
        for g in r.get("assertions", []):
            if not g["passed"] and not g["skipped"]:
                any_fail = True
                print(f"  [{r['id']} / {r['category']}] {g['text']}")
                print(f"      evidence: {g['evidence']}")
    if not any_fail:
        print("  (none)")

    sys.exit(0 if total_fail == 0 and graded > 0 else 1)


if __name__ == "__main__":
    main()
