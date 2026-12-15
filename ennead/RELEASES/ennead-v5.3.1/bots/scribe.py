"""ENNEAD Scribe — the memory: an immutable journal of everything.

Philosophy
----------
A trading engine is only as honest as its records. Scribe is the ENNEAD
archive: ONE append-only JSONL file that receives every event the Bus
carries, BEFORE any subscriber acts on it. The engine constructs Scribe
first and wires its tap before anything else — the record sees everything
first. Nothing is rewritten, nothing is truncated, nothing is edited after
the fact; the journal is the ground truth a whole session can be replayed,
audited and autopsied from.

Scribe speaks to nobody — with exactly ONE v5.1 exception. It
subscribes to nothing and installs exactly ONE tap (`bus.tap`) at start();
the engine wires Scribe first, so the tap sees every record BEFORE any
subscriber acts on it. v5.1 (S3) gives the journal a voice for one thing
only: when its own stream turns anomalous — a key topic goes silent or
bursts (the 2026-12-11 detection-rate collapse sat in this stream for
hours with no early warning) — it publishes `scribe.anomaly` (the only
topic Scribe ever publishes) and logs a warn to stderr. It writes, inside
<journal_dir>/<session_stamp>/:

    journal.jsonl   one JSON object per line — line 1 is the _meta line
                    {"_meta": {"session_stamp", "started_ts", "config_digest"}},
                    then one line per bus record:
                    {"seq", "ts", "topic", "payload"} (sorted keys, compact).
    config.json     a copy of the run config, written ONCE at start().
    report.json     written by the ENGINE at stop (Scribe exposes the path
                    via report_path(); it never writes this file itself).

Durability contract (the journal must never kill the engine):
  * with the default flush_every = 1 the handle is flushed after every
    line — a crash loses at most the last line;
  * a failed write never raises: write_errors is incremented and the
    record still lives in the in-memory index (and is still counted);
  * if the session directory cannot be created at all, Scribe degrades to
    memory-only journaling and the engine keeps running;
  * non-JSON-serializable payload values degrade to str(...) via
    json.dumps(..., default=str) instead of losing the line;
  * the durable per-symbol trade ledger (S2) is flushed AND fsynced
    inside its per-record open/append/close (v5.1 S1) — it must survive
    a full sandbox/VM recycle, not only a process kill — and its rows
    carry the NORMALIZED session stamp (no "session-" prefix: exactly
    the format scripts/seed_durable_ledgers.py writes, so the two
    writers' (session, id) keys converge; v5.1 S2).

In-memory index (what queries see; the file remains the full history):
  * per-topic counts + total lines (stats() / metrics);
  * a bounded window of the last `scribe.memory_records` records for
    query();
  * a deliberately UNBOUNDED list of every gate.closed payload — the trade
    log is the session's rarest, most precious record and must never lose
    its head.

HOT-READ RULE: every tunable is read at USE time via
self.config.get("scribe.<key>", default) — never cached in __init__ — so a
mid-session Maestro patch applies from the very next record. journal_dir
is read at its single moment of use: start().

Config keys (section "scribe"):
    scribe.journal_dir      default "runs" (relative -> resolved against the
                            project root, i.e. the dir containing `ennead`)
    scribe.memory_records   default 1000    (query window)
    scribe.flush_every      default 1       (flush after every N lines)

Metrics: journal_lines (every JSONL line, _meta included, counted even when
its disk write failed), topics_seen, write_errors, ledger_write_errors,
journal_path (a string metric by spec, written at stop()), plus the v5.1
early-warning organ: anomaly_watcher (state dict — per-key-topic EWMA of
the per-bar event rate) and anomalies_raised (counter).
"""
from __future__ import annotations

import json
import os
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, TextIO

from ..core.config import Config
from ..core.events import TOPICS, Bus, Record
from ..core.types import now_ms
from .base import BotBase

# v5.1 AI layer (optional by constitution): Scribe's early-warning organ.
# A failed import degrades to the pre-v5.1 behaviour (watcher None -> the
# per-bar anomaly tick below is skipped entirely; the journal is unchanged).
try:
    from ..ai.agents import AnomalyWatcher as _AnomalyWatcher
