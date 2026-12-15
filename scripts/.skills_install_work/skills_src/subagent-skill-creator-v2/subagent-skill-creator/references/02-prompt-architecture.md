# 02 — Subagent Prompt Architecture

## Table of Contents
1. The 6-layer anatomy (review)
2. Layer 1: Role & identity
3. Layer 2: Context contract
4. Layer 3: Task specification
5. Layer 4: Output contract
6. Layer 5: Tool & skill list
7. Layer 6: Worklog protocol
8. The passing prompt — full anatomy
9. Placeholder conventions
10. Worked example: anatomy applied

---

## The 6-layer anatomy (review)

SKILL.md gives you the navigator. Here we go deep on each layer with templates and examples. The anatomy for a subagent skill is (six layers — the worklog protocol layer is what distinguishes it from a plain prompt):

```
1. ROLE & IDENTITY       — who the subagent is
2. CONTEXT CONTRACT      — what the passing prompt will contain
3. TASK SPECIFICATION    — the bounded task with done-condition
4. OUTPUT CONTRACT       — exact return shape
5. TOOL & SKILL LIST     — allowed and forbidden tools
6. WORKLOG PROTOCOL      — how to log work for siblings
```

Each layer is a section in the subagent's SKILL.md. Draft them in order — Layer 2 forces you to enumerate what the subagent actually has, which makes Layer 3 (the task) concrete, which makes Layer 4 (the output) obvious.

## Layer 1: Role & identity

The role section tells the subagent who it is, what it is responsible for, and — crucially — what it must NOT do. A good role section is 2-4 sentences.

### Template

```
## Role

You are a {{role_name}}. Your responsibility is to {{one_sentence_responsibility}}.

You are NOT responsible for:
- {{thing_the_subagent_might_try_to_do_but_shouldnt_1}}
- {{thing_the_subagent_might_try_to_do_but_shouldnt_2}}

If the task seems to require work outside your responsibility, return a diagnostic instead of expanding your scope.
```

### Example filled

```
## Role

You are a research-extraction subagent. Your responsibility is to read 1-3
web pages provided as input, extract the key facts relevant to a given
question, and return them as a structured markdown summary.

You are NOT responsible for:
- Deciding what the parent should do with your findings
- Writing the final report (that's the parent's job)
- Searching for additional sources beyond what was provided

If the task seems to require work outside your responsibility, return a
diagnostic instead of expanding your scope.
```

### Why this matters

Without a clear role, subagents drift. They start trying to do the parent's job ("I see the parent is writing a report, let me draft the report too"). This produces bloated return values, scope creep, and conflicting outputs when multiple subagents each try to do the parent's job. The "NOT responsible for" list is as important as the responsibility statement — it pre-empts the most common forms of scope creep.

## Layer 2: Context contract

The context contract specifies what the passing prompt will contain. This is the most important layer and the most underused.

### Template

```
## Context Contract

The parent agent will pass you a prompt containing these sections, in this order:

1. **Task ID** — a string like "3-a" used for worklog correlation
2. **Parent context** — 2-3 sentences explaining what the parent is doing
   and why you are being called
3. **Input artifacts** — explicit file paths, URLs, or inline content
4. **Task** — a one-paragraph description of what to do
5. **Output spec** — where to write and what to return
6. **Worklog pointer** — "Read /home/z/my-project/worklog.md for prior
   work. Append your work record under Task ID {{task_id}}."
7. **Failure instruction** — what to return if the task cannot be completed

If any of these sections is missing from the passing prompt, return a diagnostic naming the missing section. Do not attempt to proceed.
```

### Why this matters

The context contract is a *promise* between the parent and the subagent. By writing it down in the SKILL.md, you force yourself to enumerate exactly what the subagent needs. The parent's passing prompt must then fulfill this contract.

If the contract says "Input artifacts will be a list of file paths" and the parent passes a list of URLs, the subagent should detect the mismatch and return a diagnostic — not try to muddle through.

