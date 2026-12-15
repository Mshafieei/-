# 05 — Anti-Patterns

## Table of Contents
1. How to use this file
2. The 8 anti-patterns
3. Diagnostic flowchart for a failing subagent

---

## How to use this file

When designing a new subagent skill, scan this file before finalizing the design. When debugging a failing subagent, use the diagnostic flowchart at the end.

Each anti-pattern has:
- **Symptom** — what you observe when the anti-pattern is present
- **Root cause** — why it happens
- **Fix** — the design change that resolves it
- **Example** — a before/after showing the fix

## The 8 anti-patterns

### 1. Implicit context

**Symptom:** The subagent produces output that ignores key context the parent has, or asks (in its return value) for clarification about something the parent thought was obvious.

**Root cause:** The passing prompt references context the subagent doesn't have. Phrases like "as we discussed", "the file from earlier", "the user's request", "based on our conversation" all assume shared memory that doesn't exist.

**Fix:** Every piece of context the subagent needs must be explicit in the passing prompt. Replace "as we discussed" with the actual content. Replace "the file from earlier" with the absolute file path.

**Example:**

Bad:
```
Task: Summarize the file we discussed. Focus on the part about X.
```

Good:
```
Task: Summarize the file at /home/z/my-project/upload/meeting-notes.md.
Focus on the section titled "Q4 Planning". Return a 3-bullet summary.
```

### 2. Missing done-condition

**Symptom:** The subagent over-researches (returns after 30 sources when 3 was enough), under-researches (returns after 1 source), or hangs (never decides it's done).

**Root cause:** The task description doesn't specify when the task is complete. The subagent has to decide for itself, and different model versions and temperatures will decide differently.

**Fix:** Specify a concrete done-condition. Use counts ("3 sources"), quality bars ("at least 2 peer-reviewed sources"), time bounds ("30 minutes of search"), or structural targets ("1-page markdown with sections X, Y, Z").

**Example:**

Bad:
```
Task: Research the topic and report back.
```

Good:
```
Task: Research the topic. Find 3-5 authoritative web sources. Write a
1-page markdown summary.

Done-condition: 3-5 sources found, markdown written, 3-bullet TL;DR
returned. Stop after 5 sources even if more are available.
```

### 3. No output contract

**Symptom:** The parent can't act on the subagent's return value. The parent has to re-read the artifact, parse prose, or ask the user to interpret the result.

**Root cause:** The skill doesn't specify the return format. The subagent produces a free-form response that varies run to run.

**Fix:** Specify the exact return format in the skill's Output Contract section. Use a structured format like:
```
STATUS: SUCCESS
FILE: <path>
TL;DR:
- <bullet_1>
- <bullet_2>
- <bullet_3>
```

**Example:**

Bad:
```
Output: Return your findings.
```

Good:
```
Output Contract:
- First line: "STATUS: SUCCESS" or "STATUS: FAILURE"
- On success: "FILE: <path>" then 3-bullet TL;DR
- On failure: "REASON: <diagnostic>" then one-sentence detail
```

### 4. Over-prompting

**Symptom:** The passing prompt is 2000+ tokens for a task that needs 200. The subagent latches onto the wrong cue and produces off-target output.

**Root cause:** The parent tries to specify every possible edge case, every constraint, every preference in the passing prompt. The prompt becomes a swamp.

**Fix:** Cut ruthlessly. Move stable constraints into the subagent's SKILL.md (they don't need to be re-sent every invocation). Keep only the per-invocation specifics in the passing prompt: task ID, input artifacts, output path, task-specific instructions.

**Example:**

Bad (passing prompt):
```
You are a research subagent. Your job is to research topics from web
sources. Always use 3-5 sources. Always write markdown. Always
include a TL;DR. Always check the worklog first. Always append to
the worklog when done. Always use the web-search skill. Always use
the web-reader skill. Never use Bash. Never write to files outside
the scratch directory. The output should be... [1000 more tokens]

Task: Research topic X.
```

Good (passing prompt):
```
Task ID: 1-a

Parent context: Researching topic X for a user report.

Input: Topic = "X"

Task: Research topic X per your skill.

Output: /home/z/my-project/scratch/task-1-a-output.md

Worklog: Read then append under Task ID 1-a.
```

The 1000 tokens of constraints are in the SKILL.md, where they belong. The passing prompt is just the per-invocation specifics.

### 5. Role bleeding

**Symptom:** The subagent tries to do the parent's job. A research subagent also writes a report. A code-review subagent also fixes the code. A draft subagent also decides on the next steps.

**Root cause:** The skill's role section is vague or missing. The subagent infers the larger workflow and tries to be helpful by expanding its scope.

**Fix:** Write a clear role section that includes "NOT responsible for" list. If the task seems to require work outside the role, the subagent should return a diagnostic instead of expanding scope.

**Example:**