except Exception:  # pragma: no cover — the AI layer must be optional
    _AnomalyWatcher = None

#: Relative `scribe.journal_dir` values resolve against the project root —
#: the directory that CONTAINS the `ennead` package (/home/z/my-project in
#: the sandbox). Computed from this file's location, never hardcoded.
PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]

#: The one file every session appends to.
JOURNAL_FILENAME: str = "journal.jsonl"
#: The one-shot copy of the run config, written at start().
CONFIG_FILENAME: str = "config.json"
#: The final report — written by the ENGINE at stop (Scribe exposes the path).
REPORT_FILENAME: str = "report.json"

#: v5.1 (S3) — the KEY streams the early-warning organ watches: bus topic
#: -> watcher key. Three keys are their own topic names; the detection
#: stream is keyed "fovea" so the reason strings read "fovea:went_silent"
#: (the v5.1 spec's contract). One engine instance = one symbol, so no
#: extra keying; the mapping also leaves room to fold sibling topics
#: (e.g. fovea.conflict) into one stream later without touching callers.
ANOMALY_TOPIC_KEYS = {
    TOPICS.GATE_OPENED: "gate.opened",
    TOPICS.FOVEA_DETECTION: "fovea",
    TOPICS.TRIGGER_PROPOSAL: "trigger.proposal",
    TOPICS.ASSAYER_LENS: "assayer.lens",
}
#: The watcher window: one rolling deque of the last 40 per-bar counts per
#: key topic; check() receives the window SUM with window_bars=40.
ANOMALY_WINDOW_BARS: int = 40
#: Calibrated against the live journals (healthy 2026-12-10 era): fovea
#: ~0.075/bar, assayer.lens ~0.20/bar, trigger ~0.03/bar, gate.opened
#: ~0.003/bar. A 40-bar window only reaches rate 0 when it fully drains
#: (~40 bars after the last event) and the EWMA has decayed to ~0.225x the
#: warm rate by then, so silent_ratio=0.01 declares silence for topics
#: that averaged >= ~1 event per 45 bars: fovea + assayer.lens are guarded
#: (both collapsed/regular streams), legitimately-sparse trades are not.
ANOMALY_SILENT_RATIO: float = 0.01


def _hot_int(config: Config, path: str, default: int) -> int:
    """HOT-READ an integer tunable with a safe fallback.

    A malformed patched value (None, "abc", ...) must never make the journal
    drop records or stop flushing — it falls back to `default` instead."""
    try:
        return int(config.get(path, default))
    except (TypeError, ValueError):
        return default


def _norm_stamp(stamp: str) -> str:
    """Normalized session stamp for the DURABLE-ledger rows: the bare
    "20261211T..." form, exactly what scripts/seed_durable_ledgers.py
    derives from the session directory name.

    v5.1 (S2): the session DIRECTORY (and the journal's _meta line and
    stats()) keeps the "session-" prefix, but the two ledger writers used
    to disagree (scribe wrote "session-...", the seed script wrote the
    bare stamp), so a seed re-run would double-append rows whose
    (session, id) keys never matched. Only the durable-ledger row is
    normalized; readers elsewhere accept both formats."""
    return stamp.removeprefix("session-")


