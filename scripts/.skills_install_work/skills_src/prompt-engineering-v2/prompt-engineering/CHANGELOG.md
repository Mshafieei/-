# Changelog — prompt-engineering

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
