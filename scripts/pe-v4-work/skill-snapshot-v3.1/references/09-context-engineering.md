# 09 — Context Engineering

Prompt engineering asks "what do I say to the model?" Context engineering
asks "what does the model see when I say it?" The context window is a
fixed-size workspace that everything competes for — instructions, examples,
retrieved documents, conversation history, tool results, and the output the
model is about to generate. As prompts grew from hundreds of tokens to
hundreds of thousands, the limiting factor stopped being wording and became
allocation: what enters, in what order, for how long, and what gets evicted.

This file is the v3.0 centerpiece. The five techniques here operate on the
context itself rather than on the instruction: **budgeting** what enters,
**just-in-time retrieval** deciding when it enters, **ordering** deciding
where it sits, **compaction** deciding when it leaves, and **freshness
monitoring** deciding whether it is still working. They build on
`01-foundations.md` §7 (instruction hierarchy) and §8 (cache structure);
RAG framing lives in `03-rag-and-tools.md` §1–2, agent memory in
`04-agent-design.md` §3, GLM long-context pitfalls in `08-glm-specific.md` §9.

---

# Template: Context Window Budget

## When to use

Treat the window as a budget the moment any single component — usually
retrieved context or conversation history — exceeds roughly 10% of the
window, or when you catch yourself asking "will this even fit?" The point
is not the arithmetic; it is the forced ranking: writing the budget makes
you decide what the request can live without, before the model silently
decides for you by ignoring the overflow. Overflow never degrades
gracefully — it truncates or dilutes attention until adherence fails.

## Template

```
[CONTEXT BUDGET — {{model_name}}, {{window_tokens}} token window,
 output cap {{max_output_tokens}}]

Block                  Content                           Target %      Actual
role_and_instructions  {{system_prompt}}                 5–10%         {{n_role}}
few_shot_examples      {{examples}}                      10–20%        {{n_examples}}
retrieved_context      {{chunks_docs_history}}           50–70%        {{n_context}}
task_and_output_spec   {{task_and_schema}}               10–15%        {{n_task}}
reserve_for_output     (leave free; do not fill)         ≥10%          {{n_reserve}}
total input: {{n_total}} (must be ≤ {{window_tokens}} − {{max_output_tokens}})

Rebalance order when over budget:
1. retrieved_context     — retrieve fewer, better chunks (5 great > 20 mediocre)
2. few_shot_examples     — cut to the minimum effective set (usually 2)
3. role_and_instructions — merge overlapping rules; keep hard constraints
Never cut: task_and_output_spec, reserve_for_output.
```

## Example filled

```
[CONTEXT BUDGET — GLM-4.6, 200K window, output cap 2000]

Block                  Content                            Target %      Actual
role_and_instructions  support-bot system prompt           5–10%         1.4K
few_shot_examples      3 grounded-refusal demos            10–20%        2.2K
retrieved_context      help-center chunks, top-20 retrieved 50–70%         96K
task_and_output_spec   question + citation format           10–15%        0.8K
reserve_for_output     (leave free)                         ≥10%          2.0K
total input: 102.4K (limit 198K)
```

The table exposes 96K of retrieved context behind a 1.4K system prompt,
15 of its 20 chunks padding the middle. Rebalancing rule 1 fires: re-rank,
keep the 5 chunks above threshold, drop the rest — 94K tokens cheaper.

## Common mistakes

- **Budgeting input but forgetting output.** The window is shared by input
  and generated tokens: a 200K input against a 200K window leaves zero room
  to answer. Subtract `max_output_tokens` from capacity first.
- **Filling the reserve.** The ≥10% "reserve" row is for drift — growing
  conversations, oversized tool returns. Teams that spend it on more
  chunks get prompts that pass on Monday and overflow on Thursday.
- **Rebalancing instructions first.** Cutting the system prompt before the
  retrieved context is backwards — instructions are the smallest block and
  the highest-leverage one. Reduce noise before reducing signal.

---

# Template: Just-in-Time Retrieval Directive

## When to use

Knowledge enters a context exactly two ways: pre-loaded (all of it sits
in the prompt before generation starts) or just-in-time (each step
retrieves only what the next decision needs). Pre-load when the corpus is
small (fits the examples-and-context budget with room to spare), stable
over weeks (it then caches — `01-foundations.md` §8), and needed by every
request. Go just-in-time when the corpus is large, when per-request needs
are narrow (each question touches two SKUs out of 40,000), or when the
next retrieval depends on what the model just learned. Pre-loading a big
corpus floods attention and buries instructions; pure JIT without a
directive makes the model answer from memory instead of retrieving,
because retrieving is work and answering is fast.

