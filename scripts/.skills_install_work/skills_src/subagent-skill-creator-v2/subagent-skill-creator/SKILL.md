---
name: subagent-skill-creator
description: >-
  System for designing, building, testing, and shipping skills consumed by subagents (delegated agents via the Task tool) and orchestrating multi-agent workflows. Use this skill whenever the user asks to create, write, draft, improve, debug, refactor, or evaluate a skill for a subagent; mentions subagent skills, sub-agent prompts, delegated tasks, agent skill design, multi-agent orchestration, agent handoffs, fan-out patterns, hierarchical agent systems, router agents, pipeline agents, parallel subagents, worklog discipline, task IDs, context isolation, self-contained prompts, subagent return formats, or any "subagent" / "multi-agent" / "delegation" task — even if they only say "I need an agent that does X" or "help me design a sub-agent" or "split this into parallel agents". Also use it when building research pipelines, code-review bots, document-generation backends, or any system where one LLM call delegates work to another isolated LLM call.
---

# Subagent Skill Creator — The Complete Practitioner's System

This skill turns ad-hoc subagent prompt writing into a repeatable engineering discipline. It covers the full lifecycle: **classify → architect → draft → orchestrate → test → ship**, with reference playbooks for every major subagent pattern and domain.

Use this skill when the user needs to:
- Build a skill that will be loaded and consumed by a subagent (an isolated agent spawned via the Task tool with a self-contained prompt)
- Design a multi-agent system: router, fan-out, hierarchical, pipeline, peer-to-peer
- Write the *passing prompt* — the prompt a parent agent sends to a subagent at delegation time
- Define handoff protocols: worklog discipline, task IDs, artifact sharing, return formats
- Debug a subagent that returns empty output, wrong format, or hangs
- Evaluate subagent skills in isolation with mocked parent context
- Architect domain-specific subagent skills: research, coding, document generation

## Why this skill exists

Most "agent design" advice stops at "give the agent a clear role and let it work." Real production subagents fail for subtler reasons: the parent passes a prompt that assumes shared conversation context the subagent doesn't have; the success condition is vague ("when you're done"); the return format is unspecified so the parent can't act on the result; the worklog protocol is missing so two parallel subagents clobber each other's artifacts; the orchestration pattern is wrong (fan-out when a pipeline was needed, or a router when fan-out would have been faster).

This skill teaches the diagnostic vocabulary to *name* what's going wrong and the templates to *fix* it. The core insight: **a subagent is not a smaller version of the main agent — it is a function with a single input (the passing prompt) and a single output (the return value), running in its own context. Design it like an API, not like a chatbot.**

## The 5-Minute Workflow

Run this for every subagent-skill request. Don't skip steps even if the user says "just give me a subagent prompt" — a 60-second clarification prevents 60 minutes of debugging delegation loops.

1. **Classify the delegation** — Is this a one-shot delegation (research → return findings), a pipeline step (receive artifact → transform → pass on), a parallel fan-out (split work across N agents), or a long-running autonomous loop? See the decision tree below.
2. **Pin the contract** — What is the exact *input shape* the subagent receives (the passing prompt: task ID, parent summary, required context, prior work pointers)? What is the exact *output shape* (file path? JSON schema? prose summary? artifact + report)? What are the done-conditions and failure-modes?
3. **Pick the orchestration pattern** — Single subagent, fan-out, hierarchical, router, pipeline, peer-to-peer. Default to the *simplest* pattern that can plausibly work; escalate only when coordination demands it. See `references/03-orchestration-patterns.md`.
4. **Draft from a template** — Pull the matching template from `references/08-templates.md`. Replace placeholders. Never start from a blank page.
5. **Stress-test before shipping** — Mentally run the subagent with 3 diverse inputs: a normal case, an edge case, and an explicit failure case (missing file, no results, ambiguous task). Look for: context bleed, missing done-condition, format drift, hang conditions. See `references/06-evaluation.md`.

## Decision Tree: Which Orchestration Pattern to Use

Start at the top. Take the first match. Do not escalate to a more complex pattern unless you have evidence the simpler one is failing.

