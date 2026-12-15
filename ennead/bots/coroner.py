"""ENNEAD Coroner bot — cause-of-death forensics for losing trades.

"Every losing trade gets a post-mortem; every death gets a certificate."

The Coroner is the engine's medical examiner. It NEVER touches the engine:
no closes, no patches, no orders — it reads closed position records and
publishes verdicts. Immune turns the verdicts into antibodies; Maestro
decides what to do with them. The Coroner only names the cause of death.

ICD-style cause-of-death codes (a loser may carry SEVERAL codes; the
PRIMARY cause is the first match in COD_PRIORITY order
[101, 107, 106, 102, 103, 108, 104, 105, 199]):

  CoD-101 stale_detection  — exit_reason "thesis_decay" with bars_held <= 8:
                             the thesis died almost immediately, so the
                             entry rode dying information (detection leak).
  CoD-102 chop_conflict    — at least one fovea.conflict record inside the
                             position's own [entry_idx, exit_idx] window
                             (the market was arguing with itself).
  CoD-103 breath_forced    — brackets.forced is True/1/1.0: the bracket was
                             clamped to its band (unnatural breathing).
  CoD-104 shock_death      — exit_reason "shock" (a breath.alarm exit).
  CoD-105 silence_timeout  — exit_reason "silence_timeout" (Echo's clock).
  CoD-106 echo_lag         — "thesis_decay" with exit_detail.bars_below >
                             2 * echo.eval_period: Echo pulled the trigger
                             long after the information had died.
  CoD-107 whipsaw_reentry  — an earlier closed LOSING record with the SAME
                             side exited within coroner.cooldown_bars before
                             this entry (the engine re-grabbed the knife).
  CoD-199 idiopathic       — none of the above: a death without a cause.

ENGINE SYNDROMES (v5.1, C3) — deaths WITHOUT a corpse. The coroner used
  to see only closed positions, so the engine's dominant pathology
  (total silence: 0 trades for 7.5h) was invisible BY CONSTRUCTION.
  Both are watched live from the bar-end/heartbeat path and certify
  through the SAME certificate + Poisson machinery as trade deaths
  (they never inflate losses_certified):

  CoD-190 zero_cadence     — no position opened for >= 90 live bars while
                             the engine is NOT halted (a maestro halt is
                             silence by DECISION, not a pathology).
                             Re-certifies every additional 90 silent bars
                             so the Poisson layer can accumulate evidence.
  CoD-191 calibration_death — fovea's calibration pinned at/below the
                             dishonest floor (heartbeat metric
                             vrc_cal_ratio <= 0.26) for >= 60 consecutive
                             bars — every detection it stamps is
                             systematically oversized. Re-certifies every
                             additional 60 pinned bars.

THE POISSON SURPRISE LAYER (the structural-bug alarm): a leak class firing
more often than chance allows is not bad luck — it is a STRUCTURAL BUG in
some other bot. Over the last coroner.poisson_window closed records, the
observed count of each class is tested against a Poisson tail with
expected = baseline_rate * window_size; when P(X >= observed) <=
coroner.poisson_p with at least a window-scaled minimum of occurrences
(v5.1, C2: max(1, min(coroner.min_signal, window_size // 50)) — the fixed
min_signal=3 made the alarm unreachable at ~1 loss per session), a
coroner.alert is published (anti-spam: a class re-alerts only after its
observed count has grown by another minimum since the last alert).
Baselines are LEARNED (v5.1, C1): the LeakTriage agent EWMAs the observed
per-window rate of every class; while cold (< 30 scan windows) it returns
the config value, so a fresh engine starts identical to v5.0.

Contract compliance:
  * Subscriptions: gate.closed (the full PositionRecord payload — the
    autopsy intake), gate.opened (CoD-190 clock reset), heartbeat (fovea's
    calibration honesty, CoD-191) and maestro.halt / maestro.resume (a
    halt is silence by decision, not a pathology). The payload's `cod`
    field is NEVER written back (it is filled conceptually here, on the
    certificates this bot publishes).
  * HOT-READ RULE — every tunable is read at USE time via
    self.config.get(...); nothing is cached in __init__, so Maestro's
    mid-session patches take effect on the very next certificate.
  * No lookahead by construction: only already-closed records and
    already-published bus history are ever inspected.
  * Bus-only communication, stdlib only, no RNG, no print (log/metrics).
  * PAPER ONLY: no exchange, no network, no live orders.

v5.3: CoD-109 toll_donation (C1, ``coroner.toll_donation`` — the
fee-dominated exit class), syndrome-excluded learned baselines (C2,
``coroner.learn_syndrome_baselines`` — synthetic records stop teaching
the Poisson alarm when disarmed), CoD-192 calibration_recovery (C3 —
the healing twin of 191, always excluded from baseline learning), and
restart_seal closes join restart_settlement as bookkeeping (RS).
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

from ..core.config import Config
from ..core.events import TOPICS, Bus
from .base import BotBase

__all__ = ["CoronerBot", "COD_PRIORITY", "CODE_LABELS", "CODE_LABELS_FA"]

# ---------------------------------------------------------------------------
# Cause-of-death vocabulary (fixed by spec; not tunables)
# ---------------------------------------------------------------------------

# Priority order: the FIRST matching code becomes the primary cause of death.
# v5.1 (B5, C3): 190/191 are ENGINE SYNDROMES (no corpse) — the _classify
# ladder can never attach them to a trade record; riding COD_PRIORITY puts
# them in the metric schema, the ledger and the Poisson scan like every
# other class.
# v5.3 (C1/C3): 109 toll_donation (the fee-dominated exit class — fees were
# 59% of the live net loss and no CoD named it) and 192 calibration_recovery
# (a calibration return-to-health after a CoD-191 era — the positive twin,
# so the dashboards can see the lens healing, not only dying).
COD_PRIORITY: Tuple[int, ...] = (
    101, 107, 106, 102, 103, 108, 109, 104, 105, 199, 190, 191, 192,
)
_COD_SET = frozenset(COD_PRIORITY)

# English machine labels (logs and ledger summary).
CODE_LABELS: Dict[int, str] = {
    101: "stale_detection",
    102: "chop_conflict",
    103: "breath_forced",
    104: "shock_death",
    105: "silence_timeout",
    106: "echo_lag",
    107: "whipsaw_reentry",
    108: "stop_death",
    109: "toll_donation",
    190: "zero_cadence",
    191: "calibration_death",
    192: "calibration_recovery",
    199: "idiopathic",
}

# Persian labels (used only inside the human-readable ledger summary).
CODE_LABELS_FA: Dict[int, str] = {
    101: "تشخیصِ کهنه",
    102: "برخوردِ رنج",
    103: "نفسِ مصنوعی",
    104: "مرگِ شوکی",
    105: "اتمامِ سکوت",
    106: "تأخیرِ پژواک",
    107: "بازگشتِ شلاقی",
    108: "مرگِ استاپ",
    109: "هدیهٔ عوارض",
    190: "سکوتِ کادنس",
    191: "مرگِ کالیبراسیون",
    192: "بهبودِ کالیبراسیون",
    199: "بی‌علت",
}

# Exit-reason literals (shared vocabulary; see core.types.PositionRecord).
_REASON_DECAY: str = "thesis_decay"
_REASON_SHOCK: str = "shock"
_REASON_SILENCE: str = "silence_timeout"
_REASON_SL: str = "sl"  # v5.0 (C1): the bracket stop — the engine's biggest leak

# Spec constants (fixed thresholds, NOT hot-read tunables).
STALE_BARS_MAX: int = 8              # CoD-101: bars_held upper bound (<=)
DEFAULT_BASELINE_RATE: float = 0.06  # expected share of a leak class per trade

# v5.1 (B5, C3): engine-syndrome constants (same convention — fixed
# thresholds, NOT hot-read tunables). CoD-190's Poisson baseline comes
# from coroner.baseline_rates like every other code (0.25 default).
ZERO_CADENCE_BARS: int = 90      # CoD-190: bars since last gate.opened (>=)
ZERO_CADENCE_MIN_BARS: int = 50  # CoD-190: engine must be at least this old
COD190_BASELINE: float = 0.25    # CoD-190: expected share per window record
CAL_FLOOR_RATIO: float = 0.26    # CoD-191: vrc_cal_ratio at/below = pinned
CAL_DEATH_BARS: int = 60         # CoD-191: consecutive pinned bars (>=)
# v5.3 (C3): CoD-192 calibration_recovery — the certificate issued when
# the UNCLIPPED cal ratio returns to >= 1.0 with a mature ring (cal_n >=
# 60) after a CoD-191 era. Pure observability (the healing twin of 191);
# its synthetic records NEVER feed the learned Poisson baselines.
CAL_RECOVERY_RATIO: float = 1.0  # CoD-192: unclipped ratio at/above = healthy
CAL_RECOVERY_MIN_N: int = 60     # CoD-192: ring must be mature to certify

# Poisson numerics: the complemented-CDF sum saturates at this many terms.
_POISSON_K_CAP: int = 1000
_POISSON_TERM_EPS: float = 1e-18     # "terms have vanished" relative threshold


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Field access accepting both dict payloads and dataclass payloads."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _num(value: Any, default: float) -> float:
    """Coerce to float, falling back to `default` on garbage."""
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int) -> int:
    """Coerce to int, falling back to `default` on garbage."""
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


class CoronerBot(BotBase):
    """Forensic pathologist of the ENNEAD paper engine (see module docstring).

    Intake: gate.closed (trade autopsies), gate.opened (CoD-190 clock
    reset), heartbeat (fovea's calibration honesty, CoD-191) and
    maestro.halt / maestro.resume (a halt is silence by DECISION, not a
    pathology). Winners are counted; losers are dissected, receive an
    ICD-style cause-of-death certificate on coroner.cod, and feed the
    sliding Poisson-surprise window that turns repeated leak classes into
    coroner.alert structural-bug alarms. v5.1 (B5, C3): engine syndromes
    with no corpse (CoD-190 zero_cadence, CoD-191 calibration_death)
    certify through the same machinery from the bar-end/heartbeat path.
    """

    name = "coroner"

    # Bounded-memory housekeeping (implementation bounds, NOT trading
    # tunables, therefore class constants rather than config keys).
    _HISTORY_MAX = 4096   # normalized closed records kept (self-history)
    _CERTS_MAX = 4096     # cause-of-death certificates retained

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)
        # Self-history of EVERY closed record (winners too), oldest first.
        # Keys: id, side, entry_idx, exit_idx, pnl, pnl_r, loser,
        #       exit_reason, bars_held, bars_below, forced, codes
        self._closed: Deque[Dict[str, Any]] = deque(maxlen=self._HISTORY_MAX)
        # Issued certificates (newest last); certificates() hands out copies.
        self._certificates: Deque[Dict[str, Any]] = deque(maxlen=self._CERTS_MAX)
        # Anti-spam bookkeeping: observed count per class at the moment its
        # last alert was published.
        self._last_alerted: Dict[int, int] = {}

        # v5.1 (B5, C1): the triage agent — Poisson baselines become
        # LEARNED (per-CoD EWMA of the observed window rate) instead of
        # static config guesses; cold (< 30 scan windows) = the config
        # value, so a fresh engine starts identical to v5.0.
        try:
            from ..ai.agents import LeakTriage
            self._triage = LeakTriage()
        except Exception:
            self._triage = None

        # v5.1 (B5, C3): engine-syndrome watch state (the bar-end /
        # heartbeat path — deaths without corpses).
        self._last_idx: int = -1            # newest closed bar seen
        self._last_bar_idx: int = -1        # on_bar_end dedupe guard
        self._live_bars: int = 0            # engine age in closed bars
        # v56 (W6/NOTES-v55 #4): False until the first POST-warmup bar —
        # the replay backfill must never feed the syndrome clocks.
        self._live_started: bool = False
        self._bars_since_open: int = 0      # CoD-190 clock (gate.opened resets)
        self._cod190_next_level: int = ZERO_CADENCE_BARS  # re-cert cadence
        self._maestro_halted: bool = False  # True between halt and resume
        self._cal_pinned_since: Optional[int] = None      # CoD-191 onset idx
        self._cod191_next_level: int = CAL_DEATH_BARS     # re-cert cadence
        # v5.3 (C3): CoD-192 recovery watch — armed the moment a CoD-191
        # certificate fires; certified once when the unclipped ratio
        # returns to >= 1.0 on a mature ring, then disarmed.
        self._cal_recovery_watch: bool = False
        self._cal_recovery_done: bool = False

        # Seed the full metric schema so every heartbeat carries it.
        self.record_metric("losses_certified", 0.0)
        self.record_metric("healthy_exits", 0.0)
        for _code in COD_PRIORITY:
            self.record_metric(f"cod_{_code}_count", 0.0)
            self.record_metric(f"alerts_cod_{_code}", 0.0)
        # v5.1 (B5): syndrome-watch + learned-baseline heartbeat metrics.
        self.record_metric("cod190_bars_since_open", 0.0)
        self.record_metric("cod191_cal_floor_bars", 0.0)
        self.record_metric("triage_baselines",
                           self._triage.state() if self._triage is not None else {})

        # The morgue's intake: closed positions arrive for autopsy.
        self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)
        # v5.1 (B5, C3): the coroner's eyes widened — total silence and a
        # dishonest calibration are pathologies that leave NO corpse, so
        # they are watched live from the bar-end/heartbeat path.
        self.subscribe(TOPICS.GATE_OPENED, self._on_gate_opened)
        self.subscribe(TOPICS.HEARTBEAT, self._on_heartbeat)
        self.subscribe(TOPICS.MAESTRO_HALT, self._on_maestro_halt)
        self.subscribe(TOPICS.MAESTRO_RESUME, self._on_maestro_resume)

    # ------------------------------------------------------------------ #
    # lifecycle hooks
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        super().start()
        self.log("morgue open — every loser gets a certificate, "
                 "every silence gets a name")

    def stop(self) -> None:
        m = self.metrics()
        self.log(
            f"morgue closed — {int(m.get('losses_certified', 0.0))} certified, "
            f"{int(m.get('healthy_exits', 0.0))} healthy exits"
        )

    def on_bar_end(self, idx: int) -> None:
        """v5.1 (B5, C3): the syndrome watch — one tick per closed bar.

        The coroner used to see ONLY corpses; the engine's dominant
        pathology (total silence: 0 trades for hours) was invisible BY
        CONSTRUCTION. CoD-190 (zero_cadence) and CoD-191
        (calibration_death) are certified here through the same
        certificate + Poisson machinery as trade deaths, so they alarm
        with p-values and feed Immune as antibody candidates."""
        idx = int(idx)
        self._last_idx = idx
        # v56 (W6 / NOTES-v55 pending #4): the warm-up history burst is NOT
        # live data (the same rule as gatekeeper's warmup reject). The
        # 2-second replay backfill used to mint ~15 CoD-190 certificates at
        # boot and start CoD-191 streaks on replay calibration — a Poisson
        # burst that armed wrong antibodies (the Dec-9 band-widening
        # poisoning). Replay bars are now invisible to the syndrome clocks;
        # the LIVE clocks start from zero on the first post-warmup bar.
        warmup_bars = _int(self.config.get("engine.warmup_bars", 0) or 0, 0)
        if warmup_bars > 0 and idx < warmup_bars:
            return
        if not self._live_started:
            self._live_started = True
            self._live_bars = 0
            self._bars_since_open = 0
            self._cod190_next_level = ZERO_CADENCE_BARS
            self._cal_pinned_since = None
            self._cod191_next_level = CAL_DEATH_BARS
        if idx != self._last_bar_idx:
            self._last_bar_idx = idx
            self._live_bars += 1
            self._bars_since_open += 1
        self._check_zero_cadence(idx)
        self._check_calibration_death(idx)
        # Heartbeat visibility for the syndrome clocks.
        self.record_metric("cod190_bars_since_open", float(self._bars_since_open))
        self.record_metric(
            "cod191_cal_floor_bars",
            float(idx - self._cal_pinned_since)
            if self._cal_pinned_since is not None else 0.0,
        )

    # ------------------------------------------------------------------ #
    # public API
    # ------------------------------------------------------------------ #

    def ledger(self) -> Dict[str, int]:
        """Leak ledger: {"cod_101": count, ...} for every CoD class.

        The count of a class is the number of certificates carrying that
        code (as primary OR secondary) — i.e. the cod_<code>_count metric.
        """
        metrics = self.metrics()
        return {
            f"cod_{code}": int(metrics.get(f"cod_{code}_count", 0.0))
            for code in COD_PRIORITY
        }

    def ledger_summary(self) -> str:
        """Multi-line human-readable Persian summary of the leak ledger."""
        metrics = self.metrics()
        certified = int(metrics.get("losses_certified", 0.0))
        healthy = int(metrics.get("healthy_exits", 0.0))
        alerts_total = sum(
            int(metrics.get(f"alerts_cod_{code}", 0.0)) for code in COD_PRIORITY
        )
        lines: List[str] = [
            "دفترِ نشتی — گزارشِ پزشکِ قانونیِ موتورِ ENNEAD",
            f"باخت‌های گواهی‌شده: {certified} | خروج‌های سالم: {healthy} | "
            f"هشدارهای ساختاری: {alerts_total}",
        ]
        for code in COD_PRIORITY:
            count = int(metrics.get(f"cod_{code}_count", 0.0))
            alerts = int(metrics.get(f"alerts_cod_{code}", 0.0))
            flag = "  ← مشکوک به باگِ ساختاری!" if alerts > 0 else ""
            lines.append(
                f"  CoD-{code} {CODE_LABELS[code]} ({CODE_LABELS_FA[code]}): "
                f"{count}{flag}"
            )
        return "\n".join(lines)

    def certificates(self) -> List[Dict[str, Any]]:
        """Copies of every issued cause-of-death certificate, oldest first."""
        out: List[Dict[str, Any]] = []
        for cert in self._certificates:
            entry: Dict[str, Any] = {
                "position_id": cert["position_id"],
                "primary": cert["primary"],
                "secondary": list(cert["secondary"]),
                "codes": list(cert["codes"]),
                "pnl": cert["pnl"],
                "pnl_r": cert["pnl_r"],
                "exit_reason": cert["exit_reason"],
                "bars_held": cert["bars_held"],
            }
            if "detail" in cert:
                entry["detail"] = dict(cert["detail"])
            if cert.get("synthetic"):
                entry["synthetic"] = True
            out.append(entry)
        return out

    # ------------------------------------------------------------------ #
    # bus handlers
    # ------------------------------------------------------------------ #

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Autopsy one closed position: classify, certify, then scan the
        leak window for Poisson surprises. Winners are counted, not cut.

        v5.0 (C3): a ``restart_settlement`` is mark-to-market bookkeeping —
        it enters neither the morgue nor the Poisson window (it used to be
        certified as 199 and poison the structural-bug baseline).
        v5.3 (RS): a ``restart_seal`` (the supervisor's stop-time orphan
        seal) is the same class of bookkeeping — counted, never certified."""
        _reason_now = str(_get(payload, "exit_reason", "") or "")
        if _reason_now in ("restart_settlement", "restart_seal"):
            self.inc_metric("settlements_seen")
            return
        rec = self._normalize(payload)
        if rec["loser"]:
            # Classification runs BEFORE the record joins self-history:
            # CoD-107 may only cite strictly EARLIER losses.
            codes = self._classify(rec)
            rec["codes"] = codes
            self._issue_certificate(rec, codes)
        else:
            rec["codes"] = []
            self.inc_metric("healthy_exits")
            self.log(
                f"healthy exit {rec['id']} pnl={rec['pnl']:.2f} "
                f"({rec['pnl_r']:.2f}R) — counted, not certified"
            )
        # Self-history first (the Poisson window must include this record),
        # Poisson scan last (it hot-reads the live config).
        self._closed.append(rec)
        self._poisson_scan(rec["exit_idx"])

    # ------------------------------------------------------------------ #
    # v5.1 (B5, C3): engine-syndrome watch — deaths without corpses
    # ------------------------------------------------------------------ #

    def _on_gate_opened(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Every open resets the CoD-190 zero-cadence clock."""
        self._bars_since_open = 0
        self._cod190_next_level = ZERO_CADENCE_BARS

    def _on_maestro_halt(self, payload: Any, meta: Dict[str, Any]) -> None:
        """A maestro halt is silence by DECISION, not a pathology — the
        CoD-190 clock keeps running but certification is suspended until
        maestro.resume."""
        self._maestro_halted = True

    def _on_maestro_resume(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Resume re-arms CoD-190 certification."""
        self._maestro_halted = False

    def _on_heartbeat(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Fovea's calibration honesty, sampled from its heartbeat metrics
        (vrc_cal_ratio — the fovea v5.1 work). A pinned ratio (<= 0.26,
        the dishonest clip floor) starts/continues the CoD-191 streak; a
        healthy ratio resets it. A missing key skips that beat's check
        (older fovea / cold VRC); NaN belongs to Immune's metric_nan
        patrol, not to this streak.

        v5.3 (C3 — CoD-192 calibration_recovery): fovea publishes the
        UNCLIPPED ratio on the same key, so after a CoD-191 era this
        watcher also certifies the HEALING — the unclipped ratio back at
        >= 1.0 with a mature ring (cal_n >= 60). Pure observability: the
        synthetic 192 record never feeds the learned Poisson baselines
        (see _poisson_scan), so the alarm can never adapt to recovery."""
        if str(_get(payload, "bot", "") or "") != "fovea":
            return
        # v56 (W6): a replay-era heartbeat must not start the CoD-191 pin
        # streak — the syndrome clocks only know LIVE bars now.
        warmup_bars = _int(self.config.get("engine.warmup_bars", 0) or 0, 0)
        if warmup_bars > 0 and self._heartbeat_idx(payload) < warmup_bars:
            return
        metrics = _get(payload, "metrics", None)
        if not isinstance(metrics, dict) or "vrc_cal_ratio" not in metrics:
            return  # keys absent — skip this bar's check
        ratio = _num(metrics.get("vrc_cal_ratio"), float("nan"))
        if not math.isfinite(ratio):
            return
        if ratio <= CAL_FLOOR_RATIO:
            if self._cal_pinned_since is None:
                hb_idx = _int(_get(payload, "idx", None), -1)
                self._cal_pinned_since = hb_idx if hb_idx >= 0 else self._last_idx
            # else: keep the FIRST pinned idx — the streak is measured
            # from the onset of the pinning, not the latest sample.
        else:
            self._cal_pinned_since = None
            self._cod191_next_level = CAL_DEATH_BARS
        # v5.3 (C3): the recovery certificate — once per session, only
        # after a CoD-191 era actually fired (the watch is armed in
        # _certify_syndrome), only on a mature ring.
        if self._cal_recovery_watch and not self._cal_recovery_done \
                and ratio >= CAL_RECOVERY_RATIO:
            cal_n = _int(metrics.get("vrc_cal_n", 0), 0)
            if cal_n >= CAL_RECOVERY_MIN_N:
                self._cal_recovery_watch = False
                self._cal_recovery_done = True
                self._certify_syndrome(self._heartbeat_idx(payload), 192, {
                    "raw_ratio": round(ratio, 4),
                    "cal_n": cal_n,
                    "recovery_ratio": CAL_RECOVERY_RATIO,
                })

    def _heartbeat_idx(self, payload: Any) -> int:
        """v5.3 (C3): the heartbeat's own bar idx, falling back to the
        morgue's last-seen bar (heartbeat-cadence lag <= 25 bars, the
        documented CoD-191 sampling bound — same convention here)."""
        hb_idx = _int(_get(payload, "idx", None), -1)
        return hb_idx if hb_idx >= 0 else max(0, self._last_idx)

    def _check_zero_cadence(self, idx: int) -> None:
        """CoD-190 zero_cadence: no position opened for >= 90 live bars
        while the engine is NOT halted. Re-certifies every additional 90
        silent bars so the Poisson layer can accumulate evidence (a single
        certificate can never clear the p<=0.01 gate on its own)."""
        if self._bars_since_open < self._cod190_next_level:
            return
        if self._live_bars < ZERO_CADENCE_MIN_BARS:
            return  # too young to expect a cadence at all
        if self._maestro_halted:
            return  # silence by decision — Maestro already owns this one
        self._cod190_next_level += ZERO_CADENCE_BARS
        self._certify_syndrome(idx, 190, {
            "bars_since_open": self._bars_since_open,
            "live_bars": self._live_bars,
            "halted": False,
        })

    def _check_calibration_death(self, idx: int) -> None:
        """CoD-191 calibration_death: fovea's calibration pinned at/below
        the dishonest floor for >= 60 consecutive bars. Re-certifies every
        additional 60 pinned bars (same Poisson-evidence reasoning as
        CoD-190)."""
        if self._cal_pinned_since is None:
            return
        pinned = idx - self._cal_pinned_since
        if pinned < self._cod191_next_level:
            return
        self._cod191_next_level += CAL_DEATH_BARS
        self._certify_syndrome(idx, 191, {
            "pinned_bars": pinned,
            "first_pinned_idx": self._cal_pinned_since,
        })

    def _certify_syndrome(self, idx: int, code: int,
                          detail: Dict[str, Any]) -> None:
        """Certify an engine-level syndrome (CoD-190/191 — a death with no
        corpse) through the SAME certificate + Poisson machinery as trade
        deaths: a synthetic morgue record (so the sliding window counts
        it), a certificate on coroner.cod, and a Poisson scan so the class
        can surprise-alarm with a p-value and feed Immune as an antibody
        candidate. Synthetic records never inflate losses_certified (they
        are engine sicknesses, not trade losses) and never match the
        CoD-107 whipsaw scan (their side is empty)."""
        reason = CODE_LABELS.get(code, "syndrome")
        rec: Dict[str, Any] = {
            "id": f"{reason}@{idx}",
            "side": "",
            "entry_idx": idx,
            "exit_idx": idx,
            "pnl": 0.0,
            "pnl_r": 0.0,
            "loser": True,
            "exit_reason": reason,
            "bars_held": 0,
            "bars_below": 0,
            "forced": False,
            "codes": [code],
            "synthetic": True,
            "detail": dict(detail),
        }
        # v5.3 (C3): a CoD-191 era arms the recovery watch (CoD-192).
        if code == 191:
            self._cal_recovery_watch = True
        # Self-history first (the Poisson window must include this record),
        # certificate + Poisson scan after.
        self._closed.append(rec)
        self._issue_certificate(rec, [code])
        self._poisson_scan(idx)

    # ------------------------------------------------------------------ #
    # record intake
    # ------------------------------------------------------------------ #

    def _normalize(self, payload: Any) -> Dict[str, Any]:
        """Copy the closed-record fields the morgue needs. The payload is
        NEVER written back — PositionRecord.cod stays untouched (the codes
        live on this bot's certificates, conceptually filling it)."""
        pid = _get(payload, "id", None)
        if pid is None:
            # Defensive fallback: a dict payload may use "position_id".
            pid = _get(payload, "position_id", None)
        entry_idx = _int(_get(payload, "entry_idx", -1), -1)
        # A missing exit_idx degenerates the lifetime window to one bar.
        exit_idx = _int(_get(payload, "exit_idx", entry_idx), entry_idx)
        detail = _get(payload, "exit_detail", None)
        if not isinstance(detail, dict):
            detail = {}
        bars_held = _int(detail.get("bars_held", None), exit_idx - entry_idx)
        bars_below = _int(detail.get("bars_below", 0), 0)
        brackets = _get(payload, "brackets", None)
        if not isinstance(brackets, dict):
            brackets = {}
        forced_raw = brackets.get("forced", False)
        reason_raw = _get(payload, "exit_reason", None)
        pnl = _num(_get(payload, "pnl", None), 0.0)
        # v5.3 (C1): the toll fields ride the morgue record — CoD-109
        # toll_donation needs fees+slippage vs the gross move (the gate
        # payload always carries them; 0.0 defaults keep old replays safe).
        fees = max(0.0, _num(_get(payload, "fees", 0.0), 0.0))
        slippage = max(0.0, _num(_get(payload, "slippage_cost", 0.0), 0.0))
        return {
            "id": str(pid) if pid is not None else "",
            "side": str(_get(payload, "side", "") or ""),
            "entry_idx": entry_idx,
            "exit_idx": exit_idx,
            "pnl": pnl,
            "pnl_r": _num(_get(payload, "pnl_r", None), 0.0),
            # v5.0 (C2): a loser is pnl < 0 — breakeven and missing-pnl
            # records are NOT losers (maestro already treated pnl==0 as
            # breakeven; the asymmetry inflated losses_certified and the
            # Poisson baselines).
            "loser": pnl < 0.0,
            "exit_reason": str(reason_raw) if reason_raw is not None else None,
            "bars_held": bars_held,
            "bars_below": bars_below,
            # Truthy-one exactly per spec: True, 1 or 1.0 (0.0/False/2/"1" -> no).
            "forced": forced_raw in (True, 1, 1.0),
            "fees": fees,
            "slippage": slippage,
            "codes": [],
        }

    # ------------------------------------------------------------------ #
    # cause-of-death classification
    # ------------------------------------------------------------------ #

    def _classify(self, rec: Dict[str, Any]) -> List[int]:
        """Attach every matching CoD code, in COD_PRIORITY order; the first
        match is the primary cause of death. Tunables are hot-read HERE,
        at use time — never cached."""
        codes: List[int] = []

        # CoD-101 stale_detection: the thesis died almost immediately —
        # we entered on dying information.
        if (rec["exit_reason"] == _REASON_DECAY
                and rec["bars_held"] <= STALE_BARS_MAX):
            codes.append(101)

        # CoD-107 whipsaw_reentry (hot-read cooldown): a same-side loss
        # closed right before this entry.
        cooldown_bars = _int(self.config.get("coroner.cooldown_bars", 12), 12)
        if self._whipsaw_reentry(rec, cooldown_bars):
            codes.append(107)

        # CoD-106 echo_lag (hot-read echo.eval_period): Echo watched the
        # corpse for far longer than its own evaluation period.
        eval_period = _int(self.config.get("echo.eval_period", 3), 3)
        if (rec["exit_reason"] == _REASON_DECAY
                and rec["bars_below"] > 2 * eval_period):
            codes.append(106)

        # CoD-102 chop_conflict: Fovea reported conflicting focus inside the
        # position's own lifetime window (published history only — no
        # lookahead by construction).
        if self._chop_conflict(rec):
            codes.append(102)

        # CoD-103 breath_forced: the bracket was clamped (unnatural breathing).
        if rec["forced"]:
            codes.append(103)

        # v5.0 (C1): CoD-108 stop_death — a plain bracket stop. The reason
        # vocabulary had no class for the engine's DOMINANT loss (the SL
        # cohort was 47% of all trades and 80% of all dollars lost), so
        # every one of them fell through to 199 idiopathic and the leak
        # stayed invisible to Immune and the Poisson alarm.
        if rec["exit_reason"] == _REASON_SL:
            codes.append(108)

        # v5.3 (C1 — CoD-109 toll_donation): the fee-dominated exit. The
        # live autopsy showed fees+slippage ate 59% of the net loss while
        # no CoD class named the pattern (they hid inside 199/104).
        # Fires when the round-trip toll >= fee_mult x |gross move| —
        # the market barely moved and the venue took the trade. Gated by
        # coroner.toll_donation (default 0 = off, exact v5.2 catalogue);
        # the multiplier is coroner.toll_donation_fee_mult (default 2.0 —
        # the toll must be at least TWICE the move to certify a donation).
        if rec["loser"] and bool(int(self.config.get(
                "coroner.toll_donation", 0) or 0)):
            try:
                fee_mult = float(self.config.get(
                    "coroner.toll_donation_fee_mult", 2.0))
            except (TypeError, ValueError):
                fee_mult = 2.0
            if fee_mult > 0.0:
                toll = rec.get("fees", 0.0) + rec.get("slippage", 0.0)
                # gross move (price pnl before costs): pnl = gross - toll.
                gross_move = abs(rec["pnl"] + toll)
                if toll > 0.0 and toll >= fee_mult * gross_move:
                    codes.append(109)

        # CoD-104 shock_death.
        if rec["exit_reason"] == _REASON_SHOCK:
            codes.append(104)

        # CoD-105 silence_timeout.
        if rec["exit_reason"] == _REASON_SILENCE:
            codes.append(105)

        # CoD-199 idiopathic: a death without a cause.
        if not codes:
            codes.append(199)
        return codes

    def _whipsaw_reentry(self, rec: Dict[str, Any], cooldown_bars: int) -> bool:
        """True when an earlier closed LOSING record with the SAME side
        exited inside [entry_idx - cooldown_bars, entry_idx]. Only the
        bot's own self-history is consulted (the current record is not in
        it yet, so r2 is always strictly earlier)."""
        lo = rec["entry_idx"] - cooldown_bars
        hi = rec["entry_idx"]
        for prev in self._closed:
            if not prev["loser"]:
                continue
            if prev["side"] == rec["side"] and lo <= prev["exit_idx"] <= hi:
                return True
        return False

    def _chop_conflict(self, rec: Dict[str, Any]) -> bool:
        """True when at least one fovea.conflict record sits inside the
        position's own [entry_idx, exit_idx] window (inclusive). Bus
        history holds only already-published events, so this is
        lookahead-free by construction."""
        lo = rec["entry_idx"]
        hi = rec["exit_idx"]
        if hi < lo:
            return False  # degenerate lifetime window (malformed record)
        for record in self.bus.history(TOPICS.FOVEA_CONFLICT):
            payload = record[3]
            if not isinstance(payload, dict):
                continue
            c_idx = _int(payload.get("idx", None), -1)
            if c_idx >= 0 and lo <= c_idx <= hi:
                return True
        return False

    # ------------------------------------------------------------------ #
    # certification
    # ------------------------------------------------------------------ #

    def _issue_certificate(self, rec: Dict[str, Any], codes: List[int]) -> None:
        """Count every attached code, archive the certificate, publish it.

        v5.1 (B5, C3): synthetic syndrome records (CoD-190/191) ride the
        same machinery but never inflate losses_certified — they are
        engine sicknesses, not trade deaths."""
        for code in codes:
            self.inc_metric(f"cod_{code}_count")
        if not rec.get("synthetic"):
            self.inc_metric("losses_certified")
        certificate: Dict[str, Any] = {
            "position_id": rec["id"],
            "primary": codes[0],
            "secondary": list(codes[1:]),
            "codes": list(codes),
            "pnl": rec["pnl"],
            "pnl_r": rec["pnl_r"],
            "exit_reason": rec["exit_reason"],
            "bars_held": rec["bars_held"],
        }
        if rec.get("synthetic"):
            certificate["synthetic"] = True
            if isinstance(rec.get("detail"), dict):
                certificate["detail"] = dict(rec["detail"])
        self._certificates.append(certificate)
        # Publish an isolated copy: bus consumers can never mutate the
        # morgue's archive through the payload.
        published = dict(certificate)
        published["codes"] = list(certificate["codes"])
        published["secondary"] = list(certificate["secondary"])
        self.bus.publish(TOPICS.CORONER_COD, published)
        self.log(
            f"certificate {rec['id']}: primary=CoD-{codes[0]} codes={codes} "
            f"pnl={rec['pnl']:.2f} ({rec['pnl_r']:.2f}R) "
            f"reason={rec['exit_reason']} bars_held={rec['bars_held']}"
        )

    # ------------------------------------------------------------------ #
    # Poisson surprise — the structural-bug alarm
    # ------------------------------------------------------------------ #

    def _should_learn_baseline(self, window: List[Dict[str, Any]], code: int) -> bool:
        """v5.3 (C2): may THIS scan window teach the learned baseline for
        `code`? The observed rate handed to the triage is the whole-window
        rate, so the exclusion is all-or-nothing per window: a window that
        contains a record the policy excludes must not teach. Default
        (coroner.learn_syndrome_baselines = 1) keeps the exact v5.2 stream
        (everything learns). With 0, a window containing ANY synthetic
        record (190/191/192 certificates, restart seals/settlements) does
        not teach. CoD-192 windows never teach regardless (new class)."""
        if code == 192:
            return False
        try:
            if int(self.config.get("coroner.learn_syndrome_baselines", 1) or 1):
                return True
        except (TypeError, ValueError):
            return True
        return not any(rec.get("synthetic") for rec in window)

    def _poisson_scan(self, at_idx: int = -1) -> None:
        """Compare observed leak-class counts over the sliding window with
        their Poisson baselines; alert when chance cannot explain them.
        Runs after EVERY close (winners included) and after every syndrome
        certification, because both the window size and the observed
        counts move on every record. All tunables are hot-read here, at
        use time.

        v5.1 (B5, C1): baselines are LEARNED — the triage agent EWMAs the
        observed per-window rate of every class; while cold it returns the
        config value, so a fresh engine starts identical to v5.0.
        v5.1 (B5, C2): min_signal scales with the window — the fixed 3
        made the alarm unreachable at ~1 loss per session (it fired in the
        high-volume era, then went blind as cadence fell)."""
        window_n = _int(self.config.get("coroner.poisson_window", 100), 100)
        if window_n < 1:
            return  # a disabled (or invalid) window disables the alarm
        window_size = min(window_n, len(self._closed))
        if window_size <= 0:
            return
        window = list(self._closed)[-window_size:]

        poisson_p = _num(self.config.get("coroner.poisson_p", 0.01), 0.01)
        poisson_p = min(1.0, max(0.0, poisson_p))
        # v5.1 (B5, C2): window-scaled floor. A 100-record window needs 2
        # occurrences, a 50-record window 1; the config value (default 3)
        # stays the CAP so the high-volume-era semantics are preserved.
        min_signal_cap = _int(self.config.get("coroner.min_signal", 3), 3)
        if min_signal_cap < 1:
            min_signal_cap = 1
        min_signal_eff = max(1, min(min_signal_cap, window_size // 50))
        config_rates = self._baseline_rates()

        for code in COD_PRIORITY:  # fixed order -> deterministic alerts
            observed = 0
            for rec in window:
                if code in rec["codes"]:
                    observed += 1
            # v5.1 (B5, C1): observe the realized window RATE (so the
            # learned baseline stays comparable with the config rate),
            # then read the baseline back — a cold triage returns the
            # config value unchanged.
            # v5.3 (C2 — syndrome-excluded baselines): synthetic records
            # (CoD-190/191 syndrome certificates, restart seals/settlements)
            # must NOT teach the learned baselines — in a chronic-silence
            # session the window is mostly syndrome records, the learned
            # cod_190 rate drifts toward the observed rate and the alarm
            # can never surprise again (it goes blind exactly when the
            # disease is chronic). Observed counts above stay UNCHANGED
            # (the alarm still sees every record); only the LEARNING stream
            # is filtered. coroner.learn_syndrome_baselines default 1 =
            # v5.2 behaviour (syndromes learn); 0 = exclude (live.json arms
            # it after the A/B). CoD-192 recovery records are ALWAYS
            # excluded (new class, positive events — learning a baseline
            # for recovery is meaningless and can only damp future alarms).
            cfg_rate = config_rates.get(code, self._default_rate(code))
            rate = cfg_rate
            if self._triage is not None:
                try:
                    if self._should_learn_baseline(window, code):
                        self._triage.observe(str(code), observed / float(window_size))
                    rate = self._triage.baseline(str(code), cfg_rate)
                except Exception:
                    rate = cfg_rate
            expected = rate * window_size
            p_value = self._poisson_tail(expected, observed)
            if p_value > poisson_p or observed < min_signal_eff:
                continue
            # Anti-spam: a class re-alerts only after its observed count
            # has grown by at least another min_signal_eff.
            last = self._last_alerted.get(code, 0)
            if observed - last < min_signal_eff:
                continue
            self._last_alerted[code] = observed
            self.inc_metric(f"alerts_cod_{code}")
            alert: Dict[str, Any] = {
                # v4.0 (DEBUG-W2 C-1): idx carried from the deciding record
                # so downstream consumers (Immune antibody bookkeeping)
                # don't fall back to a stale bar one chain-step behind.
                "idx": int(at_idx),
                "class": f"cod_{code}",
                "cod": code,
                "observed": observed,
                "expected": round(expected, 4),
                "window": window_size,
                "p": round(p_value, 6),
                "surprise": True,
            }
            self.bus.publish(TOPICS.CORONER_ALERT, alert)
            self.log(
                f"STRUCTURAL SURPRISE {alert['class']}: observed={observed} "
                f"expected={expected:.2f} window={window_size} "
                f"p={p_value:.3g}",
                "warning",
            )
        # Heartbeat visibility: the learned baselines ride every beat.
        if self._triage is not None:
            try:
                self.record_metric("triage_baselines", self._triage.state())
            except Exception:
                pass

    def _baseline_rates(self) -> Dict[int, float]:
        """Hot-read coroner.baseline_rates and normalize it to
        {code: rate >= 0}. JSON object keys arrive as STRINGS, so both
        "101" and 101 are accepted; unknown keys are ignored and every
        missing code falls back to DEFAULT_BASELINE_RATE at use time."""
        raw = self.config.get("coroner.baseline_rates", {})
        rates: Dict[int, float] = {}
        if not isinstance(raw, dict):
            return rates
        for key, value in raw.items():
            code = _int(key, -1)
            if code in _COD_SET:
                # A negative rate is nonsense; clamp to the "never
                # expected" degenerate Poisson (lam = 0).
                rates[code] = max(0.0, _num(value, DEFAULT_BASELINE_RATE))
        return rates

    def _default_rate(self, code: int) -> float:
        """Use-time default when config has no entry for `code`.

        v5.1 (B5, C3): CoD-190 defaults to 0.25 (the spec's expected
        cadence-failure share per window record — at that baseline the
        described 7.5h total-silence pathology clears p<=0.01 exactly at
        its 5th certificate); every other class keeps the classic 0.06."""
        if code == 190:
            return COD190_BASELINE
        return DEFAULT_BASELINE_RATE

    @staticmethod
    def _poisson_tail(lam: float, k: int) -> float:
        """P(X >= k) for X ~ Poisson(lam) — the complemented CDF.

        CDF(k-1) = sum_{j<k} exp(-lam) * lam^j / j!, each term evaluated
        in log space via math.lgamma so nothing overflows (pmf <= 1
        always, so the exponent never explodes). Degenerate cases per
        spec: k <= 0 -> 1.0; lam <= 0 -> 0.0 for any k > 0. The sum
        saturates: at most _POISSON_K_CAP terms are summed, and it stops
        early once past the mode (j >= lam) the terms have vanished
        relative to the accumulated CDF.
        """
        if k <= 0:
            return 1.0
        if lam <= 0.0:
            return 0.0
        log_lam = math.log(lam)
        cdf = 0.0
        for j in range(min(k, _POISSON_K_CAP)):
            # pmf(j) = exp(-lam + j*ln(lam) - lgamma(j+1))
            term = math.exp(-lam + j * log_lam - math.lgamma(j + 1))
            cdf += term
            if cdf >= 1.0:
                return 0.0
            if j >= lam and term <= _POISSON_TERM_EPS * cdf:
                break  # terms have vanished; the CDF is saturated
        tail = 1.0 - cdf
        if tail < 0.0:
            return 0.0
        if tail > 1.0:
            return 1.0
        return tail
