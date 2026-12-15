# 04 — Memory System: Evolution Log, Pattern Learning, and Rollback

Stage 4 of the evolver pipeline persists everything the engine learned from this run and makes that knowledge available to future runs. Without memory, evolver would be a stateless linter that produces the same evolution every time. With memory, each run is informed by every previous run — common bugs are detected faster, effective upgrades are prioritized, names that were already used are never reused, and any previous version can be restored.

## Table of Contents

1. Why Memory Matters
2. The Evolution Log: JSON Schema
3. Pattern Learning
4. Avoiding Repetition
5. Progressive Complexity
6. Rollback Capability
7. Memory File Access Patterns
8. Memory Manager (Python Implementation)
9. Memory System Execution Order

---

## 1. Why Memory Matters

```
Without memory                         With memory
─────────────────────                  ──────────────────────
Run 1: find bug X, fix                 Run 1: find bug X, fix, log it
Run 2: find bug X again, fix           Run 2: bug X in common_bugs,
                                            detect in 50ms not 5s
Run 3: find bug X again, fix           Run 3: bug X auto-fixed by
                                            pattern match
```

Memory gives evolver four capabilities that no stateless linter can have:

1. **Faster detection** — common bugs are pre-scanned before general detection runs.
2. **Upgrade prioritization** — effective upgrades are tried first.
3. **Naming diversity** — used names are never reused.
4. **Rollback** — any previous version can be restored from the log.

---

## 2. The Evolution Log: JSON Schema

The evolution log is a single JSON file, `evolution_log.json`, stored alongside the evolved code. It contains the complete history of every evolution applied to that file.

### 2.1 Top-level schema

```json
{
  "schema_version": "1.0",
  "file_path": "/path/to/strategy.py",
  "first_evolved": "2024-09-19T10:00:00Z",
  "last_evolved": "2024-09-19T14:00:00Z",
  "current_version": "v1.1",
  "evolution_log": [...],
  "patterns_learned": {...},
  "snapshots": {...}
}
```

### 2.2 Evolution log entry

Each entry in `evolution_log` records one evolution run:

```json
{
  "version": "v1.1",
  "version_id": "v1.1-b4g3f2",
  "timestamp": "2024-09-19T14:00:00Z",
  "input_hash": "sha256:abcdef...",
  "output_hash": "sha256:fedcba...",
  "bugs_found": 3,
  "bugs_fixed": 3,
  "bugs_by_severity": {
    "critical": 1,
    "high": 1,
    "medium": 1,
    "low": 0
  },
  "bug_types_found": ["lookahead_bias", "division_by_zero", "row_loop"],
  "upgrades_applied": [
    "refactored: extracted compute_entry_signal()",
    "performance: vectorized RSI loop (+15%)",
    "features: added adaptive_period parameter",
    "docs: added Google-style docstrings",
    "types: added type hints to all public functions"
  ],
  "upgrade_axes": {
    "refactoring": 2,
    "performance": 1,
    "features": 1,
    "documentation": 1,
    "skill_structure": 0
  },
  "novelty_score": 0.87,
  "naming": "Stochastic Resonance Momentum Index (SRMI) Strategy",
  "naming_acronym": "SRMI",
  "structure_changes": [
    "renamed: generate_signals → generate_srmi_signals",
    "reordered: moved compute_rsi below compute_macd",
    "restructured: added AdaptiveMomentumStrategy dataclass"
  ],
  "performance_change": {
    "ms_per_1000_bars_before": 125.0,
    "ms_per_1000_bars_after": 0.8,
    "delta_percent": -99.36,
    "memory_peak_mb_before": 240,
    "memory_peak_mb_after": 95
  },
  "metrics_delta": {
    "cyclomatic_complexity": {"before": 18, "after": 7},
    "type_coverage": {"before": 0.0, "after": 1.0},
    "docstring_coverage": {"before": 0.0, "after": 1.0}
  },
  "evolution_report_path": "/path/to/evolution_report_v1.1.md",
  "evolved_file_path": "/path/to/strategy_evolved_v1.1.py"
}
```

### 2.3 Patterns learned

The `patterns_learned` block is updated after every run:

