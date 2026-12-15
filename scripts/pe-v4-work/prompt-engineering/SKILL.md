---
name: prompt-engineering
description: >-
  Comprehensive prompt engineering system for designing, optimizing, debugging, and evaluating prompts for LLMs — especially GLM-4.5/4.6, GLM-V and the Z.ai family. Use this skill whenever the user asks to write, improve, refactor, debug, evaluate, or template a prompt; mentions system prompts, few-shot examples, chain-of-thought, RAG prompts, function-calling schemas, agent design, multi-agent orchestration, prompt injection defense, LLM-as-judge, eval sets, A/B testing prompts, behavioral fingerprinting, self red-teaming, coding-agent prompts, fullstack web-app prompts, sandbox preview constraints, or any "prompt" task — even "help me with this prompt" or "why is my model output bad". Also use it when building chatbots, agents, copilots, RAG pipelines, content generators, code assistants, web apps, or data-extraction systems and needs the prompts that drive them, or when the problem is the context itself: context engineering, window budgeting, overflow, lost-in-the-middle, compaction, or multimodal prompts.
---

# Prompt Engineering — The Complete Practitioner's System

This skill turns ad-hoc prompt writing into a repeatable engineering discipline. It covers the full lifecycle: **design → template → test → iterate → ship**, with reference playbooks for every major technique and use case.

**v3.0 — the context-engineering era.** What the model *sees* now matters as
much as what you say. Window budgeting, retrieval timing, ordering,
compaction, and freshness live in `references/09-context-engineering.md`;
multimodal image+text basics in `references/01-foundations.md` §9; workflow
composition (chaining, routing, parallelization) in
`references/04-agent-design.md` §9.

**v4.0 — prompts that drive machines.** When the prompt targets a coding
agent building and running web apps in a constrained runtime, wording is
only half the job: the environment contract, the detached-process rules, and
a machine-checkable definition of done belong *in the prompt*. That playbook
lives in `references/10-sandbox-fullstack-prompts.md` (built from the
fullstack-dev sandbox skill), and `scripts/lint_prompt.py` statically checks
any prompt against this skill's anti-patterns.

Use this skill when the user needs to:
- Write a new prompt (system prompt, RAG prompt, agent prompt, function-calling schema)
- Improve, debug, or refactor an existing prompt that's producing poor outputs
- Choose between techniques (few-shot vs CoT vs ReAct vs Tree-of-Thought, etc.)
- Harden a prompt against injection, leakage, or jailbreaks
- Build an evaluation harness (LLM-as-judge, A/B tests, regression sets)
- Design agent loops, multi-agent systems, or tool-use workflows
- Write the system prompt or acceptance criteria for a coding agent that
  builds and runs web apps (sandbox preview, single port, detached server)

## Why this skill exists

Most "prompt engineering" advice stops at "be specific and give examples." Real production prompts fail for subtler reasons: the model misreads the task boundary, the few-shot examples prime the wrong distribution, the system prompt and user prompt contradict each other, the JSON schema drifts under temperature, the retrieval context drowns the instruction. This skill teaches the diagnostic vocabulary to *name* what's going wrong and the templates to *fix* it.

## The 5-Minute Workflow

Run this for every prompt request. Don't skip steps even if the user says "just give me a prompt" — a 30-second clarification prevents 30 minutes of iteration.

1. **Classify the task** — Is this classification / extraction / generation / transformation / conversation / agentic-loop? (See routing table below.)
2. **Pin the contract** — What is the exact input shape? What is the exact output shape (JSON schema, prose, code, table)? What constraints (length, tone, language, format)?
3. **Pick the technique** — Use the decision tree below. Default to the *simplest* technique that can plausibly work; escalate only when output quality demands it.
4. **Draft from a template** — Pull the matching template from the reference file. Replace placeholders. Never start from a blank page.
5. **Stress-test before shipping** — Run at least 3 diverse inputs through the prompt mentally (or for real). Look for: format drift, instruction-following failures, hallucination triggers, edge cases. See `references/06-evaluation-iteration.md`.

## Decision Tree: Which Technique to Use

Start at the top. Take the first match. Do not escalate to a more complex technique unless you have evidence the simpler one is failing.

