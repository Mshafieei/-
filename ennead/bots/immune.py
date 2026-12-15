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
  5. Engine silence (v5.1, I1) — STRATEGIC SILENCE: every bot sings
     (heartbeats fresh, canaries intact) while the organism opens no
     position — the exact disease that consumed the last two sessions
     was invisible to a patrol that verifies LIVENESS, not LIVELIHOOD.
     A livelihood clock counts FREE bars since the last ``gate.opened``
     (reset on every open via subscription, aged on every closed bar
     that is not under a Maestro halt — policy-silence never counts);
     when it reaches ``immune.silent_after_bars`` (default 90) with at
     least ``immune.silent_min_live_bars`` (default 50) live bars seen
     and no Maestro halt in force, ``engine_silent`` is certified
     (severity 4). The recipe (``R9_investigate_signal``) is
     INVESTIGATIVE ONLY — it journals an immune alert and escalates to
     a human; it NEVER loosens a gate or touches config (the engine
     constitution forbids guess-loosening: silence may be honest).

RECIPE EFFICACY (v5.1, I2) — the PathogenTriage agent remembers every
antibody application and its outcome: a CoD pattern that RECURS after
its recipe was applied fails it (worked=False, recorded live in the
coroner handler); a pattern ABSENT through the following patrol window
clears it (worked=True, recorded by the patrol). Before re-applying a
recipe the patrol consults the verdict — "retry" (cold default),
"escalate" (2 failures or 3 applications: applied at severity+1),
"abandon" (3 failures: never re-applied; journaled as requires_human).
The v4.5 autopsy (the same no-op antibody R4 applied 7 times) can no
longer recur. The engine_silent recipe is judged the same way — worked
= trading resumed within 2 patrols of the alert.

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
scribe_stall=4, stuck_position=4, engine_silent=4 — raised to 5 by the
triage when the silence persists across escalated applications). The
catalog's engine-level entries (severity 5, requires_human, patches {})
exist so the very same pathogens can never receive an antibody through
the catalog path either — engine sicknesses need a human, not a patch.

Contract compliance:
  * HOT-READ RULE — every tunable, including the catalog, is read at
    USE time via self.config.get("immune.<key>", default); nothing is
    cached in __init__, so a mid-session Maestro patch takes effect on
    the very next patrol.
  * STRICT no-lookahead — patrols run at bar end over closed records;
    bus history is only ever read from the past.
  * Bus-only communication, stdlib only, no RNG, no print (log/metrics).

v5.3: blocker telemetry (I1 — engine_silent/calibration_death alerts
carry ``dominant_blocker``, the top actual rejection source of the last
heartbeat window), cumulative alert/triage tallies in the persist block
(I2, ``immune.persist_tallies`` — health_persist/health_restore) and the
cod_192 calibration_recovery catalog entry (C3, alert-only good news).
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import Antibody, HealthAlert, now_ms
from .base import BotBase

try:  # v5.1 (I2): recipe-efficacy memory — optional AI layer.
    from ..ai.agents import PathogenTriage
except Exception:  # pragma: no cover — the engine runs without the layer
    PathogenTriage = None  # type: ignore[assignment,misc]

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
    # v5.1 (I1): engine_silent joins them at its patrol severity (4,
    # not 5 — the organism is sick but the organs are provably alive);
    # the R9 recipe is investigative only, so the catalog can never
    # turn it into a config patch either.
    "bot_silent": {"severity": 5, "requires_human": True, "patches": {}},
    "bus_necrosis": {"severity": 5, "requires_human": True, "patches": {}},
    "metric_nan": {"severity": 5, "requires_human": True, "patches": {}},
    "scribe_stall": {"severity": 5, "requires_human": True, "patches": {}},
    "stuck_position": {"severity": 5, "requires_human": True, "patches": {}},
    "engine_silent": {
        "severity": 4, "requires_human": True, "patches": {},
        "recipe_id": "R9_investigate_signal",
    },
    # v5.1 (I2): the coroner's two corpse-less engine syndromes. CoD-190
    # zero_cadence (no position opened for >= 90 live bars, not halted) and
    # CoD-191 calibration_death (fovea's calibration pinned at/below the
    # dishonest floor for >= 60 bars). Both are INVESTIGATIVE ONLY:
    # severity 4, requires_human, EMPTY patches — the engine constitution
    # forbids gate-loosening recipes, and honest silence must be looked at
    # by a human, never patched away. An empty patches dict can never
    # touch config; the alert is the entire antibody.
    "cod_190": {
        "illness": "zero_cadence", "severity": 4, "requires_human": True,
        "patches": {},
    },
    "cod_191": {
        "illness": "calibration_death", "severity": 4, "requires_human": True,
        "patches": {},
    },
    # v5.3 (C3): CoD-192 calibration_recovery — the coroner certifies the
    # calibration ring's RETURN TO HEALTH after a CoD-191 era. GOOD news:
    # severity 3, no recipe, no patches, no human escalation — the alert
    # exists so the dashboard and the operator see the lens healing (the
    # positive twin of 191 was invisible until now).
    "cod_192": {
        "illness": "calibration_recovery", "severity": 3,
        "requires_human": False, "patches": {},
    },
}

