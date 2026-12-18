"""AETHER-9 v5.0.0 — Unified Microstructure Scalping Engine (single-file build)

Heritage: synthesizes Dala v3.0 (EPI + segregated funding shield), VRC-Scalp (multi-tier
validity gate, causal clipped markout calibrator, streak re-arm), LCH-OS v3 (Hawkes intensity,
Dirichlet VPIN, StrategyDAG, leverage cap), Ennead v6.1 (5-judge Fovea, Cortex firewall,
Coroner forensics), v3.1 (exit codes 107/108, funding sign fix, quarantine off-by-one fix).

v4.0.1 (adversarial audit fixes): whipsaw-veto permanent lockout, post-only fill lockout at
latency>0 (resting-order acceptance + sweep fill), DirichletVPIN .vpin read purity, degenerate
price guards (paper engine + tick engine), ImmuneSupervisor stuck-position wiring, resting
order cancelled on quarantine HALT.

v4.0.2 (selectivity fix): self-calibrating ensemble z-gate (FoveaEnsemble entry_z) replaces
the raw 0.55 score cutoff that sat at 3.5 sigma. v4.0.3 (maker-fill realism): standard maker
fill branch + cancel-replace on arrival.

v5.0.0 ("resilience & honesty" release — 3-subagent adversarial re-audit, all findings fixed):
  F14 CRITICAL: MicroLiveQuarantineGate halted any WINNING engine (coroner101 share > 0.18 at
      20 trades) while the v2.0 Gatekeeper required >= 0.30 — promotion was mathematically
      unreachable. New single health contract: halt on LOSS share, promote on TP share.
  C1  CRITICAL: simulate_fill could never fill at latency > 0 (post-only pre-check was a
      superset of every fill branch; engine traded only through hand-rolled bypasses).
      simulate_fill is now the single fill authority for ACCEPTED resting orders at ANY latency;
      arrival acceptance/rejection + cancel-replace handled by the engine; four copy-pasted
      fill sites consolidated into _fill_from_resting.
  R2  CRITICAL: firewall.reset_day was never called — the "daily" breaker anchored to initial
      capital forever (2.2 SL losses = permanent silent stop). UTC day rollover wired.
  R7a CRITICAL: no time-based exit existed; an INVALID feed left open positions unmanaged
      forever. Wall-clock max-hold, stale-gap exit, invalid-streak failsafe close at last
      good mid, and immune checks now run BEFORE the INVALID early-return.
  R5: snapshot()/restore() persistence — a HALTED engine can no longer resurrect via restart
      (restore refuses HALTED state without explicit unseal=True).
  R1: funding now accrues on open positions into alpha PnL (sign-correct, interval-scheduled),
      funding-aware entry veto, NaN-funding guard; shield carry accrues on real position
      notional only (was a phantom 10%-of-equity income line).
  R3/M3: on_event error telemetry (counter + last_errors, entries halted on error flood)
      while preserving the never-raise contract; on_event now ALWAYS returns a dict (closed
      records ride under the "closed" key) instead of three different shapes.
  F1: net_ev gross term replaced — the old formula credited up to 65 bps/trade where a
      certain win pays 50 (implied win probability up to 117%). New model: bounded p_hat
      (0.05..0.90), realized-slippage feedback EMA, spread and expected-funding costs.
  F2: entry_z now standardized against its own running MEAN and variance (second moment
      alone collapsed the gate under persistent-mean scores and overshot 1.7x on regime
      shifts).
  R4: spread veto (max_spread_bps) — wide-tape entries destroyed the R:R geometry 2.4:1.
  R8: OptimalStoppingExit trailing stop was dead code — now wired: +1R ratchet to
      breakeven+ (TRAIL_EXIT=110). Whipsaw/timeout/stale/funding Coroner arms are now
      reachable (TIME_STOP=106, RISK_BREACH=108, IMMUNE_EXIT=109, TRAIL_EXIT=110).
  R6: consecutive-loss cooldown (QuarantineManager) wired into the alpha engine.
  F9: SL/TP barriers now trigger on the SLIPPED exit price (realized R:R was 0.45-0.88 vs
      the intended 1.43). Plus: maker/taker asymmetric fees, Hawkes realized dlambda +
      nearest-rank quantile, VPIN pi0 prior actually used, cdf tie-break at 0.5, tail_05
      nearest-rank, SafeAST Pow cap (DoS), calibrator skips INVALID events, benchmark
      submitted no longer double-counts rejections, entry-cooldown / taker-mode adaptive
      execution, markout-driven z-throttle, firewall streak thermostat.

Stdlib only. Python 3.10+. Deterministic torture simulator (fixed seed).
"""
from __future__ import annotations

import argparse
import ast
import json
import math
import pathlib
import random
import statistics
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from enum import Enum, IntEnum
from typing import Any, Callable, Optional

# =====================================================================================
# SECTION 1: CONFIG — enums, events, intents, config dataclasses, JSON persistence
# =====================================================================================


class ValidityTier(Enum):
    TIER_1_FULL_L2 = "TIER_1_FULL_L2"
    TIER_2_L1_TICK = "TIER_2_L1_TICK"
    TIER_3_BAR_PROXY = "TIER_3_BAR_PROXY"
    INVALID = "INVALID"


class ActionType(Enum):
    HOLD = "HOLD"
    ENTER_LONG = "ENTER_LONG"
    ENTER_SHORT = "ENTER_SHORT"
    EXIT = "EXIT"
    HOLD_LONG = "HOLD_LONG"
    HOLD_SHORT = "HOLD_SHORT"


class CoronerCode(Enum):
    PROFIT_TAKE = 101
    STOP_LOSS = 102
    WHIPSAW = 103
    TOXIC_SWEEP = 104
    FUNDING_SPIKE = 105
    TIME_STOP = 106      # v5: max-hold timeout exit (was unlabeled 199)
    STALE_EXIT = 107
    RISK_BREACH = 108    # v5: firewall breaker forced exit (was mislabeled 103/199)
    IMMUNE_EXIT = 109    # v5: stuck-position / corrupt-feed forced liquidation
    TRAIL_EXIT = 110     # v5: +1R breakeven ratchet exit (dead code in v4)
    UNKNOWN = 199


class ExitCode(IntEnum):
    NONE = 0
    TP = 101
    SL = 102
    TIMEOUT = 103
    RISK_HALT = 104
    MANUAL = 105
    QUARANTINE_EXIT = 106
    CARRY_CHURN = 107
    STALE_EXIT = 108


@dataclass
class MarketEvent:
    ts_ms: int
    price: float
    bid: float = 0.0
    ask: float = 0.0
    bid_vol: float = 0.0
    ask_vol: float = 0.0
    volume: float = 0.0
    bid_depth: tuple = ()
    ask_depth: tuple = ()
    cvd_rev: bool = False
    obi_rev: bool = False
    absorb: bool = False
    funding_bps: float = 0.0
    sigma_rv: float = 0.001
    is_bar: bool = False
    bar_horizon_events: int = 0

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2 if self.bid > 0 and self.ask > 0 else self.price


@dataclass
class OrderIntent:
    side: int
    qty: float
    price: float
    stop_dist: float
    tp_R: float = 1.0
    sl_R: float = 1.0
    action: ActionType = ActionType.ENTER_LONG
    tier: ValidityTier = ValidityTier.TIER_1_FULL_L2
    epi: float = 0.0
    adverse_bps: float = 0.0


@dataclass
class FillReport:
    side: int
    qty: float
    price: float
    is_maker: bool = True
    slippage_bps: float = 0.0
    ts_ms: int = 0


@dataclass
class TradeForensicRecord:
    entry_price: float
    exit_price: float
    side: int
    qty: float
    pnl_bps: float
    pnl_R: float
    code: int
    duration_events: int = 0
    max_adverse_bps: float = 0.0
    whipsaw: bool = False


@dataclass
class EngineConfig:
    # layer-1 microstructure fields
    capital: float = 10000.0
    fee_bps: float = 4.0
    slippage_bps: float = 2.0
    sl_bps: float = 35.0
    tp_bps: float = 50.0
    max_hard_lev: float = 3.0
    mmr: float = 0.005
    liq_mult: float = 3.0
    horizon_events: int = 12
    min_trades_live: int = 500
    daily_loss_limit: float = 0.0135
    max_dd_halt: float = 0.045
    rho_max: float = 0.19
    r_base: float = 0.0045
    r_max: float = 0.0085
    house_share: float = 0.30
    # v4.0.2 selectivity: self-calibrating ensemble z-gate (v1.0.0 heritage min_abs_z lineage)
    entry_z_threshold: float = 1.75
    # v5.0.0 resilience & honesty knobs -------------------------------------------------
    max_hold_ms: int = 300_000          # wall-clock max hold (was: none — 500-event stuck guard only)
    stale_gap_ms: int = 30_000           # valid-feed inter-event gap while holding -> STALE_EXIT
    invalid_streak_limit: int = 50      # consecutive INVALID events while holding -> failsafe close
    funding_interval_ms: int = 28_800_000   # venue funding interval (8h; 1h venues -> 3_600_000)
    funding_veto_bps: float = 25.0      # expected adverse funding above this vetoes the entry
    max_spread_bps: float = 5.0         # entry veto when the tape is wider than this
    max_event_errors: int = 200         # on_event exception flood -> entries halted (fail-closed)
    maker_entry: bool = True            # resting entries pay maker fee on the entry leg
    # v3.1 layer-2 additions
    quarantine_window: int = 3
    quarantine_cooldown_seconds: float = 120.0
    stale_tick_seconds: float = 15.0
    carry_churn_seconds: float = 90.0
    max_hold_seconds: float = 180.0
    entry_imbalance: float = 0.65
    dry_run: bool = True
    take_profit_bps: float = 12.0
    stop_loss_bps: float = 8.0
    max_position_notional: float = 10000.0
    maker_fee_bps: float = 2.0
    taker_fee_bps: float = 5.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "EngineConfig":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class TortureSimConfig:
    base_latency_ms: int = 65
    min_latency_ms: int = 45
    max_latency_ms: int = 120
    seed: int = 7
    queue_ahead: float = 500.0


@dataclass
class MicroLiveGateConfig:
    quarantine_trades: int = 500
    beta_tolerance: float = 0.35
    # v5 (F14): ONE health contract shared by both live gates — a healthy scalper takes
    # profits at least `coroner101_min_ratio` of the time and loses at most
    # `max_coroner101_ratio` of the time (a TP share near 1.0 means SL/management never
    # works — treated as suspicious, not as success).
    coroner101_min_ratio: float = 0.25
    max_coroner101_ratio: float = 0.95


def load_config(path) -> EngineConfig:
    return EngineConfig.from_dict(json.loads(pathlib.Path(path).read_text(encoding="utf-8")))


def save_config(cfg: EngineConfig, path) -> None:
    pathlib.Path(path).write_text(json.dumps(cfg.to_dict(), indent=2), encoding="utf-8")


def load_json(path) -> dict:
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def save_json(obj: Any, path) -> None:
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(path).write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")


# =====================================================================================
# SECTION 2: DAG — SafeASTCompiler + StrategyDAG (topological, cycle/missing-dep errors)
# =====================================================================================

_ALLOWED = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.Constant,
    ast.Name, ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.And, ast.Or, ast.Not, ast.Eq, ast.NotEq, ast.Lt,
    ast.LtE, ast.Gt, ast.GtE, ast.BitAnd, ast.BitOr,
}
_FUNCS = {
    "abs": abs, "min": min, "max": max, "sqrt": math.sqrt,
    "clip": lambda x, a, b: max(a, min(b, x)),
}


class SafeASTCompiler:
    """Allowlisted expression compiler. Blocks imports, attributes, subscripts,
    dunder names, non-numeric constants and any call outside the safe function set."""

    def __init__(self) -> None:
        self._cache: dict = {}

    def compile(self, expr: str) -> ast.Expression:
        if expr in self._cache:
            return self._cache[expr]
        tree = ast.parse(expr, mode="eval")
        for n in ast.walk(tree):
            if type(n) not in _ALLOWED and not (
                isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS
            ):
                raise ValueError(f"Forbidden AST node: {type(n).__name__}")
            if isinstance(n, ast.Name) and n.id.startswith("_"):
                raise ValueError("Forbidden name")
            if isinstance(n, ast.Attribute):
                raise ValueError("Forbidden attribute")
            if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float, bool)):
                raise ValueError("Forbidden constant")
            # v5 (DoS cap): reject constant exponents beyond +/-64 up front (x**x**x chains
            # and 10.0**10**10 style CPU/memory bombs are compile-time blocked).
            if (isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow)
                    and isinstance(n.right, ast.Constant)
                    and isinstance(n.right.value, (int, float))
                    and not isinstance(n.right.value, bool)
                    and abs(n.right.value) > 64):
                raise ValueError("Pow exponent capped at |b| <= 64")
        self._cache[expr] = tree
        return tree

    def evaluate(self, expr: str, ctx: dict) -> Any:
        tree = self.compile(expr)
        return self._eval(tree.body, ctx)

    def _eval(self, n: ast.AST, ctx: dict) -> Any:
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            if n.id in ctx:
                return ctx[n.id]
            if n.id in _FUNCS:
                return _FUNCS[n.id]
            if n.id == "True":
                return True
            if n.id == "False":
                return False
            raise NameError(n.id)
        if isinstance(n, ast.BinOp):
            a = self._eval(n.left, ctx)
            b = self._eval(n.right, ctx)
            if isinstance(n.op, ast.Pow) and (abs(b) > 64 or abs(a) > 1e12):
                raise ValueError("Pow operand out of capped range")   # v5 DoS cap (runtime leg)
            return {
                ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b,
                ast.Div: a / b if b != 0 else 0.0,
                ast.Mod: a % b if b != 0 else 0.0,
                ast.Pow: a ** b, ast.BitAnd: a & b, ast.BitOr: a | b,
            }[type(n.op)]
        if isinstance(n, ast.UnaryOp):
            if isinstance(n.op, ast.USub):
                return -self._eval(n.operand, ctx)
            if isinstance(n.op, ast.UAdd):
                return +self._eval(n.operand, ctx)
            return not self._eval(n.operand, ctx)
        if isinstance(n, ast.BoolOp):
            if isinstance(n.op, ast.And):
                return all(bool(self._eval(v, ctx)) for v in n.values)
            return any(bool(self._eval(v, ctx)) for v in n.values)
        if isinstance(n, ast.Compare):
            cur = self._eval(n.left, ctx)
            for op, comp in zip(n.ops, n.comparators):
                v = self._eval(comp, ctx)
                ok = {
                    ast.Eq: cur == v, ast.NotEq: cur != v, ast.Lt: cur < v,
                    ast.LtE: cur <= v, ast.Gt: cur > v, ast.GtE: cur >= v,
                }[type(op)]
                if not ok:
                    return False
                cur = v
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS:
            return _FUNCS[n.func.id](*[self._eval(a, ctx) for a in n.args])
        raise ValueError(f"Forbidden node {type(n).__name__}")