```
Is the task a single-shot transformation with one obvious right answer
(extract name, classify sentiment, format date)?
  → YES → Zero-shot with explicit output schema. (references/01-foundations.md)
  → NO  → continue

Does the task have ambiguous boundaries, multiple acceptable outputs,
or a style/tone dimension the model needs to learn?
  → YES → Few-shot with 2–5 carefully chosen examples. (references/01-foundations.md)
  → NO  → continue

Does the task require multi-step reasoning where a single pass
consistently gets the wrong answer (math, logic, multi-constraint)?
  → YES → Chain-of-Thought. If the failures are arithmetic/counting and a
           code interpreter is available → PAL (program-aided prompting).
           If still failing → Self-Consistency (sample N traces, majority vote).
           (references/02-advanced-techniques.md)
  → NO  → continue

Does the task require exploration / backtracking / comparing alternatives
(strategy, planning, design tradeoffs, creative problem-solving)?
  → YES → Tree-of-Thought or Plan-and-Execute. (references/02-advanced-techniques.md)
  → NO  → continue

Does the model need external information (knowledge base, docs, web) to answer?
  → YES → RAG prompt pattern. (references/03-rag-and-tools.md)
  → NO  → continue

Does the model need to call functions, query APIs, or use tools
(calculator, search, code interpreter, database)?
  → YES → Function-calling / tool-use prompt. (references/03-rag-and-tools.md)
  → NO  → continue

Does the request involve images alongside text (VLM task)?
  → YES → Multimodal prompting rules. (references/01-foundations.md §9;
           GLM-V detail: references/08-glm-specific.md §7 and §10)
  → NO  → continue

Is the context itself the problem — overflow, degradation over long
conversations, or >8k tokens of retrieved material drowning the task?
  → YES → Context engineering: budget, retrieval timing, ordering,
           compaction, freshness. (references/09-context-engineering.md)
  → NO  → continue

Does the task need multiple steps with feedback loops, self-correction,
or autonomous iteration until a goal is met?
  → YES → Agent loop: ReAct, Reflexion, or full Plan-Execute-Reflect.
           (references/02-advanced-techniques.md and references/04-agent-design.md)
  → NO  → continue

Is this a multi-role workflow (researcher + writer + critic, etc.)?
  → YES → Multi-agent design. (references/04-agent-design.md)
  → NO  → continue

Are you editing an existing prompt and worried about regressions, or
suspecting dead-weight instructions in a bloated prompt?
  → YES → Fingerprint + mutation testing: fingerprint the golden set
           before and after the edit, review every bit flip, then
           neutralize instructions one at a time to find dead weight.
           (references/06-evaluation-iteration.md §9)
  → NO  → continue

Is the prompt for a coding agent that builds and runs a web app inside a
constrained runtime (preview sandbox, container, single exposed port,
ephemeral command sessions)?
  → YES → Environment contract + operational definition of done +
           detached-process + request-topology rules.
           (references/10-sandbox-fullstack-prompts.md)
  → NO  → Default back to the simplest technique from steps 1–3.
```

## Reference Routing Table

The SKILL.md you are reading is the navigator. The depth lives in reference files. Read the file that matches the task before drafting.

| When the user wants… | Read this |
|---|---|
| Basics: system prompt, role, format control, zero-shot, few-shot, CoT, output schemas, prompt caching (§8), multimodal image+text basics (§9) | `references/01-foundations.md` |
| Advanced: Tree-of-Thought, Self-Consistency, ReAct, Reflexion, Plan-and-Execute, PAL, Chain-of-Verification, Self-Ask, Skeleton-of-Thought, meta-prompting (§12), spec-driven prompting (§13) | `references/02-advanced-techniques.md` |
| RAG: retrieval context framing, citation, grounded answering, function calling, tool-use loops | `references/03-rag-and-tools.md` |
| Agents: single-agent loops, multi-agent orchestration, memory, planning, handoffs, workflow composition patterns (§9: chaining, routing, parallelization, orchestrator-workers, evaluator-optimizer) | `references/04-agent-design.md` |
| Security: prompt-injection defense, jailbreak hardening, output guardrails, PII redaction, pre-ship adversarial self red-team loop (§8) | `references/05-security-safety.md` |
| Evaluation: LLM-as-judge, eval sets, A/B testing, regression, golden sets, programmatic optimization (DSPy / APE / OPRO), behavioral fingerprinting & dead-instruction detection (§9) | `references/06-evaluation-iteration.md` |
| Real-world builds: customer support bot, code assistant, content generator, data extractor, multi-agent researcher | `references/07-case-studies.md` |
| GLM/Z.ai specifics: model behaviors, thinking mode (hybrid reasoning), parameter tuning, system-prompt conventions, multimodal (§7 and §10) | `references/08-glm-specific.md` |
| Context engineering: window budgeting, just-in-time vs pre-loaded retrieval, lost-in-the-middle ordering, compaction, context rot & re-anchoring | `references/09-context-engineering.md` |
| Sandbox web-dev agents: environment contracts, single-port request topology, detached servers, verify-don't-claim acceptance criteria, environment debugging loops | `references/10-sandbox-fullstack-prompts.md` |

