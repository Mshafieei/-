# Changelog — subagent-skill-creator

## 2.0 — 2026-09-19 (post-audit upgrade)

Applied the improvement roadmap (R1-R5, R9-R12, R15-R18) from the deep audit
of the two uploaded skills. Baseline completeness was ~85%; this release
repairs every verifiable defect the audit found and closes the missing-piece
gaps.

### Fixed — critical
- **Validator doctrine self-contradiction (R1)** —
  `scripts/validate_subagent_prompt.py` now has `--mode skill|passing-prompt`
  (with auto-detect). The skill's own "Good" lean passing prompt example —
  previously flagged with 3 errors + 2 warnings — now passes cleanly:
  done-condition / output-contract / failure-mode / role-boundary / tool-list
  checks are SKILL-level and skipped for passing prompts; a new Task-ID check
  runs in their place. Exit codes aligned with the docstring (0 clean,
  1 warnings, 2 errors / strict, 3 IO).
- **Linter false positives (R2)** — matches inside quotation marks or fenced
  code blocks are skipped (documentation quoting a bad example is not a
  violation). Escape hatch: `--no-skip-quoted`. Self-linting this skill's own
  SKILL.md now reports zero implicit-context errors (previously 2).
- **Dangling tooling references (R3)** — the generated eval-harness README no
  longer instructs users to run `python -m scripts.aggregate_benchmark` (which
  only worked from inside a separate package) or an unbundled eval-viewer. The
  entire eval workflow is now self-contained; see Added below.

### Fixed — minor
- **Stale "5-layer" labels (R4)** — SKILL.md routing row and both occurrences
  in `references/02-prompt-architecture.md` updated to the six-layer anatomy.
- **Double H1 in generated template (R5)** —
  `generate_skeleton.py`'s passing-prompt template now has exactly one H1;
  the instruction line is an italic note; placeholder braces render
  consistently as `{{double}}`.

### Added
- **Document skeleton types (R11)** — `generate_skeleton.py` supports
  `--type pdf`, `--type xlsx`, and `--type pptx` in addition to research /
  coding / document (docx) / generic, matching the domain playbooks.
- **Bundled eval pipeline (R15)** — three new scripts make the documented
  workflow runnable anywhere: `scripts/grade_eval.py` (assertion runner:
  regex, contains/not_contains, file_exists, file_nonempty, regex_count,
  bullet_count, json_valid — writes grading.json), `scripts/
  aggregate_benchmark.py` (benchmark.json/md with the with_skill vs
  without_skill delta), and `scripts/generate_review.py` (standalone HTML
  eval viewer, no server). `references/06-evaluation.md` and the generated
  README now reference only bundled tooling.
- **Subagent security section (R10)** — `references/01-subagent-fundamentals.md`
  §6: the five rules for subagents consuming untrusted artifacts (untrusted
  data declaration, instruction/data channel separation, tool list as
  perimeter, structural validation, report-don't-act injection handling),
  cross-linked to prompt-engineering's security file.
- **Honest worklog concurrency guidance (R16)** —
  `references/04-handoff-and-context.md` now presents three ranked options
  (fragment files merged by the parent > platform locking > read-modify-write),
  states plainly that read-modify-write is not atomic and can lose an entry
  under true concurrency, and adds the choosing rule. Layer-6 template and
  the skeleton generator updated to match.
- **Approval gates & retry policy (R17)** —
  `references/03-orchestration-patterns.md` §8: human-approval gate placement
  by irreversibility (pre-execution / pre-synthesis / pre-commit), what to
  show at a gate, the four-move parent retry policy keyed to failure reason,
  and the escalation policy with the 30% fan-out failure rule.
- **Mutual cross-references (R12)** — SKILL.md and
  `references/01-subagent-fundamentals.md` now point to the sibling
  **prompt-engineering** skill (architecture vs wording division of labor);
  security cross-link included.
- **Self-eval golden set (R18)** — new `self-eval/` directory with an 11-case
  dogfooding set, including regression cases for both historical defects
  (validator doctrine contradiction, dangling aggregation reference) and the
  re-run protocol.

### Changed
- **07/08 deduplication (R9)** — the research, coding, and document template
  bodies no longer appear twice: `references/07-domain-playbooks.md` keeps the
  design decisions, anatomy, and failure modes (413 → 188 lines), and points
  to `references/08-templates.md` for the copy-paste bodies. Divergence risk
  between the two files is eliminated.

### Compatibility
- All existing reference file names are unchanged; the anatomy remains
  six layers; the STATUS/FILE/TL;DR return contract is untouched. Validator
  defaults: auto-detect mode preserves old behavior on SKILL.md files while
  fixing the lean-prompt case.