class StrategyDAG:
    """Deterministic topological strategy graph with per-node latency tracking."""

    def __init__(self, compiler: Optional[SafeASTCompiler] = None) -> None:
        self.compiler = compiler or SafeASTCompiler()
        self.nodes: dict = {}
        self.latency_ns: dict = {}
        self.last_values: dict = {}

    def add(self, name: str, expr: str, deps=None) -> None:
        self.compiler.compile(expr)
        self.nodes[name] = (expr, list(deps or []))

    def _order(self):
        for n, (_, deps) in self.nodes.items():
            for d in deps:
                if d not in self.nodes:
                    raise KeyError(f"Missing dependency {d} for {n}")
        visited = set()
        temp = set()
        out = []

        def visit(v: str) -> None:
            if v in temp:
                raise ValueError(f"Cycle detected at {v}")
            if v in visited:
                return
            temp.add(v)
            for d in self.nodes[v][1]:
                visit(d)
            temp.remove(v)
            visited.add(v)
            out.append(v)

        for v in list(self.nodes):
            visit(v)
        return out

    def execute(self, ctx=None) -> dict:
        vals = dict(ctx or {})
        for name in self._order():
            t0 = time.perf_counter_ns()
            vals[name] = self.compiler.evaluate(self.nodes[name][0], vals)
            self.latency_ns[name] = time.perf_counter_ns() - t0
        self.last_values = vals
        return vals


# =====================================================================================
# SECTION 3: VALIDITY — multi-tier adaptive data-quality gate
# =====================================================================================


class AdaptiveValidityGate:
    def __init__(self, stale_ms: int = 750, min_volume: float = 0.0) -> None:
        self.stale_ms = stale_ms
        self.min_volume = min_volume
        self.last_ts: Optional[int] = None

    def check(self, ev: MarketEvent, now_ms: Optional[int] = None) -> ValidityTier:
        prices = [ev.price, ev.bid, ev.ask]
        if ev.is_bar:
            if any((not math.isfinite(p)) or p <= 0 for p in [ev.price]):
                return ValidityTier.INVALID
            if ev.volume < self.min_volume:
                return ValidityTier.INVALID
            return ValidityTier.TIER_3_BAR_PROXY
        if any((not math.isfinite(p)) or p <= 0 for p in prices):
            return ValidityTier.INVALID
        now = ev.ts_ms if now_ms is None else now_ms
        if now - ev.ts_ms > self.stale_ms:
            return ValidityTier.INVALID
        if ev.bid > ev.ask:
            return ValidityTier.INVALID
        if ev.volume < self.min_volume and ev.bid_vol <= 0 and ev.ask_vol <= 0:
            return ValidityTier.INVALID
        if ev.bid_depth or ev.ask_depth:
            return ValidityTier.TIER_1_FULL_L2
        return ValidityTier.TIER_2_L1_TICK


# =====================================================================================
# SECTION 4: MICROSTRUCTURE — causal estimators, bars, Hawkes, VPIN, microprice
# =====================================================================================


class CausalEWMA:
    """EWMA where the innovation delta is computed BEFORE the mean update."""

    def __init__(self, alpha: float = 0.1) -> None:
        self.alpha = alpha
        self.mean: Optional[float] = None
        self.var: float = 0.0
        self.last_delta: float = 0.0

    def update(self, x: float) -> float:
        if self.mean is None:
            self.mean = x
            self.last_delta = 0.0
            return x
        delta = x - self.mean                      # innovation first (causal)
        self.last_delta = delta
        self.var = (1 - self.alpha) * (self.var + self.alpha * delta * delta)
        self.mean = self.mean + self.alpha * delta  # then mean update
        return self.mean

    @property
    def std(self) -> float:
        return math.sqrt(max(self.var, 0.0))


class DynamicVolumeBucketSizer:
    def __init__(self, window: int = 180) -> None:
        self.window = window
        self._vols: deque = deque(maxlen=window)
        self.bucket_size: float = 1000.0

    def update(self, vol: float) -> float:
        self._vols.append(max(0.0, vol))
        total = sum(self._vols)
        if total > 0:
            self.bucket_size = max(1e-6, total / 50.0)
            self.bucket_size = min(self.bucket_size, total)
        return self.bucket_size


class DollarBarAggregator:
    def __init__(self, target_dollar: float = 1_000_000.0) -> None:
        self.target_dollar = target_dollar
        self.accum: float = 0.0
        self.bars: int = 0

    def update(self, ev: MarketEvent):
        self.accum += ev.price * max(ev.volume, 0.0)
        if self.accum >= self.target_dollar:
            self.accum = 0.0
            self.bars += 1
            return ev.price
        return None


class HawkesLiquidityTracker:
    def __init__(self, mu: float = 0.1, alpha: float = 0.4, beta: float = 1.0, window: int = 200) -> None:
        self.mu = mu
        self.alpha = alpha
        self.beta = beta
        self.R = 0.0
        self.lamb = mu
        self.last_ts: Optional[float] = None
        self.hist: deque = deque(maxlen=window)
        self.dlambda: float = 0.0
        self.exhausted: bool = False

    def update(self, ts_ms: float, w: float, cvd_rev: bool = False,
               obi_rev: bool = False, absorb: bool = False) -> float:
        t = ts_ms / 1000.0
        dt = 0.0 if self.last_ts is None else max(0.0, t - self.last_ts)
        self.last_ts = t
        w = max(0.0, min(float(w), 5000.0))            # v5: clip jumps (single 5k print
        prev_lamb = self.lamb                           # could push lambda to 2e3)
        self.R = math.exp(-self.beta * dt) * self.R + self.alpha * w
        self.lamb = self.mu + self.R
        # v5 (F4): dlambda is the REALIZED increment, not the analytic derivative
        # -beta*R (which is negative 100% of the time whenever R>0 — a vacuous test).
        self.dlambda = self.lamb - prev_lamb
        self.hist.append(self.lamb)
        conf = sum([bool(cvd_rev), bool(obi_rev), bool(absorb)])
        self.exhausted = (self.lamb >= self.quantile() and self.dlambda < 0 and conf >= 2)
        return self.lamb

    def quantile(self, q: float = 0.8) -> float:
        if not self.hist:
            return float("inf")
        s = sorted(self.hist)
        # v5 (F4): nearest-rank index (int(q*n) was one rank above nearest-rank)
        k = min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))
        return s[k]

    def state_hazard(self, q_ratio: float, vpin_cdf: float) -> dict:
        """Queue-state fill hazard and adverse drift (DeLise 2024 style)."""
        q = max(0.0, float(q_ratio))
        v = max(0.0, min(1.0, float(vpin_cdf)))
        fill_hazard = (1.0 / (1.0 + q)) * (1.0 - 0.5 * v)
        adverse = -12.0 * v * (0.5 + 0.5 * min(q, 3.0) / 3.0)
        return {"fill_hazard": fill_hazard, "adverse_drift_bps": adverse}


def queue_ratio(queue_ahead: float, top_qty: float) -> float:
    return max(0.0, float(queue_ahead)) / max(float(top_qty), 1e-9)


class DirichletVPINTracker:
    """Bayesian VPIN: never zero on the first (partial) bucket thanks to the m0 prior."""

    def __init__(self, bucket_size: float = 1000.0, m0: float = 3.0, pi0: float = 0.50) -> None:
        self.bucket_size = max(bucket_size, 1e-9)
        self.m0 = m0
        self.pi0 = pi0
        self.buy_vol = 0.0
        self.sell_vol = 0.0
        self.completed_imbalance = 0.0
        self.completed_vol = 0.0
        self.sizer = None  # optional link to DynamicVolumeBucketSizer
        self._hist: deque = deque(maxlen=500)

    def update(self, buy_vol: float, sell_vol: float) -> float:
        self.buy_vol += max(buy_vol, 0.0)
        self.sell_vol += max(sell_vol, 0.0)
        total = self.buy_vol + self.sell_vol
        if total >= self.bucket_size:
            self.completed_imbalance += abs(self.buy_vol - self.sell_vol)
            self.completed_vol += total
            excess = total - self.bucket_size
            frac = excess / total if total else 0
            self.buy_vol *= frac
            self.sell_vol *= frac
        active_imb = abs(self.buy_vol - self.sell_vol)
        active_vol = self.buy_vol + self.sell_vol
        # v5 (F5): the Dirichlet prior now uses pi0 — prior mean (num + m0*pi0)/(den + m0).
        # Before, pi0 was stored but never used, so the prior pulled toward 0 (non-toxic)
        # instead of toward pi0.
        num = self.completed_imbalance + active_imb + self.m0 * self.pi0
        den = self.completed_vol + active_vol + self.m0
        vpin = num / den if den > 0 else 0.0
        vpin = min(max(vpin, 0.0), 1.0)
        self._hist.append(vpin)
        return vpin

    @property
    def vpin(self) -> float:
        # Pure read (v4.0.1 fix): must NOT call update() — a read that rolled the
        # active bucket or appended to _hist would corrupt vpin_cdf_toxicity and
        # bucket accounting that the trading loop depends on.
        active_imb = abs(self.buy_vol - self.sell_vol)
        active_vol = self.buy_vol + self.sell_vol
        num = self.completed_imbalance + active_imb + self.m0 * self.pi0   # v5: pi0 prior
        den = self.completed_vol + active_vol + self.m0
        vpin = num / den if den > 0 else 0.0
        return min(max(vpin, 0.0), 1.0)

    @property
    def current_bucket_vol(self) -> float:
        return self.buy_vol + self.sell_vol

    @property
    def vpin_cdf_toxicity(self) -> float:
        if not self._hist:
            return 0.0
        cur = self._hist[-1]
        # v5 (F5): mid-rank CDF — a CONSTANT vpin now reads 0.5 (median), not 1.0
        # (maximum toxicity). The old >-comparison made perfectly calm balanced flow
        # look maximally toxic.
        below = sum(1 for v in self._hist if v < cur)
        equal = sum(1 for v in self._hist if v == cur)
        return (below + 0.5 * equal) / len(self._hist)


class QueueMicroprice:
    @staticmethod
    def microprice(ev: MarketEvent) -> float:
        if ev.bid_depth and ev.ask_depth:
            bw = sum(ev.bid_depth)
            aw = sum(ev.ask_depth)
            if bw + aw > 0:
                return (ev.ask * bw + ev.bid * aw) / (bw + aw)
        if ev.bid > 0 and ev.ask > 0:
            bv = max(ev.bid_vol, 0.0)
            av = max(ev.ask_vol, 0.0)
            if bv + av > 0:
                return (ev.ask * bv + ev.bid * av) / (bv + av)
            return (ev.bid + ev.ask) / 2
        return ev.price


# =====================================================================================
# SECTION 5: FOVEA — 5-judge ensemble, tier weights, clipped z-scores, EPI
# =====================================================================================