```
Is this a single, bounded task that one subagent can complete
end-to-end and return a result?
  → YES → Single-subagent delegation. (references/03-orchestration-patterns.md)
  → NO  → continue

Can the work be split into N independent subtasks with no
dependencies between them (search 5 sources in parallel,
review 3 files independently)?
  → YES → Fan-out / parallel subagents. (references/03-orchestration-patterns.md)
  → NO  → continue

Does the task decompose into a fixed sequence of stages,
where each stage's output is the next stage's input
(research → outline → draft → review)?
  → YES → Pipeline. (references/03-orchestration-patterns.md)
  → NO  → continue

Does the parent need to dynamically choose one of several
specialized subagents based on the input
(route to research / coding / doc subagent)?
  → YES → Router pattern. (references/03-orchestration-patterns.md)
  → NO  → continue

Does a subagent itself need to delegate to sub-subagents
(research agent spawns parallel search agents)?
  → YES → Hierarchical. (references/03-orchestration-patterns.md and references/04-handoff-and-context.md)
  → NO  → continue

Do multiple subagents need to exchange artifacts during
execution (writer agent + critic agent iterating)?
  → YES → Peer-to-peer via shared artifacts + worklog. (references/04-handoff-and-context.md)
  → NO  → Re-evaluate: probably single-subagent or fan-out.
```

## Reference Routing Table

The SKILL.md you are reading is the navigator. The depth lives in reference files. Read the file that matches the task before drafting.

| When the user wants… | Read this |
|---|---|
| Basics: what a subagent is, how it differs from the main agent, hard constraints, when to delegate at all, security for untrusted inputs | `references/01-subagent-fundamentals.md` |
| The 6-layer prompt anatomy adapted for subagents, placeholder conventions, how to write the passing prompt | `references/02-prompt-architecture.md` |
| Orchestration: single, fan-out, pipeline, router, hierarchical, peer-to-peer — when each wins, when each fails, human-approval gates, retry/escalation policies | `references/03-orchestration-patterns.md` |
| Handoff protocols: worklog discipline (incl. concurrency-safe options), task IDs, artifact sharing, return formats, parent/child context boundaries | `references/04-handoff-and-context.md` |
| Common failure modes (context bleed, missing done-condition, over-prompting, missing failure modes) and their fixes | `references/05-anti-patterns.md` |
| How to test a subagent skill in isolation, mock the parent's passing prompt, build golden sets, auto-grade assertions, aggregate benchmarks, use the eval viewer | `references/06-evaluation.md` |
| Domain playbooks: research subagents, coding subagents, document-generation subagents — anatomy, templates, anti-patterns | `references/07-domain-playbooks.md` |
| Ready-to-use templates with placeholders for every common subagent pattern | `references/08-templates.md` |

**Reading rule:** if a request touches two domains (e.g., "research subagent that also writes its findings to a docx"), read *both* `07-domain-playbooks.md` (research section) AND `07-domain-playbooks.md` (document section) AND `04-handoff-and-context.md` (for the artifact sharing protocol). Cross-pollination is where most production bugs live.

**Sibling skill:** this skill owns the *architecture* of delegation (contracts, orchestration, worklogs). The prompt *inside* the subagent — role framing, few-shot examples, chain-of-thought, output-format control, GLM-specific behaviors — is the domain of the **prompt-engineering** skill. If a subagent's problem is wording rather than structure, load that skill; if the question is how to *delegate*, you are already in the right place. Security for untrusted inputs is covered in `references/01-subagent-fundamentals.md` §6, with the full defense catalog in prompt-engineering's `references/05-security-safety.md`.

## Universal Subagent Skill Anatomy

Every subagent skill — no matter how simple — should have these six layers. You can collapse layers for trivial delegations, but never skip them silently.

```
┌─────────────────────────────────────────────────────────┐
│ 1. ROLE & IDENTITY    — who the subagent is, what it is │
│                         responsible for, what it must   │
│                         NOT do                          │
├─────────────────────────────────────────────────────────┤
│ 2. CONTEXT CONTRACT   — what the passing prompt will    │
│                         contain (task ID, parent        │
│                         summary, input artifacts,       │
│                         prior work pointers)            │
├─────────────────────────────────────────────────────────┤
│ 3. TASK SPECIFICATION — the bounded task, with explicit │
│                         done-condition and failure-mode │
├─────────────────────────────────────────────────────────┤
│ 4. OUTPUT CONTRACT    — exact return shape: file path,  │
│                         JSON schema, prose summary, or  │
│                         artifact + report               │
├─────────────────────────────────────────────────────────┤
│ 5. TOOL & SKILL LIST  — which tools and skills the      │
│                         subagent may use (and which     │
│                         are forbidden)                  │
├─────────────────────────────────────────────────────────┤
│ 6. WORKLOG PROTOCOL   — how the subagent logs its work  │
│                         for the parent and for sibling  │
│                         subagents to discover           │
└─────────────────────────────────────────────────────────┘
```

