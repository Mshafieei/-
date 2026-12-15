from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Mapping


class SkillExecutionError(RuntimeError):
    pass


class SecurityViolationError(ValueError):
    pass


class CycleDetectedError(ValueError):
    pass


class SafeASTCompiler:
    """Compile a restricted numeric/boolean expression to a code object."""

    _ALLOWED_NODES = (
        ast.Expression,
        ast.Load,
        ast.Constant,
        ast.BinOp,
        ast.UnaryOp,
        ast.BoolOp,
        ast.Compare,
        ast.IfExp,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.FloorDiv,
        ast.Mod,
        ast.Pow,
        ast.USub,
        ast.UAdd,
        ast.Not,
        ast.And,
        ast.Or,
        ast.Eq,
        ast.NotEq,
        ast.Lt,
        ast.LtE,
        ast.Gt,
        ast.GtE,
        ast.In,
        ast.NotIn,
    )

    def __init__(self, variables=()):
        self.variables = set(variables)
        self.helpers = {
            "abs": abs,
            "min": min,
            "max": max,
            "sqrt": math.sqrt,
            "log": math.log,
        }

    def compile(self, expression):
        try:
            tree = ast.parse(expression, mode="eval")
        except SyntaxError as exc:
            raise SecurityViolationError(str(exc)) from exc
        for node in ast.walk(tree):
            if isinstance(node, self._ALLOWED_NODES):
                continue
            if isinstance(node, ast.Name):
                if node.id not in self.variables and node.id not in self.helpers:
                    raise SecurityViolationError("Unknown name: " + node.id)
                continue
            if isinstance(node, ast.Call):
                if (
                    not isinstance(node.func, ast.Name)
                    or node.func.id not in self.helpers
                    or node.keywords
                ):
                    raise SecurityViolationError("Call forbidden")
                continue
            raise SecurityViolationError(
                "AST node forbidden: " + type(node).__name__
            )
        return compile(tree, "<safe-rule>", "eval")

    def evaluate(self, code, variables):
        return eval(code, {"__builtins__": {}}, {**self.helpers, **variables})


@dataclass
class StrategyNode:
    name: str
    kind: str
    rule: Any = None
    dependencies: list[str] = field(default_factory=list)


class StrategyDAG:
    """Topological strategy scheduler with per-node trace timings."""

    def __init__(self, nodes):
        self.nodes = {node.name: node for node in nodes}
        self.order = []
        state = {}

        def visit(key):
            if state.get(key) == 1:
                raise CycleDetectedError(key)
            if state.get(key) == 2:
                return
            if key not in self.nodes:
                raise ValueError("missing dependency " + key)
            state[key] = 1
            for dependency in self.nodes[key].dependencies:
                visit(dependency)
            state[key] = 2
            self.order.append(key)

        for key in self.nodes:
            visit(key)

    def execute(self, context):
        out = {}
        trace = []
        for key in self.order:
            node = self.nodes[key]
            started = time.perf_counter_ns()
            if callable(node.rule):
                value = node.rule(context, out)
            elif node.rule is not None:
                value = bool(node.rule(context))
            else:
                value = True
            out[key] = value
            trace.append(
                {
                    "node": key,
                    "ns": time.perf_counter_ns() - started,
                    "passed": bool(value),
                }
            )
            if not value:
                break
        return {
            "results": out,
            "trace": trace,
            "passed": all(out.values()),
        }


