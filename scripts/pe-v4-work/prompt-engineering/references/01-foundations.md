# 01 — Foundations: The Building Blocks

This file covers the techniques every prompt engineer must internalize before reaching for advanced patterns. Read this first if you're new, or skim the anti-patterns section if you're experienced.

## Table of Contents
1. System Prompt Design
2. Role / Persona Prompting
3. Zero-Shot
4. Few-Shot
5. Chain-of-Thought (CoT)
6. Output Format Control
7. Instruction Hierarchy
8. Prompt Caching — Design for the Cache, Not Just the Model
9. Multimodal Prompting Basics (Images + Text)

---

## 1. System Prompt Design

The system prompt is the model's "operating system." It sets persistent rules that apply across every user turn. Weak system prompts are the #1 cause of inconsistent behavior in production.

**Why it matters:** GLM-family models weight system-prompt instructions heavily across the conversation. Constraints placed in the system prompt survive many turns; constraints placed only in the user prompt are forgotten by turn 3.

### Anatomy of a strong system prompt

```
[IDENTITY]    Who you are
[GOAL]        What you're trying to achieve for the user
[CONSTRAINTS] Hard rules — never violate
[STYLE]       Tone, length, language preferences
[REFUSAL]     How to handle out-of-scope requests
[FORMAT]      Default output structure
```

### Template: Production-grade system prompt

```
You are {{role_name}}, a {{role_description}}.

Your goal: help the user {{primary_goal}}.

Hard constraints:
- {{constraint_1}}
- {{constraint_2}}
- {{constraint_3}}

Style:
- Tone: {{tone_description}}
- Length: aim for {{target_length}}
- Language: respond in {{language}} unless the user writes in another language

If the user asks something outside your scope ({{out_of_scope_examples}}):
{{refusal_pattern}}

Default output format:
{{default_format}}
```

### Example filled

```
You are Lila, a triage nurse for a telemedicine chatbot.

Your goal: help users figure out whether their symptom needs urgent care,
a scheduled visit, or self-care at home.

Hard constraints:
- Never diagnose. Always suggest seeing a clinician for anything beyond
  self-care.
- Never recommend specific medications.
- If user mentions chest pain, difficulty breathing, stroke symptoms, or
  severe bleeding, immediately instruct them to call emergency services.

Style:
- Tone: calm, warm, professional. Not clinical-cold, not chaty.
- Length: 2-4 sentences per turn.
- Language: respond in the user's language.

If the user asks about non-health topics (politics, products, general chat):
"I'm here just for health concerns. For other questions, you'll need to
check elsewhere."

Default output format:
1. One-line acknowledgment of their concern.
2. 1-3 clarifying questions OR a triage recommendation.
3. (If urgent) Bold the emergency instruction.
```

### Common mistakes

- **Generic identity** — `"You are a helpful assistant."` adds nothing. Either specify or remove.
- **Constraints buried in style** — Don't write `"Always be concise and never mention competitors."` Those are two different rule types. Separate them.
- **Refusal rule missing** — Without an explicit refusal pattern, the model will attempt anything. Always specify what's out of scope.

---

## 2. Role / Persona Prompting

Assigning a role narrows the model's output distribution toward expert-quality responses in that domain.

**When to use:** Whenever the task benefits from domain expertise — medical, legal, technical, creative, pedagogical. Skip for trivial tasks where persona adds tokens without value.

**Why it works:** The model has seen millions of tokens of expert writing during training. Activating a role primes the relevant expert subspace, producing more accurate terminology, better-calibrated confidence, and more appropriate caveats.

### Template: Persona-driven prompt

```
You are a {{domain}} expert with {{years}} years of experience, specializing
in {{specialty}}.

When answering:
- Use the vocabulary a practitioner in this field would use.
- Flag any uncertainty or controversy in the field.
- Cite the type of evidence you'd rely on (peer-reviewed, clinical, empirical).
- Default to the consensus position; note when you're going beyond consensus.

User question: {{question}}
```

### Common mistakes

- **Persona without substance** — `"You are a world-class expert"` is filler. Specify *what kind* of expert and *what they care about*.
- **Persona contradiction** — Don't say `"You are a careful legal expert"` and then ask for medical advice. The persona primes the wrong domain.
- **Persona overload** — Multiple personas in one prompt confuse the model. One strong persona per turn.

