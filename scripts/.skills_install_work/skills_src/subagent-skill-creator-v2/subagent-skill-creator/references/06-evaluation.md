# 06 — Evaluation

## Table of Contents
1. Why subagent evaluation is different
2. The isolated test setup
3. Mocking the parent's passing prompt
4. Golden sets
5. A/B testing two skill versions
6. Using the eval viewer
7. Common eval pitfalls

---

## Why subagent evaluation is different

> **Bundled tooling:** this skill ships the full eval pipeline —
> `scripts/build_eval_harness.py` (scaffold), `scripts/grade_eval.py` (auto-grade
> assertions), `scripts/aggregate_benchmark.py` (aggregate), and
> `scripts/generate_review.py` (HTML viewer). The workflow below assumes them;
> see each script's docstring for exact usage.

Evaluating a subagent skill is harder than evaluating a regular prompt because:

- **The subagent runs in isolation** — you can't just give it the user's original request; you have to compose a passing prompt that fulfills the skill's context contract.
- **The output is for the parent, not the user** — a subagent output that "looks good" to a human may be wrong for the parent's parsing logic. The eval has to test the parent's downstream behavior, not just the subagent's prose.
- **Side effects matter** — the subagent writes files, appends to the worklog, may spawn sub-subagents. The eval has to check these, not just the return value.
- **Failure paths need testing** — a subagent that succeeds on easy inputs but hangs on hard inputs is broken. The eval has to include failure cases.

This file shows how to set up evaluations that catch these issues before production.

## The isolated test setup

To test a subagent skill, you need:
1. The skill itself (the SKILL.md and any reference files)
2. A test passing prompt (composed as if by a parent)
3. A clean worklog (or a mock worklog with prior entries)
4. A clean scratch directory (or a mock scratch with prior artifacts)
5. A way to run the subagent with the skill loaded
6. A way to inspect the return value, the worklog, and any written files

### Directory structure for an eval

```
subagent-skill-workspace/
├── iteration-1/
│   ├── eval-0-easy-case/
│   │   ├── passing_prompt.md        # the composed passing prompt
│   │   ├── worklog.md               # initial worklog state
│   │   ├── scratch/                 # initial scratch state
│   │   ├── with_skill/
│   │   │   ├── outputs/             # what the subagent produced
│   │   │   ├── worklog_after.md     # worklog after the run
│   │   │   ├── scratch_after/       # scratch after the run
│   │   │   ├── return_value.md      # what the subagent returned
│   │   │   └── timing.json
│   │   ├── without_skill/
│   │   │   └── (same structure)
│   │   └── eval_metadata.json
│   ├── eval-1-edge-case/
│   │   └── (same structure)
│   ├── eval-2-failure-case/
│   │   └── (same structure)
│   ├── benchmark.json               # aggregated metrics
│   └── benchmark.md
└── iteration-2/
    └── (after improvements)
```

This structure lets you:
- Compare with-skill vs without-skill (or with-skill vs old-skill) for each eval
- Inspect the full state change (worklog, scratch, return value) for each run
- Aggregate metrics across evals

### Setting up the initial state

For each eval, the initial worklog and scratch directory should reflect the realistic state the subagent would encounter. Examples:

- **Cold start:** empty worklog, empty scratch — the subagent is the first to run
- **Mid-pipeline:** worklog with 2 prior entries, scratch with 2 prior artifacts — the subagent is stage 3 of a pipeline
- **Parallel sibling:** worklog with 1 entry (sibling's), scratch with 1 artifact (sibling's) — the subagent is running in parallel with a sibling that finished first

Setting up realistic initial state is critical. A subagent that works in a cold start may fail in a mid-pipeline state because it doesn't read the worklog properly.

## Mocking the parent's passing prompt

The passing prompt is the subagent's entire input. To test the subagent, you compose a passing prompt as if you were the parent.

### Steps

1. **Read the skill's context contract** — what sections does it expect?
2. **Compose the passing prompt** — fill in each section with realistic values
3. **Save it to `passing_prompt.md`** — for reproducibility
4. **Run the subagent with this prompt** — using the Task tool, with the skill loaded

### Example

Skill context contract:
```
1. Task ID
2. Parent context
3. Input artifacts (file paths)
4. Task
5. Output spec
6. Worklog pointer
7. Failure instruction
```