class FoveaEnsemble:
    WEIGHTS = {
        ValidityTier.TIER_1_FULL_L2: {"imb": 0.30, "xfer": 0.20, "absorb": 0.20, "mom": 0.15, "rev": 0.15},
        ValidityTier.TIER_2_L1_TICK: {"imb": 0.25, "xfer": 0.15, "absorb": 0.20, "mom": 0.20, "rev": 0.20},
        ValidityTier.TIER_3_BAR_PROXY: {"imb": 0.10, "xfer": 0.05, "absorb": 0.15, "mom": 0.35, "rev": 0.35},
        ValidityTier.INVALID: {"imb": 0, "xfer": 0, "absorb": 0, "mom": 0, "rev": 0},
    }

    def __init__(self) -> None:
        self.means = {k: 0.0 for k in self.WEIGHTS[ValidityTier.TIER_1_FULL_L2]}
        self.vars = {k: 1.0 for k in self.means}
        self.prev_price: Optional[float] = None
        self.prev_obi: float = 0.0
        # v5 (F2): track BOTH the running mean and second moment of the ensemble
        # score. Standardizing against the second moment alone (no mean subtraction)
        # collapsed the entry gate under persistent-mean scores (a trending regime
        # dropped the |z|>=threshold rate from ~8% to ~0.3%) and made it 1.7x MORE
        # permissive during the regime-shift transient — exactly the wrong way.
        self._score_mean: float = 0.0
        self._score_m2: float = 0.02

    def _z(self, k: str, x: float) -> float:
        m = self.means[k]
        v = max(self.vars[k], 1e-12)
        z = (x - m) / math.sqrt(v)
        z = max(-3.0, min(3.0, z))
        self.means[k] = 0.95 * m + 0.05 * x
        self.vars[k] = 0.95 * v + 0.05 * (x - m) ** 2
        return z

    def evaluate(self, ev: MarketEvent, tier: ValidityTier,
                 hawkes_exhausted: bool = False, absorption_score: float = 0.0) -> dict:
        obi = 0.0
        if ev.bid_vol + ev.ask_vol > 0:
            obi = (ev.bid_vol - ev.ask_vol) / (ev.bid_vol + ev.ask_vol)
        elif ev.bid_depth and ev.ask_depth:
            obi = (sum(ev.bid_depth) - sum(ev.ask_depth)) / max(sum(ev.bid_depth) + sum(ev.ask_depth), 1e-12)
        mom = 0.0
        if self.prev_price:
            mom = (ev.price - self.prev_price) / max(self.prev_price, 1e-9) * 1000
        self.prev_price = ev.price
        raw = {
            "imb": obi,
            "xfer": obi - self.prev_obi,
            "absorb": absorption_score,
            "mom": mom,
            "rev": -mom if hawkes_exhausted else 0.0,
        }
        self.prev_obi = obi
        z = {k: self._z(k, v) for k, v in raw.items()}
        w = self.WEIGHTS[tier]
        score = sum(w[k] * z[k] for k in z) / 3.0
        # Self-calibrating ensemble z (v1.0.0 heritage): standardize the score against
        # its own running mean and variance (v5: mean added — see __init__ note) so
        # |entry_z| >= threshold is a true sigma-event count regardless of the
        # underlying data scale or a persistent drift in the score level.
        self._score_mean = 0.95 * self._score_mean + 0.05 * score
        self._score_m2 = 0.95 * self._score_m2 + 0.05 * (score * score)
        var_score = max(self._score_m2 - self._score_mean * self._score_mean, 1e-6)
        entry_z = (score - self._score_mean) / math.sqrt(var_score)
        entry_z = max(-4.0, min(4.0, entry_z))
        F = max(-1.0, min(1.0, score))
        A = max(-1.0, min(1.0, absorption_score))
        B = max(-1.0, min(1.0, obi))
        # EPI = clip(0.40*F + 0.35*A + 0.25*B, 0, 1) with F, A, B rescaled to [0, 1]
        epi = max(0.0, min(1.0, 0.40 * ((F + 1) / 2) + 0.35 * ((A + 1) / 2) + 0.25 * ((B + 1) / 2)))
        rev_flag = bool(hawkes_exhausted or ev.cvd_rev or ev.obi_rev)
        return {
            "score": F, "epi": epi, "imb": z["imb"], "xfer": z["xfer"],
            "absorb": z["absorb"], "mom": z["mom"], "rev": z["rev"],
            "reversal": float(rev_flag), "entry_z": entry_z,
        }


# =====================================================================================
# SECTION 6: CALIBRATION — causal markout calibrator with clipping + Bayesian shrinkage
# =====================================================================================


class CausalMarkoutCalibrator:
    def __init__(self, horizon: int = 12, sl_bps: float = 35.0, tp_bps: float = 50.0,
                 prior_strength: float = 20.0) -> None:
        self.H = horizon
        self.sl_bps = sl_bps
        self.tp_bps = tp_bps
        self.prior_strength = prior_strength
        self._pending: deque = deque()
        self.outcomes: deque = deque(maxlen=5000)
        self.preds: deque = deque(maxlen=5000)
        self.beta: float = 1.0
        self.tail_05_bps: float = -sl_bps
        self.cv_cal: float = 0.5
        self.n: int = 0

    def record_entry(self, idx: int, entry_price: float, side: int, pred_bps: float) -> None:
        self._pending.append((idx + self.H, entry_price, int(side), float(pred_bps)))

    def on_event(self, ev: MarketEvent, idx: int) -> int:
        matured = 0
        while self._pending and self._pending[0][0] <= idx:  # matures ONLY at idx >= entry_idx + H
            _, entry, side, pred = self._pending.popleft()
            if entry <= 0:
                continue
            realized = side * (ev.price - entry) / entry * 10000.0
            realized = max(-self.sl_bps, min(self.tp_bps, realized))
            self.outcomes.append(realized)
            self.preds.append(pred)
            matured += 1
        self._recompute()
        return matured

    def _recompute(self) -> None:
        self.n = len(self.outcomes)
        if self.n == 0:
            self.beta = 1.0
            self.cv_cal = 0.5
            return
        xs = list(self.preds)
        ys = list(self.outcomes)
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = sum((x - mx) ** 2 for x in xs)
        raw = num / den if den > 1e-12 else 1.0
        w = self.n / (self.n + self.prior_strength)
        self.beta = w * raw + (1 - w) * 1.0  # Bayesian shrink toward 1.0
        resid = [y - self.beta * x for x, y in zip(xs, ys)]
        sd = statistics.pstdev(resid) if len(resid) > 1 else 0.0
        scale = max(abs(my), 1.0)
        self.cv_cal = sd / scale if scale else 0.5
        s = sorted(ys)
        # v5 (F6): nearest-rank index (int(0.05*n) picked the (k+1)-th smallest,
        # understating the tail — e.g. the 9.5th percentile at n=20).
        k = min(len(s) - 1, max(0, math.ceil(0.05 * len(s)) - 1))
        self.tail_05_bps = s[k]

    def apply_tier_penalty(self, tier: ValidityTier) -> float:
        return self.cv_cal + (0.15 if tier == ValidityTier.TIER_3_BAR_PROXY else 0.0)

    def expected_net_ev(self, ev_bps: float, adverse_bps: Optional[float] = None,
                        fee_bps: float = 4.0, slippage_bps: float = 2.0) -> float:
        """v5 (F12): ONE convention, shared with the engine entry gate:
        net = gross_move - adverse-tail - fees - slippage (fees once, slippage once —
        the old body subtracted fee_bps once but slippage TWICE while the engine's
        inline formula subtracted fees twice and slippage once: two different EV
        formulas in one file, one of them dead)."""
        adv = abs(min(0.0, self.tail_05_bps)) if adverse_bps is None else abs(float(adverse_bps))
        return float(ev_bps) - adv - float(fee_bps) - float(slippage_bps)


# =====================================================================================
# SECTION 7: RISK & CORTEX — firewall, leverage cap, segregated funding shield
# =====================================================================================


@dataclass
class FirewallDecision:
    allowed: bool
    reason: str
    qty: float = 0.0
    lev: float = 1.0
    risk_frac: float = 0.0
    rho: float = 0.0
    net_ev_bps: float = 0.0


class SynchronousCortexFirewall:
    def __init__(self, cfg: Optional[EngineConfig] = None) -> None:
        self.cfg = cfg or EngineConfig()
        self.start_equity = self.cfg.capital
        self.peak_equity = self.start_equity
        self.day_start_equity = self.start_equity
        self.streak_start_equity = self.start_equity
        self.streak_level: float = 1.0
        self.portfolio_corr: float = 0.0

    def reset_day(self, equity: float) -> None:
        self.day_start_equity = equity

    def on_trade_close(self, pnl: float, equity: float) -> None:
        self.peak_equity = max(self.peak_equity, equity)
        if pnl >= 0:
            if equity >= self.streak_start_equity * 1.005:
                self.streak_level = min(1.0, self.streak_level + 0.1)
        else:
            # v5 (F8): the streak thermostat actually de-risks on losses now —
            # before, streak_level started at 1.0 and could only move UP toward a
            # min(1.0, ...) cap of itself, i.e. it was a dead staircase that never
            # reduced risk after losses.
            self.streak_level = max(0.25, self.streak_level - 0.15)
            if equity < self.streak_start_equity * 0.5:
                self.streak_start_equity = equity  # re-arm anchor after deep streak loss

    def check(self, intent: OrderIntent, equity: float, unit_cost_bps: float,
              portfolio_corr: Optional[float] = None, open_depth: float = 1e9,
              net_ev_bps: Optional[float] = None) -> FirewallDecision:
        cfg = self.cfg
        side = intent.side
        price = intent.price
        stop_dist = max(intent.stop_dist, 1e-12)
        rho = unit_cost_bps / max(stop_dist / price * 10000, 1e-9) if price > 0 else 999.0
        ev = float(net_ev_bps if net_ev_bps is not None else intent.adverse_bps)
        if rho > cfg.rho_max:
            return FirewallDecision(False, "rho_veto", rho=rho, net_ev_bps=ev)
        if ev <= 0:
            return FirewallDecision(False, "negative_ev", rho=rho, net_ev_bps=ev)
        if equity <= self.day_start_equity * (1 - cfg.daily_loss_limit):
            return FirewallDecision(False, "daily_loss_breaker", rho=rho, net_ev_bps=ev)
        peak = max(self.peak_equity, equity)
        if peak > 0 and (peak - equity) / peak >= cfg.max_dd_halt:
            return FirewallDecision(False, "max_dd_halt", rho=rho, net_ev_bps=ev)
        corr = self.portfolio_corr if portfolio_corr is None else portfolio_corr
        aligned_corr = max(0.0, side * corr)          # SYMMETRIC correlation scaling
        corr_scale = 1.0 - 0.5 * min(aligned_corr, 1.0)
        profit_frac = max(0.0, (equity - self.streak_start_equity) / max(self.streak_start_equity, 1e-9))
        risk = cfg.r_base + cfg.house_share * cfg.r_max * min(profit_frac, 1.0) * self.streak_level
        risk = min(risk, cfg.r_max)                   # house-money capped at r_max
        risk *= corr_scale
        risk_dollars = equity * risk
        qty_r = risk_dollars / stop_dist if stop_dist > 0 else 0.0
        lev_cap = min(cfg.max_hard_lev, 1.0 / (cfg.liq_mult * (stop_dist / price) + cfg.mmr)) if price > 0 else cfg.max_hard_lev
        qty_lev = equity * lev_cap / price if price > 0 else 0.0
        qty = intent.qty if intent.qty > 0 else qty_r
        qty = min(qty, qty_r if qty_r > 0 else qty, qty_lev)
        depth_cap = open_depth * 0.10
        qty = min(qty, depth_cap) if depth_cap > 0 else qty
        if qty <= 0:
            return FirewallDecision(False, "zero_qty", rho=rho, net_ev_bps=ev)
        return FirewallDecision(True, "ok", qty=qty, lev=qty * price / max(equity, 1e-9),
                                risk_frac=risk, rho=rho, net_ev_bps=ev)


class SegregatedFundingShield:
    """Carry harvester with hysteresis + dwell; PnL strictly segregated from alpha."""

    def __init__(self, hysteresis_bps: float = 2.0, dwell_events: int = 5,
                 fee_hurdle_bps: float = 1.0) -> None:
        self.hyst = hysteresis_bps
        self.dwell = dwell_events
        self.fee = fee_hurdle_bps
        self.active: bool = False
        self._dwell_count: int = 0
        self.carry_pnl: float = 0.0
        self.alpha_pnl: float = 0.0

    def update(self, funding_bps: float, notional: float) -> bool:
        if not self.active:
            if funding_bps > self.hyst + self.fee:
                self._dwell_count += 1
            else:
                self._dwell_count = 0
            if self._dwell_count >= self.dwell:
                self.active = True
                self._dwell_count = 0
        else:
            if funding_bps <= self.hyst:
                self._dwell_count += 1
            else:
                self._dwell_count = 0
            if self._dwell_count >= self.dwell:
                self.active = False
                self._dwell_count = 0
        if self.active:
            self.carry_pnl += notional * funding_bps / 10000.0
        return self.active


# =====================================================================================
# SECTION 8: EXECUTION & FORENSICS — maker quotes, optimal stopping, coroner, immune,
#            micro-live gates (v2.0 gatekeeper + v3.0 quarantine gate)
# =====================================================================================


class MakerQuoteCalculator:
    def __init__(self, kappa_tox: float = 1.0, gamma_inv: float = 0.5, ttl_events: int = 20) -> None:
        self.kappa_tox = kappa_tox
        self.gamma_inv = gamma_inv
        self.ttl = ttl_events

    def quote(self, mid: float, sigma_rv: float, vpin: float, epi: float,
              inv_norm: float, side: int) -> float:
        skew = mid * sigma_rv * (self.kappa_tox * vpin * (0.5 + epi) + self.gamma_inv * abs(inv_norm))
        return mid - side * skew

    def should_cancel(self, mid_now: float, quote_price: float, stop_dist: float,
                      age_events: int) -> bool:
        return age_events >= self.ttl or abs(mid_now - quote_price) > 0.35 * stop_dist

    def optimal_cancel(self, q_ratio: float, vpin_cdf: float, imbalance_against: float,
                       age_events: int = 0) -> bool:
        if age_events >= self.ttl:
            return True
        if q_ratio >= 1.5 and vpin_cdf >= 0.75 and imbalance_against > 0:
            return True
        if q_ratio >= 2.5 and vpin_cdf >= 0.6 and imbalance_against > 0.2:
            return True
        if q_ratio >= 3.0 and vpin_cdf >= 0.5:
            return True
        return False

    def adverse_drift_bps(self, q_ratio: float, vpin_cdf: float) -> float:
        return -12.0 * max(0.0, min(vpin_cdf, 1.0)) * (0.5 + 0.5 * max(0.0, min(q_ratio, 3.0)) / 3.0)


class OptimalStoppingExit:
    def should_exit(self, pnl_R: float, tp_R: float, mu_hat: float,
                    c_hold: float, eta: float, var_hat: float) -> bool:
        return pnl_R >= tp_R and mu_hat <= c_hold + 0.5 * eta * var_hat

    def trailing_stop(self, entry: float, side: int, best_price: float, initial_r: float) -> float:
        profit_R = side * (best_price - entry) / max(initial_r, 1e-12)
        if profit_R >= 1.0:
            return entry + side * 0.05 * initial_r  # +1R ratchet to breakeven+
        return entry - side * initial_r


class CoronerForensics:
    _CAUSE_CODES = {
        "timeout": 106, "breach": 108, "stuck": 109, "trail": 110,
        "stale": 107, "funding": 105,
    }

    def classify(self, rec: TradeForensicRecord, toxic: bool = False,
                 funding_spike: bool = False, stale: bool = False,
                 cause: str = "") -> int:
        """v5: cause-driven classification takes precedence. Exit CAUSE is the
        ground truth for why the trade died — the old shape-only heuristics
        mislabeled breaker force-closes as WHIPSAW (103), which then falsely armed
        the whipsaw entry veto."""
        if cause in self._CAUSE_CODES:
            return self._CAUSE_CODES[cause]
        if rec.whipsaw:
            return 103
        if toxic:
            return 104
        if funding_spike:
            return 105
        if stale:
            return 107
        if rec.pnl_R >= 0.99:
            return 101
        if rec.pnl_R <= -0.99:
            return 102
        return 199

    def whipsaw_veto(self, recent: list) -> bool:
        return sum(1 for r in recent[-5:] if r.code == 103) >= 2