**Reading rule:** if a request touches two domains (e.g., "RAG prompt that's also injection-safe"), read *both* reference files before drafting. Cross-pollination is where most production bugs live.

**Sibling skill:** if the "prompt" you are designing is a *subagent* — an isolated LLM call spawned via the Task tool with a self-contained passing prompt — the delegation architecture (context contracts, worklog discipline, return formats, orchestration patterns) is owned by the **subagent-skill-creator** skill. Load it; then apply this skill's techniques to the prompt *inside* it. And when the target is a coding agent building web apps *in this sandbox*, the executor-side mechanics (preview panel, port ownership, publish) are owned by the **fullstack-dev** skill — this skill owns the prompt that drives such agents (`references/10-sandbox-fullstack-prompts.md`).

## Universal Prompt Anatomy

Every prompt — no matter how simple — should have these five layers. You can collapse layers for trivial tasks, but never skip them silently.

```
┌─────────────────────────────────────────────────┐
│ 1. SYSTEM / ROLE         — who the model is,    │
│                            the rules of the game │
├─────────────────────────────────────────────────┤
│ 2. CONTEXT / BACKGROUND  — what the model needs │
│                            to know to act       │
├─────────────────────────────────────────────────┤
│ 3. INSTRUCTION / TASK    — the actual ask       │
├─────────────────────────────────────────────────┤
│ 4. FORMAT / OUTPUT SPEC  — exact shape of reply │
├─────────────────────────────────────────────────┤
│ 5. EXAMPLES / FEW-SHOT   — demonstrations       │
│                            (optional but potent) │
└─────────────────────────────────────────────────┘
```

Layer 1 (system) is the most underused. A weak system prompt is the #1 cause of inconsistent outputs across sessions. Always draft the system prompt first, then the user-facing instruction.

## Templates as the Primary Output Format

The user asked for ready-to-paste templates. Every reference file in this skill ships templates in this canonical shape:

```
# Template: <Name>

## When to use
<one paragraph — when this is the right tool>

## Template
<the actual prompt, with {{placeholders}} in double curly braces>

## Example filled
<a concrete worked example with real values substituted in>

## Common mistakes
<3 bullet points of what kills this template in production>
```

When the user asks for a prompt, do not just describe the technique — produce the *filled template*, ready to paste. If the user gave partial info, fill what you can and explicitly flag the placeholders they need to complete (e.g., `{{your_company_tone}} — replace with your brand voice`).

## Anti-Patterns to Refuse on Sight

If you see the user doing any of these, push back and explain why:

1. **Vague persona** — `"You are a helpful assistant."` adds nothing. Either give a specific role with expertise and constraints, or drop the line.
2. **Instruction stacking** — 15 bullet points of "do this, also this, also this." The model treats late bullets as lower priority. Group into 3 buckets max: must-do, may-do, must-not-do.
3. **Format ambiguity** — "Return as JSON" without a schema. Always paste the exact schema or a single canonical example.
4. **Contradictory constraints** — "Be concise but thorough" / "Be creative but professional." Pick a side, or quantify ("3 paragraphs, ≤400 words, professional tone with one creative metaphor").
5. **Example pollution** — Few-shot examples that drift from the real input distribution. If real inputs are messy user queries, your examples should be messy user queries, not clean textbook sentences.
6. **Missing negative examples** — When the model keeps producing a specific wrong output, the fastest fix is often a few-shot example that *looks similar to the bad case* and shows the correct refusal/pivot.
7. **Over-prompting** — A 2000-token system prompt for a 50-token task. Every extra token is a chance for the model to latch onto the wrong cue. Cut ruthlessly.

## GLM-Specific Quick Notes

GLM-4.5 / 4.6 / GLM-V have specific behaviors worth knowing up front. Full detail in `references/08-glm-specific.md`; the four things that bite most often:

1. **System prompt is respected strongly.** Unlike some models where system and user prompts blur, GLM weights system-prompt instructions heavily. Put hard constraints (safety, format, refusal rules) in the system prompt, not the user prompt.
2. **JSON mode + explicit schema beats prose-with-JSON.** If you need structured output, use the API's JSON mode and provide a schema; do not ask for JSON in free text. Free-text JSON drifts under temperature > 0.3.
3. **GLM-V (vision) prefers stepwise descriptions.** For image analysis, prompt the model to "First describe what you see, then answer the question" — single-pass answers skip visible details.
4. **GLM-4.5 / 4.6 are hybrid reasoning models.** The `thinking` parameter switches extended internal reasoning on/off. Enabled: best for hard reasoning — and drop your hand-written "think step by step" scaffolding. Disabled: best for classification/extraction/latency-sensitive paths. See `references/08-glm-specific.md` §8 for the full policy.

## Workflow Example (end-to-end)

User says: *"I need a prompt for a customer support bot that answers from our help docs and refuses politely when it doesn't know."*

What you do:
1. **Classify** — RAG + conversation + grounded refusal. Multi-domain.
2. **Read** `references/03-rag-and-tools.md` (for the RAG pattern) AND `references/05-security-safety.md` (for the refusal/guardrail pattern) AND `references/07-case-studies.md` (Customer Support case study).
3. **Pin the contract** — ask the user (if not given): what's the retrieval chunk format? What language(s)? What's the refusal phrasing? What's the escalation path?
4. **Draft from template** — pull the RAG-with-grounded-refusal template, fill the placeholders, produce a system prompt + a user-prompt template.
5. **Stress-test** — show the user 3 test inputs (easy hit, edge case, out-of-scope query) and the expected model behavior for each.
6. **Ship with an eval** — recommend the user set up a 10-prompt golden set (see `references/06-evaluation-iteration.md`) before going to production. The bundled `scripts/run_eval.py` grades recorded outputs against the eval-set schema automatically — and `scripts/lint_prompt.py` catches the structural anti-patterns before a single model call is spent.

## When the user brings an existing prompt

If the user pastes a prompt and says "fix this" or "why is this bad," run this diagnostic:

1. **Reproduce** — ask what specific input is producing the bad output. You cannot debug a prompt in the abstract.
2. **Map to anatomy** — which of the 5 layers (system / context / instruction / format / examples) is weak or missing?
3. **Check anti-patterns** — run through the 7 anti-patterns above.
4. **Check technique fit** — is the chosen technique right for the task per the decision tree? Often the fix is switching technique, not tweaking words.
5. **Propose a replacement** — don't patch in place; rewrite from the matching template. Patching produces scar tissue.

## Bundled Scripts

This skill ships three Python scripts in `scripts/`:

| Script | What it does |
|---|---|
| `scripts/run_eval.py` | Eval runner: grades recorded model outputs against the eval-set JSON schema from `references/06-evaluation-iteration.md` (contains, not_contains, regex, json_valid, json_field, length_lt, language; llm_judge via an optional judge file). Produces results.json plus a per-category pass-rate table — per §4, overall scores hide category regressions. Usage: `python scripts/run_eval.py --eval-set evals.json --outputs outputs.json` |
| `scripts/fingerprint.py` | Behavioral fingerprinter (§9): consumes the same eval-set + outputs files as `run_eval.py` (it imports the grader) and writes a deterministic `fingerprint.json` — per-case `{id, passed, digest}` plus `pass_vector`/`total_hash`, no timestamps. With `--baseline` it prints a drift report (newly failing/passing cases, digest changes) — exit 0 no drift, 1 drift, 2 usage/IO error. Usage: `python scripts/fingerprint.py --eval-set evals.json --outputs outputs.json --baseline fingerprint.json` |
| `scripts/lint_prompt.py` | Static prompt linter: turns this skill's own doctrine into deterministic checks — unbalanced code fences, placeholder leftovers, contradictory constraint pairs, instruction stacking (>15 list items), missing output format, vague personas, vague qualifiers, over-prompting (>2000 tokens), caps-shouting, duplicate lines, marathon sentences. Severity-tagged findings with line numbers; `--json` for machine output. Exit 0 clean (info allowed), 1 findings, 2 usage/IO error. Usage: `python scripts/lint_prompt.py --file prompt.txt` |

Pair it with the eval-set schema in `references/06-evaluation-iteration.md` §2: build the set, run the model on its inputs, save the outputs to a JSON file, and let the runner do the grading. `llm_judge` assertions stay separate by design — judge prompts are a deliberate design decision (§3), not a default.

## Final reminder

The model reading this skill is smart. Don't over-script. Give it the vocabulary (techniques, anti-patterns, anatomy, decision tree) and the templates, and let it adapt. The skill's job is to make sure no major technique or failure mode is forgotten — not to micromanage every word.
