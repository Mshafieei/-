"""ENNEAD Maestro bot — the session conductor and policy authority.

The Maestro plays no instrument: it does not trade (Gatekeeper owns the
vault) and does not detect (Fovea owns perception). It owns POLICY:

  * session identity — ``maestro.session_start`` / ``maestro.session_end``
    bookends carrying the config digest and the full session summary;
  * loss halts — a daily-drawdown halt (``reason="daily_loss"``) that
    never auto-resumes: the session stays flat to the end of the run;
  * tilt-guard — ``tilt_halt_losses`` consecutive losses halt the session
    (``reason="tilt"``) for ``tilt_cooldown_bars`` bars, then
    ``maestro.resume`` re-arms the gate;
  * patch authority — the ONLY place in the engine where Immune's
    antibodies become live config changes. Every allowlisted
    ``{config_path: value}`` pair is written through ``Config.set``;
    because every bot HOT-READS its tunables at use time, a patch takes
    effect on the very next bar;
  * PATCH MEMORY (v5.1, M1) — every landed ``Config.set`` patch is
    recorded into ``self.patch_memory`` (public attribute) so the
    supervisor's state persist/restore can replay it after a restart.
    Learned policy (the cadence walk included) no longer evaporates on
    every recycle. ONLY allowlist-validated paths are ever recorded,
    so a restored replay (which calls ``config.set`` directly) can
    never smuggle a non-allowlisted path back in;
  * CADENCE GOVERNOR (فرمانده‌ی ریتم) — a feedback organ that steers the
    trade CADENCE toward a target rate. Scalping lives or dies by trade
    count: a static entry threshold calibrated on one regime chokes in
    another (observed live: 36 minutes, zero trades, desire peaking at
    ~0.16 against theta_hi=0.75). The governor re-aims
    ``trigger.theta_hi`` every ``review_every_bars`` bars from the
    measured trailing trade rate — loosening when the engine is too
    quiet, tightening when it chatters — always inside
    ``[theta_floor, theta_cap]`` and always through the same allowlisted
    patch path as Immune's antibodies, so every adjustment is journaled,
    published and visible on the dashboard. v5.1 (M2): a governor
    pinned at the floor review after review is no longer just a warning
    — after 12 consecutive pinned reviews it raises a
    ``requires_human`` flag (``patch_memory_alert``) for Immune and the
    dashboard; it NEVER loosens gates to escape the pin (the engine
    constitution forbids guess-loosening — the silence may be honest);

Per-bar policy (``on_bar_end``, current closed bar only — strict
no-lookahead), in this order:

  1. drawdown update: ``peak = max(peak, account.mark(last_close))``;
     ``dd = (peak - mark) / peak * 100`` (when peak > 0);
  2. tilt resume: halted && reason=="tilt" && idx >= resume_idx ->
     ``maestro.resume``. Runs BEFORE the daily-loss check so a served
     cooldown re-arms the drawdown gate within the same bar;
  3. daily-loss halt: not halted && dd >= daily_loss_halt_pct ->
     ``maestro.halt{daily_loss}`` — permanent, never auto-resumes
     (inc ``halt_sessions``; the session stays flat to the end);
  4. single-position sanity: gate.opened count - gate.closed count from
     the exact bus tally; > 1 -> ``policy_violation`` metric + log only
     (never trade, never alert other topics).

Tilt is evaluated where losses are born — the ``gate.closed`` handler:
each loss bumps the consecutive-loss ladder (a win resets it to zero),
and crossing ``tilt_halt_losses`` while not halted halts with
``resume_idx = exit bar + tilt_cooldown_bars``.

Halt state is always armed BEFORE it is published (state first, then the
bus call), so nested publishes in the same chain — e.g. Gatekeeper
force-closing on ``maestro.halt`` and re-entering this bot through
``gate.closed`` — always observe the already-halted state and can never
stack a second halt.

Contract compliance: HOT-READ RULE (every ``maestro.*`` tunable is read
at USE time via ``self.config.get``; nothing is cached in ``__init__``),
bus-only communication, stdlib only, no RNG, no print (log/metrics),
PAPER ONLY — the ``PaperAccount`` is used strictly read-only
(``mark`` / ``cash`` / ``initial_equity``); the Maestro never trades.

v5.3: the cadence-pinned report names the DOMINANT BLOCKER (M1,
``cadence_pinned_blocker`` — same telemetry as immune's engine_silent
alert) and restart_seal closes join restart_settlement as bookkeeping
(RS). Pure observability; no gate ever moves because of it.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import Candle, now_ms
from ..data.account import PaperAccount
from .base import BotBase

try:  # v5.1 (M1): patches that survive restarts — optional AI layer.
    from ..ai.agents import PatchMemory
except Exception:  # pragma: no cover — the engine runs without the layer
    PatchMemory = None  # type: ignore[assignment,misc]

__all__ = ["MaestroBot"]

# Default patch allowlist (config key "maestro.patch_allowlist"). An entry
# ending with "." is a SECTION PREFIX and matches any key in that section;
# any other entry is an EXACT "section.key" match. "maestro." is
# deliberately absent — the conductor never patches its own policy.
DEFAULT_ALLOWLIST: Tuple[str, ...] = (
    "fovea.",
    "trigger.",
    "echo.",
    "breath.",
    "gatekeeper.max_proposal_age_bars",
)


class _NullPatchMemory:
    """Duck-typed stand-in for PatchMemory when the AI layer cannot be
    imported. Same interface (record/replay/state/observe_cadence), every
    method a no-op, so the supervisor's state persist/restore — which
    codes against ``maestro.patch_memory`` with hasattr guards — can
    never break on an import failure. The engine simply falls back to
    v5.0 behavior (patches are in-memory only)."""

    def __init__(self) -> None:
        self.patches: List[Dict[str, object]] = []

    def record(self, path: str, value: object, reason: str) -> None:
        pass

    def replay(self, config: Any) -> List[str]:
        return []

    def state(self) -> Dict[str, Any]:
        return {"patches": [], "pinned_reviews": 0}

    def observe_cadence(self, pinned: bool) -> Optional[str]:
        return None


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Field access accepting both dataclass payloads and plain dict payloads."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _num(value: Any, default: float) -> float:
    """Strict numeric coercion: bools and non-numbers fall back to ``default``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value)