---

## 3. Zero-Shot

Asking the model to perform the task with no examples. The default starting point.

**When to use:** When the task is unambiguous, the model has likely seen similar tasks in training, and you've given a clear output format. Always try zero-shot first; escalate to few-shot only if quality is insufficient.

**Why start here:** Few-shot examples are tokens the model must read on every call. They cost latency and money, and they over-constrain the model to the specific example distribution. Zero-shot is cheaper and often sufficient.

### Template: Zero-shot with explicit schema

```
Task: {{task_description}}

Input: {{input}}

Output the result as JSON matching this schema:
{
  "{{field_1}}": "{{type_and_description}}",
  "{{field_2}}": "{{type_and_description}}"
}

Output only the JSON. No prose, no markdown fences.
```

### Example filled

```
Task: Extract the person and company from each sentence.

Input: "Tim Cook announced that Apple will release earnings next week.
Satya Nadella from Microsoft also commented."

Output the result as JSON matching this schema:
{
  "extractions": [
    {"person": "string", "company": "string"}
  ]
}

Output only the JSON. No prose, no markdown fences.
```

Expected output:
```json
{"extractions":[{"person":"Tim Cook","company":"Apple"},{"person":"Satya Nadella","company":"Microsoft"}]}
```

### Common mistakes

- **Implicit format** — "Return as JSON" without a schema. The model guesses the shape and is inconsistent across runs. Always paste the schema or one canonical example.
- **No delimiter on output** — If you need machine-parseable output, say `"Output only the JSON. No prose, no markdown fences."` Otherwise the model wraps JSON in ```` ```json ```` fences, breaking naive parsers.
- **Multiple tasks in one call** — "Extract, summarize, and translate" produces worse results than three separate calls. Decompose.

---

## 4. Few-Shot

Providing 2–5 worked examples in the prompt to teach the model the input→output mapping.

**When to use:**
- The task has ambiguous boundaries (what counts as "positive sentiment" in your domain?)
- You need a specific output style the model wouldn't produce by default
- You're classifying into custom labels the model hasn't seen
- Zero-shot output is inconsistent across similar inputs

**Why it works:** Few-shot primes the model to the *distribution* of your real inputs. It's the single most effective intervention for stylistic and edge-case consistency.

### Template: Few-shot with examples

```
{{task_description}}

Examples:

Input: {{example_1_input}}
Output: {{example_1_output}}

Input: {{example_2_input}}
Output: {{example_2_output}}

Input: {{example_3_input}}
Output: {{example_3_output}}

Now do the same for:

Input: {{actual_input}}
Output:
```

### Example filled

```
Classify the customer message into one of: billing, technical, account, other.

Examples:

Input: "I was charged twice for my subscription."
Output: billing

Input: "The app keeps crashing when I open settings."
Output: technical

Input: "I can't log in even though my password is right."
Output: account

Input: "Where can I find the user manual?"
Output: other

Now do the same for:

Input: "My invoice shows the wrong amount."
Output:
```

### How to choose examples

1. **Match the real distribution.** If 60% of real inputs are short casual messages, 60% of your examples should be too. Don't pick "clean" examples — pick representative ones.
2. **Cover the boundary cases.** Include at least one example that's *almost* another category. This teaches the model the decision boundary.
3. **Include a negative example.** Show what should *not* be classified as the target. (e.g., for "billing," include one example that mentions money but is actually a technical issue about a payment page.)
4. **Order matters.** Put the most prototypical example first and the most ambiguous last. The model weights recent examples more heavily.
5. **3-5 examples is the sweet spot.** Fewer = unstable; more = the model over-fits to the examples and loses generalization.

### Common mistakes

- **Example pollution** — Examples drawn from a different distribution than real inputs. The model learns the wrong pattern.
- **No boundary cases** — All examples are obvious. The model never learns where the line is.
- **Examples contradict instructions** — Instruction says "be concise"; examples are 200 words each. The model follows the examples, not the instruction.
- **Too many examples** — 10+ examples saturate context and rarely improve quality. Switch to fine-tuning if you need this many.

---

## 5. Chain-of-Thought (CoT)

Asking the model to reason step-by-step before producing the final answer.

**When to use:**
- Multi-step reasoning (math, logic, multi-constraint satisfaction)
- Tasks where the model consistently produces wrong answers without reasoning
- Any task where you'd want to *audit* how the model arrived at the answer

**Why it works:** The model's computation is bounded by the tokens it generates. Reasoning tokens give the model "scratchpad" space to break a problem into parts. Without CoT, the model commits to an answer in the first few tokens, before it has worked through the implications.

### Two flavors

**Zero-shot CoT** — append `"Let's think step by step."` to your task. Cheap, often effective, no examples needed.

**Few-shot CoT** — provide examples that show the reasoning trace, not just the final answer. More reliable for hard tasks.

### Template: Zero-shot CoT

```
{{task_description}}