Bad:
```
Role: You are a research subagent.
```

Good:
```
Role: You are a research subagent. Your responsibility is to find
sources and extract facts.

You are NOT responsible for:
- Writing the final report (that's the parent's job)
- Deciding what to do with your findings
- Suggesting follow-up research

If the task seems to require these, return a diagnostic.
```

### 6. Missing tool list

**Symptom:** The subagent uses tools you didn't expect it to. A research subagent executes Bash commands. A coding subagent searches the web. A document subagent tries to install packages.

**Root cause:** The skill doesn't specify which tools are allowed and which are forbidden. The subagent uses whatever tools it has access to.

**Fix:** Explicitly list allowed tools and forbidden tools in the skill.

**Example:**

Bad:
```
Tools: Use whatever you need.
```

Good:
```
Tools & Skills:

Allowed:
- Read — for input files and worklog
- Write — for output file and worklog
- WebSearch — to find sources (max 5 searches)
- web-search skill
- web-reader skill

Forbidden:
- Bash — do not execute shell commands
- Edit — do not modify existing files
- Skill — do not load other skills
```

### 7. No failure mode

**Symptom:** The subagent hangs on bad input (returns nothing, consumes wall-clock and tokens). Or it returns an empty result that the parent can't distinguish from a successful empty result.

**Root cause:** The skill doesn't specify what to do when the task can't be completed. The subagent has no instruction, so it either retries forever or gives up silently.

**Fix:** Specify the failure-mode explicitly. List the failure conditions and the diagnostic string to return for each.

**Example:**

Bad:
```
Task: Read the file and summarize it.
```

Good:
```
Task: Read the file and summarize it.

Failure-mode:
- File doesn't exist → return: "STATUS: FAILURE\nREASON: File not found\nDETAIL: <path>"
- File is empty → return: "STATUS: FAILURE\nREASON: Empty file\nDETAIL: <path>"
- File is binary → return: "STATUS: FAILURE\nREASON: Not text\nDETAIL: <path>"

Never hang, never return empty.
```

### 8. Worklog neglect

**Symptom:** Parallel subagents duplicate each other's work. The parent can't tell what's been done. Sibling subagents don't see each other's artifacts.

**Root cause:** The skill doesn't include a worklog protocol. Subagents work in isolation and don't log their progress.

**Fix:** Add a Worklog Protocol section to the skill. Specify:
- Read the worklog before starting
- Append to the worklog when done
- Use the read-modify-write pattern for parallel safety

**Example:**

Bad:
```
(Skill has no worklog section)
```

Good:
```
Worklog Protocol:

1. Before starting, read /home/z/my-project/worklog.md to see what
   prior agents have done.

2. After completing your work, append a section to the worklog:
   ---
   Task ID: {{task_id}}
   Agent: <role>
   Task: <one-line summary>
   Work Log:
   - <step>
   Stage Summary:
   - <result>
   - <artifact_path>

3. Use Read-then-Write (not Edit-append) for parallel safety.
```

## Diagnostic flowchart for a failing subagent

When a subagent isn't behaving as expected, run through this flowchart in order. Most failures map to one of the 8 anti-patterns.

```
1. Does the subagent return empty or hang?
   YES → Likely #7 (no failure mode) or #2 (missing done-condition).
         Check the skill for failure-mode and done-condition sections.
   NO  → continue

2. Does the subagent produce output that ignores key context?
   YES → Likely #1 (implicit context). Audit the passing prompt for
         "as we discussed", "the file from earlier", "based on our
         conversation", etc. Replace with explicit content.
   NO  → continue

3. Can the parent act on the return value without parsing prose?
   NO  → Likely #3 (no output contract). Add an explicit return format
         to the skill.
   YES → continue

4. Is the passing prompt >1500 tokens for a simple task?
   YES → Likely #4 (over-prompting). Move stable constraints to the
         skill, keep only per-invocation specifics in the passing prompt.
   NO  → continue

5. Does the subagent do work outside its intended scope?
   YES → Likely #5 (role bleeding). Add a "NOT responsible for" list
         to the role section.
   NO  → continue

6. Does the subagent use tools it shouldn't?
   YES → Likely #6 (missing tool list). Add explicit allowed/forbidden
         tool lists.
   NO  → continue

7. Do parallel subagents duplicate work or clobber each other's artifacts?
   YES → Likely #8 (worklog neglect) or path collision. Add worklog
         protocol, ensure unique output paths per Task ID.
   NO  → continue

8. Does the subagent produce inconsistent done-points across runs?
   YES → Likely #2 (missing done-condition). Add a concrete
         done-condition to the task spec.
   NO  → The design is probably OK; the issue may be model behavior,
         temperature, or a tool integration problem.
```

This flowchart resolves ~90% of subagent failures. The remaining 10% are usually domain-specific (a particular tool's quirks, a model's specific behaviors) and require targeted debugging.