def _int(value: Any, default: int) -> int:
    """Coerce ``value`` to int, falling back to ``default`` on garbage."""
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


class MaestroBot(BotBase):
    """Session conductor and policy authority for the ENNEAD paper engine.

    The engine hands the Maestro a live ``PaperAccount`` (constructed last,
    after Immune). It uses it strictly read-only — ``mark`` for drawdown,
    ``cash`` / ``initial_equity`` for session identity — and never moves
    money; only Gatekeeper trades.
    """

    name = "maestro"

    # ------------------------------------------------------------------ setup

    def __init__(self, bus: Bus, config: Config, account: PaperAccount) -> None:
        super().__init__(bus, config)
        self.account: PaperAccount = account

        # Market cache: the last CLOSED bar only (strict no-lookahead).
        self._idx: int = -1
        self._last_close: Optional[float] = None

        # Drawdown bookkeeping. The peak is seeded at the account's opening
        # equity — the same seeding PaperAccount.drawdown_pct() uses — so the
        # daily-loss gate measures from session start (or any later HWM).
        # v5.0 (M3): seed from the RESTORED cross-session peak when the
        # supervisor hands one in — a restart must not measure drawdown
        # from a rebased equity while the true HWM sits above it.
        self._peak: float = max(
            float(account.initial_equity),
            float(getattr(account, "peak", 0.0) or 0.0),
        )
        self._dd_now: float = 0.0
        self._last_mark: Optional[float] = None

        # Bar accounting (one counted bar per distinct on_bar_end index).
        self._bars: int = 0
        self._last_bar_end_idx: int = -1

        # Session stats, fed by gate.closed.
        self._trades: int = 0
        self._wins: int = 0
        self._losses: int = 0
        self._session_pnl: float = 0.0
        self._last_pnl: float = 0.0
        self._consec: int = 0
        self._max_consec: int = 0

        # Halt state.
        self._halted: bool = False
        self._halted_daily: bool = False
        self._halt_reason: Optional[str] = None
        self._resume_idx: Optional[int] = None
        self._halt_consec: int = 0
        self._tilt_halts: int = 0
        self._halt_sessions: int = 0

        # Patch-authority bookkeeping.
        self._patches_applied_total: int = 0
        self._patches_pending_total: int = 0
        # v5.1 (M1): patch memory — PUBLIC attribute (exact name
        # ``patch_memory``). The supervisor's state persist/restore
        # codes against it with hasattr guards: on restore it calls
        # ``.record(path, value, reason)`` per persisted patch and stores
        # ``.state()["patches"]``. ALWAYS an object (never None) — the
        # duck-typed no-op stand-in keeps that contract alive even when
        # the AI layer is unavailable. Replayed patches go back through
        # ``config.set``; that is safe BY CONSTRUCTION because only
        # allowlist-validated paths are ever recorded (see the record
        # sites in _on_immune_antibody and _cadence_govern).
        self.patch_memory = (
            PatchMemory() if PatchMemory is not None else _NullPatchMemory()
        )

        # Cadence-governor bookkeeping (فرمانده‌ی ریتم).
        self._cadence_reviews: int = 0
        self._cadence_adjustments: int = 0
        self._cadence_last_actual: float = 0.0
        self._cadence_last_target: float = 0.0
        self._last_cadence_review_idx: int = -1

        # Policy-sanity bookkeeping.
        self._policy_violations: int = 0

        # Session identity.
        self._digest_start: Optional[str] = None
        self._finished: bool = False

        # Seed the metric schema so every heartbeat carries it.
        self.record_metric("halted", 0.0)
        self.record_metric("halt_sessions", 0.0)
        self.record_metric("consec_losses", 0.0)
        self.record_metric("trades", 0.0)
        self.record_metric("wins", 0.0)
        self.record_metric("losses", 0.0)
        self.record_metric("session_pnl", 0.0)
        self.record_metric("last_pnl", 0.0)
        self.record_metric("patches_applied", 0.0)
        self.record_metric("patches_pending", 0.0)
        self.record_metric("dd_now", 0.0)
        self.record_metric("policy_violation", 0.0)
        self.record_metric("max_consec_losses", 0.0)
        self.record_metric("cadence_reviews", 0.0)
        self.record_metric("cadence_adjustments", 0.0)
        self.record_metric("cadence_actual_per_h", 0.0)
        self.record_metric("cadence_target_per_h", 0.0)
        # v5.1 (M1/M2): patch-memory schema (state dict + pinned alert).
        self.record_metric("patch_memory_alert", 0.0)
        self._publish_patch_memory_metric()

        # Wiring. Maestro is constructed last; subscribing here keeps the
        # bus subscription order equal to the engine construction order.
        self.subscribe(TOPICS.CANDLE, self._on_candle)
        self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)
        self.subscribe(TOPICS.IMMUNE_ANTIBODY, self._on_immune_antibody)

    # ------------------------------------------------------------------ lifecycle

    def start(self) -> None:
        """Open the session: announce identity on the bus."""
        super().start()
        digest = self.config.digest()
        self._digest_start = digest
        self.bus.publish(TOPICS.MAESTRO_SESSION_START, {
            "ts": now_ms(),
            "config_digest": digest,
            "initial_equity": float(self.account.initial_equity),
            "bars": 0,
        })
        self.log(
            "podium raised — session policy armed "
            f"(digest={digest}, initial_equity={self.account.initial_equity:.2f})"
        )

    def stop(self) -> None:
        if not self._finished:
            self.log(
                "stop() without finish() — session_end was never published",
                "warning",
            )
        self.log("podium lowered — session policy closed")

    def summary(self) -> Dict[str, Any]:
        out = super().summary()
        out["halted"] = bool(self._halted)
        out["halt_reason"] = self._halt_reason
        out["bars"] = int(self._bars)
        return out

    # ------------------------------------------------------------------ public API

    def session_summary(self) -> Dict[str, Any]:
        """The full session summary dict. Deterministic (no wall-clock, no
        RNG): the same run state always yields the same summary."""
        trades = self._trades
        digest_end = self.config.digest()
        return {
            "bot": self.name,
            "bars": int(self._bars),
            "trades": trades,
            "wins": self._wins,
            "losses": self._losses,
            "win_rate": round(self._wins / trades, 4) if trades > 0 else 0.0,
            "session_pnl": round(self._session_pnl, 4),
            "last_pnl": round(self._last_pnl, 4),
            "consec_losses": self._consec,
            "max_consec_losses": self._max_consec,
            "halted": bool(self._halted),
            "halted_daily": bool(self._halted_daily),
            "halt_reason": self._halt_reason,
            "resume_idx": self._resume_idx,
            "consec_losses_at_halt": int(self._halt_consec),
            "tilt_halts": self._tilt_halts,
            "halt_sessions": self._halt_sessions,
            "dd_now": round(self._dd_now, 4),
            "peak_equity": round(self._peak, 4),
            "initial_equity": round(float(self.account.initial_equity), 4),
            "cash": round(float(self.account.cash), 4),
            "equity_mark": (
                round(self._last_mark, 4) if self._last_mark is not None else None
            ),
            "patches_applied": self._patches_applied_total,
            "patches_pending": self._patches_pending_total,
            "policy_violations": self._policy_violations,
            "config_digest_start": self._digest_start,
            "config_digest_end": digest_end,
            "config_drift": bool(
                self._digest_start is not None and self._digest_start != digest_end
            ),
        }

    def finish(self) -> Dict[str, Any]:
        """End of run: publish ``maestro.session_end`` with the full session
        summary and return it. Idempotent — a second call returns the
        summary again without re-publishing."""
        if self._finished:
            self.log(
                "finish() called again — returning the summary without "
                "re-publishing", "warning",
            )
            return self.session_summary()
        self._finished = True
        summary = self.session_summary()
        self.bus.publish(TOPICS.MAESTRO_SESSION_END, summary)
        self.log(
            f"session end: bars={summary['bars']} trades={summary['trades']} "
            f"pnl={summary['session_pnl']:.2f} dd={summary['dd_now']:.2f}% "
            f"halted={summary['halted']} reason={summary['halt_reason']} "
            f"patches applied={summary['patches_applied']} "
            f"pending={summary['patches_pending']}"
        )
        return summary

    # ------------------------------------------------------------------ engine hooks

    def on_candle(self, candle: Candle) -> None:
        """Engine-direct candle hook — the same path as the bus subscription
        (idempotent: the cache simply re-stores the same closed bar)."""
        self._on_candle(candle, {"seq": -1, "ts": candle.ts, "topic": TOPICS.CANDLE})

    def on_bar_end(self, idx: int) -> None:
        """One round of session policy on the just-closed bar."""
        idx = int(idx)
        self._count_bar(idx)
        self._update_drawdown()
        # Resume BEFORE the daily-loss check: a served tilt cooldown must
        # re-arm the drawdown gate within the same bar, otherwise a dd breach
        # that matured during the halt would wait a full extra bar (with a
        # live position) before the permanent halt fires.
        self._maybe_resume(idx)
        self._maybe_halt_daily()
        self._sanity_check_positions()
        self._cadence_govern(idx)
        # v5.1 (M1/M2): the patch-memory state rides every heartbeat —
        # refreshed at bar end so the same-bar heartbeat is always fresh
        # (patches may land mid-bar via the antibody handler).
        self._publish_patch_memory_metric()

    # ------------------------------------------------------------------ bus handlers

    def _on_candle(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Cache the index and the close of the last closed bar."""
        idx = _int(_get(payload, "idx", None), -1)
        if idx >= 0:
            self._idx = idx
        close = _get(payload, "close", None)
        if close is not None:
            close_f = _num(close, 0.0)
            if close_f > 0.0:
                self._last_close = close_f

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Session stats by pnl sign, then the tilt guard.

        v5.0 (M5): a ``restart_settlement`` close is a mark-to-market
        bookkeeping event, NOT a strategy outcome — it must never count as
        a loss, never bump the tilt ladder, and never pollute the win
        rate. The old code counted it, so every restart could push a
        symbol one rung up the consec ladder and bias the win rate down."""
        exit_reason_now = str(_get(payload, "exit_reason", "") or "")
        if exit_reason_now == "restart_settlement":
            self.inc_metric("settlements_seen")
            return  # bookkeeping, not a strategy outcome
        # v5.3 (RS): the supervisor's stop-time orphan seal is the same
        # class of mark-to-market bookkeeping — never a loss, never a rung
        # on the tilt ladder, never a win-rate datapoint.
        if exit_reason_now == "restart_seal":
            self.inc_metric("settlements_seen")
            return
        raw_pnl = _get(payload, "pnl", None)
        if raw_pnl is None:
            self.log("gate.closed without pnl — counted as breakeven", "warning")
        pnl = _num(raw_pnl, 0.0)

        exit_idx = _get(payload, "exit_idx", None)
        idx = _int(exit_idx, self._idx) if exit_idx is not None else self._idx

        # -- session stats (by pnl sign) ----------------------------------
        self._trades += 1
        if pnl > 0.0:
            self._wins += 1
            self._consec = 0            # a win resets the tilt ladder
            # v3.0 (AUDIT-4a F7): a win also resets the tilt-halt BACKOFF
            # ladder — recovery, not pause-forever.
            self._tilt_halts = 0
        elif pnl < 0.0:
            self._losses += 1
            self._consec += 1
        # else: breakeven — neither win nor loss; the ladder is unchanged.
        self._session_pnl += pnl
        self._last_pnl = pnl
        if self._consec > self._max_consec:
            self._max_consec = self._consec

        # Metrics mirror.
        self.inc_metric("trades")
        if pnl > 0.0:
            self.inc_metric("wins")
        elif pnl < 0.0:
            self.inc_metric("losses")
        self.record_metric("session_pnl", round(self._session_pnl, 4))
        self.record_metric("last_pnl", round(self._last_pnl, 4))
        self.record_metric("consec_losses", float(self._consec))
        self.record_metric("max_consec_losses", float(self._max_consec))
        self.log(
            f"trade #{self._trades}: pnl={pnl:+.4f} "
            f"({'win' if pnl > 0.0 else 'loss' if pnl < 0.0 else 'breakeven'}) "
            f"consec_losses={self._consec}"
        )

        # -- tilt guard ----------------------------------------------------
        if self._halted:
            return
        tilt_losses = _int(self.config.get("maestro.tilt_halt_losses", 3), 3)
        # A threshold <= 0 is degenerate (it would halt after every trade,
        # wins included) — the guard is disabled instead.
        if tilt_losses <= 0 or self._consec < tilt_losses:
            return
        cooldown = _int(self.config.get("maestro.tilt_cooldown_bars", 60), 60)
        if cooldown < 0:
            cooldown = 0
        # v3.0 (AUDIT-4a F7): exponential backoff on re-halts — the fixed
        # cooldown resumed straight back into the same losing regime (SOL:
        # 8 tilt halts, consec climbing 10→17, every post-resume window
        # negative). Doubles per tilt halt this session, capped at
        # tilt_cooldown_max_bars; a WIN resets the ladder.
        _cd_max = _int(self.config.get("maestro.tilt_cooldown_max_bars", 240), 240)
        if _cd_max > 0 and cooldown > 0 and self._tilt_halts > 0:
            cooldown = min(_cd_max, cooldown * (2 ** min(self._tilt_halts, 6)))
        force = bool(self.config.get("maestro.force_close_on_halt", True))

        # Arm BEFORE announcing (nested publishes in this chain — e.g. a
        # force-close answering the halt with another gate.closed — must
        # already observe the halted state).
        self._resume_idx = idx + cooldown
        self._halt_consec = self._consec
        self._halted = True
        self._halt_reason = "tilt"
        self._tilt_halts += 1
        self.record_metric("halted", 1.0)
        self.bus.publish(TOPICS.MAESTRO_HALT, {
            "reason": "tilt",
            "cooldown_bars": cooldown,
            "force_close": force,
        })
        self.log(
            f"HALT tilt: {self._consec} consecutive losses (bar {idx}) — "
            f"cooldown {cooldown} bars, resume_idx={self._resume_idx} "
            f"(force_close={force})",
            "warning",
        )

    def _on_immune_antibody(self, payload: Any, meta: Dict[str, Any]) -> None:
        """The patch authority: adjudicate Immune's antibody against the
        allowlist and write every allowed {config_path: value} through to
        the LIVE config."""
        pathogen = str(_get(payload, "pathogen", "") or "")
        recipe_id = str(_get(payload, "recipe_id", "") or "")
        rationale = str(_get(payload, "rationale", "") or "")

        patches = _get(payload, "patches", None)
        if not isinstance(patches, dict):
            if patches is not None:
                self.log(
                    "immune.antibody with a non-dict patches field — "
                    "treated as empty", "warning",
                )
            patches = {}

        # HOT-READ: the allowlist itself is a live tunable, never cached.
        raw_allow = self.config.get(
            "maestro.patch_allowlist", list(DEFAULT_ALLOWLIST)
        )
        entries = raw_allow if isinstance(raw_allow, list) else []
        allowlist: List[str] = [e for e in entries if isinstance(e, str)]

        applied: List[str] = []
        pending: List[str] = []
        # Deterministic canonical order (sorted), independent of the order
        # in which the antibody author happened to build the dict.
        for raw_key in sorted(patches.keys(), key=str):
            path = str(raw_key)
            if self._allowlisted(path, allowlist):
                self.config.set(path, patches[raw_key])
                applied.append(path)
                # v5.1 (M1): the patch survives restarts. Recorded only
                # AFTER the allowlist validation and the config change
                # land — so only allowlisted paths are ever in memory and
                # a restored replay (config.set directly, no re-trial)
                # can never smuggle a non-allowlisted path back in.
                self.patch_memory.record(
                    path,
                    patches[raw_key],
                    "immune:" + (recipe_id or pathogen or "antibody"),
                )
                self._publish_patch_memory_metric()
            else:
                pending.append(path)

        self._patches_applied_total += len(applied)
        self._patches_pending_total += len(pending)
        self.inc_metric("patches_applied", len(applied))
        self.inc_metric("patches_pending", len(pending))
        self.bus.publish(TOPICS.MAESTRO_PATCH, {
            "pathogen": pathogen,
            "recipe_id": recipe_id,
            "applied": applied,
            "pending_human": pending,
            "config_digest_after": self.config.digest(),
            "rationale": rationale,
        })
        if applied or pending:
            # The HOT-READ contract makes every applied patch live at once.
            self.log(
                f"PATCH recipe='{recipe_id}' pathogen='{pathogen}': "
                f"applied={applied} pending_human={pending} — every bot "
                "hot-reads its tunables, so applied patches are LIVE on "
                "the very next bar"
            )
        else:
            self.log(
                f"PATCH recipe='{recipe_id}' pathogen='{pathogen}': "
                "no paths to adjudicate"
            )

    # ------------------------------------------------------------------ policy core

    def _count_bar(self, idx: int) -> None:
        """Count one bar per distinct on_bar_end index (dedupe guard)."""
        if idx >= 0 and idx != self._last_bar_end_idx:
            self._bars += 1
            self._last_bar_end_idx = idx

    def _update_drawdown(self) -> None:
        """Update the high-water mark and the drawdown percentage from the
        account mark at the last close (current closed bar only)."""
        if self._last_close is None:
            return  # no closed bar yet — nothing to mark
        mark = float(self.account.mark(self._last_close))
        self._last_mark = mark
        if mark > self._peak:
            self._peak = mark
        if self._peak > 0.0:
            dd = (self._peak - mark) / self._peak * 100.0
            if dd < 0.0:
                dd = 0.0
        else:
            dd = 0.0
        self._dd_now = dd
        self.record_metric("dd_now", round(dd, 4))

    def _maybe_resume(self, idx: int) -> None:
        """Resume a tilt halt once its cooldown is served."""
        if not self._halted or self._halt_reason != "tilt":
            return
        if self._resume_idx is None or idx < self._resume_idx:
            return
        # Arm before announcing (state first, then the bus call).
        self._halted = False
        self.record_metric("halted", 0.0)
        self.bus.publish(TOPICS.MAESTRO_RESUME, {
            "idx": idx,
            "consec_losses_at_halt": int(self._halt_consec),
        })
        self.log(
            f"RESUME at bar {idx}: tilt cooldown served "
            f"(consec_losses_at_halt={self._halt_consec})"
        )

    def _maybe_halt_daily(self) -> None:
        """The permanent daily-loss halt (never auto-resumes)."""
        if self._halted or self._halted_daily:
            return
        if self._last_close is None:
            return  # nothing has been marked yet
        threshold = _num(self.config.get("maestro.daily_loss_halt_pct", 3.0), 3.0)
        if self._dd_now < threshold:
            return
        force = bool(self.config.get("maestro.force_close_on_halt", True))
        # Arm BEFORE announcing (nested publishes in this chain — e.g. the
        # force-close answering the halt with another gate.closed — must
        # already observe the halted state and never stack a second halt).
        self._halted = True
        self._halted_daily = True
        self._halt_reason = "daily_loss"
        self._halt_sessions += 1
        self.inc_metric("halt_sessions")
        self.record_metric("halted", 1.0)
        self.bus.publish(TOPICS.MAESTRO_HALT, {
            "reason": "daily_loss",
            "dd": round(self._dd_now, 4),
            "force_close": force,
        })
        self.log(
            f"HALT daily_loss: dd={self._dd_now:.4f}% >= {threshold}% — "
            f"session stays flat to the end (force_close={force})",
            "error",
        )

    def _sanity_check_positions(self) -> None:
        """Single-position sanity: the exact bus tally of gate.opened minus
        gate.closed must never exceed 1. On violation: metric + log only —
        the conductor never trades and never alerts other topics."""
        counts = self.bus.counts()
        opens = int(counts.get(TOPICS.GATE_OPENED, 0))
        closes = int(counts.get(TOPICS.GATE_CLOSED, 0))
        open_now = opens - closes
        if open_now > 1:
            self._policy_violations += 1
            self.inc_metric("policy_violation")
            self.log(
                f"POLICY VIOLATION: {open_now} positions open simultaneously "
                f"(gate.opened={opens}, gate.closed={closes}) — "
                "single-position contract broken",
                "error",
            )

    # ------------------------------------------------------------------ cadence governor

    def cadence_snapshot(self) -> Dict[str, Any]:
        """Live view of the cadence governor (surfaces in the dashboard)."""
        return {
            "enabled": bool(self.config.get("maestro.cadence.enabled", True)),
            "actual_per_h": round(self._cadence_last_actual, 2),
            "target_per_h": round(self._cadence_last_target, 2),
            "theta_hi": _num(self.config.get("trigger.theta_hi", 0.75), 0.75),
            "theta_floor": _num(self.config.get("maestro.cadence.theta_floor", 0.30), 0.30),
            "theta_cap": _num(self.config.get("maestro.cadence.theta_cap", 0.85), 0.85),
            "reviews": int(self._cadence_reviews),
            "adjustments": int(self._cadence_adjustments),
        }

    def _dominant_blocker(self) -> str:
        """v5.3 (M1): the dominant actual rejection source of the last
        heartbeat window, read from the bus heartbeat history (Maestro
        does not cache heartbeats; the bus retains the last 2000).

        Mirrors immune's _blocker_telemetry: the delta of fovea's
        vrc_blocked_* counters and gatekeeper's rejected_* counters
        between the two latest heartbeats per bot, plus "cadence" (VRC
        survivors that never fired). Pure observability — the governor's
        only actuator stays trigger.theta_hi; this string only names WHY
        the pin is not the thing that can fix it."""
        try:
            latest: Dict[str, list] = {"fovea": [], "gatekeeper": []}
            for _seq, _ts, _topic, payload in reversed(
                self.bus.history(TOPICS.HEARTBEAT)
            ):
                if not isinstance(payload, dict):
                    continue
                bot = str(payload.get("bot", "") or "")
                if bot in latest and len(latest[bot]) < 2:
                    metrics = payload.get("metrics")
                    if isinstance(metrics, dict):
                        latest[bot].append(metrics)
                if all(len(v) >= 2 for v in latest.values()):
                    break
            blockers: Dict[str, int] = {}

            def _deltas(bot: str, prefix: str) -> Dict[str, int]:
                pair = latest.get(bot) or []
                if len(pair) < 2:
                    return {}
                nm, om = pair[0], pair[1]  # newest first (history reversed)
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

            for key, d in _deltas("fovea", "vrc_blocked_").items():
                if key == "vrc_blocked_total":
                    continue  # the SUM of all blockers, never a blocker itself
                blockers[key.replace("vrc_blocked_", "")] = d
            fov = _deltas("fovea", "")
            candidates = fov.get("vrc_candidates", 0)
            events = fov.get("events_long", 0) + fov.get("events_short", 0)
            if candidates - events > 0:
                blockers["cadence"] = candidates - events
            for key, d in _deltas("gatekeeper", "rejected_").items():
                blockers[key.replace("rejected_", "gate:")] = d
            if not blockers:
                return "unknown"
            return max(blockers, key=lambda k: blockers[k])
        except Exception:
            return "unknown"

    def _cadence_govern(self, idx: int) -> None:
        """فرمانده‌ی ریتم — steer the trade cadence toward its target.

        Every ``review_every_bars`` bars: measure the number of
        ``gate.opened`` events in the trailing ``window_bars`` window
        (per-symbol engine), scale the target to the elapsed fraction of
        the window during warm-up, and step ``trigger.theta_hi`` down
        (too quiet) or up (too chatty) by ``theta_step``. All writes go
        through the allowlist check — the conductor never bypasses its
        own patch policy — and every adjustment is announced as a
        ``maestro.patch`` so Scribe journals it and the dashboard counts
        it. Disabled or misconfigured sections no-op safely.
        """
        if not bool(self.config.get("maestro.cadence.enabled", True)):
            return
        if self._halted:
            return  # never loosen thresholds while halted — the quiet is deliberate
        review_every = _int(self.config.get("maestro.cadence.review_every_bars", 10), 10)
        if review_every <= 0:
            return
        if idx < 1 or (idx - self._last_cadence_review_idx) < review_every:
            return
        # v4.2.1 (SILENCE-FIX E1b): do NOT stamp the review index here — the
        # readiness guard below may still return, and a stamped-but-unrun
        # bar CONSUMED a review slot (repro: _last_cadence_review_idx=359
        # while reviews=0; the first real review slipped to idx 363+). The
        # stamp moves to after the readiness check so warm-up no-ops are
        # truly "not reviews".

        window = _int(self.config.get("maestro.cadence.window_bars", 60), 60)
        if window <= 0:
            window = 60
        # v3.0 (AUDIT-4a F1) -> v4.2 (SILENCE-FIX E1): no cadence steering
        # until the signal layer could actually have emitted. The v4.1 guard
        # waited for idx >= warmup + max(fovea_window, window) = 410 in the
        # live profile — but live bars START at 350 and the sandbox recycles
        # every ~15 minutes, so the governor NEVER ran (reviews=0 in every
        # 2026-12-10 session; the one bot that exists to cure silence was
        # itself silent). The guard now reasons in LIVE bars: fovea's window
        # already completed during the warm-up replay (fovea.window 60 <<
        # warmup 350), so only a short stabilization slice of live bars is
        # required (min_live_bars, default 10). The elapsed-fraction target
        # below already keeps partial-window judgments honest.
        _warmup = _int(self.config.get("engine.warmup_bars", 0), 0)
        _min_live = _int(self.config.get("maestro.cadence.min_live_bars", 10), 10)
        _fovea_warm = _int(self.config.get("fovea.window", 60), 60)
        # In pure-replay runs (warmup=0) fovea itself needs its window before
        # any detection can exist — respect that too.
        _ready_at = _warmup + max(_min_live, 0 if _warmup > 0 else _fovea_warm)
        if idx < _ready_at:
            return  # warm-up no-ops are NOT reviews (slot not consumed)
        live_bars = max(0, idx - _warmup)
        self._last_cadence_review_idx = idx  # v4.2.1: stamped ONLY on a real review
        self._cadence_reviews += 1
        self.inc_metric("cadence_reviews")
        target_full = _num(self.config.get("maestro.cadence.target_trades_per_hour", 4.0), 4.0)
        if target_full <= 0.0:
            return  # zero target = governor disarmed by config

        # Trailing trade count from the exact bus tally of gate.opened.
        opened = 0
        for _seq, _ts, _topic, pl in self.bus.history(TOPICS.GATE_OPENED):
            if isinstance(pl, dict):
                entry_idx = _int(pl.get("entry_idx", -1), -1)
                if entry_idx >= 0 and idx - entry_idx < window:
                    opened += 1

        # Warm-up-aware target: during the first window the target scales
        # with elapsed time so the governor does not slam theta to the
        # floor in bar 10 of a 60-bar window. v4.2 (SILENCE-FIX E1):
        # elapsed counts LIVE bars — the warm-up replay is near-instant and
        # must not inflate the elapsed fraction (idx 355 with warmup 350 is
        # 5 live minutes, not 355).
        elapsed = min(live_bars, window)
        if elapsed <= 0:
            return
        target = target_full * (elapsed / float(window))
        if target < 0.25:
            target = 0.25  # a sliver of a target — avoid divide-by-tiny blowups
        actual_per_h = opened * (60.0 / float(elapsed)) if elapsed > 0 else 0.0
        self._cadence_last_actual = actual_per_h
        self._cadence_last_target = target_full
        self.record_metric("cadence_actual_per_h", round(actual_per_h, 3))
        self.record_metric("cadence_target_per_h", round(target_full, 3))

        step = _num(self.config.get("maestro.cadence.theta_step", 0.05), 0.05)
        floor = _num(self.config.get("maestro.cadence.theta_floor", 0.30), 0.30)
        cap = _num(self.config.get("maestro.cadence.theta_cap", 0.85), 0.85)
        if cap < floor:
            floor, cap = cap, floor  # defensive: swap a degenerate range
        theta_now = _num(self.config.get("trigger.theta_hi", 0.75), 0.75)

        # v4.5 (AUTOPSY-V45 FIX-4): post-trade tightening spiral. The v4.4
        # hardcoded thresholds (loosen < 0.6, tighten > 1.5) meant ONE trade
        # in the 60-bar window already measured ratio 2.0 > 1.5 -> theta_hi
        # +step every review, 11 consecutive tightenings observed on SOL
        # (0.22 -> 0.44) — every symbol that dared to trade spent the rest
        # of its hour silenced. The thresholds are now config-gated with
        # scalping-honest defaults: only a genuine flood (ratio > 3.0)
        # tightens, and only true starvation (ratio < 0.4) loosens.
        tighten_at = _num(self.config.get("maestro.cadence.tighten_ratio", 3.0), 3.0)
        loosen_at = _num(self.config.get("maestro.cadence.loosen_ratio", 0.4), 0.4)

        ratio = opened / target
        if ratio < loosen_at:
            new_theta = max(floor, theta_now - step)
        elif ratio > tighten_at:
            new_theta = min(cap, theta_now + step)
        else:
            self.log(
                f"cadence hold: opened={opened} target={target:.2f} "
                f"theta_hi={theta_now:.2f} (ratio={ratio:.2f})"
            )
            return

        if abs(new_theta - theta_now) < 1e-9:
            # v4.0 (DEBUG-W2 A-1): pinned at the floor/cap — NEVER silent.
            # In v3 the live profile had theta_hi == theta_floor == 0.45 and
            # 105 reviews produced 0 adjustments with nothing in the logs to
            # explain why the governor was inert. Logged ONCE per state
            # change (v4.1) — the per-review version spammed the log 639
            # times in a single validation replay.
            # v5.0 (M1): the label now reports the branch that actually
            # pinned it (the old hardcoded `ratio < 0.6` printed "floor"
            # while the real condition was loosen_at=0.4, and vice versa).
            at_floor = new_theta <= floor + 1e-12
            already = bool(self._metrics.get("cadence_pinned", 0.0))
            self.inc_metric("cadence_pinned")
            # v5.3 (M1 — pinned-cadence blocker report): the pin line now
            # names the DOMINANT BLOCKER — theta was NEVER the live blocker
            # (theta_hi pinned at its floor with 0 proposals; the blocks are
            # fovea's z/edge gates). Same telemetry immune's engine_silent
            # alert carries; a string metric (established pattern: cf.
            # gatekeeper's "state"), pure observability, no decision input.
            blocker = self._dominant_blocker()
            self.record_metric("cadence_pinned_blocker", blocker)
            # v5.1 (M2): the pin is now a SIGNAL, not just a log line.
            # After 12 consecutive pinned reviews the patch memory raises
            # a requires_human flag — the governor NEVER loosens gates to
            # escape the pin (the constitution forbids guess-loosening;
            # the silence may be honest, and honest silence needs a human,
            # not a quieter gate). The alert fires once per 12-review run
            # (observe_cadence resets its counter on firing).
            alert = self.patch_memory.observe_cadence(pinned=True)
            if alert is not None:
                self.log(
                    "maestro: cadence pinned at %s for 12 reviews — "
                    "signal regime suspect, escalating as requires_human "
                    "(NOT loosening gates); dominant_blocker=%s"
                    % ("floor" if at_floor else "cap", blocker),
                    "error",
                )
                self.record_metric("patch_memory_alert", 1.0)
            if not already:
                self.log(
                    f"cadence pinned: theta_hi={theta_now:.2f} stuck at "
                    f"{'floor' if at_floor else 'cap'}="
                    f"{floor if at_floor else cap:.2f} "
                    f"(branch={'loosen' if ratio < loosen_at else 'tighten'}; "
                    f"dominant_blocker={blocker}; "
                    f"will log again only after a real adjustment)",
                    "warning",
                )
            return  # already pinned at the floor/cap — nothing to write

        # The conductor never bypasses its own patch policy.
        raw_allow = self.config.get(
            "maestro.patch_allowlist", list(DEFAULT_ALLOWLIST)
        )
        entries = raw_allow if isinstance(raw_allow, list) else []
        allowlist = [e for e in entries if isinstance(e, str)]
        if not self._allowlisted("trigger.theta_hi", allowlist):
            self.log(
                "cadence governor: trigger.theta_hi is not allowlisted — "
                "adjustment skipped", "warning",
            )
            return

        self.config.set("trigger.theta_hi", new_theta)
        # v5.1 (M1): persist the walked value — a restart resumes from here
        # instead of replaying the whole cadence walk from the config
        # default (the 0.26→0.20 walk that consumed every prior session).
        # Allowlist-validated just above; only validated paths are recorded.
        self.patch_memory.record(
            "trigger.theta_hi", new_theta, f"cadence:idx={idx}"
        )
        # v5.1 (M2): a real adjustment resets the pinned-run counter.
        self.patch_memory.observe_cadence(pinned=False)
        self._publish_patch_memory_metric()
        self._cadence_adjustments += 1
        self.inc_metric("cadence_adjustments")
        # v4.1: a real adjustment clears the pinned latch so the NEXT pin
        # (if the governor hits the wall again) is logged once again.
        self.record_metric("cadence_pinned", 0.0)
        self.bus.publish(TOPICS.MAESTRO_PATCH, {
            "pathogen": "cadence",
            "recipe_id": "cadence-governor",
            "applied": ["trigger.theta_hi"],
            "pending_human": [],
            "config_digest_after": self.config.digest(),
            "rationale": (
                f"cadence steer: opened={opened} target={target:.2f} "
                f"ratio={ratio:.2f} theta_hi {theta_now:.2f}->{new_theta:.2f}"
            ),
            "opened": opened,
            "target": round(target, 2),
            "ratio": round(ratio, 3),
            "theta_hi_before": round(theta_now, 4),
            "theta_hi_after": round(new_theta, 4),
        })
        self.log(
            f"CADENCE steer: opened={opened} target={target:.2f} "
            f"ratio={ratio:.2f} -> theta_hi {theta_now:.2f}->{new_theta:.2f} "
            f"(floor={floor:.2f} cap={cap:.2f})"
        )

    # ------------------------------------------------------------------ helpers

    def _publish_patch_memory_metric(self) -> None:
        """v5.1 (M1/M2): the patch-memory state as a heartbeat metric —
        a compact dict (patches COUNT + pinned_reviews), not the full
        patch list, so heartbeats stay light. The full list lives in
        ``patch_memory.state()["patches"]`` for the supervisor's state
        persist/restore."""
        st = self.patch_memory.state()
        patches = st.get("patches", [])
        self.record_metric("patch_memory", {
            "patches": len(patches) if isinstance(patches, list) else 0,
            "pinned_reviews": int(st.get("pinned_reviews", 0) or 0),
        })

    @staticmethod
    def _allowlisted(path: str, allowlist: List[str]) -> bool:
        """True when ``path`` is covered by an allowlist entry: an entry
        ending with "." matches any key in that section (prefix match); any
        other entry is an exact "section.key" match."""
        for entry in allowlist:
            if entry.endswith("."):
                if path.startswith(entry):
                    return True
            elif entry == path:
                return True
        return False