```json
{
  "common_bugs": {
    "lookahead_bias": 4,
    "division_by_zero": 3,
    "unhandled_nan": 2,
    "row_loop": 5,
    "hardcoded_api_key": 1
  },
  "effective_upgrades": {
    "vectorize_loop": 5,
    "extract_function": 4,
    "add_type_hints": 6,
    "add_docstrings": 6,
    "cache_with_lru": 2
  },
  "overused_names": [
    "RSI", "MACD", "ATR", "Bollinger", "Momentum Reversal"
  ],
  "overused_acronyms": [
    "RSI", "MACD", "ATR", "BB", "MRI", "AMRI", "SMRI"
  ],
  "version_count": 11,
  "total_bugs_fixed": 28,
  "total_upgrades_applied": 47,
  "average_novelty_score": 0.74
}
```

A bug is promoted to `common_bugs` when it has appeared in at least 3 runs. An upgrade is promoted to `effective_upgrades` when its average metrics delta is positive across at least 2 runs. A name is added to `overused_names` as soon as it is used once.

---

## 3. Pattern Learning

The memory system extracts three patterns from the evolution log: common bugs, effective upgrades, and overused names.

### 3.1 Common bugs

```python
def extract_common_bugs(evolution_log: list[dict],
                         threshold: int = 3) -> dict[str, int]:
    """Return bug types that appear in at least `threshold` runs."""
    bug_counts: dict[str, int] = {}
    for entry in evolution_log:
        for bug_type in entry.get("bug_types_found", []):
            bug_counts[bug_type] = bug_counts.get(bug_type, 0) + 1
    return {b: c for b, c in bug_counts.items() if c >= threshold}
```

When the debug engine starts a new run, it first scans the source for every bug type in `common_bugs`. These scans complete in milliseconds because the patterns are precompiled. General detection runs second.

### 3.2 Effective upgrades

```python
def extract_effective_upgrades(evolution_log: list[dict],
                                 min_runs: int = 2) -> dict[str, float]:
    """Return upgrades with positive average metrics delta."""
    upgrade_deltas: dict[str, list[float]] = {}
    for entry in evolution_log:
        for upgrade in entry.get("upgrades_applied", []):
            upgrade_key = upgrade.split(":")[0]  # e.g. "vectorize_loop"
            perf = entry.get("performance_change", {})
            delta = perf.get("delta_percent", 0)
            upgrade_deltas.setdefault(upgrade_key, []).append(delta)
    return {
        u: sum(deltas) / len(deltas)
        for u, deltas in upgrade_deltas.items()
        if len(deltas) >= min_runs and sum(deltas) / len(deltas) > 0
    }
```

When the upgrade engine starts a new run, it first applies every upgrade in `effective_upgrades` whose preconditions are met (e.g. `vectorize_loop` is applied only if row-loops are detected).

### 3.3 Overused names

The memory system maintains two sets: `overused_names` (full names) and `overused_acronyms` (uppercase first-letter acronyms). The naming generator rejects any candidate that appears in either set.

```python
def update_overused_names(patterns: dict, new_name: str,
                            new_acronym: str) -> dict:
    """Add a name and acronym to the overused sets."""
    patterns.setdefault("overused_names", []).append(new_name)
    patterns.setdefault("overused_acronyms", []).append(new_acronym)
    return patterns
```

---

## 4. Avoiding Repetition

The memory system uses two mechanisms to ensure evolver never applies the same upgrade to the same file twice: hash-based deduplication and pattern matching.

### 4.1 Hash-based deduplication

Every (input_hash, upgrade_signature) pair is recorded. Before applying an upgrade, the engine checks whether the pair already exists in the log.

```python
def compute_input_hash(source: str) -> str:
    """Compute a stable hash of the source code."""
    import hashlib
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def compute_upgrade_signature(upgrade: dict) -> str:
    """Compute a signature for an upgrade so it can be deduplicated."""
    import hashlib
    import json
    canonical = json.dumps(upgrade, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def already_applied(input_hash: str, upgrade_signature: str,
                     evolution_log: list[dict]) -> bool:
    """Check whether an upgrade was already applied to this input."""
    for entry in evolution_log:
        if entry.get("input_hash") != input_hash:
            continue
        applied_sigs = [
            compute_upgrade_signature({"upgrade": u})
            for u in entry.get("upgrades_applied", [])
        ]
        if upgrade_signature in applied_sigs:
            return True
    return False
```

