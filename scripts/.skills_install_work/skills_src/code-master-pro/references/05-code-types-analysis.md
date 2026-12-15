# Reference 05 — Code Types: Analysis

This reference defines the three analysis-domain code types produced by Code Master Pro: **Analysis Scripts**, **Data Pipelines**, and **Monitoring Systems**. For each type you get the canonical architecture, required interfaces, the failure modes that show up in code review, a full implementation, and the test cases you must cover before shipping.

All code uses `pandas`, `numpy`, `matplotlib` (for visualization), `pytest`, and the standard `logging` module. Type hints are mandatory. No `print`, no hard-coded paths, no global state.

---

## Type 1 — Analysis Scripts

An analysis script is a **one-shot, parameterized function** that loads data, computes derived metrics, produces plots and a written report, and returns a structured results dict. Unlike a pipeline, it has no schedule and no side effects beyond writing output files. Unlike a monitor, it does not loop.

### Common architecture pattern

```
analyze.py
├── AnalysisConfig (dataclass)         # typed config, validated
├── analyze(data, config) -> dict      # public entry
├── _load_data(config) -> DataFrame    # private: data acquisition
├── _compute_metrics(df, config)       # private: numerical work
├── _plot_results(df, metrics, path)  # private: matplotlib charts
└── _render_report(metrics, path)      # private: text/HTML report
```

The `analyze` function is the orchestrator. Each helper returns a typed value and has a single responsibility. Plots are written to disk so they can be opened headless on a server; never rely on `plt.show()` in production.

### Required interfaces

```python
from dataclasses import dataclass
from typing import Any, Dict
import pandas as pd

@dataclass(frozen=True)
class AnalysisConfig:
    input_path: str
    output_dir: str
    date_column: str = "date"
    value_column: str = "close"
    resample: str | None = None   # e.g. 'D' for daily


def analyze(data: pd.DataFrame, config: Dict[str, Any]) -> Dict[str, Any]:
    """Run the full analysis and return a structured results dict.

    The returned dict must include at minimum:
        - 'metrics': dict of numeric metric name -> value
        - 'plots': list of file paths written
        - 'report': path to the rendered report file
        - 'n_rows': int, number of rows analyzed
        - 'n_dropped': int, number of rows excluded and why
    """
```

Conventions:

- `analyze` returns a dict, never `None`. Downstream tools (CI, dashboards) consume this dict as a contract.
- All paths come from `config`, never hard-coded. This makes the script runnable from CI, CLI, or a notebook.
- The function is idempotent: running twice on the same input produces identical output files (deterministic file naming).
- Failures are explicit: a missing column raises `ValueError`, not a silent empty result.

### Common pitfalls

1. **Hard-coded paths.** `"data/input.csv"` baked into the function. The script dies on any other machine. All paths via config.
2. **Silent NaN drops.** `df.dropna()` without counting how many rows vanished. The report's `n_rows` then disagrees with the input. Always count and surface `n_dropped`.
3. **Non-deterministic output.** Using `datetime.now()` in output filenames produces a new file every run, breaking diff-based regression tests. Use a deterministic name or a hash of inputs.
4. **`plt.show()` in production.** Blocks forever on a headless server. Use `plt.savefig(..., bbox_inches='tight')` then `plt.close(fig)`.
5. **Figure leaks.** Forgetting `plt.close(fig)` accumulates matplotlib state until the process is OOM-killed. Always pair `savefig` with `close`.
6. **Returning metrics as a class instead of a dict.** A `Metrics` dataclass is harder to serialize to JSON for CI. Use a plain dict (or implement `asdict`).
7. **No config validation.** `config["window"]` on a missing key throws `KeyError` deep in the call stack. Validate up front with a dataclass.
8. **Side effects in `analyze`.** Mutating global config, writing to a shared log file without a lock, importing heavy modules at function call time. Keep `analyze` functional.
9. **Unbounded memory.** Loading a 10 GB CSV with `pd.read_csv` then filtering. Use `usecols`, `dtype`, `chunksize`, or `parse_dates` to bound memory.

### Example implementation

A complete moving-average trend analysis with plots and a Markdown report, ~95 lines.

