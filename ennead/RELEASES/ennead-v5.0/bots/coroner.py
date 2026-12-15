"""ENNEAD Coroner bot — cause-of-death forensics for losing trades.

"Every losing trade gets a post-mortem; every death gets a certificate."

The Coroner is the engine's medical examiner. It NEVER touches the engine:
no closes, no patches, no orders — it reads closed position records and
publishes verdicts. Immune turns the verdicts into antibodies; Maestro
decides what to do with them. The Coroner only names the cause of death.

ICD-style cause-of-death codes (a loser may carry SEVERAL codes; the
PRIMARY cause is the first match in COD_PRIORITY order
[101, 107, 106, 102, 103, 104, 105, 199]):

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

THE POISSON SURPRISE LAYER (the structural-bug alarm): a leak class firing
more often than chance allows is not bad luck — it is a STRUCTURAL BUG in
some other bot. Over the last coroner.poisson_window closed records, the
observed count of each class is tested against a Poisson tail with
expected = baseline_rate * window_size; when P(X >= observed) <=
coroner.poisson_p with at least coroner.min_signal occurrences, a
coroner.alert is published (anti-spam: a class re-alerts only after its
observed count has grown by another min_signal since the last alert).

Contract compliance:
  * Subscribes ONLY to gate.closed (the full PositionRecord payload); the
    payload's `cod` field is NEVER written back (it is filled conceptually
    here, on the certificates this bot publishes).
  * HOT-READ RULE — every tunable is read at USE time via
    self.config.get(...); nothing is cached in __init__, so Maestro's
    mid-session patches take effect on the very next certificate.
  * No lookahead by construction: only already-closed records and
    already-published bus history are ever inspected.
  * Bus-only communication, stdlib only, no RNG, no print (log/metrics).
  * PAPER ONLY: no exchange, no network, no live orders.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any, Deque, Dict, List, Tuple

from ..core.config import Config
from ..core.events import TOPICS, Bus
from .base import BotBase

__all__ = ["CoronerBot", "COD_PRIORITY", "CODE_LABELS", "CODE_LABELS_FA"]

# ---------------------------------------------------------------------------
# Cause-of-death vocabulary (fixed by spec; not tunables)
# ---------------------------------------------------------------------------

# Priority order: the FIRST matching code becomes the primary cause of death.
COD_PRIORITY: Tuple[int, ...] = (101, 107, 106, 102, 103, 108, 104, 105, 199)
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

    Subscribes only to gate.closed. Winners are counted; losers are
    dissected, receive an ICD-style cause-of-death certificate on
    coroner.cod, and feed the sliding Poisson-surprise window that turns
    repeated leak classes into coroner.alert structural-bug alarms.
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

        # Seed the full metric schema so every heartbeat carries it.
        self.record_metric("losses_certified", 0.0)
        self.record_metric("healthy_exits", 0.0)
        for _code in COD_PRIORITY:
            self.record_metric(f"cod_{_code}_count", 0.0)
            self.record_metric(f"alerts_cod_{_code}", 0.0)

        # The ONLY subscription: closed positions arrive for autopsy.
        self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)

    # ------------------------------------------------------------------ #
    # lifecycle hooks
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        super().start()
        self.log("morgue open — every loser gets a certificate")

    def stop(self) -> None:
        m = self.metrics()
        self.log(
            f"morgue closed — {int(m.get('losses_certified', 0.0))} certified, "
            f"{int(m.get('healthy_exits', 0.0))} healthy exits"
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
            out.append({
                "position_id": cert["position_id"],
                "primary": cert["primary"],
                "secondary": list(cert["secondary"]),
                "codes": list(cert["codes"]),
                "pnl": cert["pnl"],
                "pnl_r": cert["pnl_r"],
                "exit_reason": cert["exit_reason"],
                "bars_held": cert["bars_held"],
            })
        return out

    # ------------------------------------------------------------------ #
    # the only bus handler
    # ------------------------------------------------------------------ #

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Autopsy one closed position: classify, certify, then scan the
        leak window for Poisson surprises. Winners are counted, not cut.

        v5.0 (C3): a ``restart_settlement`` is mark-to-market bookkeeping —
        it enters neither the morgue nor the Poisson window (it used to be
        certified as 199 and poison the structural-bug baseline)."""
        if str(_get(payload, "exit_reason", "") or "") == "restart_settlement":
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
        """Count every attached code, archive the certificate, publish it."""
        for code in codes:
            self.inc_metric(f"cod_{code}_count")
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

    def _poisson_scan(self, at_idx: int = -1) -> None:
        """Compare observed leak-class counts over the sliding window with
        their Poisson baselines; alert when chance cannot explain them.
        Runs after EVERY close (winners included) because both the window
        size and the observed counts move on every record. All tunables
        are hot-read here, at use time."""
        window_n = _int(self.config.get("coroner.poisson_window", 100), 100)
        if window_n < 1:
            return  # a disabled (or invalid) window disables the alarm
        window_size = min(window_n, len(self._closed))
        if window_size <= 0:
            return
        window = list(self._closed)[-window_size:]

        poisson_p = _num(self.config.get("coroner.poisson_p", 0.01), 0.01)
        poisson_p = min(1.0, max(0.0, poisson_p))
        min_signal = _int(self.config.get("coroner.min_signal", 3), 3)
        if min_signal < 1:
            min_signal = 1
        baseline = self._baseline_rates()

        for code in COD_PRIORITY:  # fixed order -> deterministic alerts
            observed = 0
            for rec in window:
                if code in rec["codes"]:
                    observed += 1
            expected = baseline.get(code, DEFAULT_BASELINE_RATE) * window_size
            p_value = self._poisson_tail(expected, observed)
            if p_value > poisson_p or observed < min_signal:
                continue
            # Anti-spam: a class re-alerts only after its observed count
            # has grown by at least another min_signal.
            last = self._last_alerted.get(code, 0)
            if observed - last < min_signal:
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
