#!/usr/bin/env python3
"""
build_eval_harness.py — Generate a test harness for a subagent skill.

Creates:
- evals/evals.json skeleton with the provided prompts
- iteration-1/ directory structure (one subdir per eval)
- A README explaining how to run the tests
- eval_metadata.json stubs for each eval

Usage:
    python build_eval_harness.py --skill-path /path/to/skill --prompts prompts.json
    python build_eval_harness.py --skill-path ./my-subagent --prompts p.json --workspace ./my-workspace

The prompts file is a JSON array of objects:
    [
      {
        "id": 0,
        "name": "easy-case",
        "prompt": "Task ID: 1-a\\n\\nParent context: ...",
        "expected_output": "Description of what should happen"
      },
      ...
    ]
"""

import argparse
import json
import os
import sys
from pathlib import Path


def build_workspace(skill_path: Path, prompts: list, workspace: Path) -> None:
    """Build the eval workspace structure."""
    # Create top-level workspace
    workspace.mkdir(parents=True, exist_ok=True)

    # Create evals.json at workspace root
    evals_json = {
        "skill_name": skill_path.name,
        "evals": [
            {
                "id": p["id"],
                "prompt": p["prompt"],
                "expected_output": p.get("expected_output", ""),
                "files": p.get("files", []),
            }
            for p in prompts
        ],
    }
    (workspace / "evals.json").write_text(
        json.dumps(evals_json, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Create iteration-1 directory
    iteration_dir = workspace / "iteration-1"
    iteration_dir.mkdir(exist_ok=True)

    # Create per-eval directories
    for p in prompts:
        eval_name = p.get("name", f"eval-{p['id']}")
        eval_dir = iteration_dir / f"eval-{p['id']}-{eval_name}"
        eval_dir.mkdir(exist_ok=True)

        # Save the passing prompt
        (eval_dir / "passing_prompt.md").write_text(p["prompt"], encoding="utf-8")

        # Create with_skill and without_skill output directories
        (eval_dir / "with_skill" / "outputs").mkdir(parents=True, exist_ok=True)
        (eval_dir / "without_skill" / "outputs").mkdir(parents=True, exist_ok=True)

        # Create eval_metadata.json stub
        metadata = {
            "eval_id": p["id"],
            "eval_name": eval_name,
            "prompt": p["prompt"],
            "assertions": [],  # to be filled in by the user
        }
        (eval_dir / "eval_metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    # Create README
    readme = generate_readme(skill_path, prompts, workspace)
    (iteration_dir / "README.md").write_text(readme, encoding="utf-8")


def generate_readme(skill_path: Path, prompts: list, workspace: Path) -> str:
    """Generate a README explaining how to run the evals."""
    eval_list = "\n".join(
        f"  - eval-{p['id']}-{p.get('name', 'eval-' + str(p['id']))}: {p.get('expected_output', '(no description)')}"
        for p in prompts
    )

    return f"""# Eval Harness for {skill_path.name}

## Structure

```
{workspace.name}/
├── evals.json                       # canonical list of test cases
└── iteration-1/
    ├── README.md                    # this file
    ├── eval-0-<name>/
    │   ├── passing_prompt.md        # the prompt to send to the subagent
    │   ├── eval_metadata.json       # assertions (fill these in)
    │   ├── with_skill/
    │   │   └── outputs/             # subagent outputs go here
    │   └── without_skill/
    │       └── outputs/             # baseline outputs go here
    ├── eval-1-<name>/
    │   └── ...
    └── ...
```

## Test cases

{eval_list}

## How to run

### 1. Fill in assertions

For each eval, edit `eval_metadata.json` and add assertions. Example:

```json
{{
  "eval_id": 0,
  "eval_name": "easy-case",
  "prompt": "...",
  "assertions": [
    {{"text": "Return value starts with 'STATUS: SUCCESS'", "type": "regex", "pattern": "^STATUS: SUCCESS"}},
    {{"text": "Output file exists at the specified path", "type": "file_exists", "path": "/home/z/my-project/scratch/task-1-a-output.md"}}
  ]
}}
```

### 2. Run with_skill

For each eval, spawn a subagent with the skill loaded, using the passing prompt in `passing_prompt.md`. Save outputs to `with_skill/outputs/`.

### 3. Run without_skill (baseline)

For each eval, spawn a subagent WITHOUT the skill (just the raw passing prompt). Save outputs to `without_skill/outputs/`.

### 4. Grade (automated)

Grade each run with the bundled assertion runner (from the subagent-skill-creator
skill's `scripts/` directory — adjust the path to where that skill is installed):

```bash
python <subagent-skill-creator>/scripts/grade_eval.py \\
  {workspace}/iteration-1/eval-0-<name> \\
  --run with_skill \\
  --return-file <path where you saved the subagent's return value>
```

By convention, save the return value as `<run>/return_value.md` inside the run
directory — then `--return-file` can be omitted. The grader writes
`<run>/grading.json` and prints a PASS/FAIL line per assertion.

Manual fallback (only for assertion types the runner does not support):
write `grading.json` in the run directory yourself:

```json
{{
  "expectations": [
    {{"text": "Return value starts with 'STATUS: SUCCESS'", "passed": true, "evidence": "First line: 'STATUS: SUCCESS'"}}
  ]
}}
```

### 5. Aggregate

Run the bundled aggregation script (same `scripts/` directory):

```bash
python <subagent-skill-creator>/scripts/aggregate_benchmark.py \\
  {workspace}/iteration-1 --skill-name {skill_path.name}
```

This produces `benchmark.json` and `benchmark.md` in `{workspace}/iteration-1/`.
If both with_skill and without_skill runs are graded, the report also shows
the skill's delta — the skill's value is that delta, not the raw pass rate.

### 6. Review

Generate the bundled eval viewer (standalone HTML, no server needed):

```bash
python <subagent-skill-creator>/scripts/generate_review.py \\
  {workspace}/iteration-1 \\
  --skill-name "{skill_path.name}" \\
  --benchmark {workspace}/iteration-1/benchmark.json \\
  --static {workspace}/iteration-1/review.html
```

Open `review.html` in a browser to inspect prompts, return values, outputs,
and assertion results side by side.

### 7. Iterate

Based on the feedback, improve the skill, then re-run into `iteration-2/`. Repeat until the skill passes all assertions and the outputs look good in human review.

## Tips

- **Include failure cases** — at least one eval should test the failure-mode (e.g., missing input file). The subagent should return the diagnostic, not hang.
- **Include edge cases** — small input, large input, ambiguous task. These catch issues the easy case misses.
- **Assert on structure, not prose** — "TL;DR has 3 bullets" is reliable; "summary is well-written" is subjective.
- **Test the worklog** — assert that the subagent appended a section with the right Task ID.
- **Test side effects** — assert that the subagent only wrote to allowed paths.
"""


def main():
    parser = argparse.ArgumentParser(
        description="Generate a test harness for a subagent skill."
    )
    parser.add_argument(
        "--skill-path",
        required=True,
        help="Path to the skill directory",
    )
    parser.add_argument(
        "--prompts",
        required=True,
        help="Path to the prompts JSON file",
    )
    parser.add_argument(
        "--workspace",
        default=None,
        help="Workspace directory (default: <skill_path>-workspace)",
    )
    args = parser.parse_args()

    skill_path = Path(args.skill_path).resolve()
    if not skill_path.exists():
        print(f"Error: skill path {skill_path} not found.", file=sys.stderr)
        sys.exit(1)

    prompts_path = Path(args.prompts).resolve()
    if not prompts_path.exists():
        print(f"Error: prompts file {prompts_path} not found.", file=sys.stderr)
        sys.exit(1)

    with open(prompts_path, "r", encoding="utf-8") as f:
        prompts = json.load(f)

    if not isinstance(prompts, list):
        print("Error: prompts file must be a JSON array.", file=sys.stderr)
        sys.exit(1)

    if not prompts:
        print("Error: prompts file is empty.", file=sys.stderr)
        sys.exit(1)

    # Validate prompt structure
    for i, p in enumerate(prompts):
        if "id" not in p:
            print(f"Error: prompt {i} missing 'id' field.", file=sys.stderr)
            sys.exit(1)
        if "prompt" not in p:
            print(f"Error: prompt {i} missing 'prompt' field.", file=sys.stderr)
            sys.exit(1)

    workspace = Path(args.workspace) if args.workspace else Path(f"{skill_path}-workspace")
    workspace = workspace.resolve()

    if workspace.exists() and any(workspace.iterdir()):
        print(f"Error: workspace {workspace} is not empty.", file=sys.stderr)
        sys.exit(1)

    build_workspace(skill_path, prompts, workspace)

    print(f"Created eval harness for: {skill_path.name}")
    print(f"  Skill path: {skill_path}")
    print(f"  Workspace:  {workspace}")
    print(f"  Test cases: {len(prompts)}")
    print()
    print("Next steps:")
    print(f"  1. Edit eval_metadata.json files to add assertions")
    print(f"  2. Run with_skill and without_skill for each eval")
    print(f"  3. Grade, aggregate, and review")
    print(f"  4. See {workspace}/iteration-1/README.md for full instructions")


if __name__ == "__main__":
    main()