## Template

```
You do NOT have the full {{knowledge_source}} in your context, and you do
not know its contents in advance. Work strictly in this order:

1. RECOGNIZE: Before attempting an answer, decide whether the question
   needs {{knowledge_source}} facts not yet retrieved. If yes, retrieve
   before reasoning — do not answer from general knowledge and "check
   later".
2. PLAN THE QUERY: Formulate 1–3 specific retrieval queries for exactly
   the records, chunks, or API lookups you need. Prefer narrow queries
   (one entity, one attribute) over broad ones.
3. RETRIEVE: call {{retrieval_tool}} with each query. One query per call.
4. EVALUATE: read what returned. If it answers the need, proceed. If it
   is clearly irrelevant, discard it — do not let dead results occupy the
   context — and reformulate once. A second failure: report what you
   tried and ask the user.
5. ANSWER from retrieved material plus explicit reasoning only. Cite each
   retrieved item as [{{id_field}}]; if you could not retrieve a needed
   fact, say so plainly instead of filling the gap from memory.
```

## Example filled

```
You do NOT have the full product catalog in your context, and you do not
know its contents in advance. Work strictly in this order:

1. RECOGNIZE: does the question need catalog facts not yet retrieved? If
   yes, retrieve before reasoning — never answer from memory and "check
   later".
2. PLAN THE QUERY: formulate 1–3 narrow queries (one SKU, one attribute).
3. RETRIEVE: call search_catalog with each query. One query per call.
4. EVALUATE: discard clearly irrelevant results — do not let dead results
   occupy the context — reformulate once; second failure: report and ask.
5. ANSWER from retrieved material only. Cite each item as [sku]; if a
   needed fact could not be retrieved, say so plainly.

User: Is the espresso machine bundle compatible with the 220V grinder,
and can I get both before Friday?
```