Layer 2 (context contract) is the most underused and the #1 cause of subagent failures. A subagent cannot read the parent's conversation history. Every piece of context it needs must be explicitly handed to it in the passing prompt. Draft the context contract *before* the task specification — it forces you to enumerate what the subagent actually has to work with.

Layer 4 (output contract) is the second most underused. "Return your findings" is not an output contract. "Write findings to `/home/z/my-project/download/research-report.md` and return a 3-bullet summary plus the file path" is an output contract. The parent agent must be able to deterministically act on the return value.

## Templates as the Primary Output Format

Every reference file ships templates in this canonical shape:

```
# Template: <Name>

## When to use
<one paragraph — when this is the right tool>

## Passing prompt (what the parent sends)
<the actual prompt the parent agent composes at delegation time,
with {{placeholders}} in double curly braces>

## Subagent skill body (what the subagent loads as its SKILL.md)
<the SKILL.md content the subagent will read, with placeholders
for the parts the parent fills in>

## Return format
<exact shape of what the subagent returns to the parent>

## Example filled
<a concrete worked example with real values substituted in,
showing the passing prompt, the resulting subagent behavior,
and the return value>

## Common mistakes
<3 bullet points of what kills this template in production>
```

When the user asks for a subagent skill, do not just describe the pattern — produce the *filled template*, ready to paste. If the user gave partial info, fill what you can and explicitly flag the placeholders they need to complete (e.g., `{{input_artifact_path}} — replace with the path to the file the subagent should read`).

## The Passing Prompt — A Mini-Anatomy

The passing prompt is the message the parent agent composes when it delegates to the subagent via the Task tool. It is *not* the same as the subagent's SKILL.md — the SKILL.md is the subagent's standing instructions, while the passing prompt is the per-invocation input. A well-formed passing prompt contains:

```
1. Task ID              — e.g., "Task ID: 3-a" (for worklog correlation)
2. Parent context       — 2-3 sentence summary of what the parent is doing
                          and why this subagent is being called
3. Input artifacts      — explicit file paths, URLs, or inline content the
                          subagent needs (NEVER "as we discussed")
4. The task             — one paragraph, bounded, with done-condition
5. Output spec          — exact return shape (file path + summary, JSON, etc.)
6. Worklog pointer      — "Read /home/z/my-project/worklog.md for prior
                          work. Append your work record under Task ID 3-a."
7. Failure instruction  — what to return if the task cannot be completed
                          (don't hang, don't return empty, return a
                          diagnostic)
```

This 7-part structure is what makes the difference between a subagent that completes its task reliably and one that wanders. See `references/02-prompt-architecture.md` for the full anatomy with examples.

## Anti-Patterns to Refuse on Sight

If you see the user (or a draft subagent skill) doing any of these, push back and explain why. Full detail in `references/05-anti-patterns.md`.

1. **Implicit context** — `"As we discussed earlier, summarize the file."` The subagent has no memory of "earlier." Every piece of context must be re-supplied in the passing prompt: the file path, what to summarize, the output format.
2. **Missing done-condition** — `"Research the topic and report back."` When is "back"? After 3 sources? After 10? After a confidence threshold? Specify the stopping rule or the subagent will either over-research or under-research.
3. **No output contract** — `"Return your findings."` Findings in what shape? Markdown file? Bullet list? JSON? The parent cannot act on undefined outputs. Always pin the return format.
4. **Over-prompting** — A 3000-token passing prompt for a 50-token task. Every extra token is a chance for the subagent to latch onto the wrong cue. Cut ruthlessly.
5. **Role bleeding** — Asking a research subagent to "also decide what to do next." Each subagent has one job. If the parent needs to decide, the subagent should return findings and let the parent decide.
6. **Missing tool list** — A subagent that "shouldn't write files" but isn't told so will happily write files. Explicitly list allowed and forbidden tools/skills.
7. **No failure mode** — A subagent that can't find any sources has no instruction for what to return. It either hangs, returns empty, or hallucinates. Always specify the failure-return format.
8. **Worklog neglect** — Parallel subagents that don't log their work will produce duplicate or conflicting artifacts. The worklog is the single source of truth across the agent tree.

## Workflow Example (end-to-end)

User says: *"I need a subagent that researches a topic from 3 web sources and writes a 1-page brief."*

What you do:

1. **Classify** — Single-subagent delegation with a fixed-output contract. (No need for fan-out — 3 sources is small enough for one agent.)
2. **Read** `references/01-subagent-fundamentals.md` (constraints), `references/02-prompt-architecture.md` (passing prompt anatomy), `references/07-domain-playbooks.md` (research subagent section), and `references/08-templates.md` (research template).
3. **Pin the contract** — confirm with the user: what's the input (a topic string? a file with seed questions?)? What's the output (markdown file path + 3-bullet summary)? What's the done-condition (3 sources found OR 30 minutes elapsed OR no more relevant sources)? What's the failure mode (return a diagnostic with what was tried)?
4. **Draft from template** — pull the research-subagent template, fill the placeholders, produce: (a) the subagent's SKILL.md body, (b) the passing-prompt template the parent will use, (c) the expected return format.
5. **Stress-test** — show the user 3 mental test cases: easy topic (well-documented, 3 sources in 1 minute), edge topic (obscure, only 1 source exists — does the subagent return the diagnostic correctly?), and failure case (topic returns no results — does the subagent fail gracefully?).
6. **Ship with an eval** — recommend the user set up a 5-prompt golden set (see `references/06-evaluation.md`) before relying on the subagent in production.

## When the user brings an existing subagent skill

If the user pastes a subagent skill (or a passing prompt) and says "fix this" or "why does this hang / return empty / produce wrong output," run this diagnostic:

1. **Reproduce** — ask what specific passing prompt is producing the bad behavior. You cannot debug a subagent skill in the abstract.
2. **Map to anatomy** — which of the 6 layers (role / context contract / task spec / output contract / tool list / worklog protocol) is weak or missing?
3. **Check anti-patterns** — run through the 8 anti-patterns above.
4. **Check pattern fit** — is the orchestration pattern right for the task per the decision tree? Often the fix is switching patterns (single → fan-out, or pipeline → hierarchical), not tweaking words.
5. **Propose a replacement** — don't patch in place; rewrite from the matching template. Patching produces scar tissue.

## Bundled Scripts

This skill ships six Python scripts in `scripts/`. Use them to accelerate subagent skill creation and evaluation:

| Script | What it does |
|---|---|
| `scripts/generate_skeleton.py` | Scaffolds a new subagent skill directory with SKILL.md, references/, and the right frontmatter. Domain types: research, coding, document (docx), pdf, xlsx, pptx, generic. Usage: `python scripts/generate_skeleton.py --name my-research-agent --type research --output /path/to/skill` |
| `scripts/validate_subagent_prompt.py` | Lints a passing prompt or SKILL.md against the anti-patterns. Mode-aware: `--mode skill` runs all 8 checks; `--mode passing-prompt` runs only parent-level checks (the SKILL.md owns done-condition/output-contract/failure-mode — a lean passing prompt that defers to the skill passes cleanly). Matches inside quotes or code fences are skipped so documented negative examples don't false-positive. Usage: `python scripts/validate_subagent_prompt.py --input prompt.md --mode passing-prompt` |
| `scripts/build_eval_harness.py` | Generates a test harness: evals.json, iteration directory structure, and a README that references only bundled tooling. Usage: `python scripts/build_eval_harness.py --skill-path /path/to/skill --prompts prompts.json` |
| `scripts/grade_eval.py` | Assertion runner: auto-grades the assertions in eval_metadata.json (regex, contains, file_exists, file_nonempty, regex_count, bullet_count, json_valid) and writes grading.json. Usage: `python scripts/grade_eval.py --eval-dir <dir> --run with_skill --return-file <file>` |
| `scripts/aggregate_benchmark.py` | Aggregates grading.json files across an iteration into benchmark.json + benchmark.md (incl. with_skill vs without_skill delta). Usage: `python scripts/aggregate_benchmark.py <iteration_dir> --skill-name my-skill` |
| `scripts/generate_review.py` | Standalone HTML eval viewer — prompts, return values, outputs, assertion results. Usage: `python scripts/generate_review.py <iteration_dir> --skill-name my-skill --static review.html` |

The full eval workflow (scaffold → run → grade → aggregate → review) is therefore self-contained: no external package is required.

These scripts are deterministic helpers — they don't replace the design work, they accelerate the boilerplate.

## Final reminder

The model reading this skill is smart. Don't over-script. Give it the vocabulary (orchestration patterns, anatomy, anti-patterns, decision tree) and the templates, and let it adapt. The skill's job is to make sure no major pattern or failure mode is forgotten — not to micromanage every word of every subagent prompt.

A well-designed subagent skill feels obvious in retrospect: the role is crisp, the context contract is exhaustive, the done-condition is unambiguous, the output is machine-act-on-able, the tools are bounded, and the worklog is disciplined. If any of those feels fuzzy, iterate until it doesn't.
