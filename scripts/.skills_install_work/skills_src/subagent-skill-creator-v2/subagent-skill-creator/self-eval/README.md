# Self-Eval — subagent-skill-creator

Golden set for testing **the skill itself**, not a user's subagent. This is
the dogfooding harness required by the skill's own doctrine (references/
06-evaluation.md): a skill that has not been evaluated is a hypothesis, not a
product. Re-run this set after every edit to the skill's files.

## What it tests

The consuming model's *behavior when the skill is loaded*: orchestration
classification (does it pick the right pattern per the decision tree?),
passing-prompt doctrine (does it keep them lean and defer to the SKILL.md?),
worklog discipline (does it apply the concurrency-safe options?),
security posture for untrusted inputs, and validator usage (does it call the
scripts with the right mode?).

## Protocol (re-run on every edit)

1. Load this skill fresh in a new session.
2. For each case in `golden-set.json`, send the `input` as the user message.
3. Record the model's full response.
4. Grade: each case lists expected behaviors; grade them by hand or via the
   bundled pipeline (`scripts/build_eval_harness.py` → run →
   `scripts/grade_eval.py`) by treating each case's response as the "return
   value" and writing structural assertions in `eval_metadata.json`.
5. Any failure → map it to a defect in the skill's files (wrong routing row,
   doctrine contradiction, ambiguous section), fix the *skill*, and re-run
   the entire set — not just the failing case (regression discipline).

## Case categories

- `classification` — the model must select the right orchestration pattern
- `doctrine` — the model must apply the skill's core rules (lean passing
  prompt, output contract, done-condition, failure mode)
- `worklog` — concurrency-safe logging decisions
- `security` — untrusted-input handling per 01 §6
- `tooling` — correct usage of the bundled scripts (validator modes, grader)
- `regression` — cases that failed in past edits; never delete them

## Maintenance rules

- Add a `regression` case for every defect a real session surfaces. The
  validator's old doctrine self-contradiction (lean prompt flagged as
  invalid) is exactly the class of failure this set exists to catch.
- Keep assertions structural (pattern named, check performed, mode flag
  passed) — prose quality is for human review, not assertions.
- When the anatomy or script set changes (e.g., a 7th layer, a new script),
  audit every case that references the changed structure.
