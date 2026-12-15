"""ENNEAD Immune bot — the engine's immune system.

"A body that cannot fall ill never adapts; a body that cannot remember
its illnesses falls ill the same way forever."

Immune patrols the nine-bot engine like a leukocyte patrols a body,
translates the Coroner's Poisson alarms into proposed ANTIBODIES
(config patch recipes the Maestro may apply), and keeps an inoculation
log so a repeat pathogen gets instant triage.

PATROL — on bar end, when idx % patrol_every == 0 and idx > 0:
  1. Liveness — each of the nine expected bots must have a cached
     heartbeat no older than ``immune.heartbeat_max_age_bars``;
     violators raise ``bot_silent`` (severity 4). Immune's own
     heartbeat counts too (the engine publishes it on the same topic).
  2. Canary — each patrol sings ``{"idx", "patrol"}`` on
     ``immune.canary`` and then verifies the PREVIOUS patrol's canary
     still exists in bus history; a missing one means the bus is
     losing records — ``bus_necrosis`` (severity 5): the whole nervous
     system is suspect.
  3. Metric sanity — any cached heartbeat metric that is None or NaN
     raises ``metric_nan`` (severity 3). The Scribe's ``journal_lines``
     counter must increase across consecutive cached heartbeats while
     bars were processed; a frozen counter raises ``scribe_stall``
     (severity 4).
  4. Stuck position — a gate.opened with no matching later
     gate.closed, open for more than ``immune.max_open_bars``, raises
     ``stuck_position`` (severity 4).

PATHOGEN CATALOG — the live mapping from Coroner classes ("cod_101")
to illness / severity / recipe / patches, read at USE time from config
``immune.catalog`` merged per key over DEFAULT_CATALOG (config can add
or override entries and fields). Engine-level pathogens (bot_silent,
bus_necrosis, metric_nan, scribe_stall, stuck_position) are
severity-5, requires-human, zero-patch: alert only, NEVER an antibody.

ON coroner.alert — key = "cod_" + str(cod) with the payload's own
"class" label supported as a fallback; publish the HealthAlert
(severity from the catalog; unknown classes alert at severity 3 as
unclassified); for known non-human pathogens build an Antibody and
publish it on ``immune.antibody`` (a repeat sighting's rationale
starts with "known pathogen — instant triage; recipe re-suggested");
update the inoculation log regardless.

Severity note: patrol-emitted alerts use the per-check severities
fixed by the patrol spec (bot_silent=4, bus_necrosis=5, metric_nan=3,
scribe_stall=4, stuck_position=4). The catalog's engine-level entries
(severity 5, requires_human, patches {}) exist so the very same
pathogens can never receive an antibody through the catalog path
either — engine sicknesses need a human, not a patch.

Contract compliance:
  * HOT-READ RULE — every tunable, including the catalog, is read at
    USE time via self.config.get("immune.<key>", default); nothing is
    cached in __init__, so a mid-session Maestro patch takes effect on
    the very next patrol.
  * STRICT no-lookahead — patrols run at bar end over closed records;
    bus history is only ever read from the past.
  * Bus-only communication, stdlib only, no RNG, no print (log/metrics).
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any, Deque, Dict, List, Optional

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import Antibody, HealthAlert, now_ms
from .base import BotBase

__all__ = ["ImmuneBot", "EXPECTED_BOTS", "DEFAULT_CATALOG"]

#: The ten-bot roster the patrol expects heartbeats from (engine
#: construction order). A fixed roster, not a tunable.
#: v5.0 (I1): "assayer" was missing — the value-lens bot (10th member)
#: was never liveness-patrolled; a hung Assayer was invisible while its
#: stale lens silently gated all entries.
EXPECTED_BOTS: List[str] = [
    "scribe", "fovea", "assayer", "trigger", "echo", "breath",
    "gatekeeper", "coroner", "immune", "maestro",
]

#: In-code default pathogen catalog. The live config key
#: ``immune.catalog`` is merged per key OVER this table (config fields
#: win; unknown keys are added), read at USE time.
DEFAULT_CATALOG: Dict[str, Dict[str, Any]] = {
    "cod_101": {
        "illness": "slow_hands", "severity": 4, "recipe_id": "R1",
        "patches": {"fovea.ttl_bars": 26, "gatekeeper.max_proposal_age_bars": 1},
        "requires_human": False,
    },
    "cod_106": {
        "illness": "lagging_echo", "severity": 3, "recipe_id": "R2",
        "patches": {"echo.eval_period": 2, "echo.exit_support": 0.5},
        "requires_human": False,
    },
    "cod_107": {
        "illness": "refractory_slip", "severity": 3, "recipe_id": "R3",
        "patches": {"trigger.theta_lo": 0.3, "trigger.refractory_bars": 18},
        "requires_human": False,
    },
    "cod_103": {
        "illness": "constricted_breath", "severity": 2, "recipe_id": "R4",
        "patches": {"breath.min_sl_pct": 0.12, "breath.max_sl_pct": 1.5},
        "requires_human": False,
    },
    "cod_105": {
        "illness": "silent_theses", "severity": 3, "recipe_id": "R5",
        "patches": {"echo.max_hold_bars": 60},
        "requires_human": False,
    },
    # Engine-level pathogens: alert only, NO antibody proposal — a
    # human must look. No "illness" alias: the key IS the pathogen.
    "bot_silent": {"severity": 5, "requires_human": True, "patches": {}},
    "bus_necrosis": {"severity": 5, "requires_human": True, "patches": {}},
    "metric_nan": {"severity": 5, "requires_human": True, "patches": {}},
    "scribe_stall": {"severity": 5, "requires_human": True, "patches": {}},
    "stuck_position": {"severity": 5, "requires_human": True, "patches": {}},
}

#: Mandatory prefix for a repeat-sighting antibody rationale (spec text).
KNOWN_PATHOGEN_PREFIX: str = "known pathogen — instant triage; recipe re-suggested"

#: Severity used for unclassified pathogens (no catalog entry either way).
UNKNOWN_SEVERITY: int = 3


def _int(value: Any, default: int) -> int:
    """Coerce `value` to int, falling back to `default` on garbage."""
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _num_or_none(value: Any) -> Optional[float]:
    """Strict numeric coercion: None for bools, None and non-numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _field(payload: Any, name: str, default: Any = None) -> Any:
    """Read a field from a dict payload OR a dataclass payload."""
    if isinstance(payload, dict):
        return payload.get(name, default)
    return getattr(payload, name, default)


