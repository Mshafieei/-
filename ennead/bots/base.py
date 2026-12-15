"""ENNEAD bot base class.

Every bot is a BotBase subclass. Bots talk to each other ONLY through the
Bus (events). No bot imports another bot. No bot prints — it logs and records
metrics; the engine decides what to show.

Heartbeats: the engine calls build_heartbeat(idx) on a schedule and publishes
it. Metrics ride the heartbeat so Immune can patrol them. A bot may publish a
degraded heartbeat at any moment via emit_status().
"""
from __future__ import annotations

from collections import deque
from typing import Any, Callable, Deque, Dict, Optional

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import Candle, Heartbeat, now_ms


class BotBase:
    name: str = "base"

    def __init__(self, bus: Bus, config: Config) -> None:
        self.bus = bus
        self.config = config
        self._metrics: Dict[str, float] = {}
        self._logs: Deque[tuple] = deque(maxlen=500)
        self._log_sink: Optional[Callable] = None
        self.started = False

    # -- wiring ----------------------------------------------------------------

    def subscribe(self, topic: str, handler: Callable) -> None:
        self.bus.subscribe(topic, handler)

    def set_log_sink(self, fn: Callable) -> None:
        """Engine installs a sink so logs reach the console/file."""
        self._log_sink = fn

    # -- observability -----------------------------------------------------------

    def log(self, msg: str, level: str = "info") -> None:
        entry = (now_ms(), level, self.name, msg)
        self._logs.append(entry)
        if self._log_sink is not None:
            try:
                self._log_sink(entry)
            except Exception:
                pass

    def record_metric(self, key: str, value: float) -> None:
        """Cumulative metrics. Immune reads them via heartbeats."""
        self._metrics[key] = value

    def inc_metric(self, key: str, by: float = 1) -> None:
        self._metrics[key] = self._metrics.get(key, 0.0) + by

    def metrics(self) -> Dict[str, float]:
        return dict(self._metrics)

    def build_heartbeat(self, idx: int, status: str = "ok", note: str = "") -> Heartbeat:
        return Heartbeat(
            bot=self.name, ts=now_ms(), idx=idx,
            status=status, note=note, metrics=self.metrics(),
        )

    def emit_status(self, idx: int, status: str, note: str = "") -> None:
        """Publish a degraded/halted heartbeat immediately (outside schedule)."""
        self.bus.publish(TOPICS.HEARTBEAT, self.build_heartbeat(idx, status, note))

    # -- lifecycle ---------------------------------------------------------------

    def start(self) -> None:
        self.started = True

    def on_candle(self, candle: Candle) -> None:
        """Override: react to a closed bar."""

    def on_bar_end(self, idx: int) -> None:
        """Override: after all candle handlers ran for bar `idx`."""

    def stop(self) -> None:
        pass

    def summary(self) -> Dict[str, Any]:
        return {"bot": self.name, "metrics": self.metrics()}
