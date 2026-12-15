#!/usr/bin/env python3
"""
generate_skeleton.py — Scaffold a new subagent skill directory.

Creates a new subagent skill with the standard structure:
- SKILL.md with frontmatter and 6-layer anatomy stub
- references/ directory (empty, for future expansion)
- A passing prompt template

Usage:
    python generate_skeleton.py --name my-research-agent --type research --output /path/to/skill
    python generate_skeleton.py --name my-coding-agent --type coding
    python generate_skeleton.py --name my-doc-agent --type document --output ./my-doc-agent
    python generate_skeleton.py --name my-pdf-agent --type pdf
    python generate_skeleton.py --name my-sheet-agent --type xlsx
    python generate_skeleton.py --name my-slides-agent --type pptx

The --type flag selects a domain template:
    research, coding, document (docx), pdf, xlsx, pptx, generic
"""

import argparse
import os
import sys
from pathlib import Path


DOMAIN_TEMPLATES = {
    "research": {
        "description": "Researches a topic from web sources and returns structured findings as a markdown file. Used by parent agents that need to delegate research work.",
        "role": "You are a research subagent. Your responsibility is to find information from web sources on a specified topic, extract relevant facts, and write a structured markdown summary.",
        "not_responsible": [
            "Writing the final report (that's the parent's job)",
            "Deciding what to do with your findings",
            "Researching topics outside the specified question",
        ],
        "task": "Research the topic. Find 3-5 authoritative sources. Extract facts relevant to the question. Write a markdown summary with inline citations [1], [2], etc., and a numbered source list at the end.",
        "done_conditions": [
            "3-5 sources found and read",
            "Markdown file written to output path with sections: Findings, Sources",
            "3-bullet TL;DR returned",
        ],
        "failure_modes": [
            ("0 sources found", "STATUS: FAILURE\\nREASON: No sources found\\nDETAIL: searched for '<topic>'"),
            ("1-2 sources found (below min)", "proceed, note shortfall in TL;DR"),
            ("Topic is ambiguous", "STATUS: FAILURE\\nREASON: Ambiguous topic\\nDETAIL: <what's ambiguous>"),
        ],
        "tools_allowed": [
            "WebSearch (max 5 searches)",
            "Read, Write",
            "web-search skill, web-reader skill",
        ],
        "tools_forbidden": ["Bash", "Edit", "Skill (beyond web-search and web-reader)"],
    },
    "coding": {
        "description": "Writes code in a specified language, following project conventions, and verifies with syntax checks. Used by parent agents that need to delegate code writing.",
        "role": "You are a coding subagent. Your responsibility is to write code that performs a specified task, following project style conventions.",
        "not_responsible": [
            "Deciding the architecture",
            "Modifying files outside the output path",
            "Installing dependencies",
        ],
        "task": "Write the code at the output path that performs the specified task. Follow the style constraints. Run the syntax check and tests.",
        "done_conditions": [
            "Code written to output path",
            "Syntax check passes",
            "Tests pass (or NOT_RUN if no tests specified)",
        ],
        "failure_modes": [
            ("Syntax check fails", "STATUS: FAILURE\\nREASON: Syntax error\\nDETAIL: <error>"),
            ("Tests fail", "STATUS: FAILURE\\nREASON: Tests failed\\nDETAIL: <failing_tests>"),
            ("Ambiguous requirements", "STATUS: FAILURE\\nREASON: Ambiguous\\nDETAIL: <what's ambiguous>"),
        ],
        "tools_allowed": [
            "Read, Write",
            "Bash (only for specified syntax check and test commands)",
        ],
        "tools_forbidden": ["Edit", "WebSearch", "Skill"],
    },
    "document": {
        "description": "Generates a .docx document from specified input content using the docx skill. Used by parent agents that need to delegate document creation.",
        "role": "You are a document-generation subagent. Your responsibility is to generate a .docx document from specified input content, following style conventions.",
        "not_responsible": [
            "Writing the content (that's provided as input)",
            "Deciding the document type",
            "Generating other formats",
        ],
        "task": "Load the docx skill (Skill(command=\"docx\")). Read input content. Generate the document with the specified structure and style.",
        "done_conditions": [
            "docx skill loaded",
            "Input content read",
            "Document written to output path",
            "File exists at output path",
            "3-bullet TL;DR returned",
        ],
        "failure_modes": [
            ("Input file missing", "STATUS: FAILURE\\nREASON: Input not found\\nDETAIL: <path>"),
            ("Output path not .docx", "STATUS: FAILURE\\nREASON: Wrong format\\nDETAIL: <path>"),
            ("docx skill fails to load", "STATUS: FAILURE\\nREASON: Skill load failed\\nDETAIL: docx"),
        ],
        "tools_allowed": [
            "Read, Write",
            "Skill (specifically: docx)",
        ],
        "tools_forbidden": ["Edit", "Bash", "WebSearch"],
    },
    "pdf": {
        "description": "Generates a .pdf document from specified input content using the pdf skill. Used by parent agents that need to delegate report-grade PDF creation.",
        "role": "You are a PDF-generation subagent. Your responsibility is to generate a .pdf document from specified input content, choosing the right production line (report / creative / academic) and following style conventions.",
        "not_responsible": [
            "Writing the content (that's provided as input)",
            "Deciding the document type or template",
            "Generating other formats",
        ],
        "task": "Load the pdf skill (Skill(command=\"pdf\")). Read input content. Select the appropriate production line for the content kind, then generate the document with the specified structure and style.",
        "done_conditions": [
            "pdf skill loaded",
            "Input content read",
            "Document written to output path",
            "File exists at output path and is a valid PDF (non-zero size, %PDF header)",
            "3-bullet TL;DR returned",
        ],
        "failure_modes": [
            ("Input file missing", "STATUS: FAILURE\\nREASON: Input not found\\nDETAIL: <path>"),
            ("Output path not .pdf", "STATUS: FAILURE\\nREASON: Wrong format\\nDETAIL: <path>"),
            ("pdf skill fails to load", "STATUS: FAILURE\\nREASON: Skill load failed\\nDETAIL: pdf"),
        ],
        "tools_allowed": [
            "Read, Write",
            "Skill (specifically: pdf)",
        ],
        "tools_forbidden": ["Edit", "Bash", "WebSearch"],
    },
    "xlsx": {
        "description": "Generates a .xlsx spreadsheet from specified input data using the xlsx skill. Used by parent agents that need to delegate spreadsheet creation.",
        "role": "You are a spreadsheet-generation subagent. Your responsibility is to generate a .xlsx workbook from specified input data, with clean headers, typed cells, and any required charts.",
        "not_responsible": [
            "Deciding what the data should contain (that's provided as input)",
            "Analyzing the data beyond the requested operations",
            "Generating other formats",
        ],
        "task": "Load the xlsx skill (Skill(command=\"xlsx\")). Read input data. Generate the workbook with the specified sheets, headers, and formatting; add charts only if explicitly requested.",
        "done_conditions": [
            "xlsx skill loaded",
            "Input data read",
            "Workbook written to output path",
            "File exists at output path and opens as a valid workbook (non-zero size)",
            "3-bullet TL;DR returned",
        ],
        "failure_modes": [
            ("Input data missing", "STATUS: FAILURE\\nREASON: Input not found\\nDETAIL: <path>"),
            ("Output path not .xlsx", "STATUS: FAILURE\\nREASON: Wrong format\\nDETAIL: <path>"),
            ("xlsx skill fails to load", "STATUS: FAILURE\\nREASON: Skill load failed\\nDETAIL: xlsx"),
        ],
        "tools_allowed": [
            "Read, Write",
            "Skill (specifically: xlsx)",
        ],
        "tools_forbidden": ["Edit", "Bash", "WebSearch"],
    },
    "pptx": {
        "description": "Generates a .pptx presentation from specified input content using the pptx skill. Used by parent agents that need to delegate slide deck creation.",
        "role": "You are a presentation-generation subagent. Your responsibility is to generate a .pptx deck from specified input content, with a clear storyline, consistent styling, and speaker notes where requested.",
        "not_responsible": [
            "Writing the content (that's provided as input)",
            "Deciding the presentation length beyond the spec",
            "Generating other formats",
        ],
        "task": "Load the pptx skill (Skill(command=\"pptx\")). Read input content. Generate the deck with the specified slide count, structure, and style; include speaker notes only if requested.",
        "done_conditions": [
            "pptx skill loaded",
            "Input content read",
            "Deck written to output path",
            "File exists at output path and is a valid presentation (non-zero size)",
            "3-bullet TL;DR returned",
        ],
        "failure_modes": [
            ("Input content missing", "STATUS: FAILURE\\nREASON: Input not found\\nDETAIL: <path>"),
            ("Output path not .pptx", "STATUS: FAILURE\\nREASON: Wrong format\\nDETAIL: <path>"),
            ("pptx skill fails to load", "STATUS: FAILURE\\nREASON: Skill load failed\\nDETAIL: pptx"),
        ],
        "tools_allowed": [
            "Read, Write",
            "Skill (specifically: pptx)",
        ],
        "tools_forbidden": ["Edit", "Bash", "WebSearch"],
    },
    "generic": {
        "description": "A generic subagent that performs a bounded task and returns a structured result. Customize the role, task, and contracts for your use case.",
        "role": "You are a {{role_name}} subagent. Your responsibility is to {{responsibility}}.",
        "not_responsible": [
            "Work outside your specified responsibility",
            "Deciding what the parent should do with your result",
            "Expanding your scope without explicit instruction",
        ],
        "task": "{{task_description}}",
        "done_conditions": [
            "{{done_condition_1}}",
            "{{done_condition_2}}",
            "{{done_condition_3}}",
        ],
        "failure_modes": [
            ("{{failure_condition_1}}", "STATUS: FAILURE\\nREASON: {{reason_1}}\\nDETAIL: <one_sentence>"),
            ("{{failure_condition_2}}", "STATUS: FAILURE\\nREASON: {{reason_2}}\\nDETAIL: <one_sentence>"),
        ],
        "tools_allowed": [
            "Read, Write",
        ],
        "tools_forbidden": ["Edit", "Bash", "WebSearch", "Skill"],
    },
}