class RingBufferFeatureStore:
    """Bounded per-symbol market observations with derived features."""

    _SERIES = ("p", "h", "l", "v", "pv", "obi", "tr")

    def __init__(self, capacity=256, atr_period=14, fast=5, slow=20):
        self.capacity = capacity
        self.atr_period = atr_period
        self.fast = fast
        self.slow = slow
        self.data = {}

    def _series(self, symbol):
        if symbol not in self.data:
            self.data[symbol] = {key: [] for key in self._SERIES}
        return self.data[symbol]

    def update(
        self,
        symbol,
        price,
        bid=None,
        ask=None,
        bid_size=0,
        ask_size=0,
        volume=0,
        high=None,
        low=None,
    ):
        series = self._series(symbol)
        has_book = bid is not None and ask is not None
        mid = (bid + ask) / 2 if has_book else price
        prev = series["p"][-1] if series["p"] else mid
        bar_high = high if high is not None else mid
        bar_low = low if low is not None else mid
        size_sum = bid_size + ask_size
        observations = (
            ("p", mid),
            ("h", bar_high),
            ("l", bar_low),
            ("v", volume),
            ("pv", mid * volume),
            ("obi", (bid_size - ask_size) / size_sum if size_sum else 0),
            (
                "tr",
                max(
                    bar_high - bar_low,
                    abs(bar_high - prev),
                    abs(bar_low - prev),
                ),
            ),
        )
        for key, value in observations:
            series[key].append(value)
            del series[key][:-self.capacity]
        prices = series["p"]
        changes = [
            abs(prices[i] - prices[i - 1]) for i in range(1, len(prices))
        ]
        lookback = min(10, len(changes))
        move_sum = sum(changes[-lookback:])
        efficiency = (
            abs(prices[-1] - prices[-1 - lookback]) / move_sum
            if lookback and move_sum
            else 0
        )
        returns = [
            prices[i] / prices[i - 1] - 1
            for i in range(1, len(prices))
            if prices[i - 1]
        ]

        def realized_vol(window):
            sample = returns[-window:]
            if not sample:
                return 0
            return math.sqrt(sum(value * value for value in sample) / len(sample))

        true_ranges = series["tr"][-self.atr_period:]
        total_volume = sum(series["v"])
        return {
            "mid_price": mid,
            "spread": ask - bid if has_book else 0,
            "obi": series["obi"][-1],
            "atr14": sum(true_ranges) / len(true_ranges),
            "vol_ratio": realized_vol(self.fast)
            / (realized_vol(self.slow) or 1e-15),
            "vwap": (
                sum(series["pv"]) / total_volume
                if total_volume
                else mid
            ),
            "er": min(1, max(0, efficiency)),
        }


class FSMState(str, Enum):
    IDLE = "IDLE"
    ARMED = "ARMED"
    VALIDATING = "VALIDATING"
    MANAGING = "MANAGING"
    COOLDOWN = "COOLDOWN"
    WAIT = "WAIT"
    HALT = "HALT"


class SymbolStateMachine:
    """Per-symbol lifecycle FSM with setup TTL and cooldown."""

    def __init__(self, setup_ttl=300, cooldown=60):
        self.state = FSMState.IDLE
        self.setup_ttl = setup_ttl
        self.cooldown = cooldown
        self.deadline = 0
        self.changed = 0

    def transition(self, state, now=None):
        now = time.time() if now is None else now
        if (
            self.state in (FSMState.ARMED, FSMState.VALIDATING)
            and now >= self.deadline
        ):
            self.state = FSMState.COOLDOWN
            self.changed = now + self.cooldown
            return self.state
        if self.state == FSMState.COOLDOWN:
            if now < self.changed:
                return self.state
            self.state = FSMState.IDLE
            return self.state
        self.state = FSMState(state)
        if self.state == FSMState.ARMED:
            self.deadline = now + self.setup_ttl
        if self.state == FSMState.COOLDOWN:
            self.changed = now + self.cooldown
        return self.state

    def regime_gate(self, er, vol_ratio, setup="momentum", threshold=0.2):
        if er < threshold and setup in ("momentum", "breakout"):
            self.state = FSMState.WAIT
            return "NO_TRADE"
        return "mean_reversion" if er < threshold else "trend_pullback"


@dataclass(frozen=True)
class RegimeDirective:
    max_risk_fraction: float | None = None
    allowed_directions: tuple[str, ...] = ()
    expires_at: float | None = None
    signature: str | None = None


