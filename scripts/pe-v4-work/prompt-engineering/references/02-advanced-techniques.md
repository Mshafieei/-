# 02 — Advanced Techniques

Use these when the foundations file isn't enough. Each technique has a real cost (tokens, latency, complexity) — escalate deliberately, not by default.

## Table of Contents
1. Self-Consistency
2. Tree-of-Thought (ToT)
3. ReAct (Reason + Act)
4. Reflexion (Self-Reflection Loop)
5. Plan-and-Execute
6. Least-to-Most Decomposition
7. PAL (Program-Aided Prompting)
8. Chain-of-Verification (CoVe)
9. Self-Ask
10. Skeleton-of-Thought
11. Choosing Between Advanced Techniques
12. Meta-Prompting (Prompt Generators)
13. Spec-Driven Prompting

---

## 1. Self-Consistency

Sample multiple reasoning paths from the model, then take the majority answer.

**When to use:**
- You're already using CoT
- The task has a single correct answer (math, logic, classification)
- The model is "right most of the time but inconsistent"

**Why it works:** CoT with temperature > 0 produces different reasoning paths on different samples. If the model has the capability but sometimes takes a wrong turn, sampling N paths and majority-voting cancels out the random errors. This is one of the highest-ROI techniques in prompt engineering — often +10–15% accuracy on hard reasoning for 5–10× the cost.

### Template: Self-consistency wrapper

This is a *meta-pattern*: you wrap your existing CoT prompt and run it N times.

```
[Original CoT prompt — unchanged]

(Reasoning should be independent. Don't refer to previous attempts.)
```

**Orchestration pseudocode:**

```python
def self_consistent_answer(question, n=5):
    responses = []
    for _ in range(n):
        # temperature=0.7 to get diverse reasoning paths
        r = llm.complete(cot_prompt(question), temperature=0.7)
        responses.append(extract_final_answer(r))
    return majority_vote(responses)
```

### Common mistakes

- **Using temperature=0** — Kills diversity. You get N identical answers. Use 0.7–1.0.
- **Majority vote on free-text answers** — Extract a canonical "final answer" string from each response first, then vote on the canonical form. Voting on raw text never converges.
- **Too few samples** — N=3 is the minimum for majority vote to mean anything. N=5 is the practical sweet spot. N=10+ has diminishing returns.
- **Using on creative tasks** — Self-consistency assumes one right answer. For creative generation, it produces bland average outputs.

---

## 2. Tree-of-Thought (ToT)

Explore multiple reasoning branches, evaluate each, and pursue the most promising.

**When to use:**
- Tasks requiring exploration / backtracking (puzzles, strategy, creative problem-solving)
- Tasks where you can define a partial-state evaluation function
- When CoT alone produces a confident-but-wrong answer

**Why it works:** CoT commits to one reasoning path. ToT lets the model generate multiple next-steps, evaluate them, and backtrack from dead ends. This mirrors how humans solve hard problems — we don't think linearly, we explore.

### Template: ToT prompt skeleton

```
You are solving: {{problem}}

Explore multiple approaches. For each step:

1. Generate 3 possible next moves.
2. For each move, evaluate: does this advance toward the solution?
   - Promising / Neutral / Dead-end
3. Pursue the most promising. If it leads to a dead-end, backtrack
   and try the next-best.
4. Continue until you reach a solution or all branches are exhausted.

Format your exploration as:

=== Branch 1 ===
Step 1: ...
Evaluation: ...

=== Branch 2 ===
Step 1: ...
Evaluation: ...

=== Selected Path ===
[solution]

Final answer: {{answer_format}}
```

### Lightweight ToT (single-prompt version)

Full ToT requires an orchestration loop with separate generation/evaluation calls. For most practical cases, a single-prompt "explore-then-commit" version captures 70% of the benefit at 10% of the cost:

```
Before answering, briefly consider 2-3 alternative approaches
and why each might or might not work. Then commit to the best
one and produce the final answer.

Problem: {{problem}}
```

### Common mistakes

- **Using ToT for linear tasks** — If CoT works, ToT is overkill. ToT is for tasks with genuine branching.
- **No evaluation function** — "Explore 3 branches" without "evaluate each" produces 3 random walks. The evaluation step is the whole point.
- **Treating ToT as a prompt, not an orchestration** — Production ToT needs a loop: generate → evaluate → select → recurse. A single-prompt version is a compromise, not the real thing.