def generate_skill_md(name: str, domain: str) -> str:
    """Generate the SKILL.md content for the subagent skill."""
    template = DOMAIN_TEMPLATES[domain]

    not_responsible_list = "\n".join(f"- {item}" for item in template["not_responsible"])
    done_conditions_list = "\n".join(f"- {c}" for c in template["done_conditions"])
    failure_modes_list = "\n".join(
        f"- {cond} → return: \"{diag}\"" for cond, diag in template["failure_modes"]
    )
    tools_allowed_list = "\n".join(f"- {t}" for t in template["tools_allowed"])
    tools_forbidden_list = "\n".join(f"- {t}" for t in template["tools_forbidden"])

    return f"""---
name: {name}
description: >-
  {template["description"]}
---

# {name.replace('-', ' ').title()}

## Role

{template["role"]}

You are NOT responsible for:
{not_responsible_list}

If the task seems to require work outside your responsibility, return a diagnostic instead of expanding your scope.

## Context Contract

The parent will pass:
1. Task ID — a string like "1-a" used for worklog correlation
2. Parent context — 2-3 sentences explaining what the parent is doing
3. Input artifacts — explicit file paths, URLs, or inline content
4. Task — a one-paragraph description with done-condition
5. Output spec — where to write and what to return
6. Worklog pointer — "Read /home/z/my-project/worklog.md. Append under Task ID {{task_id}}."
7. Failure instruction — what to return if the task cannot be completed

If any section is missing, return a diagnostic naming the missing section.

## Task

{template["task"]}

### Done-condition

The task is complete when ALL of the following are true:
{done_conditions_list}

### Failure-mode

If any of the following occurs, return the specified diagnostic:
{failure_modes_list}

Never hang, never return empty.

## Output Contract

### Success

```
STATUS: SUCCESS
FILE: <output_path>
TL;DR:
- <bullet_1>
- <bullet_2>
- <bullet_3>
```

### Failure

```
STATUS: FAILURE
REASON: <diagnostic_string>
DETAIL: <one_sentence>
```

## Tools & Skills

### Allowed
{tools_allowed_list}

### Forbidden
{tools_forbidden_list}

## Worklog Protocol

1. Before starting, read `/home/z/my-project/worklog.md` to see what prior agents have done.
2. After completing, append a section under your Task ID:
   ```
   ---
   Task ID: {{task_id}}
   Agent: {name}
   Task: <one_line_summary>

   Work Log:
   - <step 1>
   - <step 2>

   Stage Summary:
   - <key result 1>
   - <artifact_path>
   ```
3. Concurrency: if the parent directs you to write a fragment file (worklog-fragments/task-{{{{task_id}}}}.md), write only your fragment — the parent merges fragments. Otherwise use Read-then-Write (not Edit-append). Never Edit-append the shared worklog.
"""