class ScribeBot(BotBase):
    """The memory: one append-only JSONL line per bus record.

    Scribe subscribes to NOTHING and publishes exactly ONE topic (v5.1:
    `scribe.anomaly`, the early-warning organ). It installs exactly ONE
    tap (`bus.tap`) at start(); the engine wires Scribe first, so every
    record is journaled BEFORE any subscriber acts on it. Durability: with
    the default flush_every=1 a crash loses at most the last line; a
    failed write increments write_errors while the record still lives in
    memory; a missing/unusable journal directory degrades to memory-only
    journaling — the journal must never kill the engine.
    """

    name = "scribe"

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)
        # -- session state (data only — tunables are NEVER cached) ----------
        self._session_stamp: str = ""
        self._session_dir: Optional[Path] = None
        self._journal_path: Optional[Path] = None
        self._fh: Optional[TextIO] = None
        self._tapped: bool = False
        self._since_flush: int = 0
        # -- the in-memory index ---------------------------------------------
        self._memory: Deque[Dict[str, Any]] = deque()  # bounded at USE time
        self._by_topic: Dict[str, int] = {}
        self._trades: List[Dict[str, Any]] = []  # ALL gate.closed payloads
        self._lines: int = 0  # every JSONL line, _meta included
        # -- v5.1 (S3): the early-warning organ --------------------------------
        # Scribe sees every record FIRST and used to tell nobody — the
        # 2026-12-11 detection collapse (fovea 0.075/bar -> 0) sat in this
        # stream for hours with no alarm. The AnomalyWatcher turns the
        # tap into per-key-topic per-bar rates; on a full-window silence
        # (or a burst) Scribe finally speaks: one topic, scribe.anomaly.
        self._anomaly = None
        if _AnomalyWatcher is not None:
            try:
                self._anomaly = _AnomalyWatcher(
                    silent_ratio=ANOMALY_SILENT_RATIO)
            except Exception:
                self._anomaly = None
        self._bar_counts: Dict[str, int] = {
            key: 0 for key in ANOMALY_TOPIC_KEYS.values()}
        self._anomaly_window: Dict[str, Deque[int]] = {
            key: deque(maxlen=ANOMALY_WINDOW_BARS)
            for key in ANOMALY_TOPIC_KEYS.values()
        }
        self._last_bar_end_idx: Optional[int] = None  # one tick per bar
        # Seed the v5.1 metric schema so every heartbeat carries it.
        self.record_metric("anomalies_raised", 0)
        self.record_metric("anomaly_watcher", self._anomaly_state())

    # -- lifecycle ---------------------------------------------------------------

    def start(self) -> None:
        """Open the session journal (idempotent).

        Order matters and is exactly: mkdir the session dir -> write the
        one-shot config.json copy -> open journal.jsonl in APPEND mode ->
        install the single bus tap -> write the first _meta line. The tap
        is installed before the meta line is written, but start() is
        synchronous, so no publish can interleave: the _meta line is
        guaranteed to be line 1 of the file."""
        if self._tapped:
            return  # the journal opens exactly once per Scribe instance

        # HOT-READ at the single moment of use for this key: session creation.
        journal_dir = str(self.config.get("scribe.journal_dir", "runs") or "runs")
        root = Path(journal_dir)
        if not root.is_absolute():
            root = PROJECT_ROOT / root  # relative -> against the project root

        stamp = "session-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        self._session_stamp = stamp
        self._session_dir = root / stamp
        self._journal_path = self._session_dir / JOURNAL_FILENAME
        try:
            root.mkdir(parents=True, exist_ok=True)
            # Same-second collision guard: a session directory is NEVER
            # reused — every start() gets its own fresh, empty journal.
            n = 1
            while self._session_dir.exists() and n < 1000:
                n += 1
                self._session_stamp = f"{stamp}-{n}"
                self._session_dir = root / self._session_stamp
                self._journal_path = self._session_dir / JOURNAL_FILENAME
            self._session_dir.mkdir(parents=True, exist_ok=False)
        except OSError as exc:
            # Degraded mode: no directory, no file — journal in memory only.
            self.inc_metric("write_errors")
            self.log(f"session dir unavailable; memory-only journal: {exc!r}", level="error")
        else:
            # 1. copy of the run config — written ONCE per session.
            try:
                with open(self._session_dir / CONFIG_FILENAME, "w", encoding="utf-8") as cf:
                    json.dump(
                        self.config.as_dict(), cf,
                        indent=2, sort_keys=True, default=str,
                    )
            except Exception as exc:  # the journal never kills the engine
                self.inc_metric("write_errors")
                self.log(f"config copy failed (session continues): {exc!r}", level="warn")
            # 2. the journal file handle — APPEND-only, never truncated.
            try:
                self._fh = open(self._journal_path, "a", encoding="utf-8")
            except OSError as exc:
                self.inc_metric("write_errors")
                self.log(f"journal file unavailable; memory-only journal: {exc!r}", level="error")
                self._fh = None

        # 3. exactly ONE tap. The engine constructs Scribe FIRST, so this
        #    tap sees every event before any subscriber can act on it.
        self.bus.tap(self._on_record)
        self._tapped = True

        # 4. first line: the session identity stamped inside the file itself.
        self._write_line({
            "_meta": {
                "session_stamp": self._session_stamp,
                "started_ts": now_ms(),
                "config_digest": self.config.digest(),
            }
        })
        super().start()  # sets self.started
        self.log(f"journal open: {self._journal_path} (config digest {self.config.digest()})")

    def flush(self) -> None:
        """Flush the journal file handle. Never raises — a flush failure is
        counted in write_errors and the engine keeps running."""
        if self._fh is None:
            return
        try:
            self._fh.flush()
            self._since_flush = 0
        except Exception as exc:  # the journal never kills the engine
            self.inc_metric("write_errors")
            self.log(f"journal flush failed: {exc!r}", level="warn")

    def stop(self) -> None:
        """Flush + close the journal and write journal_path into metrics.

        The engine's stop sequence is: flush() -> write report.json to
        report_path(). stop() itself never writes report.json."""
        if self._fh is not None:
            self.flush()
            try:
                self._fh.close()
            except Exception as exc:  # the journal never kills the engine
                self.inc_metric("write_errors")
                self.log(f"journal close failed: {exc!r}", level="warn")
            self._fh = None
        # Spec: journal_path lands in the metrics. A string metric by design
        # — it rides the last heartbeat / summary into the engine's report.
        self.record_metric("journal_path", str(self._journal_path or ""))
        self.log(
            f"journal closed: {self._lines} lines, {len(self._by_topic)} topics, "
            f"{len(self._trades)} trades, "
            f"{int(self.metrics().get('write_errors', 0))} write errors"
        )
        super().stop()

    # -- the single tap ------------------------------------------------------------

    def _on_record(self, record: Record) -> None:
        """The tap: every bus record -> one journal line, memory first.

        The whole body is guarded: a raising tap would break EVERY
        bus.publish, and the journal must never kill the engine."""
        try:
            seq, ts, topic, payload = record
            # Shallow copy: the Bus hands plain dicts over by reference —
            # the journal's snapshot must not change if a publisher mutates
            # its dict afterwards. (Nested values stay shared; ENNEAD
            # payloads are treated as handed over at publish time.)
            if not isinstance(payload, dict):  # defensive: Bus always dicts
                payload = {"value": payload}
            payload = dict(payload)
            line: Dict[str, Any] = {"seq": seq, "ts": ts, "topic": topic, "payload": payload}

            # -- in-memory index (the truth that survives write failures) --
            # HOT-READ the window bound at use time: a mid-session patch to
            # memory_records applies from this very record on.
            keep = max(0, _hot_int(self.config, "scribe.memory_records", 1000))
            self._memory.append(line)
            while len(self._memory) > keep:
                self._memory.popleft()
            self._by_topic[topic] = self._by_topic.get(topic, 0) + 1
            self.record_metric("topics_seen", len(self._by_topic))
            # v5.1 (S3): per-bar counters for the early-warning organ.
            # scribe.anomaly records themselves are NOT counted — an
            # alarm must never feed its own statistics.
            anomaly_key = ANOMALY_TOPIC_KEYS.get(topic)
            if anomaly_key is not None:
                self._bar_counts[anomaly_key] += 1
            if topic == TOPICS.GATE_CLOSED:
                # The trade log is deliberately UNBOUNDED: trades are the
                # rarest, most precious records; "all" must mean all.
                # v5.0 (S1): synthetic restart settlements are flagged so
                # every consumer (dashboard tallies, coroner, maestro) can
                # exclude them — they are mark-to-market bookkeeping, not
                # strategy outcomes. v5.3 (RS): the supervisor's stop-time
                # orphan seal (restart_seal) joins the same class.
                is_synthetic = str(payload.get("exit_reason", "") or "") \
                    in ("restart_settlement", "restart_seal")
                if is_synthetic:
                    payload["synthetic"] = True
                self._trades.append(payload)
                # v5.0 (S2): the DURABLE cross-session trade ledger — one
                # append-only JSONL per symbol at runs/live/<SYMBOL>/
                # trades.jsonl (OUTSIDE the per-session dirs). Every restart
                # used to lose the trade history (only scalar cum_* tallies
                # survived via the persist block); the coroner's morgue was
                # wiped per boot and the dashboard "zero trades" mystery of
                # 2026-12-11 came from exactly here. Never fatal.
                try:
                    if self._session_dir is not None:
                        ledger_path = self._session_dir.parent / "trades.jsonl"
                        rec = dict(payload)
                        # v5.1 (S2): NORMALIZED stamp (no "session-"
                        # prefix) — the exact format the seed script
                        # writes, so the two writers' (session, id)
                        # keys converge and a seed re-run never
                        # double-appends.
                        rec["session"] = _norm_stamp(self._session_stamp)
                        rec["symbol"] = self._session_dir.parent.name
                        with open(ledger_path, "a", encoding="utf-8") as lf:
                            lf.write(json.dumps(
                                rec, sort_keys=True, default=str) + "\n")
                            # v5.1 (S1): flush + fsync INSIDE the open
                            # context — open/append/close alone only
                            # survives a process kill; the durable ledger
                            # must survive a full sandbox/VM recycle too.
                            lf.flush()
                            os.fsync(lf.fileno())
                except Exception:
                    self.inc_metric("ledger_write_errors")

            # -- the immutable line on disk (never fatal) --
            self._write_line(line)
        except Exception as exc:  # absolutely never kill a bus.publish
            self.inc_metric("write_errors")
            self.log(f"journal tap error (record skipped): {exc!r}", level="error")

    def _write_line(self, line: Dict[str, Any]) -> None:
        """Append ONE JSON object as ONE JSONL line and honor flush_every.

        The line is counted (journal_lines) even when the file write fails —
        the record still lives in the in-memory index."""
        self._lines += 1
        self.record_metric("journal_lines", self._lines)
        if self._fh is not None:
            try:
                # default=str: non-JSON-serializable values degrade to their
                # string form instead of losing the line.
                text = json.dumps(line, sort_keys=True, separators=(",", ":"), default=str)
                self._fh.write(text + "\n")
            except Exception as exc:  # the journal never kills the engine
                self.inc_metric("write_errors")
                self.log(f"journal write failed (line kept in memory): {exc!r}", level="warn")
        # HOT-READ the flush cadence at use time; clamped to >= 1 so the
        # "a crash loses at most the last line" contract holds by default.
        self._since_flush += 1
        if self._since_flush >= max(1, _hot_int(self.config, "scribe.flush_every", 1)):
            self.flush()

    # -- v5.1 (S3): the early-warning organ ------------------------------------

    def on_bar_end(self, idx: int) -> None:
        """Bar tick for the anomaly watcher (v5.1 S3).

        The engine calls on_bar_end AFTER every event of the bar has been
        published (fovea's detections included), so the per-bar counters
        are complete here: roll each key topic's count into its 40-bar
        window and ask the watcher about the window sum. One tick per
        distinct bar idx (maestro-style dedupe guard). Never raises — the
        journal never kills the engine."""
        if self._anomaly is None:
            return
        if idx >= 0 and idx == self._last_bar_end_idx:
            return  # duplicate tick for a bar already rolled
        self._last_bar_end_idx = idx
        try:
            for key in ANOMALY_TOPIC_KEYS.values():
                window = self._anomaly_window[key]
                window.append(self._bar_counts.get(key, 0))
                self._bar_counts[key] = 0
                total = sum(window)
                reason = self._anomaly.check(
                    key, total, window_bars=ANOMALY_WINDOW_BARS)
                if reason is not None:
                    self._raise_anomaly(key, reason, total)
            self.record_metric("anomaly_watcher", self._anomaly_state())
        except Exception as exc:  # the journal never kills the engine
            self.log(f"anomaly watch error: {exc!r}", level="warn")

    def _raise_anomaly(self, topic_key: str, reason: str, count: int) -> None:
        """The one thing Scribe ever publishes (v5.1 S3): a scribe.anomaly
        bus event plus a warn-level log (the engine's sink lands it on
        stderr / engine.log). `topic_key` is the watcher key (e.g.
        "fovea" for the detection stream). The event rides the bus like
        any other record — the tap journals it first; nothing escapes
        the journal."""
        self.inc_metric("anomalies_raised")
        self.log(
            f"ANOMALY {reason}: {topic_key} count={count} "
            f"over last {ANOMALY_WINDOW_BARS} bars",
            level="warn",
        )
        self.bus.publish(TOPICS.SCRIBE_ANOMALY, {
            "reason": reason,
            "topic": topic_key,
            "count": int(count),
            "ts": now_ms(),
        })

    def _anomaly_state(self) -> Dict[str, Any]:
        """Heartbeat payload for the anomaly_watcher metric (state dict)."""
        if self._anomaly is None:
            return {"disabled": True}
        try:
            return self._anomaly.state()
        except Exception:  # the journal never kills the engine
            return {"error": True}

    # -- public query API --------------------------------------------------------

    def query(
        self,
        topic: str,
        since_idx: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Filtered records from the in-memory index (payload dicts), newest
        LAST.

        topic     : exact topic match (a TOPICS.* string).
        since_idx : inclusive lower bound on the record's global `seq` (the
                    Bus-assigned sequence number); pass last_seen_seq + 1
                    for a strictly-after cursor. None = from the window start.
        limit     : keep only the most recent `limit` matches (the tail);
                    None = all matches. limit <= 0 -> empty list.

        Scope: only the last `scribe.memory_records` records are queryable
        (the memory window); the complete history is the JSONL file itself.
        Returns shallow copies of the payload dicts — callers cannot corrupt
        the journal index by mutating a result."""
        out: List[Dict[str, Any]] = []
        for line in self._memory:  # left = oldest ... right = newest
            if line["topic"] != topic:
                continue
            if since_idx is not None and line["seq"] < since_idx:
                continue
            out.append(dict(line["payload"]))
        if limit is not None:
            out = out[-limit:] if limit > 0 else []
        return out

    def trade_log(self) -> List[Dict[str, Any]]:
        """ALL `gate.closed` payload dicts, oldest first (newest last).

        Deliberately NOT bounded by scribe.memory_records — the trade log is
        the session's rarest, most precious record and must never lose its
        head. Returns shallow copies of the stored payload dicts."""
        return [dict(p) for p in self._trades]

    def stats(self) -> Dict[str, Any]:
        """Journal snapshot: {"journal_lines": int, "by_topic": {topic:
        count}, "path": str, "session_stamp": str}. Safe before start()
        (zeros / empty strings)."""
        return {
            "journal_lines": self._lines,
            "by_topic": dict(self._by_topic),
            "path": str(self._journal_path) if self._journal_path is not None else "",
            "session_stamp": self._session_stamp,
        }

    # -- path helpers (engine / CLI report) ----------------------------------------

    def session_dir(self) -> Path:
        """The session directory (journal.jsonl, config.json, report.json
        live here). Raises RuntimeError if called before start(). In the
        (rare) degraded memory-only mode it returns the intended path."""
        if self._session_dir is None:
            raise RuntimeError("ScribeBot.start() has not been called yet")
        return self._session_dir

    def journal_path(self) -> Path:
        """Absolute path of the append-only journal file. Raises RuntimeError
        if called before start()."""
        if self._journal_path is None:
            raise RuntimeError("ScribeBot.start() has not been called yet")
        return self._journal_path

    def report_path(self) -> Path:
        """Where the ENGINE writes the final report.json at stop (engine
        sequence: flush() -> write the report to this path). The Scribe
        itself never writes report.json."""
        return self.session_dir() / REPORT_FILENAME

    def summary(self) -> Dict[str, Any]:
        """Engine-facing summary: base metrics plus the journal stats —
        this is what the CLI report and post-mortem skills consume."""
        out = super().summary()
        out["stats"] = self.stats()
        return out
