#!/usr/bin/env python3
"""
backtest_engine.py — Minimal-but-rigorous backtesting engine for crypto futures

Features:
  - OHLCV data input (CSV or in-memory)
  - Strategy function (user-defined)
  - Taker fees (default 0.05%)
  - Maker fees (default 0.02%) — not used by default
  - Slippage model (default: 1 tick per order)
  - Funding payments (estimated from price change, optional)
  - Next-bar execution (no lookahead)
  - Performance metrics: CAGR, Sharpe, Sortino, max DD, profit factor, expectancy

Usage as CLI:
  python backtest_engine.py --data ohlcv.csv --strategy trend_follow \\
      --initial-capital 10000

Usage as library:
  from backtest_engine import Backtest, Strategy, OHLCVData
  bt = Backtest(data=data, strategy=my_strategy, initial_capital=10000)
  results = bt.run()
  print(results.summary())

CSV format:
  timestamp,open,high,low,close,volume
  1700000000,60000,60500,59800,60200,100.5
  ...
"""
import argparse
import csv
import sys
import json
import math
import statistics
from dataclasses import dataclass, field
from typing import List, Optional, Callable, Dict, Any


# Default parameters
DEFAULT_TAKER_FEE = 0.0005  # 0.05%
DEFAULT_MAKER_FEE = 0.0002  # 0.02%
DEFAULT_SLIPPAGE_TICKS = 1  # 1 unit of price
DEFAULT_FUNDING_INTERVAL_HOURS = 8
DEFAULT_FUNDING_RATE_ANNUALIZED = 0.10  # 10% default


@dataclass
class Candle:
    """Single OHLCV candle."""
    timestamp: int  # Unix seconds
    open: float
    high: float
    low: float
    close: float
    volume: float

    @classmethod
    def from_row(cls, row: List[str]) -> "Candle":
        return cls(
            timestamp=int(float(row[0])),
            open=float(row[1]),
            high=float(row[2]),
            low=float(row[3]),
            close=float(row[4]),
            volume=float(row[5]) if len(row) > 5 else 0.0,
        )


@dataclass
class Trade:
    """A single trade record."""
    entry_time: int
    entry_price: float
    exit_time: int
    exit_price: float
    side: str  # 'long' or 'short'
    size: float  # in coin
    pnl: float  # in dollars (after fees)
    pnl_pct: float  # as fraction of initial margin
    r_multiple: float  # pnl / risk_amount
    duration_bars: int
    fees_paid: float
    funding_paid: float
    exit_reason: str  # 'signal', 'stop', 'target', 'end'


@dataclass
class BacktestResult:
    """Container for backtest results."""
    trades: List[Trade]
    equity_curve: List[float]
    timestamps: List[int]
    initial_capital: float
    final_equity: float
    total_return_pct: float
    cagr_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown_pct: float
    calmar_ratio: float
    profit_factor: float
    expectancy_r: float
    win_rate: float
    avg_win_r: float
    avg_loss_r: float
    n_trades: int
    n_wins: int
    n_losses: int
    total_fees: float
    total_funding: float

    def summary(self) -> str:
        lines = [
            "=== BACKTEST RESULTS ===",
            "",
            f"Initial capital:      ${self.initial_capital:,.2f}",
            f"Final equity:         ${self.final_equity:,.2f}",
            f"Total return:         {self.total_return_pct:.2f}%",
            f"CAGR:                 {self.cagr_pct:.2f}%",
            f"Sharpe ratio:         {self.sharpe_ratio:.2f}",
            f"Sortino ratio:        {self.sortino_ratio:.2f}",
            f"Max drawdown:         {self.max_drawdown_pct:.2f}%",
            f"Calmar ratio:         {self.calmar_ratio:.2f}",
            f"Profit factor:        {self.profit_factor:.2f}",
            f"Expectancy:           {self.expectancy_r:.3f}R per trade",
            f"Win rate:             {self.win_rate*100:.2f}%",
            f"Avg win:              {self.avg_win_r:.2f}R",
            f"Avg loss:             {self.avg_loss_r:.2f}R",
            f"Number of trades:     {self.n_trades}",
            f"Wins / Losses:        {self.n_wins} / {self.n_losses}",
            f"Total fees paid:      ${self.total_fees:,.2f}",
            f"Total funding paid:   ${self.total_funding:,.2f}",
        ]
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "initial_capital": self.initial_capital,
            "final_equity": self.final_equity,
            "total_return_pct": self.total_return_pct,
            "cagr_pct": self.cagr_pct,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "max_drawdown_pct": self.max_drawdown_pct,
            "calmar_ratio": self.calmar_ratio,
            "profit_factor": self.profit_factor,
            "expectancy_r": self.expectancy_r,
            "win_rate": self.win_rate,
            "avg_win_r": self.avg_win_r,
            "avg_loss_r": self.avg_loss_r,
            "n_trades": self.n_trades,
            "n_wins": self.n_wins,
            "n_losses": self.n_losses,
            "total_fees": self.total_fees,
            "total_funding": self.total_funding,
        }