### 4.2 Pattern matching — detect similar upgrades

Hash-based deduplication only catches identical upgrades. Pattern matching catches similar upgrades that have different signatures but the same effect.

```python
def find_similar_upgrades(new_upgrade: dict, evolution_log: list[dict],
                           similarity_threshold: float = 0.85) -> list[dict]:
    """Find upgrades in the log that are similar to the new upgrade."""
    from difflib import SequenceMatcher
    similar = []
    new_text = str(new_upgrade)
    for entry in evolution_log:
        for applied in entry.get("upgrades_applied", []):
            applied_text = str(applied)
            ratio = SequenceMatcher(None, new_text, applied_text).ratio()
            if ratio >= similarity_threshold:
                similar.append({"entry_version": entry["version"],
                                  "upgrade": applied,
                                  "similarity": ratio})
    return similar


def should_skip_upgrade(new_upgrade: dict, evolution_log: list[dict]) -> bool:
    """Skip if an identical or near-identical upgrade exists."""
    sig = compute_upgrade_signature(new_upgrade)
    if already_applied(new_upgrade.get("input_hash", ""), sig, evolution_log):
        return True
    similar = find_similar_upgrades(new_upgrade, evolution_log)
    return len(similar) > 0
```

---

## 5. Progressive Complexity

Each evolution must add at least one new feature. The memory system tracks a complexity score per version and rejects evolutions that decrease complexity.

### 5.1 Complexity score

```python
def compute_complexity_score(source: str) -> dict:
    """Compute a multi-axis complexity score for a source file."""
    import ast
    tree = ast.parse(source)
    function_count = sum(1 for n in ast.walk(tree) if isinstance(n, ast.FunctionDef))
    class_count = sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
    param_count = sum(
        len(n.args.args)
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef)
    )
    docstring_count = sum(
        1 for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef)
        and ast.get_docstring(n) is not None
    )
    type_hint_count = sum(
        1 for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef)
        and n.returns is not None
        and all(a.annotation is not None for a in n.args.args if a.arg != "self")
    )
    return {
        "function_count": function_count,
        "class_count": class_count,
        "param_count": param_count,
        "docstring_count": docstring_count,
        "type_hint_count": type_hint_count,
        "total": function_count + class_count + param_count
                  + docstring_count + type_hint_count,
    }
```

### 5.2 Complexity progression rule

```python
def validate_progressive_complexity(
    before_score: dict, after_score: dict,
) -> tuple[bool, str]:
    """Validate that the new version is at least as complex as the previous."""
    if after_score["total"] < before_score["total"]:
        return False, (
            f"Complexity decreased: {before_score['total']} → "
            f"{after_score['total']}. Each version must add at least one "
            f"new feature."
        )
    delta = after_score["total"] - before_score["total"]
    if delta == 0:
        return False, (
            "Complexity unchanged. Each version must add at least one "
            "new feature."
        )
    return True, f"Complexity increased by {delta}."
```

### 5.3 Feature delta enforcement

```python
def enforce_new_feature(evolution_log: list[dict],
                         new_upgrades: list[str]) -> bool:
    """Verify that at least one feature-axis upgrade is present."""
    feature_upgrades = [u for u in new_upgrades
                          if u.startswith("features:")]
    if not feature_upgrades:
        # Check whether prior version had features added — if not, must add now
        previous = evolution_log[-1] if evolution_log else None
        if previous:
            prior_features = [u for u in previous.get("upgrades_applied", [])
                                if u.startswith("features:")]
            if not prior_features:
                return False
        return False
    return True
```

---

## 6. Rollback Capability

Every version is saved as a complete file snapshot. Any previous version can be restored by copying the snapshot back to the working file.

### 6.1 Snapshot storage

```json
{
  "snapshots": {
    "v1.0": {
      "version_id": "v1.0-a3f2e1",
      "timestamp": "2024-09-19T10:00:00Z",
      "source_path": "snapshots/strategy_v1.0_a3f2e1.py",
      "source_hash": "sha256:abcdef...",
      "byte_length": 4523,
      "line_count": 142
    },
    "v1.1": {
      "version_id": "v1.1-b4g3f2",
      "timestamp": "2024-09-19T14:00:00Z",
      "source_path": "snapshots/strategy_v1.1_b4g3f2.py",
      "source_hash": "sha256:fedcba...",
      "byte_length": 5891,
      "line_count": 187
    }
  }
}
```