class ImmuneSupervisor:
    def __init__(self, max_stuck_events: int = 500) -> None:
        self.max_stuck = max_stuck_events
        self.silence_events: int = 0

    def check(self, values: list, position_events: int = 0, has_position: bool = False) -> bool:
        if any((not math.isfinite(v)) for v in values):
            return False
        if has_position and position_events >= self.max_stuck:
            return False
        return True

    def silence_patrol(self, events_since_trade: int, threshold: int = 10000) -> bool:
        return events_since_trade < threshold


class _CallableFloat(float):
    """Float that can also be called — lets a metric work as property AND method."""
    def __call__(self) -> float:
        return float(self)


class MicroLiveGatekeeper:
    def __init__(self, quarantine: int = 500, beta_tol: float = 0.35) -> None:
        self.quarantine = quarantine
        self.beta_tol = beta_tol
        self.trades: int = 0
        self.beta: float = 1.0
        self.c101: int = 0

    def record(self, code: int, beta: float) -> None:
        self.trades += 1
        self.beta = beta
        if code == 101:
            self.c101 += 1

    def is_live_ready(self) -> bool:
        if self.trades < self.quarantine:
            return False
        ratio = self.c101 / max(self.trades, 1)
        return abs(self.beta - 1.0) <= self.beta_tol and 0.30 <= ratio <= 1.0

    @property
    def coroner101_ratio(self) -> float:
        return _CallableFloat(self.c101 / max(self.trades, 1))


class QuarantineStateEnum(str, Enum):
    QUARANTINE_MICRO = "QUARANTINE_MICRO"
    PROMOTED_LIVE = "PROMOTED_LIVE"
    HALTED_FAIL = "HALTED_FAIL"
    # aliases (contract phrasing: LIVE / HALTED)
    LIVE = "PROMOTED_LIVE"
    HALTED = "HALTED_FAIL"


class MicroLiveQuarantineGate:
    """Enforced 500-trade micro-live gate — v5 (F14) health contract.

    v4 and earlier inherited contradictory semantics from two ancestor engines: this
    gate hard-halted when the take-profit share (code 101) exceeded 0.18 at 20 trades,
    while the v2.0 MicroLiveGatekeeper simultaneously required that share to be >= 0.30
    to promote. Intersection: EMPTY. A winning scalper was permanently halted at trade
    #20 (4/15 shipped benchmark cells died exactly there) and promotion to LIVE was
    mathematically unreachable (share<=0.18 forces mean markout drift <= -27.7 bps/trade
    under the 50/35 bps geometry, which itself fails the promotion clause).

    v5 single contract (consistent with MicroLiveGatekeeper):
      - LOSS share = (102 SL + 103 whipsaw + 104 toxic) / trades.
        Hard-halt when loss share > max_loss_share (0.80) at >= 20 trades — an engine
        that loses 4 out of 5 trades is broken, regardless of how it wins.
      - TP share (101) >= min_coroner101_ratio (0.25) is a PROMOTION condition, not a
        halt condition: a healthy scalper must be taking profits.
      - beta bounds, realized rho, drawdown ceiling and mean markout drift conditions
        unchanged (immediate for rho/dd, >=20 trades for beta).
    """

    def __init__(self, quarantine_trades: int = 500, beta_lo: float = 0.70, beta_hi: float = 1.40,
                 min_coroner101_ratio: float = 0.25, max_loss_share: float = 0.80,
                 max_rho_realized: float = 0.19,
                 max_drawdown_ceiling: float = 0.045) -> None:
        self.quarantine_trades = quarantine_trades
        self.beta_lo = beta_lo
        self.beta_hi = beta_hi
        self.min_coroner101_ratio = min_coroner101_ratio
        self.max_loss_share = max_loss_share
        self.max_rho_realized = max_rho_realized
        self.max_drawdown_ceiling = max_drawdown_ceiling
        self.state = QuarantineStateEnum.QUARANTINE_MICRO
        self.trades = 0
        self.coroner101 = 0
        self.loss_codes = 0
        self.beta_cal = 1.0
        self.rho_realized = 0.0
        self.max_drawdown = 0.0
        self.net_markout_drift_bps = 0.0
        self.halt_reason = ""

    @property
    def coroner101_share(self):
        return _CallableFloat(self.coroner101 / max(self.trades, 1))

    @property
    def loss_share(self):
        return _CallableFloat(self.loss_codes / max(self.trades, 1))

    @property
    def notional_scale(self) -> float:
        if self.state == QuarantineStateEnum.PROMOTED_LIVE:
            return 1.0
        if self.state == QuarantineStateEnum.HALTED_FAIL:
            return 0.0
        return 0.25

    def record(self, code: Optional[int] = None, beta_cal: Optional[float] = None,
               pnl_bps: Optional[float] = None, rho_realized: Optional[float] = None,
               max_drawdown: Optional[float] = None):
        if self.state == QuarantineStateEnum.HALTED_FAIL:
            return self.state
        self.trades += 1
        if code == 101:
            self.coroner101 += 1
        if code in (102, 103, 104):
            self.loss_codes += 1
        if beta_cal is not None:
            self.beta_cal = float(beta_cal)
        if pnl_bps is not None:
            self.net_markout_drift_bps += float(pnl_bps)
        if rho_realized is not None:
            self.rho_realized = float(rho_realized)
        if max_drawdown is not None:
            self.max_drawdown = float(max_drawdown)
        return self.evaluate()

    def evaluate(self, beta_cal=None, coroner101_share=None, rho_realized=None,
                 max_drawdown=None, net_markout_drift_bps=None, trades=None):
        if beta_cal is not None:
            self.beta_cal = float(beta_cal)
        if trades is not None:
            self.trades = int(trades)
        if rho_realized is not None:
            self.rho_realized = float(rho_realized)
        if max_drawdown is not None:
            self.max_drawdown = float(max_drawdown)
        if net_markout_drift_bps is not None:
            self.net_markout_drift_bps = float(net_markout_drift_bps)
        tp_share = float(self.coroner101_share) if coroner101_share is None else float(coroner101_share)
        l_share = float(self.loss_share)
        mean_drift = (self.net_markout_drift_bps / max(self.trades, 1)
                      if trades is None else self.net_markout_drift_bps)
        hard = []
        if self.trades >= 20 and not (self.beta_lo <= self.beta_cal <= self.beta_hi):
            hard.append("beta_out_of_bounds")
        if l_share > self.max_loss_share and self.trades >= 20:
            hard.append(f"loss_share>{self.max_loss_share}")
        if self.rho_realized > self.max_rho_realized:
            hard.append("rho_realized>0.19")
        if self.max_drawdown > self.max_drawdown_ceiling:
            hard.append("max_drawdown_ceiling")
        if hard:
            if any(h in ("rho_realized>0.19", "max_drawdown_ceiling") for h in hard) or self.trades >= 20:
                self.state = QuarantineStateEnum.HALTED_FAIL
                self.halt_reason = ";".join(hard)
                return self.state
        if self.trades >= self.quarantine_trades:
            if (self.beta_lo <= self.beta_cal <= self.beta_hi and tp_share >= self.min_coroner101_ratio
                    and mean_drift >= 0 and self.rho_realized <= self.max_rho_realized
                    and self.max_drawdown <= self.max_drawdown_ceiling):
                self.state = QuarantineStateEnum.PROMOTED_LIVE
            else:
                reasons = []
                if not (self.beta_lo <= self.beta_cal <= self.beta_hi):
                    reasons.append("beta_out_of_bounds")
                if tp_share < self.min_coroner101_ratio:
                    reasons.append("coroner101_share_below_min")
                if mean_drift < 0:
                    reasons.append("negative_markout_drift")
                if reasons:
                    self.state = QuarantineStateEnum.HALTED_FAIL
                    self.halt_reason = ";".join(reasons)
        return self.state

    def is_live_ready(self) -> bool:
        return self.state == QuarantineStateEnum.PROMOTED_LIVE


# =====================================================================================
# SECTION 9: PAPER LAYER v3.1 — quarantine manager, paper execution engine, tick engine
# =====================================================================================


@dataclass
class QuarantineState:
    active: bool = False
    opened_at: float = 0.0
    cooldown_seconds: float = 120.0
    reason: str = ""


class QuarantineManager:
    """Sliding loss window with the v3.1 off-by-one fix: quarantine activates exactly
    when the window is FULL and ALL outcomes are losses; auto-release after cooldown."""

    def __init__(self, window: int = 3, cooldown_seconds: float = 120.0) -> None:
        if window < 1:
            raise ValueError("window must be >= 1")
        self.window = window
        self.cooldown_seconds = cooldown_seconds
        self._outcomes: deque = deque(maxlen=window)
        self.state = QuarantineState(cooldown_seconds=cooldown_seconds)

    def record_trade(self, pnl: float, ts: float) -> QuarantineState:
        is_loss = pnl < 0.0
        self._outcomes.append(is_loss)
        if len(self._outcomes) == self.window and all(self._outcomes):
            self.state = QuarantineState(
                active=True,
                opened_at=ts,
                cooldown_seconds=self.cooldown_seconds,
                reason="CONSECUTIVE_LOSS_WINDOW",
            )
        return self.state

    def can_trade(self, ts: float) -> bool:
        if not self.state.active:
            return True
        if (ts - self.state.opened_at) >= self.state.cooldown_seconds:
            self.state.active = False
            self.state.reason = ""
            self._outcomes.clear()
            return True
        return False


@dataclass
class Position:
    side: int  # +1 long, -1 short
    qty: float
    entry_price: float
    entry_ts: float
    last_funding_ts: float
    accrued_funding: float = 0.0


@dataclass
class TradeResult:
    side: int
    qty: float
    entry_price: float
    exit_price: float
    gross_pnl: float
    fee_paid: float
    funding_pnl: float
    net_pnl: float
    exit_code: ExitCode
    hold_seconds: float


class PaperExecutionEngine:
    def __init__(self, config: EngineConfig) -> None:
        self.config = config
        self.position: Optional[Position] = None
        self.realized_pnl: float = 0.0
        self.trades: list = []

    def _fee(self, notional: float, is_maker: bool = False) -> float:
        bps = self.config.maker_fee_bps if is_maker else self.config.taker_fee_bps
        return notional * (bps / 10_000.0)

    def apply_funding(self, mark_price: float, funding_rate: float, ts: float) -> float:
        """FUNDING-SIGN FIX: delta = -side*qty*mark_price*funding_rate.
        rate > 0 => long pays (negative), short receives (positive)."""
        if self.position is None:
            return 0.0
        delta = -self.position.side * self.position.qty * mark_price * funding_rate
        self.position.accrued_funding += delta
        self.position.last_funding_ts = ts
        return delta

    def open_position(self, side: int, price: float, ts: float) -> Optional[Position]:
        if side not in (-1, 1) or self.position is not None:
            return None
        if not math.isfinite(price) or price <= 0:
            return None  # degenerate tick: qty would explode (notional / ~0 price)
        notional = min(self.config.max_position_notional, max(self.config.capital, 0.0))
        qty = notional / max(price, 1e-9)
        entry_fee = self._fee(qty * price, is_maker=False)
        self.realized_pnl -= entry_fee  # entry fee booked at open
        self.position = Position(
            side=side, qty=qty, entry_price=price, entry_ts=ts, last_funding_ts=ts,
        )
        return self.position

    def close_position(self, price: float, ts: float, exit_code: ExitCode) -> Optional[TradeResult]:
        if self.position is None:
            return None
        pos = self.position
        gross_pnl = pos.side * pos.qty * (price - pos.entry_price)
        exit_fee = self._fee(pos.qty * price, is_maker=False)
        entry_fee = self._fee(pos.qty * pos.entry_price, is_maker=False)
        total_fee = entry_fee + exit_fee
        funding_pnl = pos.accrued_funding
        net_pnl = gross_pnl - total_fee + funding_pnl
        # entry fee already deducted at open; apply the rest here (consistent realized_pnl)
        self.realized_pnl += gross_pnl - exit_fee + funding_pnl
        result = TradeResult(
            side=pos.side, qty=pos.qty, entry_price=pos.entry_price, exit_price=price,
            gross_pnl=gross_pnl, fee_paid=total_fee, funding_pnl=funding_pnl,
            net_pnl=net_pnl, exit_code=exit_code,
            hold_seconds=max(0.0, ts - pos.entry_ts),
        )
        self.trades.append(result)
        self.position = None
        return result


@dataclass
class Tick:
    ts: float
    price: float
    imbalance: float  # simple order-book pressure in [-1, +1]
    funding_rate: float = 0.0