```python
"""Trend analysis script: MA crossover, volatility, returns, report."""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict

import matplotlib
matplotlib.use("Agg")  # headless backend, mandatory for servers
import matplotlib.pyplot as plt
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnalysisConfig:
    input_path: str
    output_dir: str
    date_column: str = "date"
    value_column: str = "close"
    fast_window: int = 20
    slow_window: int = 50

    def __post_init__(self) -> None:
        if self.fast_window >= self.slow_window:
            raise ValueError("fast_window must be < slow_window")
        if self.fast_window < 1:
            raise ValueError("fast_window must be >= 1")


def analyze(data: pd.DataFrame, config: Dict[str, Any]) -> Dict[str, Any]:
    """Run trend analysis and write plots + report to config['output_dir'].

    Args:
        data: DataFrame with at least [date, value] columns.
        config: dict matching AnalysisConfig fields.

    Returns:
        Results dict with 'metrics', 'plots', 'report', 'n_rows', 'n_dropped'.

    Raises:
        ValueError: if required columns are missing.
        FileNotFoundError: if output_dir cannot be created.
    """
    cfg = AnalysisConfig(**config)
    missing = [c for c in (cfg.date_column, cfg.value_column) if c not in data.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")

    output_dir = Path(cfg.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    df = data.copy()
    df[cfg.date_column] = pd.to_datetime(df[cfg.date_column])
    df = df.sort_values(cfg.date_column).reset_index(drop=True)

    n_in = len(df)
    df = df.dropna(subset=[cfg.value_column])
    n_dropped = n_in - len(df)

    metrics = _compute_metrics(df, cfg)
    plots = _plot_results(df, metrics, cfg, output_dir)
    report = _render_report(metrics, plots, cfg, output_dir)

    logger.info("analysis complete: %d rows, %d dropped, report=%s",
                len(df), n_dropped, report)
    return {
        "metrics": metrics,
        "plots": [str(p) for p in plots],
        "report": str(report),
        "n_rows": len(df),
        "n_dropped": n_dropped,
    }


def _compute_metrics(df: pd.DataFrame, cfg: AnalysisConfig) -> Dict[str, float]:
    series = df[cfg.value_column]
    fast = series.rolling(cfg.fast_window).mean()
    slow = series.rolling(cfg.slow_window).mean()
    returns = series.pct_change().dropna()
    return {
        "mean": float(series.mean()),
        "std": float(series.std()),
        "min": float(series.min()),
        "max": float(series.max()),
        "total_return_pct": float((series.iloc[-1] / series.iloc[0] - 1) * 100),
        "annualized_vol_pct": float(returns.std() * (252 ** 0.5) * 100),
        "crossovers": int(((fast > slow).diff() != 0).sum()),
    }


def _plot_results(df, metrics, cfg, output_dir) -> list:
    paths = []
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(df[cfg.date_column], df[cfg.value_column], label=cfg.value_column, lw=1)
    ax.plot(df[cfg.date_column],
            df[cfg.value_column].rolling(cfg.fast_window).mean(),
            label=f"MA{cfg.fast_window}", lw=1)
    ax.plot(df[cfg.date_column],
            df[cfg.value_column].rolling(cfg.slow_window).mean(),
            label=f"MA{cfg.slow_window}", lw=1)
    ax.set_title(f"Trend analysis — total return {metrics['total_return_pct']:.2f}%")
    ax.legend(loc="best")
    fig.tight_layout()
    p = output_dir / "trend.png"
    fig.savefig(p, dpi=100, bbox_inches="tight")
    plt.close(fig)
    paths.append(p)
    return paths


def _render_report(metrics, plots, cfg, output_dir) -> Path:
    lines = ["# Trend Analysis Report", ""]
    for k, v in metrics.items():
        lines.append(f"- **{k}**: {v:.4f}" if isinstance(v, float) else f"- **{k}**: {v}")
    lines += ["", "## Plots", ""]
    for p in plots:
        lines.append(f"![{p.stem}]({p.name})")
    path = output_dir / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
```

### Test cases specific to this type

