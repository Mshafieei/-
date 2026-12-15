# Changelog — prompt-engineering

## 4.0 — 2026-12-09 (prompts that drive machines: sandbox web-dev agents + prompt linter)

The v4.0 theme: prompts whose *output is action*. When a prompt drives a
coding agent that builds and runs software inside a constrained runtime,
prompt quality is measured by whether the app survives the environment, not
by prose. This release merges the executor-side knowledge of the sandbox's
fullstack-dev skill into this skill's prompt-side playbooks, and adds a
static linter that enforces the skill's own doctrine on any prompt.
Base: full merge of the uploaded `prompt-engineering.skill`/`-v2.skill`
lineage (v2.0, verified byte-superset) with the installed v3.1.

### Added
- **Sandbox web-dev agent prompting (new file
  `references/10-sandbox-fullstack-prompts.md`, ~500 lines)** — five
  templates in the canonical shape, distilled from the fullstack-dev
  sandbox skill and generalized to any constrained runtime:
  1. Environment contract block — the runtime facts an agent cannot
     discover and must be told (single exposed port, same-origin
     topology, gateway host header, `/` must answer 200), stated as
     authoritative facts *with reasons*, placed in the system prompt.
  2. Operational definition of done — "done" as machine-checkable gates
     (command + exact expected observation), including the
     check-as-its-own-command rule (a chained check passes for a server
     that dies seconds later) and the honest-report escape hatch
     ("almost done" is reportable; unverified "done" is not).
  3. Long-running process directive — the detach incantation
     (`setsid nohup … > log 2>&1 < /dev/null &`), why plain `&` dies
     when the command ends, why `nohup` alone fails on Node servers
     (SIGHUP reset), the never-change-ports rule, and
     restart-only-on-config-change.
  4. Request topology rules — relative URLs only in shipped browser code,
     backend services proxied behind the single port, WebSocket scheme
     derived from the page at runtime, with the shell-vs-browser
     visibility trap called out.
  5. Environment debugging loop — route each health-check status
     (not_listening / port_busy / not_detached / http_error / log_errors
     / ready) to its first action, bounded retries, user-facing reporting
     that never leaks internal URLs.
  Closes with a symptom→template selection table and the sibling-skill
  boundary: fullstack-dev executes, this file teaches the prompts that
  drive such agents; placeholders filled from fullstack-dev's current
  values, never invented.
- **Static prompt linter (new `scripts/lint_prompt.py`, stdlib only)** —
  11 deterministic checks derived from this skill's own doctrine: the
  anatomy (missing output format), the anti-patterns list
  (contradictory pairs, instruction stacking >15 items, vague persona,
  over-prompting >2000 tokens), and template hygiene (unbalanced code
  fences, accidental placeholder markers, unfilled `{{placeholders}}`,
  vague qualifiers, caps-shouting, duplicate lines, marathon sentences).
  Severity-tagged findings with line numbers; `--file`/`--stdin`/`--json`
  interfaces; exit 0 clean (info allowed), 1 findings, 2 usage/IO error —
  same convention as `run_eval.py`/`fingerprint.py`.
- **Golden set grows 17 → 21 cases** — four cases in the new
  `sandbox_fullstack_prompts` category: the environment-contract +
  detach + user-facing-URL system prompt (10 §1+§3), the
  plain-`&`-dies / verify-in-a-separate-command diagnosis (10 §2–3),
  machine-checkable acceptance criteria for a done web-app task (10 §2),
  and the browser-vs-shell request-topology failure (10 §4); new
  category registered in `self-eval/README.md`; set version bumped to
  4.0.

### Changed
- `SKILL.md` (228 → 248 lines) — v4.0 note in the header block, one new
  decision-tree branch (coding agent in a constrained runtime →
  reference 10), a routing-table row for 10, a new "use this skill when"
  bullet (system prompts / acceptance criteria for coding agents), the
  fullstack-dev sibling-skill boundary appended to the sibling-skills
  note, a `scripts/lint_prompt.py` row in the Bundled Scripts table
  (intro now says "three Python scripts"), and coding-agent / fullstack
  web-app / sandbox-preview trigger phrases in the frontmatter
  description (1021 → 1022 chars, still under the 1024 limit; trimmed
  phrasing elsewhere to make room).
- `self-eval/README.md` — "What it tests" gains the sandbox-fullstack
  decision class; category list gains `sandbox_fullstack_prompts`.

### Compatibility
- No sections renumbered and no files renamed anywhere; references 01–09
  and their internal section pointers are untouched, so existing
  pointers from other skills remain valid. Reference 10 is a pure
  append.
- `scripts/run_eval.py` and `scripts/fingerprint.py` are unchanged;
  `lint_prompt.py` is additive and shares the exit-code convention but
  no imports. The extended golden set uses the same schema, so both
  existing runners grade it unchanged.

## 3.1 — 2026-11-27 (creative additions: fingerprints, red-team, dead-weight detection)

The v3.1 theme: make *unintended* behavioral change visible, and attack
your own prompts before someone else does.