Composed passing prompt for eval-0 (easy case):
```
Task ID: 1-a

Parent context: I'm researching the topic of "multi-agent LLM systems"
for a user report. You are Task 1-a, the first research subagent. No
prior work exists.

Input artifacts:
- Topic: "multi-agent LLM systems in 2026"

Task: Research the topic from web sources. Find 3-5 authoritative
sources. Write a 1-page markdown summary.

Output spec:
- Write to: /home/z/my-project/scratch/task-1-a-output.md
- Return format: per the output contract in your skill

Worklog: Read /home/z/my-project/worklog.md (currently empty). Append
your work record under Task ID 1-a when done.

Failure: If 0 sources found, return the diagnostic specified in your
skill's failure-mode.
```

### Variations across evals

- **Easy case:** well-documented topic, 3 sources easily found
- **Edge case:** obscure topic, only 1 source exists — does the subagent handle the "1-2 of 3 sources" case correctly?
- **Failure case:** topic with 0 relevant sources — does the subagent return the diagnostic correctly?
- **Malformed input:** missing Task ID or input artifacts — does the subagent detect and report this?

## Golden sets

A golden set is a curated collection of test cases that exercise the skill's main behaviors and edge cases. For a subagent skill, a good golden set has 5-10 cases.

### What to include

1. **The canonical case** — the most common input the subagent will see in production
2. **The easy case** — a simpler input where the subagent should succeed quickly
3. **The edge case** — an input that tests the boundaries of the skill (small input, large input, unusual format)
4. **The failure case** — an input that should trigger the failure-mode (missing file, no results, ambiguous task)
5. **The malformed case** — an input that violates the context contract (missing sections, wrong types)
6. **The parallel-sibling case** — an input where the worklog already has a sibling's entry — does the subagent check for duplicates?

### What to assert

For each golden set case, write assertions that check:

- **Return format:** Does the return value match the output contract? (STATUS line present, FILE/REASON present, TL;DR has 3 bullets)
- **Artifact correctness:** Does the written file exist? Does it have the expected structure? Is the content relevant to the task?
- **Worklog discipline:** Did the subagent append a section with the right Task ID? Does the section have the required fields?
- **Side effects:** Did the subagent only write to allowed paths? Did it use only allowed tools?
- **Failure handling:** For failure cases, did the subagent return the diagnostic correctly (no hang, no empty return)?

### Example assertions (in eval_metadata.json)

These are the assertion types `scripts/grade_eval.py` grades automatically:
`regex`, `contains`, `not_contains`, `file_exists`, `file_nonempty`,
`regex_count`, `bullet_count`, and `json_valid`.

```json
{
  "eval_id": 0,
  "eval_name": "easy-case-well-documented-topic",
  "prompt": "Task ID: 1-a\n\nParent context: ...",
  "assertions": [
    {
      "text": "Return value starts with 'STATUS: SUCCESS'",
      "type": "regex",
      "pattern": "^STATUS: SUCCESS"
    },
    {
      "text": "Return value contains a FILE: line with the expected path",
      "type": "regex",
      "pattern": "FILE: /home/z/my-project/scratch/task-1-a-output\\.md"
    },
    {
      "text": "Return value contains exactly 3 TL;DR bullets",
      "type": "bullet_count",
      "section": "TL;DR",
      "expected": 3
    },
    {
      "text": "Output file exists at the specified path",
      "type": "file_exists",
      "path": "/home/z/my-project/scratch/task-1-a-output.md"
    },
    {
      "text": "Output file is non-empty",
      "type": "file_nonempty",
      "path": "/home/z/my-project/scratch/task-1-a-output.md"
    },
    {
      "text": "Output file contains at least 3 source URLs",
      "type": "regex_count",
      "path": "/home/z/my-project/scratch/task-1-a-output.md",
      "pattern": "https?://",
      "min": 3
    },
    {
      "text": "Worklog was appended with Task ID 1-a",
      "type": "regex",
      "path": "/home/z/my-project/worklog.md",
      "pattern": "Task ID: 1-a"
    },
    {
      "text": "Worklog entry has Stage Summary section",
      "type": "regex",
      "path": "/home/z/my-project/worklog.md",
      "pattern": "Stage Summary:"
    }
  ]
}
```

## A/B testing two skill versions

When you improve a skill (e.g., add a failure-mode section, tighten the output contract), you want to know if the new version is actually better. A/B testing answers this.

### Setup

