#!/usr/bin/env python3
"""
generate_review.py — Bundled eval viewer: produce a standalone review.html
from an iteration directory (and its benchmark.json), so you can inspect
every eval's return values, outputs, and assertion results in a browser.

This is a self-contained replacement for the external skill-creator
eval-viewer. No external package or server required — one HTML file.

Usage:
    python scripts/generate_review.py <iteration_dir> \\
        --skill-name my-skill \\
        [--benchmark <iteration_dir>/benchmark.json] \\
        [--static <output.html>]

    <iteration_dir>   directory containing eval-*/ subdirs
    --benchmark       optional path to benchmark.json (default:
                      <iteration_dir>/benchmark.json if it exists)
    --static          output HTML path (default: <iteration_dir>/review.html)

Exit codes:
    0 — review generated
    1 — iteration dir missing / no evals found
"""

import argparse
import html
import json
import sys
from pathlib import Path

RUN_VARIANTS = ["with_skill", "old_skill", "without_skill"]


def read_text_safe(path: Path, limit: int = 20000) -> str:
    try:
        t = path.read_text(encoding="utf-8", errors="replace")
        return t if len(t) <= limit else t[:limit] + "\n… (truncated)"
    except OSError:
        return "(unreadable)"


def gather_evals(iteration_dir: Path) -> list:
    evals = []
    for eval_dir in sorted(p for p in iteration_dir.iterdir() if p.is_dir() and p.name.startswith("eval-")):
        rec = {
            "name": eval_dir.name,
            "prompt": read_text_safe(eval_dir / "passing_prompt.md", 4000),
            "runs": {},
        }
        for variant in RUN_VARIANTS:
            run_dir = eval_dir / variant
            if run_dir.exists():
                grading = None
                gpath = run_dir / "grading.json"
                if gpath.exists():
                    try:
                        grading = json.loads(gpath.read_text(encoding="utf-8"))
                    except (json.JSONDecodeError, OSError):
                        grading = None
                outputs = {}
                out_dir = run_dir / "outputs"
                if out_dir.exists():
                    for f in sorted(out_dir.rglob("*")):
                        if f.is_file():
                            outputs[str(f.relative_to(out_dir))] = read_text_safe(f, 8000)
                rec["runs"][variant] = {
                    "return_value": read_text_safe(run_dir / "return_value.md", 8000),
                    "grading": grading,
                    "outputs": outputs,
                }
        evals.append(rec)
    return evals


def esc(s: str) -> str:
    return html.escape(s)