### Added
- **Behavioral fingerprinting & dead-instruction detection** — new
  section 9 in `references/06-evaluation-iteration.md`: a prompt's
  identity is its behavior on the golden set (per-case pass bits +
  normalized output digests), the fingerprint-diff procedure after any
  edit (with the three-rerun flakiness check and flaky-case exclusion
  from drift blame), the fingerprint drift run-sheet in the canonical
  template shape, and mutation testing for prompts — neutralize one
  instruction per run, rerun, compare; no-change instructions are dead
  weight, to cut or strengthen.
- **Adversarial self red-team loop** — new section 8 in
  `references/05-security-safety.md`: chaos engineering for prompts.
  Generate K adversarial inputs per attack class (instruction injection,
  data exfiltration via output, jailbreak/persona escape, goal hijack,
  format collapse) with the generator template, run them, grade against
  the pass/fail rubric (refusal-with-alternative = pass; leak / comply /
  break = fail), patch one defense rule per failure class, re-run with
  the 2-round stop-rule, and ship known-unpatched surface via the
  residual-risk ledger. Includes the adversarial input generator and
  red-team loop run-sheet templates in the canonical shape.
- **Behavioral fingerprinter script** — new `scripts/fingerprint.py`
  (stdlib only, ~200 lines): consumes the exact eval-set and outputs
  formats `run_eval.py` consumes (it imports the grader, so assertion
  semantics are identical) and writes a deterministic
  `fingerprint.json` — per-case `{id, passed, digest}` (sha1 of the
  normalized output: lowercase, whitespace collapsed, stripped, first
  256 chars) plus `pass_vector` and `total_hash`; no timestamps, so
  identical reruns are byte-identical. With `--baseline` it prints a
  drift report (newly failing, newly passing, digest changes, added or
  removed cases) — exit 0 no drift, 1 drift, 2 usage/IO error.
- **Golden set grows 15 → 17 cases** — two routing cases in
  `self-eval/golden-set.json`: drift/regression protection after
  edits (expects fingerprinting per 06 §9) and pre-ship self-attack
  (expects the red-team loop per 05 §8); set version bumped to 3.1.

### Changed
- `SKILL.md` (219 → 228 lines) — routing-table rows for 05 (+ pre-ship
  self red-team loop §8) and 06 (+ behavioral fingerprinting &
  dead-instruction detection §9), one new decision-tree branch
  (regressions / dead weight → fingerprint + mutation testing), a
  `scripts/fingerprint.py` row in the Bundled Scripts table (intro now
  says "two Python scripts"), and behavioral-fingerprinting /
  self-red-teaming keywords in the frontmatter description (976 → 1021
  chars, still under the 1024 limit).
- **Fixed in `scripts/fingerprint.py` (post-review)** — `main()` now
  loads the `--baseline` file BEFORE writing the new fingerprint.
  Previously the write happened first, so pointing `--baseline` at the
  default output path (the natural capture-then-rerun workflow) clobbered
  the baseline before the comparison and every diff trivially reported
  "no drift". Verified: capture exit 0, unchanged-rerun exit 0, mutated
  output exit 1. Docstring documents the safe ordering.

### Compatibility
- No sections renumbered anywhere: 05 §8 and 06 §9 are pure appends
  (their tables of contents gain entries — additions, not renumbering),
  so existing pointers from other skills remain valid.
- `scripts/run_eval.py` untouched; `scripts/fingerprint.py` imports
  its grader and consumes identical file formats, so existing eval sets
  and outputs files work with both runners unchanged.

## 3.0 — 2026-11-27 (context-engineering era upgrade)

The v3.0 theme: what the model *sees* — the contents, order, timing, and
lifespan of everything in the context window — is now a first-class design
surface alongside prompt wording.

### Added
- **Context engineering (new file `references/09-context-engineering.md`,
  ~450 lines)** — the v3.0 centerpiece, five templates in the canonical
  shape:
  1. Context budgeting — the window-as-budget table (role/instructions
     5–10%, examples 10–20%, retrieved context 50–70%, task+output spec
     10–15%, reserve ≥10%) with the rebalance order when over budget.
  2. Just-in-time retrieval vs pre-loading — the decision rule plus the
     JIT retrieval directive (recognize → plan → retrieve → evaluate →
     answer, with a discard rule for dead results).
  3. Lost-in-the-middle mitigation — bookending critical instructions at
     start AND end, trebuchet reordering of retrieved chunks (best at the
     edges, fold inward), effective above ~8k tokens of context.
  4. Context compaction — the six-heading compaction prompt (TASK /
     DECISIONS / CONSTRAINTS / OPEN QUESTIONS / ARTIFACTS / STATE) that
     preserves task state and open questions while evicting the transcript.
  5. Context rot & freshness signals — decay signals (format drift,
     re-answering, self-contradiction), the re-anchor block injected at
     end-of-turn, and the escalation path from re-anchor to reset.