class ScalpEngine:
    """v3.1 tick-driven paper scalp engine (PaperExecutionEngine + QuarantineManager).

    Per tick: (1) funding; (2) exits TP / SL / CARRY_CHURN / TIMEOUT — exit rules take
    precedence so a carry-churn close is never mislabelled stale; (3) stale-feed exit
    (gap > stale_tick_seconds while still holding); (4) entry gated by quarantine and
    entry_imbalance."""

    def __init__(self, config: EngineConfig) -> None:
        self.config = config
        self.exec = PaperExecutionEngine(config)
        self.quarantine = QuarantineManager(
            window=config.quarantine_window,
            cooldown_seconds=config.quarantine_cooldown_seconds,
        )
        self._last_tick_ts: Optional[float] = None
        self._prev_price: Optional[float] = None

    def on_tick(self, tick: Tick) -> Optional[TradeResult]:
        if not math.isfinite(tick.price) or tick.price <= 0:
            return None  # garbage tick: never trade, exit or mark the feed on it
        closed: Optional[TradeResult] = None
        # (1) funding on open positions
        if self.exec.position is not None and tick.funding_rate != 0.0:
            self.exec.apply_funding(tick.price, tick.funding_rate, tick.ts)
        # (2) exit rules
        if self.exec.position is not None:
            pos = self.exec.position
            bps_move = pos.side * ((tick.price - pos.entry_price) / max(pos.entry_price, 1e-9)) * 10_000.0
            hold_sec = tick.ts - pos.entry_ts
            if bps_move >= self.config.take_profit_bps:
                closed = self.exec.close_position(tick.price, tick.ts, ExitCode.TP)
            elif bps_move <= -self.config.stop_loss_bps:
                closed = self.exec.close_position(tick.price, tick.ts, ExitCode.SL)
            elif hold_sec >= self.config.carry_churn_seconds and abs(bps_move) < 2.0:
                closed = self.exec.close_position(tick.price, tick.ts, ExitCode.CARRY_CHURN)
            elif hold_sec >= self.config.max_hold_seconds:
                closed = self.exec.close_position(tick.price, tick.ts, ExitCode.TIMEOUT)
            if closed is not None:
                self.quarantine.record_trade(closed.net_pnl, tick.ts)
        # (3) stale feed: only when still holding and no exit rule fired this tick
        if self.exec.position is not None and self._last_tick_ts is not None:
            if (tick.ts - self._last_tick_ts) > self.config.stale_tick_seconds:
                res = self.exec.close_position(tick.price, tick.ts, ExitCode.STALE_EXIT)
                if res is not None:
                    self.quarantine.record_trade(res.net_pnl, tick.ts)
                    closed = res
        # (4) entry signal (quarantine-gated)
        if self.exec.position is None and self.quarantine.can_trade(tick.ts):
            if tick.imbalance >= self.config.entry_imbalance:
                self.exec.open_position(side=1, price=tick.price, ts=tick.ts)
            elif tick.imbalance <= -self.config.entry_imbalance:
                self.exec.open_position(side=-1, price=tick.price, ts=tick.ts)
        self._last_tick_ts = tick.ts
        self._prev_price = tick.price
        return closed


# =====================================================================================
# SECTION 10: CORE ENGINE — async adapter, resting orders, AETHER-9 scalp engine
# =====================================================================================


class AsyncExchangeAdapter:
    async def submit_order(self, intent: OrderIntent) -> FillReport:
        raise NotImplementedError

    async def cancel_order(self, order_id: str) -> bool:
        raise NotImplementedError

    async def get_position(self) -> float:
        raise NotImplementedError


@dataclass
class RestingOrder:
    side: int
    qty: float
    price: float
    stop_dist: float
    age: int = 0
    tier: ValidityTier = ValidityTier.TIER_2_L1_TICK
    queue_ahead: float = 0.0
    pred_bps: float = 0.0
    t_emit_ms: int = 0
    t_arrival_ms: int = 0
    arrival_idx: int = 0
    accepted: bool = False  # True once the post-only order survived its arrival check