---

## 3. ReAct (Reason + Act)

Interleave reasoning ("Thought") with tool calls ("Action") and observations ("Observation") in a loop until the task is done.

**When to use:**
- The model needs external tools (search, calculator, code interpreter, database, API)
- The next step depends on the result of the previous step
- Single-pass tool calling isn't enough — the model needs to react to what tools return

**Why it works:** Pure reasoning (CoT) hallucinates facts. Pure tool-calling without reasoning produces brittle chains. ReAct couples them: the model reasons about what to do, does it, observes the result, then reasons about the next step.

### Template: ReAct loop prompt (system)

```
You are an agent that solves tasks by reasoning and acting.

Available tools:
- search(query): search the web, returns top 5 results with snippets
- calculate(expression): evaluate a math expression
- lookup(key): look up a key in the user's database

Format your response as exactly one of:

Thought: <your reasoning about what to do next>
Action: <tool_name>
Action Input: <tool input as JSON>

OR

Thought: <your reasoning about what to do next>
Final Answer: <your answer to the user>

Rules:
- Always think before acting. Don't call tools without explaining why.
- One action per turn. Wait for the observation before continuing.
- Use Final Answer only when you have enough information to answer
  the user's question. If unsure, gather more.
- If a tool fails or returns nothing useful, say so in your next Thought
  and try a different approach.
```

### Example trace

```
User: What's the population of the country that won the 2022 World Cup,
      multiplied by 2?

Thought: I need to find which country won the 2022 World Cup first.
Action: search
Action Input: {"query": "2022 World Cup winner"}

Observation: Argentina won the 2022 FIFA World Cup, defeating France
in the final...

Thought: Argentina won. Now I need Argentina's population.
Action: search
Action Input: {"query": "Argentina population 2023"}

Observation: Argentina's population in 2023 is approximately 46 million.

Thought: Now I need to multiply 46 million by 2.
Action: calculate
Action Input: {"expression": "46000000 * 2"}

Observation: 92000000

Thought: I have all the information I need.
Final Answer: Argentina won the 2022 World Cup. With a population of
approximately 46 million, doubled that's about 92 million.
```

### Common mistakes

- **No "Thought" before "Action"** — The reasoning is what makes ReAct work. If the model just emits actions, it's plain tool-calling with no planning.
- **Multiple actions per turn** — The model can't react to results it hasn't seen yet. Force one action per turn.
- **No termination rule** — Without "Final Answer" as an explicit option, the model loops forever. Always make termination a first-class choice.
- **Treating tool failure as a hard stop** — Tools fail. The prompt must teach the model to recover: try a different tool, rephrase the query, or report the limitation to the user.

---

## 4. Reflexion (Self-Reflection Loop)

After acting, the model critiques its own output and tries again with the critique in context.

**When to use:**
- Tasks with a verifiable success signal (code that runs, math with known answer, tests that pass)
- Tasks where the first attempt is usually *close* but not *right*
- When you can afford 2–3 iterations of latency

**Why it works:** The model often "knows" what went wrong after the fact but can't anticipate it before. Reflexion exploits this by giving the model a chance to inspect its own output and revise. It's especially powerful for code generation, where the compiler/test runner gives free feedback.

### Template: Reflexion loop (system)

```
You are an agent that improves its own work through reflection.

Each iteration:
1. ATTEMPT: Produce a solution to the task.
2. CRITIQUE: Review your solution. Identify:
   - What works
   - What doesn't work or could be better
   - Specific lines/sections that need changes
3. REVISE: Produce an improved solution incorporating the critique.

You will iterate up to {{max_iterations}} times.

When you've reached a satisfactory solution (or hit the iteration limit),
prefix your final output with "FINAL:".

Task: {{task}}
```

### Example trace (code generation)

```
Task: Write a Python function that returns the nth Fibonacci number
using memoization.

ATTEMPT 1:
def fib(n, memo={}):
    if n in memo: return memo[n]
    if n <= 1: return n
    memo[n] = fib(n-1) + fib(n-2)
    return memo[n]

CRITIQUE 1:
- Works correctly.
- Bug: mutable default argument `memo={}` persists across calls,
  which is a Python anti-pattern that causes subtle bugs in long-
  running programs.
- Should use `None` default and initialize internally.

REVISE:
def fib(n, memo=None):
    if memo is None: memo = {}
    if n in memo: return memo[n]
    if n <= 1: return n
    memo[n] = fib(n-1) + fib(n-2)
    return memo[n]

CRITIQUE 2:
- Bug fixed.
- Could be cleaner with functools.lru_cache, but the manual
  implementation is fine for the task.
- No further issues.

FINAL:
def fib(n, memo=None):
    if memo is None: memo = {}
    if n in memo: return memo[n]
    if n <= 1: return n
    memo[n] = fib(n-1) + fib(n-2)
    return memo[n]
```

