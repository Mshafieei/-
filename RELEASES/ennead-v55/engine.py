"""ENNEAD engine — assembles the eleven bots and runs the deterministic loop.

Bar loop (per closed candle):
  1. bus.publish(CANDLE)   — subscribers react (Assayer price store, Trigger
                              decay, Breath candle store + monitor, Echo
                              thesis clock, Gatekeeper close cache, Maestro
                              mark) in wiring order
  2. bot.on_candle(candle) — Fovea's only delivery path; the detection ->
                              fire -> bracket -> fill chain now runs with the
                              CURRENT bar already on the bus (dual-wired bots
                              are idempotent per bar by contract)
  3. bot.on_bar_end(idx)   — Immune patrol (every patrol_every), Maestro policy
  4. heartbeats on a schedule (bar 1 and every heartbeat_every bars)

v5.3 (E1 — entry-reference honesty): the v5.0 (N2) order ran Fovea's direct
on_candle BEFORE the bus delivery, so the whole fire chain priced fills at
the PREVIOUS bar's close (verified ~13 bps look-ahead-favorable per fill).
The candle is now published FIRST; consumers see bar N before Fovea can
produce bar N's evidence, and the fill reference is the detection bar's own
close. Semantic change (documented, re-baselined by the v5.3 A/B): Trigger's
per-bar sequence is now decay -> expire -> credit -> fire (was credit ->
fire -> decay); Breath's monitor and Echo's evaluation for bar N run before
any position bar N itself opens (its brackets apply from N+1 regardless).

End of run: Maestro publishes session_end; every bot summarizes; Scribe
flushes; the engine writes report.json into the session directory.

The engine is PAPER ONLY — there is no exchange adapter and no live orders.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, Iterator, List, Optional

from .bots.assayer import AssayerBot
from .bots.breath import BreathBot
from .bots.cortex import CortexBot
from .bots.coroner import CoronerBot
from .bots.echo import EchoBot
from .bots.fovea import FoveaBot
from .bots.gatekeeper import GatekeeperBot
from .bots.immune import ImmuneBot
from .bots.maestro import MaestroBot
from .bots.scribe import ScribeBot
from .bots.trigger import TriggerBot
from .core.config import Config
from .core.events import TOPICS, Bus
from .core.types import Candle
from .data.account import PaperAccount
from .data.feed import build_feed


class EnneadEngine:
    """The conductor of conductors: wires the ten bots and runs the loop."""

    def __init__(self, config: Config, feed: Iterator[Candle], log_tag: Optional[str] = None) -> None:
        self.config = config
        self.feed = feed
        self.bus = Bus()
        self.account = PaperAccount(config)
        # v4.2 (SILENCE-FIX E3): optional per-engine log tag. The dry-live
        # supervisor runs FIVE engines whose stderr all lands in the same
        # engine.log — without a tag, "wasted focus: fov-000212" was
        # unattributable (which symbol? nobody knew). Tagged lines read
        # ``[live:BTCUSDT:fovea]``.
        self._log_tag_value: Optional[str] = log_tag

        # Canonical wiring order — subscription order is part of the contract:
        # Scribe first (tap), Assayer BEFORE Trigger on the candle chain (the
        # freshest value lens precedes any fire decision), Breath BEFORE
        # Gatekeeper on trigger.proposal (bracket cache warm), Maestro last.
        # v3.0 (AUDIT-4a F6): Breath is also wired BEFORE Echo — on the
        # CANDLE chain the bracket monitor now runs ahead of the thesis
        # evaluation, so a same-bar SL/TP hit is never preempted by a
        # thesis-decay exit (a TP touch used to convert into a stale-close
        # loss).
        # v4.0 (DEBUG-W1): the Assayer — the tenth faculty — prices every
        # detection by its recently REALIZED payback (information payback,
        # the edge-replacement for the edge-replacement) before Trigger
        # spends desire on it.
        # v6.0 (AGENT-CORE v2): the Cortex — the eleventh faculty — is wired
        # LAST: an observer that re-prices every fill through the v2 core
        # (friction/rho/heat/DD + torture adverse-fill + plan-only sizing).
        # It publishes nothing into the trading chain — only cortex.plan /
        # cortex.audit journal records and heartbeat metrics for Immune.
        self.scribe = ScribeBot(self.bus, config)
        self.fovea = FoveaBot(self.bus, config)
        self.assayer = AssayerBot(self.bus, config)
        self.trigger = TriggerBot(self.bus, config)
        self.breath = BreathBot(self.bus, config)
        self.echo = EchoBot(self.bus, config)
        self.gatekeeper = GatekeeperBot(self.bus, config, self.account)
        self.coroner = CoronerBot(self.bus, config)
        self.immune = ImmuneBot(self.bus, config)
        self.maestro = MaestroBot(self.bus, config, self.account)
        self.cortex = CortexBot(self.bus, config, self.account)

        self.bots = [
            self.scribe, self.fovea, self.assayer, self.trigger, self.breath,
            self.echo, self.gatekeeper, self.coroner, self.immune, self.maestro,
            self.cortex,
        ]
        self._install_log_sink()

    # v5.1 (N1-GUARD FIX): the v5.0 crash guards print f"[{self.log_tag}] ..."
    # but only _log_tag_value existed — the guard itself raised AttributeError.
    @property
    def log_tag(self) -> str:
        return self._log_tag_value or "ennead"

    # -- setup -------------------------------------------------------------------

    def _install_log_sink(self) -> None:
        tag = getattr(self, "_log_tag_value", None)
        prefix = f"{tag}" if tag else "ennead"

        def sink(entry: tuple) -> None:
            _ts, level, name, msg = entry
            # "warning" is accepted as an alias of "warn": several defensive
            # log sites spell it that way and the sink must never swallow
            # them silently (debug finding D-1, live-readiness audit).
            if level in ("warn", "warning", "error"):
                print(f"[{prefix}:{name}] {level}: {msg}", file=sys.stderr)

        for bot in self.bots:
            bot.set_log_sink(sink)

    # -- run ---------------------------------------------------------------------

    def run(self, max_bars: Optional[int] = None) -> Dict[str, Any]:
        heartbeat_every = int(self.config.get("engine.heartbeat_every", 25))
        for bot in self.bots:
            bot.start()
        started_ts = time.time()
        bars = 0
        for candle in self.feed:
            if max_bars is not None and bars >= max_bars:
                break
            bars += 1
            # 1. bus delivery FIRST (subscribers in wiring order).
            # v5.3 (E1 — entry-reference honesty): the v5.0 (N2) order ran
            # Fovea's direct on_candle BEFORE this publish, so the entire
            # fire -> bracket -> fill chain executed with the bus candle
            # history topped at bar N-1: Breath's _absorb_history could not
            # find bar N and Gatekeeper's _last_close was N-1's close —
            # every paper fill was priced at the close of the bar BEFORE
            # the detection (a look-ahead-favorable ~13 bps per fill,
            # verified on SOLUSDT pos-000770). Publishing the candle first
            # means the chain that Fovea's evidence triggers inside step 2
            # prices at the DETECTION bar's own close. Per-bar consumer
            # ordering note: Trigger's decay/expire for bar N now precedes
            # the bar's detection credit (was credit -> fire -> decay) —
            # a documented semantic change, re-baselined by the v5.3 A/B.
            self.bus.publish(TOPICS.CANDLE, candle)
            # 2. direct on_candle — Fovea first (its only delivery path;
            #    the detection chain runs with bar N already on the bus),
            #    then the remaining bots (dual-wired bots are idempotent —
            #    their exactly-once per-bar guards no-op the second hit).
            for bot in self.bots:
                try:
                    bot.on_candle(candle)
                except Exception as exc:  # v5.0 (N1): a raising bot used to
                    # kill the whole symbol engine thread here (the bus path
                    # was already guarded; the direct path was not).
                    print(f"[{self.log_tag}] {bot.name} on_candle error: {exc!r}",
                          file=sys.stderr)
            # 3. bar-end hooks (patrols, policy)
            for bot in self.bots:
                bot.on_bar_end(candle.idx)
            # 4. heartbeats (bar 1 + schedule) so Immune's liveness patrol
            #    never sees a cold roster
            if candle.idx == 1 or (heartbeat_every > 0 and candle.idx % heartbeat_every == 0):
                for bot in self.bots:
                    self.bus.publish(TOPICS.HEARTBEAT, bot.build_heartbeat(candle.idx))

        # -- teardown ------------------------------------------------------------
        session_summary = self.maestro.finish()
        bot_summaries = {bot.name: bot.summary() for bot in self.bots}
        report: Dict[str, Any] = {
            "session": {
                "bars": bars,
                "started_ts": int(started_ts),
                "ended_ts": int(time.time()),
                "config_digest": self.config.digest(),
                "maestro": session_summary,
            },
            "account": self.account.stats(),
            "trades": self.scribe.trade_log(),
            "ledger": self.coroner.ledger(),
            "ledger_summary_fa": self.coroner.ledger_summary(),
            "health": self.immune.health_report(),
            "health_summary_fa": self.immune_health_summary(),
            "bots": bot_summaries,
            "patches": [rec[3] for rec in self.bus.history(TOPICS.MAESTRO_PATCH)],
            "halts": [rec[3] for rec in self.bus.history(TOPICS.MAESTRO_HALT)],
            "journal": self.scribe.stats(),
        }
        for bot in self.bots:
            bot.stop()
        self.scribe.flush()
        self._write_report(report)
        return report

    def immune_health_summary(self) -> str:  # noqa: N802 (kept short on purpose)
        try:
            return self.immune.health_summary()
        except Exception as exc:  # pragma: no cover
            return f"(health summary unavailable: {exc})"

    def _write_report(self, report: Dict[str, Any]) -> None:
        try:
            path = self.scribe.report_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(report, fh, ensure_ascii=False, indent=2, default=str)
        except Exception as exc:  # pragma: no cover
            print(f"[ennead:engine] warn: cannot write report.json: {exc}", file=sys.stderr)


def render_report_fa(report: Dict[str, Any]) -> str:
    """Persian console rendering of a run report (used by the CLI and demo)."""
    acc = report["account"]
    trades = report["trades"]
    maestro = report["session"]["maestro"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    losses = len(trades) - wins
    lines: List[str] = []
    lines.append("════════ انِئاد — گزارش نشست ════════")
    lines.append(
        f"کندل‌ها: {report['session']['bars']} | "
        f"معاملات: {len(trades)} (برد {wins} / باخت {losses}) | "
        f"خالص: {acc['session_pnl']:+.2f} | کارمزد: {acc['fees_total']:.2f}"
    )
    lines.append(
        f"حقوق: {acc['equity']:.2f} از {acc['initial_equity']:.0f} | "
        f"هالت: {len(report['halts'])} | پچ: {len(report['patches'])}"
    )
    if maestro:
        lines.append(
            f"ماسترو: {maestro.get('trades', 0)} معامله | "
            f"بیشترین باخت متوالی: {maestro.get('max_consec_losses', 0)} | "
            f"خالص نشست: {maestro.get('session_pnl', 0):+.2f}"
        )
    ledger = report.get("ledger") or {}
    hot = {k: v for k, v in ledger.items() if v}
    if hot:
        lines.append("دفتر نشتی‌ها (پزشک قانونی): " + "، ".join(f"{k}={v}" for k, v in sorted(hot.items())))
    else:
        lines.append("دفتر نشتی‌ها: خالی — بدون ضررِ قابل‌گواهی")
    health = report.get("health") or {}
    alerts = health.get("alerts") or {}
    if alerts:
        lines.append("هشدارهای ایمنی: " + "، ".join(f"{k}×{v}" for k, v in sorted(alerts.items())))
    for patch in report.get("patches", []):
        lines.append(
            f"پچ اعمال‌شده: {patch.get('recipe_id')} از {patch.get('pathogen')} — "
            f"اعمالی: {patch.get('applied')} | در انتظار تأیید انسانی: {patch.get('pending_human')}"
        )
    journal = report.get("journal") or {}
    lines.append(f"ژورنال: {journal.get('path', '-')} ({journal.get('journal_lines', 0)} خط)")
    return "\n".join(lines)