class Aether9ScalpEngine:
    """Full microstructure loop: validity gate -> estimators -> Fovea/DAG -> shield ->
    resting post-only order flow -> position exits (SL/TP + firewall breakers) ->
    coroner forensics + quarantine gate. Shield carry PnL strictly segregated."""

    def __init__(self, cfg: Optional[EngineConfig] = None,
                 exchange: Optional[AsyncExchangeAdapter] = None,
                 simulator=None) -> None:
        self.cfg = cfg or EngineConfig()
        self.exchange = exchange
        self.simulator = simulator
        self.gate = AdaptiveValidityGate()
        self.ewma = CausalEWMA()
        self.hawkes = HawkesLiquidityTracker()
        self.vpin = DirichletVPINTracker()
        self.fovea = FoveaEnsemble()
        self.calibrator = CausalMarkoutCalibrator(horizon=self.cfg.horizon_events,
                                                  sl_bps=self.cfg.sl_bps, tp_bps=self.cfg.tp_bps)
        self.firewall = SynchronousCortexFirewall(self.cfg)
        self.shield = SegregatedFundingShield()
        self.quote_calc = MakerQuoteCalculator()
        self.exit_logic = OptimalStoppingExit()
        self.coroner = CoronerForensics()
        self.immune = ImmuneSupervisor()
        self.live_gate = MicroLiveGatekeeper(quarantine=self.cfg.min_trades_live)
        self.sizer = DynamicVolumeBucketSizer()
        self.vpin.sizer = self.sizer
        self.quarantine = MicroLiveQuarantineGate(quarantine_trades=self.cfg.min_trades_live)
        # v5 (R6): consecutive-loss cooldown for the alpha engine — the v3.1
        # QuarantineManager (3 losses -> 120s pause) was wired only into the tick layer.
        self.loss_cooldown = QuarantineManager(window=self.cfg.quarantine_window,
                                              cooldown_seconds=self.cfg.quarantine_cooldown_seconds)
        self.alpha_equity = self.cfg.capital
        self.shield_carry_pnl = 0.0
        self.position: float = 0.0
        self.entry_price: float = 0.0
        self.best_price: float = 0.0
        self.stop_dist: float = 0.0
        self.entry_ts_ms: int = 0
        self.entry_maker: bool = True
        self._accrued_funding: float = 0.0
        self._next_funding_ts: int = 0
        self.resting: Optional[RestingOrder] = None
        self.idx: int = 0
        self.entry_idx: int = 0
        self._whipsaw_until: int = 0
        self._whipsaw_seen: int = 0
        self.forensics: list = []
        self.equity_curve: list = [self.alpha_equity]
        self.stats = {"entries": 0, "postonly_rejections": 0, "gate_hits": 0,
                      "cancelled_queue_decay": 0.0, "queue_depleted": 0.0,
                      "cancelled_quotes": 0, "requotes": 0, "taker_entries": 0,
                      "on_event_errors": 0, "veto_reasons": {}, "days": 0,
                      "spread_vetoes": 0, "funding_vetoes": 0}
        # v5 (R3): error telemetry — never-raise contract preserved, but defects are
        # now OBSERVABLE (counter + last tracebacks) and an error flood halts entries.
        self.last_errors: list = []
        self._errors_halted: bool = False
        # v5 (R2): UTC-day tracker so firewall.reset_day is actually called.
        self._last_day: Optional[int] = None
        # v5 (R7a): feed-health tracking for failsafe position management.
        self._invalid_streak: int = 0
        self._last_ev_ts: Optional[int] = None
        self._last_good_mid: float = 0.0
        # v5 (F1): realized-slippage feedback (EMA of observed |exit-mid| bps).
        self._slip_ema: float = self.cfg.slippage_bps
        # v5 (throttle): markout-driven z-throttle (bounded raise after loss streaks).
        self._z_boost: float = 0.0
        self._recent_R: deque = deque(maxlen=10)
        # v5 (N5): adaptive execution — a run of unfilled resting quotes (rejections /
        # drift cancels) temporarily switches entries to aggressive taker fills.
        self._taker_until: int = 0
        self._resting_outcomes: deque = deque(maxlen=8)
        self.dag = StrategyDAG()
        self.dag.add("obi", "(bid_vol-ask_vol)/(bid_vol+ask_vol+0.000001)", [])
        self.dag.add("signal", "obi*0.7+epi*0.3", ["obi"])

    def attach_simulator(self, sim) -> None:
        self.simulator = sim

    # ---- helpers ---------------------------------------------------------------
    def _current_dd(self) -> float:
        if not self.equity_curve:
            return 0.0
        run_peak = self.equity_curve[0]
        mdd = 0.0
        for e in self.equity_curve:
            run_peak = max(run_peak, e)
            if run_peak > 0:
                mdd = max(mdd, (run_peak - e) / run_peak)
        return mdd

    def _firewall_breach(self) -> bool:
        cfg = self.cfg
        if self.alpha_equity <= self.firewall.day_start_equity * (1 - cfg.daily_loss_limit):
            return True
        peak = max(self.firewall.peak_equity, self.alpha_equity)
        if peak > 0 and (peak - self.alpha_equity) / peak >= cfg.max_dd_halt:
            return True
        return False

    def _entry_fee_bps(self) -> float:
        """v5 (m5/S6): resting entries pay the MAKER fee on the entry leg; the exit
        leg is always a taker close. Before, both legs were charged the flat taker
        fee_bps (overcharging maker entries) — and PaperExecutionEngine's maker tier
        was unreachable (is_maker never True)."""
        return (self.cfg.maker_fee_bps if (self.entry_maker and self.cfg.maker_entry)
                else self.cfg.fee_bps)

    def _exit_price_estimate(self, ev: MarketEvent, side: int) -> float:
        """v5 (F9): SL/TP/trail barriers evaluate on the price we would actually GET
        (slippage-adjusted), not the unslipped mid. The old unslipped triggers made
        the realized R:R 0.45-0.88 against an intended 1.43."""
        if self.simulator is not None:
            return self.simulator.taker_slippage(ev.price, -side, getattr(ev, "sigma_rv", 0.001))
        return ev.price * (1.0 - side * max(self.cfg.slippage_bps, 0.0) / 10000.0)

    def _accrue_funding(self, ev: MarketEvent) -> float:
        """v5 (R1): funding accrues on open positions into ALPHA PnL, sign-correct
        (long pays positive funding), scheduled on the venue funding interval.
        Before, funding was completely absent from alpha PnL — up to 0.91R/trade
        hidden on 1h-funding venues (breakeven win rate 0.506 -> 0.882)."""
        if self.position == 0.0:
            return 0.0
        rate = ev.funding_bps if math.isfinite(ev.funding_bps) else 0.0   # v5 (o1): NaN guard
        if rate == 0.0:
            return 0.0
        side = 1 if self.position > 0 else -1
        qty = abs(self.position)
        accrued_now = 0.0
        guard = 0
        while ev.ts_ms >= self._next_funding_ts and guard < 16:
            delta = -side * qty * ev.price * (rate / 10000.0)
            self._accrued_funding += delta
            accrued_now += delta
            self._next_funding_ts += max(1, self.cfg.funding_interval_ms)
            guard += 1
        return accrued_now

    def _close(self, ev: MarketEvent, code_hint: Optional[int] = None, toxic: bool = False,
               cause: str = "", exit_px: Optional[float] = None):
        side = 1 if self.position > 0 else -1
        entry = self.entry_price if self.entry_price > 0 else ev.price
        if exit_px is not None and math.isfinite(exit_px) and exit_px > 0:
            px = float(exit_px)
        else:
            px = ev.price
            if self.simulator is not None:
                px = self.simulator.taker_slippage(ev.price, -side, getattr(ev, "sigma_rv", 0.001))
        fee_bps_total = self._entry_fee_bps() + self.cfg.fee_bps   # maker-in + taker-out
        pnl_bps = side * (px - entry) / max(entry, 1e-9) * 10000.0 - fee_bps_total
        # v5 (R1): accrued funding rides into the forensic record and alpha equity.
        funding_bps = (self._accrued_funding / (abs(self.position) * entry)) * 10000.0 \
            if self.position != 0.0 and entry > 0 else 0.0
        pnl_bps += funding_bps
        pnl_R = pnl_bps / max(self.cfg.sl_bps, 1e-9)
        duration = max(0, self.idx - self.entry_idx)
        rec = TradeForensicRecord(entry, px, side, abs(self.position), pnl_bps, pnl_R, 0,
                                  duration_events=duration)
        toxic_flag = bool(toxic or self.vpin.vpin > 0.65)
        rec.code = self.coroner.classify(rec, toxic=toxic_flag, cause=cause)
        if not cause and duration <= 5 and abs(pnl_R) < 0.5:
            # quick scratch => whipsaw forensics (only for organic exits — v5: a
            # breaker/stuck force-close must NOT be mislabeled whipsaw, which used
            # to falsely arm the whipsaw entry veto)
            rec.whipsaw = True
            rec.code = 103
        if code_hint == 101 and pnl_R >= 0.9 and not toxic_flag:
            rec.code = 101
        if code_hint == 102 and pnl_R <= -0.9:
            rec.code = 102
        self.forensics.append(rec)
        fees_dollars = abs(self.position) * (entry * self._entry_fee_bps() / 10000.0
                                            + px * self.cfg.fee_bps / 10000.0)
        pnl_dollars = (self.position * (px - entry) - fees_dollars + self._accrued_funding)
        self.alpha_equity += pnl_dollars
        # v5 (F1): realized-slippage observation feeds back into the entry EV budget.
        mid = ev.mid if (ev.bid > 0 and ev.ask > 0) else px
        if mid > 0:
            slip_obs = abs(px / mid - 1.0) * 10000.0
            if math.isfinite(slip_obs):
                self._slip_ema = max(1.0, min(15.0, 0.8 * self._slip_ema + 0.2 * slip_obs))
        # v5 (R6): consecutive-loss cooldown; v5 (throttle): markout-driven z boost.
        self._recent_R.append(pnl_R)
        if len(self._recent_R) >= 5:
            mean_R = sum(self._recent_R) / len(self._recent_R)
            if mean_R < -0.5:
                self._z_boost = min(1.0, self._z_boost + 0.25)
            elif mean_R > 0.25:
                self._z_boost = max(0.0, self._z_boost - 0.25)
        self.loss_cooldown.record_trade(pnl_dollars, ev.ts_ms / 1000.0)
        self.live_gate.record(rec.code, self.calibrator.beta)
        self.quarantine.record(
            code=rec.code, beta_cal=self.calibrator.beta, pnl_bps=rec.pnl_bps,
            # v5: the rho gate is a CONFIG-LEVEL sanity check (friction vs stop geometry,
            # as designed in v3.0) — the realized-slip EMA feeds the entry EV budget
            # instead. Feeding a 1-trade-old EMA into a TERMINAL rho halt made the
            # engine permanently HALT after its first trade on any high-latency venue
            # (slip EMA 7bps -> rho 0.31); the realized slippage is still fully
            # observable via summary()["realized_slip_bps"] and priced into net_ev.
            rho_realized=(self.cfg.fee_bps + self.cfg.slippage_bps) / max(self.cfg.sl_bps, 1e-9),
            max_drawdown=self._current_dd(),
        )
        self.firewall.on_trade_close(pnl_dollars, self.alpha_equity)
        self.equity_curve.append(self.alpha_equity)
        # v5 (m2): full state reset — entry_price/stop_dist used to survive close.
        self.position = 0.0
        self.best_price = 0.0
        self.entry_idx = 0
        self.entry_price = 0.0
        self.stop_dist = 0.0
        self.entry_ts_ms = 0
        self.entry_maker = True
        self._accrued_funding = 0.0
        self._next_funding_ts = 0
        return rec

    # ---- helpers: status dicts & fill plumbing ---------------------------------
    def _status(self, tier, f, vpin, extra=None):
        d = {"tier": tier.value, **f, "vpin": vpin}
        if extra:
            d.update(extra)
        return d

    def _wrap_close(self, rec, tier, f, vpin):
        """v5 (M3): on_event ALWAYS returns a dict — a closed trade rides under the
        'closed' key instead of leaking a TradeForensicRecord through the event API
        (three different return shapes crashed consumers doing r['tier'])."""
        d = self._status(tier, f, vpin)
        d["closed"] = rec
        return d

    def _fill_from_resting(self, r, fill_px, maker=True):
        """v5 (C1 consolidation): the ONE place a resting order becomes a position —
        v4 had four copy-pasted 7-line mutation blocks (three of them dead in the
        other latency regime)."""
        self.position = r.side * r.qty
        self.entry_price = fill_px
        self.best_price = fill_px
        self.stop_dist = r.stop_dist
        self.entry_idx = self.idx
        self.entry_ts_ms = self._last_ev_ts if self._last_ev_ts is not None else 0
        self.entry_maker = maker
        self._accrued_funding = 0.0
        self._next_funding_ts = self.entry_ts_ms + max(1, self.cfg.funding_interval_ms)
        self.stats["entries"] += 1
        self._resting_outcomes.append("fill")
        self.calibrator.record_entry(self.idx, fill_px, r.side, r.pred_bps)

    def _maybe_switch_to_taker(self):
        """v5 (N5): adaptive execution — after a run of unfilled resting quotes
        (>=5 non-fills in the last 8 outcomes), trade aggressively for a while."""
        if len(self._resting_outcomes) >= 5:
            non_fills = sum(1 for o in self._resting_outcomes if o != "fill")
            if non_fills >= 5:
                self._taker_until = self.idx + 20
                self._resting_outcomes.clear()

    def _entry_net_ev(self, side: int, z_abs: float, cv: float, vpin: float,
                      adverse_drift: float, tail_pen: float, spread_bps: float,
                      funding_cost_bps: float) -> float:
        """v5 (F1 + adaptive prior): honest entry EV — single source of truth.

        The v4 gross term conviction*tp_bps*(2-sl/tp) paid up to 65 bps per trade
        where a CERTAIN win pays 50 (implied win probability up to 117.6%); modeled
        EV was +21.5 bps/trade against -7.45 realized (~29 bps/trade optimism,
        visible as 14/15 negative benchmark cells). This model:

        - p_hat is BOUNDED (0.05..0.90). The base prior (0.60 at the gate threshold,
          +0.10 per sigma above it) sits at the top of the empirical 55-65%
          short-horizon hit-rate range of order-book imbalance signals — and it is
          ADAPTIVE: the engine records a SHADOW markout entry at every z-gate pass
          (paper entries, zero capital), so after ~40 matured shadows the prior is
          pulled toward the engine's OWN realized hit rate. On a zero-edge feed
          the engine learns p_realized ~ 0.40 and quietly stops paying friction;
          on a real edge it unlocks conviction. A certain win is never assumed.
        - slippage is charged on the EXIT leg only (entries are resting post-only
          maker fills at OUR price); the realized-slippage EMA feeds back after
          every closed trade, so the budget self-corrects from live fills.
        - spread (half) and expected adverse funding are charged explicitly.

        Net effect: at the z threshold the EV is deliberately negative (a marginal
        signal does not pay for friction); conviction must clear ~+0.5 sigma above
        the threshold before the engine commits risk — selectivity comes from the
        EV gate, not from an unreachable raw-score cutoff."""
        p_base = 0.60
        n = self.calibrator.n
        if n > 0:
            p_realized = sum(1 for o in self.calibrator.outcomes if o > 0) / n
            w = min(1.0, n / 40.0)
            p_base = 0.60 + (p_realized - 0.50) * w
        p_hat = max(0.05, min(0.90, p_base + 0.10 * (z_abs - self.cfg.entry_z_threshold)))
        gross = p_hat * self.cfg.tp_bps - (1.0 - p_hat) * self.cfg.sl_bps
        entry_fee = (self.cfg.maker_fee_bps if self.cfg.maker_entry else self.cfg.fee_bps)
        costs = (entry_fee + self.cfg.fee_bps) + self._slip_ema + 0.5 * spread_bps
        net_ev = (gross - costs - cv * 2.0 - vpin * 5.0 + adverse_drift
                  - tail_pen - funding_cost_bps)
        if self.calibrator.n >= 20:
            net_ev *= max(0.2, min(2.0, self.calibrator.beta))
        return net_ev

    def _effective_z_threshold(self) -> float:
        return min(3.0, self.cfg.entry_z_threshold + self._z_boost)

    def _failsafe_close(self, ev):
        """v5 (R7a): close at the last known good mid with a slippage penalty — used
        when the feed is INVALID/stale while we are holding (a garbage event's own
        price must never be the exit price)."""
        px = self._last_good_mid if self._last_good_mid > 0 else ev.price
        px = px * (1.0 - (1 if self.position > 0 else -1) * self._slip_ema / 10000.0)
        return self._close(ev, cause="stuck", exit_px=px)

    # ---- main loop --------------------------------------------------------------
    def on_event(self, ev: MarketEvent):
        try:
            return self._on_event(ev)
        except Exception as e:  # never raise on any regime (immune guarantee) ...
            # v5 (R3): ... but the swallow is now OBSERVABLE: counter + traceback ring,
            # and an error flood halts entries (fail-closed) instead of trading blind.
            self.stats["on_event_errors"] += 1
            self.last_errors.append((self.idx, repr(e)[:200]))
            del self.last_errors[:-5]
            if self.stats["on_event_errors"] >= self.cfg.max_event_errors:
                self._errors_halted = True
            return {"tier": ValidityTier.INVALID.value, "score": 0.0, "epi": 0.0,
                    "error": repr(e)[:200]}

    def _on_event(self, ev: MarketEvent):
        self.idx += 1
        # v5 (R2): UTC day rollover — reset_day was NEVER called in v4, so the
        # "daily" loss breaker anchored to initial capital forever (2.2 SL losses =
        # permanent silent entry veto; and after being up +5%, a -2.86% day tripped
        # nothing). Now every midnight re-anchors the breaker at current equity.
        day = ev.ts_ms // 86_400_000
        if self._last_day is None:
            self._last_day = day
        elif day != self._last_day:
            self._last_day = day
            self.firewall.reset_day(self.alpha_equity)
            self.stats["days"] += 1
        tier = self.gate.check(ev)
        if tier == ValidityTier.INVALID:
            # v5 (R7a): an INVALID feed no longer abandons an open position. The old
            # early-return meant a feed outage left the position unmanaged forever
            # (naked position). Failsafe: long outage -> close at last good mid.
            self._invalid_streak += 1
            if self.position != 0.0:
                held_ms = (ev.ts_ms - self.entry_ts_ms) if self.entry_ts_ms else 0
                if (self._invalid_streak >= self.cfg.invalid_streak_limit
                        or held_ms > self.cfg.max_hold_ms):
                    rec = self._failsafe_close(ev)
                    return {"tier": tier.value, "score": 0.0, "epi": 0.0, "closed": rec}
            return {"tier": tier.value, "score": 0.0, "epi": 0.0}
        self._invalid_streak = 0
        prev_ev_ts = self._last_ev_ts       # ts of the PREVIOUS event (v5 R7a)
        if self._last_ev_ts is None or ev.ts_ms >= self._last_ev_ts:
            self._last_ev_ts = ev.ts_ms
        self._last_good_mid = ev.mid
        # v5 (o2): calibrator AFTER the gate check — markouts used to mature on
        # INVALID events too, letting corrupt prices leak into beta.
        self.calibrator.on_event(ev, self.idx)
        # immune patrol: non-finite feed values OR a position stuck >= max_stuck events.
        # v4.0.1: has_position/position_events are now actually wired — previously the
        # stuck-position guard could never fire and a position could be held forever.
        if not self.immune.check([ev.price, ev.bid, ev.ask, float(ev.volume)],
                                 position_events=(self.idx - self.entry_idx) if self.position != 0.0 else 0,
                                 has_position=self.position != 0.0):
            if self.position != 0.0:
                # corrupt feed or stuck position while holding -> liquidate for safety
                rec = self._close(ev, cause="stuck")
                return self._wrap_close(rec, tier, {"score": 0.0, "epi": 0.0}, self.vpin.vpin)
            return {"tier": tier.value, "score": 0.0, "epi": 0.0}
        self.ewma.update(ev.price)
        self.sizer.update(max(ev.volume, 0.0))
        # order-flow split
        bv, av = ev.bid_vol, ev.ask_vol
        if bv + av <= 0 and ev.bid_depth and ev.ask_depth:
            bv = float(sum(ev.bid_depth))
            av = float(sum(ev.ask_depth))
        if bv + av <= 0:
            total0 = max(ev.volume, 0.0)
            bv, av = total0 * 0.55, total0 * 0.45
        obi = (bv - av) / (bv + av + 1e-9)
        self.vpin.bucket_size = max(self.sizer.bucket_size, 1e-9)
        total = max(ev.volume, 0.0)
        frac = (obi + 1.0) / 2.0
        buy = total * frac
        sell = total - buy
        vpin = self.vpin.update(buy, sell)
        self.hawkes.update(ev.ts_ms, total / 1000.0, ev.cvd_rev, ev.obi_rev, ev.absorb)
        absorb_score = 1.0 if ev.absorb else 0.0
        f = self.fovea.evaluate(ev, tier, self.hawkes.exhausted or ev.absorb, absorb_score)
        try:
            self.dag.execute({"bid_vol": bv, "ask_vol": av, "epi": f["epi"]})
        except Exception:
            pass
        # segregated funding shield (never touches alpha equity).
        # v5 (N3): carry accrues on the REAL position notional while holding, not on
        # a phantom 10%-of-equity income line that printed +2k carry on zero position.
        shield_notional = abs(self.position) * self.entry_price if self.position != 0.0 else 0.0
        self.shield.update(ev.funding_bps if math.isfinite(ev.funding_bps) else 0.0, shield_notional)
        self.shield_carry_pnl = self.shield.carry_pnl
        # whipsaw veto: 2 of last 5 forensics == 103 => block new entries ~12 events.
        # Re-arm only when NEW forensics arrive — otherwise the veto would re-trigger
        # on every event and the entry condition (idx >= _whipsaw_until) could never
        # become true again => permanent trading lockout (v4.0.1 fix).
        if len(self.forensics) != self._whipsaw_seen:
            self._whipsaw_seen = len(self.forensics)
            if self.coroner.whipsaw_veto(self.forensics):
                self._whipsaw_until = max(self._whipsaw_until, self.idx + 12)
        # ---- resting order flow (flat only) ----
        if self.resting is not None and self.position == 0.0:
            r = self.resting
            r.age += 1
            if self.quarantine.state == QuarantineStateEnum.HALTED_FAIL:
                self.resting = None  # halted engine must take no new exposure (v4.0.1)
            elif self.idx >= r.arrival_idx:
                sim = self.simulator
                crossed = ((r.side > 0 and ev.ask > 0 and r.price >= ev.ask)
                           or (r.side < 0 and ev.bid > 0 and r.price <= ev.bid))
                if not r.accepted:
                    # post-only cross rejection applies while the order is in flight
                    # (first post-arrival check): a crossing arrival is rejected by
                    # the exchange and never rests.
                    if crossed:
                        self.stats["postonly_rejections"] += 1
                        self._resting_outcomes.append("reject")
                        self._maybe_switch_to_taker()
                        self.resting = None
                        # v5 (m3): no early return — the rejection was of a stale
                        # price; a fresh quote at the current touch (this same
                        # event's entry block) is standard maker behavior.
                    else:
                        r.accepted = True  # survived arrival: now resting on the book
                        # cancel-replace on arrival — if the mid drifted away during
                        # the in-flight latency window, refresh the quote to the
                        # current touch instead of letting the drift-cancel rule kill
                        # it one event later (v4.0.3). v5 (m6): a requote is a NEW
                        # queue level — reset queue_ahead, don't inherit the credit.
                        mid_now0 = QueueMicroprice.microprice(ev)
                        if self.quote_calc.should_cancel(mid_now0, r.price, r.stop_dist, r.age):
                            tick0 = mid_now0 * 0.00001
                            if r.side > 0 and ev.bid > 0:
                                new_px = ev.bid + tick0
                            elif r.side < 0 and ev.ask > 0:
                                new_px = ev.ask - tick0
                            else:
                                new_px = mid_now0
                            if math.isfinite(new_px) and new_px > 0:
                                r.price = new_px
                                r.age = 0
                                top0 = max((bv if r.side > 0 else av), 1e-9)
                                qa_base0 = sim.queue_ahead if sim is not None else 500.0
                                r.queue_ahead = max(0.0, min(qa_base0, top0 * 0.6)) \
                                    if top0 > 0 else qa_base0
                                self.stats["requotes"] += 1
                if self.resting is not None and r.accepted:
                    if sim is not None:
                        ok, fp = sim.simulate_fill(r.side, r.price, ev,
                                                    queue_ahead=r.queue_ahead)
                    else:
                        # v5 (m10): no fill model attached -> CONSERVATIVE default
                        # (taker at the touch with slippage), not the old optimistic
                        # unconditional fill at our own quote.
                        touch = ev.ask if r.side > 0 else ev.bid
                        if touch <= 0:
                            touch = ev.price
                        ok, fp = True, touch * (1.0 + r.side * self._slip_ema / 10000.0)
                    if ok:
                        self._fill_from_resting(r, fp, maker=(sim is not None))
                        self.resting = None
                    else:
                        # still working: decay the queue ahead of us + cancel checks
                        if hasattr(sim, "step_queue"):
                            r.queue_ahead, dq = sim.step_queue(r.queue_ahead, ev)
                        else:
                            dq = min(r.queue_ahead, max(ev.volume, 0.0))
                            r.queue_ahead -= dq
                        self.stats["queue_depleted"] += dq
                        mid_now = QueueMicroprice.microprice(ev)
                        if (self.quote_calc.should_cancel(mid_now, r.price, r.stop_dist, r.age)
                                or r.age > 50):
                            self.stats["cancelled_queue_decay"] += r.queue_ahead
                            self.stats["cancelled_quotes"] += 1
                            self._resting_outcomes.append("cancel")
                            self._maybe_switch_to_taker()
                            self.resting = None
        # ---- position management ----
        if self.position != 0.0:
            side = 1 if self.position > 0 else -1
            self.best_price = max(self.best_price, ev.price) if side > 0 else min(self.best_price, ev.price)
            entry = self.entry_price if self.entry_price > 0 else ev.price
            self._accrue_funding(ev)                       # v5 (R1)
            # v5 (F9): barriers evaluate on the price we would actually GET.
            px_est = self._exit_price_estimate(ev, side)
            pnl_bps = side * (px_est - entry) / max(entry, 1e-9) * 10000.0
            pnl_R = pnl_bps / max(self.cfg.sl_bps, 1e-9)
            if self._firewall_breach():          # daily-loss / max-DD breaker exit
                return self._wrap_close(self._close(ev, cause="breach"), tier, f, vpin)
            if pnl_R <= -1.0:                    # stop loss
                return self._wrap_close(self._close(ev, code_hint=102), tier, f, vpin)
            if pnl_R >= self.cfg.tp_bps / max(self.cfg.sl_bps, 1e-9):  # take profit
                return self._wrap_close(self._close(ev, code_hint=101), tier, f, vpin)
            # v5 (R8): the +1R breakeven ratchet (OptimalStoppingExit was dead code in
            # v4 — 6.9% of trades gave back a >= +1R peak and closed below breakeven).
            trail = self.exit_logic.trailing_stop(entry, side, self.best_price,
                                                  max(self.stop_dist, 1e-12))
            if side * (trail - entry) > 0 and side * (px_est - trail) <= 0:
                return self._wrap_close(self._close(ev, cause="trail"), tier, f, vpin)
            # v5 (R7a): wall-clock max hold — v4 had no time exit at all in the alpha
            # engine (a 60s-bar feed could hold for 8.3h on the event-count guard).
            if self.entry_ts_ms and (ev.ts_ms - self.entry_ts_ms) > self.cfg.max_hold_ms:
                return self._wrap_close(self._close(ev, cause="timeout"), tier, f, vpin)
            # v5 (R7a): a long GAP between valid events while holding -> stale exit.
            # (prev_ev_ts is the timestamp of the event BEFORE this one — comparing
            # against the already-updated _last_ev_ts would always give a zero gap.)
            if prev_ev_ts is not None and prev_ev_ts > self.entry_ts_ms and \
                    (ev.ts_ms - prev_ev_ts) > self.cfg.stale_gap_ms:
                return self._wrap_close(self._close(ev, cause="stale"), tier, f, vpin)
            return self._status(tier, f, vpin)
        # ---- entry logic ----
        if (self.resting is None and self.position == 0.0
                and self.idx >= self._whipsaw_until
                and not self._errors_halted
                and self.quarantine.state != QuarantineStateEnum.HALTED_FAIL
                and self.loss_cooldown.can_trade(ev.ts_ms / 1000.0)      # v5 (R6)
                and abs(f.get("entry_z", 0.0)) >= self._effective_z_threshold()):
            side = 1 if f["score"] > 0 else -1
            mid = QueueMicroprice.microprice(ev)
            # v5 (adaptive prior): SHADOW markout entry — every z-gate pass is recorded
            # as a paper entry (zero capital) so the engine measures its own signal
            # hit-rate from real outcomes and adapts p_hat in _entry_net_ev. Causal:
            # matures exactly H events later, exactly like live entries.
            self.calibrator.record_entry(self.idx, mid, side, 0.0)
            # v5 (R4): spread veto — quoting bid+tick into a wide tape flipped the
            # required-real-move geometry from 1.43:1 to 2.40:1.
            spread_bps = ((ev.ask - ev.bid) / mid * 10000.0
                          if (ev.bid > 0 and ev.ask > 0 and mid > 0) else 0.0)
            # v5 (R1): expected adverse funding over the expected hold.
            f_rate = ev.funding_bps if math.isfinite(ev.funding_bps) else 0.0
            hold_frac = min(1.0, self.cfg.max_hold_ms / max(1, self.cfg.funding_interval_ms))
            funding_cost_bps = max(0.0, side * f_rate) * hold_frac
            if spread_bps > self.cfg.max_spread_bps:
                self.stats["spread_vetoes"] += 1
            elif funding_cost_bps > self.cfg.funding_veto_bps:
                self.stats["funding_vetoes"] += 1
            else:
                stop_dist = mid * self.cfg.sl_bps / 10000.0
                cv = self.calibrator.apply_tier_penalty(tier)
                tail_pen = abs(min(0.0, self.calibrator.tail_05_bps)) * 0.10
                top = max((bv if side > 0 else av), 1e-9)
                qa_base = self.simulator.queue_ahead if self.simulator is not None else 500.0
                qa0 = min(qa_base, top * 0.6) if top > 0 else qa_base
                qr = queue_ratio(qa0, top)
                adverse_drift = self.quote_calc.adverse_drift_bps(qr, self.vpin.vpin_cdf_toxicity)
                net_ev = self._entry_net_ev(side, abs(f.get("entry_z", 0.0)), cv, vpin,
                                             adverse_drift, tail_pen, spread_bps,
                                             funding_cost_bps)
                if net_ev > 0:
                    tick_sz = mid * 0.00001
                    if side > 0:
                        qpx = (ev.bid + tick_sz) if ev.bid > 0 else mid
                    else:
                        qpx = (ev.ask - tick_sz) if ev.ask > 0 else mid
                    intent = OrderIntent(side=side, qty=0, price=qpx, stop_dist=stop_dist,
                                         tier=tier, epi=f["epi"], adverse_bps=net_ev)
                    # v5 (o4): pass the REAL touch depth so the 10% depth cap can bind
                    # (open_depth used to default to 1e9 — inert by construction).
                    depth_touch = (bv if side > 0 else av)
                    dec = self.firewall.check(
                        intent, self.alpha_equity,
                        unit_cost_bps=self.cfg.fee_bps + self._slip_ema,
                        open_depth=depth_touch if depth_touch > 0 else 1e9,
                        net_ev_bps=net_ev,
                    )
                    if not dec.allowed:
                        key = dec.reason if dec.allowed is False else "other"
                        self.stats["veto_reasons"][key] = self.stats["veto_reasons"].get(key, 0) + 1
                    else:
                        qty = dec.qty
                        if self.quarantine.state == QuarantineStateEnum.QUARANTINE_MICRO:
                            qty *= self.quarantine.notional_scale  # micro-quarantine sizing
                        self.stats["gate_hits"] += 1
                        # v5 (N5): taker-mode burst after a run of unfilled quotes.
                        if self.idx < self._taker_until:
                            touch = ev.ask if side > 0 else ev.bid
                            if touch <= 0:
                                touch = mid
                            fp = touch * (1.0 + side * self._slip_ema / 10000.0)
                            self._fill_from_resting(
                                RestingOrder(side=side, qty=qty, price=fp,
                                             stop_dist=stop_dist, tier=tier,
                                             pred_bps=net_ev, accepted=True),
                                fp, maker=False)
                            self.stats["taker_entries"] += 1
                        else:
                            lat = self.simulator.latency_ms if self.simulator is not None else 0
                            step_ms = 60000 if ev.is_bar else 10
                            # v5 (o3): int(x+0.5) — round() used banker's rounding
                            # and modeled 65ms as 6x10ms (half an event optimistic).
                            arrival_delay = max(1, int(lat / step_ms + 0.5)) if lat > 0 else 1
                            qa_eff = max(0.0, min(qa_base, depth_touch * 0.6)) \
                                if depth_touch > 0 else qa_base
                            self.resting = RestingOrder(
                                side=side, qty=qty, price=qpx, stop_dist=stop_dist, tier=tier,
                                queue_ahead=qa_eff, pred_bps=net_ev, t_emit_ms=ev.ts_ms,
                                t_arrival_ms=ev.ts_ms + lat, arrival_idx=self.idx + arrival_delay,
                            )
        return self._status(tier, f, vpin)

    def summary(self) -> dict:
        pnls = [r.pnl_bps for r in self.forensics]
        rs = [r.pnl_R for r in self.forensics]
        n = len(pnls)
        wins = sum(1 for p in pnls if p > 0)
        gross_p = sum(p for p in pnls if p > 0)
        gross_l = -sum(p for p in pnls if p < 0)
        if n >= 3:
            sd = statistics.stdev(rs)      # v5 (F11): sample sd — pstdev inflated
            sharpe = (sum(rs) / n) / sd if sd > 0 else 0.0   # sharpe by up to 41% at n=2
        elif n == 2:
            sd = statistics.pstdev(rs)
            sharpe = (sum(rs) / n) / sd if sd > 0 else 0.0
        else:
            sharpe = 0.0
        codes: dict = {}
        for r in self.forensics:
            codes[str(r.code)] = codes.get(str(r.code), 0) + 1
        return {
            "trades": n,
            "alpha_equity": self.alpha_equity,
            "alpha_pnl": self.alpha_equity - self.cfg.capital,
            "shield_carry_pnl": self.shield.carry_pnl,
            "win_rate": wins / max(n, 1),
            "beta": self.calibrator.beta,
            "vpin": self.vpin.vpin,
            "profit_factor": (gross_p / gross_l if gross_l > 0 else (999.0 if gross_p > 0 else 0.0)),
            "sharpe": sharpe,
            "max_drawdown": self._current_dd(),
            "coroner_codes": codes,
            "entries": self.stats["entries"],
            "quarantine_state": self.quarantine.state.value,
            "coroner101_share": float(self.quarantine.coroner101_share),
            # v5 keys ------------------------------------------------------------
            "micro_live_ready": self.quarantine.is_live_ready(),
            "on_event_errors": self.stats["on_event_errors"],
            "last_error": (self.last_errors[-1][1] if self.last_errors else ""),
            "errors_halted": self._errors_halted,
            "loss_cooldown_active": self.loss_cooldown.state.active,
            "taker_entries": self.stats["taker_entries"],
            "requotes": self.stats["requotes"],
            "spread_vetoes": self.stats["spread_vetoes"],
            "funding_vetoes": self.stats["funding_vetoes"],
            "realized_slip_bps": self._slip_ema,
            "days": self.stats["days"],
            "veto_reasons": dict(self.stats["veto_reasons"]),
        }

    # ---- v5 (R5): persistence ---------------------------------------------------
    def snapshot(self) -> dict:
        """JSON-able state snapshot for restart resilience. A HALTED engine restored
        from its snapshot refuses to trade until restore(..., unseal=True) is passed
        explicitly (a risk-halted engine must not resurrect via reboot)."""
        def _forensic(r: TradeForensicRecord) -> dict:
            return {"entry_price": r.entry_price, "exit_price": r.exit_price,
                    "side": r.side, "qty": r.qty, "pnl_bps": r.pnl_bps,
                    "pnl_R": r.pnl_R, "code": r.code, "duration_events": r.duration_events,
                    "max_adverse_bps": r.max_adverse_bps, "whipsaw": r.whipsaw}
        return {
            "version": "5.0.0",
            "config": self.cfg.to_dict(),
            "idx": self.idx,
            "alpha_equity": self.alpha_equity,
            "equity_curve_tail": list(self.equity_curve[-512:]),
            "position": self.position,
            "entry_price": self.entry_price,
            "best_price": self.best_price,
            "stop_dist": self.stop_dist,
            "entry_idx": self.entry_idx,
            "entry_ts_ms": self.entry_ts_ms,
            "entry_maker": self.entry_maker,
            "accrued_funding": self._accrued_funding,
            "next_funding_ts": self._next_funding_ts,
            "whipsaw_until": self._whipsaw_until,
            "whipsaw_seen": self._whipsaw_seen,
            "forensics": [_forensic(r) for r in self.forensics[-50:]],
            "stats": dict(self.stats),
            "errors_halted": self._errors_halted,
            "invalid_streak": self._invalid_streak,
            "last_good_mid": self._last_good_mid,
            "slip_ema": self._slip_ema,
            "z_boost": self._z_boost,
            "recent_R": list(self._recent_R),
            "taker_until": self._taker_until,
            "firewall": {"peak_equity": self.firewall.peak_equity,
                         "day_start_equity": self.firewall.day_start_equity,
                         "streak_start_equity": self.firewall.streak_start_equity,
                         "streak_level": self.firewall.streak_level},
            "quarantine": {"state": self.quarantine.state.value,
                           "trades": self.quarantine.trades,
                           "coroner101": self.quarantine.coroner101,
                           "loss_codes": self.quarantine.loss_codes,
                           "beta_cal": self.quarantine.beta_cal,
                           "rho_realized": self.quarantine.rho_realized,
                           "max_drawdown": self.quarantine.max_drawdown,
                           "net_markout_drift_bps": self.quarantine.net_markout_drift_bps,
                           "halt_reason": self.quarantine.halt_reason},
            "calibrator": {"beta": self.calibrator.beta, "n": self.calibrator.n,
                           "tail_05_bps": self.calibrator.tail_05_bps,
                           "cv_cal": self.calibrator.cv_cal,
                           "outcomes": list(self.calibrator.outcomes)[-500:],
                           "preds": list(self.calibrator.preds)[-500:]},
        }

    def restore(self, snap: dict, unseal: bool = False) -> None:
        """Restore engine state from a snapshot(). Restoring a HALTED state without
        unseal=True raises — a risk-halted engine must be re-enabled by a human
        decision, never by a restart."""
        q = snap.get("quarantine", {})
        if q.get("state") == QuarantineStateEnum.HALTED_FAIL.value and not unseal:
            raise RuntimeError("snapshot is HALTED_FAIL; pass unseal=True to re-enable "
                               "(deliberate human decision required)")
        if "config" in snap:
            self.cfg = EngineConfig.from_dict(snap["config"])
        self.idx = int(snap.get("idx", 0))
        self.alpha_equity = float(snap.get("alpha_equity", self.cfg.capital))
        self.equity_curve = [self.alpha_equity] + list(snap.get("equity_curve_tail", []))
        self.position = float(snap.get("position", 0.0))
        self.entry_price = float(snap.get("entry_price", 0.0))
        self.best_price = float(snap.get("best_price", 0.0))
        self.stop_dist = float(snap.get("stop_dist", 0.0))
        self.entry_idx = int(snap.get("entry_idx", 0))
        self.entry_ts_ms = int(snap.get("entry_ts_ms", 0))
        self.entry_maker = bool(snap.get("entry_maker", True))
        self._accrued_funding = float(snap.get("accrued_funding", 0.0))
        self._next_funding_ts = int(snap.get("next_funding_ts", 0))
        self._whipsaw_until = int(snap.get("whipsaw_until", 0))
        self._whipsaw_seen = int(snap.get("whipsaw_seen", 0))
        self.forensics = [TradeForensicRecord(**fd) for fd in snap.get("forensics", [])]
        st = snap.get("stats", {})
        for k, v in st.items():
            self.stats[k] = v
        self._errors_halted = bool(snap.get("errors_halted", False))
        self._invalid_streak = int(snap.get("invalid_streak", 0))
        self._last_good_mid = float(snap.get("last_good_mid", 0.0))
        self._slip_ema = float(snap.get("slip_ema", self.cfg.slippage_bps))
        self._z_boost = float(snap.get("z_boost", 0.0))
        self._recent_R = deque(snap.get("recent_R", []), maxlen=10)
        self._taker_until = int(snap.get("taker_until", 0))
        fw = snap.get("firewall", {})
        if fw:
            self.firewall.peak_equity = float(fw.get("peak_equity", self.alpha_equity))
            self.firewall.day_start_equity = float(fw.get("day_start_equity", self.alpha_equity))
            self.firewall.streak_start_equity = float(fw.get("streak_start_equity", self.alpha_equity))
            self.firewall.streak_level = float(fw.get("streak_level", 1.0))
        if q:
            self.quarantine.state = QuarantineStateEnum(q.get("state", "QUARANTINE_MICRO"))
            self.quarantine.trades = int(q.get("trades", 0))
            self.quarantine.coroner101 = int(q.get("coroner101", 0))
            self.quarantine.loss_codes = int(q.get("loss_codes", 0))
            self.quarantine.beta_cal = float(q.get("beta_cal", 1.0))
            self.quarantine.rho_realized = float(q.get("rho_realized", 0.0))
            self.quarantine.max_drawdown = float(q.get("max_drawdown", 0.0))
            self.quarantine.net_markout_drift_bps = float(q.get("net_markout_drift_bps", 0.0))
            self.quarantine.halt_reason = str(q.get("halt_reason", ""))
        cal = snap.get("calibrator", {})
        if cal:
            self.calibrator.beta = float(cal.get("beta", 1.0))
            self.calibrator.n = int(cal.get("n", 0))
            self.calibrator.tail_05_bps = float(cal.get("tail_05_bps", -self.cfg.sl_bps))
            self.calibrator.cv_cal = float(cal.get("cv_cal", 0.5))
            self.calibrator.outcomes = deque(cal.get("outcomes", []), maxlen=5000)
            self.calibrator.preds = deque(cal.get("preds", []), maxlen=5000)