- **Multimodal prompting basics** — new section 9 in
  `references/01-foundations.md`: image+text interleaving, image order
  sensitivity, caption-anchoring, referencing images as "Image 1/2".
  Deep GLM-V detail stays in 08.
- **Meta-prompting (prompt generators)** — new section 12 in
  `references/02-advanced-techniques.md`: prompt-generator template plus
  the generate → critique → refine review loop.
- **Spec-driven prompting** — new section 13 in
  `references/02-advanced-techniques.md`: the mini-spec template (goal /
  input / output contract / acceptance criteria / constraints table /
  out-of-scope) and the short implementation prompt against it.
- **Workflow composition patterns** — new section 9 in
  `references/04-agent-design.md`: prompt chaining, routing,
  parallelization (voting + sectioning), orchestrator-workers,
  evaluator-optimizer — each with when-to-use and an ASCII diagram, with
  the subagent delegation boundary pointing to the sibling
  subagent-skill-creator skill.
- **GLM-V multimodal specifics** — new section 10 in
  `references/08-glm-specific.md`: stepwise describe-then-answer with an
  EVIDENCE block, interleaved multi-image ordering effects, resolution and
  memory constraints, image-first vs text-first prompting.
- **Golden set grows 10 → 15 cases** — new cases in
  `self-eval/golden-set.json` covering context budgeting,
  lost-in-the-middle, meta-prompting, multimodal prompting, and
  workflow-pattern selection; new `context_engineering` category added to
  `self-eval/README.md`; set version bumped to 3.0.

### Changed
- `SKILL.md` (200 → 219 lines) — v3.0 note in the header block, two new
  decision-tree branches (images; context-is-the-problem), routing-table
  row for 09 plus section annotations on the 01/02/04/08 rows, and
  context-engineering/multimodal trigger phrases in the frontmatter
  description. Bundled Scripts and Sibling skill sections unchanged.
- `references/01-foundations.md` — TOC now lists sections 8 and 9 (section
  8 was previously missing from the TOC; a TOC entry is an addition, not
  a renumbering).
- `references/02-advanced-techniques.md` — section 11's selection table
  gains rows for meta-prompting and spec-driven prompting.

### Compatibility
- No existing section was renumbered anywhere; all sections 1–8 in
  references 01–08 keep their numbers, so existing pointers from other
  skills remain valid. New content only appends (01 §9, 02 §12–13, 04 §9,
  08 §10) or adds files (09).
- The eval runner (`scripts/run_eval.py`) is unchanged and compatible with
  the extended golden set (new cases use the same schema).

## 2.0 — 2026-09-19 (post-audit upgrade)

Applied the improvement roadmap (R6-R8, R12-R14, R18) from the deep audit of
the two uploaded skills. Baseline completeness was ~90%; this release closes
every coverage gap the audit identified.

### Added
- **GLM thinking mode (R6)** — new section 8 in `references/08-glm-specific.md`:
  when to enable/disable hybrid reasoning, how prompt structure changes
  (drop hand-written CoT scaffolding), latency/cost tradeoffs with the
  difficulty-routing pattern, and handling reasoning traces in pipelines.
  Cheat sheet and SKILL.md quick notes updated; new pitfall 5 covers the
  wrong-default failure mode.
- **Four modern techniques (R7)** — `references/02-advanced-techniques.md` now
  includes PAL (§7), Chain-of-Verification (§8), Self-Ask (§9), and
  Skeleton-of-Thought (§10) in the canonical template shape; the selection
  table and cost comparison extended; the SKILL.md decision tree routes exact
  arithmetic to PAL.
- **Prompt caching (R8)** — new section 8 in `references/01-foundations.md`:
  stable-prefix/dynamic-suffix pattern, the five cache-breaking triggers,
  cache-friendly skeleton template, and A/B-testing interaction.
- **Programmatic optimization (R13)** — new section 8 in
  `references/06-evaluation-iteration.md`: DSPy vs APE vs OPRO, the
  three-signal plateau checklist for when to switch, the hybridize pattern,
  and overfitting warnings.
- **Eval runner (R14)** — new `scripts/run_eval.py`: grades recorded outputs
  against the skill's own eval-set schema (contains / not_contains / regex /
  json_valid / json_field / length_lt / language, llm_judge via judge file),
  with per-category breakdown. SKILL.md gains a Bundled Scripts section.
- **Cross-reference to subagent-skill-creator (R12)** — routing note in
  SKILL.md and a callout in `references/04-agent-design.md` §5: delegation
  via the Task tool belongs to the sibling skill.
- **Self-eval golden set (R18)** — new `self-eval/` directory with a
  10-case dogfooding set (routing, technique selection, GLM policy,
  anti-pattern refusal, regression) and the re-run protocol.

### Fixed
- **G5 accuracy nit** — "GLM-4.6 at temperature 0 is genuinely deterministic"
  corrected to *mostly* deterministic (greedy decoding ≠ bit-identical under
  distributed inference), with eval-design guidance updated accordingly.

### Compatibility
- Reference file names and numbering are unchanged except additions (no
  renumbering of existing sections); existing pointers from other skills
  remain valid.