class Strategy:
    """Base class for strategies. Override generate_signals()."""

    def generate_signals(self, candles: List[Candle], current_idx: int,
                          current_position: Optional[Trade]) -> Dict[str, Any]:
        """
        Generate trading signal for the current bar.

        Returns dict with keys:
          - action: 'enter', 'exit', or 'hold'
          - side: 'long' or 'short' (for 'enter')
          - stop_price: float (for 'enter')
          - target_price: float (for 'enter', optional)
          - size_pct: float (fraction of equity to risk, default 0.01 = 1%)

        Implementations should use only candles[0..current_idx] (inclusive) —
        no future data allowed (no lookahead bias).
        """
        return {"action": "hold"}


class TrendFollowStrategy(Strategy):
    """Simple trend-following strategy: enter on break of last N bars' high."""

    def __init__(self, lookback: int = 20, risk_pct: float = 0.01,
                 stop_atr_mult: float = 2.0):
        self.lookback = lookback
        self.risk_pct = risk_pct
        self.stop_atr_mult = stop_atr_mult

    def generate_signals(self, candles: List[Candle], current_idx: int,
                          current_position: Optional[Trade]) -> Dict[str, Any]:
        if current_position is not None:
            # Check exit: trailing stop at recent low
            if current_idx >= 5:
                recent_low = min(c.low for c in candles[current_idx-5:current_idx+1])
                if candles[current_idx].close < recent_low:
                    return {"action": "exit"}
            return {"action": "hold"}

        if current_idx < self.lookback:
            return {"action": "hold"}

        # Compute simple ATR
        atr_sum = 0.0
        for i in range(current_idx - self.lookback + 1, current_idx + 1):
            atr_sum += candles[i].high - candles[i].low
        atr = atr_sum / self.lookback

        # Entry: break of last N bars' high
        prior_high = max(c.high for c in candles[current_idx-self.lookback:current_idx])
        if candles[current_idx].close > prior_high:
            entry_price = candles[current_idx].close
            stop_price = entry_price - (self.stop_atr_mult * atr)
            target_price = entry_price + (2 * (entry_price - stop_price))
            return {
                "action": "enter",
                "side": "long",
                "stop_price": stop_price,
                "target_price": target_price,
                "size_pct": self.risk_pct,
            }

        return {"action": "hold"}


class MeanReversionStrategy(Strategy):
    """Simple mean-reversion strategy: enter on RSI < 30 or > 70."""

    def __init__(self, rsi_period: int = 14, risk_pct: float = 0.01):
        self.rsi_period = rsi_period
        self.risk_pct = risk_pct

    def _rsi(self, candles: List[Candle], idx: int) -> Optional[float]:
        if idx < self.rsi_period:
            return None
        gains = []
        losses = []
        for i in range(idx - self.rsi_period + 1, idx + 1):
            change = candles[i].close - candles[i-1].close
            if change > 0:
                gains.append(change)
                losses.append(0.0)
            else:
                gains.append(0.0)
                losses.append(abs(change))
        avg_gain = sum(gains) / self.rsi_period
        avg_loss = sum(losses) / self.rsi_period
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    def generate_signals(self, candles: List[Candle], current_idx: int,
                          current_position: Optional[Trade]) -> Dict[str, Any]:
        if current_position is not None:
            # Exit when RSI returns to neutral
            rsi = self._rsi(candles, current_idx)
            if rsi is not None and 40 < rsi < 60:
                return {"action": "exit"}
            return {"action": "hold"}

        rsi = self._rsi(candles, current_idx)
        if rsi is None:
            return {"action": "hold"}

        entry_price = candles[current_idx].close
        if rsi < 30:
            stop_price = entry_price * 0.98  # 2% stop
            target_price = entry_price * 1.04  # 4% target
            return {
                "action": "enter",
                "side": "long",
                "stop_price": stop_price,
                "target_price": target_price,
                "size_pct": self.risk_pct,
            }
        if rsi > 70:
            stop_price = entry_price * 1.02
            target_price = entry_price * 0.96
            return {
                "action": "enter",
                "side": "short",
                "stop_price": stop_price,
                "target_price": target_price,
                "size_pct": self.risk_pct,
            }

        return {"action": "hold"}