The compatibility question forces retrieval 1 (the bundle's contents)
before retrieval 2 (the grinder's voltage) — the dependency pre-loading
cannot exploit. Whole-corpus questions ("list all bundles under $50")
degrade into many calls — the signal to switch back to a cached slice.

## Common mistakes

- **Pre-loading "because it's more reliable."** Front-loading 80% of the
  window to avoid one retrieval call makes every attention-based failure
  in this file more likely, and pays the token cost on requests that never
  needed that knowledge.
- **No discard rule.** Without step 4's "discard irrelevant results," dead
  retrievals accumulate across the loop — JIT only stays cheap if each step
  evicts what it did not use.
- **Broad queries.** "Search for grinders" returns twenty near-duplicates
  where "grinder model G472 voltage" returns one right row; most JIT
  implementations fail on query granularity, not retrieval itself.

---

# Template: Bookended Context with Trebuchet Ordering

## When to use

Models attend unevenly across a long context: content at the start and the
end is used well, content in the middle is used poorly — the
lost-in-the-middle effect. It becomes worth engineering against when the
prompt carries more than roughly 8k tokens of context material (retrieved
chunks, long documents, tool dumps); below that, the simpler
instruction-hierarchy placement (`01-foundations.md` §7) is enough. It is
already biting when the model cites the first and last documents far more
than middle ones, or misses mid-context facts it finds when those same
facts are moved to the top. Two moves, applied together: put critical
instructions at the start AND re-state them at the end (bookending), and
place the best retrieved chunks at the edges of the context block, the
weakest in the middle (trebuchet ordering).

## Template

```
[SYSTEM]
{{role_and_hard_constraints}}

[USER]
<constraint_recap>
{{critical_constraints_restated}}
</constraint_recap>

<context>
{{chunk_rank_1}}
{{chunk_rank_3}}
{{chunk_rank_5}}
{{chunk_rank_4}}
{{chunk_rank_2}}
</context>

Task: {{task}}

Output format:
{{schema_or_template}}

Before answering, re-check against: {{critical_constraints_repeated_again}}
Begin.
```

Placement rule for the retrieval layer: rank all chunks by relevance,
place rank 1 first, rank 2 last, then fold inward — rank 3 second, rank 4
second-to-last — until the worst chunks meet in the middle. The hard
constraints open the user turn; the trebuchet block puts the best hits at
the edges and the weakest in the middle; the task, output spec, and final
constraint re-statement close the turn, where they carry the most weight.

## Example filled

```
[SYSTEM]
You are a policy analyst. Answer only from the provided context.
Cite every factual claim as [doc_id]. If the context is silent, say so.

[USER]
<constraint_recap>
Cite as [doc_id]. No outside knowledge. Silent context → say so.
</constraint_recap>

<context>
[doc_7] 2026 refund policy: full refund within 30 days (rank 1, first)
[doc_2] 2026 regional exceptions overview (rank 3)
[doc_11] 2024 legacy policy archive excerpt (rank 5 — weakest, middle)
[doc_4] 2026 payment-method matrix (rank 4)
[doc_9] 2026 refund escalation rules (rank 2, last)
</context>

Task: Can a customer who paid by bank transfer on 2026-11-01 get a
refund on 2026-11-20, and who approves it?

Output format:
ANSWER: <one sentence>
BASIS: <doc_ids used, one line each>

Before answering, re-check against: cite as [doc_id]; no outside
knowledge; silent context → say so.
Begin.
```

With naive insertion order, doc_9 (escalation rules) lands mid-context and
the "who approves it" half of the question goes unanswered. Ordering only
changes placement and costs nothing but a sort — the retriever already
produced the ranking.

## Common mistakes

- **Ordering chunks by score top-down and calling it done.** Descending
  order puts the second-best material in the dead middle. The fold pattern —
  best first, second-best last, folding inward — is the whole trick; a
  plain sort re-creates the problem one slot over.
- **Bookending only at the start.** Re-stating constraints at the very end,
  after the output spec, is the half most teams skip and the half that
  matters most — instructions placed at the end survive longest. One line
  is enough; the recap does not need the full constraint list.
- **Applying it to short prompts.** Under ~8k tokens of context, ordering
  ceremony adds maintenance cost without measurable gain. Escalate only on
  evidence: cite-skew or mid-context misses in the eval set.

---

# Template: Conversation Compaction

## When to use

Long conversations fill the window by default: every turn stays, nothing
leaves, and by turn 40 the exchange is paying tokens for pleasantries, dead
branches, and superseded decisions. Compaction — summarizing the
conversation into a state snapshot and evicting the raw turns — belongs in
any session past a fixed trigger: a token threshold (a third of the
window), a turn count (every 20–30 turns), or a phase boundary (after
"research" ends and "writing" begins). Naive trimming throws away
decisions along with noise, and the model re-litigates settled questions;
compaction keeps the decisions and evicts the transcript.

## Template

```
You are compacting a conversation between {{participant_description}}.
Produce a state summary that a fresh model session could use to continue
this work seamlessly. Everything not listed below is discarded.

Capture, in this order:

1. TASK — the original goal, in the user's own words if under 40 words;
   paraphrase only if longer.
2. DECISIONS — every choice made so far, one line each: WHAT was decided
   + one-phrase rationale. Mark decisions later reversed as [reversed].
3. CONSTRAINTS — rules still in force (style, format, safety, budget,
   deadlines).
4. OPEN QUESTIONS — unresolved items requiring the user's input, with the
   current best answer if one exists.
5. ARTIFACTS — files, code, or documents produced so far, with paths and
   one-line status each.
6. STATE — what step the work is on right now, and the literal next action.

Discard entirely: greetings, thanks, restatements of already-answered
questions, and abandoned approaches — except one line per abandoned
approach recording what was tried and why it was dropped.

Output as structured markdown using exactly the six headings above.
```

Feed the summary to the next session as the opening user turn, with the
original system prompt unchanged — compaction never touches the system
prompt, which keeps persistent rules from being compacted away. The 10–15%
few-shot slot in the context budget is usually the right size for the output;
a summary that outgrows it is real state worth surfacing to the user instead
of compressing.

## Example filled

Compaction prompt (header as in the template, `participant_description`
= "a developer and a coding assistant on a Python migration script"), its
output for a 60-turn session:

```
## TASK
Migrate migrate_old.py from requests+bs4 to httpx+selectolax, keeping the
CLI interface identical.

## DECISIONS
- Use selectolax over lxml — install size [reversed: reverted, CI conflict]
- Keep the --dry-run flag even though unused — audit team depends on it

## CONSTRAINTS
- Python 3.9 only (server fleet); no behavior changes in --dry-run output

## OPEN QUESTIONS
- Retry policy on 429s: leaning exponential backoff, 3 tries — unconfirmed

## ARTIFACTS
- migrate_new.py — compiles, 12/18 endpoints migrated, untested
- test_migrate.py — red on 6 endpoint tests

## STATE
Migrating endpoint 13 of 18 (pagination params). Next: finish the loop,
then run the endpoint test file.
```

## Common mistakes

- **Compacting the system prompt with the conversation.** The system prompt
  holds persistent rules and survives on purpose; rolling it into the summary
  replaces hard constraints with a paraphrase of them — the format-drift
  and refusal-drift bug seen after "memory cleanup" in long sessions.
- **Summarizing without the DECISIONS and OPEN QUESTIONS headings.** Free
  summaries preserve topics and tone — the cheapest things to re-derive —
  and silently drop decisions and pending questions, the two things the
  next session cannot recover.
- **Compacting mid-procedure.** Evicting turns while the model is halfway
  through a numbered procedure severs the thread it is executing, and
  re-summarizing every turn produces a degrading copy of a copy. Compact at
  phase boundaries, to a snapshot at intervals — never mid-step.

---

# Template: Freshness Re-Anchor

## When to use

Context rot is quality degradation that comes from context volume itself:
attention dilutes as the window fills, and stale turns keep influencing
behavior long after their content stopped mattering. The decay signals
appear without any code or prompt change: format rules start slipping
(citations drift, output grows), the model re-answers questions it already
answered, contradicts its own earlier output, or hedges more. Correlate
failures against context length: a task that performed fine at 20k tokens
and fails at 90k is a context problem — no prompt patch fixes it. The
re-anchor pattern injects the live task state at the end of the current
turn, where attention is strongest, so the model acts on refreshed state
rather than archaeology. When re-anchoring stops holding quality up, the
next move is a hard reset: compact (template above) and start fresh from
the snapshot.

## Template

```
[RE-ANCHOR — current state, authoritative over any earlier turns]

Task: {{task_statement}}
Decisions in force: {{decisions}}
Active constraints: {{constraints}}
Facts established: {{facts_with_ids}}
Already completed in this session (do not redo): {{completed_items}}
Current step: {{current_step}}
Next action: {{next_action}}

Answer the user's latest message below in light of this state, not in
light of the full history. If history and this block conflict, this block
wins.

User's latest message: {{latest_user_message}}
```

Re-inject on a cadence (every {{n_turns}} turns), on any decay signal, or
at every phase boundary — whichever fires first. For agent loops, the
re-anchor pairs with the goal re-injection rule in `04-agent-design.md` §7
(goal drift) — same medicine, broader state.

## Example filled

```
[RE-ANCHOR — current state, authoritative over any earlier turns]

Task: Draft the Q4 pricing memo for the two new tiers.
Decisions in force: names "Scale" and "Enterprise"; no grandfathering
clause; legal reviews section 3 before send.
Active constraints: ≤600 words; US spelling; no markdown tables (the
email client renders them as text).
Facts established: Scale = $499/mo, 25 seats; Enterprise = custom.
Already completed (do not redo): executive summary; tier-name
brainstorm (settled — stop revisiting).
Current step: drafting section 3 (termination terms).
Next action: finish section 3, then legal checklist.

Answer the user's latest message below in light of this state, not in
light of the full history. If history and this block conflicts, this block
wins.

User's latest message: "Actually make the intro punchier."
```

Without the re-anchor, 90k tokens of tier-name brainstorming bleed into the
edit request and the model re-opens the settled naming question; with it,
"punchier intro" is one surgical revision against pinned state — and the
negative instruction ("do not redo") stops re-doing completed work.

## Common mistakes

- **Treating re-anchoring as a system-prompt edit.** The re-anchor must sit
  at the end of the current turn to benefit from end-of-context attention;
  patching it into the system prompt buries it exactly where rot is worst.
- **Anchoring without the conflict rule, or without updating the block.**
  On long histories, old turns outweigh a fresh block unless "this block
  wins" is stated — and a block copied from turn 30 and re-sent at turn 60
  pins stale facts with extra authority. It is a snapshot, not a mantra.
- **Never escalating to reset.** If decay signals persist despite
  re-anchoring, the window is simply too full. Stop re-anchoring and
  compact instead — anchoring stretches a session's useful life, it does
  not cancel the rot.