Snapshots are stored as separate files in a `snapshots/` directory parallel to `evolution_log.json`. This keeps the JSON log small and lets snapshots be diffed with standard tools.

### 6.2 Rollback operation

```python
def rollback_to_version(file_path: Path, target_version: str,
                          log_path: Path) -> str:
    """Restore a previous version of a file from the evolution log.

    Args:
        file_path: Path to the working file (will be overwritten).
        target_version: Version string like "v1.0".
        log_path: Path to evolution_log.json.

    Returns:
        The restored source code as a string.

    Raises:
        KeyError: If the target version is not in the log.
    """
    log = load_log(log_path)
    snapshot = log["snapshots"].get(target_version)
    if snapshot is None:
        raise KeyError(f"Version {target_version} not found in log")
    snapshot_path = log_path.parent / snapshot["source_path"]
    source = snapshot_path.read_text()
    file_path.write_text(source)
    return source
```

### 6.3 Diff between versions

```python
def diff_versions(log_path: Path, version_a: str,
                   version_b: str) -> str:
    """Return a unified diff between two versions."""
    import difflib
    log = load_log(log_path)
    snap_a = log["snapshots"][version_a]
    snap_b = log["snapshots"][version_b]
    source_a = (log_path.parent / snap_a["source_path"]).read_text().splitlines()
    source_b = (log_path.parent / snap_b["source_path"]).read_text().splitlines()
    return "\n".join(difflib.unified_diff(
        source_a, source_b,
        fromfile=version_a, tofile=version_b,
        lineterm="",
    ))
```

---

## 7. Memory File Access Patterns

The memory system follows three strict access patterns: read on startup, backup before write, write atomically after each evolution.

### 7.1 Read on startup

```python
def load_log(log_path: Path) -> dict:
    """Load the evolution log, returning an empty structure if absent."""
    if not log_path.exists():
        return {
            "schema_version": "1.0",
            "file_path": "",
            "first_evolved": None,
            "last_evolved": None,
            "current_version": None,
            "evolution_log": [],
            "patterns_learned": {
                "common_bugs": {},
                "effective_upgrades": {},
                "overused_names": [],
                "overused_acronyms": [],
                "version_count": 0,
                "total_bugs_fixed": 0,
                "total_upgrades_applied": 0,
                "average_novelty_score": 0.0,
            },
            "snapshots": {},
        }
    with open(log_path) as f:
        return json.load(f)
```

### 7.2 Backup before write

```python
def backup_log(log_path: Path) -> Path:
    """Copy the log to a backup file before mutating it."""
    if not log_path.exists():
        return log_path
    backup_path = log_path.with_suffix(
        f".bak.{datetime.now().strftime('%Y%m%d%H%M%S')}.json"
    )
    shutil.copy2(log_path, backup_path)
    # Keep only the most recent 5 backups
    backups = sorted(log_path.parent.glob(f"{log_path.stem}.bak.*.json"))
    for old in backups[:-5]:
        old.unlink()
    return backup_path
```

### 7.3 Atomic write after each evolution

```python
def save_log(log_path: Path, log: dict) -> None:
    """Write the log atomically (write to temp, then rename)."""
    backup_log(log_path)
    tmp_path = log_path.with_suffix(".tmp")
    with open(tmp_path, "w") as f:
        json.dump(log, f, indent=2, sort_keys=True)
    os.replace(tmp_path, log_path)  # Atomic on POSIX
```

---

## 8. Memory Manager (Python Implementation)

