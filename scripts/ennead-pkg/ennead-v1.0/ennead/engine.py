"""ENNEAD engine — assembles the nine bots and runs the deterministic loop.

Bar loop (per closed candle):
  1. bus.publish(CANDLE)   — subscribers react (Trigger decay, Gatekeeper cache,
                              Breath candle store, Maestro mark) in wiring order
  2. bot.on_candle(candle) — Fovea's only delivery path; dual-wired bots are
                             idempotent per bar by contract
  3. bot.on_bar_end(idx)   — Immune patrol (every patrol_every), Maestro policy
  4. heartbeats on a schedule (bar 1 and every heartbeat_every bars)

End of run: Maestro publishes session_end; every bot summarizes; Scribe
flushes; the engine writes report.json into the session directory.

The engine is PAPER ONLY — there is no exchange adapter and no live orders.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, Iterator, List, Optional

from .bots.breath import BreathBot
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
    """The conductor of conductors: wires the nine bots and runs the loop."""

    def __init__(self, config: Config, feed: Iterator[Candle]) -> None:
        self.config = config
        self.feed = feed
        self.bus = Bus()
        self.account = PaperAccount(config)

        # Canonical wiring order — subscription order is part of the contract:
        # Scribe first (tap), Breath BEFORE Gatekeeper on trigger.proposal,
        # Maestro last.
        self.scribe = ScribeBot(self.bus, config)
        self.fovea = FoveaBot(self.bus, config)
        self.trigger = TriggerBot(self.bus, config)
        self.echo = EchoBot(self.bus, config)
        self.breath = BreathBot(self.bus, config)
        self.gatekeeper = GatekeeperBot(self.bus, config, self.account)
        self.coroner = CoronerBot(self.bus, config)
        self.immune = ImmuneBot(self.bus, config)
        self.maestro = MaestroBot(self.bus, config, self.account)

        self.bots = [
            self.scribe, self.fovea, self.trigger, self.echo, self.breath,
            self.gatekeeper, self.coroner, self.immune, self.maestro,
        ]
        self._install_log_sink()

    # -- setup -------------------------------------------------------------------

    def _install_log_sink(self) -> None:
        def sink(entry: tuple) -> None:
            _ts, level, name, msg = entry
            if level in ("warn", "error"):
                print(f"[ennead:{name}] {level}: {msg}", file=sys.stderr)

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
            # 1. bus delivery (subscribers in wiring order)
            self.bus.publish(TOPICS.CANDLE, candle)
            # 2. direct on_candle (Fovea's path; dual-wired bots are idempotent)
            for bot in self.bots:
                bot.on_candle(candle)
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