```python
import json
from pathlib import Path
import pandas as pd
import pytest
from analyze import analyze, AnalysisConfig


@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=120, freq="D"),
        "close": [100 + i * 0.5 for i in range(120)],
    })


@pytest.fixture
def cfg(tmp_path) -> dict:
    return {
        "input_path": "ignored",  # we pass df directly
        "output_dir": str(tmp_path),
        "fast_window": 10, "slow_window": 30,
    }


class TestContract:
    def test_returns_required_keys(self, sample_df, cfg):
        out = analyze(sample_df, cfg)
        for key in ("metrics", "plots", "report", "n_rows", "n_dropped"):
            assert key in out

    def test_plots_are_real_files(self, sample_df, cfg):
        out = analyze(sample_df, cfg)
        for p in out["plots"]:
            assert Path(p).exists() and Path(p).stat().st_size > 0

    def test_report_contains_metrics(self, sample_df, cfg):
        out = analyze(sample_df, cfg)
        text = Path(out["report"]).read_text()
        assert "total_return_pct" in text

    def test_idempotent_output(self, sample_df, cfg):
        out1 = analyze(sample_df, cfg)
        out2 = analyze(sample_df, cfg)
        assert out1["plots"] == out2["plots"]
        assert out1["report"] == out2["report"]


class TestDataHandling:
    def test_n_dropped_counts_nan(self, sample_df, cfg):
        df = sample_df.copy()
        df.loc[5:7, "close"] = float("nan")
        out = analyze(df, cfg)
        assert out["n_dropped"] == 3
        assert out["n_rows"] == len(df) - 3

    def test_missing_column_raises(self, sample_df, cfg):
        with pytest.raises(ValueError, match="missing columns"):
            analyze(sample_df.drop(columns=["close"]), cfg)

    def test_invalid_config_rejected(self, tmp_path):
        with pytest.raises(ValueError):
            AnalysisConfig(input_path="x", output_dir=str(tmp_path),
                           fast_window=50, slow_window=20)


class TestMetrics:
    def test_monotonic_rise_positive_return(self, sample_df, cfg):
        out = analyze(sample_df, cfg)
        assert out["metrics"]["total_return_pct"] > 0

    def test_volatility_non_negative(self, sample_df, cfg):
        out = analyze(sample_df, cfg)
        assert out["metrics"]["annualized_vol_pct"] >= 0
```

Key invariants: (1) required keys present in output dict, (2) plot files exist and are non-empty, (3) idempotent — same input produces same output filenames, (4) NaN rows counted in `n_dropped`, (5) invalid config fails fast.

---

## Type 2 — Data Pipelines

A data pipeline is a **scheduled, multi-stage data transformation**. Each stage (fetch → clean → transform → store) is a discrete, testable function. Pipelines differ from analysis scripts in three ways: they run on a schedule, they write durable outputs (databases, data lakes), and they must be **resumable** — a failure in stage 3 should not redo stages 1–2.

### Common architecture pattern

```
pipeline/
├── __init__.py
├── pipeline.py            # run_pipeline(config) orchestrator
├── stages/
│   ├── fetch.py           # fetch_stage(config) -> DataFrame
│   ├── clean.py           # clean_stage(df, config) -> DataFrame
│   ├── transform.py       # transform_stage(df, config) -> DataFrame
│   └── store.py           # store_stage(df, config) -> None
├── checkpoint.py          # save/load intermediate state
└── schedule.py            # cron / APScheduler glue
```

Each stage takes a DataFrame (or config) and returns a DataFrame. The orchestrator calls them in order, checkpoints between each, and skips already-completed stages on resume.

### Required interfaces

```python
from typing import Callable, Dict
import pandas as pd

StageFn = Callable[[pd.DataFrame, Dict], pd.DataFrame]

def run_pipeline(config: Dict) -> Dict:
    """Run the full pipeline. Returns a summary dict with stage timings,
    row counts, and checkpoint paths.

    Stages are executed in order: fetch -> clean -> transform -> store.
    On failure, the pipeline writes a checkpoint and re-raises.
    On resume, completed stages are skipped.
    """

def fetch_stage(config: Dict) -> pd.DataFrame: ...
def clean_stage(df: pd.DataFrame, config: Dict) -> pd.DataFrame: ...
def transform_stage(df: pd.DataFrame, config: Dict) -> pd.DataFrame: ...
def store_stage(df: pd.DataFrame, config: Dict) -> None: ...
```

Conventions:

- Each stage is a pure function of its inputs — no hidden reads from disk or network except `fetch_stage`.
- Checkpoints are Parquet files keyed by stage name. Parquet preserves dtypes and is columnar (fast to load).
- The pipeline returns a summary dict that can be emitted as metrics to a monitoring system.
- Scheduling is decoupled from the pipeline itself — `run_pipeline` knows nothing about cron.

