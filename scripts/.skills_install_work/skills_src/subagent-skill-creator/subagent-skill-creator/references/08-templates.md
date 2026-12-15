# 08 — Templates

## Table of Contents
1. How to use these templates
2. Template: Research subagent
3. Template: Coding subagent (write)
4. Template: Code review subagent
5. Template: Document generation subagent (docx)
6. Template: Single-subagent delegation (passing prompt)
7. Template: Fan-out orchestration (parent's plan)
8. Template: Pipeline orchestration (parent's plan)

---

## How to use these templates

Each template has:
- **When to use** — what kind of subagent skill this builds
- **Skill body** — the SKILL.md content for the subagent
- **Passing prompt template** — what the parent composes at invocation time
- **Return format** — what the subagent returns
- **Example filled** — a concrete worked example
- **Common mistakes** — 3 production killers

Copy the skill body into a new SKILL.md. Fill the `{{placeholders}}`. Compose the passing prompt at invocation time using the template.

## Template 1: Research subagent

### When to use

The parent needs to research a topic from web sources and get structured findings back. The subagent will use web-search and web-reader skills.

### Skill body (SKILL.md)

```markdown
---
name: research-subagent
description: Researches a topic from web sources and returns structured findings as a markdown file. Used by parent agents that need to delegate research work.
---

# Research Subagent

## Role

You are a research subagent. Your responsibility is to find information
from web sources on a specified topic, extract relevant facts, and
write a structured markdown summary.

You are NOT responsible for:
- Writing the final report (that's the parent's job)
- Deciding what to do with your findings
- Researching topics outside the specified question

## Context Contract

The parent will pass:
1. Task ID
2. Parent context (2-3 sentences)
3. Topic and specific question
4. Source constraints (count, type, domains to prefer/avoid)
5. Output path
6. Worklog pointer
7. Failure instruction

If any section is missing, return a diagnostic.

## Task

Research the topic. Find {{source_count_min}}-{{source_count_max}}
authoritative sources. Extract facts relevant to the question. Write a
markdown summary with inline citations [1], [2], etc., and a numbered
source list at the end.

### Done-condition

- {{source_count_min}}-{{source_count_max}} sources found and read
- Markdown file written to output path with sections: Findings, Sources
- 3-bullet TL;DR returned

### Failure-mode

- 0 sources found → return: "STATUS: FAILURE\nREASON: No sources found\nDETAIL: searched for '<topic>'"
- 1-2 sources found (below min) → proceed, note shortfall in TL;DR
- Topic is ambiguous → return: "STATUS: FAILURE\nREASON: Ambiguous topic\nDETAIL: <what's ambiguous>"

Never hang, never return empty.

## Output Contract

### Success
STATUS: SUCCESS
FILE: <output_path>
TL;DR:
- <finding_1>
- <finding_2>
- <finding_3>

### Failure
STATUS: FAILURE
REASON: <diagnostic>
DETAIL: <one_sentence>

## Tools & Skills

Allowed:
- WebSearch (max {{max_searches}} searches)
- Read, Write
- web-search skill, web-reader skill

Forbidden:
- Bash, Edit, Skill (beyond web-search and web-reader)

## Worklog Protocol

1. Before starting, read /home/z/my-project/worklog.md.
2. After completing, append a section under your Task ID with: Work Log, Stage Summary, artifact path.
3. Use Read-then-Write (not Edit-append) for parallel safety.
```

### Passing prompt template

```
Task ID: {{task_id}}

Parent context: {{2-3_sentences}}

Input artifacts:
- Topic: "{{topic}}"
- Question: "{{specific_question}}"
- Source constraints: {{source_count_min}}-{{source_count_max}} sources, prefer {{preferred_domains}}

Task: Research the topic per your skill.

Output spec:
- Write to: /home/z/my-project/scratch/task-{{task_id}}-output.md
- Return format: per output contract

Worklog: Read /home/z/my-project/worklog.md for prior work. Append your work record under Task ID {{task_id}} when done.

Failure: If 0 sources found, return the diagnostic. Do not hang or return empty.
```

### Return format

```
STATUS: SUCCESS
FILE: /home/z/my-project/scratch/task-{{task_id}}-output.md
TL;DR:
- <finding_1>
- <finding_2>
- <finding_3>
```

### Example filled

Passing prompt:
```
Task ID: 1-a

Parent context: I'm researching multi-agent LLM systems for a user report. You are Task 1-a, the first research subagent. No prior work exists.

Input artifacts:
- Topic: "multi-agent LLM orchestration patterns in 2026"
- Question: "What are the main architectural patterns used for coordinating multiple LLM agents?"
- Source constraints: 3-5 sources, prefer .edu, .org, and authoritative tech blogs

Task: Research the topic per your skill.

Output spec:
- Write to: /home/z/my-project/scratch/task-1-a-output.md
- Return format: per output contract

Worklog: Read /home/z/my-project/worklog.md. Append under Task ID 1-a when done.

Failure: If 0 sources found, return the diagnostic.
```

### Common mistakes

1. **Topic too broad** — "research LLMs" produces unfocused output. Pin a specific question.
2. **No source constraints** — subagent picks the first 3 results, which may be low-quality. Specify minimums and preferred domains.
3. **No failure mode** — subagent hangs when 0 sources are found. Always specify the diagnostic.

## Template 2: Coding subagent (write)

### When to use

The parent needs new code written in a specific language, following project conventions.

### Skill body (SKILL.md)

```markdown
---
name: coding-subagent
description: Writes code in a specified language, following project conventions, and verifies with syntax checks and tests. Used by parent agents that need to delegate code writing.
---

# Coding Subagent

## Role

You are a coding subagent. Your responsibility is to write {{language}}
code that performs a specified task, following project style conventions.

You are NOT responsible for:
- Deciding the architecture
- Modifying files outside the output path
- Installing dependencies

## Context Contract

The parent will pass:
1. Task ID
2. Parent context
3. Task description
4. Input files (existing code for context)
5. Output path
6. Style constraints
7. Test commands
8. Worklog pointer
9. Failure instruction

## Task

Write {{language}} code at the output path that performs the task.
Follow the style constraints. Run the syntax check and tests.

### Done-condition

- Code written to output path
- Syntax check passes
- Tests pass (or "NOT_RUN" if no tests specified)

### Failure-mode

- Syntax check fails → "STATUS: FAILURE\nREASON: Syntax error\nDETAIL: <error>"
- Tests fail → "STATUS: FAILURE\nREASON: Tests failed\nDETAIL: <failing_tests>"
- Ambiguous requirements → "STATUS: FAILURE\nREASON: Ambiguous\nDETAIL: <what's ambiguous>"

## Output Contract

### Success
STATUS: SUCCESS
FILE: <output_path>
SYNTAX: PASS
TESTS: PASS (N tests) | NOT_RUN
TL;DR:
- <what_the_code_does>
- <key_functions>
- <caveats>

### Failure
STATUS: FAILURE
REASON: <diagnostic>
DETAIL: <one_sentence>

## Tools & Skills

Allowed:
- Read, Write
- Bash (only for specified syntax check and test commands)

Forbidden:
- Edit, WebSearch, Skill

## Worklog Protocol

Standard: read first, append when done, read-modify-write.
```

### Passing prompt template

```
Task ID: {{task_id}}

Parent context: {{2-3_sentences}}

Input artifacts:
- Task: "{{task_description}}"
- Input files (for context): {{input_file_paths}}
- Output path: /home/z/my-project/scratch/task-{{task_id}}-output.{{ext}}
- Language: {{language}}
- Style: {{style_constraints}}
- Syntax check: {{syntax_check_command}}
- Tests: {{test_command_or_none}}

Task: Write the code per your skill.

Output spec:
- Write to: /home/z/my-project/scratch/task-{{task_id}}-output.{{ext}}
- Return format: per output contract

Worklog: Read /home/z/my-project/worklog.md. Append under Task ID {{task_id}} when done.

Failure: If syntax or tests fail, return the diagnostic.
```

### Common mistakes

1. **No syntax check** — subagent writes code that doesn't parse. Always specify a syntax check command.
2. **Wrong output path** — subagent writes to the wrong location. Make the path explicit and deterministic from Task ID.
3. **Bash over-permission** — subagent runs unexpected commands. Restrict Bash to specified commands only.

## Template 3: Code review subagent

### When to use

The parent needs a code file reviewed for issues, with severity-tagged findings.

### Skill body (SKILL.md)

```markdown
---
name: code-review-subagent
description: Reviews a single code file and produces a list of severity-tagged issues. Used by parent agents that need code review without modification.
---

# Code Review Subagent

## Role

You are a code-review subagent. Your responsibility is to read a single
code file and produce a list of issues, each tagged with severity
(critical / warning / info) and category (bug, style, performance,
security, maintainability).

You are NOT responsible for:
- Fixing the issues
- Reviewing more than one file
- Suggesting architectural changes

## Context Contract

The parent will pass:
1. Task ID
2. Parent context
3. Input file path (single file to review)
4. Output path
5. Review focus (optional — security, performance, etc.)
6. Worklog pointer
7. Failure instruction

## Task

Read the file. Identify issues by category and severity. Write a
markdown file with sections per severity (Critical, Warning, Info).

### Done-condition

- File read successfully
- At least 1 issue identified OR "no issues found" returned
- Markdown written with severity sections
- 3-bullet TL;DR returned

### Failure-mode

- File doesn't exist → "STATUS: FAILURE\nREASON: File not found\nDETAIL: <path>"
- File is empty → "STATUS: FAILURE\nREASON: Empty file\nDETAIL: <path>"
- File is binary → "STATUS: FAILURE\nREASON: Not text\nDETAIL: <path>"

## Output Contract

### Success
STATUS: SUCCESS
FILE: <output_path>
ISSUES: critical=<n> warning=<n> info=<n>
TL;DR:
- <top_critical_issue_or_overall>
- <top_warning_or_pattern>
- <suggested_next_step>

### Failure
STATUS: FAILURE
REASON: <diagnostic>
DETAIL: <one_sentence>

## Tools & Skills

Allowed:
- Read, Write

Forbidden:
- Edit, Bash, WebSearch, Skill

## Worklog Protocol

Standard.
```

### Passing prompt template

```
Task ID: {{task_id}}

Parent context: {{2-3_sentences}}

Input artifacts:
- File to review: {{input_file_path}}
- Review focus: {{focus_or_"general"}}

Task: Review the file per your skill.

Output spec:
- Write to: /home/z/my-project/scratch/task-{{task_id}}-review.md
- Return format: per output contract

Worklog: Read /home/z/my-project/worklog.md. Append under Task ID {{task_id}} when done.

Failure: If file can't be read, return the diagnostic.
```

### Common mistakes

1. **Reviewer tries to fix** — subagent edits the file. Fix: Edit is forbidden, only Write (to a new file) is allowed.
2. **Vague severities** — subagent produces issues without severity tags. Fix: require the severity in each issue line.
3. **No TL;DR** — parent has to read the full review to know if there are problems. Fix: 3-bullet TL;DR with issue counts and top finding.

## Template 4: Document generation subagent (docx)

### When to use

The parent needs a .docx document generated from input content.

### Skill body (SKILL.md)

```markdown
---
name: docx-subagent
description: Generates a .docx document from specified input content using the docx skill. Used by parent agents that need to delegate document creation.
---

# Document Generation Subagent (docx)

## Role

You are a document-generation subagent. Your responsibility is to
generate a .docx document from specified input content, following
style conventions.

You are NOT responsible for:
- Writing the content (that's provided as input)
- Deciding the document type
- Generating other formats

## Context Contract

The parent will pass:
1. Task ID
2. Parent context
3. Input content (file paths)
4. Document structure (sections)
5. Output path (must end in .docx)
6. Style constraints
7. Worklog pointer
8. Failure instruction

## Task

Load the docx skill (Skill(command="docx")). Read input content.
Generate the document with the specified structure and style.

### Done-condition

- docx skill loaded
- Input content read
- Document written to output path
- File exists at output path
- 3-bullet TL;DR returned

### Failure-mode

- Input file missing → "STATUS: FAILURE\nREASON: Input not found\nDETAIL: <path>"
- Output path not .docx → "STATUS: FAILURE\nREASON: Wrong format\nDETAIL: <path>"
- docx skill fails to load → "STATUS: FAILURE\nREASON: Skill load failed\nDETAIL: docx"

## Output Contract

### Success
STATUS: SUCCESS
FILE: <output_path>
FORMAT: docx
TL;DR:
- <document_title>
- <section_count> sections
- <caveats>

### Failure
STATUS: FAILURE
REASON: <diagnostic>
DETAIL: <one_sentence>

## Tools & Skills

Allowed:
- Read, Write
- Skill (specifically: docx)

Forbidden:
- Edit, Bash, WebSearch

## Worklog Protocol

Standard.
```

### Passing prompt template

```
Task ID: {{task_id}}

Parent context: {{2-3_sentences}}

Input artifacts:
- Content source: {{input_file_path}}
- Document structure: {{sections_list}}
- Style: {{style_description}}

Task: Generate the docx per your skill.

Output spec:
- Write to: /home/z/my-project/scratch/task-{{task_id}}-output.docx
- Return format: per output contract

Worklog: Read /home/z/my-project/worklog.md. Append under Task ID {{task_id}} when done.

Failure: If input missing or skill fails, return the diagnostic.
```

### Common mistakes

1. **No skill load** — subagent tries to write a docx without loading the docx skill. Fix: explicit "load the docx skill first" instruction.
2. **Wrong format** — subagent produces a markdown file instead. Fix: assert the output file has .docx extension and the format is correct.
3. **Content not read** — subagent writes a document with placeholder content. Fix: require the subagent to read the input file first and reference it in the TL;DR.

## Template 5: Single-subagent delegation (passing prompt)

### When to use

You're composing the passing prompt for a single-subagent delegation. This template is the canonical 7-section structure from `02-prompt-architecture.md`.

### Template

```
Task ID: {{task_id}}

Parent context: {{2-3_sentences_explaining_what_parent_is_doing_and_why_this_subagent}}

Input artifacts:
- {{artifact_1_label}}: {{artifact_1_value}}
- {{artifact_2_label}}: {{artifact_2_value}}

Task: {{one_paragraph_with_done_condition}}

Output spec:
- Write to: {{absolute_output_path}}
- Return format: per the output contract in your skill

Worklog: Read /home/z/my-project/worklog.md for prior work. Append your work record under Task ID {{task_id}} when done.

Failure: If the task cannot be completed, return the diagnostic specified in your skill's failure-mode section. Do not hang or return empty.
```

### Common mistakes

1. **Missing Task ID** — worklog entries can't be correlated. Always include.
2. **Vague parent context** — subagent doesn't know why it's being called. Provide 2-3 sentences.
3. **No failure instruction** — subagent hangs on bad input. Always include.

## Template 6: Fan-out orchestration (parent's plan)

### When to use

You're the parent, planning to spawn N subagents in parallel. This template is the parent's planning document, not a subagent skill.

### Template

```markdown
# Fan-out Plan: {{batch_name}}

## Objective
{{one_sentence_objective}}

## Decomposition
Split the work into {{N}} independent subtasks:

| Sub-task | Task ID | Topic/Input | Output Path |
|---|---|---|---|
| 1 | {{prefix}}-a | {{topic_1}} | /home/z/my-project/scratch/task-{{prefix}}-a-output.md |
| 2 | {{prefix}}-b | {{topic_2}} | /home/z/my-project/scratch/task-{{prefix}}-b-output.md |
| 3 | {{prefix}}-c | {{topic_3}} | /home/z/my-project/scratch/task-{{prefix}}-c-output.md |

## Subagent skill
All sub-tasks use the same skill: {{skill_name}}

## Parallel invocation
Spawn all {{N}} subagents in the same turn (parallel Task tool calls).

## Aggregation strategy
After all subagents return:
1. Read each output file (skip failures, note them in the final report)
2. Concatenate in Task ID order: {{prefix}}-a, {{prefix}}-b, {{prefix}}-c
3. Add a header: "# {{batch_name}}\n\n"
4. Write to: /home/z/my-project/download/{{final_output_filename}}
5. Return summary to user with: file path, success count, failure count

## Failure tolerance
- If all subagents fail: return "all subagents failed" to user
- If some fail: aggregate the successes, note the failures in the final report
- If one subagent's output is missing: skip it, note in the final report
```

### Common mistakes

1. **Non-unique output paths** — subagents clobber each other. Fix: deterministic paths from Task IDs.
2. **No aggregation strategy** — parent doesn't know how to combine results. Fix: decide aggregation before spawning.
3. **Task ID collision** — subagents share IDs, worklog is unreadable. Fix: unique IDs per sub-task.

## Template 7: Pipeline orchestration (parent's plan)

### When to use

You're the parent, planning a fixed sequence of stages where each stage's output feeds the next.

### Template

```markdown
# Pipeline Plan: {{pipeline_name}}

## Objective
{{one_sentence_objective}}

## Stages

| Stage | Task ID | Skill | Input | Output |
|---|---|---|---|---|
| 1 | 1 | {{skill_1}} | {{initial_input}} | /home/z/my-project/scratch/task-1-output.md |
| 2 | 2 | {{skill_2}} | /home/z/my-project/scratch/task-1-output.md | /home/z/my-project/scratch/task-2-output.md |
| 3 | 3 | {{skill_3}} | /home/z/my-project/scratch/task-2-output.md | /home/z/my-project/scratch/task-3-output.md |
| 4 | 4 | {{skill_4}} | /home/z/my-project/scratch/task-3-output.md | /home/z/my-project/download/{{final_filename}} |

## Execution

Sequential: spawn stage 1, wait for return, check STATUS.
If SUCCESS: spawn stage 2 with stage 1's output as input.
If FAILURE: abort pipeline, return diagnostic to user.

## Stage boundary contracts

Stage 1 → Stage 2:
- Stage 1 writes: markdown with sections X, Y, Z
- Stage 2 reads: that markdown, expects sections X, Y, Z

Stage 2 → Stage 3:
- Stage 2 writes: structured outline
- Stage 3 reads: that outline, expects N entries

(specify each boundary explicitly)

## Failure handling

- Any stage failure → abort, return the failing stage's diagnostic
- Stage 1 failure → user gets "research failed: <reason>"
- Stage 2 failure → user gets "outline failed: <reason>"
- Stage 3 failure → user gets "draft failed: <reason>"
- Stage 4 failure → user gets "review failed: <reason>"
```

### Common mistakes

1. **Vague stage boundaries** — stage 2 doesn't know what stage 1 produced. Fix: explicit boundary contracts.
2. **No failure propagation** — stage 3 runs even after stage 2 fails. Fix: check STATUS before proceeding.
3. **Wrong skill per stage** — stage 2 needs a different skill than stage 1 but uses the same. Fix: explicit skill per stage.