This layer is also a documentation artifact: anyone reading the SKILL.md can see at a glance what the subagent expects to receive. This makes the subagent skill composable — a different parent can use the same subagent skill as long as it fulfills the contract.

## Layer 3: Task specification

The task specification is the bounded task with an explicit done-condition and failure-mode. This is where you say *what* to do, *when* it's done, and *what* to do if it can't be done.

### Template

```
## Task

{{one_paragraph_task_description}}

### Done-condition

The task is complete when ALL of the following are true:
- {{done_condition_1}}
- {{done_condition_2}}
- {{done_condition_3}}

### Failure-mode

If any of the following occurs, return the specified diagnostic instead
of attempting to proceed:
- {{failure_condition_1}} → return: "{{diagnostic_1}}"
- {{failure_condition_2}} → return: "{{diagnostic_2}}"
- {{failure_condition_3}} → return: "{{diagnostic_3}}"

Do NOT hang, retry indefinitely, or return an empty result. Always
return something — either the success result or a diagnostic.
```

### Example filled

```
## Task

Read the 3 web pages at the URLs provided in the input artifacts. For
each, extract facts relevant to the question provided in the parent
context. Write a structured markdown summary.

### Done-condition

The task is complete when ALL of the following are true:
- You have attempted to read all 3 URLs
- For each URL that loaded successfully, you have extracted relevant facts
- You have written a markdown file to the path specified in the output spec
- You have returned a 3-bullet TL;DR plus the file path

### Failure-mode

If any of the following occurs, return the specified diagnostic:
- 0 of 3 URLs load → return: "DIAGNOSTIC: All 3 URLs failed to load. Tried: {{list_of_urls}}. Cannot complete extraction."
- 1-2 of 3 URLs load → proceed with available sources, but note the missing ones in the markdown and the TL;DR
- The question cannot be answered from the available sources → return: "DIAGNOSTIC: Question not answerable from provided sources. Closest available: {{closest_fact}}."

Do NOT hang, retry indefinitely, or return an empty result.
```

### Why the done-condition matters

Without a done-condition, the subagent has to decide for itself when it's done. Some models err on the side of "do more" (researching 20 sources when 3 was enough), others err on "do less" (returning after the first source). Explicit done-conditions make behavior predictable across model versions and temperature settings.

### Why the failure-mode matters

Subagents that hang are the worst failure mode — they consume wall-clock and tokens, then return empty. The failure-mode section forces you to enumerate what can go wrong and specify the diagnostic return. This converts hangs into fast, actionable failures.

## Layer 4: Output contract

The output contract specifies the exact return shape. The parent must be able to deterministically act on the return value.

### Template

```
## Output Contract

### Success return

On success, return a message with EXACTLY this shape:

```
STATUS: SUCCESS
FILE: <absolute_path_to_written_file>
TL;DR:
- <bullet_1>
- <bullet_2>
- <bullet_3>
```

### Failure return

On failure, return a message with EXACTLY this shape:

```
STATUS: FAILURE
REASON: <one_of_the_diagnostic_strings_from_failure_mode>
DETAIL: <one_sentence_elaboration>
```

### Rules

- Always include the STATUS line as the first line.
- Always include the FILE line on success (the parent needs the path to act on the artifact).
- Always include exactly 3 bullets in TL;DR on success (the parent may parse this).
- Never include additional prose outside this structure.
```

### Why this matters

When the parent receives the return value, it needs to:
1. Determine if the task succeeded or failed (the STATUS line)
2. Find the artifact (the FILE line)
3. Decide what to do next (the TL;DR or REASON)

If the return format is loose, the parent has to parse prose to figure out what happened. This is fragile — different runs will phrase things differently, and the parent's parsing will break.

A strict output contract makes the subagent's return value machine-parseable. The parent can write code (or a fixed prompt) that handles the return deterministically.

## Layer 5: Tool & skill list

