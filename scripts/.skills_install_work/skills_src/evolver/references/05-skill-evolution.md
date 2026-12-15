# Reference 05 — Skill Package Evolution

> Companion to `SKILL.md`. This document extends the 4-stage evolution pipeline
> (debug → upgrade → unique → learn) to **skill packages**, not just Python code.
> A skill package is the unit of composition in the 7-skill ecosystem and is
> composed of: `SKILL.md`, `references/*.md`, `scripts/*.py`, and `self-eval/`.

## Table of Contents

1. [Scope and Philosophy](#1-scope-and-philosophy)
2. [SKILL.md Improvement Protocol](#2-skillmd-improvement-protocol)
3. [Reference File Enhancement](#3-reference-file-enhancement)
4. [Script Optimization](#4-script-optimization)
5. [Self-Eval Enhancement](#5-self-eval-enhancement)
6. [The Skill Versioning System](#6-the-skill-versioning-system)
7. [The 20-Point Skill Audit Checklist](#7-the-20-point-skill-audit-checklist)
8. [End-to-End Worked Example](#8-end-to-end-worked-example)
9. [Cross-References](#9-cross-references)

---

## 1. Scope and Philosophy

Evolver treats a skill package as a first-class artifact. A skill is not a
single file — it is a structured directory with semantics:

```
my_skill/
├── SKILL.md            # Manifest, routing, anti-patterns
├── references/         # Long-form documentation
│   ├── 01-methodology.md
│   ├── 02-advanced.md
│   └── ...
├── scripts/            # Executable code (Python CLI)
│   ├── my_skill.py
│   └── helper.py
└── self-eval/          # Test harness + README protocol
    ├── README.md
    ├── test_basic.py
    └── test_edge.py
```

When evolver runs on a skill package, it evolves **all four layers** in a
single coordinated pass. The novelty of the evolved version is computed across
all layers, not just code. The key principle is:

> *A skill is a knowledge artifact. Code is one expression of that knowledge.
> Improving the skill means improving every layer — manifest, prose, code, and
> tests — so that the next agent that loads this skill behaves better than the
> previous one.*

This is in contrast to a pure code-evolution run, where only `.py` files are
in scope. The skill-evolution mode is triggered when the input is a directory
containing `SKILL.md` at the root.

---

## 2. SKILL.md Improvement Protocol

`SKILL.md` is the manifest and routing entry point. Evolver applies a
deterministic sequence of improvements to it.

### 2.1 Better Description (Specific Trigger Keywords)

The YAML front-matter `description` field is the primary routing signal for
agents. Vague descriptions cause missed triggers. Evolver improves the
description by:

1. **Extracting current trigger phrases** from the existing description.
2. **Querying the evolution log** for the set of trigger phrases that have
   already been used (to avoid repetition and enforce uniqueness).
3. **Generating 3–5 new trigger phrases** that are more specific.
4. **Appending a "Use this skill whenever…" clause** that enumerates concrete
   user utterances.

**Before:**

```yaml
description: >-
  Debugs and upgrades trading code. Use this skill when the user wants to
  improve their code.
```

**After (evolved):**

```yaml
description: >-
  Debugs and upgrades trading code. Detects look-ahead bias, NaN propagation,
  division-by-zero, and off-by-one errors in strategies, indicators, and risk
  managers. Use this skill whenever the user says: "debug my strategy",
  "fix this indicator", "why is my bot throwing NaN", "improve performance",
  "refactor this trading code", or "make my code better" — even when the
  request is vague. Produces an evolution report with bug severity, before/after
  diff, and next-step suggestions.
```

The evolved description is both **more specific** (it names concrete failure
modes) and **more triggerable** (it lists exact user utterances).

### 2.2 Clearer Routing Table

The routing table in `SKILL.md` maps user intent to reference files. Evolver
improves it by:

- Verifying every referenced file exists (broken-link check).
- Adding a "Why" column that explains when each reference is the right choice.
- Sorting rows by frequency of use (most-used first), inferred from the
  evolution log.
- Adding cross-reference links between related references.

**Before:**

| When the user wants… | Read this |
|---|---|
| Debug | `references/01-debug-methodology.md` |

**After:**

| When the user wants… | Read this | Why |
|---|---|---|
| Debug a strategy that throws NaN | `references/01-debug-methodology.md` | Canonical bug taxonomy |
| Optimize a slow indicator | `references/02-upgrade-methodology.md` | Vectorization patterns |
| Verify a skill is unique | `references/03-uniqueness-engine.md` | Novelty scoring |
| Audit a skill package | this file, §7 | 20-point checklist |

### 2.3 More Specific Anti-Patterns

Generic anti-patterns (e.g., "don't write bad code") are useless. Evolver
rewrites them as **refusable contracts** — each one names the precise
anti-pattern, the failure mode it prevents, and the refusal message evolver
will emit when triggered.

**Template:**

```
N. **"<anti-pattern>"** — Refuse.
   Failure mode: <what goes wrong if this is allowed>
   Refusal message: "<exact text evolver will emit>"
```

**Example evolved entry:**

```
3. **"Evolve without saving to memory"** — Refuse.
   Failure mode: Pattern learning is disabled; subsequent runs repeat work
   and cannot enforce uniqueness.
   Refusal message: "Refusing: memory write is mandatory. Add --no-memory
   to override (not recommended)."
```

### 2.4 Update Bundled Scripts Table

The bundled-scripts table is frequently out of date after evolution — scripts
are renamed, new helpers are added, and CLI flags change. Evolver:

1. Lists the actual contents of `scripts/`.
2. For each script, introspects the `argparse` definitions and extracts the
   `--help` text.
3. Rewrites the table with the current canonical interface.

**Evolved table:**

| Script | Purpose | Input | Output | Key Flags |
|---|---|---|---|---|
| `scripts/evolver.py` | Run 4-stage pipeline | file or dir | evolved file + report | `--json`, `--dry-run`, `--no-memory` |
| `scripts/debug_engine.py` | Detect and fix bugs | `.py` file | patched file | `--severity`, `--json` |
| `scripts/uniqueness_generator.py` | Generate unique naming | `.py` file | renamed file | `--novelty-target`, `--json` |

---

## 3. Reference File Enhancement

Reference files are the long-form knowledge layer. Evolver applies six
enhancements, in order:

### 3.1 Deeper Content (More Examples, More Code)

Every claim in a reference file should be backed by at least one code example.
Evolver scans each `.md` file for prose paragraphs that contain a code-able
concept without an accompanying code block and **injects** one.

**Heuristic:** if a paragraph contains a verb from the set
`{compute, generate, parse, detect, validate, optimize, refactor}` and no
fenced code block follows within 5 lines, an example is generated.

**Before (prose only):**

> The debug engine detects look-ahead bias by scanning for array accesses
> that read the current bar during signal generation.

**After (prose + code):**

> The debug engine detects look-ahead bias by scanning for array accesses
> that read the current bar during signal generation.
>
> ```python
> # Look-ahead bias pattern (current bar used for current-bar decision)
> if close[0] > close[-1]:           # BUG: close[0] is the current bar
>     signal = "BUY"
>
> # Corrected: use prior bar for current-bar decision
> if close[-1] > close[-2]:          # OK: prior bars only
>     signal = "BUY"
> ```

### 3.2 Better Cross-References Between Files

References are often written in isolation. Evolver adds bidirectional
cross-references so that an agent reading `01-debug-methodology.md` is aware
of related material in `05-skill-evolution.md` and `07-ecosystem-integration.md`.

**Injection format:**

```markdown
> **See also:** `references/05-skill-evolution.md` §4 (Script Optimization)
> for how the debug engine is itself evolved.
```

### 3.3 Add Table of Contents if Missing

If a reference file has more than 200 lines and no `## Table of Contents`
section, evolver generates one and inserts it at the top. Each entry is a
markdown anchor link to the corresponding `## N. Title` heading.

```markdown
## Table of Contents

1. [Scope and Philosophy](#1-scope-and-philosophy)
2. [SKILL.md Improvement Protocol](#2-skillmd-improvement-protocol)
3. [Reference File Enhancement](#3-reference-file-enhancement)
...
```

### 3.4 Improve Readability

Readability is improved by:

- Breaking paragraphs longer than 6 lines.
- Converting prose lists into markdown bullet lists.
- Adding bold emphasis to the first occurrence of each key term.
- Inserting horizontal rules (`---`) between major sections.
- Replacing passive voice with active voice where the agent is the subject.

### 3.5 Vocabulary Normalization

A skill should use a consistent vocabulary. Evolver scans for synonyms of
key terms and collapses them to a canonical form. For example, if both
"strategy" and "trading rule" appear, the more specific one ("strategy") is
kept throughout.

### 3.6 Quantification

Vague quantifiers ("faster", "better", "many") are replaced with measured
values from the evolution log whenever available.

**Before:** "Vectorization makes the indicator faster."

**After:** "Vectorization reduces runtime from 142 ms to 38 ms per 10k bars
(−73%, measured on BTCUSDT 1m, 2024-01 to 2024-09)."

---

## 4. Script Optimization

Scripts in `scripts/` are executable Python. Evolver applies the full
code-evolution pipeline to them, plus three skill-specific enhancements.

### 4.1 Faster Execution (Profile and Optimize)

Evolver runs `cProfile` on the script against a representative input and
identifies the top-5 hotspots. For each hotspot, one of the following
optimizations is applied:

| Hotspot type | Optimization |
|---|---|
| Python `for`-loop over DataFrame | Vectorize with `.ewm()`, `.rolling()`, or `.shift()` |
| Repeated `pd.read_csv()` of same file | Cache with `functools.lru_cache` |
| Repeated `dict` lookup in tight loop | Convert to `pd.Series` for O(1) access |
| `apply(func)` over rows | Refactor to vectorized numpy |
| List append in loop | Preallocate with `np.empty` |

**Profiling template:**

```python
import cProfile, pstats, io
from pstats import SortKey

def profile_run(script_path: str, input_path: str) -> str:
    """Profile a script and return the top-5 hotspot report."""
    pr = cProfile.Profile()
    pr.enable()
    # ... invoke script with input_path ...
    pr.disable()
    s = io.StringIO()
    ps = pstats.Stats(pr, stream=s).sort_stats(SortKey.CUMULATIVE)
    ps.print_stats(5)
    return s.getvalue()
```

### 4.2 Better Error Handling

Bare `except:` clauses and silent `pass` are replaced with structured
exception handlers that emit actionable messages.

**Before:**

```python
try:
    data = pd.read_csv(path)
except:
    pass
```

**After:**

```python
try:
    data = pd.read_csv(path)
except FileNotFoundError as exc:
    raise SystemExit(
        f"[evolver] Input file not found: {path}. "
        f"Verify the path or run with --input <path>."
    ) from exc
except pd.errors.EmptyDataError as exc:
    raise SystemExit(
        f"[evolver] Input file is empty: {path}. "
        f"Check that the source produced output."
    ) from exc
except pd.errors.ParserError as exc:
    raise SystemExit(
        f"[evolver] CSV parse error in {path}: {exc}. "
        f"Inspect the file near the reported row."
    ) from exc
```

### 4.3 Cleaner CLI (argparse with Help Text)

Every script exposes a consistent CLI. Evolver enforces the following:

- A `--json` flag for machine-readable output.
- A `--dry-run` flag that prints the plan without applying changes.
- A `--verbose` flag for debug-level logging.
- Per-argument `help=` text that follows the pattern
  `"<noun> <verb> <object> (default: <value>)"`.

**Canonical argparse block:**

```python
import argparse

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="evolver",
        description="Continuous improvement engine for code and skills.",
    )
    p.add_argument("input", help="File or directory to evolve")
    p.add_argument("--json", action="store_true",
                   help="Emit report as JSON (default: markdown)")
    p.add_argument("--dry-run", action="store_true",
                   help="Print plan without writing changes (default: False)")
    p.add_argument("--no-memory", action="store_true",
                   help="Skip evolution-log write (default: False)")
    p.add_argument("--novelty-target", type=float, default=0.8,
                   help="Minimum novelty score; retry if below (default: 0.8)")
    p.add_argument("--verbose", action="store_true",
                   help="Emit debug-level logs (default: False)")
    return p
```

### 4.4 Add `--json` Output Flag

The `--json` flag emits the evolution report as a JSON document conforming to
the schema in `references/06-evolution-report.md` §8. This is required for
programmatic integration with `trade-master`, `backtest-forge`, and
`ai-trade-brain`.

```python
def emit_report(report: dict, as_json: bool) -> None:
    if as_json:
        sys.stdout.write(json.dumps(report, indent=2, default=str))
    else:
        sys.stdout.write(render_markdown_report(report))
```

---

## 5. Self-Eval Enhancement

The `self-eval/` directory contains the test harness and a `README.md`
describing the protocol. Evolver evolves both.

### 5.1 Add More Test Cases (Edge Cases)

For each public function in `scripts/`, evolver ensures the test suite covers
at minimum:

| Case type | Example input | Expected behavior |
|---|---|---|
| Empty input | `pd.DataFrame()` | Return empty; no exception |
| Single row | `pd.DataFrame({"close": [100.0]})` | Return single row; no exception |
| All-NaN column | `pd.Series([np.nan]*100)` | Propagate NaN; no exception |
| Extreme values | `pd.Series([1e-12, 1e12])` | No overflow; no exception |
| Duplicate index | `pd.Series([1, 2, 2, 3])` | Either deduplicate or raise with message |
| Mixed dtype | `pd.Series([1.0, "x", 2.0])` | Raise with actionable message |

If a case is missing, evolver generates a test using `pytest`:

```python
def test_compute_rsi_empty_input():
    """Edge: empty DataFrame must not raise."""
    df = pd.DataFrame()
    result = compute_rsi(df, period=14)
    assert result.empty, "Empty input should return empty output"

def test_compute_rsi_single_row():
    """Edge: single-row DataFrame must not raise."""
    df = pd.DataFrame({"close": [100.0]})
    result = compute_rsi(df, period=14)
    assert len(result) == 1, "Single-row input should return single row"

def test_compute_rsi_all_nan():
    """Edge: all-NaN close must propagate NaN, not raise."""
    df = pd.DataFrame({"close": [np.nan] * 100})
    result = compute_rsi(df, period=14)
    assert result["rsi"].isna().all(), "All-NaN input should return all-NaN"
```

### 5.2 Better Assertions (More Specific Criteria)

Vague assertions (`assert result is not None`) are replaced with specific,
measurable assertions:

```python
# WEAK
assert result is not None

# STRONG
assert isinstance(result, pd.DataFrame)
assert set(result.columns) == {"timestamp", "rsi"}
assert result["rsi"].between(0, 100).all(), "RSI must be bounded in [0, 100]"
assert not result["rsi"].isna().any(), "RSI must not contain NaN for valid input"
assert len(result) == len(input_df), "Output length must match input length"
```

### 5.3 Update README Protocol

The `self-eval/README.md` describes how to run the tests. Evolver updates it
to reflect the current test inventory, required dependencies, and expected
runtime. The canonical structure is:

```markdown
# Self-Evaluation Protocol

## Inventory
- test_basic.py    — 12 tests, ~0.4 s
- test_edge.py     — 8 tests,  ~0.6 s
- test_perf.py     — 3 tests,  ~2.1 s

## How to run
    pytest self-eval/ -v --tb=short

## Pass criteria
- All tests in test_basic.py must pass.
- All tests in test_edge.py must pass.
- Performance tests must complete within 1.5× the baseline time.

## Adding a test
1. Identify the function under test.
2. Pick a case type from the edge-case table.
3. Write the test with a docstring naming the case.
4. Run `pytest self-eval/ -k <test_name> -v`.
```

---

## 6. The Skill Versioning System

Evolver uses **semantic versioning** adapted for skill packages. The version
is recorded in three places: the YAML front-matter of `SKILL.md` (as
`version:`), the changelog file `CHANGELOG.md`, and the evolution log entry.

### 6.1 Version Format

```
MAJOR.MINOR.PATCH
```

### 6.2 When to Bump Each Component

| Component | When to bump | Example |
|---|---|---|
| **PATCH** | Bug fixes, typo fixes, anti-pattern tightening. No new behavior. | `1.2.3 → 1.2.4` |
| **MINOR** | New reference file, new script, new CLI flag, new test cases, new trigger keyword. Backwards compatible. | `1.2.3 → 1.3.0` |
| **MAJOR** | Breaking change: removed CLI flag, renamed script, restructured `SKILL.md` routing table, renamed public function. | `1.2.3 → 2.0.0` |

### 6.3 Changelog Format

A `CHANGELOG.md` file is maintained at the skill root. Each entry follows the
[Keep a Changelog](https://keepachangelog.com/) convention, with the
addition of an **evolver-specific** `Evolved` section.

```markdown
# Changelog

## [1.3.0] — 2024-09-19
### Added
- New reference `references/07-ecosystem-integration.md`
- New CLI flag `--novelty-target` on `scripts/evolver.py`
- Edge-case tests for `compute_rsi` in `self-eval/test_edge.py`

### Changed
- Vectorized `compute_rsi` (−73% runtime, 142 ms → 38 ms per 10k bars)
- Rewrote `SKILL.md` description with 5 new trigger phrases

### Evolved
- Novelty score: 0.91 (vs 0.85 in v1.2.0)
- New naming: "Spectral Momentum Reversal Index (SMRI)"

### Fixed
- Look-ahead bias at `strategy.py:45` (`close[0]` → `close[-1]`)
- Division-by-zero in `volume_ratio` (added zero guard)

## [1.2.0] — 2024-08-12
...
```

### 6.4 Version Bump Algorithm

```python
def bump_version(current: str, changes: dict) -> str:
    """Decide the next version given the change set."""
    major, minor, patch = map(int, current.split("."))
    if changes.get("breaking"):
        return f"{major + 1}.0.0"
    if changes.get("added") or changes.get("removed_compatible"):
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"
```

---

## 7. The 20-Point Skill Audit Checklist

Before an evolved skill is committed, evolver runs a 20-point audit. A skill
must score at least **17/20** to be considered release-ready. Failures are
either fixed in-place or logged as `next_evolution_suggestions`.

| # | Check | Pass criterion |
|---|---|---|
| 1 | `SKILL.md` exists | File present at skill root |
| 2 | `SKILL.md` has YAML front-matter | `name:` and `description:` present |
| 3 | `description:` is specific | Contains ≥3 concrete trigger phrases |
| 4 | `description:` has "Use this skill whenever…" clause | Clause present |
| 5 | Routing table present | `## Reference Routing Table` heading exists |
| 6 | Routing table has no broken links | Every `references/*.md` referenced exists |
| 7 | Anti-patterns present | ≥3 anti-patterns listed |
| 8 | Anti-patterns are refusable | Each has a refusal message |
| 9 | Bundled scripts table present | `## Bundled Scripts` heading exists |
| 10 | Bundled scripts table matches filesystem | Every `scripts/*.py` is listed |
| 11 | `references/` directory exists | At least 3 reference files present |
| 12 | Each reference has a Table of Contents | If >200 lines |
| 13 | Each reference has code examples | At least 1 code block per major section |
| 14 | Cross-references between references present | ≥1 `**See also:**` per reference |
| 15 | `scripts/` directory exists | At least 1 executable script |
| 16 | Each script has `--json` flag | Verified via argparse introspection |
| 17 | Each script has `--help` text | Every argument has `help=` |
| 18 | `self-eval/` directory exists | Contains `README.md` and ≥1 test file |
| 19 | `self-eval/README.md` describes protocol | Has run command and pass criteria |
| 20 | `CHANGELOG.md` exists and is current | Latest version matches `SKILL.md` version |

### 7.1 Running the Audit

```python
def audit_skill(skill_dir: Path) -> dict:
    """Run the 20-point audit. Returns {pass_count, fail_count, details}."""
    checks = [
        ("skill_md_exists", check_skill_md_exists),
        ("front_matter_present", check_front_matter),
        ("description_specific", check_description_specific),
        ("use_clause_present", check_use_clause),
        ("routing_table_present", check_routing_table),
        ("routing_no_broken_links", check_routing_links),
        ("anti_patterns_present", check_anti_patterns),
        ("anti_patterns_refusable", check_anti_patterns_refusable),
        ("scripts_table_present", check_scripts_table),
        ("scripts_table_matches_fs", check_scripts_table_fs),
        ("references_dir_exists", check_references_dir),
        ("references_have_toc", check_references_toc),
        ("references_have_code", check_references_code),
        ("references_have_xrefs", check_references_xrefs),
        ("scripts_dir_exists", check_scripts_dir),
        ("scripts_have_json_flag", check_json_flag),
        ("scripts_have_help", check_help_text),
        ("self_eval_dir_exists", check_self_eval_dir),
        ("self_eval_readme_protocol", check_self_eval_readme),
        ("changelog_current", check_changelog),
    ]
    results = {name: fn(skill_dir) for name, fn in checks}
    return {
        "pass_count": sum(1 for v in results.values() if v),
        "fail_count": sum(1 for v in results.values() if not v),
        "details": results,
    }
```

### 7.2 Audit Output Format

```json
{
  "skill": "evolver",
  "version": "1.3.0",
  "audit_score": "18/20",
  "pass_count": 18,
  "fail_count": 2,
  "failures": [
    {"check": "references_have_xrefs",
     "message": "references/04-memory-system.md has no 'See also' links"},
    {"check": "changelog_current",
     "message": "CHANGELOG.md latest is 1.2.0; SKILL.md says 1.3.0"}
  ],
  "verdict": "release-ready (>=17)"
}
```

---

## 8. End-to-End Worked Example

User: *"Evolve the indicator-forge skill."*

What evolver does:

1. **Detect skill package** — `indicator-forge/SKILL.md` exists → skill mode.
2. **Load evolution log** — previous version v2.4.1, novelty 0.78.
3. **Stage 1: DEBUG (all four layers)**
   - `SKILL.md`: routing table links to `references/05-*.md` that does not
     exist → remove link or create stub.
   - `references/02-advanced.md`: paragraph at line 142 describes "novelty
     check" without code → inject code block.
   - `scripts/indicator_forge.py`: bare `except:` at line 87 → replace with
     structured handler.
   - `self-eval/test_basic.py`: no test for empty input → add.
4. **Stage 2: UPGRADE**
   - `SKILL.md`: description gains 3 new trigger phrases; bundled-scripts
     table updated to include `--json` flag.
   - `references/02-advanced.md`: Table of Contents added; cross-reference to
     `05-skill-evolution.md` §3 inserted.
   - `scripts/indicator_forge.py`: `compute_indicator()` vectorized (−61%
     runtime, measured 220 ms → 86 ms per 10k bars).
   - `self-eval/README.md`: protocol updated with new test inventory.
5. **Stage 3: MAKE UNIQUE**
   - New naming: "Adaptive Spectral Indicator Forge (ASIF)".
   - Structure variation: `generate_indicator` → `generate_asif_indicator`.
   - Novelty score: 0.89 (vs 0.78 previous).
6. **Stage 4: LEARN & REPORT**
   - Version bumped v2.4.1 → v2.5.0 (MINOR: new trigger phrases, new tests).
   - `CHANGELOG.md` updated.
   - Evolution log entry written.
   - Audit run: 19/20 (one cross-reference missing, logged as next-step).
   - Report generated per `references/06-evolution-report.md`.

---

## 9. Cross-References

- **`references/01-debug-methodology.md`** — The bug taxonomy used in §2.1.
- **`references/02-upgrade-methodology.md`** — The optimization catalog used in §4.1.
- **`references/03-uniqueness-engine.md`** — Novelty scoring used in §8 (stage 3).
- **`references/04-memory-system.md`** — Evolution log schema used throughout.
- **`references/06-evolution-report.md`** — The report format emitted at the end of §8.
- **`references/07-ecosystem-integration.md`** — How the evolved skill feeds back into the ecosystem.

---

*End of reference 05. The skill is the unit; the layers are the levers.
Improve every layer, every run.*
