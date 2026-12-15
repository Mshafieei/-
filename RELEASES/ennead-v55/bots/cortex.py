"""ENNEAD cortex — the eleventh faculty (AGENT-CORE v2 integration).

v6.0: an INDEPENDENT risk & execution auditor layered on the uploaded
Autonomous Agent Core v2 — a standard-library strategy execution core with
safe expression compilation, DAG scheduling, bounded market feature buffers,
per-symbol FSM, friction gating, convex position sizing, portfolio heat and
a daily realized-drawdown circuit breaker. v2 is plan-only: it never submits
orders, which is exactly the ENNEAD dry-live contract.

The cortex is an OBSERVER by contract:
  * it never publishes into the trading chain — no veto, no detection, no
    proposal, no bracket, no fill, no maestro patch;
  * it publishes two NEW journal topics (`cortex.plan` on gate.opened and
    `cortex.audit` on gate.closed) that nothing else subscribes to — the
    Scribe's tap journals them and that is all;
  * its metrics ride the heartbeat so Immune can patrol them.

What it re-prices on every position through v2's own primitives:
  * FrictionModel.cost  — C = 2*(fee + slippage) + spread/mid
  * NetEVCalculator.veto — rho = entry*C/|entry-stop| (rho_max, default .19)
  * RiskFirewall — independent linear cost-aware sizing + portfolio heat
    (1.5% default) + daily realized-DD breaker (2% default, ALERT ONLY)
  * TortureMarketSimulator — the adverse-fill reference (one adverse tick
    + 150ms latency drift) against which live paper execution is measured
  * AgentKernel + scalper_pro — a second, independent plan-only sizing
    cross-check of every Gatekeeper fill (net reward/risk gate included)

Divergences are recorded as `cortex_*` metrics, never enforced here.
Turning any of them into policy goes through the maestro allowlist + A/B
on real data — measurement is not permission (v5.2 discipline).

If the v2 core is not importable the bot degrades gracefully: it keeps
auditing with its own arithmetic and says so in every heartbeat note.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from ..core.events import TOPICS
from ..core.types import Candle, Heartbeat, now_ms
from .base import BotBase


def _get(payload: Any, key: str, default=None):
    if isinstance(payload, dict):
        return payload.get(key, default)
    return getattr(payload, key, default)


def _f(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


class CortexBot(BotBase):
    """The independent risk/execution auditor (observer)."""

    name = "cortex"

    def __init__(self, bus, config, account=None) -> None:
        super().__init__(bus, config)
        self._account = account

        enabled = int(_f(config.get("cortex.enabled", 1), 1.0))
        self._enabled = enabled != 0
        self._audit_trades = int(_f(config.get("cortex.audit_trades", 1), 1.0)) != 0
        self._rho_max = _f(config.get("cortex.rho_max", 0.19), 0.19)
        self._heat_max = _f(config.get("cortex.heat_max", 0.015), 0.015)
        self._daily_dd = _f(config.get("cortex.daily_dd", 0.02), 0.02)
        tick_bps = _f(config.get("cortex.torture_tick_bps", 1.0), 1.0)
        self._tick_bps = tick_bps if tick_bps > 0 else 1.0
        self._plan_min_rr = _f(config.get("cortex.plan_min_rr", 1.0), 1.0)

        # -- v2 core wiring (lazy import; degrade, never kill the session) --
        self._v2: Dict[str, Any] = {}
        self._v2_error: str = ""
        if self._enabled:
            self._wire_v2()

        # -- session state --
        self._opens: Dict[str, Dict[str, Any]] = {}   # pid -> open audit facts
        self._day_realized = 0.0
        self._heat_used = 0.0
        self._plans = 0
        self._audits = 0

        # -- subscriptions (cortex is wired LAST: it observes the finished
        # chain; nothing downstream of it exists, so it can never change
        # what an earlier bot already decided on this bar) --
        if self._enabled:
            self.subscribe(TOPICS.GATE_OPENED, self._on_gate_opened)
            self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)
            self.subscribe(TOPICS.MAESTRO_SESSION_START, self._on_session_start)

    # ------------------------------------------------------------------ v2 wiring

    def _wire_v2(self) -> None:
        try:
            from ..agent_core.execution_engine import (  # noqa: F401
                NetEVCalculator,
                FrictionModel,
                RiskFirewall,
                ExecutionIntent,
            )
            from ..agent_core.trading_interface import TortureMarketSimulator
            from ..agent_core.kernel import AgentKernel

            fee_bps = _f(self.config.get("account.fee_bps", 5.0), 5.0)
            slip_bps = _f(self.config.get("account.slippage_bps", 3.0), 3.0)
            risk_pct = _f(self.config.get("gatekeeper.risk_per_trade_pct", 0.1), 0.1)
            r_max = max(1e-5, min(0.009, risk_pct / 100.0))  # v2 demands < 1%

            friction = FrictionModel(fee_rate=fee_bps / 10_000.0, slippage=slip_bps / 10_000.0)
            firewall = RiskFirewall(r_max=r_max, heat_max=self._heat_max, daily_dd=self._daily_dd)
            simulator = TortureMarketSimulator(
                latency_ms=0,
                tick_size=self._tick_bps / 10_000.0,   # relative tick, fixed below per entry
                fee_rate=fee_bps / 10_000.0,
                maker_fee_rate=fee_bps / 10_000.0,
                taker_fee_rate=fee_bps / 10_000.0,
                torture_mode=True,
            )
            kernel = AgentKernel(_skills_dir())
            kernel.scan(strict=False)
            skill = kernel.skills.get("scalper_pro")
            executor = None
            if skill is not None:
                try:
                    from ..agent_core.execution_engine import SkillExecutor
                    executor = SkillExecutor(skill)
                except Exception as exc:  # SKILL.md policy parse etc.
                    self._v2_error = f"SkillExecutor: {exc!r}"

            self._v2 = {
                "friction": friction,
                "ev": NetEVCalculator(),
                "firewall": firewall,
                "simulator": simulator,
                "kernel": kernel,
                "skill": skill,
                "executor": executor,
                "skills_found": sorted(kernel.skills.keys()),
            }
            self.record_metric("v2_skills_found", float(len(self._v2["skills_found"])))
            self.log(
                "v2 core wired: friction + EV + firewall + torture + kernel "
                f"(skills: {', '.join(self._v2['skills_found']) or 'none'})"
            )
        except Exception as exc:  # noqa: BLE001 — observability must never kill the bar
            self._v2_error = repr(exc)
            self.log(f"v2 core unavailable, auditing with built-in arithmetic: {exc!r}", "warning")

    # ------------------------------------------------------------------ events

    def _on_session_start(self, payload: Any, meta: Dict[str, Any]) -> None:
        """A fresh session: reset the auditor's day (positions, heat, DD)."""
        self._opens.clear()
        self._day_realized = 0.0
        self._heat_used = 0.0
        fw = (self._v2 or {}).get("firewall")
        if fw is not None:
            fw.positions.clear()
            fw.returns.clear()
            fw.realized = 0.0
        self.inc_metric("sessions")

    def _on_gate_opened(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Independent re-pricing of a freshly opened position."""
        if not self._audit_trades:
            return
        pid = _get(payload, "position_id") or _get(payload, "id")
        if not pid:
            return
        side = str(_get(payload, "side", "long") or "long").lower()
        entry = _f(_get(payload, "entry_price"))
        entry_ref = _f(_get(payload, "entry_ref"), entry)
        qty = _f(_get(payload, "qty"))
        risk_amount = _f(_get(payload, "risk_amount"))
        brackets = _get(payload, "brackets", {}) or {}
        if not isinstance(brackets, dict):
            brackets = {}
        sl = _f(brackets.get("sl"))
        tp = _f(brackets.get("tp"))
        sl_est = False
        if sl <= 0 and qty > 0 and risk_amount > 0:
            # Fallback: reconstruct the 1R stop from the keeper's own sizing
            # (cost-aware worst stop-out == exactly 1R by construction).
            sl_est = True
            dist = risk_amount / qty
            sl = entry - dist if side == "long" else entry + dist

        equity = self._equity()
        acct_fee_bps = _f(self.config.get("account.fee_bps", 5.0), 5.0)
        acct_slip_bps = _f(self.config.get("account.slippage_bps", 3.0), 3.0)
        cost_frac = 2.0 * (acct_fee_bps + acct_slip_bps) / 10_000.0  # spread/mid ~ 0 on paper

        facts: Dict[str, Any] = {
            "pid": pid, "side": side, "entry": entry, "entry_ref": entry_ref,
            "qty": qty, "risk_amount": risk_amount, "sl": sl, "tp": tp,
            "sl_estimated": sl_est, "equity": equity, "cost_frac": cost_frac,
        }

        # -- friction & rho (v2 NetEVCalculator.veto) ------------------------
        rho = None
        rho_veto = None
        dist = abs(entry - sl)
        if entry > 0 and dist > 0:
            rho, rho_veto = self._v2_ev_veto(entry, sl, cost_frac)
            facts["rho"] = rho
            facts["rho_veto"] = rho_veto
            self.record_metric("cortex_rho", rho)
            self.record_metric("cortex_rho_max_seen", max(rho, _f(self._metrics.get("cortex_rho_max_seen"))))
            if rho_veto:
                self.inc_metric("cortex_rho_vetoes")

        # -- independent v2 sizing vs the keeper's fill ----------------------
        qty_v2 = None
        if equity > 0 and dist > 0:
            risk_frac = _f(self.config.get("gatekeeper.risk_per_trade_pct", 0.1), 0.1) / 100.0
            qty_v2 = self._v2_size(equity, entry, sl, cost_frac, risk_frac)
            facts["qty_v2"] = qty_v2
            if qty_v2 and qty > 0:
                ratio = qty / qty_v2
                facts["size_ratio"] = ratio
                self.record_metric("cortex_size_ratio", ratio)
                if not (0.8 <= ratio <= 1.25):
                    self.inc_metric("cortex_size_dev")
                    self.log(
                        f"{pid}: keeper qty {qty:.6f} vs v2 qty {qty_v2:.6f} "
                        f"(ratio {ratio:.2f}) — recorded, not enforced",
                        "warning",
                    )

        # -- portfolio heat (alert-only) -------------------------------------
        if equity > 0 and risk_amount > 0:
            heat = risk_amount / equity
            facts["heat"] = heat
            self._heat_used = self._v2_heat(pid, heat, side)
            self.record_metric("cortex_heat_used", self._heat_used)
            if self._heat_used > self._heat_max:
                self.inc_metric("cortex_heat_breach")

        # -- adverse-fill reference (torture) ---------------------------------
        torture = self._torture_ref(pid, side, entry_ref, entry, qty, sl, tp)
        if torture is not None:
            facts["torture"] = torture
            actual_adverse_bps = 0.0
            if entry_ref > 0 and entry > 0:
                actual_adverse_bps = abs(entry - entry_ref) / entry_ref * 10_000.0
            facts["actual_adverse_bps"] = actual_adverse_bps
            self.record_metric("cortex_fill_adverse_bps", actual_adverse_bps)
            self.record_metric("cortex_torture_adverse_bps", torture.get("adverse_bps", 0.0))

        # -- independent plan-only cross-check (scalper_pro) ------------------
        plan = self._plan_ref(side, entry, sl, tp, equity, qty, cost_frac)
        if plan is not None:
            facts["plan"] = plan
            self._plans += 1
            self.record_metric("cortex_plans", float(self._plans))

        self._opens[pid] = facts
        self.inc_metric("opens")
        self.record_metric("state", "audit_open")
        self.bus.publish("cortex.plan", {
            "ts": now_ms(),
            **facts,
        })
        self.log(
            f"PLAN {pid} {side} entry={entry:.2f} sl={sl:.2f}{'~' if sl_est else ''} "
            f"rho={rho if rho is None else round(rho, 4)}"
            f"{' VETO' if rho_veto else ''} qty_v2={qty_v2 and round(qty_v2, 6)}"
        )

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Post-mortem audit of a closed position + day breaker check."""
        pid = _get(payload, "position_id") or _get(payload, "id")
        if not pid:
            return
        pnl = _f(_get(payload, "pnl"))
        fees = _f(_get(payload, "fees"))
        pnl_r = _get(payload, "pnl_r")
        exit_reason = str(_get(payload, "exit_reason", "?") or "?")
        bars_held = _f(_get(_get(payload, "exit_detail", {}) or {}, "bars_held"), -1)
        facts = self._opens.pop(pid, None) or {}

        equity = self._equity()
        if pnl < 0:
            self._day_realized += pnl
        day_state = self._v2_day(equity, pnl)
        self.record_metric("cortex_last_pnl", pnl)
        self.record_metric("cortex_day_realized", self._day_realized)
        if day_state == "HALT":
            self.inc_metric("cortex_dd_alert")
            self.log(
                f"day realized loss {self._day_realized:.2f} >= "
                f"{self._daily_dd:.1%} of equity — recorded (maestro owns halts)",
                "warning",
            )

        r_overshoot = False
        if pnl_r is not None:
            try:
                if float(pnl_r) < -1.05:
                    r_overshoot = True
                    self.inc_metric("cortex_r_overshoot")
                    self.log(
                        f"{pid}: realized {float(pnl_r):.2f}R < -1.05R — the loss "
                        "overshot the bracket; sizing/fill bug, recorded",
                        "warning",
                    )
            except (TypeError, ValueError):
                pass

        self._audits += 1
        self.record_metric("cortex_audits", float(self._audits))
        self.record_metric("state", "flat")
        self.bus.publish("cortex.audit", {
            "ts": now_ms(),
            "pid": pid,
            "exit_reason": exit_reason,
            "bars_held": bars_held,
            "pnl": pnl,
            "fees": fees,
            "pnl_r": pnl_r,
            "day_realized": self._day_realized,
            "day_state": day_state,
            "r_overshoot": r_overshoot,
            "open_facts": facts,
        })
        self.log(
            f"AUDIT {pid} {exit_reason} pnl={pnl:+.2f} fees={fees:.2f} "
            f"day={self._day_realized:+.2f} ({day_state})"
        )

    # ------------------------------------------------------------------ v2 bridges

    def _v2_ev_veto(self, entry: float, stop: float, cost_frac: float):
        v2 = self._v2.get("ev")
        if v2 is not None:
            rho, veto = NetEVCalculatorProxy(v2).veto(entry, stop, cost_frac, self._rho_max)
            return rho, veto
        dist = abs(entry - stop)
        if dist <= 0:
            return None, None
        rho = entry * cost_frac / dist
        return rho, rho > self._rho_max

    def _v2_size(self, equity: float, entry: float, stop: float, cost_frac: float, risk_frac: float):
        fw = self._v2.get("firewall")
        if fw is not None and hasattr(fw, "size_linear"):
            try:
                return fw.size_linear(equity, entry, stop, cost_frac, risk=risk_frac)
            except Exception:
                pass
        dist = abs(entry - stop)
        if dist <= 0:
            return None
        return equity * risk_frac / (dist + entry * cost_frac)

    def _v2_heat(self, pid: str, heat: float, side: str) -> float:
        fw = self._v2.get("firewall")
        if fw is not None and hasattr(fw, "open_position"):
            try:
                return fw.open_position(pid, heat, direction="long" if side == "long" else "short")
            except Exception:
                pass
        self._heat_local = getattr(self, "_heat_local", 0.0) + heat
        return min(self._heat_local, self._heat_max)

    def _v2_day(self, equity: float, pnl: float) -> str:
        fw = self._v2.get("firewall")
        if fw is not None and hasattr(fw, "record_day"):
            try:
                return fw.record_day(equity, -pnl if pnl < 0 else 0.0)
            except Exception:
                pass
        if equity > 0 and self._day_realized / equity <= -self._daily_dd:
            return "HALT"
        return "OK"

    def _torture_ref(self, pid: str, side: str, ref: float, fill: float, qty: float, sl: float, tp: float):
        sim = self._v2.get("simulator")
        if sim is None or ref <= 0 or qty <= 0:
            return None
        try:
            from ..agent_core.execution_engine import ExecutionIntent
            tick = ref * self._tick_bps / 10_000.0
            sim.tick_size = tick
            sim.fee_rate = _f(self.config.get("account.fee_bps", 5.0), 5.0) / 10_000.0
            sim.maker_fee_rate = sim.taker_fee_rate = sim.fee_rate
            intent = ExecutionIntent(
                symbol="paper", timeframe="1m", candle_ts=int(now_ms() / 1000),
                skill_name="cortex", side=side, quantity=qty,
                entry=fill, stop=sl, target=tp,
            )
            out = sim.fill(intent, ref, bid=ref - tick / 2, ask=ref + tick / 2, maker=False)
            return {
                "fill_price": out["fill_price"],
                "latency_ms": out["latency_ms"],
                "fee": out["fee"],
                "adverse_bps": abs(out["fill_price"] - ref) / ref * 10_000.0,
            }
        except Exception:
            return None

    def _plan_ref(self, side: str, entry: float, sl: float, tp: float, equity: float, qty: float, cost_frac: float):
        skill = self._v2.get("skill")
        executor = self._v2.get("executor")
        if skill is None or executor is None or equity <= 0:
            return None
        try:
            data = {
                "symbol": "paper", "timeframe": "1m",
                "side": side, "equity": equity,
                "entry_price": entry, "stop_price": sl, "target_price": tp,
                "risk_pct": _f(self.config.get("gatekeeper.risk_per_trade_pct", 0.1), 0.1) / 100.0,
                "round_trip_cost_per_unit": entry * cost_frac,
                "spread": 0.0,
                "minimum_net_rr": self._plan_min_rr,
            }
            out = executor.execute(data)
            if isinstance(out, dict) and out.get("status") == "plan_only":
                return {
                    "quantity": out.get("quantity"),
                    "net_rr": out.get("net_reward_risk"),
                    "risk_fraction": out.get("risk_fraction"),
                }
            return {"status": out.get("status", "?"), "reason": out.get("reason")}
        except Exception:
            return None

    # ------------------------------------------------------------------ helpers

    def _equity(self) -> float:
        if self._account is not None:
            try:
                return float(self._account.equity())
            except Exception:
                pass
        return _f(self.config.get("account.initial_equity", 10_000.0), 10_000.0)

    # ------------------------------------------------------------------ lifecycle

    def on_candle(self, candle: Candle) -> None:
        """Cortex is event-driven; the candle hook only refreshes equity mark."""

    def build_heartbeat(self, idx: int, status: str = "ok", note: str = "") -> Heartbeat:
        note = note or (f"v2={'ok' if self._v2 else 'degraded'}" if self._enabled else "off")
        if self._v2_error and self._enabled:
            note += f" ({self._v2_error[:80]})"
        return super().build_heartbeat(idx, status, note)


class NetEVCalculatorProxy:
    """Thin adapter so the veto call survives v2 refactors."""

    def __init__(self, calc) -> None:
        self._calc = calc

    def veto(self, entry: float, stop: float, cost: float, rho_max: float):
        try:
            veto, rho = self._calc.veto(entry, stop, cost, rho_max=rho_max)
            return rho, veto
        except Exception:
            dist = abs(entry - stop)
            if dist <= 0:
                return None, None
            rho = entry * cost / dist
            return rho, rho > rho_max


def _skills_dir():
    from pathlib import Path
    return Path(__file__).resolve().parents[1] / "agent_core" / "skills"