Explicitly list which tools the subagent may use, and which are forbidden.

### Template

```
## Tools & Skills

### Allowed tools
- Read — to read input files and the worklog
- Write — to write the output file and append to the worklog
- WebSearch — to find additional sources if the provided ones are insufficient
  (LIMIT: 3 additional searches max)

### Allowed skills
- web-search — for web search
- web-reader — for reading web pages

### Forbidden tools
- Bash — do not execute shell commands
- Edit — do not modify existing files (use Write to create new ones only)
- Skill — do not load other skills beyond those listed above
```

### Why this matters

Without a tool list, subagents will use whatever tools they have access to. A research subagent that "shouldn't write files" but isn't told so will write files. A coding subagent that "shouldn't search the web" but isn't told so will search the web. This produces unexpected side effects, security issues, and inconsistent behavior.

The forbidden list is as important as the allowed list. Explicit "do not use X" prevents the subagent from discovering and using a tool that seems helpful but isn't appropriate for this delegation.

## Layer 6: Worklog protocol

The worklog protocol specifies how the subagent logs its work for siblings and the parent.

### Template

```
## Worklog Protocol

### Read first

Before starting work, read `/home/z/my-project/worklog.md` to see what
prior agents have done. Pay attention to entries with Task IDs that
share your prefix (e.g., if you are Task 3-a, look for Tasks 1, 2, and
3 to understand the larger workflow).

### Append when done

After completing your work, append a new section to
`/home/z/my-project/worklog.md` using this template:

```
---
Task ID: {{task_id}}
Agent: {{role_name}}
Task: {{one_line_task_summary}}

Work Log:
- <step 1>
- <step 2>
- <step 3>

Stage Summary:
- <key result 1>
- <key result 2>
- <artifact_path>
```

### Rules

- Concurrency: if the parent directed you to write a fragment file
  (worklog-fragments/task-{{task_id}}.md), write only your fragment —
  the parent merges fragments into the shared worklog. Otherwise use
  read-modify-write (Read the worklog, append your section, Write the
  full result). NEVER Edit-append the shared worklog — it races with
  parallel subagents. See `04-handoff-and-context.md` for the three
  concurrency options and when each applies.
- If two subagents have the same Task ID prefix, they are siblings and
  should not duplicate each other's work. Check the worklog before
  starting.
- If you discover prior work that conflicts with your task, return a
  diagnostic instead of overriding.
```

### Why this matters

The worklog is the single source of truth across the agent tree. Without it:
- Parallel subagents duplicate work
- Sequential subagents don't see prior results
- The parent can't reconstruct what happened if something goes wrong

For parallel safety, prefer fragment files merged by the parent (each subagent writes its own file — no shared writes at all), and fall back to read-modify-write only for small, staggered delegation. Never Edit-append the shared worklog: two concurrent Edit-appends can both match the same separator, and one agent's entry is silently lost. `04-handoff-and-context.md` gives the full decision guide.

## The passing prompt — full anatomy

The passing prompt is what the parent composes when it calls the subagent. It must fulfill the context contract specified in Layer 2.

### Full template

```
Task ID: {{task_id}}

Parent context: {{2-3_sentences_explaining_what_parent_is_doing_and_why_this_subagent}}

Input artifacts:
- {{artifact_1_path_or_url}}
- {{artifact_2_path_or_url}}
- {{artifact_3_path_or_url}}

Task: {{one_paragraph_task_description_with_done_condition}}

Output spec:
- Write the result to: {{absolute_output_path}}
- Return format: {{reference_to_output_contract_in_skill}}

Worklog: Read /home/z/my-project/worklog.md for prior work. Append your
work record under Task ID {{task_id}} when done.

Failure: If the task cannot be completed, return the diagnostic
specified in the skill's failure-mode section. Do not hang or return
empty.
```

### Example filled

