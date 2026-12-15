"""ENNEAD event bus — the single nervous system.

Design contract (all bots depend on this):
  * Deterministic: single-threaded, synchronous publish. Handlers run in
    subscription insertion order. The whole engine is replay-identical.
  * Taps first: every published record is handed to taps (the Scribe) BEFORE
    topic subscribers run — nothing escapes the journal.
  * Payloads are shared dataclasses from ennead.core.types (or plain dicts
    for minor events). The Bus converts them to dicts for taps/history.

Canonical bot wiring order (subscription order matters; the engine constructs
bots in this order):
  Scribe, Fovea, Assayer, Trigger, Breath, Echo, Gatekeeper, Coroner,
  Immune, Maestro.
In particular the Assayer's candle handler runs BEFORE Trigger's on the
candle chain (the freshest value lens precedes any fire decision), Breath
subscribes to `trigger.proposal` BEFORE Gatekeeper does (a provisional
bracket already exists when Gatekeeper sizes the position), and Breath's
bracket monitor runs BEFORE Echo's thesis evaluation on the candle chain
(a same-bar SL/TP hit is never preempted by a thesis-decay exit).

Bus history is bounded (default 2000 records per topic; at 1m cadence the
candle deque spans ~33h) — history-scanning consumers (Breath's
_absorb_history, Trigger's spam/consumed scans, Gatekeeper's entry-ref
audit) must tolerate topic rotation.
"""
from __future__ import annotations

import sys
import time
from collections import OrderedDict, deque
from dataclasses import asdict, is_dataclass
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple


class TOPICS:
    # market
    CANDLE = "candle"
    # liveness
    HEARTBEAT = "heartbeat"
    # scribe — the early-warning organ (v5.1 S3): the journal that sees
    # every record FIRST speaks only when its own stream turns anomalous.
    SCRIBE_ANOMALY = "scribe.anomaly"
    # fovea — detection core
    FOVEA_DETECTION = "fovea.detection"
    FOVEA_CONFLICT = "fovea.conflict"
    # v5.3 (F2 — shadow detections): a candidate that had a directional
    # signal but was blocked by a VRC quality/cost/honesty gate. A
    # MEASUREMENT record (the assayer matures it into its markout rings so
    # the value lens can learn during a detection drought) — NEVER a
    # trigger proposal: Trigger does not subscribe, desire is never
    # credited, no bracket is cut, no money moves. Published only while
    # fovea.shadow_detections is armed (default 0 = silent, v5.2 behaviour).
    FOVEA_SHADOW = "fovea.shadow"
    # assayer — the value lens (information payback)
    ASSAYER_LENS = "assayer.lens"
    # trigger — entry desire
    TRIGGER_PROPOSAL = "trigger.proposal"
    # echo — exit desire
    ECHO_PROPOSAL = "echo.proposal"
    # breath — SL/TP brackets
    BREATH_BRACKETS = "breath.brackets"
    BREATH_HIT = "breath.hit"
    BREATH_ALARM = "breath.alarm"
    # gatekeeper — position lifecycle
    GATE_OPENED = "gate.opened"
    GATE_CLOSED = "gate.closed"
    GATE_REJECTED = "gate.rejected"
    # coroner — forensics
    CORONER_COD = "coroner.cod"          # cause-of-death certificate
    CORONER_ALERT = "coroner.alert"      # poisson-surprise structural-bug alarm
    # immune — health patrol
    IMMUNE_ALERT = "immune.alert"
    IMMUNE_ANTIBODY = "immune.antibody"
    IMMUNE_CANARY = "immune.canary"
    # maestro — session policy
    MAESTRO_HALT = "maestro.halt"
    MAESTRO_RESUME = "maestro.resume"
    MAESTRO_PATCH = "maestro.patch"
    MAESTRO_SESSION_START = "maestro.session_start"
    MAESTRO_SESSION_END = "maestro.session_end"


Record = Tuple[int, int, str, Dict[str, Any]]  # (seq, ts, topic, payload_dict)


def _to_dict(payload: Any) -> Dict[str, Any]:
    if is_dataclass(payload):
        return asdict(payload)
    if isinstance(payload, dict):
        return payload
    return {"value": payload}


class Bus:
    """In-process deterministic pub/sub with retained history.

    handler signature:  handler(payload, meta)  where
        payload : the original object (dataclass or dict)
        meta    : {"seq": int, "ts": int, "topic": str}
    tap signature:       tap(record)  where record = (seq, ts, topic, payload_dict)
    """

    def __init__(self, history_per_topic: int = 2000) -> None:
        self._subs: "OrderedDict[str, List[Callable]]" = OrderedDict()
        self._taps: List[Callable] = []
        self._history: Dict[str, Deque[Record]] = {}
        self._counts: Dict[str, int] = {}
        self._history_per_topic = history_per_topic
        self._seq = 0

    # -- core ---------------------------------------------------------------

    def subscribe(self, topic: str, handler: Callable) -> None:
        self._subs.setdefault(topic, []).append(handler)

    def tap(self, fn: Callable) -> None:
        """Observe every event (used by the Scribe). Called before subscribers."""
        self._taps.append(fn)

    def publish(self, topic: str, payload: Any) -> Record:
        self._seq += 1
        ts = int(time.time() * 1000)
        record: Record = (self._seq, ts, topic, _to_dict(payload))
        self._history.setdefault(topic, deque(maxlen=self._history_per_topic)).append(record)
        self._counts[topic] = self._counts.get(topic, 0) + 1
        for tap in self._taps:
            tap(record)
        meta = {"seq": record[0], "ts": record[1], "topic": topic}
        for handler in self._subs.get(topic, []):
            # v4.0 (DEBUG-W1 E-4): one raising handler must never kill the
            # whole symbol session. The exception is surfaced on stderr (the
            # engine's log channel) and the remaining subscribers still run.
            # Determinism is preserved: a handler bug fails the same way on
            # every replay; it is now observable instead of fatal.
            try:
                handler(payload, meta)
            except Exception as exc:  # noqa: BLE001 — deliberate blast-radius cap
                print(
                    f"[ennead:bus] error: handler {getattr(handler, '__qualname__', handler)!r} "
                    f"failed on {topic}: {exc!r}",
                    file=sys.stderr,
                )
        return record

    # -- inspection ----------------------------------------------------------

    def history(self, topic: str, n: Optional[int] = None) -> List[Record]:
        """Most recent records for a topic (oldest first)."""
        dq = self._history.get(topic)
        if not dq:
            return []
        items = list(dq)
        return items if n is None else items[-n:]

    def last(self, topic: str) -> Optional[Record]:
        dq = self._history.get(topic)
        return dq[-1] if dq else None

    def counts(self) -> Dict[str, int]:
        return dict(self._counts)

    def seq(self) -> int:
        return self._seq