# =====================================================================================
# SECTION 11: TORTURE SIMULATOR — 10 regimes (5 aliases), latency, post-only, queue-ahead
# =====================================================================================

_REGIME_ALIASES = {
    "mixed": "mixed_realistic",
    "absorption": "absorption_reversion",
    "toxic": "toxic_informed_sweep",
    "funding": "idle_funding_carry",
    "bar_proxy": "bar_proxy_ohlcv",
}


class TortureMarketSimulator:
    def __init__(self, cfg: Optional[TortureSimConfig] = None) -> None:
        self.cfg = cfg or TortureSimConfig()
        self.rng = random.Random(self.cfg.seed)
        self.latency_ms = self.cfg.base_latency_ms
        self.queue_ahead = self.cfg.queue_ahead

    def set_latency(self, ms: int) -> None:
        self.latency_ms = max(self.cfg.min_latency_ms if ms > 0 else 0, ms) if ms > 0 else 0

    def generate(self, n: int, start_price: float = 50000.0, regime: str = "mixed") -> list:
        R = _REGIME_ALIASES.get(regime, regime)
        evs = []
        price = start_price
        rng = self.rng
        for i in range(n):
            drift = 0.0
            vol = 0.0008
            obi = rng.uniform(-0.15, 0.15)
            cvd = obi_rev = absorb = False
            funding = rng.uniform(-2, 2)
            volume = rng.uniform(150, 450)
            is_bar = (R == "bar_proxy_ohlcv")
            if R == "absorption_reversion":
                drift = 0.0012 if (i % 300 < 150) else -0.0012  # absorption -> reversion waves
                vol = 0.0008
                obi = rng.uniform(-0.45, 0.45)
                absorb = (i % 250 == 100)
                cvd_rev = absorb
                obi_rev = absorb
                volume = rng.uniform(150, 450)
            elif R == "mixed_realistic":
                drift = 0.0003 * math.sin(i / 80.0)
                vol = 0.0015 + 0.001 * abs(math.sin(i / 50.0))
                obi = rng.uniform(-0.15, 0.15)
                volume = rng.uniform(150, 450)
            elif R == "toxic_informed_sweep":
                if i > n * 0.6:
                    drift = -0.004
                    vol = 0.003
                    obi = rng.uniform(-0.75, -0.35)  # informed sellers hit the bid
                    volume = rng.uniform(300, 900)
                    cvd_rev = (i % 50 == 0)
                    obi_rev = (i % 50 == 0)
                else:
                    drift = 0.0003 * math.sin(i / 80.0)
                    vol = 0.0015
                    obi = rng.uniform(-0.15, 0.15)
                    volume = rng.uniform(150, 450)
            elif R == "idle_funding_carry":
                drift = rng.gauss(0, 0.00015)
                obi = rng.uniform(-0.08, 0.08)
                volume = rng.uniform(80, 250)
                funding = 12.0 + rng.uniform(0, 4)  # fat positive carry
                vol = 0.0003
            elif R == "bar_proxy_ohlcv":
                drift = 0.0002
                vol = 0.002
                volume = rng.uniform(10, 100)
            price *= math.exp(drift + rng.gauss(0, vol))
            spread = max(price * 0.0002, 0.01)
            bid = price - spread / 2
            ask = price + spread / 2
            if is_bar or R == "idle_funding_carry":
                evs.append(MarketEvent(ts_ms=i * 60000, price=price, bid=bid, ask=ask,
                                       volume=volume, is_bar=True, bar_horizon_events=5,
                                       funding_bps=funding, sigma_rv=vol))
            else:
                hawkes_burst = 1.0 if (i % 150 < 20) else 0.0
                frac = (obi + 1.0) / 2.0
                bv = volume * frac * (1.0 + 0.5 * hawkes_burst)
                av = volume * (1.0 - frac)
                bd = tuple(max(0.0, rng.gauss(bv / 5.0, bv / 25.0 + 1e-9)) for _ in range(5))
                ad = tuple(max(0.0, rng.gauss(av / 5.0, av / 25.0 + 1e-9)) for _ in range(5))
                evs.append(MarketEvent(ts_ms=i * 10, price=price, bid=bid, ask=ask,
                                       bid_vol=bv, ask_vol=av, volume=volume,
                                       bid_depth=bd, ask_depth=ad, cvd_rev=cvd,
                                       obi_rev=obi_rev, absorb=absorb,
                                       funding_bps=funding, sigma_rv=vol))
        return evs

    def simulate_fill(self, side: int, order_price: float, ev: MarketEvent,
                      queue_ahead: Optional[float] = None):
        """v5 (C1): fill mechanics for a RESTING post-only order, at ANY latency.

        The v4 pre-check (post-only cross rejection whenever latency > 0) was a strict
        SUPERSET of every fill branch below it — at lat 65/120ms this function could
        never return True (probe: 0/1400 non-crossing maker prices fill), so the
        engine only ever traded through hand-rolled bypass branches that ignored it.

        New contract: ARRIVAL acceptance / post-only rejection is the ENGINE's job (it
        knows whether the order is still in flight — see Aether9ScalpEngine._on_event).
        This method answers exactly one question for an ACCEPTED resting order: did
        the tape trade at/through our quote after the queue ahead of us was
        exhausted? Fill price is always OUR quote (maker fill).

        A buy fills when the tape prints at/below our bid or the ask collapses onto
        it (someone hits our level); a sell mirrors. The queue condition (people
        ahead of us must be served first) is checked on the trade volume."""
        qa = self.queue_ahead if queue_ahead is None else queue_ahead
        vol = max(0.0, float(ev.volume))
        if side > 0:
            through = (ev.price <= order_price) or (0 < ev.ask <= order_price)
            if through and (qa <= 0 or vol >= qa):
                return (True, order_price)
        else:
            through = (ev.price >= order_price) or (ev.bid >= order_price > 0)
            if through and (qa <= 0 or vol >= qa):
                return (True, order_price)
        return (False, order_price)

    def step_queue(self, queue_ahead: float, ev: MarketEvent):
        """FIFO depletion + latency head-start: volume plus a min-latency jump decays the queue."""
        qa = max(0.0, float(queue_ahead))
        decay = min(qa, max(0.0, float(ev.volume)) + self.cfg.min_latency_ms)
        return (qa - decay, decay)

    def taker_slippage(self, mid: float, side: int, volatility: float = 0.001) -> float:
        return mid * (1 + side * max(0.0, volatility * 0.5 + self.latency_ms / 1e6))


