"""Trading orchestration and deterministic market simulators."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .execution_engine import ExecutionIntent, SkillExecutor
from .kernel import AgentKernel


class TortureMarketSimulator:
    """A deterministic adverse-fill simulator for latency-sensitive tests.

    Torture mode adds 150 ms of latency drift and one tick of adverse
    slippage. It does not sleep, so benchmark and unit-test runs stay fast.
    """

    def __init__(
        self,
        latency_ms: float = 0,
        tick_size: float = 0.01,
        fee_rate: float = 0.0004,
        maker_fee_rate: float | None = None,
        taker_fee_rate: float | None = None,
        torture_mode: bool = True,
    ) -> None:
        self.base_latency_ms = latency_ms
        self.latency_drift_ms = 150 if torture_mode else 0
        self.tick_size = tick_size
        self.maker_fee_rate = fee_rate if maker_fee_rate is None else maker_fee_rate
        self.taker_fee_rate = fee_rate if taker_fee_rate is None else taker_fee_rate
        self.torture_mode = torture_mode
        self.orders: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _is_buy(side: str) -> bool:
        return side.lower() in ("buy", "long")

    def fill(
        self,
        intent: ExecutionIntent,
        price: float,
        *,
        bid: float | None = None,
        ask: float | None = None,
        maker: bool = False,
    ) -> dict[str, Any]:
        """Fill once per client ID at the relevant book quote plus slippage."""
        order_id = intent.client_order_id
        if order_id in self.orders:
            return self.orders[order_id]
        is_buy = self._is_buy(intent.side)
        quote = (ask if is_buy else bid)
        if quote is None:
            quote = price
        adverse = self.tick_size if self.torture_mode else 0.0
        fill_price = quote + adverse if is_buy else quote - adverse
        fee_rate = self.maker_fee_rate if maker else self.taker_fee_rate
        result = {
            "client_order_id": order_id,
            "fill_price": fill_price,
            "latency_ms": self.base_latency_ms + self.latency_drift_ms,
            "latency_drift_ms": self.latency_drift_ms,
            "fee_rate": fee_rate,
            "fee": abs(fill_price * intent.quantity) * fee_rate,
            "liquidity": "maker" if maker else "taker",
            "bracket_orders": self.bracket_orders(intent),
        }
        self.orders[order_id] = result
        return result

    @staticmethod
    def bracket_orders(intent: ExecutionIntent) -> list[dict[str, Any]]:
        """Create reduce-only stop-loss and take-profit child orders."""
        return [
            {"type": "STOP_MARKET", "reduce_only": True, "price": intent.stop},
            {"type": "TAKE_PROFIT_MARKET", "reduce_only": True, "price": intent.target},
        ]


class TradingController:
    """Load the project's strategy and provide a safe plan-only interface."""

    def __init__(
        self,
        skills_dir: str | Path | None = None,
        market_data_provider: Any = None,
    ) -> None:
        base = Path(__file__).resolve().parent
        self.skills_dir = Path(skills_dir) if skills_dir else base / "skills"
        self.market_data_provider = market_data_provider
        self.kernel = AgentKernel(self.skills_dir)
        self.kernel.scan(strict=True)
        self.skill = self.kernel.get_skill("scalper_pro")
        self.executor = SkillExecutor(self.skill)
        self.simulator = TortureMarketSimulator()

    def analyze(
        self,
        symbol: str,
        *,
        market_data: Mapping[str, Any] | None = None,
        equity: float | None = None,
        risk_pct: float | None = None,
        side: str = "long",
    ) -> dict[str, Any]:
        """Analyze one symbol; this method never submits a live order."""
        try:
            data = (
                dict(self.market_data_provider(symbol) or {})
                if self.market_data_provider
                else {}
            )
            data.update(market_data or {})
            data.update(symbol=symbol, side=side)
            if equity is not None:
                data["equity"] = equity
            if risk_pct is not None:
                data["risk_pct"] = risk_pct
            return self.executor.execute(data)
        except Exception as exc:
            return {"status": "error", "reason": str(exc), "action_taken": False}

    def execute_order(
        self,
        intent: ExecutionIntent,
        price: float,
        *,
        bid: float | None = None,
        ask: float | None = None,
        maker: bool = False,
    ) -> dict[str, Any]:
        """Simulate an idempotent order with book spread and bracket exits."""
        return self.simulator.fill(intent, price, bid=bid, ask=ask, maker=maker)