### Common mistakes

- **No real critique** — The model rubber-stamps its own work. Force specific critique: "List 2 specific weaknesses before revising."
- **No termination rule** — Without `max_iterations` or "FINAL:" prefix, the loop never stops.
- **Using Reflexion when one-shot works** — Reflexion costs 3× the latency. Don't use it for tasks the model gets right on the first try.
- **Critique that doesn't connect to revision** — The model critiques "X is bad" but doesn't change X in revision. Add: "For each weakness you identify, your revision must address it explicitly."

---

## 5. Plan-and-Execute

Decompose the task into a plan first, then execute each step. Often combined with ReAct for execution.

**When to use:**
- Multi-step tasks where the steps have dependencies
- Tasks where the user wants to review/approve the plan before execution
- Tasks too complex for a single ReAct loop to keep in context

**Why it works:** ReAct plans one step at a time, which means it can't see the big picture. Plan-and-Execute forces the model to commit to a strategy upfront, which prevents local optima (the model going down a productive-looking but ultimately wrong path).

### Template: Plan-then-Execute (two-phase)

**Phase 1 — Plan:**

```
You are a planner. Given a task, produce a step-by-step plan.

Task: {{task}}

Available tools for execution:
{{tools_list}}

Output a numbered list of steps. Each step should be:
- One sentence describing what to do
- Self-contained (an executor who sees only this step + previous
  results should be able to do it)
- Verifiable (there should be a clear way to know if it succeeded)

Plan:
```

**Phase 2 — Execute (per step):**

```
You are an executor. Execute the following step.

Step {{n}}: {{step_description}}

Previous results:
{{results_so_far}}

Available tools:
{{tools_list}}

Output:
- Action taken (with tool calls if any)
- Result
- Status: COMPLETE / BLOCKED / NEEDS_REPLAN
```

**Phase 3 — Optional replan:**

If any step returns NEEDS_REPLAN, go back to Phase 1 with the original task + what's been learned so far.

### Common mistakes

- **Plan too vague** — "Step 1: Research. Step 2: Write. Step 3: Review." This is not a plan, it's an outline. Each step must be executable by someone who doesn't see the others.
- **No replan path** — Plans go stale when reality doesn't match. Always include NEEDS_REPLAN as a status.
- **Executing the whole plan in one LLM call** — Defeats the purpose. Each step gets its own call so the model can react to results.

---

## 6. Least-to-Most Decomposition

Decompose a hard problem into a sequence of increasingly difficult sub-problems, solving each in order and using prior answers as context.

**When to use:**
- Tasks where the difficulty scales with the number of constraints
- Tasks that can be decomposed into a natural progression
- When CoT alone fails because the model can't hold all sub-problems in mind at once

**Why it works:** Like CoT, but each sub-problem is solved *as its own prompt* with the prior answers as context. This gives each sub-problem the full context window, rather than sharing one context across all reasoning.

### Template: Least-to-Most

```
Step 1: Solve the simplest version of the problem.

Question: {{simple_sub_problem_1}}
Answer:

Step 2: Using the answer from Step 1 ({{answer_1}}), solve the
next-hardest version.

Question: {{sub_problem_2}}
Answer:

Step 3: Using the answers so far, solve the original problem.

Question: {{original_problem}}
Answer:
```

### Example filled

```
Step 1: How many books does the library have in total?
Answer: The library has 12,000 books.

Step 2: Using the answer from Step 1 (12,000 books), if 30% are fiction,
how many fiction books are there?
Answer: 30% of 12,000 = 3,600 fiction books.

Step 3: Using the answer from Step 2 (3,600 fiction books), if 1/4 of
fiction books are sci-fi, how many sci-fi books are there?
Answer: 1/4 of 3,600 = 900 sci-fi books.
```

### Common mistakes