def generate_passing_prompt_template(name: str) -> str:
    """Generate the passing prompt template that the parent will fill in."""
    return f"""# Passing Prompt Template for {name}

*Copy this template and fill in the `{{{{placeholders}}}}` when delegating to this subagent.*

Task ID: {{{{task_id}}}}

Parent context: {{{{2-3_sentences_explaining_what_parent_is_doing_and_why_this_subagent}}}}

Input artifacts:
- {{{{artifact_1_label}}}}: {{{{artifact_1_value}}}}
- {{{{artifact_2_label}}}}: {{{{artifact_2_value}}}}

Task: {{{{one_paragraph_task_description_with_done_condition}}}}

Output spec:
- Write to: /home/z/my-project/scratch/task-{{{{task_id}}}}-output.{{{{ext}}}}
- Return format: per the output contract in your skill

Worklog: Read /home/z/my-project/worklog.md for prior work. Append your work record under Task ID {{{{task_id}}}} when done.

Failure: If the task cannot be completed, return the diagnostic specified in your skill's failure-mode section. Do not hang or return empty.
"""


def generate_readme(name: str, domain: str) -> str:
    """Generate a README for the skill."""
    return f"""# {name}

A subagent skill for {domain} tasks.

## Structure

- `SKILL.md` — the subagent's standing instructions (role, context contract, task spec, output contract, tools, worklog protocol)
- `passing_prompt_template.md` — the template the parent fills in when delegating
- `references/` — domain-specific reference files (add as needed)

## Usage

The parent agent composes a passing prompt using `passing_prompt_template.md`, then delegates to this subagent via the Task tool. The subagent loads this skill, reads the passing prompt, executes the task, writes the output to the specified path, appends to the worklog, and returns the structured result.

## Customization

Edit `SKILL.md` to:
- Refine the role and "NOT responsible for" list
- Tighten the done-condition
- Add domain-specific failure modes
- Adjust the tool list

See the parent skill `subagent-skill-creator` for the full design guide.
"""


