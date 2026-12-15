#!/usr/bin/env python3
"""
position_sizer.py — Crypto Futures Position Sizer

Computes position size from risk %, entry, stop, leverage.
Outputs position size in coin, notional, required margin, liquidation price estimate,
R-multiple to a given target.

Usage:
  python position_sizer.py --account 50000 --risk 1.0 --entry 60000 --stop 59000 \\
      --leverage 5 --side long
  python position_sizer.py --account 50000 --risk 1.0 --entry 60000 --stop 59000 \\
      --leverage 5 --side long --target 62500

Can also be imported as a module:
  from position_sizer import compute_position
  result = compute_position(account=50000, risk_pct=1.0, entry=60000, stop=59000,
                            leverage=5, side='long', target=62500)
"""
import argparse
import sys
import json
from dataclasses import dataclass, asdict
from typing import Optional


# Approximate maintenance margin rates (varies by tier; this is a reasonable default)
# Source: Binance Futures tier-1 maintenance margin rates, approximated
DEFAULT_MAINTENANCE_MARGIN_RATE = 0.005  # 0.5%
DEFAULT_LIQUIDATION_FEE = 0.005  # 0.5% of notional


@dataclass
class PositionResult:
    """Result of position sizing computation."""
    side: str
    entry_price: float
    stop_price: float
    target_price: Optional[float]
    account_equity: float
    risk_pct: float
    risk_dollars: float
    stop_distance: float
    stop_distance_pct: float
    position_size_coin: float
    position_notional: float
    leverage: float
    required_margin: float
    liquidation_price: float
    target_r_multiple: Optional[float]
    maintenance_margin_rate: float

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def summary(self) -> str:
        lines = [
            f"=== POSITION SIZING RESULT ({self.side.upper()}) ===",
            f"Entry:        ${self.entry_price:,.2f}",
            f"Stop:         ${self.stop_price:,.2f}",
            f"Target:       ${self.target_price:,.2f}" if self.target_price else "Target:      (not specified)",
            f"",
            f"Account:      ${self.account_equity:,.2f}",
            f"Risk %:       {self.risk_pct:.2f}%",
            f"Risk $:       ${self.risk_dollars:,.2f}",
            f"",
            f"Stop dist:    ${self.stop_distance:,.2f} ({self.stop_distance_pct:.2f}%)",
            f"Position:     {self.position_size_coin:.6f} coin",
            f"Notional:     ${self.position_notional:,.2f}",
            f"Leverage:     {self.leverage}x",
            f"Margin req:   ${self.required_margin:,.2f}",
            f"Liq. price:   ${self.liquidation_price:,.2f}",
        ]
        if self.target_r_multiple is not None:
            lines.append(f"Target R:     {self.target_r_multiple:.2f}R")
        lines.append(f"")
        lines.append(f"Maint. margin rate: {self.maintenance_margin_rate*100:.2f}%")
        return "\n".join(lines)


def compute_position(
    account: float,
    risk_pct: float,
    entry: float,
    stop: float,
    leverage: float,
    side: str = "long",
    target: Optional[float] = None,
    maintenance_margin_rate: float = DEFAULT_MAINTENANCE_MARGIN_RATE,
    liquidation_fee: float = DEFAULT_LIQUIDATION_FEE,
) -> PositionResult:
    """
    Compute position size for a crypto futures trade.

    Args:
        account: Account equity in USD
        risk_pct: Risk per trade as percentage of account (e.g., 1.0 for 1%)
        entry: Entry price
        stop: Stop-loss price
        leverage: Leverage (e.g., 5 for 5x)
        side: 'long' or 'short'
        target: Optional take-profit target price
        maintenance_margin_rate: Maintenance margin rate (default 0.5%)
        liquidation_fee: Liquidation fee rate (default 0.5%)

    Returns:
        PositionResult dataclass
    """
    if side not in ("long", "short"):
        raise ValueError(f"side must be 'long' or 'short', got {side}")
    if entry <= 0 or stop <= 0:
        raise ValueError("entry and stop must be positive")
    if leverage <= 0:
        raise ValueError("leverage must be positive")
    if risk_pct <= 0:
        raise ValueError("risk_pct must be positive")

    # Risk amount in dollars
    risk_dollars = account * (risk_pct / 100.0)

    # Stop distance
    if side == "long":
        if stop >= entry:
            raise ValueError(f"for long, stop ({stop}) must be below entry ({entry})")
        stop_distance = entry - stop
    else:  # short
        if stop <= entry:
            raise ValueError(f"for short, stop ({stop}) must be above entry ({entry})")
        stop_distance = stop - entry

    stop_distance_pct = stop_distance / entry

    # Position size in coin = risk_dollars / stop_distance
    position_size_coin = risk_dollars / stop_distance

    # Notional = position_size * entry
    position_notional = position_size_coin * entry

    # Required margin = notional / leverage
    required_margin = position_notional / leverage

    # Liquidation price estimate
    # For long: liq_price ≈ entry × (1 - 1/leverage + maintenance_margin_rate)
    # For short: liq_price ≈ entry × (1 + 1/leverage - maintenance_margin_rate)
    # This is approximate; actual liquidation price depends on exchange tier, fees, etc.
    if side == "long":
        liquidation_price = entry * (1 - (1.0 / leverage) + maintenance_margin_rate)
    else:
        liquidation_price = entry * (1 + (1.0 / leverage) - maintenance_margin_rate)

    # Target R-multiple
    target_r = None
    if target is not None:
        if side == "long":
            if target <= entry:
                raise ValueError(f"for long, target ({target}) must be above entry ({entry})")
            target_distance = target - entry
        else:
            if target >= entry:
                raise ValueError(f"for short, target ({target}) must be below entry ({entry})")
            target_distance = entry - target
        target_r = target_distance / stop_distance

    return PositionResult(
        side=side,
        entry_price=entry,
        stop_price=stop,
        target_price=target,
        account_equity=account,
        risk_pct=risk_pct,
        risk_dollars=risk_dollars,
        stop_distance=stop_distance,
        stop_distance_pct=stop_distance_pct * 100,
        position_size_coin=position_size_coin,
        position_notional=position_notional,
        leverage=leverage,
        required_margin=required_margin,
        liquidation_price=liquidation_price,
        target_r_multiple=target_r,
        maintenance_margin_rate=maintenance_margin_rate,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Crypto futures position sizer. Computes size from risk %."
    )
    parser.add_argument("--account", type=float, required=True, help="Account equity in USD")
    parser.add_argument("--risk", type=float, required=True, help="Risk per trade as % of account (e.g., 1.0 for 1%)")
    parser.add_argument("--entry", type=float, required=True, help="Entry price")
    parser.add_argument("--stop", type=float, required=True, help="Stop-loss price")
    parser.add_argument("--leverage", type=float, required=True, help="Leverage (e.g., 5 for 5x)")
    parser.add_argument("--side", choices=["long", "short"], default="long", help="Side (default: long)")
    parser.add_argument("--target", type=float, default=None, help="Take-profit target price (optional)")
    parser.add_argument("--mmr", type=float, default=DEFAULT_MAINTENANCE_MARGIN_RATE,
                        help=f"Maintenance margin rate (default: {DEFAULT_MAINTENANCE_MARGIN_RATE})")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    try:
        result = compute_position(
            account=args.account,
            risk_pct=args.risk,
            entry=args.entry,
            stop=args.stop,
            leverage=args.leverage,
            side=args.side,
            target=args.target,
            maintenance_margin_rate=args.mmr,
        )
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(result.to_json())
    else:
        print(result.summary())


if __name__ == "__main__":
    main()
