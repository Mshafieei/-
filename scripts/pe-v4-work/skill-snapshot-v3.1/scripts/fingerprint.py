#!/usr/bin/env python3
"""
fingerprint.py — Behavioral fingerprinter for prompt-engineering eval sets.

Companion to run_eval.py (references/06-evaluation-iteration.md §9). A
prompt's identity is its behavior on the golden set, not its text: this
script grades recorded outputs with the exact eval-set schema and
assertion semantics run_eval.py uses (it imports the grader from it),
then reduces the run to a fingerprint:

    per case:  {id, passed, digest}
               digest = sha1 hex of the normalized output text
               (lowercase, whitespace runs collapsed to single
               spaces, stripped, first 256 chars)
    overall:   pass_vector  — one bit per case, in eval-set order
               total_hash   — sha1 hex over the concatenated
                              per-case digests

A case passes only when every assertion passes; skipped llm_judge
assertions (no --judge-file) count as not passing. A missing output is
a deterministic failed bit, mirroring run_eval's "no output recorded"
error entry. The output file carries no timestamps, so identical inputs
produce a byte-identical fingerprint.json and reruns can be diffed
directly.

Usage:
    python fingerprint.py --eval-set evals.json --outputs outputs.json
    python fingerprint.py --eval-set evals.json --outputs outputs.json \\
        --baseline baseline-fingerprint.json

Inputs (same formats as run_eval.py):
    --eval-set    the eval set JSON: {"eval_set_name": ..., "evals":
                  [{"id", "category", "input", "expected_behavior",
                  "assertions": [...]}]}
    --outputs     JSON mapping eval id -> model output (string), OR
                  eval id -> {"output": "..."}.
    --judge-file  optional JSON mapping eval id -> {"passed": bool,
                  "reason": str} for llm_judge assertions (same
                  semantics as run_eval.py).
    --baseline    a fingerprint.json from an earlier run; prints a
                  drift report on top of writing the new fingerprint.
                  Read before the new fingerprint is written, so
                  --baseline may point at the default output path
                  (capture baseline, then re-run with --baseline
                  <that path> after each edit).

Output:
    fingerprint.json next to the eval set (or --out): eval_set_name,
    cases, pass_vector, total_hash — nothing time-dependent.

Exit codes:
    0 — no drift (or no --baseline given)
    1 — drift detected (bit flip, digest change, case-set change)
    2 — usage / IO error
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

# Import the grader from the sibling runner so assertion semantics stay
# identical — same file formats, same pass/fail rules, one source of truth.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import grade_assertion


def normalize(text: str) -> str:
    """Lowercase, collapse whitespace runs to single spaces, strip, cap at 256 chars."""
    return " ".join(text.lower().split())[:256]


def digest_of(text: str) -> str:
    """sha1 hex of the normalized output text."""
    return hashlib.sha1(normalize(text).encode("utf-8")).hexdigest()


def load_outputs(path: str) -> dict:
    """Same convention as run_eval.py: id -> string, or id -> {"output": "..."}."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: (v if isinstance(v, str) else v.get("output", "")) for k, v in raw.items()}


def build_fingerprint(eval_set: dict, outputs: dict, judge_verdicts: dict) -> dict:
    """Grade every case and reduce the run to {cases, pass_vector, total_hash}."""
    cases = []
    for ev in eval_set.get("evals", []):
        ev_id = ev.get("id")
        output = outputs.get(ev_id)
        if output is None:
            cases.append({"id": ev_id, "passed": False, "digest": digest_of("")})
            continue
        graded = [grade_assertion(a, output, judge_verdicts, ev_id)
                  for a in ev.get("assertions", [])]
        cases.append({"id": ev_id, "passed": all(g["passed"] for g in graded),
                      "digest": digest_of(output)})
    pass_vector = [1 if c["passed"] else 0 for c in cases]
    total_hash = hashlib.sha1(
        "".join(c["digest"] for c in cases).encode("utf-8")).hexdigest()
    return {"eval_set_name": eval_set.get("eval_set_name", ""),
            "cases": cases, "pass_vector": pass_vector, "total_hash": total_hash}