- **Sub-problems not actually simpler** — If each sub-problem is as hard as the original, decomposition adds overhead without benefit.
- **Sub-problems not actually building** — If sub-problem 2 doesn't use sub-problem 1's answer, just do them in parallel.
- **Manual decomposition when the model could do it** — You can ask the model to *generate* the decomposition first, then solve each step. This is more general but less reliable.

---

## 7. PAL (Program-Aided Prompting)

Stop reasoning in prose — write code instead. PAL turns the reasoning step of
CoT into executable Python: the model translates the problem into a program,
the interpreter runs it, and the result is exact by construction.

**When to use:**
- Arithmetic, dates, percentages, unit conversions — anything with exact math
- Counting, sorting, grouping, filtering over listed items
- You have a code interpreter or can execute the generated snippet safely
- The model "knows the method" but slips on the arithmetic (the classic LLM failure)

**Why it works:** LLMs are unreliable calculators but excellent translators of
word problems into code. Moving execution to an interpreter removes the
arithmetic error mode entirely and makes every intermediate value inspectable.
This is the code-interpreter synergy pattern: model for semantics, interpreter
for exactness.

### Template: PAL wrapper

```
Solve the problem by writing a Python program.

Rules:
- First write the program with clear variable names that mirror the problem.
- Print the final answer as the last line, prefixed with "ANSWER: ".
- Do not compute anything in your head — every calculation must be a line
  of code.

Problem: {{problem}}

Program:
```

You (or your runtime) execute the program and return the output as the answer.

### Example filled

```
Problem: A shop gives a 15% discount, then adds 8% tax on the discounted
price. The list price is $80. What is the final price?

Program:
list_price = 80
discounted = list_price * (1 - 0.15)
final_price = discounted * (1 + 0.08)
print(f"ANSWER: {final_price:.2f}")

→ ANSWER: 73.44
```

### Common mistakes

- **Letting the model do mental math "just for the easy parts"** — every
  calculation in code, no exceptions. Partial PAL is where errors hide.
- **No print statement** — the program computes but never emits; standardize
  on one output convention (e.g., last line `ANSWER: ...`) so the harness can
  extract it.
- **Executing untrusted code without sandboxing** — the model occasionally
  writes file or network operations. Run in a restricted environment.
- **Using PAL when a calculator tool exists** — if you have a `calculate()`
  tool, single expressions may not need a full program; use PAL when the
  computation needs variables, loops, or conditionals.

---

## 8. Chain-of-Verification (CoVe)

Generate an answer, then generate verification questions that would catch
errors in it, answer them independently, and revise. The model grades its own
homework — with fresh questions, so the check is not a rubber stamp.

**When to use:**
- Long-form factual generation where hallucinations are costly (bios, product
  claims, summaries of documents)
- Multi-fact answers where one wrong detail ruins credibility
- You can afford ~3× the generation cost

**Why it works:** Direct self-checks ("is this correct?") inherit the same
errors they're checking — the model sees its own bias. CoVe breaks the loop by
*re-deriving* verification questions from the draft and answering them in
isolation, without the draft in context. Errors surface as contradictions
between the draft and the independent answers.

### Template: Chain-of-Verification

```
Step 1 — DRAFT
Write a first answer to: {{question}}

Step 2 — VERIFY
List 3-5 verification questions that would each, if answered independently,
confirm or refute a specific factual claim in your draft. Ask them so an
answer key of "yes" means the draft is right.

Step 3 — ANSWER INDEPENDENTLY
Answer each verification question on its own, without looking at the draft.

Step 4 — REVISE
Compare the independent answers to the draft. Correct every contradiction.
Output the final answer only.
```

### Example (abridged)

```
Question: Which three countries have the longest coastlines?

Draft: Canada, Russia, Indonesia…

Verification questions:
1. Is Indonesia's coastline longer than Norway's?
2. Which country has the single longest coastline?
3. Is Russia ranked above the United States?

Independent answers:
1. No — Norway's is longer.
2. Canada.
3. Yes.

Revised: Canada, Russia, Norway… (Indonesia replaced)
```

### Common mistakes

- **Verification questions that restate the draft** — "Is it true that X?"
  where X is the draft's own claim, invites confirmation bias. Ask about the
  *independent facts* that decide the claim.
- **Answering verification questions with the draft still in context** —
  defeats the whole design. Each verification answer must be derived fresh.
- **Skipping the revise step when a contradiction is found** — collecting
  contradictions is worthless unless the final answer incorporates the fixes.
- **Using CoVe for opinion or creative tasks** — verification questions need
  checkable facts. There is nothing to verify in "write a warmer welcome email".

