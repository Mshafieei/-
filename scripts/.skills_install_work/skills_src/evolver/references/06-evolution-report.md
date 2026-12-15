# Reference 06 — Evolution Report Format

> This reference defines the canonical structure of the **evolution report**,
> the artifact evolver emits at the end of every run. The report is the
> primary contract between evolver and its consumers (the user,
> `trade-master`, `backtest-forge`, `ai-trade-brain`, and the evolution log).
> It must be complete, deterministic, and machine-readable.

## Table of Contents

1. [Report Principles](#1-report-principles)
2. [Report Anatomy](#2-report-anatomy)
3. [Debug Summary](#3-debug-summary)
4. [Upgrade Summary](#4-upgrade-summary)
5. [Uniqueness Summary](#5-uniqueness-summary)
6. [Diff Report](#6-diff-report)
7. [Version History](#7-version-history)
8. [Next Evolution Suggestions](#8-next-evolution-suggestions)
9. [Full Markdown Report Template](#9-full-markdown-report-template)
10. [Report JSON Schema](#10-report-json-schema)
11. [Cross-References](#11-cross-references)

---

## 1. Report Principles

The evolution report obeys four principles:

1. **Completeness** — Every stage of the pipeline must produce a section,
   even if the section is empty. An empty section says "nothing happened
   here", which is itself information.
2. **Determinism** — Two runs on the same input, with the same evolution log
   state, must produce structurally identical reports (timestamps excepted).
3. **Machine-readability** — Every field that a human reads must also be
   available as JSON. The Markdown report and the JSON report are two
   projections of the same underlying object.
4. **Quantification** — Every claim is backed by a measured value. "Faster"
   is unacceptable; "−43% runtime (210 ms → 119 ms, 10k bars BTCUSDT 1m)"
   is acceptable.

---

## 2. Report Anatomy

Every evolution report has exactly eight top-level sections, in this order:

```
1. Header            — version, file, timestamp, run_id
2. Debug Summary     — bugs found, fixed, severity
3. Upgrade Summary   — improvements, before/after metrics
4. Uniqueness Summary — name, novelty, structural changes
5. Diff Report       — line-by-line changes
6. Version History   — comparison to previous versions
7. Performance       — execution time, memory, code-quality metrics
8. Next Evolution Suggestions — what to do next time
```

The next sections specify each one in detail.

---

## 3. Debug Summary

The debug summary records what bugs were found and what was done about them.

### 3.1 Bug Severity Scale

| Severity | Meaning | Action |
|---|---|---|
| `CRITICAL` | Will cause wrong results silently (look-ahead bias, division-by-zero in production path) | Must fix; cannot release without fix |
| `HIGH` | Will cause crash or NaN propagation | Must fix |
| `MEDIUM` | Suboptimal behavior; works but degrades output quality | Should fix |
| `LOW` | Style, dead code, minor inefficiency | Optional fix |
| `INFO` | Observation; not a bug (e.g., "function is unusually long") | Logged only |

### 3.2 Required Fields

| Field | Type | Example |
|---|---|---|
| `bugs_found` | int | 5 |
| `bugs_fixed` | int | 4 |
| `bugs_remaining` | int | 1 |
| `by_severity.found` | dict | `{"critical": 1, "high": 2, "medium": 1, "low": 1}` |
| `by_severity.fixed` | dict | `{"critical": 1, "high": 2, "medium": 1, "low": 0}` |
| `remaining_bugs` | list | One entry per unfixed bug |
| `fixes` | list | One entry per applied fix |

### 3.3 Fix Entry Format

Each fix is recorded with location, diagnosis, patch, and rationale:

```json
{
  "id": "FIX-001",
  "severity": "CRITICAL",
  "location": "strategy.py:45",
  "diagnosis": "Look-ahead bias: close[0] reads current bar during signal generation",
  "patch": "Replaced close[0] with close[-1]; re-ran backtest to confirm",
  "rationale": "close[0] in pandas with reverse-sorted index refers to current bar; using prior bar eliminates bias",
  "verified_by": "backtest-forge: equity curve Sharpe changed from 2.4 (biased) to 1.1 (unbiased)"
}
```

### 3.4 Markdown Rendering

```markdown
### Debug Summary

| Severity | Found | Fixed | Remaining |
|---|---|---|---|
| CRITICAL | 1 | 1 | 0 |
| HIGH     | 2 | 2 | 0 |
| MEDIUM   | 1 | 1 | 0 |
| LOW      | 1 | 0 | 1 |
| **Total**| **5** | **4** | **1** |

**Fixes applied:**

- **FIX-001 [CRITICAL]** `strategy.py:45` — Look-ahead bias: `close[0]`
  reads current bar during signal generation. Patched: replaced with
  `close[-1]`. Verified by backtest-forge: Sharpe 2.4 → 1.1 (the inflated
  Sharpe was the symptom of the bias).

**Remaining bugs:**

- **FIX-005 [LOW]** `strategy.py:212` — Function `compute_drawdown` is
  47 lines long; consider extracting `peak_value` helper. Deferred to next
  evolution cycle.
```

---

## 4. Upgrade Summary

The upgrade summary records improvements made during stage 2.

### 4.1 Required Fields

| Field | Type | Example |
|---|---|---|
| `upgrades_applied` | list | One entry per upgrade |
| `upgrades_skipped` | list | Already applied in previous run |
| `metrics_before` | dict | `{"runtime_ms": 210, "loc": 312, "complexity": 14}` |
| `metrics_after` | dict | `{"runtime_ms": 119, "loc": 298, "complexity": 9}` |
| `code_quality` | dict | Lines added/removed/modified, functions added/removed |

### 4.2 Upgrade Entry Format

```json
{
  "id": "UPG-002",
  "category": "optimization",
  "target": "scripts/strategy.py:compute_signals",
  "before": {"runtime_ms": 210, "implementation": "for-loop over DataFrame"},
  "after": {"runtime_ms": 119, "implementation": "vectorized via .ewm().mean()"},
  "delta": {"runtime_ms": -91, "pct": -43.3},
  "measurement": "10k bars BTCUSDT 1m, 2024-01 to 2024-09, 5-run median"
}
```

### 4.3 Categories

| Category | Examples |
|---|---|
| `refactor` | Extract function, rename for clarity, reduce duplication |
| `optimization` | Vectorize, cache, lazy-eval, preallocate |
| `feature` | New parameter, new function, new CLI flag |
| `documentation` | Docstring, README, example |
| `typing` | Add type hints, narrow types |
| `error_handling` | Try/except with messages, input validation |

### 4.4 Code Quality Metrics

```python
def code_quality_metrics(before: str, after: str) -> dict:
    """Compute lines added/removed/modified and complexity delta."""
    before_lines = before.splitlines()
    after_lines = after.splitlines()
    added = sum(1 for l in after_lines if l not in before_lines)
    removed = sum(1 for l in before_lines if l not in after_lines)
    modified = min(added, removed)  # rough estimate
    return {
        "loc_before": len(before_lines),
        "loc_after": len(after_lines),
        "lines_added": added - modified,
        "lines_removed": removed - modified,
        "lines_modified": modified,
        "complexity_before": mccabe_complexity(before),
        "complexity_after": mccabe_complexity(after),
        "complexity_delta": mccabe_complexity(after) - mccabe_complexity(before),
    }
```

### 4.5 Markdown Rendering

```markdown
### Upgrade Summary

**Upgrades applied (3):**

- **UPG-001 [refactor]** Extracted `compute_entry_signal()` from inline code
  at `strategy.py:60-94`. Reduces function length from 134 to 71 lines.
- **UPG-002 [optimization]** Vectorized `compute_signals`:
  −43% runtime (210 ms → 119 ms, 10k bars BTCUSDT 1m).
- **UPG-003 [feature]** Added `adaptive_period` parameter for regime-aware RSI.

**Upgrades skipped (1):**

- `vectorize_loop` — already applied in v1.0 (evolution log entry 3).

**Code-quality metrics:**

| Metric | Before | After | Δ |
|---|---|---|---|
| Lines of code | 312 | 298 | −14 |
| Cyclomatic complexity | 14 | 9 | −5 |
| Functions | 7 | 9 | +2 |
| Max function length (LOC) | 134 | 71 | −63 |
```

---

## 5. Uniqueness Summary

The uniqueness summary records what was done in stage 3 to distinguish this
version from all previous ones.

### 5.1 Required Fields

| Field | Type | Example |
|---|---|---|
| `new_name` | string | "Spectral Momentum Reversal Index (SMRI)" |
| `previous_names` | list | `["RSI Strategy", "Adaptive Momentum Reversal Index (AMRI)"]` |
| `novelty_score` | float in [0,1] | 0.87 |
| `similarity_to_closest_previous` | float in [0,1] | 0.13 |
| `structural_changes` | list | Each entry: {layer, type, description} |
| `concept_combinations` | list | Each entry: {concept_a, concept_b, novel_concept} |

### 5.2 Novelty Score Computation

```python
def novelty_score(new_version: dict, log: list) -> tuple[float, str]:
    """Return (score, closest_previous_version_id)."""
    if not log:
        return 1.0, None
    similarities = []
    for entry in log:
        sim = textual_similarity(new_version, entry)
        similarities.append((sim, entry["version"]))
    closest_sim, closest_version = max(similarities, key=lambda x: x[0])
    return 1.0 - closest_sim, closest_version
```

The textual similarity is a weighted combination of:

- Token overlap (40%): Jaccard on code tokens.
- AST structural similarity (30%): tree-edit distance on AST, normalized.
- Naming similarity (20%): cosine on term-frequency vectors of names.
- API surface similarity (10%): Jaccard on public function signatures.

### 5.3 Structural Changes Entry

```json
{
  "layer": "scripts/strategy.py",
  "type": "rename",
  "before": "generate_signals",
  "after": "generate_srmi_signals",
  "rationale": "Avoid collision with v1.0 name; encode new acronym in API surface"
}
```

### 5.4 Markdown Rendering

```markdown
### Uniqueness Summary

- **New name:** Spectral Momentum Reversal Index (SMRI) Strategy
- **Previous names:** RSI Strategy (v1.0), Adaptive Momentum Reversal Index
  (AMRI) (v1.1)
- **Novelty score:** 0.87 (highly unique, threshold 0.80)
- **Closest previous version:** v1.1 (similarity 0.13)

**Structural changes (3):**

| Layer | Type | Before | After |
|---|---|---|---|
| `scripts/strategy.py` | rename | `generate_signals` | `generate_srmi_signals` |
| `scripts/strategy.py` | signature | `period: int = 14` | `period: int = 14, spectral_window: int = 8` |
| `SKILL.md` | description | "RSI Strategy" | "Spectral Momentum Reversal Index" |

**Concept combinations (1):**

- Combined `spectral` (signal processing) + `momentum` (price dynamics) →
  novel concept `spectral_momentum`, operationalized as FFT-weighted RSI.
```

---

## 6. Diff Report

The diff report is a structured, line-by-line record of changes. It uses the
unified diff format, augmented with metadata.

### 6.1 Required Fields

| Field | Type |
|---|---|
| `files_changed` | list of `{path, added, removed, modified}` |
| `total_added` | int |
| `total_removed` | int |
| `total_modified` | int |
| `unified_diff` | string (the raw unified diff) |

### 6.2 Unified Diff Snippet

```diff
--- a/scripts/strategy.py
+++ b/scripts/strategy.py
@@ -42,7 +42,7 @@ def generate_signals(df: pd.DataFrame) -> pd.Series:
     """Generate entry signals based on RSI."""
-    if df["close"][0] > df["close"][-1]:
+    if df["close"][-1] > df["close"][-2]:
         return pd.Series(["BUY"], index=[df.index[-1]])
-    ratio = a / b
+    ratio = a / b if b != 0 else np.nan
     return pd.Series([], index=[])
@@ -78,6 +78,15 @@ def compute_signals(df: pd.DataFrame, period: int = 14) -> pd.Series:
+def compute_srmi_signals(df: pd.DataFrame, period: int = 14,
+                        spectral_window: int = 8) -> pd.Series:
+    """Spectral Momentum Reversal Index (SMRI).
+
+    Combines RSI with FFT-weighted momentum over `spectral_window`.
+    """
+    rsi = compute_rsi(df["close"], period)
+    spectral = np.fft.rfft(df["close"].iloc[-spectral_window:])
+    return rsi * np.abs(spectral).mean()
```

### 6.3 Per-File Summary

```markdown
### Diff Report

| File | Added | Removed | Modified |
|---|---|---|---|
| `scripts/strategy.py` | 12 | 5 | 3 |
| `SKILL.md` | 4 | 2 | 1 |
| `references/02-advanced.md` | 23 | 0 | 0 |
| **Total** | **39** | **7** | **4** |

Unified diff:

```diff
--- a/scripts/strategy.py
+++ b/scripts/strategy.py
@@ -42,7 +42,7 @@ def generate_signals(df: pd.DataFrame) -> pd.Series:
-    if df["close"][0] > df["close"][-1]:
+    if df["close"][-1] > df["close"][-2]:
...
```
```

### 6.4 Diff Size Budget

Evolver enforces a soft diff-size budget. A run that produces more than 500
changed lines in a single file is flagged for review: large diffs are
statistically more likely to introduce regressions.

```python
def diff_is_suspicious(report: dict) -> bool:
    for f in report["diff"]["files_changed"]:
        if f["added"] + f["modified"] > 500:
            return True
    return False
```

---

## 7. Version History

The version history places the current run in the context of the evolution
log. It shows the trajectory of the artifact.

### 7.1 Required Fields

| Field | Type |
|---|---|
| `current_version` | string ("1.3.0") |
| `previous_version` | string ("1.2.0") |
| `version_bump` | string ("MINOR") |
| `bump_rationale` | string |
| `cumulative` | dict: total runs, total bugs fixed, total upgrades |
| `trajectory` | list of last 5 entries |

### 7.2 Trajectory Table

```markdown
### Version History

| Version | Date | Bugs fixed | Upgrades | Novelty | Runtime (ms) |
|---|---|---|---|---|---|
| 1.0.0 | 2024-07-01 | — | — | — | 245 |
| 1.1.0 | 2024-08-04 | 2 | 3 | 0.71 | 210 |
| 1.2.0 | 2024-08-29 | 1 | 2 | 0.78 | 178 |
| 1.2.1 | 2024-09-05 | 1 | 0 | 0.78 | 178 |
| **1.3.0** | **2024-09-19** | **4** | **3** | **0.87** | **119** |

**Version bump:** 1.2.1 → 1.3.0 (MINOR)
**Bump rationale:** New reference file (07), new CLI flag (--novelty-target),
new test cases (3 edge cases). All backwards-compatible additions per
`references/05-skill-evolution.md` §6.2.

**Cumulative since v1.0.0:**

- 8 bugs fixed (2 CRITICAL, 3 HIGH, 3 MEDIUM)
- 8 upgrades applied (4 optimization, 2 refactor, 1 feature, 1 documentation)
- Novelty increased 0.71 → 0.87 (+22.5%)
- Runtime decreased 245 ms → 119 ms (−51.4%)
```

### 7.3 Regression Detection

```python
def detect_regressions(current: dict, previous: dict) -> list:
    """Flag any metric that got worse."""
    regressions = []
    if current["metrics"]["runtime_ms"] > previous["metrics"]["runtime_ms"] * 1.05:
        regressions.append({
            "metric": "runtime_ms",
            "before": previous["metrics"]["runtime_ms"],
            "after": current["metrics"]["runtime_ms"],
            "pct_change": (current["metrics"]["runtime_ms"]
                           / previous["metrics"]["runtime_ms"] - 1) * 100,
        })
    if current["metrics"]["complexity"] > previous["metrics"]["complexity"]:
        regressions.append({"metric": "complexity", ...})
    return regressions
```

---

## 8. Next Evolution Suggestions

The report closes with concrete suggestions for the next run. Suggestions are
derived from three sources:

1. **Patterns not yet applied** — from the upgrade catalog in
   `references/02-upgrade-methodology.md` that have not been used on this file.
2. **Features not yet added** — from a skill-specific wishlist maintained in
   the evolution log.
3. **Audit failures** — from the 20-point audit in
   `references/05-skill-evolution.md` §7.

### 8.1 Required Fields

| Field | Type |
|---|---|
| `suggestions` | list of `{source, category, action, expected_impact, priority}` |
| `patterns_remaining` | list of pattern IDs not yet applied |
| `audit_failures` | list of audit check IDs that failed |

### 8.2 Suggestion Entry

```json
{
  "source": "patterns_catalog",
  "category": "feature",
  "action": "Add walk-forward validation as a sibling function to compute_signals",
  "expected_impact": "Enables regime-aware parameter selection; projected +0.2 Sharpe per ai-trade-brain estimate",
  "priority": "HIGH"
}
```

### 8.3 Markdown Rendering

```markdown
### Next Evolution Suggestions

**From patterns catalog (3 remaining):**

1. **[HIGH]** Add walk-forward validation. Expected impact: +0.2 Sharpe
   (per ai-trade-brain ML-enhancement estimate). See
   `references/02-upgrade-methodology.md` §4 (Validation patterns).
2. **[MEDIUM]** Cache `pd.read_csv()` with `functools.lru_cache` for
   repeated backtests. Expected impact: −40% repeat-test runtime.
3. **[LOW]** Convert magic numbers (14, 70, 30) to module-level constants.

**From audit (2 failures):**

4. **[MEDIUM]** `references/04-memory-system.md` has no `**See also:**`
   cross-references. Add at least one per `references/05-skill-evolution.md` §3.2.
5. **[LOW]** `CHANGELOG.md` is missing the 1.2.1 entry. Backfill from
   evolution log entry 12.

**From wishlist (1):**

6. **[LOW]** Consider adding a `--regime` flag to compute_signals to switch
   between trending and mean-reverting parameter sets.
```

---

## 9. Full Markdown Report Template

The complete template, ready to be filled in by `render_markdown_report()`:

```markdown
# Evolution Report

**Run ID:** {run_id}
**Timestamp:** {timestamp}
**Input:** {input_path}
**Previous version:** {previous_version}
**New version:** {new_version}
**Evolver version:** {evolver_version}

---

## 1. Debug Summary

| Severity | Found | Fixed | Remaining |
|---|---|---|---|
| CRITICAL | {critical_found} | {critical_fixed} | {critical_remaining} |
| HIGH     | {high_found} | {high_fixed} | {high_remaining} |
| MEDIUM   | {medium_found} | {medium_fixed} | {medium_remaining} |
| LOW      | {low_found} | {low_fixed} | {low_remaining} |
| **Total**| **{total_found}** | **{total_fixed}** | **{total_remaining}** |

**Fixes applied:**
{fixes_block}

**Remaining bugs:**
{remaining_block}

---

## 2. Upgrade Summary

**Upgrades applied ({upgrades_applied_count}):**
{upgrades_block}

**Upgrades skipped ({upgrades_skipped_count}):**
{skipped_block}

**Code-quality metrics:**
{metrics_table}

---

## 3. Uniqueness Summary

- **New name:** {new_name}
- **Novelty score:** {novelty_score} (threshold {novelty_target})
- **Closest previous version:** {closest_version} (similarity {similarity})

**Structural changes ({structural_changes_count}):**
{structural_changes_table}

**Concept combinations ({concept_combinations_count}):**
{concept_combinations_block}

---

## 4. Diff Report

| File | Added | Removed | Modified |
|---|---|---|---|
{diff_files_table}
| **Total** | **{total_added}** | **{total_removed}** | **{total_modified}** |

Unified diff:

```diff
{unified_diff}
```

---

## 5. Version History

{trajectory_table}

**Version bump:** {previous_version} → {new_version} ({bump_type})
**Bump rationale:** {bump_rationale}

**Cumulative since v1.0.0:**
- {cumulative_bugs} bugs fixed
- {cumulative_upgrades} upgrades applied
- Novelty {initial_novelty} → {current_novelty} ({novelty_delta})
- Runtime {initial_runtime} ms → {current_runtime} ms ({runtime_delta})

---

## 6. Performance

| Metric | Before | After | Δ |
|---|---|---|---|
| Runtime (ms, 10k bars) | {runtime_before} | {runtime_after} | {runtime_delta} |
| Peak memory (MB) | {memory_before} | {memory_after} | {memory_delta} |
| Cyclomatic complexity | {complexity_before} | {complexity_after} | {complexity_delta} |

**Measurement protocol:** 5-run median on BTCUSDT 1m, 2024-01 to 2024-09,
warm cache, single thread, Python 3.11.

---

## 7. Next Evolution Suggestions

{suggestions_block}

---

## 8. Artifacts

- Evolved file: `{evolved_path}`
- This report: `{report_path}`
- Evolution log: `{log_path}`
- Changelog: `{changelog_path}`
```

---

## 10. Report JSON Schema

The same report is available as JSON when the caller passes `--json`. The
schema below is the canonical contract.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "EvolverEvolutionReport",
  "type": "object",
  "required": [
    "run_id", "timestamp", "input", "versions", "debug", "upgrades",
    "uniqueness", "diff", "history", "performance", "suggestions", "artifacts"
  ],
  "properties": {
    "run_id": {"type": "string", "description": "UUIDv4"},
    "timestamp": {"type": "string", "format": "date-time"},
    "input": {"type": "string", "description": "Path to input file or directory"},
    "evolver_version": {"type": "string"},
    "versions": {
      "type": "object",
      "required": ["previous", "current", "bump_type", "bump_rationale"],
      "properties": {
        "previous": {"type": "string", "pattern": "^\\d+\\.\\d+\\.\\d+$"},
        "current":  {"type": "string", "pattern": "^\\d+\\.\\d+\\.\\d+$"},
        "bump_type": {"enum": ["PATCH", "MINOR", "MAJOR"]},
        "bump_rationale": {"type": "string"}
      }
    },
    "debug": {
      "type": "object",
      "required": ["bugs_found", "bugs_fixed", "bugs_remaining",
                    "by_severity", "fixes", "remaining_bugs"],
      "properties": {
        "bugs_found": {"type": "integer", "minimum": 0},
        "bugs_fixed": {"type": "integer", "minimum": 0},
        "bugs_remaining": {"type": "integer", "minimum": 0},
        "by_severity": {
          "type": "object",
          "required": ["critical", "high", "medium", "low"],
          "properties": {
            "critical": {"type": "object", "required": ["found","fixed"],
                         "properties": {
                           "found": {"type":"integer","minimum":0},
                           "fixed": {"type":"integer","minimum":0}}},
            "high":     {"type": "object", "required": ["found","fixed"]},
            "medium":   {"type": "object", "required": ["found","fixed"]},
            "low":      {"type": "object", "required": ["found","fixed"]}
          }
        },
        "fixes": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["id","severity","location","diagnosis","patch"],
            "properties": {
              "id": {"type": "string"},
              "severity": {"enum": ["CRITICAL","HIGH","MEDIUM","LOW","INFO"]},
              "location": {"type": "string"},
              "diagnosis": {"type": "string"},
              "patch": {"type": "string"},
              "rationale": {"type": "string"},
              "verified_by": {"type": "string"}
            }
          }
        },
        "remaining_bugs": {"type": "array"}
      }
    },
    "upgrades": {
      "type": "object",
      "required": ["applied", "skipped", "metrics_before", "metrics_after",
                    "code_quality"],
      "properties": {
        "applied": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["id","category","target","before","after","delta"],
            "properties": {
              "id": {"type": "string"},
              "category": {"enum": ["refactor","optimization","feature",
                                    "documentation","typing","error_handling"]},
              "target": {"type": "string"},
              "before": {"type": "object"},
              "after": {"type": "object"},
              "delta": {"type": "object"},
              "measurement": {"type": "string"}
            }
          }
        },
        "skipped": {"type": "array"},
        "metrics_before": {"type": "object"},
        "metrics_after": {"type": "object"},
        "code_quality": {
          "type": "object",
          "required": ["loc_before","loc_after","lines_added",
                        "lines_removed","lines_modified",
                        "complexity_before","complexity_after"],
          "properties": {
            "loc_before": {"type":"integer"},
            "loc_after": {"type":"integer"},
            "lines_added": {"type":"integer"},
            "lines_removed": {"type":"integer"},
            "lines_modified": {"type":"integer"},
            "complexity_before": {"type":"integer"},
            "complexity_after": {"type":"integer"},
            "complexity_delta": {"type":"integer"}
          }
        }
      }
    },
    "uniqueness": {
      "type": "object",
      "required": ["new_name","previous_names","novelty_score",
                    "similarity_to_closest_previous","structural_changes"],
      "properties": {
        "new_name": {"type": "string"},
        "previous_names": {"type": "array", "items": {"type": "string"}},
        "novelty_score": {"type": "number", "minimum": 0, "maximum": 1},
        "similarity_to_closest_previous": {"type":"number","minimum":0,"maximum":1},
        "closest_previous_version": {"type": "string"},
        "structural_changes": {"type": "array"},
        "concept_combinations": {"type": "array"}
      }
    },
    "diff": {
      "type": "object",
      "required": ["files_changed","total_added","total_removed",
                    "total_modified","unified_diff"],
      "properties": {
        "files_changed": {
          "type": "array",
          "items": {
            "type": "object",
            "required": ["path","added","removed","modified"],
            "properties": {
              "path": {"type": "string"},
              "added": {"type": "integer"},
              "removed": {"type": "integer"},
              "modified": {"type": "integer"}
            }
          }
        },
        "total_added": {"type": "integer"},
        "total_removed": {"type": "integer"},
        "total_modified": {"type": "integer"},
        "unified_diff": {"type": "string"}
      }
    },
    "history": {
      "type": "object",
      "required": ["trajectory","cumulative"],
      "properties": {
        "trajectory": {"type": "array"},
        "cumulative": {
          "type": "object",
          "required": ["total_runs","total_bugs_fixed","total_upgrades"],
          "properties": {
            "total_runs": {"type": "integer"},
            "total_bugs_fixed": {"type": "integer"},
            "total_upgrades": {"type": "integer"}
          }
        }
      }
    },
    "performance": {
      "type": "object",
      "required": ["runtime_ms_before","runtime_ms_after",
                    "memory_mb_before","memory_mb_after","measurement_protocol"]
    },
    "suggestions": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["source","category","action","priority"],
        "properties": {
          "source": {"enum": ["patterns_catalog","audit","wishlist"]},
          "category": {"type": "string"},
          "action": {"type": "string"},
          "expected_impact": {"type": "string"},
          "priority": {"enum": ["HIGH","MEDIUM","LOW"]}
        }
      }
    },
    "artifacts": {
      "type": "object",
      "required": ["evolved_path","report_path","log_path","changelog_path"],
      "properties": {
        "evolved_path": {"type": "string"},
        "report_path": {"type": "string"},
        "log_path": {"type": "string"},
        "changelog_path": {"type": "string"}
      }
    }
  }
}
```

### 10.1 Example JSON (excerpt)

```json
{
  "run_id": "9b7e2c4a-1f3d-4e8b-9c2a-7a1b3c4d5e6f",
  "timestamp": "2024-09-19T14:32:11Z",
  "input": "strategies/my_strategy.py",
  "evolver_version": "1.3.0",
  "versions": {
    "previous": "1.2.1",
    "current": "1.3.0",
    "bump_type": "MINOR",
    "bump_rationale": "New parameter adaptive_period; new edge tests"
  },
  "debug": {
    "bugs_found": 5,
    "bugs_fixed": 4,
    "bugs_remaining": 1,
    "by_severity": {
      "critical": {"found": 1, "fixed": 1},
      "high":     {"found": 2, "fixed": 2},
      "medium":   {"found": 1, "fixed": 1},
      "low":      {"found": 1, "fixed": 0}
    }
  }
}
```

---

## 11. Cross-References

- **`references/01-debug-methodology.md`** — Source of the severity scale in §3.
- **`references/02-upgrade-methodology.md`** — Source of the upgrade categories in §4 and the patterns catalog in §8.
- **`references/03-uniqueness-engine.md`** — Source of the novelty score formula in §5.
- **`references/04-memory-system.md`** — Source of the trajectory data in §7.
- **`references/05-skill-evolution.md`** — Source of the audit failures feeding §8.
- **`references/07-ecosystem-integration.md`** — Consumers of this report (`backtest-forge`, `ai-trade-brain`).

---

*End of reference 06. The report is the contract. Make it complete, make it
quantified, make it machine-readable. The evolution is only as useful as the
report that records it.*