def drift_report(current: dict, baseline: dict):
    """Compare two fingerprints. Returns (report_lines, has_drift)."""
    cur = {c["id"]: c for c in current.get("cases", [])}
    base = {c["id"]: c for c in baseline.get("cases", [])}

    newly_failing = [i for i in base if i in cur
                     and base[i]["passed"] and not cur[i]["passed"]]
    newly_passing = [i for i in base if i in cur
                     and not base[i]["passed"] and cur[i]["passed"]]
    digest_changed = [i for i in base if i in cur
                      and base[i]["digest"] != cur[i]["digest"]
                      and base[i]["passed"] == cur[i]["passed"]]
    added = [i for i in cur if i not in base]
    removed = [i for i in base if i not in cur]

    lines = ["Fingerprint drift report",
             "  baseline: {} cases, total_hash {}".format(
                 len(base), baseline.get("total_hash")),
             "  current:  {} cases, total_hash {}".format(
                 len(cur), current.get("total_hash"))]

    def block(label, ids):
        lines.append("  {}: {}".format(label, ", ".join(ids) if ids else "(none)"))

    block("newly failing (bit 1 -> 0)", newly_failing)
    block("newly passing (bit 0 -> 1)", newly_passing)
    block("digest changed (pass bit unchanged)", digest_changed)
    block("cases added", added)
    block("cases removed", removed)

    has_drift = bool(newly_failing or newly_passing or digest_changed
                     or added or removed)
    if not has_drift and current.get("total_hash") != baseline.get("total_hash"):
        lines.append("  note: per-case results identical but total_hash differs "
                     "— case order changed")
        has_drift = True
    return lines, has_drift


def main():
    parser = argparse.ArgumentParser(
        description="Compute a behavioral fingerprint of recorded eval outputs, "
                    "optionally diffed against a baseline fingerprint.")
    parser.add_argument("--eval-set", required=True, help="Path to the eval set JSON")
    parser.add_argument("--outputs", required=True, help="JSON mapping eval id -> output text")
    parser.add_argument("--judge-file", default=None,
                        help="JSON mapping eval id -> {'passed': bool, 'reason': str}")
    parser.add_argument("--baseline", default=None,
                        help="Earlier fingerprint.json to diff against")
    parser.add_argument("--out", default=None,
                        help="Fingerprint output path (default: <eval-set dir>/fingerprint.json)")
    args = parser.parse_args()

    eval_set_path = Path(args.eval_set)
    if not eval_set_path.exists():
        print("Error: eval set {} not found.".format(eval_set_path), file=sys.stderr)
        sys.exit(2)
    try:
        eval_set = json.loads(eval_set_path.read_text(encoding="utf-8"))
        outputs = load_outputs(args.outputs)
        judge_verdicts = (json.loads(Path(args.judge_file).read_text(encoding="utf-8"))
                          if args.judge_file else {})
    except (json.JSONDecodeError, OSError) as e:
        print("Error: {}".format(e), file=sys.stderr)
        sys.exit(2)

    fingerprint = build_fingerprint(eval_set, outputs, judge_verdicts)

    # Load the baseline BEFORE writing the new fingerprint: the natural
    # workflow is "capture a baseline, then re-run with --baseline <same
    # default path>" — writing first would clobber the baseline and every
    # comparison would trivially report "no drift".
    baseline = None
    if args.baseline:
        baseline_path = Path(args.baseline)
        if not baseline_path.exists():
            print("Error: baseline {} not found.".format(baseline_path), file=sys.stderr)
            sys.exit(2)
        try:
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            print("Error: {}".format(e), file=sys.stderr)
            sys.exit(2)

    out_path = Path(args.out) if args.out else eval_set_path.parent / "fingerprint.json"
    out_path.write_text(json.dumps(fingerprint, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    n_passed = sum(fingerprint["pass_vector"])
    print("Fingerprint written: {}".format(out_path))
    print("cases: {}  passed: {}  failed: {}".format(
        len(fingerprint["cases"]), n_passed, len(fingerprint["cases"]) - n_passed))
    print("pass_vector: {}".format("".join(str(b) for b in fingerprint["pass_vector"])))
    print("total_hash: {}".format(fingerprint["total_hash"]))

    if not args.baseline:
        sys.exit(0)

    lines, has_drift = drift_report(fingerprint, baseline)
    print()
    print("\n".join(lines))
    if has_drift:
        print("DRIFT DETECTED — review every movement above before shipping the edit.")
    else:
        print("No drift: fingerprints match the baseline.")
    sys.exit(1 if has_drift else 0)


if __name__ == "__main__":
    main()