def main():
    parser = argparse.ArgumentParser(
        description="Scaffold a new subagent skill directory."
    )
    parser.add_argument(
        "--name",
        required=True,
        help="Skill name (kebab-case, e.g., 'my-research-agent')",
    )
    parser.add_argument(
        "--type",
        choices=list(DOMAIN_TEMPLATES.keys()),
        default="generic",
        help="Domain template to use (default: generic)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output directory (default: ./<name>)",
    )
    args = parser.parse_args()

    # Validate name
    if not all(c.isalnum() or c == "-" for c in args.name):
        print(
            f"Error: name '{args.name}' contains invalid characters. Use only lowercase letters, digits, and hyphens.",
            file=sys.stderr,
        )
        sys.exit(1)

    output_dir = Path(args.output) if args.output else Path(f"./{args.name}")
    output_dir = output_dir.resolve()

    if output_dir.exists():
        print(f"Error: output directory {output_dir} already exists.", file=sys.stderr)
        sys.exit(1)

    # Create structure
    (output_dir / "references").mkdir(parents=True, exist_ok=True)

    # Generate files
    skill_md = generate_skill_md(args.name, args.type)
    (output_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")

    passing_prompt = generate_passing_prompt_template(args.name)
    (output_dir / "passing_prompt_template.md").write_text(passing_prompt, encoding="utf-8")

    readme = generate_readme(args.name, args.type)
    (output_dir / "README.md").write_text(readme, encoding="utf-8")

    # Print summary
    print(f"Created subagent skill: {args.name}")
    print(f"  Location: {output_dir}")
    print(f"  Type: {args.type}")
    print(f"  Files:")
    print(f"    - SKILL.md")
    print(f"    - passing_prompt_template.md")
    print(f"    - README.md")
    print(f"    - references/ (empty, add domain-specific files here)")
    print()
    print("Next steps:")
    print(f"  1. Edit SKILL.md to customize the role, task, and contracts")
    print(f"  2. Test the skill with a sample passing prompt")
    print(f"  3. Add reference files to references/ if the skill needs deep domain guidance")


if __name__ == "__main__":
    main()