class FrictionModel:
    def __init__(self, fee_rate=0, slippage=0):
        self.fee_rate = fee_rate
        self.slippage = slippage

    def cost(self, mid, spread):
        return 2 * self.fee_rate + spread / mid + self.slippage


class NetEVCalculator:
    @staticmethod
    def evaluate(p_win, target, stop, cost):
        return p_win * target - (1 - p_win) * stop - cost

    @staticmethod
    def veto(entry, stop, cost, rho_max=0.19):
        rho = (
            entry * cost / abs(entry - stop)
            if entry != stop
            else float("inf")
        )
        return (rho > rho_max, rho)


class RiskFirewall:
    """Hard risk cap, portfolio heat and daily drawdown breaker."""

    def __init__(self, r_max=0.005, heat_max=0.015, daily_dd=0.02):
        if not 0 <= r_max < 0.01:
            raise ValueError("risk cap must be below 1%")
        self.r_max = r_max
        self.heat_max = heat_max
        self.daily_dd = daily_dd
        self.positions = {}
        self.returns = {}
        self.realized = 0
        self.equity = 0

    def size_linear(self, equity, entry, stop, cost, risk=None):
        fraction = min(self.r_max, risk if risk is not None else self.r_max)
        return equity * fraction / (abs(entry - stop) + entry * cost)

    def size_inverse(
        self,
        e_coin,
        entry,
        stop,
        cost,
        contract_value,
        risk=None,
    ):
        fraction = min(self.r_max, risk if risk is not None else self.r_max)
        unit_risk = contract_value * (abs(1 / entry - 1 / stop) + cost / stop)
        return math.floor(e_coin * fraction / unit_risk)

    def size_quanto(self, equity, entry, stop, cost, multiplier, risk=None):
        return self.size_linear(equity, entry, stop, cost, risk) / multiplier

    def _max_correlation(self, symbol):
        corr = 0
        for other in self.positions:
            first = self.returns.get(symbol, [])
            second = self.returns.get(other, [])
            size = min(len(first), len(second))
            if size <= 1:
                continue
            left = first[-size:]
            right = second[-size:]
            mean_left = sum(left) / size
            mean_right = sum(right) / size
            numerator = sum(
                (x - mean_left) * (y - mean_right)
                for x, y in zip(left, right)
            )
            denominator = (
                sum((x - mean_left) ** 2 for x in left)
                * sum((y - mean_right) ** 2 for y in right)
            ) ** 0.5
            if denominator:
                corr = max(corr, abs(numerator / denominator))
        return corr

    def open_position(self, symbol, heat, direction="long", returns=()):
        corr = self._max_correlation(symbol)
        scale = max(0, 1 - corr * (1 if direction == "long" else 0))
        used_heat = sum(heat for heat, _ in self.positions.values())
        available = max(0, self.heat_max - used_heat)
        allowed = min(heat * scale, available)
        self.positions[symbol] = (allowed, direction)
        self.returns[symbol] = list(returns)
        return allowed

    def record_day(self, equity, loss):
        self.equity = equity
        self.realized += loss
        return "HALT" if self.realized / equity >= self.daily_dd else "OK"


@dataclass(frozen=True)
class ExecutionIntent:
    symbol: str
    timeframe: str
    candle_ts: int
    skill_name: str
    side: str
    quantity: float
    entry: float
    stop: float
    target: float
    client_order_id: str = field(init=False)

    def __post_init__(self):
        raw = "|".join(
            map(
                str,
                (
                    self.symbol,
                    self.timeframe,
                    self.candle_ts,
                    self.skill_name,
                    self.side,
                ),
            )
        )
        object.__setattr__(
            self,
            "client_order_id",
            hashlib.sha256(raw.encode()).hexdigest(),
        )

    @property
    def stop_order(self):
        return {
            "type": "STOP_MARKET",
            "reduce_only": True,
            "price": self.stop,
        }