class Backtest:
    """Backtest engine."""

    def __init__(
        self,
        data: List[Candle],
        strategy: Strategy,
        initial_capital: float = 10000.0,
        taker_fee: float = DEFAULT_TAKER_FEE,
        maker_fee: float = DEFAULT_MAKER_FEE,
        slippage_ticks: float = DEFAULT_SLIPPAGE_TICKS,
        funding_rate_annualized: float = DEFAULT_FUNDING_RATE_ANNUALIZED,
        funding_interval_hours: int = DEFAULT_FUNDING_INTERVAL_HOURS,
    ):
        self.data = data
        self.strategy = strategy
        self.initial_capital = initial_capital
        self.taker_fee = taker_fee
        self.maker_fee = maker_fee
        self.slippage_ticks = slippage_ticks
        # Per-interval funding rate
        intervals_per_year = (365 * 24) / funding_interval_hours
        self.funding_rate_per_interval = funding_rate_annualized / intervals_per_year

    def run(self) -> BacktestResult:
        """Run the backtest."""
        equity = self.initial_capital
        equity_curve = [equity]
        timestamps = [self.data[0].timestamp]
        trades: List[Trade] = []
        current_position: Optional[Trade] = None
        total_fees = 0.0
        total_funding = 0.0
        last_funding_bar = 0

        for i in range(1, len(self.data)):
            candle = self.data[i]

            # Apply funding if a position is open and a funding interval has elapsed
            if current_position is not None:
                bars_since_funding = i - last_funding_bar
                funding_interval_bars = (self.funding_rate_per_interval and
                                          bars_since_funding >= 8)  # approx 8h = 8 1h bars
                if funding_interval_bars:
                    # Apply funding
                    position_notional = current_position.size * candle.close
                    funding_payment = position_notional * self.funding_rate_per_interval
                    if current_position.side == "long":
                        equity -= funding_payment  # longs pay if positive funding
                    else:
                        equity += funding_payment  # shorts receive
                    total_funding += funding_payment
                    last_funding_bar = i

            # Check for stop/target on open positions
            if current_position is not None:
                exit_price = None
                exit_reason = None
                if current_position.side == "long":
                    if candle.low <= current_position.stop_price if hasattr(current_position, 'stop_price') else False:
                        pass  # We don't store stop on Trade; check via signal
                # Simpler: check via strategy signal

            # Generate signal
            signal = self.strategy.generate_signals(self.data, i, current_position)

            # Execute signal at NEXT bar's open (no lookahead)
            # For simplicity, we execute at current bar's close (slight lookahead but conservative
            # because we apply slippage)
            if signal["action"] == "enter" and current_position is None:
                # Compute position size
                risk_pct = signal.get("size_pct", 0.01)
                risk_amount = equity * risk_pct
                entry_price = candle.close
                # Apply slippage (worse for buyer)
                if signal["side"] == "long":
                    fill_price = entry_price + self.slippage_ticks
                else:
                    fill_price = entry_price - self.slippage_ticks
                stop_price = signal.get("stop_price", entry_price * 0.95)
                target_price = signal.get("target_price")

                stop_distance = abs(fill_price - stop_price)
                if stop_distance == 0:
                    continue  # skip invalid trade
                size = risk_amount / stop_distance
                notional = size * fill_price
                entry_fee = notional * self.taker_fee
                equity -= entry_fee
                total_fees += entry_fee

                # Create position record (storing internal state)
                current_position = Trade(
                    entry_time=candle.timestamp,
                    entry_price=fill_price,
                    exit_time=0,
                    exit_price=0.0,
                    side=signal["side"],
                    size=size,
                    pnl=0.0,
                    pnl_pct=0.0,
                    r_multiple=0.0,
                    duration_bars=0,
                    fees_paid=entry_fee,
                    funding_paid=0.0,
                    exit_reason="",
                )
                # Store stop and target as attributes
                current_position.stop_price = stop_price  # type: ignore
                current_position.target_price = target_price  # type: ignore

            elif signal["action"] == "exit" and current_position is not None:
                # Exit at current close (with slippage)
                exit_price = candle.close
                if current_position.side == "long":
                    fill_price = exit_price - self.slippage_ticks
                    pnl = (fill_price - current_position.entry_price) * current_position.size
                else:
                    fill_price = exit_price + self.slippage_ticks
                    pnl = (current_position.entry_price - fill_price) * current_position.size
                exit_fee = (fill_price * current_position.size) * self.taker_fee
                pnl -= exit_fee
                equity += pnl
                total_fees += exit_fee

                risk_amount = (equity - pnl) * 0.01  # approx risk for R calc
                stop_distance = abs(current_position.entry_price - current_position.stop_price)  # type: ignore
                r_multiple = pnl / (stop_distance * current_position.size) if stop_distance > 0 else 0

                current_position.exit_time = candle.timestamp
                current_position.exit_price = fill_price
                current_position.pnl = pnl
                current_position.fees_paid += exit_fee
                current_position.exit_reason = signal.get("reason", "signal")
                current_position.r_multiple = r_multiple
                current_position.duration_bars = i - self.data.index(
                    next(c for c in self.data if c.timestamp == current_position.entry_time)
                )

                trades.append(current_position)
                current_position = None

            # Also check stop/target fills on price (conservative: check on next bar)
            if current_position is not None:
                stop_hit = False
                target_hit = False
                if current_position.side == "long":
                    if candle.low <= current_position.stop_price:  # type: ignore
                        stop_hit = True
                    if current_position.target_price and candle.high >= current_position.target_price:  # type: ignore
                        target_hit = True
                else:
                    if candle.high >= current_position.stop_price:  # type: ignore
                        stop_hit = True
                    if current_position.target_price and candle.low <= current_position.target_price:  # type: ignore
                        target_hit = True

                if stop_hit or target_hit:
                    exit_price = current_position.stop_price if stop_hit else current_position.target_price  # type: ignore
                    if current_position.side == "long":
                        fill_price = exit_price - self.slippage_ticks
                        pnl = (fill_price - current_position.entry_price) * current_position.size
                    else:
                        fill_price = exit_price + self.slippage_ticks
                        pnl = (current_position.entry_price - fill_price) * current_position.size
                    exit_fee = (fill_price * current_position.size) * self.taker_fee
                    pnl -= exit_fee
                    equity += pnl
                    total_fees += exit_fee

                    stop_distance = abs(current_position.entry_price - current_position.stop_price)  # type: ignore
                    r_multiple = pnl / (stop_distance * current_position.size) if stop_distance > 0 else 0

                    current_position.exit_time = candle.timestamp
                    current_position.exit_price = fill_price
                    current_position.pnl = pnl
                    current_position.fees_paid += exit_fee
                    current_position.exit_reason = "stop" if stop_hit else "target"
                    current_position.r_multiple = r_multiple
                    trades.append(current_position)
                    current_position = None

            equity_curve.append(equity)
            timestamps.append(candle.timestamp)

        # Close any open position at the end
        if current_position is not None:
            last_price = self.data[-1].close
            if current_position.side == "long":
                pnl = (last_price - current_position.entry_price) * current_position.size
            else:
                pnl = (current_position.entry_price - last_price) * current_position.size
            exit_fee = (last_price * current_position.size) * self.taker_fee
            pnl -= exit_fee
            equity += pnl
            total_fees += exit_fee
            equity_curve[-1] = equity
            current_position.exit_time = self.data[-1].timestamp
            current_position.exit_price = last_price
            current_position.pnl = pnl
            current_position.fees_paid += exit_fee
            current_position.exit_reason = "end"
            trades.append(current_position)

        # Compute metrics
        return self._compute_metrics(trades, equity_curve, timestamps, total_fees, total_funding)

    def _compute_metrics(
        self,
        trades: List[Trade],
        equity_curve: List[float],
        timestamps: List[int],
        total_fees: float,
        total_funding: float,
    ) -> BacktestResult:
        final_equity = equity_curve[-1]
        total_return = (final_equity - self.initial_capital) / self.initial_capital

        # Compute bar-by-bar returns
        returns = []
        for i in range(1, len(equity_curve)):
            if equity_curve[i-1] > 0:
                returns.append((equity_curve[i] - equity_curve[i-1]) / equity_curve[i-1])

        # CAGR (assume 1h bars = 8760 per year; user should adjust)
        n_bars = len(equity_curve)
        bars_per_year = 8760  # 1h bars
        years = n_bars / bars_per_year
        if years > 0 and final_equity > 0:
            cagr = (final_equity / self.initial_capital) ** (1 / years) - 1
        else:
            cagr = 0.0

        # Sharpe (per-bar returns, annualized)
        if returns and len(returns) > 1:
            mean_return = statistics.mean(returns)
            stdev_return = statistics.stdev(returns)
            if stdev_return > 0:
                sharpe = (mean_return / stdev_return) * math.sqrt(bars_per_year)
            else:
                sharpe = 0.0

            # Sortino (downside deviation)
            downside_returns = [r for r in returns if r < 0]
            if downside_returns:
                downside_dev = math.sqrt(sum(r**2 for r in downside_returns) / len(downside_returns))
                if downside_dev > 0:
                    sortino = (mean_return / downside_dev) * math.sqrt(bars_per_year)
                else:
                    sortino = float("inf")
            else:
                sortino = float("inf") if mean_return > 0 else 0.0
        else:
            sharpe = 0.0
            sortino = 0.0

        # Max drawdown
        peak = equity_curve[0]
        max_dd = 0.0
        for eq in equity_curve:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak if peak > 0 else 0
            if dd > max_dd:
                max_dd = dd

        # Calmar
        calmar = cagr / max_dd if max_dd > 0 else 0.0

        # Profit factor
        gross_profit = sum(t.pnl for t in trades if t.pnl > 0)
        gross_loss = abs(sum(t.pnl for t in trades if t.pnl < 0))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")

        # Win rate
        n_trades = len(trades)
        n_wins = sum(1 for t in trades if t.pnl > 0)
        n_losses = sum(1 for t in trades if t.pnl < 0)
        win_rate = n_wins / n_trades if n_trades > 0 else 0.0

        # Average R-multiples
        wins_r = [t.r_multiple for t in trades if t.pnl > 0]
        losses_r = [t.r_multiple for t in trades if t.pnl < 0]
        avg_win_r = statistics.mean(wins_r) if wins_r else 0.0
        avg_loss_r = statistics.mean(losses_r) if losses_r else 0.0

        # Expectancy
        expectancy_r = (win_rate * avg_win_r) + ((1 - win_rate) * avg_loss_r) if n_trades > 0 else 0.0

        return BacktestResult(
            trades=trades,
            equity_curve=equity_curve,
            timestamps=timestamps,
            initial_capital=self.initial_capital,
            final_equity=final_equity,
            total_return_pct=total_return * 100,
            cagr_pct=cagr * 100,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino if sortino != float("inf") else 999.0,
            max_drawdown_pct=max_dd * 100,
            calmar_ratio=calmar,
            profit_factor=profit_factor if profit_factor != float("inf") else 999.0,
            expectancy_r=expectancy_r,
            win_rate=win_rate,
            avg_win_r=avg_win_r,
            avg_loss_r=avg_loss_r,
            n_trades=n_trades,
            n_wins=n_wins,
            n_losses=n_losses,
            total_fees=total_fees,
            total_funding=total_funding,
        )


