# Autonomous Agent Core v2

Standard-library strategy execution core with safe expression compilation, DAG scheduling, bounded market feature buffers, per-symbol FSM, friction gating, convex position sizing, portfolio heat, circuit breaker, and v1-compatible plan-only skill interface. No exchange orders are submitted by SkillExecutor.

## Design and equations
Rules are parsed once with `ast.parse(mode="eval")`; only numeric/boolean/string constants, whitelisted names, arithmetic, comparisons, conditionals, boolean operations and pure `abs/min/max/sqrt/log` calls are accepted. DAG work is O(V+E), with node trace timings. Feature store holds bounded observations; ATR is mean true range over the recent 14 bars, VWAP is volume weighted, OBI=(bid size-ask size)/(sum sizes), and ER=absolute net movement / sum absolute moves.

Friction fraction: `C=2*fee_rate + spread/mid + expected_slippage`. Net EV: `p*target-(1-p)*stop-C`; veto if EV<=0 or `entry*C/abs(entry-stop)>rho_max` (default .19). Linear sizing: `E*r/(stop_distance+entry*C)`. Inverse sizing: `floor(E_coin*r/(contract_value*(abs(1/entry-1/stop)+C/stop)))`. Quanto sizing divides linear unit quantity by multiplier. Hard risk cap is below 1%; default .5%. Portfolio heat defaults to 1.5%; daily realized drawdown breaker defaults to 2%.

## Slow Cortex directive
`regime_directive.json` may contain `{"max_risk_fraction":0.003,"allowed_directions":["long"],"expires_at":1730000000,"signature":"..."}`. Treat signature verification as the caller's responsibility; directives may only tighten caps/restrict direction, never override hard firewall limits.

## Usage
`from trading_interface import TradingController`; call `analyze(symbol, market_data=..., equity=..., risk_pct=...)`. For rule engines use `SafeASTCompiler`, `StrategyDAG`, and `SkillExecutor.evaluate_tick`. TortureMarketSimulator models 150ms latency and one tick adverse entry drift. Run tests with `python -m unittest discover -s tests`.