#: Mandatory prefix for a repeat-sighting antibody rationale (spec text).
KNOWN_PATHOGEN_PREFIX: str = "known pathogen — instant triage; recipe re-suggested"

#: v5.1 (I1): the strategic-silence recipe — INVESTIGATIVE ONLY. It
#: journals an immune alert and a log line for a human; it never
#: proposes an antibody, never loosens a gate, never touches config
#: (the engine constitution forbids guess-loosening — silence may be
#: honest, and the only honest response to honest silence is a human
#: looking at the signal regime, not a quieter gate).
ENGINE_SILENT_RECIPE: str = "R9_investigate_signal"

#: Patrol severity of the engine_silent pathogen (the triage may raise
#: an escalated re-certification to 5, the top of the 1..5 scale).
ENGINE_SILENT_SEVERITY: int = 4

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

    Subscribes to heartbeats (liveness/metric surveillance), coroner
    alerts (pathogen translation) and — v5.1 (I1) — gate.opened (the
    livelihood clock: every opened position resets the strategic-silence
    counter). Patrols run from the engine's on_bar_end hook; other gate
    events are still read from bus history, never from a subscription.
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
        # v5.1 (I2): recipe-efficacy memory (retry/escalate/abandon per
        # recipe — the v4.5 no-op-antibody-×7 autopsy). None when the AI
        # layer is unavailable; every use site guards on it.
        self._triage = PathogenTriage() if PathogenTriage is not None else None
        # v5.1 (I2): outcome watches — {catalog key: {"recipe_id",
        # "patrol"}}. An applied recipe whose CoD pattern RECURS is
        # failed live in the coroner handler; one whose pattern stays
        # absent through the following patrol window is cleared here.
        self._outcome_watch: Dict[str, Dict[str, Any]] = {}
        # v5.1 (I2): recipes whose abandonment has already been journaled
        # (a terminal state — journaled once, never re-applied).
        self._abandoned_recipes: set = set()
        # v5.1 (I1): the livelihood clock. Reset to 0 by every
        # gate.opened; aged +1 on every closed bar that is not under a
        # Maestro halt (policy-silence never counts). Liveness (fresh
        # heartbeats) is not livelihood (opened positions).
        self._bars_since_open: int = 0
        self._last_open_idx: Optional[int] = None
        # engine_silent certification bookkeeping.
        self._engine_silent_alerts: int = 0
        self._silent_outcome_pending: bool = False
        self._silent_alert_patrol: int = -1
        self._silent_abandon_latched: bool = False
        # Seed the full metric schema so every heartbeat carries it.
        self.record_metric("patrols", 0.0)
        self.record_metric("alerts_total", 0.0)
        self.record_metric("antibodies_proposed", 0.0)
        self.record_metric("inoculations", 0.0)
        self.record_metric("canaries_published", 0.0)
        # v5.1 (I1/I2): livelihood + efficacy schema.
        self.record_metric("bars_since_open", 0.0)
        self.record_metric("engine_silent_alerts", 0.0)
        self.record_metric(
            "pathogen_triage",
            self._triage.state() if self._triage is not None else {},
        )
        # Wiring. Subscribing here keeps the bus subscription order
        # equal to the engine construction order (Immune is 8th).
        self.subscribe(TOPICS.HEARTBEAT, self._on_heartbeat)
        self.subscribe(TOPICS.CORONER_ALERT, self._on_coroner_alert)
        # v5.1 (I1): the livelihood clock rides the position lifecycle
        # itself — a subscription (not history) so the reset is exact.
        self.subscribe(TOPICS.GATE_OPENED, self._on_gate_opened)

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
        # v5.1 (I1): the livelihood clock ages on EVERY closed bar (the
        # patrol merely reads it); a gate.opened resets it mid-bar. Bars
        # under a Maestro halt do NOT age it — policy-silence (the
        # session is flat by decision) must not quietly accumulate
        # toward the pathology threshold; only free bars count.
        if not self._maestro_halt_active():
            self._bars_since_open += 1
        self.record_metric("bars_since_open", float(self._bars_since_open))
        # HOT-READ RULE: tunables are read at USE time, never cached.
        patrol_every = _int(self.config.get("immune.patrol_every", 10), 10)
        if patrol_every <= 0:
            return  # a disabled patrol is a config decision, not an error
        if idx <= 0 or idx % patrol_every != 0:
            return
        self._patrol_count += 1
        self.inc_metric("patrols")
        self.log("patrol #%d at bar %d" % (self._patrol_count, idx))
        # v5.1 (I2): first, close the books on recipes applied before
        # this patrol — absence of their CoD pattern through the window
        # that just elapsed is a SUCCESS outcome.
        self._resolve_outcome_watches()
        # Spec order: liveness, canary, metric sanity, stuck positions,
        # engine silence (v5.1).
        self._check_liveness(idx)
        self._check_canary(idx)
        self._check_metric_sanity(idx)
        self._check_stuck_positions(idx)
        self._check_engine_silence(idx)
        self._publish_triage_metric()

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

    # ------------------------------------------------------------------ #
    # v5.3 (I2 — tallies that survive the recycle)
    # ------------------------------------------------------------------ #

    def health_persist(self) -> Dict[str, Any]:
        """The cumulative alert/triage tallies for the per-symbol persist
        block. These used to be in-memory only, so every supervisor
        recycle zeroed them (live: aggregate immune_alerts showed 0 while
        the session history held alerts). NEVER raises; the snapshot path
        calls this every ~2s."""
        try:
            triage_state = {}
            if self._triage is not None:
                try:
                    triage_state = self._triage.state()
                except Exception:
                    triage_state = {}
            return {
                "alert_counts": dict(self._alert_counts),
                "engine_silent_alerts": int(self._engine_silent_alerts),
                "inoculations": [
                    {"pathogen": e.get("pathogen"),
                     "times_seen": e.get("times_seen")}
                    for e in self._inoculation
                ],
                "triage": triage_state,
            }
        except Exception:
            return {}

    def health_restore(self, st: Any) -> bool:
        """Merge a persisted health block back in (called AFTER the warm-up
        replay, so this-session alerts recorded during warm-up survive as
        the floor: per-pathogen counts max-merge, inoculation times_seen
        max-merge, triage counters merge). Tolerant of garbage: returns
        False untouched on anything malformed."""
        try:
            if not isinstance(st, dict):
                return False
            changed = False
            counts = st.get("alert_counts")
            if isinstance(counts, dict):
                for pathogen, count in counts.items():
                    if isinstance(pathogen, str) \
                            and isinstance(count, (int, float)) \
                            and not isinstance(count, bool) and int(count) > 0:
                        self._alert_counts[pathogen] = max(
                            self._alert_counts.get(pathogen, 0), int(count))
                        changed = True
            silent = st.get("engine_silent_alerts")
            if isinstance(silent, (int, float)) and not isinstance(silent, bool) \
                    and int(silent) > self._engine_silent_alerts:
                self._engine_silent_alerts = int(silent)
                self.record_metric(
                    "engine_silent_alerts", float(self._engine_silent_alerts))
                changed = True
            inocs = st.get("inoculations")
            if isinstance(inocs, list):
                seen = {e.get("pathogen"): e for e in self._inoculation}
                for entry in inocs:
                    if not isinstance(entry, dict):
                        continue
                    pathogen = entry.get("pathogen")
                    times = entry.get("times_seen")
                    if not isinstance(pathogen, str) \
                            or not isinstance(times, (int, float)) \
                            or isinstance(times, bool):
                        continue
                    if pathogen in seen:
                        cur = seen[pathogen]
                        cur["times_seen"] = max(
                            int(cur.get("times_seen", 0)), int(times))
                    else:
                        self._inoculation.append({
                            "pathogen": pathogen,
                            "first_seen_idx": -1,
                            "times_seen": int(times),
                            "recipe_id": None,
                            "last_action_idx": -1,
                        })
                    changed = True
            if self._triage is not None:
                try:
                    changed = self._triage.load_state(st.get("triage")) or changed
                except Exception:
                    pass
            if changed:
                self.inc_metric("health_restored")
            return changed
        except Exception:
            return False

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

    def _check_engine_silence(self, idx: int) -> None:
        """Check 5 (v5.1, I1) — STRATEGIC SILENCE.

        Every organ alive (checks 1-3 passed) while the organism has
        opened no position for `silent_after_bars` bars: the patrol
        verified liveness, never LIVELIHOOD — the exact disease that
        consumed the last two sessions. The recipe is INVESTIGATIVE
        ONLY (constitution: no guess-loosening — silence may be
        honest); it journals an alert and escalates to a human."""
        # (a) Resolve a pending outcome first: two patrols without a
        #     resumed trade means the investigative recipe failed to
        #     move anyone (it was never allowed to move a gate). While
        #     the 2-patrol window is still open the pathogen is NOT
        #     re-certified — each application must actually be JUDGED
        #     before the next one (the v4.5 no-op-×7 disease was exactly
        #     an application loop that never awaited a verdict).
        if self._silent_outcome_pending:
            if (self._patrol_count - self._silent_alert_patrol) < 2:
                return  # outcome window still open — await the verdict
            self._silent_outcome_pending = False
            if self._triage is not None:
                self._triage.record_outcome(ENGINE_SILENT_RECIPE, worked=False)
                self.log(
                    "immune: engine_silent persisted through 2 patrols — "
                    "recipe %s recorded failed" % ENGINE_SILENT_RECIPE,
                    "warning",
                )
            # fall through: the silence may still qualify — the verdict
            # gate below decides whether the recipe is re-applied at all.
        # (b) Certification conditions (HOT-READ thresholds).
        threshold = _int(self.config.get("immune.silent_after_bars", 90), 90)
        if threshold <= 0:
            return  # disabled by config decision, not an error
        min_live = _int(self.config.get("immune.silent_min_live_bars", 50), 50)
        warmup = _int(self.config.get("engine.warmup_bars", 0), 0)
        live_bars = max(0, idx - warmup)
        if self._bars_since_open < threshold or live_bars < min_live:
            return
        if self._maestro_halt_active():
            return  # the quiet is POLICY (a halt in force), not pathology
        # (c) Verdict gate (I2): a recipe that keeps failing is never
        #     re-applied blindly; escalation raises the severity.
        severity = ENGINE_SILENT_SEVERITY
        verdict = "retry"
        if self._triage is not None:
            verdict = self._triage.verdict(ENGINE_SILENT_RECIPE)
            if verdict == "abandon":
                if not self._silent_abandon_latched:
                    # Journal ONCE (a latched terminal state, not spam);
                    # a resumed trade re-arms the whole detection.
                    self._silent_abandon_latched = True
                    applied, _worked, failed = self._triage_counts(
                        ENGINE_SILENT_RECIPE
                    )
                    self.log(
                        "immune: recipe %s abandoned after %d failures "
                        "(requires_human)" % (ENGINE_SILENT_RECIPE, failed),
                        "error",
                    )
                    self._publish_triage_metric()
                return
            if verdict == "escalate":
                severity = min(5, ENGINE_SILENT_SEVERITY + 1)
                applied, _worked, _failed = self._triage_counts(
                    ENGINE_SILENT_RECIPE
                )
                self.log(
                    "immune: recipe %s escalating — silence persisted "
                    "across %d applications; severity raised to %d"
                    % (ENGINE_SILENT_RECIPE, applied, severity),
                    "warning",
                )
        # (d) Certify: journal the alert + the spec log line. NO
        #     antibody, NO gate change, NO config write — investigative
        #     only (the constitution forbids guess-loosening).
        self._engine_silent_alerts += 1
        self.record_metric(
            "engine_silent_alerts", float(self._engine_silent_alerts)
        )
        # v5.3 (I1 — blocker telemetry): the alert names the DOMINANT
        # BLOCKER of the last heartbeat window — "signal regime suspect"
        # alone never said WHAT was blocking (live: hours of operator
        # cycle-time; the answer was already on the heartbeats: z 56%,
        # edge 23% of the blocks). Pure observability — the alert stays
        # investigative-only, nothing consumes this field for decisions.
        blockers = self._blocker_telemetry()
        self._emit_alert(
            idx,
            "engine_silent",
            severity,
            {
                "bars_since_open": self._bars_since_open,
                "last_open_idx": self._last_open_idx,
                "recipe_id": ENGINE_SILENT_RECIPE,
                "requires_human": True,
                "investigative_only": True,
                "dominant_blocker": blockers[0],
                "blockers": blockers[1],
            },
        )
        self.log(
            "immune: engine_silent — organs alive, organism not trading; "
            "signal regime suspect, NOT loosening gates (constitution); "
            "dominant_blocker=%s" % blockers[0],
            "warning",
        )
        # (e) Efficacy bookkeeping: the application is recorded and the
        #     outcome watch arms — worked = trading resumes within 2
        #     patrols (the gate.opened handler answers it live).
        if self._triage is not None:
            self._triage.record_apply(ENGINE_SILENT_RECIPE)
            self._silent_outcome_pending = True
            self._silent_alert_patrol = self._patrol_count
            self._publish_triage_metric()

    def _maestro_halt_active(self) -> bool:
        """Is a Maestro halt currently in force? (v5.1, I1)

        Immune cannot see Maestro's private state (bus-only contract),
        so it reads the record: a halt is active when the newest
        ``maestro.halt`` is newer than the newest ``maestro.resume``
        (a tilt halt resumes after its cooldown; a daily-loss halt
        never does — its silence is policy, not pathology). The cached
        Maestro heartbeat's ``halted`` metric corroborates, covering a
        halt whose bus records aged out of history."""
        last_halt = self.bus.last(TOPICS.MAESTRO_HALT)
        if last_halt is not None:
            last_resume = self.bus.last(TOPICS.MAESTRO_RESUME)
            if last_resume is None or int(last_resume[0]) < int(last_halt[0]):
                return True
        hb = self._latest_heartbeat("maestro")
        if hb is not None:
            metrics = hb.get("metrics")
            if isinstance(metrics, dict):
                halted = _num_or_none(metrics.get("halted"))
                if halted is not None and halted > 0.0:
                    return True
        return False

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
        # v5.1 (I2): this sighting IS the outcome of the previous
        # application for the same pattern — the CoD recurred, so that
        # application failed. Recorded BEFORE any verdict gating (a dead
        # recipe's last failure still counts) and before the new
        # application arms a fresh watch.
        watch = self._outcome_watch.pop(key, None)
        if watch is not None and self._triage is not None:
            self._triage.record_outcome(str(watch["recipe_id"]), worked=False)
            self.log(
                "immune: recipe %s failed — %s recurred after application"
                % (watch["recipe_id"], key),
                "warning",
            )
        illness = str(entry.get("illness") or key)
        severity = _int(entry.get("severity"), UNKNOWN_SEVERITY)
        requires_human = bool(entry.get("requires_human", False))
        recipe_id = entry.get("recipe_id")
        raw_patches = entry.get("patches", {})
        patches = dict(raw_patches) if isinstance(raw_patches, dict) else {}
        # v5.1 (I2): the recipe-name fixup moved BEFORE the alert so the
        # triage verdict (which needs the final recipe id) can raise the
        # alert severity on escalation too. Same end state as before —
        # the inoculation entry still lands on the fixed recipe id.
        if not requires_human and not (isinstance(recipe_id, str) and recipe_id):
            recipe_id = key  # a recipe without a name inherits its class key
        # v5.1 (I2): consult the recipe-efficacy memory BEFORE proposing.
        # An abandoned recipe keeps the escalated alert severity (the
        # pathology has already proven worse than its catalog baseline —
        # the alert must never grow calmer as the ladder climbs).
        verdict = "retry"
        if self._triage is not None and not requires_human:
            verdict = self._triage.verdict(str(recipe_id))
            if verdict in ("escalate", "abandon"):
                severity = min(5, severity + 1)
        # v5.3 (I1): the calibration-death alert names its DOMINANT BLOCKER
        # — "calibration pinned" alone cost hours of operator cycle-time
        # (theta was never the blocker; z and edge were). Same telemetry as
        # engine_silent below; pure observability, never a decision input.
        _alert_detail = {
            "cod": cod,
            "class": key,
            "recipe_id": recipe_id,
            "requires_human": requires_human,
            "verdict": verdict,
        }
        if key == "cod_191":
            _alert_detail["dominant_blocker"] = self._dominant_blocker()
        self._emit_alert(idx, illness, severity, _alert_detail)
        log_entry = self._remember_pathogen(illness, idx, recipe_id)
        if requires_human:
            self.log(
                "pathogen %s (cod=%d) requires a human — no antibody proposed"
                % (illness, cod)
            )
            return
        if verdict == "abandon":
            # v5.1 (I2): the recipe is dead — do not re-apply it. The
            # pathogen itself stays visible (the alert above fired and
            # the inoculation log was updated); only the antibody
            # proposal is suppressed. The abandonment is journaled ONCE
            # per recipe (a terminal state, not a per-sighting chant).
            if str(recipe_id) not in self._abandoned_recipes:
                self._abandoned_recipes.add(str(recipe_id))
                _applied, _worked, failed = self._triage_counts(str(recipe_id))
                self.log(
                    "immune: recipe %s abandoned after %d failures (requires_human)"
                    % (recipe_id, failed),
                    "error",
                )
                self._publish_triage_metric()
            return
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
        if verdict == "escalate":
            # v5.1 (I2): an escalated application says so in its rationale.
            rationale = "ESCALATED by triage (repeated failure) — " + rationale
            self.log(
                "immune: recipe %s escalating — %s persisted across "
                "applications; severity raised to %d"
                % (recipe_id, key, severity),
                "warning",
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
        # v5.1 (I2): the application is recorded and the recipe goes on
        # outcome watch — a recurrence of the SAME CoD pattern fails it
        # (live, at the top of this handler); absence through the
        # following patrol window clears it (patrol resolution).
        if self._triage is not None:
            self._triage.record_apply(str(recipe_id))
            self._outcome_watch[key] = {
                "recipe_id": str(recipe_id),
                "patrol": self._patrol_count,
            }
            self._publish_triage_metric()

    def _on_gate_opened(self, payload: Any, meta: Dict[str, Any]) -> None:
        """v5.1 (I1): the livelihood clock — every opened position resets
        the strategic-silence counter (a subscription, so the reset is
        exact even mid-bar). A resumed trade also answers any pending
        engine_silent outcome (worked=True) and re-arms the detection."""
        self._bars_since_open = 0
        self._last_open_idx = _int(_field(payload, "entry_idx", -1), -1)
        self.record_metric("bars_since_open", 0.0)
        self._silent_abandon_latched = False
        if self._silent_outcome_pending:
            self._silent_outcome_pending = False
            if self._triage is not None:
                self._triage.record_outcome(ENGINE_SILENT_RECIPE, worked=True)
                self.log(
                    "immune: engine_silent resolved — trading resumed; "
                    "recipe %s recorded worked" % ENGINE_SILENT_RECIPE
                )
                self._publish_triage_metric()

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

    def _resolve_outcome_watches(self) -> None:
        """v5.1 (I2): an applied recipe whose CoD pattern stayed ABSENT
        through the following patrol window earned worked=True (the
        recurrence case is caught live in the coroner handler, which
        records worked=False). Runs at the head of every patrol."""
        if not self._outcome_watch:
            return
        if self._triage is None:
            self._outcome_watch.clear()
            return
        for key in list(self._outcome_watch.keys()):
            watch = self._outcome_watch[key]
            if self._patrol_count >= int(watch.get("patrol", 0)) + 1:
                recipe_id = str(watch.get("recipe_id", ""))
                del self._outcome_watch[key]
                self._triage.record_outcome(recipe_id, worked=True)
                self.log(
                    "immune: recipe %s worked — %s absent through the "
                    "following patrol window" % (recipe_id, key)
                )
        self._publish_triage_metric()

    def _triage_counts(self, recipe_id: str) -> tuple:
        """(applied, worked, failed) for `recipe_id` from the triage
        state — (0, 0, 0) while cold or when the layer is absent."""
        if self._triage is None:
            return (0, 0, 0)
        st = self._triage.state().get(recipe_id, {})
        if not isinstance(st, dict):
            return (0, 0, 0)
        return (
            int(st.get("applied", 0) or 0),
            int(st.get("worked", 0) or 0),
            int(st.get("failed", 0) or 0),
        )

    def _publish_triage_metric(self) -> None:
        """v5.1 (I2): the triage state rides every heartbeat (empty dict
        while cold or when the AI layer is unavailable)."""
        self.record_metric(
            "pathogen_triage",
            self._triage.state() if self._triage is not None else {},
        )

    # ------------------------------------------------------------------ #
    # small helpers
    # ------------------------------------------------------------------ #

    def _latest_heartbeat(self, bot: str) -> Optional[Dict[str, Any]]:
        """Newest cached heartbeat for `bot`, or None if it never sang."""
        cache = self._heartbeats.get(bot)
        if not cache:
            return None
        return cache[-1]

    # ------------------------------------------------------------------ #
    # v5.3 (I1 — blocker telemetry)
    # ------------------------------------------------------------------ #

    def _blocker_telemetry(self) -> Tuple[str, Dict[str, int]]:
        """The dominant actual rejection source of the last heartbeat
        window: (dominant, {source: count}).

        Sources, all read from the two LATEST cached heartbeats per bot
        (the delta between them = the last ~25 bars — cumulative counters
        become per-window flow):
          * fovea internal blocks — z / edge / cost / ic_dishonest /
            direction / z_warmup (vrc_blocked_* metrics);
          * "cadence" — fovea candidates that PASSED all VRC gates but
            never fired a detection (vrc_candidates - events; the focus
            crossing / cooldown / conflict suppressions);
          * gatekeeper rejections (rejected_* metrics).
        Pure observability: nothing in the engine consumes this for a
        trading decision. Returns ("unknown", {}) when no deltas exist
        (both heartbeats carry the same counters — e.g. right after boot)."""
        blockers: Dict[str, int] = {}

        def _delta(bot: str, prefix: str = "") -> Dict[str, int]:
            cache = self._heartbeats.get(bot)
            if not cache or len(cache) < 2:
                return {}
            older, newer = cache[0], cache[-1]
            om = older.get("metrics") or {}
            nm = newer.get("metrics") or {}
            if not isinstance(om, dict) or not isinstance(nm, dict):
                return {}
            out: Dict[str, int] = {}
            for key, val in nm.items():
                if prefix and not key.startswith(prefix):
                    continue
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    continue
                prev = om.get(key)
                if isinstance(prev, bool) or not isinstance(prev, (int, float)):
                    prev = 0.0
                d = int(val) - int(prev)
                if d > 0:
                    out[key] = d
            return out

        for key, d in _delta("fovea", "vrc_blocked_").items():
            if key == "vrc_blocked_total":
                continue  # the SUM of all blockers, never a blocker itself
            blockers[key.replace("vrc_blocked_", "")] = d
        # "cadence": VRC-gate survivors suppressed downstream of the gates
        # (focus crossing / cooldown / conflict) — honest arithmetic on the
        # same two heartbeats' counters.
        fov = _delta("fovea")
        candidates = fov.get("vrc_candidates", 0)
        events = fov.get("events_long", 0) + fov.get("events_short", 0)
        if candidates - events > 0:
            blockers["cadence"] = candidates - events
        for key, d in _delta("gatekeeper", "rejected_").items():
            blockers[key.replace("rejected_", "gate:")] = d
        if not blockers:
            return "unknown", {}
        dominant = max(blockers, key=lambda k: blockers[k])
        return dominant, blockers

    def _dominant_blocker(self) -> str:
        """v5.3 (I1): just the dominant blocker name (alert payloads)."""
        try:
            return self._blocker_telemetry()[0]
        except Exception:
            return "unknown"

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