class ImmuneBot(BotBase):
    """Health patrol + antibody factory + inoculation memory.

    Subscribes ONLY to heartbeats (liveness/metric surveillance) and
    coroner alerts (pathogen translation). Patrols run from the
    engine's on_bar_end hook; gate events are read from bus history,
    never from a subscription.
    """

    name = "immune"

    # Cached-heartbeat depth per bot: the latest (liveness, metric
    # sanity) plus its predecessor (Scribe stall comparison). An
    # implementation bound, NOT a trading tunable.
    _HB_CACHE_DEPTH = 2

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)
        # Latest two heartbeats per bot, each {"idx","status","metrics","ts"}.
        self._heartbeats: Dict[str, Deque[Dict[str, Any]]] = {}
        # Patrol bookkeeping (canary numbering is patrol-sequential).
        self._patrol_count: int = 0
        self._prev_canary: Optional[Dict[str, Any]] = None
        # Newest closed bar seen (fallback clock for untagged events).
        self._last_idx: int = -1
        # Alerts by pathogen name (insertion order = first-alert order).
        self._alert_counts: Dict[str, int] = {}
        # Inoculation log (insertion order = first-seen order):
        # {"pathogen", "first_seen_idx", "times_seen", "recipe_id",
        #  "last_action_idx"}.
        self._inoculation: List[Dict[str, Any]] = []
        # Seed the full metric schema so every heartbeat carries it.
        self.record_metric("patrols", 0.0)
        self.record_metric("alerts_total", 0.0)
        self.record_metric("antibodies_proposed", 0.0)
        self.record_metric("inoculations", 0.0)
        self.record_metric("canaries_published", 0.0)
        # Wiring. Subscribing here keeps the bus subscription order
        # equal to the engine construction order (Immune is 8th).
        self.subscribe(TOPICS.HEARTBEAT, self._on_heartbeat)
        self.subscribe(TOPICS.CORONER_ALERT, self._on_coroner_alert)

    # ------------------------------------------------------------------ #
    # lifecycle + patrol gate
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        super().start()
        self.log("immune system online — patrol armed")

    def stop(self) -> None:
        self.log(
            "immune system standing down — patrols=%d alerts=%d antibodies=%d"
            % (
                self._patrol_count,
                int(self.metrics().get("alerts_total", 0.0)),
                int(self.metrics().get("antibodies_proposed", 0.0)),
            )
        )

    def on_bar_end(self, idx: int) -> None:
        """Patrol gate: every `patrol_every`-th closed bar (idx > 0)."""
        self._last_idx = idx
        # HOT-READ RULE: tunables are read at USE time, never cached.
        patrol_every = _int(self.config.get("immune.patrol_every", 10), 10)
        if patrol_every <= 0:
            return  # a disabled patrol is a config decision, not an error
        if idx <= 0 or idx % patrol_every != 0:
            return
        self._patrol_count += 1
        self.inc_metric("patrols")
        self.log("patrol #%d at bar %d" % (self._patrol_count, idx))
        # Spec order: liveness, canary, metric sanity, stuck positions.
        self._check_liveness(idx)
        self._check_canary(idx)
        self._check_metric_sanity(idx)
        self._check_stuck_positions(idx)

    # ------------------------------------------------------------------ #
    # public API
    # ------------------------------------------------------------------ #

    def health_report(self) -> Dict[str, Any]:
        """JSON-safe snapshot — patrols, alerts by pathogen, inoculation
        log, latest heartbeat ages per bot. Read-only; mutates nothing."""
        heartbeat_ages: Dict[str, Any] = {}
        for bot in EXPECTED_BOTS:
            hb = self._latest_heartbeat(bot)
            if hb is None:
                heartbeat_ages[bot] = {
                    "idx": None, "age_bars": None, "status": None, "ts": None,
                }
            else:
                heartbeat_ages[bot] = {
                    "idx": int(hb["idx"]),
                    "age_bars": self._last_idx - int(hb["idx"]),
                    "status": hb["status"],
                    "ts": int(hb["ts"]),
                }
        return {
            "patrols": self._patrol_count,
            "alerts": dict(self._alert_counts),
            "inoculation_log": [dict(entry) for entry in self._inoculation],
            "heartbeat_ages": heartbeat_ages,
        }

    def health_summary(self) -> str:
        """Multi-line, human-readable Persian health report.
        Deterministic: built only from counters and cached state, never
        from wall time."""
        report = self.health_report()
        metrics = self.metrics()
        alerts: Dict[str, int] = report["alerts"]
        lines: List[str] = [
            "گزارش سلامت موتور — گشت شمارهٔ %d (آخرین میلهٔ دیده‌شده: %d)"
            % (report["patrols"], self._last_idx),
            "هشدارها: در مجموع %d مورد در %d پاتوژن"
            % (int(metrics.get("alerts_total", 0.0)), len(alerts)),
        ]
        for pathogen, count in alerts.items():
            lines.append("  - %s: %d بار" % (pathogen, count))
        lines.append(
            "پادتن‌های پیشنهادی: %d | پاتوژن‌های ثبت‌شده در حافظهٔ واکسیناسیون: %d"
            % (
                int(metrics.get("antibodies_proposed", 0.0)),
                len(report["inoculation_log"]),
            )
        )
        if report["inoculation_log"]:
            lines.append("حافظهٔ واکسیناسیون (دفتر بیماری‌ها):")
            for entry in report["inoculation_log"]:
                recipe = (
                    entry["recipe_id"]
                    if entry["recipe_id"] is not None
                    else "بدون نسخه"
                )
                lines.append(
                    "  - %s — نخستین‌بار میلهٔ %s، %s بار دیده شد، نسخهٔ %s، آخرین اقدام میلهٔ %s"
                    % (
                        entry["pathogen"],
                        entry["first_seen_idx"],
                        entry["times_seen"],
                        recipe,
                        entry["last_action_idx"],
                    )
                )
        lines.append("ضربان بات‌ها (سن بر حسب میله):")
        for bot, info in report["heartbeat_ages"].items():
            if info["idx"] is None:
                lines.append("  - %s: ضربانی دیده نشد — سکوت!" % bot)
            else:
                lines.append(
                    "  - %s: میلهٔ %d (سن %d) — وضعیت %s"
                    % (bot, info["idx"], info["age_bars"], info["status"] or "نامشخص")
                )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # patrol checks (spec order)
    # ------------------------------------------------------------------ #

    def _check_liveness(self, idx: int) -> None:
        """Check 1 — every expected bot must have a fresh heartbeat."""
        max_age = _int(
            self.config.get("immune.heartbeat_max_age_bars", 30), 30
        )
        for bot in EXPECTED_BOTS:
            hb = self._latest_heartbeat(bot)
            if hb is None:
                self._emit_alert(
                    idx, "bot_silent", 4, {"bot": bot, "age_bars": None}
                )
                continue
            age = idx - int(hb["idx"])
            if age > max_age:
                self._emit_alert(
                    idx, "bot_silent", 4, {"bot": bot, "age_bars": age}
                )

    def _check_canary(self, idx: int) -> None:
        """Check 2 — sing a canary, then verify the PREVIOUS patrol's
        canary survived in bus history (the bus must retain AND
        deliver records). A missing canary is necrosis of the bus
        itself: every other guarantee is void."""
        canary: Dict[str, Any] = {"idx": idx, "patrol": self._patrol_count}
        self.bus.publish(TOPICS.IMMUNE_CANARY, canary)
        self.inc_metric("canaries_published")
        previous = self._prev_canary
        self._prev_canary = canary
        if previous is None:
            return  # first patrol — nothing to verify yet
        found = False
        for _seq, _ts, _topic, payload in self.bus.history(TOPICS.IMMUNE_CANARY):
            if not isinstance(payload, dict):
                continue
            if (
                payload.get("patrol") == previous.get("patrol")
                and payload.get("idx") == previous.get("idx")
            ):
                found = True
                break
        if not found:
            self._emit_alert(
                idx,
                "bus_necrosis",
                5,
                {
                    "missing_idx": previous.get("idx"),
                    "missing_patrol": previous.get("patrol"),
                },
            )

    def _check_metric_sanity(self, idx: int) -> None:
        """Check 3 — None/NaN metrics in the latest cached heartbeats,
        plus the Scribe journal-line stall watchdog."""
        # list(): a nested publish (a subscriber reacting to an alert)
        # may insert into the cache while we scan it.
        for bot in list(self._heartbeats.keys()):
            hb = self._latest_heartbeat(bot)
            if hb is None:
                continue
            metrics = hb.get("metrics")
            if not isinstance(metrics, dict):
                continue
            for key in sorted(metrics.keys(), key=str):
                value = metrics.get(key)
                if value is None:
                    self._emit_alert(
                        idx, "metric_nan", 3, {"bot": bot, "key": key}
                    )
                elif isinstance(value, float) and math.isnan(value):
                    self._emit_alert(
                        idx, "metric_nan", 3, {"bot": bot, "key": key}
                    )
        self._check_scribe_stall(idx)

    def _check_scribe_stall(self, idx: int) -> None:
        """Check 3b — the Scribe's journal_lines counter must increase
        between two consecutive cached heartbeats while bars were
        processed (hb2.idx > hb1.idx)."""
        cache = self._heartbeats.get("scribe")
        if cache is None or len(cache) < 2:
            return
        hb1, hb2 = cache[0], cache[1]
        if int(hb2["idx"]) <= int(hb1["idx"]):
            return  # no bars were processed between the two heartbeats
        metrics_1 = hb1.get("metrics")
        metrics_2 = hb2.get("metrics")
        lines_1 = _num_or_none(
            metrics_1.get("journal_lines") if isinstance(metrics_1, dict) else None
        )
        lines_2 = _num_or_none(
            metrics_2.get("journal_lines") if isinstance(metrics_2, dict) else None
        )
        if lines_1 is None or lines_1 <= 0.0:
            return  # no baseline yet — the journal had no lines to lose
        if lines_2 is None or lines_2 <= lines_1:
            self._emit_alert(
                idx,
                "scribe_stall",
                4,
                {
                    "hb1_idx": int(hb1["idx"]),
                    "hb2_idx": int(hb2["idx"]),
                    "journal_lines": lines_1,
                },
            )

    def _check_stuck_positions(self, idx: int) -> None:
        """Check 4 — gate.opened without a matching LATER gate.closed,
        open for more than max_open_bars. Read from bus history (the
        journal of record for lifecycle events)."""
        max_open_bars = _int(self.config.get("immune.max_open_bars", 200), 200)
        # Latest gate.closed seq per position id. A PositionRecord
        # payload carries "id"; a plain-dict payload may carry
        # "position_id" — accept both spellings.
        closed_seq: Dict[str, int] = {}
        for seq, _ts, _topic, payload in self.bus.history(TOPICS.GATE_CLOSED):
            if not isinstance(payload, dict):
                continue
            # v5.0 (I2): a restart settlement closes a position that never
            # opened in THIS bus's history — counting it here made the
            # GATE_CLOSED deque age faster than GATE_OPENED and eventually
            # produced a false stuck_position alert on every patrol.
            if str(payload.get("exit_reason", "") or "") == "restart_settlement":
                continue
            pid = payload.get("position_id") or payload.get("id")
            if isinstance(pid, str) and pid:
                closed_seq[pid] = seq
        for seq, _ts, _topic, payload in self.bus.history(TOPICS.GATE_OPENED):
            if not isinstance(payload, dict):
                continue
            pid = payload.get("position_id") or payload.get("id")
            if not (isinstance(pid, str) and pid):
                continue
            closed_after = closed_seq.get(pid)
            if closed_after is not None and closed_after > seq:
                continue  # properly closed after it opened
            entry_idx = payload.get("entry_idx")
            if isinstance(entry_idx, bool) or not isinstance(entry_idx, (int, float)):
                continue  # malformed open — nothing to age
            bars = idx - int(entry_idx)
            if bars > max_open_bars:
                self._emit_alert(
                    idx, "stuck_position", 4, {"position_id": pid, "bars": bars}
                )

    # ------------------------------------------------------------------ #
    # bus handlers
    # ------------------------------------------------------------------ #

    def _on_heartbeat(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Cache the latest two heartbeats per bot (metrics ride them).
        Any bot name is cached; the patrol only EXPECTS the nine."""
        bot = str(_field(payload, "bot", "") or "")
        if not bot:
            return
        raw_metrics = _field(payload, "metrics", {})
        metrics = dict(raw_metrics) if isinstance(raw_metrics, dict) else {}
        cache = self._heartbeats.get(bot)
        if cache is None:
            cache = deque(maxlen=self._HB_CACHE_DEPTH)
            self._heartbeats[bot] = cache
        cache.append(
            {
                "idx": _int(_field(payload, "idx", -1), -1),
                "status": str(_field(payload, "status", "") or ""),
                "metrics": metrics,
                "ts": _int(_field(payload, "ts", 0), 0),
            }
        )

    def _on_coroner_alert(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Translate a Coroner Poisson alarm into a HealthAlert and,
        when a non-human recipe exists, an Antibody proposal."""
        cod = _int(_field(payload, "cod", -1), -1)
        cls = str(_field(payload, "class", "") or "")
        fallback_idx = self._last_idx if self._last_idx >= 0 else 0
        idx = _int(_field(payload, "idx", None), fallback_idx)
        # Canonical key is derived from the cod; the payload's own
        # "class" label is supported as a fallback lookup spelling.
        derived = "cod_" + str(cod)
        candidates: List[str] = [derived]
        if cls and cls not in candidates:
            candidates.append(cls)
        key: Optional[str] = None
        entry: Optional[Dict[str, Any]] = None
        for candidate in candidates:
            found = self._catalog_entry(candidate)
            if found is not None:
                key = candidate
                entry = found
                break
        if entry is None:
            # Unknown pathogen: alert only (a human must classify it),
            # remember it in the inoculation log, never invent a recipe.
            pathogen = cls or derived
            self._emit_alert(
                idx,
                pathogen,
                UNKNOWN_SEVERITY,
                {"cod": cod, "class": pathogen, "unknown": True},
            )
            self._remember_pathogen(pathogen, idx, None)
            return
        illness = str(entry.get("illness") or key)
        severity = _int(entry.get("severity"), UNKNOWN_SEVERITY)
        requires_human = bool(entry.get("requires_human", False))
        recipe_id = entry.get("recipe_id")
        raw_patches = entry.get("patches", {})
        patches = dict(raw_patches) if isinstance(raw_patches, dict) else {}
        self._emit_alert(
            idx,
            illness,
            severity,
            {
                "cod": cod,
                "class": key,
                "recipe_id": recipe_id,
                "requires_human": requires_human,
            },
        )
        log_entry = self._remember_pathogen(illness, idx, recipe_id)
        if requires_human:
            self.log(
                "pathogen %s (cod=%d) requires a human — no antibody proposed"
                % (illness, cod)
            )
            return
        if not (isinstance(recipe_id, str) and recipe_id):
            # A recipe without a name inherits its class key.
            recipe_id = key
            log_entry["recipe_id"] = recipe_id
        known = int(log_entry["times_seen"]) > 1
        patch_text = ", ".join(
            "%s=%s" % (str(k), patches[k]) for k in sorted(patches, key=str)
        )
        detail = "cod=%s class=%s recipe=%s patches=[%s]" % (
            cod, key, recipe_id, patch_text,
        )
        rationale = (
            KNOWN_PATHOGEN_PREFIX + "; " + detail if known else detail
        )
        antibody = Antibody(
            ts=now_ms(),
            idx=idx,
            pathogen=illness,
            recipe_id=recipe_id,
            patches=patches,
            rationale=rationale,
        )
        self.inc_metric("antibodies_proposed")
        self.log(
            "antibody %s for %s (%s)"
            % (recipe_id, illness, "known pathogen" if known else "first sighting")
        )
        self.bus.publish(TOPICS.IMMUNE_ANTIBODY, antibody)

    # ------------------------------------------------------------------ #
    # catalog + memory
    # ------------------------------------------------------------------ #

    def _catalog_entry(self, key: str) -> Optional[Dict[str, Any]]:
        """Live pathogen-catalog lookup: the config entry for `key` is
        merged (field by field) over the DEFAULT_CATALOG entry. HOT-READ
        — the catalog is read at USE time, never cached. Returns None
        when the key is unknown to both sources."""
        entry: Dict[str, Any] = dict(DEFAULT_CATALOG.get(key, {}))
        catalog = self.config.get("immune.catalog", {})
        if isinstance(catalog, dict):
            override = catalog.get(key)
            if isinstance(override, dict):
                entry.update(override)
        return entry if entry else None

    def _remember_pathogen(
        self, pathogen: str, idx: int, recipe_id: Optional[str]
    ) -> Dict[str, Any]:
        """Update the inoculation log — the memory of every illness —
        and return the (new or updated) log entry. A pathogen seen
        again keeps its first_seen_idx and recipe (unless a hotter
        recipe arrives via config)."""
        entry: Optional[Dict[str, Any]] = None
        for existing in self._inoculation:
            if existing["pathogen"] == pathogen:
                existing["times_seen"] = int(existing["times_seen"]) + 1
                existing["last_action_idx"] = idx
                if recipe_id is not None:
                    existing["recipe_id"] = recipe_id
                entry = existing
                break
        if entry is None:
            entry = {
                "pathogen": pathogen,
                "first_seen_idx": idx,
                "times_seen": 1,
                "recipe_id": recipe_id,
                "last_action_idx": idx,
            }
            self._inoculation.append(entry)
        self.record_metric("inoculations", float(len(self._inoculation)))
        return entry

    # ------------------------------------------------------------------ #
    # small helpers
    # ------------------------------------------------------------------ #

    def _latest_heartbeat(self, bot: str) -> Optional[Dict[str, Any]]:
        """Newest cached heartbeat for `bot`, or None if it never sang."""
        cache = self._heartbeats.get(bot)
        if not cache:
            return None
        return cache[-1]

    def _emit_alert(
        self, idx: int, pathogen: str, severity: int, detail: Dict[str, Any]
    ) -> None:
        """Uniform alert: counters, metrics, bus event, journal line."""
        self._alert_counts[pathogen] = self._alert_counts.get(pathogen, 0) + 1
        self.inc_metric("alerts_total")
        self.inc_metric("alerts_" + pathogen)
        self.log(
            "ALERT %s severity=%d idx=%d detail=%s"
            % (pathogen, severity, idx, detail),
            "warning",
        )
        alert = HealthAlert(
            source="immune",
            ts=now_ms(),
            idx=idx,
            pathogen=pathogen,
            severity=severity,
            detail=dict(detail),
        )
        self.bus.publish(TOPICS.IMMUNE_ALERT, alert)