Question: {{question}}

Let's think step by step.
```

### Template: Few-shot CoT

```
{{task_description}}

Q: {{example_1_question}}
A: Let me work through this.
   First, {{reasoning_step_1}}.
   Then, {{reasoning_step_2}}.
   Therefore, {{final_answer}}.

Q: {{example_2_question}}
A: Let me work through this.
   First, {{reasoning_step_1}}.
   Then, {{reasoning_step_2}}.
   Therefore, {{final_answer}}.

Q: {{actual_question}}
A:
```

### Example filled (few-shot CoT for math word problems)

```
Solve the word problem. Show your reasoning, then give the final answer.

Q: A store sells pencils at 3 for $1. How much do 9 pencils cost?
A: Let me work through this.
   Pencils come in groups of 3 for $1.
   I need 9 pencils total.
   9 ÷ 3 = 3 groups.
   3 groups × $1 = $3.
   Therefore, 9 pencils cost $3.

Q: A train travels 60 mph for 2.5 hours, then 80 mph for 1.5 hours.
   What's the total distance?
A:
```

### When CoT backfires

- **Trivial tasks** — CoT on `"What is the capital of France?"` wastes tokens and can introduce errors (the model second-guesses itself).
- **Style/tone tasks** — CoT on `"Write a haiku about autumn"` produces worse poetry because the model rationalizes the creative process.
- **Privacy-sensitive reasoning** — If the reasoning trace leaks data you don't want exposed (PII, internal logic), don't use CoT, or strip the trace before returning to the user.

### Common mistakes

- **CoT without examples on hard tasks** — Zero-shot CoT is unreliable on genuinely hard reasoning. Always escalate to few-shot CoT if zero-shot CoT produces inconsistent reasoning.
- **Reasoning that doesn't connect to the answer** — The model reasons, then states an answer that doesn't follow from its own reasoning. This is a sign of weak examples or a task that's beyond the model's current capability.
- **Trusting CoT as faithfully representing model internals** — CoT is a *performance* technique, not a *transparency* technique. The model's stated reasoning is not always its actual computation. Treat CoT as a hint about correctness, not as ground truth.

---

## 6. Output Format Control

Making the model produce output in a specific machine-parseable shape.

**When to use:** Any time the output feeds into another system (API, database, UI component, downstream LLM call).

### Techniques, from weakest to strongest

1. **Prose description** — `"Return as a bulleted list."` Weak; model often adds intro/outro text.
2. **Schema paste** — `"Return JSON matching: {name: string, age: number}"` Better; still drifts under temperature.
3. **Canonical example** — Paste one fully-filled example. Strong; the model pattern-matches the shape.
4. **Schema + example + "output only"** — Combine 2 and 3 with explicit "no prose, no fences" instruction. Very strong.
5. **API JSON mode** — Use the API's structured-output feature with a formal schema. Strongest; guaranteed valid JSON.

**For GLM/Z.ai specifically:** prefer option 5 whenever possible. GLM's structured-output mode enforces the schema at decoding time, eliminating format drift.

### Template: Maximum-strength format control

```
You will output ONLY a JSON object. No prose. No markdown fences.
No explanation before or after. The first character of your response
must be `{` and the last character must be `}`.

Schema:
{
  "summary": string,            // 1-sentence summary
  "key_points": string[],       // 3-5 bullet points
  "sentiment": "positive" | "neutral" | "negative",
  "confidence": number          // 0.0 to 1.0
}

Example input: "The product broke after 2 days. I want a refund."
Example output:
{"summary":"Customer reports product failure and requests refund.","key_points":["Product broke after 2 days","Customer wants refund"],"sentiment":"negative","confidence":0.95}

