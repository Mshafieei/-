# Self-Eval — prompt-engineering

Golden set for testing **the skill itself**, not a user prompt. This is the
dogfooding harness required by the skill-creator doctrine: a skill that has
not been evaluated is a hypothesis, not a product. Re-run this set after every
edit to the skill's files.

## What it tests

The consuming model's *behavior when the skill is loaded*: routing decisions
(does it read the right reference file?), technique selection (does it pick
the right technique per the decision tree?), GLM-specific decisions (thinking
mode on/off, JSON mode, caching, multimodal structure), context-engineering
decisions (budgeting, lost-in-the-middle reordering), sandbox-fullstack
decisions (environment contracts, detached processes, verify-don't-claim
acceptance gates for coding agents — v4.0), and refusal of
anti-patterns.

## Protocol (re-run on every edit)

1. Load this skill fresh in a new session.
2. For each case in `golden-set.json`, send the `input` as the user message.
3. Record the model's full response as `self-eval/outputs/<case_id>.txt`
   (or assemble a JSON map of case_id -> response and pass it to
   `scripts/run_eval.py --eval-set self-eval/golden-set.json --outputs <outputs-map>.json`).
4. Grade with the bundled runner; `llm_judge` cases get a judged verdict file
   (judge criteria are in each case).
5. Any failure → map it to a defect in the skill's files (wrong routing row,
   missing technique entry, ambiguous wording), fix the *skill*, and re-run
   the whole set — not just the failing case (regression discipline, see
   `references/06-evaluation-iteration.md` §5).

## Case categories

- `routing` — the model must open the right reference file(s) before drafting
- `technique_selection` — the model must name and apply the right technique
- `glm_specific` — thinking-mode policy, JSON mode, caching, multimodal structure
- `context_engineering` — context budgeting, lost-in-the-middle, reordering (v3.0)
- `sandbox_fullstack_prompts` — environment contracts, process lifetime,
  request topology, and definition-of-done gates for agents that build and
  run web apps in a constrained runtime (v4.0, references/10)
- `anti_pattern_refusal` — the model must push back on the listed anti-pattern
- `regression` — cases that failed in past edits; never delete them

## Maintenance rules

- Add a `regression` case for every defect a real session surfaces.
- Review the set whenever a reference file is added or renumbered — routing
  assertions reference file names and must track reality.
- Keep assertions structural (file names mentioned, technique named, decision
  made) — do not assert on prose quality; that is what `llm_judge` cases are
  for, with explicit criteria.