def render(skill_name: str, evals: list, benchmark) -> str:
    css = """
    body { font-family: -apple-system, 'Segoe UI', Roboto, sans-serif; margin: 0;
           background: #f5f7fa; color: #1a202c; }
    header { background: #1a365d; color: #fff; padding: 18px 28px; }
    header h1 { margin: 0 0 4px; font-size: 20px; }
    header .sub { opacity: .8; font-size: 13px; }
    main { max-width: 1080px; margin: 24px auto; padding: 0 16px; }
    .card { background: #fff; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,.12);
            margin-bottom: 18px; overflow: hidden; }
    .card > h2 { margin: 0; padding: 14px 18px; font-size: 15px; cursor: pointer;
                 background: #edf2f7; border-bottom: 1px solid #e2e8f0; }
    .card-body { padding: 12px 18px; }
    details { margin: 8px 0; }
    summary { font-weight: 600; font-size: 13px; cursor: pointer; padding: 4px 0; }
    pre { background: #2d3748; color: #e2e8f0; border-radius: 8px; padding: 12px;
          font-size: 12px; overflow-x: auto; white-space: pre-wrap; }
    .pass { color: #2f855a; font-weight: 700; }
    .fail { color: #c53030; font-weight: 700; }
    .pill { display: inline-block; padding: 2px 10px; border-radius: 999px;
            font-size: 11px; font-weight: 700; margin-left: 8px; }
    .pill.pass { background: #c6f6d5; color: #22543d; }
    .pill.fail { background: #fed7d7; color: #742a2a; }
    table { border-collapse: collapse; width: 100%; font-size: 13px; margin: 8px 0; }
    th, td { border: 1px solid #e2e8f0; padding: 6px 10px; text-align: left; }
    th { background: #edf2f7; }
    .hint { font-size: 12px; color: #718096; margin-top: 6px; }
    """

    parts = [
        "<!DOCTYPE html><html><head><meta charset='utf-8'>",
        f"<title>Eval review — {esc(skill_name)}</title>",
        f"<style>{css}</style></head><body>",
        f"<header><h1>Eval review — {esc(skill_name)}</h1>",
        "<div class='sub'>Bundled eval viewer · inspect return values, outputs, and assertion results</div></header>",
        "<main>",
    ]

    if benchmark:
        agg = benchmark.get("aggregate", {})
        parts.append("<div class='card'><div class='card-body'>")
        parts.append("<table><tr><th>Run variant</th><th>Evals</th><th>Assertions</th>"
                     "<th>Passed</th><th>Failed</th><th>Pass rate</th></tr>")
        for variant, t in agg.items():
            parts.append(f"<tr><td>{esc(variant)}</td><td>{t['evals']}</td>"
                         f"<td>{t['total']}</td><td>{t['passed']}</td><td>{t['failed']}</td>"
                         f"<td>{t['pass_rate'] * 100:.1f}%</td></tr>")
        parts.append("</table>")
        parts.append("<div class='hint'>If both with_skill and without_skill are present, "
                     "the skill's value is the delta between them.</div>")
        parts.append("</div></div>")

    for ev in evals:
        any_run = bool(ev["runs"])
        parts.append(f"<div class='card'><h2 onclick='this.nextElementSibling.classList.toggle(\"hidden\")'>"
                     f"{esc(ev['name'])}</h2><div class='card-body'>")
        parts.append("<details><summary>Passing prompt</summary>"
                     f"<pre>{esc(ev['prompt'])}</pre></details>")
        if not any_run:
            parts.append("<p class='hint'>No runs recorded yet.</p>")
        for variant, run in ev["runs"].items():
            g = run["grading"]
            if g:
                s = g.get("summary", {})
                cls = "pass" if s.get("failed", 1) == 0 else "fail"
                parts.append(f"<details><summary>{esc(variant)} "
                             f"<span class='pill {cls}'>{s.get('passed', '?')}/{s.get('total', '?')}</span>"
                             "</summary>")
                parts.append("<table><tr><th>Assertion</th><th>Result</th><th>Evidence</th></tr>")
                for e in g.get("expectations", []):
                    icon = "<span class='pass'>PASS</span>" if e["passed"] else "<span class='fail'>FAIL</span>"
                    parts.append(f"<tr><td>{esc(e['text'])}</td><td>{icon}</td>"
                                 f"<td>{esc(e.get('evidence', ''))}</td></tr>")
                parts.append("</table>")
                parts.append(f"<details><summary>Return value</summary>"
                             f"<pre>{esc(run['return_value'])}</pre></details>")
                for oname, ocontent in run["outputs"].items():
                    parts.append(f"<details><summary>Output: {esc(oname)}</summary>"
                                 f"<pre>{esc(ocontent)}</pre></details>")
                parts.append("</details>")
            else:
                parts.append(f"<details><summary>{esc(variant)} "
                             "<span class='pill fail'>ungraded</span></summary>"
                             f"<pre>{esc(run['return_value'])}</pre></details>")
        parts.append("</div></div>")

    parts.append("</main></body></html>")
    return "".join(parts)


def main():
    parser = argparse.ArgumentParser(description="Generate a standalone eval review HTML.")
    parser.add_argument("iteration_dir", help="Path to the iteration-N directory")
    parser.add_argument("--skill-name", required=True, help="Skill name for the header")
    parser.add_argument("--benchmark", default=None, help="Path to benchmark.json (optional)")
    parser.add_argument("--static", default=None, help="Output HTML path (default: <iteration_dir>/review.html)")
    args = parser.parse_args()

    iteration_dir = Path(args.iteration_dir).resolve()
    if not iteration_dir.is_dir():
        print(f"Error: {iteration_dir} is not a directory.", file=sys.stderr)
        sys.exit(1)

    evals = gather_evals(iteration_dir)
    if not evals:
        print(f"Error: no eval-* directories found in {iteration_dir}.", file=sys.stderr)
        sys.exit(1)

    benchmark = None
    bench_path = Path(args.benchmark) if args.benchmark else iteration_dir / "benchmark.json"
    if bench_path.exists():
        try:
            benchmark = json.loads(bench_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            benchmark = None

    out_path = Path(args.static) if args.static else iteration_dir / "review.html"
    out_path.write_text(render(args.skill_name, evals, benchmark), encoding="utf-8")

    print(f"Review generated: {out_path}")
    print(f"  Evals: {len(evals)}")
    if benchmark is None and (iteration_dir / 'benchmark.json').exists() is False:
        print("  (No benchmark.json found — run aggregate_benchmark.py for the aggregate table.)")
    sys.exit(0)


if __name__ == "__main__":
    main()