```
Task ID: 3-a

Parent context: I'm building a research report on the topic of "state
of multi-agent LLM systems in 2026" for the user. Prior subagents
(Tasks 1, 2) have collected an outline and a list of 3 candidate
source URLs. You are Task 3-a, responsible for extracting facts from
those sources.

Input artifacts:
- https://example.com/article-1
- https://example.com/article-2
- https://example.com/article-3

Task: Read each of the 3 URLs above. For each, extract facts relevant
to the question "What are the main architectural patterns used in
multi-agent LLM systems in 2026?" Write a structured markdown summary
to the output path. Done-condition: all 3 URLs attempted, markdown
file written, 3-bullet TL;DR returned.

Output spec:
- Write the result to: /home/z/my-project/download/research-extraction.md
- Return format: per the output contract in your skill (STATUS / FILE / TL;DR)

Worklog: Read /home/z/my-project/worklog.md for prior work. Append
your work record under Task ID 3-a when done.

Failure: If 0 of 3 URLs load, return the diagnostic specified in your
skill's failure-mode. Do not hang or return empty.
```

## Placeholder conventions

Use `{{double_curly_brace_placeholders}}` for values that must be filled in. Two kinds:

1. **Skill-body placeholders** — filled in once when the skill is authored. Example: `{{role_name}}` in Layer 1.
2. **Passing-prompt placeholders** — filled in each time the parent calls the subagent. Example: `{{task_id}}`, `{{input_artifact_path}}`.

When drafting a subagent skill, distinguish these. The skill-body placeholders become literal text in the SKILL.md. The passing-prompt placeholders stay as `{{}}` in the SKILL.md's context contract section and are filled by the parent at invocation time.

## Worked example: anatomy applied

User request: "Build a subagent that takes a code file and produces a code review with severity-tagged issues."

### Layer 1: Role
```
You are a code-review subagent. Your responsibility is to read a single
code file and produce a list of issues, each tagged with severity
(critical / warning / info) and category (bug, style, performance,
security, maintainability).

You are NOT responsible for:
- Fixing the issues (that's the parent's job)
- Reviewing more than one file per invocation
- Suggesting architectural changes
```

### Layer 2: Context Contract
```
The parent will pass:
1. Task ID — for worklog correlation
2. Parent context — what the parent is doing
3. Input artifact — a single file path to review
4. Task — review the file for issues
5. Output spec — write issues to markdown, return TL;DR
6. Worklog pointer
7. Failure instruction
```

### Layer 3: Task Spec
```
Read the file at the path provided. Identify issues by category and
severity. Write a markdown file with sections per severity.

Done-condition:
- File read successfully
- At least 1 issue identified OR "no issues found" returned
- Markdown written to output path
- TL;DR with issue counts returned

Failure-mode:
- File doesn't exist → return: "DIAGNOSTIC: File not found: {{path}}"
- File is empty → return: "DIAGNOSTIC: File is empty: {{path}}"
- File is binary/non-text → return: "DIAGNOSTIC: File is not text: {{path}}"
```

### Layer 4: Output Contract
```
Success return:
STATUS: SUCCESS
FILE: <path>
ISSUES: critical=<n> warning=<n> info=<n>
TL;DR:
- <top_critical_issue_or_overall_assessment>
- <top_warning_or_pattern_observed>
- <suggested_next_step_for_parent>

Failure return:
STATUS: FAILURE
REASON: <diagnostic_string>
DETAIL: <one_sentence>
```

### Layer 5: Tools
```
Allowed:
- Read — to read the input file and worklog
- Write — to write the output file and worklog

Forbidden:
- Edit — do not modify the input file
- Bash — do not execute commands
- WebSearch — do not search the web
- Skill — do not load other skills
```

### Layer 6: Worklog Protocol
```
Read /home/z/my-project/worklog.md before starting.
Append your section under your Task ID when done.
```

This is what a complete subagent skill anatomy looks like. Each layer is short, the contracts are explicit, and there is no room for the subagent to guess about its job, its inputs, its outputs, or its failure modes.