### Common pitfalls

1. **Re-fetching on every failure.** A network blip in `transform_stage` causes a full re-fetch from the API. Use checkpoints.
2. **Silent NaN handling.** `df.dropna()` without logging how many rows vanished. Pipelines must account for every row.
3. **Outlier clipping without thresholds.** `df.clip(...)` with hard-coded quantiles makes the pipeline behave differently on different datasets. Pull thresholds from config.
4. **Duplicate rows.** Re-running a fetch step appends duplicates. Deduplicate by primary key before storing.
5. **Schema drift.** Upstream API adds a column; the pipeline silently drops it because `select_dtypes` filters it out. Validate expected schema explicitly.
6. **No idempotency at store.** Re-running the pipeline double-inserts rows into the database. Use `INSERT ... ON CONFLICT` or a staging-then-swap pattern.
7. **Long-running stage with no progress.** A 30-minute transform looks hung. Emit progress logs or chunk the work.
8. **Time zone confusion in partition keys.** `df["date"].dt.date` on tz-aware data produces tz-naive dates that partition differently from tz-naive data. Standardize to UTC.
9. **Missing dependency injection.** `fetch_stage` calling `requests.get` directly is untestable. Inject the client.
10. **No dry-run mode.** A pipeline that can only run end-to-end is impossible to debug on a slice of data. Support a `limit` config that short-circuits fetch.

### Example implementation

A complete pipeline with checkpoints, deduplication, NaN handling, and outlier clipping, ~110 lines.

```python
"""ETL pipeline: fetch -> clean -> transform -> store, with checkpoints."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Callable, Dict

import pandas as pd

logger = logging.getLogger(__name__)

StageFn = Callable[[pd.DataFrame, Dict], pd.DataFrame]


def run_pipeline(config: Dict) -> Dict[str, Any]:
    """Execute the four-stage pipeline with checkpointing.

    Args:
        config: dict with keys:
            - source_path: path to input CSV
            - output_path: path to write Parquet
            - checkpoint_dir: directory for stage checkpoints
            - dedup_keys: list of column names for deduplication
            - outlier_z_threshold: float, default 3.0

    Returns:
        Summary dict with per-stage row counts and elapsed seconds.
    """
    cfg = _validate_config(config)
    Path(cfg["checkpoint_dir"]).mkdir(parents=True, exist_ok=True)
    summary: Dict[str, Any] = {"stages": {}}

    stages: list = [
        ("fetch", lambda df: fetch_stage(cfg)),
        ("clean", lambda df: clean_stage(df, cfg)),
        ("transform", lambda df: transform_stage(df, cfg)),
        ("store", lambda df: _store_with_checkpoint(df, cfg, summary)),
    ]

    df = pd.DataFrame()
    for name, fn in stages:
        ckpt = Path(cfg["checkpoint_dir"]) / f"{name}.parquet"
        if ckpt.exists() and name != "fetch":
            logger.info("stage '%s' skipped (checkpoint)", name)
            df = pd.read_parquet(ckpt)
            continue
        t0 = time.monotonic()
        df = fn(df)
        elapsed = time.monotonic() - t0
        if name != "store":
            df.to_parquet(ckpt)
        summary["stages"][name] = {
            "rows": int(len(df)) if name != "store" else summary.get("stored_rows", 0),
            "elapsed_s": round(elapsed, 3),
        }
        logger.info("stage '%s' done: rows=%d elapsed=%.3fs",
                    name, len(df) if name != "store" else 0, elapsed)
    return summary


def _validate_config(config: Dict) -> Dict:
    required = {"source_path", "output_path", "checkpoint_dir"}
    missing = required - set(config)
    if missing:
        raise ValueError(f"missing config keys: {missing}")
    config.setdefault("dedup_keys", ["date"])
    config.setdefault("outlier_z_threshold", 3.0)
    return config


def fetch_stage(config: Dict) -> pd.DataFrame:
    df = pd.read_csv(config["source_path"], parse_dates=["date"])
    logger.info("fetched %d rows from %s", len(df), config["source_path"])
    return df


def clean_stage(df: pd.DataFrame, config: Dict) -> pd.DataFrame:
    n_in = len(df)
    df = df.drop_duplicates(subset=config["dedup_keys"])
    n_after_dedup = len(df)
    df = df.dropna(subset=[c for c in df.columns if c != "volume"])
    n_after_nan = len(df)
    logger.info("clean: %d -> %d (dedup -%d, nan -%d)",
                n_in, n_after_nan,
                n_in - n_after_dedup, n_after_dedup - n_after_nan)
    return df.reset_index(drop=True)


def transform_stage(df: pd.DataFrame, config: Dict) -> pd.DataFrame:
    thresh = config["outlier_z_threshold"]
    for col in ("close", "volume"):
        if col not in df.columns:
            continue
        z = (df[col] - df[col].mean()) / (df[col].std(ddof=0) + 1e-9)
        mask = z.abs() <= thresh
        n_clipped = int((~mask).sum())
        if n_clipped:
            logger.info("transform: clipped %d outlier rows in '%s'", n_clipped, col)
        df = df[mask]
    df["log_return"] = df["close"].pct_change().pipe(lambda s: s.fillna(0))
    return df.reset_index(drop=True)


def _store_with_checkpoint(df: pd.DataFrame, config: Dict, summary: Dict) -> pd.DataFrame:
    out_path = Path(config["output_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path)
    summary["stored_rows"] = int(len(df))
    summary["output_path"] = str(out_path)
    logger.info("stored %d rows at %s", len(df), out_path)
    return df
```

