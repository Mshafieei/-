# 03 — Orchestration Patterns

## Table of Contents
1. Pattern overview
2. Single-subagent delegation
3. Fan-out (parallel)
4. Pipeline (sequential)
5. Router (conditional dispatch)
6. Hierarchical (subagent spawns subagent)
7. Peer-to-peer (shared artifacts)
8. Human-approval gates & parent retry/escalation policies
9. Pattern selection cheat sheet

---

## Pattern overview

Once you have one subagent skill designed, the next question is how to combine multiple subagents to solve a larger task. The orchestration pattern determines:
- How many subagents run
- Whether they run in parallel or sequence
- How context flows between them
- How the parent handles the results

The six patterns below cover >95% of real-world multi-agent designs. Pick the simplest one that fits the task — complexity grows super-linearly with each pattern, and over-orchestration is a common production failure.

## Single-subagent delegation

```
Parent ──► Subagent ──► Parent
```

The parent delegates one task to one subagent, waits for the result, then continues.

### When to use

- The task is bounded and well-defined
- The task benefits from isolation (would clutter parent's context)
- No parallelism is possible (only one task to do)
- The task needs a specialized skill the parent doesn't have loaded

### When NOT to use

- The task is trivial (do it inline)
- The task needs deep conversation context (do it inline)
- The task is interactive (do it inline)

### Parent's pseudocode

```
result = spawn_subagent(skill="my-subagent-skill", prompt=compose_passing_prompt(...))
handle(result)
```

### Key design points

- The passing prompt is the entire input. Make it self-contained.
- The return value is the entire output. Pin the format.
- The parent blocks until the subagent returns. Plan for wall-clock.

## Fan-out (parallel)

```
        ┌──► Subagent 1 ──┐
Parent ──┼──► Subagent 2 ──┼──► Parent
        └──► Subagent 3 ──┘
```

The parent spawns N subagents in the same turn (parallel tool calls), waits for all to return, then aggregates.

### When to use

- The work splits into N independent subtasks with no dependencies
- The subtasks are similar enough to use the same skill (or a small set of skills)
- Wall-clock time matters (parallel is ~1/N the time of sequential)
- Each subtask is substantial enough to justify the delegation overhead

### When NOT to use

- Subtasks depend on each other (use a pipeline instead)
- The number of subtasks is unbounded (you'd spawn 100 subagents — use hierarchical instead)
- Subtasks are tiny (the delegation overhead exceeds the work)

### Parent's pseudocode

```
prompts = [compose_passing_prompt(task_id=f"3-{i}", ...) for i in range(N)]
results = parallel_spawn([
    spawn_subagent(skill="my-subagent-skill", prompt=prompts[0]),
    spawn_subagent(skill="my-subagent-skill", prompt=prompts[1]),
    spawn_subagent(skill="my-subagent-skill", prompt=prompts[2]),
])
aggregate(results)
```

### Key design points

- **Task IDs must be unique** — use a prefix-per-batch scheme like `3-a`, `3-b`, `3-c`. The worklog will be unreadable if all subagents share an ID.
- **Output paths must be unique** — each subagent writes to a different file. Collision = data loss.
- **Specify an aggregation strategy up front** — "merge by topic", "concatenate in ID order", "vote on conflicts". Don't decide this after seeing the results.
- **Failure handling per-subagent** — one subagent's failure should not fail the batch. The aggregator should handle STATUS: FAILURE entries gracefully.
- **Worklog race** — subagents may write to the worklog concurrently. Use the read-modify-write pattern (see `04-handoff-and-context.md`).

### Variants

**Fan-out with different skills per branch:**
```
        ┌──► Research subagent ──┐
Parent ──┼──► Coding subagent   ──┼──► Parent
        └──► Document subagent ──┘
```
Used when the parallel subtasks need different specialized skills. Each branch uses a different skill, but the orchestration is the same.

**Fan-out with shared scratchpad:**
```
        ┌──► Subagent 1 (writes to scratch) ──┐
Parent ──┼──► Subagent 2 (writes to scratch) ──┼──► Parent (reads scratch)
        └──► Subagent 3 (writes to scratch) ──┘
```
Used when the subagents produce intermediate artifacts the parent needs to merge. The "scratch" is a directory with one file per subagent.

## Pipeline (sequential)

```
Parent ──► Subagent 1 ──► Subagent 2 ──► Subagent 3 ──► Parent
```

The parent spawns Subagent 1, gets its result, passes it to Subagent 2, gets its result, passes it to Subagent 3, etc. Each stage transforms the previous stage's output.

### When to use

- The task decomposes into a fixed sequence of stages
- Each stage's output is the next stage's input
- Stages have different skills (otherwise do it in one subagent)
- The stages are not parallelizable (each needs the previous's output)

### When NOT to use

- Stages are parallelizable (use fan-out)
- Stages are not fixed (use hierarchical with dynamic planning)
- There are <2 stages (just do it in one subagent)

### Parent's pseudocode

```
result_1 = spawn_subagent(skill="research", prompt=compose_research_prompt(...))
result_2 = spawn_subagent(skill="outline", prompt=compose_outline_prompt(result_1))
result_3 = spawn_subagent(skill="draft", prompt=compose_draft_prompt(result_2))
result_4 = spawn_subagent(skill="review", prompt=compose_review_prompt(result_3))
```

### Key design points

- **Stage boundaries must be crisp** — Subagent 2 must not need to know about Subagent 1's process, only its output.
- **Output of stage N is input to stage N+1** — the format must be compatible. Pin both.
- **Each stage's failure-mode must propagate** — if stage 2 fails, stage 3 should not be called. The parent checks STATUS before proceeding.
- **Worklog discipline is critical** — each stage's Task ID should reflect its position (e.g., `1-research`, `2-outline`, `3-draft`, `4-review`).

### Variants

**Pipeline with branches:**
```
                 ┌──► Subagent 2a ──┐
Parent ──► Subagent 1 ──┤                ├──► Subagent 3 ──► Parent
                 └──► Subagent 2b ──┘
```
Stage 2 is a fan-out, stage 3 is the aggregator. Used when stage 2's work is parallelizable but stage 3 needs all the results.

## Router (conditional dispatch)

```
                 ┌──► Research subagent ──┐
Parent ──► Router ──┼──► Coding subagent   ──┼──► Parent
                 └──► Document subagent ──┘
```

The parent (or a router subagent) examines the input and dispatches to one of several specialized subagents based on the input type.

### When to use

- The input could be one of several types
- Each type needs a different specialized skill
- Only one subagent needs to run per input (not all of them)

### When NOT to use

- All subagents should run regardless (use fan-out)
- The routing decision is complex enough to need its own subagent (use hierarchical)
- There's only one type of input (just call the subagent directly)

### Parent's pseudocode

```
input_type = classify_input(...)
if input_type == "research":
    result = spawn_subagent(skill="research", prompt=...)
elif input_type == "coding":
    result = spawn_subagent(skill="coding", prompt=...)
elif input_type == "document":
    result = spawn_subagent(skill="document", prompt=...)
```

### Key design points

- **The router is a prompt, not a subagent** — the parent classifies the input inline. A subagent for routing adds a delegation hop without benefit.
- **Routing rules must be explicit** — "if input contains 'code' or 'function', route to coding subagent". Don't leave routing to vibes.
- **Fallback route** — always have a default route for inputs that don't match any rule.
- **Each subagent must work standalone** — the router is just a dispatcher; the subagents don't know they were routed to.

### Variants

**Multi-label router:**
```
                 ┌──► Research subagent ──┐
Parent ──► Router ──┼──► Coding subagent   ──┼──► Parent (aggregates)
                 └──► Document subagent ──┘
```
Used when an input might need multiple subagents (e.g., a request that has both a research and a coding component). The router decides which subset of subagents to invoke. This is essentially fan-out with conditional inclusion.

## Hierarchical (subagent spawns subagent)

```
Parent ──► Subagent A ──┬──► Sub-subagent A1 ──┐
                       ├──► Sub-subagent A2 ──┼──► Subagent A ──► Parent
                       └──► Sub-subagent A3 ──┘
```

A subagent itself spawns sub-subagents to parallelize part of its work.

### When to use

- A subagent's task is itself decomposable into parallel subtasks
- The number of sub-subtasks is dynamic (decided by the subagent based on what it finds)
- The parent shouldn't have to manage the sub-subagent fan-out (it's an implementation detail of Subagent A)

### When NOT to use

- The decomposition is fixed and known to the parent (use fan-out from the parent instead)
- The hierarchy goes more than 2 levels deep (the coordination overhead exceeds the benefit)
- The sub-subagents need to share state with each other (use peer-to-peer instead)

### Subagent A's pseudocode (inside its execution)

```
# Subagent A receives: "research these 5 topics in parallel"
sub_prompts = [compose_sub_prompt(topic=t, ...) for t in topics]
sub_results = parallel_spawn([
    spawn_subagent(skill="my-research-sub-skill", prompt=sub_prompts[0]),
    ...
])
aggregate(sub_results)
```

### Key design points

- **The parent doesn't know about sub-subagents** — from the parent's perspective, Subagent A is a single call. The hierarchy is an implementation detail.
- **Task ID nesting** — Subagent A is Task 3. Its sub-subagents are 3-a, 3-b, 3-c. The worklog reflects this hierarchy.
- **Sub-subagent skills must be self-contained** — they need to work even without their parent's full context. The same context-contract discipline applies.
- **Wall-clock depth** — each level of hierarchy adds a serialization point. Don't go more than 2 levels deep without good reason.

### Variants

**Hierarchical with sub-router:**
```
Parent ──► Subagent A (router) ──┬──► Sub-subagent A1 ──┐
                                ├──► Sub-subagent A2 ──┼──► Subagent A ──► Parent
                                └──► Sub-subagent A3 ──┘
```
Subagent A is itself a router that decides which sub-subagents to spawn. Used when the decomposition requires inspection of intermediate state.

## Peer-to-peer (shared artifacts)

```
        ┌──► Subagent 1 (writes draft)   ──┐
Parent ──┤                                  ├──► Subagent 1 revises ──► Parent
        └──► Subagent 2 (reads, critiques) ──┘
```

Two or more subagents exchange artifacts during execution. Subagent 1 produces a draft, Subagent 2 critiques it, Subagent 1 revises, etc.

### When to use

- The task benefits from a writer/critic dynamic
- Multiple revisions are expected
- The artifacts are large enough that passing them through the parent would be wasteful

### When NOT to use

- Single-pass is sufficient (use single-subagent)
- The subagents don't actually need to see each other's work (use fan-out)
- The revision count is unbounded (use a hierarchical loop with a termination condition)

### Parent's pseudocode

```
# Spawn writer and critic in parallel
writer_result = spawn_subagent(skill="writer", prompt=compose_writer_prompt(scratch_dir="/home/z/my-project/scratch/"))
critic_result = spawn_subagent(skill="critic", prompt=compose_critic_prompt(scratch_dir="/home/z/my-project/scratch/"))

# Writer reads critic's feedback and revises
revision_result = spawn_subagent(skill="writer", prompt=compose_revision_prompt(scratch_dir="/home/z/my-project/scratch/", prior=critic_result))
```

### Key design points

- **Shared scratch directory** — both subagents read and write to a known directory. The passing prompt tells each subagent where to find the other's artifacts.
- **File naming convention** — `draft-v1.md`, `critique-v1.md`, `draft-v2.md`, etc. The convention must be specified in both skills.
- **Termination condition** — the parent decides when to stop the loop. Don't let subagents decide on their own.
- **Worklog is the coordination channel** — subagents signal completion via worklog entries. The parent reads the worklog to decide if another iteration is needed.

### Variants

**Multi-critic ensemble:**
```
                 ┌──► Critic 1 ──┐
Writer ──► Draft ──┼──► Critic 2 ──┼──► Writer (revises) ──► Parent
                 └──► Critic 3 ──┘
```
Multiple critics with different perspectives (security, style, correctness) review the same draft. The writer aggregates their feedback.

## Human-approval gates & parent retry/escalation policies

Subagents run autonomously and cannot ask questions mid-execution — but the
*parent* controls when delegation happens, so the parent is the natural place
to install checkpoints. Two policies turn a fragile autonomous run into a
supervised one: approval gates (before risky stages) and retry/escalation
(after failures).

### Approval gates — where to place them

A gate is a stage boundary where the parent stops and asks the user (or a
human reviewer) before continuing. Place gates by *irreversibility*, not by
schedule:

1. **Pre-execution gate** — before any stage with real-world side effects:
   sending email, deploying, writing to production systems, spending money,
   calling external APIs that mutate state. The plan itself is cheap; the
   side effect is not.
2. **Pre-synthesis gate** — before a long pipeline's final stage consumes the
   outputs of N upstream subagents. If any upstream artifact is wrong, this is
   the last cheap moment to catch it.
3. **Pre-commit gate** — before overwriting a file the user owns (as opposed
   to scratch/). Overwriting prior work without asking is the classic
   irreversible mistake.

Gate placement template (for the parent's orchestration plan):

```
1. Spawn research subagents (fan-out)          — autonomous, scratch-only
2. [GATE: show user the outline + source list] — ask before drafting
3. Spawn drafting subagent (pipeline)           — scratch only
4. [GATE: show user the draft summary]          — ask before final render
5. Spawn document subagent → download/          — writes user-visible file
```

Rule of thumb: if a stage's failure would require an apology rather than a
re-run, put a gate in front of it. If a stage only touches scratch/, let it
run ungated — gates cost wall-clock and user patience.

### What to show at a gate

A gate is only as good as the evidence it presents. Show: (a) what the
upcoming stage will do, (b) the key inputs it will consume (outline, plan,
first artifact), (c) what is irreversible about it. Do not dump full
subagent outputs — link the artifact paths and summarize in 3 bullets.

### Retry policy — how the parent handles FAILURE returns

When a subagent returns `STATUS: FAILURE`, the parent has four moves. Choose
by failure *reason*, and encode the policy in the orchestration plan so it is
applied consistently:

| Failure reason looks like… | Parent move |
|---|---|
| Transient (network error, tool timeout, rate limit) | **Retry once** with the same passing prompt; a second identical failure is signal, not noise |
| Missing context (diagnostic names a missing input) | **Repair and re-invoke**: fix the passing prompt, add the missing artifact, delegate again |
| Ambiguity (diagnostic says requirements unclear) | **Escalate to user**: ask the clarifying question the subagent could not |
| Deterministic failure (syntax error, invalid input format, policy refusal) | **Stop or reroute**: fix the input at the source, or take that sub-task inline |

Anti-patterns: retrying a deterministic failure (it will fail identically
forever); re-invoking with the *same* prompt after a missing-context diagnostic
(the prompt was the problem); silently swallowing failures and shipping a
report with holes. Every FAILURE return must produce one of the four moves —
"ignore" is not a policy.

### Escalation policy — when delegation itself is wrong

Escalate (do the work inline, or ask the user) when: the same sub-task fails
twice after one repair; the fan-out failure rate exceeds ~30% (the skill or
the decomposition is wrong, not the inputs); or the failure reason is outside
the subagent's declared responsibility. Log every escalation in the worklog —
a pattern of escalations is the strongest signal that the skill, not the task,
needs rework (see `06-evaluation.md`).

## Pattern selection cheat sheet

| If the task… | Use |
|---|---|
| Is one bounded thing | Single-subagent |
| Splits into N independent things | Fan-out |
| Is a fixed sequence of stages | Pipeline |
| Needs different subagents per input type | Router |
| Has a sub-task that itself decomposes | Hierarchical |
| Needs writer/critic iteration | Peer-to-peer |
| Is a fixed sequence with parallel stages | Pipeline + Fan-out (mixed) |
| Has dynamic sub-tasks per branch | Hierarchical + Fan-out (mixed) |

## Anti-pattern: over-orchestration

The most common orchestration mistake is using a more complex pattern than the task requires. Symptoms:
- A 3-subagent pipeline for a task that one subagent could do
- A hierarchical pattern when a flat fan-out would work
- A peer-to-peer loop when a single-pass subagent would suffice

Each level of orchestration adds:
- Coordination overhead (composing passing prompts, aggregating results)
- Failure surface area (each subagent is a failure point)
- Token cost (each delegation re-establishes context)

If you're considering an orchestration pattern, ask: "Can one subagent do this with a slightly larger passing prompt?" If yes, do that. The simpler design is almost always better.

## Anti-pattern: under-orchestration

The opposite mistake: using a single subagent for a task that genuinely needs parallelism or specialization. Symptoms:
- A subagent that takes 5+ minutes because it's doing 5 sequential things
- A subagent that produces low-quality output because it's trying to do something outside its specialty
- A subagent whose passing prompt is huge because it includes context for 5 different subtasks

If you see these symptoms, decompose. The right boundary is usually: one subagent per specialty, one subagent per parallelizable unit of work.