# =====================================================================================
# SECTION 12: BENCHMARK — all regimes x latencies, in-memory, deterministic
# =====================================================================================


def run_benchmark(n: int = 4000) -> dict:
    regimes = ["absorption_reversion", "mixed_realistic", "toxic_informed_sweep",
               "idle_funding_carry", "bar_proxy_ohlcv"]
    latencies = [0, 65, 120]
    results = []
    for regime in regimes:
        for lat in latencies:
            sim = TortureMarketSimulator()
            sim.set_latency(lat)
            evs = sim.generate(n, regime=regime)
            eng = Aether9ScalpEngine(EngineConfig())
            eng.attach_simulator(sim)
            for e in evs:
                eng.on_event(e)
            s = eng.summary()
            results.append({
                "regime": regime,
                "latency_ms": lat,
                "events": n,
                "seed": sim.cfg.seed,
                # v5 (m1): submitted = gate_hits — the old gate_hits + postonly_rejections
                # double-counted every rejected placement (they were already gate_hits).
                "submitted": eng.stats["gate_hits"],
                "filled": s["entries"],
                "entries": s["entries"],
                "postonly_rejections": eng.stats["postonly_rejections"],
                "requotes": s["requotes"],
                "taker_entries": s["taker_entries"],
                "spread_vetoes": s["spread_vetoes"],
                "funding_vetoes": s["funding_vetoes"],
                "days": s["days"],
                "on_event_errors": s["on_event_errors"],
                "trades": s["trades"],
                "win_rate": s["win_rate"],
                "alpha_pnl": s["alpha_pnl"],
                "profit_factor": s["profit_factor"],
                "sharpe": s["sharpe"],
                "max_drawdown": s["max_drawdown"],
                "shield_carry_pnl": s["shield_carry_pnl"],
                "beta": s["beta"],
                "vpin": s["vpin"],
                "coroner_codes": s["coroner_codes"],
                "quarantine_state": s["quarantine_state"],
                "halt_reason": eng.quarantine.halt_reason,
                "micro_live_ready": s["micro_live_ready"],
            })
    return {"n": n, "regimes": regimes, "latencies": latencies, "results": results}


# =====================================================================================
# SECTION 13: CLI
# =====================================================================================


def main() -> None:
    p = argparse.ArgumentParser(description="AETHER-9 v5.0 — Unified Microstructure Scalping Engine")
    p.add_argument("--events", type=int, default=3000)
    p.add_argument("--latency", type=int, default=65)
    p.add_argument("--capital", type=float, default=10000.0)
    p.add_argument("--regime", default="mixed")
    p.add_argument("--benchmark", action="store_true",
                   help="run the full torture benchmark (all regimes x latencies) instead of a single run")
    a = p.parse_args()
    if a.benchmark:
        print(json.dumps(run_benchmark(a.events), indent=2, default=str))
        return
    cfg = EngineConfig(capital=a.capital)
    sim = TortureMarketSimulator()
    sim.set_latency(a.latency)
    evs = sim.generate(a.events, regime=a.regime)
    eng = Aether9ScalpEngine(cfg)
    eng.attach_simulator(sim)
    for e in evs:
        eng.on_event(e)
    print(json.dumps(eng.summary(), indent=2, default=str))


if __name__ == "__main__":
    main()