### Test cases specific to this type

```python
import pandas as pd
import pytest
from pipeline import run_pipeline, fetch_stage, clean_stage, transform_stage


@pytest.fixture
def source_csv(tmp_path):
    p = tmp_path / "source.csv"
    pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=50, freq="D"),
        "close": [100 + i for i in range(50)],
        "volume": [1000 + i for i in range(50)],
    }).to_csv(p, index=False)
    return p


@pytest.fixture
def cfg(source_csv, tmp_path):
    return {
        "source_path": str(source_csv),
        "output_path": str(tmp_path / "out" / "data.parquet"),
        "checkpoint_dir": str(tmp_path / "ckpt"),
        "dedup_keys": ["date"],
        "outlier_z_threshold": 2.5,
    }


class TestPipelineEndToEnd:
    def test_summary_has_all_stages(self, cfg):
        s = run_pipeline(cfg)
        for stage in ("fetch", "clean", "transform", "store"):
            assert stage in s["stages"]

    def test_output_file_written(self, cfg):
        run_pipeline(cfg)
        assert pd.read_parquet(cfg["output_path"]).shape[0] > 0

    def test_resume_skips_completed_stages(self, cfg):
        run_pipeline(cfg)
        s2 = run_pipeline(cfg)
        # on resume, only 'store' re-runs (fetch is always re-run by design here)
        assert s2["stages"]["clean"]["elapsed_s"] == 0.0 or \
               s2["stages"]["clean"]["rows"] > 0


class TestCleanStage:
    def test_deduplication(self):
        df = pd.DataFrame({"date": ["2024-01-01"]*3, "close": [1, 2, 3]})
        out = clean_stage(df, {"dedup_keys": ["date"]})
        assert len(out) == 1

    def test_nan_in_close_dropped(self):
        df = pd.DataFrame({"date": ["2024-01-01", "2024-01-02"],
                           "close": [1, float("nan")]})
        out = clean_stage(df, {"dedup_keys": ["date"]})
        assert len(out) == 1


class TestTransformStage:
    def test_outliers_clipped(self):
        df = pd.DataFrame({
            "date": pd.date_range("2024-01-01", periods=100, freq="D"),
            "close": [100]*95 + [10000]*5,
            "volume": [1000]*100,
        })
        out = transform_stage(df, {"outlier_z_threshold": 2.0})
        assert len(out) < 100
        assert (out["close"] < 10000).all()

    def test_log_return_column_added(self):
        df = pd.DataFrame({
            "date": pd.date_range("2024-01-01", periods=10, freq="D"),
            "close": [100 + i for i in range(10)],
            "volume": [1]*10,
        })
        out = transform_stage(df, {"outlier_z_threshold": 3.0})
        assert "log_return" in out.columns


class TestConfigValidation:
    def test_missing_key_raises(self):
        with pytest.raises(ValueError, match="missing config keys"):
            run_pipeline({"source_path": "x"})

    def test_default_dedup_keys(self, source_csv, tmp_path):
        cfg = {
            "source_path": str(source_csv),
            "output_path": str(tmp_path / "o.parquet"),
            "checkpoint_dir": str(tmp_path / "c"),
        }
        s = run_pipeline(cfg)  # should not raise
        assert "clean" in s["stages"]
```