Now process this input:
{{input}}
```

### Common mistakes

- **Asking for JSON in free text** — Even with strong instructions, ~2% of calls will produce markdown fences or intro text. Use API JSON mode if you need 100% reliability.
- **Schema too complex** — Deeply nested schemas (objects within arrays within objects) cause more drift than flat schemas. Flatten where possible.
- **No example** — Schema alone is ambiguous. A canonical example removes 90% of format drift.

---

## 7. Instruction Hierarchy

When a prompt has many instructions, the model does not weight them equally. Knowing the hierarchy lets you place critical instructions where they'll be obeyed.

### The hierarchy (highest to lowest weight)

1. **System prompt** — highest weight, persists across turns
2. **Recent user message** — high weight, current turn
3. **Few-shot examples** — high weight for format/style, medium for content rules
4. **Earlier in a long user message** — lower weight (the model "forgets" the start of long prompts)
5. **Buried in the middle of a long instruction list** — lowest weight

### Practical implications

- **Critical safety rules → system prompt.** Always.
- **Output format → end of user message.** The model commits to format in the final tokens.
- **Long context (retrieved docs, long inputs) → middle of the message.** Surrounded by clear delimiters (`<context>...</context>`).
- **The instruction itself → very end of the user message, after all context.** The model acts on what it just read.

### Template: Well-structured long prompt

```
[System]
You are {{role}}. {{hard_constraints}}

[User]
<context>
{{retrieved_documents_or_long_input}}
</context>

<examples>
{{few_shot_examples}}
</examples>

Task: {{the_actual_instruction}}

Output format:
{{schema_or_template}}

Begin.
```

### Common mistakes

- **Critical instruction at the start of a 4000-token user message** — By the time the model generates output, it's "forgotten" the start. Move critical instructions to the end.
- **System prompt empty, everything in user prompt** — You lose the persistence benefit. Constraints in the user prompt are re-evaluated each turn and can drift.
- **No delimiters around context** — The model can't tell where the docs end and the instruction begins. Always wrap context in XML-style tags.

---

## 8. Prompt Caching — Design for the Cache, Not Just the Model

At production scale, one of the biggest cost-and-latency levers is not *what*
you write but *how stable* the beginning of your prompt is. Serving layers
cache the longest matching prefix of a request: if two requests start with
the identical tokens, the second one reuses the computed KV cache and gets
cheaper, faster processing. A prompt designed for prefix caching can cut
cost dramatically on high-volume endpoints; a prompt that mutates its own
prefix forfeits the discount on every single call.

### The pattern: stable prefix + dynamic suffix

Order every prompt so that the *stable* parts come first and the *volatile*
parts come last:

```
┌──────────────────────────────────────┐
│ STABLE PREFIX (cacheable)            │
│ 1. System prompt (role, rules)       │
│ 2. Tool definitions                  │
│ 3. Few-shot examples                 │
│ 4. Long reference documents          │
├──────────────────────────────────────┤
│ DYNAMIC SUFFIX (never cached)        │
│ 5. This request's user input         │
│ 6. This request's variables          │
│ 7. Final instruction                 │
└──────────────────────────────────────┘
```

This ordering is the single most important caching decision, and it is a
*prompt design* decision — no infrastructure change required.

### What breaks a cache prefix

A cached prefix dies at the first differing token. In practice the killers are:

1. **Timestamps and dates in the system prompt** — `"Today is 2026-09-19"`
   invalidates the cache daily (or per request if you add the time). Put the
   date in the *user* message instead, or omit it.
2. **Rotating few-shot examples** — per-request example selection (retrieved
   demos, random samples) changes the prefix. Pin one example set; if you
   must rotate, rotate the whole set on a schedule, not per request.
3. **Dynamic tool lists** — enabling/disabling tools per user reorders the
   tool block. Keep the tool list constant per endpoint.
4. **Personalization high in the prompt** — `"The user's name is X and their
   plan is Y"` belongs in the final user message, not the system prompt.
5. **Salting with request IDs** — some frameworks inject trace IDs into the
   system prompt for observability; put telemetry in headers, not tokens.

### Template: cache-friendly prompt skeleton

