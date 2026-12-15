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
    effect on the very next bar.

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
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import Candle, now_ms
from ..data.account import PaperAccount
from .base import BotBase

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
        self._peak: float = float(account.initial_equity)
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
        """Session stats by pnl sign, then the tilt guard."""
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

    # ------------------------------------------------------------------ helpers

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