class IdempotencyRegistry:
    def __init__(self):
        self.ids = set()
        self.lock = threading.Lock()

    def add(self, intent):
        with self.lock:
            if intent.client_order_id in self.ids:
                return False
            self.ids.add(intent.client_order_id)
            return True


class SkillExecutor:
    """Load a skill document, enforce risk policy and run skill logic."""

    def __init__(self, skill):
        self.skill = skill
        path = getattr(skill, "skill_md_path", None)
        if path is None and getattr(skill, "skill_dir", None):
            path = Path(skill.skill_dir) / "SKILL.md"
        if path is None:
            raise SkillExecutionError(
                "Skill object must expose skill_md_path or skill_dir"
            )
        self.skill_md_path = Path(path)
        self.skill_text = self.skill_md_path.read_text(encoding="utf8")
        self.policy = self._extract_policy(self.skill_text)
        self.features = RingBufferFeatureStore()
        self.fsm = {}
        self.firewall = RiskFirewall()
        self.registry = IdempotencyRegistry()

    @staticmethod
    def _extract_policy(text):
        hard_cap = re.search(
            "(?:strictly\\s+less\\s+than|less\\s+than)"
            "\\s+(\\d+(?:\\.\\d+)?)\\s*%",
            text,
            re.I,
        )
        default = re.search(
            "default\\s+cap\\s+of\\s+(\\d+(?:\\.\\d+)?)\\s*%",
            text,
            re.I,
        )
        return {
            "max_risk_fraction_exclusive": (
                float(hard_cap.group(1)) / 100 if hard_cap else None
            ),
            "default_risk_fraction": (
                float(default.group(1)) / 100 if default else None
            ),
            "fail_closed": True,
            "skill_document": "SKILL.md",
        }

    @staticmethod
    def parse_request(request):
        if isinstance(request, Mapping):
            return dict(request)
        if isinstance(request, str):
            try:
                if request.strip().startswith("{"):
                    return json.loads(request)
                keywords = ("analyze", "evaluate", "trade", "setup")
                intent = (
                    "analyze"
                    if any(word in request.lower() for word in keywords)
                    else "unknown"
                )
                return {"raw_request": request, "intent": intent}
            except Exception as exc:
                raise SkillExecutionError(str(exc)) from exc
        raise SkillExecutionError("Request must be mapping or string")

    def execute(self, request):
        try:
            payload = self.parse_request(request)
        except Exception as exc:
            return {
                "status": "error",
                "reason": str(exc),
                "action_taken": False,
            }
        if payload.get("risk_percent") is not None:
            payload["risk_pct"] = float(payload["risk_percent"]) / 100
        risk = payload.get("risk_pct")
        cap = self.policy.get("max_risk_fraction_exclusive") or 0.01
        if risk is not None and (float(risk) < 0 or float(risk) >= cap):
            return {
                "status": "wait",
                "reason": f"Requested risk must be below {cap:.2%}",
                "action_taken": False,
            }
        if not hasattr(self.skill, "execute"):
            return {
                "status": "loaded",
                "skill": getattr(self.skill, "name", "unknown"),
                "policy": self.policy,
                "request": payload,
                "action_taken": False,
            }
        try:
            result = self.skill.execute(payload, policy=self.policy)
            result.setdefault("action_taken", False)
            return result
        except Exception as exc:
            return {
                "status": "error",
                "reason": str(exc),
                "action_taken": False,
            }

    def execute_dag(self, dag, context):
        return dag.execute(context)

    def evaluate_tick(self, context):
        if "symbol" in context and "price" in context:
            features = self.features.update(
                context["symbol"],
                context["price"],
                context.get("bid"),
                context.get("ask"),
                context.get("bid_size", 0),
                context.get("ask_size", 0),
                context.get("volume", 0),
                context.get("high"),
                context.get("low"),
            )
            return {"features": features, "status": "ok"}
        return self.execute(context)