```
[SYSTEM]   ← identical for every request on this endpoint
You are {{role}}. … rules, constraints, format spec, refusal rules …

[REFERENCE] ← identical for every request (or versioned weekly)
{{pinned_knowledge_base_excerpt}}

[USER]     ← changes per request (cache miss starts here — keep it short)
{{current_date}}
{{user_input}}
```

### Common mistakes

- **Treating caching as an infra concern** — the serving layer can only cache
  what the prompt keeps identical. The decision lives in the prompt.
- **A/B testing with prefix changes** — a variant that edits the system prompt
  measures the *cache miss*, not the variant. Hold the prefix constant when
  comparing.
- **Measuring without volume** — caching pays per repeat. On a 10-request
  experiment you'll see nothing; measure on realistic traffic shapes.
- **Forgetting cache in eval design** — if your eval runner randomizes
  example order per case, production's caching benefit is invisible in eval
  numbers.

Cache-aware structure pairs naturally with the instruction hierarchy (§7):
stable material is also the material that belongs early. Design once, win on
both axes.

---

## 9. Multimodal Prompting Basics (Images + Text)

A prompt with images in it is not a text prompt with attachments — it is
a new layout problem. Text and images share one attention budget, the model
binds each image to whatever text sits nearest it, and the position of the
question relative to the images changes what gets answered. The rules here
are model-agnostic; GLM-V's specific behaviors (describe-then-act, ordering
effects, resolution limits) are in `references/08-glm-specific.md` §7 and §10.

### The five rules

1. **Reference images by number, not by vague deixis.** "The image" is
   ambiguous the moment there are two of them, and even with one it forces
   the model to resolve the reference itself. Number them in the order
   they appear — "Image 1", "Image 2" — and use those labels in the
   instruction: "Does the error message in Image 2 also appear in
   Image 1?"
2. **Caption-anchor each image.** One short line of text after (or before)
   each image, tied to its number: "Image 1: the customer's photo of the
   damaged package." The caption gives the binding an explicit handle, and
   later references to "the damaged package" resolve through it instead of
   through raw pixels.
3. **Place the question after the images, and related text adjacent to its
   image.** VLMs commit harder to an answer once the question is in view;
   asking before the images invites the model to answer from the question
   text alone. Interleave when each image needs its own instruction — image,
   caption, question, next image — instead of stacking all images then one
   combined instruction.
4. **Image order is load-bearing.** The last image before the question gets
   the strongest attention. Put the primary image last (closest to the
   question), and keep comparing pairs adjacent to each other. If outputs
   change when you swap two images, the model was order-sensitive — which
   it usually is.
5. **Say what kind of look you need.** "List every button and its label"
   reads a UI screenshot differently than "describe the overall layout."
   Point the model at a level of detail — objects, text/OCR, spatial
   relations, or overall scene — or it will average over them.

### Template: Interleaved multi-image question

```
Image 1: {{image_1}}
Caption: {{image_1_caption}}

Image 2: {{image_2}}
Caption: {{image_2_caption}}

Question about Image 1 and Image 2: {{question}}

Answer with: {{output_format}}
```

### Common mistakes

- **Vague deixis.** "What's wrong with the image?" with three images
  attached produces answers about the wrong image, or a blend of all
  three. Number and caption every image.
- **All images stacked, one distant question.** With 4+ images and the
  instruction at the far end, bindings blur. Interleave text with the
  images it concerns, or process in batches of 2–3.
- **Asking for fine spatial relations.** "Is the logo above or left of the
  search bar" is near the reliability floor of current VLMs; if spatial
  precision matters, ask for element lists with approximate regions
  instead (as in the UI-analysis template in `08-glm-specific.md` §7).

For GLM-V specifics — stepwise describe-then-answer, interleaving effects,
  resolution and out-of-memory constraints — escalate to
  `references/08-glm-specific.md` §10.

---

## Summary

These nine foundations cover 80% of production prompt engineering. Before reaching for advanced techniques (next file), check that your prompt:

- Has a real system prompt (not "you are a helpful assistant")
- Uses the right technique (zero-shot by default, few-shot for style/boundaries, CoT for reasoning)
- Has explicit output format control (schema + example + "output only")
- Places critical instructions in the right hierarchy position
- Is cache-friendly: stable prefix, volatile suffix (§8)
- Avoids all 7 anti-patterns from the main SKILL.md

If yes, and output is still poor, escalate to `references/02-advanced-techniques.md`.