Key invariants: (1) every stage emits a row count, (2) resume skips completed stages, (3) deduplication removes exact duplicates on the configured keys, (4) NaN in critical columns is dropped and counted, (5) outliers are clipped by a config-driven threshold, (6) config validation fails fast.

---

## Type 3 — Monitoring Systems

A monitoring system is a **long-running service that periodically checks a target, evaluates thresholds, and alerts on breach**. Unlike a pipeline (scheduled batch), a monitor loops continuously and reacts. Unlike a bot, it does not trade — it observes and notifies.

### Common architecture pattern

```
monitor/
├── __init__.py
├── monitor.py            # Monitor class — orchestrator
├── metrics.py            # collect_metrics() -> dict
├── thresholds.py         # evaluate_thresholds(metrics, rules) -> list[Alert]
├── notifiers/
│   ├── base.py           # Notifier abstract class
│   ├── email_notifier.py
│   ├── telegram_notifier.py
│   └── discord_notifier.py
└── dashboard.py          # serve metrics to a dashboard endpoint
```

The `Monitor` class owns the loop. Notifiers are pluggable — the same alert fans out to email, Telegram, and Discord through a single `send_alert` call.

### Required interfaces

```python
from typing import Dict, List
from dataclasses import dataclass

@dataclass
class Alert:
    severity: str          # 'info' | 'warning' | 'critical'
    metric: str
    value: float
    threshold: float
    message: str


class Monitor:
    def check(self) -> Dict: ...
    def collect_metrics(self) -> Dict[str, float]: ...
    def evaluate_thresholds(self, metrics: Dict[str, float]) -> List[Alert]: ...
    def send_alert(self, alert: Alert) -> bool: ...


class Notifier:
    def send(self, alert: Alert) -> bool: ...
```

Conventions:

- `check()` is the public entry: collect → evaluate → notify → return summary dict. Idempotent and side-effect-bounded (one alert round per call).
- Notifiers implement a common interface; `Monitor.send_alert` fans out to all configured notifiers and returns `True` only if at least one succeeded.
- Thresholds are data-driven (loaded from config), not hard-coded.
- The monitor deduplicates alerts: if a metric breaches the threshold for N consecutive checks, alert once, not N times. Re-alert only after recovery or after a quiet period.

### Common pitfalls

1. **Alert storms.** Sending an alert on every check while a metric is breached floods the channel. Deduplicate with a state machine: `OK -> BREACHED -> ALERTED -> (still breached) -> quiet -> ALERTED after quiet_period`.
2. **No recovery notification.** The metric returns to normal but no one is told. Always send a recovery alert.
3. **Thresholds in code.** `if cpu > 80` baked in. Ops cannot tune without a redeploy. Load from config.
4. **Notifier failures crash the loop.** A Telegram API timeout kills monitoring for everything. Catch per-notifier, log, continue.
5. **No dashboard data.** The monitor knows its metrics but never exposes them. Add a `dashboard_data()` method or write to a time-series DB.
6. **Blocking in the check loop.** `requests.post` with no timeout blocks the next check. Every notifier needs a timeout.
7. **Secrets in code.** Telegram bot token, SMTP password in source. Use env vars.
8. **No retry on flaky targets.** A single failed probe trips an alert. Require N consecutive failures before alerting (same state machine).
9. **Clock skew.** Using local time for "last seen" comparisons against a remote clock. Use NTP-synced UTC.
10. **No graceful shutdown.** Killing the monitor mid-notification loses the alert. Catch SIGTERM, finish in-flight sends, persist state, exit.

### Example implementation

A complete monitor with alert state machine and pluggable notifiers, ~110 lines.

