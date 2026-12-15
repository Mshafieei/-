#!/usr/bin/env python3
"""
aggregate_benchmark.py — Aggregate grading.json files across an eval iteration
into benchmark.json + benchmark.md.

Bundled with the subagent-skill-creator skill so the documented eval workflow
runs anywhere this skill is installed — no external package required.

Usage:
    python scripts/aggregate_benchmark.py <iteration_dir> --skill-name my-skill

    <iteration_dir>  the iteration-N directory containing eval-*/ subdirs,
                     each with <run>/grading.json files produced by grade_eval.py
    --skill-name     name used in the report header

Reads:
    <iteration_dir>/eval-*/{with_skill,without_skill,old_skill}/grading.json

Writes:
    <iteration_dir>/benchmark.json   — machine-readable aggregate
    <iteration_dir>/benchmark.md     — human-readable report

Exit codes:
    0 — aggregation succeeded
    1 — no grading.json files found
"""

import argparse
import json
import sys
from pathlib import Path

RUN_VARIANTS = ["with_skill", "old_skill", "without_skill"]


def collect(iteration_dir: Path) -> list:
    """Collect per-eval grading records."""
    records = []
    for eval_dir in sorted(p for p in iteration_dir.iterdir() if p.is_dir() and p.name.startswith("eval-")):
        rec = {"eval": eval_dir.name, "runs": {}}
        for variant in RUN_VARIANTS:
            gpath = eval_dir / variant / "grading.json"
            if gpath.exists():
                try:
                    g = json.loads(gpath.read_text(encoding="utf-8"))
                    summary = g.get("summary", {})
                    rec["runs"][variant] = {
                        "total": summary.get("total", 0),
                        "passed": summary.get("passed", 0),
                        "failed": summary.get("failed", 0),
                        "expectations": g.get("expectations", []),
                    }
                except (json.JSONDecodeError, OSError) as e:
                    rec["runs"][variant] = {"error": str(e)}
        records.append(rec)
    return records


def aggregate(records: list) -> dict:
    agg = {}
    for variant in RUN_VARIANTS:
        totals = {"total": 0, "passed": 0, "failed": 0, "evals": 0}
        for rec in records:
            run = rec["runs"].get(variant)
            if run and "error" not in run:
                totals["total"] += run["total"]
                totals["passed"] += run["passed"]
                totals["failed"] += run["failed"]
                totals["evals"] += 1
        if totals["evals"] > 0:
            totals["pass_rate"] = round(totals["passed"] / totals["total"], 4) if totals["total"] else 0.0
            agg[variant] = totals
    return agg


def to_markdown(skill_name: str, records: list, agg: dict) -> str:
    lines = [f"# Benchmark: {skill_name}", ""]
    lines.append("## Aggregate")
    lines.append("")
    lines.append("| Run variant | Evals | Assertions | Passed | Failed | Pass rate |")
    lines.append("|---|---|---|---|---|---|")
    for variant, t in agg.items():
        rate = f"{t['pass_rate'] * 100:.1f}%"
        lines.append(f"| {variant} | {t['evals']} | {t['total']} | {t['passed']} | {t['failed']} | {rate} |")
    lines.append("")

    if "with_skill" in agg and "without_skill" in agg:
        delta = agg["with_skill"]["pass_rate"] - agg["without_skill"]["pass_rate"]
        lines.append(f"**Skill delta:** {delta * 100:+.1f} percentage points "
                     f"(with_skill vs without_skill). The skill's value is this delta — "
                     f"see references/06-evaluation.md, pitfall 7.")
        lines.append("")
    if "with_skill" in agg and "old_skill" in agg:
        delta = agg["with_skill"]["pass_rate"] - agg["old_skill"]["pass_rate"]
        lines.append(f"**A/B delta:** {delta * 100:+.1f} percentage points "
                     f"(new skill vs old skill snapshot).")
        lines.append("")

    lines.append("## Per-eval breakdown")
    lines.append("")
    for rec in records:
        lines.append(f"### {rec['eval']}")
        if not rec["runs"]:
            lines.append("- (no grading.json found — run grade_eval.py first)")
            lines.append("")
            continue
        for variant, run in rec["runs"].items():
            if "error" in run:
                lines.append(f"- **{variant}**: ERROR — {run['error']}")
                continue
            icon = "PASS" if run["failed"] == 0 else "FAIL"
            lines.append(f"- **{variant}**: {icon} ({run['passed']}/{run['total']})")
            for e in run["expectations"]:
                mark = "✓" if e["passed"] else "✗"
                lines.append(f"  - {mark} {e['text']}")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Aggregate grading.json files into benchmark.json + benchmark.md."
    )
    parser.add_argument("iteration_dir", help="Path to the iteration-N directory")
    parser.add_argument("--skill-name", required=True, help="Skill name for the report header")
    args = parser.parse_args()

    iteration_dir = Path(args.iteration_dir).resolve()
    if not iteration_dir.is_dir():
        print(f"Error: {iteration_dir} is not a directory.", file=sys.stderr)
        sys.exit(1)

    records = collect(iteration_dir)
    if not any(rec["runs"] for rec in records):
        print(f"Error: no grading.json files found under {iteration_dir}. "
              f"Run grade_eval.py for each eval first.", file=sys.stderr)
        sys.exit(1)

    agg = aggregate(records)
    benchmark = {
        "skill_name": args.skill_name,
        "iteration_dir": str(iteration_dir),
        "aggregate": agg,
        "evals": records,
    }

    json_path = iteration_dir / "benchmark.json"
    md_path = iteration_dir / "benchmark.md"
    json_path.write_text(json.dumps(benchmark, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(to_markdown(args.skill_name, records, agg), encoding="utf-8")

    print(f"Aggregated {len(records)} eval(s) for {args.skill_name}:")
    for variant, t in agg.items():
        print(f"  {variant}: {t['passed']}/{t['total']} assertions passed "
              f"({t['pass_rate'] * 100:.1f}%) across {t['evals']} evals")
    print(f"  Written: {json_path}")
    print(f"  Written: {md_path}")
    sys.exit(0)


if __name__ == "__main__":
    main()