```python
"""Evolver memory system: manages the evolution log."""
from __future__ import annotations
import hashlib
import json
import os
import shutil
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class EvolutionEntry:
    """One evolution run, ready to be appended to the log."""
    version: str
    version_id: str
    timestamp: str
    input_hash: str
    output_hash: str
    bugs_found: int
    bugs_fixed: int
    bugs_by_severity: dict[str, int] = field(default_factory=dict)
    bug_types_found: list[str] = field(default_factory=list)
    upgrades_applied: list[str] = field(default_factory=list)
    upgrade_axes: dict[str, int] = field(default_factory=dict)
    novelty_score: float = 0.0
    naming: str = ""
    naming_acronym: str = ""
    structure_changes: list[str] = field(default_factory=list)
    performance_change: dict[str, float] = field(default_factory=dict)
    metrics_delta: dict[str, dict[str, float]] = field(default_factory=dict)
    evolution_report_path: str = ""
    evolved_file_path: str = ""


class MemoryManager:
    """Manages reading, writing, and querying the evolution log."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path)
        self.snapshots_dir = self.log_path.parent / "snapshots"
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        self.log = self._load_or_init()

    # ── Public API ────────────────────────────────────────────────

    def record_evolution(self, entry: EvolutionEntry,
                          source: str) -> None:
        """Append an evolution entry and persist a source snapshot."""
        snapshot_path = self._save_snapshot(entry.version_id, source)
        self.log["evolution_log"].append(asdict(entry))
        self.log["snapshots"][entry.version] = {
            "version_id": entry.version_id,
            "timestamp": entry.timestamp,
            "source_path": str(snapshot_path.relative_to(self.log_path.parent)),
            "source_hash": entry.output_hash,
            "byte_length": len(source.encode("utf-8")),
            "line_count": source.count("\n") + 1,
        }
        self.log["current_version"] = entry.version
        self.log["last_evolved"] = entry.timestamp
        if not self.log["first_evolved"]:
            self.log["first_evolved"] = entry.timestamp
        self._update_patterns(entry)
        self._save()

    def get_previous_sources(self) -> list[str]:
        """Return all previous source codes (for novelty scoring)."""
        sources = []
        for snap in self.log["snapshots"].values():
            path = self.log_path.parent / snap["source_path"]
            if path.exists():
                sources.append(path.read_text())
        return sources

    def get_overused_names(self) -> set[str]:
        return set(self.log["patterns_learned"].get("overused_names", []))

    def get_overused_acronyms(self) -> set[str]:
        return set(self.log["patterns_learned"].get("overused_acronyms", []))

    def get_common_bugs(self, threshold: int = 3) -> dict[str, int]:
        counts: dict[str, int] = {}
        for entry in self.log["evolution_log"]:
            for bug in entry.get("bug_types_found", []):
                counts[bug] = counts.get(bug, 0) + 1
        return {b: c for b, c in counts.items() if c >= threshold}

    def get_effective_upgrades(self, min_runs: int = 2) -> dict[str, float]:
        deltas: dict[str, list[float]] = {}
        for entry in self.log["evolution_log"]:
            for upgrade in entry.get("upgrades_applied", []):
                key = upgrade.split(":")[0]
                perf = entry.get("performance_change", {})
                deltas.setdefault(key, []).append(
                    perf.get("delta_percent", 0)
                )
        return {
            u: sum(d) / len(d)
            for u, d in deltas.items()
            if len(d) >= min_runs and sum(d) / len(d) > 0
        }

    def already_applied(self, input_hash: str,
                         upgrade_signature: str) -> bool:
        for entry in self.log["evolution_log"]:
            if entry.get("input_hash") != input_hash:
                continue
            for applied in entry.get("upgrades_applied", []):
                if compute_upgrade_signature({"upgrade": applied}) == upgrade_signature:
                    return True
        return False

    def rollback(self, target_version: str, file_path: Path) -> str:
        snap = self.log["snapshots"].get(target_version)
        if snap is None:
            raise KeyError(f"Version {target_version} not found in log")
        snap_path = self.log_path.parent / snap["source_path"]
        source = snap_path.read_text()
        file_path.write_text(source)
        return source

    def next_version(self, current_version: str | None,
                      major: bool = False, minor: bool = True) -> str:
        """Compute the next semantic version."""
        if current_version is None:
            return "v1.0"
        parts = current_version.lstrip("v").split(".")
        major_n, minor_n = int(parts[0]), int(parts[1])
        if major:
            return f"v{major_n + 1}.0"
        if minor:
            return f"v{major_n}.{minor_n + 1}"
        return current_version

    # ── Internal helpers ─────────────────────────────────────────

    def _load_or_init(self) -> dict:
        if not self.log_path.exists():
            return self._init_log()
        with open(self.log_path) as f:
            return json.load(f)

    def _init_log(self) -> dict:
        return {
            "schema_version": "1.0",
            "file_path": "",
            "first_evolved": None,
            "last_evolved": None,
            "current_version": None,
            "evolution_log": [],
            "patterns_learned": {
                "common_bugs": {},
                "effective_upgrades": {},
                "overused_names": [],
                "overused_acronyms": [],
                "version_count": 0,
                "total_bugs_fixed": 0,
                "total_upgrades_applied": 0,
                "average_novelty_score": 0.0,
            },
            "snapshots": {},
        }

    def _save(self) -> None:
        self._backup()
        tmp = self.log_path.with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(self.log, f, indent=2, sort_keys=True)
        os.replace(tmp, self.log_path)

    def _backup(self) -> None:
        if not self.log_path.exists():
            return
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        backup = self.log_path.with_suffix(f".bak.{ts}.json")
        shutil.copy2(self.log_path, backup)
        backups = sorted(self.log_path.parent.glob(
            f"{self.log_path.stem}.bak.*.json"
        ))
        for old in backups[:-5]:
            old.unlink()

    def _save_snapshot(self, version_id: str, source: str) -> Path:
        path = self.snapshots_dir / f"{version_id}.py"
        path.write_text(source)
        return path

    def _update_patterns(self, entry: EvolutionEntry) -> None:
        p = self.log["patterns_learned"]
        for bug in entry.bug_types_found:
            p["common_bugs"][bug] = p["common_bugs"].get(bug, 0) + 1
        for upgrade in entry.upgrades_applied:
            key = upgrade.split(":")[0]
            deltas = p["effective_upgrades"].setdefault(key, [])
            deltas.append(entry.performance_change.get("delta_percent", 0))
        if entry.naming:
            p["overused_names"].append(entry.naming)
        if entry.naming_acronym:
            p["overused_acronyms"].append(entry.naming_acronym)
        p["version_count"] = len(self.log["evolution_log"])
        p["total_bugs_fixed"] += entry.bugs_fixed
        p["total_upgrades_applied"] += len(entry.upgrades_applied)
        scores = [e["novelty_score"] for e in self.log["evolution_log"]]
        p["average_novelty_score"] = sum(scores) / len(scores) if scores else 0.0


# Module-level utilities

def compute_input_hash(source: str) -> str:
    return "sha256:" + hashlib.sha256(source.encode("utf-8")).hexdigest()


def compute_upgrade_signature(upgrade: dict) -> str:
    canonical = json.dumps(upgrade, sort_keys=True)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
```