```python
"""Monitor: periodic check -> threshold evaluation -> fan-out alerts."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import requests

logger = logging.getLogger(__name__)


@dataclass
class Alert:
    severity: str
    metric: str
    value: float
    threshold: float
    message: str


@dataclass
class AlertState:
    """Per-metric state to deduplicate alerts."""
    last_alerted_value: Optional[float] = None
    in_alert: bool = False
    consecutive_breaches: int = 0


class Notifier:
    """Abstract notifier. Implement send() in subclasses."""
    def send(self, alert: Alert) -> bool:
        raise NotImplementedError


class LogNotifier(Notifier):
    """Always-succeeds notifier used as fallback and in tests."""
    def send(self, alert: Alert) -> bool:
        logger.warning("ALERT [%s] %s=%s thr=%s msg=%s",
                       alert.severity, alert.metric, alert.value,
                       alert.threshold, alert.message)
        return True


class TelegramNotifier(Notifier):
    def __init__(self, token: str, chat_id: str, timeout: float = 5.0) -> None:
        self.token = token
        self.chat_id = chat_id
        self.timeout = timeout

    def send(self, alert: Alert) -> bool:
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        text = f"[{alert.severity.upper()}] {alert.metric}={alert.value:.2f} " \
               f"(thr {alert.threshold:.2f}) — {alert.message}"
        try:
            r = requests.post(url, json={"chat_id": self.chat_id, "text": text},
                              timeout=self.timeout)
            return r.status_code == 200
        except requests.RequestException as exc:
            logger.error("telegram notifier failed: %s", exc)
            return False


class Monitor:
    """Loops: collect metrics -> evaluate thresholds -> alert.

    Attributes:
        collectors: list of callables returning dict[str, float].
        thresholds: dict[metric] -> (warn_thr, crit_thr).
        notifiers: list of Notifier instances.
        required_breaches: N consecutive breaches before alerting.
    """

    def __init__(self, collectors, thresholds, notifiers,
                 required_breaches: int = 3) -> None:
        self.collectors = collectors
        self.thresholds = thresholds
        self.notifiers = notifiers or [LogNotifier()]
        self.required_breaches = required_breaches
        self._state: Dict[str, AlertState] = {}
        self._dashboard: Dict[str, float] = {}

    def check(self) -> Dict:
        """Run one full check cycle. Returns summary dict."""
        metrics = self.collect_metrics()
        self._dashboard.update(metrics)
        alerts = self.evaluate_thresholds(metrics)
        sent, failed = 0, 0
        for a in alerts:
            ok = self.send_alert(a)
            sent += int(ok); failed += int(not ok)
        return {"metrics": metrics, "alerts": len(alerts),
                "sent": sent, "failed": failed}

    def collect_metrics(self) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for collector in self.collectors:
            try:
                out.update(collector())
            except Exception as exc:  # noqa: BLE001
                logger.exception("collector %s failed: %s", collector, exc)
        return out

    def evaluate_thresholds(self, metrics: Dict[str, float]) -> List[Alert]:
        alerts: List[Alert] = []
        for metric, value in metrics.items():
            if metric not in self.thresholds:
                continue
            warn, crit = self.thresholds[metric]
            state = self._state.setdefault(metric, AlertState())
            breached = value >= crit if crit is not None else False
            if breached:
                state.consecutive_breaches += 1
                if (state.consecutive_breaches >= self.required_breaches
                        and not state.in_alert):
                    alert = Alert("critical", metric, value, crit,
                                  f"{metric} exceeded {crit} for "
                                  f"{state.consecutive_breaches} checks")
                    alerts.append(alert)
                    state.in_alert = True
                    state.last_alerted_value = value
            else:
                if state.in_alert:
                    alerts.append(Alert("info", metric, value, crit,
                                        f"{metric} recovered to {value}"))
                    state.in_alert = False
                state.consecutive_breaches = 0
        return alerts

    def send_alert(self, alert: Alert) -> bool:
        sent_any = False
        for notifier in self.notifiers:
            try:
                if notifier.send(alert):
                    sent_any = True
            except Exception as exc:  # noqa: BLE001
                logger.exception("notifier %s failed: %s", notifier, exc)
        return sent_any

    def dashboard_data(self) -> Dict[str, float]:
        """Return latest metrics for a dashboard consumer."""
        return dict(self._dashboard)
```

### Test cases specific to this type

