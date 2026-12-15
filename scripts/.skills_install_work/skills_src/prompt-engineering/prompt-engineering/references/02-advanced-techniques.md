# 02 — Advanced Techniques

Use these when the foundations file isn't enough. Each technique has a real cost (tokens, latency, complexity) — escalate deliberately, not by default.

## Table of Contents
1. Self-Consistency
2. Tree-of-Thought (ToT)
3. ReAct (Reason + Act)
4. Reflexion (Self-Reflection Loop)
5. Plan-and-Execute
6. Least-to-Most Decomposition
7. Choosing Between Advanced Techniques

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

## 7. Choosing Between Advanced Techniques

| If your task is… | Use |
|---|---|
| Hard reasoning with one right answer, model is inconsistent | Self-Consistency |
| Hard reasoning with multiple right approaches, need exploration | Tree-of-Thought |
| Needs external tools, next step depends on tool result | ReAct |
| First attempt is close but not right, can verify success | Reflexion |
| Multi-step with dependencies, want to review strategy upfront | Plan-and-Execute |
| Difficulty scales with constraints, can decompose progressively | Least-to-Most |

### Cost comparison (rough)

| Technique | Token cost vs. baseline | Latency cost |
|---|---|---|
| CoT | 1.2× | 1.1× |
| Self-Consistency (N=5) | 6× | 1× (parallel) or 5× (serial) |
| Tree-of-Thought (full) | 10–20× | 10–20× |
| ReAct | 3–10× (depends on loop count) | 3–10× |
| Reflexion (3 iterations) | 3× | 3× |
| Plan-and-Execute | 2× plan + N× execution | 2× + N× |

### When to stop escalating

If you've tried CoT + Self-Consistency + few-shot examples and the model still can't do the task reliably, the issue is probably *the model*, not the prompt. Options:
- Use a more capable model (GLM-4.6 > GLM-4.5 > smaller models)
- Fine-tune on task-specific data
- Decompose into smaller sub-tasks that the model *can* do
- Add a deterministic post-processing step (regex extraction, validation, retry)

Don't keep stacking techniques hoping more is better. There's a ceiling per model per task, and beyond that ceiling, more prompting is wasted effort.