---

## 9. Self-Ask

Before answering, the model explicitly asks itself follow-up questions the
input implies, answers each, then composes the final answer. It is CoT with an
interrogation structure — designed for compositional questions whose
sub-questions are not obvious.

**When to use:**
- Multi-hop questions ("Who directed the film that won the festival where X
  premiered?") where the hops are not spelled out
- Questions with implicit prerequisites the model must notice before answering
- As the reasoning half of a retrieve-then-answer pipeline (each self-question
  becomes a retrieval query)

**Why it works:** Plain CoT can skip a hop entirely and still produce
fluent — wrong — output. Forcing the question generation step makes missing
hops visible as unanswered questions, and pairing each question with an answer
keeps every hop grounded.

### Template: Self-Ask

```
Question: {{question}}

Are follow-up questions needed to answer this? If yes, work through them:
Follow-up: <first implicit question>
Intermediate answer: <answer>
Follow-up: <second implicit question>
Intermediate answer: <answer>

Now answer the original question with what you've established.
So the final answer is: <answer>
```

### Example filled

```
Question: What language is spoken in the country where the inventor of the
WWW was born?

Follow-up: Who invented the World Wide Web?
Intermediate answer: Tim Berners-Lee.
Follow-up: Where was Tim Berners-Lee born?
Intermediate answer: London, England.
Follow-up: What language is primarily spoken there?
Intermediate answer: English.

So the final answer is: English.
```

### Common mistakes

- **Self-answering questions you can't know** — in retrieval settings, route
  each follow-up to search; a model that both asks and imagines the answers is
  hallucinating with extra steps.
- **Using Self-Ask for single-hop questions** — the interrogation ritual adds
  latency with no benefit when the question is direct. Escalate only when
  compositional structure exists.
- **Letting follow-ups wander off-topic** — cap at 2-4 follow-ups; each must
  be a prerequisite of the main question, not an adjacent curiosity.

---

## 10. Skeleton-of-Thought

First generate a skeleton (an outline of bullet points), then expand each
bullet — optionally in parallel calls — and assemble. Latency-focused: the
expansions are independent, so they parallelize.

**When to use:**
- Long-form generation (reports, articles, docs) with a deadline — SoT cuts
  wall-clock time dramatically when parallel calls are available
- Outputs that suffer from mid-document drift (the skeleton pins the shape)
- Structured lists where consistent depth per section matters

**Why it works:** A single autoregressive pass must plan and write
simultaneously, so late sections inherit drift and fatigue. Separating
planning (skeleton) from writing (expansions) lets each expansion focus on
one bullet with full context budget, and independent expansions can run
concurrently — the speed win is architectural, not stylistic.

### Template: Skeleton-of-Thought

```
Phase 1 — SKELETON
List 3-8 short bullet points that outline the answer to: {{task}}
Do not expand them. Skeleton only.

Phase 2 — EXPANSION (per bullet, ideally parallel calls)
Expand bullet {{n}}: {{bullet_text}}
Write {{words_per_bullet}} words. Cover only this bullet.

Phase 3 — ASSEMBLE
Concatenate expansions in skeleton order under the skeleton's headings.
Add a one-paragraph intro and a two-sentence conclusion.
```

### Common mistakes

- **Expanding sequentially when you could parallelize** — the headline benefit
  is wall-clock time; without parallel calls SoT is just outline-then-write.
- **Skeleton points that overlap** — parallel expansions then duplicate each
  other's content. Make each bullet mutually exclusive before expanding.
- **No assembly pass** — concatenated expansions read as disconnected
  sections. The assemble step (intro, transitions, conclusion) is what makes
  it a document.
- **Using SoT for short outputs** — under ~300 words, planning overhead
  exceeds the gain. Write directly.

---

## 11. Choosing Between Advanced Techniques

| If your task is… | Use |
|---|---|
| Hard reasoning with one right answer, model is inconsistent | Self-Consistency |
| Exact math / counting / dates, interpreter available | PAL |
| Factual generation where hallucination is costly | Chain-of-Verification |
| Compositional multi-hop questions | Self-Ask (pair each hop with retrieval if available) |
| Long structured document, latency matters | Skeleton-of-Thought |
| Hard reasoning with multiple right approaches, need exploration | Tree-of-Thought |
| Needs external tools, next step depends on tool result | ReAct |
| First attempt is close but not right, can verify success | Reflexion |
| Multi-step with dependencies, want to review strategy upfront | Plan-and-Execute |
| Difficulty scales with constraints, can decompose progressively | Least-to-Most |
| Many prompts needed across one domain, or the domain exceeds your own expertise | Meta-prompting (§12) |
| Output is machine-checkable, acceptance criteria exist upfront | Spec-driven prompting (§13) |

### Cost comparison (rough)

| Technique | Token cost vs. baseline | Latency cost |
|---|---|---|
| CoT | 1.2× | 1.1× |
| Self-Consistency (N=5) | 6× | 1× (parallel) or 5× (serial) |
| Tree-of-Thought (full) | 10–20× | 10–20× |
| ReAct | 3–10× (depends on loop count) | 3–10× |
| Reflexion (3 iterations) | 3× | 3× |
| Plan-and-Execute | 2× plan + N× execution | 2× + N× |
| PAL | 1.5× + execution | 1.1× + execution |
| Chain-of-Verification | 3× | 3× (or 1× with parallel verification) |
| Self-Ask | 1.5–2× | 1.5× (parallel hops: ~1×) |
| Skeleton-of-Thought | ~1.2× + expansions | <1× (parallel expansions) |

### When to stop escalating

If you've tried CoT + Self-Consistency + few-shot examples and the model still can't do the task reliably, the issue is probably *the model*, not the prompt. Options:
- Use a more capable model (GLM-4.6 > GLM-4.5 > smaller models)
- Fine-tune on task-specific data
- Decompose into smaller sub-tasks that the model *can* do
- Add a deterministic post-processing step (regex extraction, validation, retry)

Don't keep stacking techniques hoping more is better. There's a ceiling per model per task, and beyond that ceiling, more prompting is wasted effort.

---

## 12. Meta-Prompting (Prompt Generators)

A prompt whose output is another prompt. The model becomes the prompt
engineer: it interviews the task requirements and drafts, in the same
anatomy this skill teaches (role / context / instruction / format /
examples), the prompt you would otherwise write yourself.

**When to use:**
- You need many structurally similar prompts — one per product category,
  support topic, or content type — and hand-writing 40 of them guarantees
  drift by number 12
- The domain expertise lives in the model or the user, not in you — you
  cannot write the domain-specific constraints yourself, but you can specify
  what you want out of the prompt
- You want prompt improvement itself to be a repeatable, documented step
  in a pipeline rather than a session of inspiration

**Why it works:** A meta-prompt externalizes the *specification* of a prompt
from its *writing*. The model holds strong priors on what a good prompt
looks like (it has consumed millions); by asking it to generate against an
explicit contract — audience, task, constraints, output format — you get a
first draft at expert quality, and the review loop (below) catches what it
gets wrong. It is also the cheapest way to keep a prompt *fleet* consistent:
one generator, many instantiations.

### Template: Prompt generator

```
You are a prompt engineer. Your output will be used as-is as the system
prompt for another model — write it accordingly.

Write a prompt for this task:
{{task_description}}

The prompt must serve:
- Audience: {{audience}}
- Model that will run it: {{target_model}}
- Hard constraints: {{constraints}}
- Output format: {{output_format}}
- Failure modes to prevent: {{known_failure_modes}}

Structure the prompt you produce with these sections, in order:
[IDENTITY] [GOAL] [CONSTRAINTS] [STYLE] [OUTPUT_FORMAT] [REFUSAL_RULES]

Rules for the prompt you write:
- Address the model that will execute it, not the user.
- Put hard constraints as imperatives, style as preferences.
- Include one worked example of the output format if the format is not
  trivial.
- Do not include meta-commentary about the prompt itself. Output only the
  prompt.
```

### The review loop: generate → critique → refine

A generated prompt is a first draft, never a final one. Close the loop the
same way you would for any generated artifact:

1. **Generate** — run the meta-prompt, get the candidate prompt.
2. **Critique** — in a separate call, ask the model (or yourself) to grade
   the candidate against the original contract: does every constraint have a
   corresponding line in the prompt? Is the output format complete? Would
   any refusal rule fire on a legitimate request?
3. **Refine** — feed the critique back and regenerate. Two iterations are
   usually enough; a third is almost always noise.

Then the generated prompt goes into the eval set like any hand-written one
(`06-evaluation-iteration.md` §2) — a prompt nobody tested is a hypothesis,
not a deliverable, wherever it came from.

### Common mistakes

- **Generating without a contract.** "Write me a good prompt for support"
  produces generic filler. The quality of a meta-prompt is the quality of
  the specification you put in — audience, constraints, failure modes.
- **Trusting the first generation.** The generate→critique→refine loop
   exists because generated prompts mirror hand-written ones: too vague,
   mutually contradictory, or missing refusal rules. Skip the critique and
   you ship those bugs at generator speed.
- **Self-referential loops.** A generator that critiques its own output in
   the same context inherits its own blind spots — run the critique as a
   fresh call, exactly like CoVe's independent verification (§8).

---

## 13. Spec-Driven Prompting

Write the requirements as a machine-checkable spec before writing the
prompt, then have the model implement against it. The spec is a contract
with two audiences: the model, which implements it, and your harness, which
verifies it. If a requirement cannot be phrased as a check, it is a
preference, and preferences go in a different section.

**When to use:**
- Code, extraction pipelines, transformation tasks — anywhere the output is
  verifiable and you can state acceptance criteria upfront
- Multi-round iteration with a model or an agent: the spec is the stable
  artifact; prompts and approaches churn around it
- Anything where "looks right" has burned you before and you want "is
  right," mechanically defined

**Why it works:** Prompts drift because "good" is renegotiated every run;
a spec pins it. The model gets an unambiguous target (each acceptance
criterion is either satisfied or not), your verifier decides pass/fail
without judgment calls, and iteration becomes measurable — you are fixing
failing criteria, not trading adjectives. It pairs naturally with Reflexion
(§4): the critique step stops being vibes and becomes "criterion 3 fails,"
and with the evaluator-optimizer pattern in `04-agent-design.md` §9.

### Template: Mini-spec

```
SPEC — {{spec_name}} v{{version}}

GOAL
{{one_sentence_goal}}

INPUT
{{input_description_with_schema}}

OUTPUT CONTRACT
{{output_schema}}

ACCEPTANCE CRITERIA (each must be mechanically checkable)
AC1: {{criterion_1}}
AC2: {{criterion_2}}
AC3: {{criterion_3}}

CONSTRAINTS
| ID    | Rule                          | Severity |
|-------|-------------------------------|----------|
| C1    | {{rule_1}}                    | must     |
| C2    | {{rule_2}}                    | must     |
| C3    | {{rule_3}}                    | should   |

OUT OF SCOPE
{{explicit_non_goals}}
```

Then the implementation prompt is short, because the spec carries the
weight:

```
Implement the following spec exactly. The acceptance criteria and
constraints are the contract — an output that violates a "must" is a
failure even if it is otherwise excellent.

{{spec}}

{{input}}
```

**Example filled** (extraction task):

```
SPEC — invoice-extractor v1.2

GOAL
Extract structured line items and totals from invoice PDFs.

INPUT
Invoice text, 1–5 pages, one of three known layouts.

OUTPUT CONTRACT
{"vendor": str, "invoice_date": "YYYY-MM-DD", "line_items":
 [{"description": str, "qty": int, "unit_price": float}], "total": float}

ACCEPTANCE CRITERIA
AC1: total == sum(qty * unit_price) for every document
AC2: invoice_date parses as a valid ISO 8601 date
AC3: line_items is [] when no itemized rows exist (never null)

CONSTRAINTS
| ID | Rule                                      | Severity |
|----|-------------------------------------------|----------|
| C1 | Output only the JSON, no prose            | must     |
| C2 | Unknown fields → null, never invented      | must     |
| C3 | Dates in source order, not magnitude order | should   |

OUT OF SCOPE
Currency conversion; vendor deduplication; multi-currency totals.
```

AC1 is the whole game here: it is the check that turned "seems right" into
"is right," and it is what an eval runner (`scripts/run_eval.py`, or a
pytest) can assert without a judge.

### Common mistakes

- **Uncheckable criteria.** "The output should be high-quality" cannot
  fail, so it cannot pass — put measurable criteria in the spec and style
  preferences in the constraints table marked `should`.
- **Spec drift.** The implementation prompt and the spec disagree after an
  edit to one of them, and the model satisfies the stale one. Version the
  spec (v1.2) and paste it verbatim into the prompt — never paraphrase it.
- **Over-specification.** Specifying every field's phrasing turns the task
  into transcription; the spec should pin what must hold, and leave the how
  to the model. Constraints marked `should` are the escape valve.