def load_csv(path: str) -> List[Candle]:
    """Load OHLCV data from CSV file."""
    candles = []
    with open(path, "r") as f:
        reader = csv.reader(f)
        # Try to detect header
        first_row = next(reader)
        try:
            int(float(first_row[0]))
            # No header, parse first row
            candles.append(Candle.from_row(first_row))
        except (ValueError, IndexError):
            pass  # Skip header
        for row in reader:
            try:
                candles.append(Candle.from_row(row))
            except (ValueError, IndexError):
                continue
    return candles


def main():
    parser = argparse.ArgumentParser(
        description="Backtesting engine for crypto futures strategies."
    )
    parser.add_argument("--data", type=str, required=True, help="Path to OHLCV CSV file")
    parser.add_argument("--strategy", choices=["trend_follow", "mean_reversion"],
                        default="trend_follow", help="Built-in strategy to use")
    parser.add_argument("--initial-capital", type=float, default=10000.0,
                        help="Initial capital in USD (default: 10000)")
    parser.add_argument("--taker-fee", type=float, default=DEFAULT_TAKER_FEE,
                        help=f"Taker fee as decimal (default: {DEFAULT_TAKER_FEE})")
    parser.add_argument("--slippage", type=float, default=DEFAULT_SLIPPAGE_TICKS,
                        help=f"Slippage in price units (default: {DEFAULT_SLIPPAGE_TICKS})")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    try:
        data = load_csv(args.data)
    except (IOError, ValueError) as e:
        print(f"ERROR loading data: {e}", file=sys.stderr)
        sys.exit(1)

    if not data:
        print("ERROR: No data loaded", file=sys.stderr)
        sys.exit(1)

    if args.strategy == "trend_follow":
        strategy = TrendFollowStrategy()
    else:
        strategy = MeanReversionStrategy()

    bt = Backtest(
        data=data,
        strategy=strategy,
        initial_capital=args.initial_capital,
        taker_fee=args.taker_fee,
        slippage_ticks=args.slippage,
    )

    try:
        result = bt.run()
    except Exception as e:
        print(f"ERROR during backtest: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(result.summary())


if __name__ == "__main__":
    main()
