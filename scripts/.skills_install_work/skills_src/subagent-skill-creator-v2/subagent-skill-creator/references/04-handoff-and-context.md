# 04 — Handoff and Context

## Table of Contents
1. The handoff problem
2. The worklog discipline
3. Task ID conventions
4. Artifact sharing
5. Return format discipline
6. Parent/child context boundaries
7. Parallel safety patterns
8. Worked example: a 5-agent fan-out

---

## The handoff problem

When a parent delegates to a subagent, two contexts meet:
- The parent's context (rich, multi-turn, includes user requests and prior reasoning)
- The subagent's context (just the passing prompt, plus any skills it loads)

The handoff is the bridge between these. A well-designed handoff transfers exactly the context the subagent needs — no more, no less — and specifies exactly how the subagent's output returns to the parent.

A poorly-designed handoff either:
- Transfers too little (the subagent lacks critical context and guesses wrong)
- Transfers too much (the passing prompt is bloated, the subagent latches onto the wrong cues)
- Transfers the wrong shape (the subagent has the right info but in a format it can't use)
- Returns the wrong shape (the parent can't act on the subagent's return value)

The discipline in this file addresses all four failure modes.

## The worklog discipline

The worklog is a single file — `/home/z/my-project/worklog.md` — that serves as the shared memory across the entire agent tree. Every agent (parent, subagent, sub-subagent) reads from and appends to this file.

### Why a single worklog

A single worklog is better than per-agent logs because:
- **Discoverability** — any agent can see what any other agent has done by reading one file
- **Coordination** — parallel agents can detect each other's work and avoid duplication
- **Auditability** — the parent can reconstruct the entire agent tree's behavior from one file
- **Simplicity** — one file path, one format, one protocol

The alternative — each agent keeps its own log — fragments the history and requires the parent to know where each agent's log lives. This breaks down quickly as the agent tree grows.

### Worklog format

```
---
Task ID: <id>
Agent: <role_name>
Task: <one_line_summary>

Work Log:
- <step 1>
- <step 2>
- <step 3>

Stage Summary:
- <key result 1>
- <key result 2>
- <artifact_path>
```

Each agent appends a section with this format. The `---` separator delimits sections.

### When to read the worklog

Every subagent should read the worklog *before* starting work. Reasons:
- See what prior agents have done (avoid duplication)
- See what parallel siblings are doing (avoid collision)
- Understand the larger workflow context (parent context is brief; worklog is detailed)

The passing prompt should explicitly tell the subagent to read the worklog:
```
Worklog: Read /home/z/my-project/worklog.md for prior work. Append
your work record under Task ID {{task_id}} when done.
```

### When to write the worklog

Every subagent should append to the worklog *after* completing work. This includes:
- Successful completion (with artifact paths and key results)
- Partial completion (with what was done and what wasn't)
- Failure (with the diagnostic and what was tried)

Even failures should be logged. A failure log entry is critical for:
- The parent to understand why the overall task didn't complete
- Sibling subagents to know not to retry the same thing
- Future debugging (the worklog is the audit trail)

### Appending under concurrency — three options, strongest first

When multiple subagents run in parallel and all need to append to the worklog,
naive Edit-append races badly. Know the real tradeoffs:

**Option A — fragment files, merged by the parent (strongest).**

Each subagent writes its own fragment, and only the parent ever writes the
shared worklog. No two agents ever write the same file, so no last-writer-wins
loss is possible:

```
1. Each subagent writes its entry to
   /home/z/my-project/worklog-fragments/task-{{task_id}}.md
2. The parent, after collecting all returns, reads every fragment and
   appends them (in Task ID order) to /home/z/my-project/worklog.md
3. The parent deletes the fragments it merged
```

Use this when subagents genuinely run concurrently. The cost is one extra
parent step — cheap insurance against silently losing an agent's record.

**Option B — platform-level locking (if your runtime provides it).**

If the platform offers advisory file locking (e.g., `flock` on POSIX, or a
serialization API on tool calls), wrap the read-modify-write cycle in a lock.
This preserves the single-file model but depends on runtime features the
subagent cannot assume — check whether they actually exist before relying on
this option.

**Option C — read-modify-write (weakest, acceptable for low concurrency).**

```
1. Read the current worklog contents
2. Compose your new section
3. Write the full new contents (existing + your section) back to the file
```

Be honest about what this guarantees: it is *not* atomic. Under true
concurrency, last-writer-wins still loses exactly one agent's entry — which is
the failure the pattern exists to prevent. It merely narrows the race window
(the agent sees recent state before writing) and, because the whole file is
rewritten, a lost update loses *one section*, never the whole file. Choose it
only when fan-out width is small (2-3), writes are staggered, or Options A/B
are unavailable.

The forbidden pattern in all cases:
```
Edit(worklog_path, old_str="---\n", new_str="---\nNEW SECTION\n---\n")
```
This races worst of all: two subagents can both match the same `---\n`, and
one's edit will fail or silently overwrite the other's.

**Choosing:** fan-out of 4+ or unknown timing → A. Runtime guarantees a lock →
B. Small, staggered delegation → C. When in doubt, A — a merge step the parent
performs once is always cheaper than reconstructing what a lost entry said.

## Task ID conventions

Task IDs are the addressing scheme for the agent tree. A good convention makes the tree structure legible.

### Recommended convention

```
1          — top-level task (parent's first subagent)
2          — top-level task (parent's second subagent)
3          — top-level task (parent's third subagent, often a fan-out batch)
3-a        — first sub-task of task 3 (parallel fan-out)
3-b        — second sub-task of task 3 (parallel fan-out)
3-c        — third sub-task of task 3 (parallel fan-out)
3-a-i      — first sub-sub-task of task 3-a (hierarchical)
3-a-ii     — second sub-sub-task of task 3-a (hierarchical)
```

### Rules

1. **Top-level tasks get plain integers** — `1`, `2`, `3`. These are subagents spawned directly by the parent.
2. **Parallel fan-out sub-tasks get letter suffixes** — `3-a`, `3-b`, `3-c`. These are subagents spawned in parallel by the parent (or by a subagent in hierarchical patterns).
3. **Hierarchical sub-sub-tasks get roman numeral suffixes** — `3-a-i`, `3-a-ii`. These are sub-subagents spawned by a subagent.
4. **Don't go deeper than 3 levels** — `3-a-i` is fine. `3-a-i-A` is a sign you should restructure.
5. **Numbers don't imply order** — `3-a` and `3-b` run in parallel; the letters are just IDs, not sequencing.

### Why this matters

Without a convention, Task IDs become ad-hoc and the worklog becomes unreadable. With a convention, the parent can:
- Tell at a glance which subagents ran in parallel (same prefix, different letter suffixes)
- Tell which subagent spawned which (prefix nesting)
- Find a specific subagent's log entry by ID

## Artifact sharing

Artifacts (files written by subagents) are the durable outputs of the agent tree. The discipline is: **every artifact has a known path, and the path is communicated in the worklog.**

### Path conventions

```
/home/z/my-project/download/                    — final deliverables
/home/z/my-project/scratch/                     — intermediate artifacts
/home/z/my-project/scratch/task-3-a-output.md   — one artifact per subagent
/home/z/my-project/scratch/task-3-b-output.md
```

### Rules

1. **One artifact per subagent** — each subagent writes to its own file. Don't have two subagents write to the same file.
2. **Paths are deterministic from Task IDs** — `task-{id}-output.{ext}`. The parent can compute the path without the subagent having to communicate it.
3. **Intermediate artifacts go in scratch/**, final deliverables go in download/. Subagents that produce intermediate work write to scratch/. The parent (or a final-stage subagent) moves the final deliverable to download/.
4. **Artifact paths are in the worklog** — every worklog Stage Summary includes the artifact path(s) the subagent produced. This is how the parent finds them.

### Passing artifacts between subagents

In a pipeline, Subagent 1's output is Subagent 2's input. The passing prompt for Subagent 2 must include the artifact path:

```
Input artifacts:
- /home/z/my-project/scratch/task-1-output.md  (Subagent 1's research findings)
```

Subagent 2 reads this file. It does not need to know what Subagent 1 did — only what it produced.

### Avoiding content embedding

A common mistake is to embed the artifact content in the passing prompt instead of the path:

```
# BAD
Input artifacts:
- (content of file): "The research found that..."

# GOOD
Input artifacts:
- /home/z/my-project/scratch/task-1-output.md
```

The bad version bloats the passing prompt and forces the parent to read the file before composing the prompt. The good version lets the subagent read the file directly, which is cheaper and keeps the prompt lean.

Exception: if the artifact is small (<1KB) and self-contained, embedding is fine. Use judgment.

## Return format discipline

The return value is what the subagent hands back to the parent. The parent must be able to act on it deterministically.

### The strict return format

From `02-prompt-architecture.md`, every subagent skill should specify its return format. The format should be:

```
STATUS: SUCCESS | FAILURE
[on success]
FILE: <absolute_path>
TL;DR:
- <bullet_1>
- <bullet_2>
- <bullet_3>
[on failure]
REASON: <diagnostic_string>
DETAIL: <one_sentence>
```

### Why this discipline matters

The parent's handling code looks like:

```
result = spawn_subagent(...)
if result.startswith("STATUS: SUCCESS"):
    file_path = parse_file_path(result)
    tldr = parse_tldr(result)
    handle_success(file_path, tldr)
elif result.startswith("STATUS: FAILURE"):
    reason = parse_reason(result)
    handle_failure(reason)
```

This is robust. Different runs may produce different TL;DRs, but the structure is constant.

Without this discipline, the parent has to parse prose:
```
result = spawn_subagent(...)
# Is this success or failure? Let me look for keywords...
# "I couldn't find..." → failure?
# "Here's the file:" → success?
# This is fragile.
```

### Rules

1. **STATUS is always the first line** — `STATUS: SUCCESS` or `STATUS: FAILURE`. No prefix, no decoration.
2. **FILE is always present on success** — the parent needs the path to act on the artifact.
3. **TL;DR is always 3 bullets on success** — 3 is a convention that makes parsing easy and forces concise summaries.
4. **REASON is always present on failure** — the parent uses this to decide whether to retry, give up, or take a different approach.
5. **No prose outside the structure** — additional prose breaks parsing.

### Variants

For subagents that return structured data instead of a file:

```
STATUS: SUCCESS
DATA:
{
  "key_finding_1": "...",
  "key_finding_2": "...",
  "confidence": 0.85
}
TL;DR:
- ...
- ...
- ...
```

For subagents that return multiple files:

```
STATUS: SUCCESS
FILES:
- /path/to/file1.md
- /path/to/file2.md
- /path/to/file3.md
TL;DR:
- ...
- ...
- ...
```

## Parent/child context boundaries

The parent's context is rich. The subagent's context is sparse. The boundary between them is the passing prompt.

### What the parent should pass

- **Task ID** — always
- **Parent context** — 2-3 sentences explaining what the parent is doing and why this subagent is being called
- **Input artifacts** — explicit paths or URLs
- **Task** — one paragraph with done-condition
- **Output spec** — where to write, what to return
- **Worklog pointer** — "read worklog, append under Task ID X"
- **Failure instruction** — "if X happens, return diagnostic Y"

### What the parent should NOT pass

- **Full conversation history** — too long, the subagent doesn't need it
- **The user's original request verbatim** — paraphrase the relevant parts in parent context
- **Internal reasoning** — the subagent needs the decision, not the deliberation
- **Other subagents' full outputs** — pass paths, not contents (unless small)
- **Speculation about what the subagent should do** — the task spec is the task spec; let the subagent do it

### What the subagent should NOT assume

- **Anything about the parent's conversation history**
- **Anything about the user's preferences or goals beyond what's in the passing prompt**
- **Anything about other subagents' work beyond what's in the worklog**
- **That it can ask the parent clarifying questions** — it can't

### The boundary test

Read the passing prompt as if you have no other context. Can you do the task? If yes, the boundary is well-drawn. If no, the parent needs to pass more.

The flip side: if the passing prompt includes context that the subagent doesn't need, the parent is over-sharing. Cut it.

## Parallel safety patterns

When multiple subagents run in parallel, several race conditions and conflicts can occur.

### Pattern 1: unique output paths

```
# BAD — all subagents write to the same file
output_path = "/home/z/my-project/scratch/output.md"

# GOOD — each subagent writes to a unique file
output_path = f"/home/z/my-project/scratch/task-{task_id}-output.md"
```

The parent's passing prompt should specify the unique output path for each subagent.

### Pattern 2: concurrency-safe worklog updates

As discussed above: fragment files merged by the parent (Option A) for real
fan-out; read-modify-write (Option C) only for small, staggered delegation.
Never Edit-append the shared worklog.

### Pattern 3: deterministic aggregation

The parent should know in advance how it will aggregate the subagents' results. Example:

```
# Parent's plan
1. Spawn subagents 3-a, 3-b, 3-c with output paths:
   - /scratch/task-3-a-output.md
   - /scratch/task-3-b-output.md
   - /scratch/task-3-c-output.md
2. Wait for all to return
3. Read all 3 files
4. Concatenate in order: 3-a, 3-b, 3-c
5. Write to /download/final-report.md
```

Don't decide on the aggregation strategy after seeing the results. Decide first, then execute.

### Pattern 4: failure tolerance

One subagent's failure should not fail the whole batch. The parent's aggregator should handle STATUS: FAILURE entries gracefully:

```
for result in results:
    if result.startswith("STATUS: SUCCESS"):
        successful.append(parse_file_path(result))
    else:
        failed.append((task_id, parse_reason(result)))

if len(successful) == 0:
    return "all subagents failed"
elif len(failed) > 0:
    final_report = aggregate(successful)
    final_report += f"\n\nNote: {len(failed)} subagents failed: {failed}"
    return final_report
else:
    return aggregate(successful)
```

## Worked example: a 5-agent fan-out

User request: "Research 5 topics in parallel and combine into a report."

### Parent's orchestration plan

```
1. Decide 5 topics: T1, T2, T3, T4, T5
2. Spawn 5 subagents in parallel:
   - Task 1-a: research T1, write to /scratch/task-1-a-output.md
   - Task 1-b: research T2, write to /scratch/task-1-b-output.md
   - Task 1-c: research T3, write to /scratch/task-1-c-output.md
   - Task 1-d: research T4, write to /scratch/task-1-d-output.md
   - Task 1-e: research T5, write to /scratch/task-1-e-output.md
3. Wait for all to return
4. Read all 5 output files
5. Aggregate: concatenate in order, add a header, write to /download/report.md
6. Return to user: "Report written to /download/report.md. TL;DR: ..."
```

### Passing prompt for Task 1-a (template)

```
Task ID: 1-a

Parent context: I'm researching 5 topics in parallel for a user report.
You are Task 1-a, responsible for topic T1. Siblings 1-b through 1-e
are researching T2 through T5 in parallel. Do not duplicate their work.

Input artifacts:
- Topic: T1 = "the specific topic to research"

Task: Research T1 from web sources. Find 3-5 authoritative sources.
Write a 1-page markdown summary to the output path. Done-condition:
3-5 sources found, markdown written, 3-bullet TL;DR returned.

Output spec:
- Write to: /home/z/my-project/scratch/task-1-a-output.md
- Return format: per the output contract in your skill

Worklog: Read /home/z/my-project/worklog.md for prior work. Append
your work record under Task ID 1-a when done.

Failure: If 0 sources found, return the diagnostic specified in your
skill's failure-mode. Do not hang or return empty.
```

### After all 5 return

The parent reads each return value, checks STATUS, reads the output files for SUCCESS entries, and aggregates:

```
final_report = "# Research Report\n\n"
for task_id in ["1-a", "1-b", "1-c", "1-d", "1-e"]:
    file_path = f"/home/z/my-project/scratch/task-{task_id}-output.md"
    if exists(file_path):
        final_report += f"\n## {topic_for(task_id)}\n\n"
        final_report += read(file_path)
        final_report += "\n"
    else:
        final_report += f"\n## {topic_for(task_id)}\n\n[Failed — see worklog]\n"

write("/home/z/my-project/download/report.md", final_report)
```

This is a clean orchestration: unique paths, deterministic aggregation, failure tolerance, worklog discipline. Every step is predictable and debuggable.