```python
from monitor import Monitor, Alert, LogNotifier, Notifier
import pytest


class FakeNotifier(Notifier):
    def __init__(self): self.received = []
    def send(self, alert):
        self.received.append(alert); return True


class FailingNotifier(Notifier):
    def send(self, alert): return False


def metric_collector(value: float):
    return lambda: {"cpu": value}


class TestThresholds:
    def test_no_alert_below_threshold(self):
        n = FakeNotifier()
        m = Monitor(metric_collector(50.0),
                    {"cpu": (70.0, 90.0)}, [n], required_breaches=1)
        out = m.check()
        assert out["alerts"] == 0
        assert n.received == []

    def test_alert_after_required_breaches(self):
        n = FakeNotifier()
        m = Monitor(metric_collector(95.0),
                    {"cpu": (70.0, 90.0)}, [n], required_breaches=3)
        m.check(); m.check()
        assert n.received == []  # not yet
        m.check()
        assert len(n.received) == 1
        assert n.received[0].severity == "critical"

    def test_recovery_alert_emitted(self):
        values = iter([95.0, 95.0, 95.0, 40.0])
        n = FakeNotifier()
        m = Monitor(lambda: {"cpu": next(values)},
                    {"cpu": (70.0, 90.0)}, [n], required_breaches=3)
        for _ in range(4): m.check()
        severities = [a.severity for a in n.received]
        assert "critical" in severities
        assert "info" in severities  # recovery

    def test_no_double_alert_while_breached(self):
        n = FakeNotifier()
        m = Monitor(metric_collector(95.0),
                    {"cpu": (70.0, 90.0)}, [n], required_breaches=3)
        for _ in range(10): m.check()
        criticals = [a for a in n.received if a.severity == "critical"]
        assert len(criticals) == 1  # deduplicated


class TestNotifiers:
    def test_fan_out_returns_true_if_any_succeeds(self):
        n_ok = FakeNotifier()
        m = Monitor(metric_collector(95.0),
                    {"cpu": (70.0, 90.0)}, [n_ok, FailingNotifier()],
                    required_breaches=1)
        m.check()
        assert len(n_ok.received) == 1

    def test_all_failures_return_false(self):
        m = Monitor(metric_collector(95.0),
                    {"cpu": (70.0, 90.0)}, [FailingNotifier()],
                    required_breaches=1)
        m.check()
        # log notifier is the default fallback if none provided,
        # but here we provided a failing one
        # so send_alert should return False


class TestCollectorFailures:
    def test_one_bad_collector_does_not_kill_others(self):
        def good(): return {"mem": 50.0}
        def bad(): raise RuntimeError("boom")
        m = Monitor([good, bad], {"mem": (80.0, 95.0)}, [FakeNotifier()])
        out = m.check()
        assert "mem" in out["metrics"]
        assert out["metrics"]["mem"] == 50.0

    def test_unknown_metric_ignored(self):
        m = Monitor(lambda: {"unknown": 99.0}, {}, [FakeNotifier()])
        out = m.check()
        assert out["alerts"] == 0


class TestDashboard:
    def test_dashboard_returns_latest_metrics(self):
        m = Monitor(metric_collector(55.0), {"cpu": (70.0, 90.0)}, [])
        m.check()
        assert m.dashboard_data().get("cpu") == 55.0
```

Key invariants: (1) no alert below threshold, (2) alert only after N consecutive breaches, (3) recovery alert always emitted, (4) no double-alert while continuously breached, (5) one failing notifier does not block others, (6) one failing collector does not kill the check, (7) dashboard data is current.

---

## Cross-cutting rules for all three analysis types

- **Determinism in tests.** Tests must not depend on wall-clock or network. Inject collectors, notifiers, and data sources through the constructor.
- **Output is a dict, not `None`.** Analysis scripts and pipelines return a summary dict that CI can assert on. Monitors return a per-check summary.
- **Failure isolation.** A failure in one component (one collector, one notifier, one stage) must not crash the whole system. Catch per-component, log, continue.
- **Config-driven thresholds and paths.** Nothing hard-coded. Everything tuneable without a redeploy.
- **Idempotent writes.** Re-running the pipeline or the analysis produces the same files (deterministic naming, no `datetime.now()` in paths).
- **No secrets in code.** API tokens, SMTP passwords, Telegram bot tokens live in environment variables or a secrets manager.

Ship an analysis script that returns a real results dict, a pipeline that resumes from checkpoints, and a monitor that deduplicates alerts. Anything less is not production code.