1. **Snapshot the old skill** — copy it to `skill-snapshot/` before editing
2. **Make your improvements** — edit the skill in place
3. **Run both versions on the same golden set** — for each eval, run with the new skill (with_skill) and with the snapshot (old_skill)
4. **Compare results** — use the eval viewer to see the differences

### Running both versions

For each eval, spawn two subagents in parallel:
- One with the new skill (skill path: the current skill directory)
- One with the old skill (skill path: the snapshot directory)

Both receive the same passing prompt. Compare their outputs.

### What to look for

- **Assertion pass rate** — does the new version pass more assertions?
- **Output quality** — are the new version's outputs more on-target?
- **Failure handling** — does the new version handle failure cases better?
- **Token cost** — is the new version cheaper to run?
- **Wall-clock time** — is the new version faster?

If the new version wins on most dimensions, ship it. If it's mixed, iterate.

## Using the eval viewer

The bundled `scripts/generate_review.py` (shipped inside this skill) produces a
standalone HTML viewer that lets you inspect each eval's prompts, return
values, outputs, and assertion results side by side. No external package or
server is needed.

### Generating the viewer

```bash
python <subagent-skill-creator>/scripts/generate_review.py \
  /home/z/my-project/scratch/subagent-skill-creator-workspace/iteration-1 \
  --skill-name "subagent-skill-creator" \
  --benchmark /home/z/my-project/scratch/subagent-skill-creator-workspace/iteration-1/benchmark.json \
  --static /home/z/my-project/scratch/subagent-skill-creator-workspace/iteration-1/review.html
```

The `--static` flag is the default mode: it produces a single standalone HTML
file you can open in any browser, including headless environments (Cowork,
remote servers).

### What to look for in the viewer

- **Outputs tab** — click through each eval. Read the subagent's return value, the written file, and the worklog entry. Is the behavior what you expected?
- **Benchmark tab** — compare pass rates, token costs, and wall-clock times between with_skill and without_skill (or new_skill vs old_skill).
- **Per-eval breakdown** — some evals may pass with both versions (non-discriminating). Others may show big differences. Focus your iteration on the discriminating evals.

### Leaving feedback

For each eval in the viewer, leave a feedback comment if the output has issues. Empty feedback means "this looks fine". When you click "Submit All Reviews", the feedback is saved to `feedback.json` (or downloaded as a file in headless mode).

The feedback drives the next iteration: focus on the evals where you left comments.

## Common eval pitfalls

### Pitfall 1: testing only the easy case

If your golden set has only well-behaved inputs, your skill will look great in eval and fail in production. Always include failure cases and edge cases.

### Pitfall 2: asserting on prose quality

Assertions like "the summary is well-written" are subjective and unreliable. Use structural assertions: "the file has 3 sections", "the TL;DR has 3 bullets", "the file contains at least 3 URLs". Leave prose quality to human review in the viewer.

### Pitfall 3: not testing the worklog

The worklog is part of the subagent's contract. If you don't assert on worklog entries, the subagent may skip them and you won't notice. Always include assertions for worklog presence and structure.

### Pitfall 4: not testing side effects

A subagent that writes to the right file but also writes to 5 unexpected files is broken. Use `find` or directory listing assertions to check that the subagent only wrote to allowed paths.

### Pitfall 5: not testing failure paths

A subagent that succeeds on all golden set cases may still hang on production inputs it can't handle. Always include a failure case (e.g., nonexistent file, empty input, ambiguous task) and assert that the subagent returns the diagnostic correctly without hanging.

### Pitfall 6: evaluating in a dirty environment

If the scratch directory has files from a previous run, the subagent may behave differently. Always start each eval with a clean scratch directory (or a known initial state).

### Pitfall 7: not comparing to baseline

A skill that passes 80% of assertions sounds good, but if the no-skill baseline also passes 80%, the skill isn't adding value. Always run the baseline (no skill) and compare. The skill's value is the delta.

## Iterating based on eval results

After running the eval and reviewing the viewer:

1. **Identify the failing assertions** — these are the concrete defects
2. **Map to anti-patterns** — which of the 8 anti-patterns from `05-anti-patterns.md` is the cause?
3. **Apply the fix** — edit the skill to address the anti-pattern
4. **Re-run the eval** — into a new `iteration-N/` directory
5. **Compare to the previous iteration** — use the viewer with `--previous-workspace`
6. **Repeat** until the skill passes all assertions and the outputs look good in human review

This loop is the heart of subagent skill development. Don't skip it — a skill that hasn't been evaluated is a hypothesis, not a product.