---

## 9. Memory System Execution Order

```
1. On startup:
   a. Read evolution_log.json from disk
   b. If absent, initialize empty structure
   c. Load patterns_learned into memory
   d. Load common_bugs, effective_upgrades, overused_names
       ↓
2. During debug stage:
   a. Pre-scan for bugs in common_bugs (fast path)
   b. General detection (slow path)
       ↓
3. During upgrade stage:
   a. Apply upgrades in effective_upgrades first
   b. Apply general upgrades second
   c. For each upgrade, check already_applied() — skip if true
       ↓
4. During uniqueness stage:
   a. Generate name with constraints from overused_names
   b. Compute novelty against get_previous_sources()
       ↓
5. After evolution:
   a. Validate progressive complexity
   b. Save snapshot of new source
   c. Append entry to evolution_log
   d. Update patterns_learned
   e. Backup log, write atomically
```

### What the memory system does NOT do

- It does not delete previous versions. Snapshots accumulate forever (or until manually pruned).
- It does not share state between files. Each file has its own `evolution_log.json`.
- It does not execute code. Memory is pure data.
- It does not lower the novelty threshold to accept a borderline version.
- It does not bypass the progressive-complexity check.

### Integration with the other stages

The memory system is read at three points: (1) during debug stage startup, to load `common_bugs`; (2) during upgrade stage startup, to load `effective_upgrades`; (3) during uniqueness stage startup, to load `overused_names`. It is written exactly once, after all four stages complete. This read-three-write-once pattern keeps the engine fast and the log consistent.

The memory system is what makes evolver **improve over time**. Without it, evolver is a linter. With it, evolver is a learning system that gets better with every run.
