# 06 — Algo and Automation: Building Systems That Do Not Lie to You

This file covers algorithmic trading infrastructure for crypto futures: API integration, backtesting methodology, Pine Script for alerts, automation pitfalls, regime detection, and execution algorithms. The thesis: **automation removes the psychological burden of execution but introduces a new class of failure modes** — overfitting, lookahead bias, slippage underestimation, and regime change. A good algo trader is a skeptic, not an evangelist.

## Table of Contents

1. Python API Integration Patterns
2. Rate Limiting and Reconnection Handling
3. Backtesting Methodology — The Discipline
4. Backtest Biases — Lookahead, Survivorship, Slippage
5. Walk-Forward Analysis
6. Pine Script Patterns for Alerts
7. Regime Detection — Volatility, Trend, Funding
8. Execution Algorithms — TWAP, Iceberg, Post-Only
9. The Automation Anti-Patterns Catalog
10. When to Automate and When to Trade Discretionarily

---

## 1. Python API Integration Patterns

Crypto exchanges provide REST APIs for orders and account state, and WebSocket APIs for real-time market data. Most traders use Python via CCXT (a unified library) or via native exchange SDKs.

### CCXT — the unified option

CCXT is an open-source library that provides a unified interface to 100+ exchanges. For a trader working across Binance, Bybit, OKX, and Hyperliquid, CCXT abstracts the per-exchange differences:

```python
import ccxt

binance = ccxt.binance({
    'apiKey': 'YOUR_KEY',
    'secret': 'YOUR_SECRET',
    'options': {'defaultType': 'future'}  # USD-M futures
})

bybit = ccxt.bybit({
    'apiKey': 'YOUR_KEY',
    'secret': 'YOUR_SECRET',
})

# Same code for both exchanges
ticker_binance = binance.fetch_ticker('BTC/USDT:USDT')
ticker_bybit = bybit.fetch_ticker('BTC/USDT:USDT')
```

**Pros of CCXT:**
- One API to learn across exchanges
- Active maintenance, frequent updates
- Handles many edge cases (rate limits, error retries, etc.)

**Cons of CCXT:**
- Slight latency overhead vs native SDKs
- Lags behind exchange API changes (you might wait days for new endpoints)
- Less complete coverage for new exchanges (Hyperliquid was added later)

### Native SDKs — the performance option

For latency-sensitive strategies (market making, scalping), use native SDKs:
- **Binance**: `python-binance` package or direct REST/WS
- **Bybit**: `pybit` package
- **OKX**: `okx-python` package
- **Hyperliquid**: `hyperliquid-python-sdk`

Native SDKs give you the lowest latency and most up-to-date features. The cost: you write exchange-specific code that does not transfer.

### The recommended hybrid

Use **CCXT for everything except latency-critical paths** (data fetching, account state, non-HFT orders). Use native SDKs only for the latency-sensitive bits. This balances code portability with performance where it matters.

### Authentication patterns

- **API key + secret** (most exchanges) — store in environment variables, never in code
- **API key + secret + passphrase** (OKX) — three-piece auth
- **Wallet signature** (Hyperliquid) — sign requests with your L1 private key

**Security rule:** API keys never go in git. Use environment variables or a secrets manager. Restrict API key permissions to exactly what the strategy needs (e.g., no withdrawal permission for a trading-only key).

---

## 2. Rate Limiting and Reconnection Handling

Production trading bots must handle rate limits and connection failures. These are not edge cases — they are the steady state of crypto exchange APIs.

### Rate limits

Each exchange publishes rate limits. Exceeding them triggers HTTP 429 (Too Many Requests) or temporary IP bans. Strategies must self-throttle.

**Binance Futures rate limits (approximate):**
- 2400 request weight per minute (varies by endpoint)
- Order rate: 300 orders per 10 seconds, 100,000 orders per 24 hours
- WebSocket connection limit: 5 connections per 5 minutes per IP

**Bybit rate limits:**
- 120 requests per second for public endpoints
- 50-600 requests per second for private endpoints (varies by tier)

**Implementation pattern:**

```python
import time
from collections import deque

class RateLimiter:
    def __init__(self, max_requests, window_seconds):
        self.max_requests = max_requests
        self.window = window_seconds
        self.requests = deque()
    
    def wait(self):
        now = time.time()
        while self.requests and self.requests[0] < now - self.window:
            self.requests.popleft()
        if len(self.requests) >= self.max_requests:
            sleep_time = self.window - (now - self.requests[0])
            time.sleep(max(0, sleep_time))
        self.requests.append(time.time())
```

### WebSocket reconnection

WebSocket connections drop. Network blips, exchange maintenance, server restarts — all cause disconnections. A production bot must:

1. **Detect disconnection** — heartbeat monitoring or message timeouts
2. **Reconnect with backoff** — exponential backoff (1s, 2s, 4s, 8s, max 60s)
3. **Resubscribe** — re-send all subscription messages
4. **Re-sync state** — re-fetch positions, orders, balances to catch anything missed during the disconnect

**Anti-pattern:** Many naive bots assume the WebSocket stays up. They do not detect disconnections until they realize they are trading on stale data. Always implement explicit connection health checks.

### Order acknowledgment latency

When you place an order via REST, you receive an acknowledgment (filled / pending / rejected). This takes 50-500ms depending on exchange load. During this window, your bot does not know the order status. A naive bot might place duplicate orders because it thinks the first one failed.

**Pattern:** Use order client IDs (every exchange supports them) so you can idempotently check order status. Never place a second order for the same client ID — wait for acknowledgment.

---

## 3. Backtesting Methodology — The Discipline

A backtest simulates a strategy on historical data. The output is equity curve, performance metrics, and trade log. **The discipline is in making the backtest honest, not in making the strategy look good.**

### The minimum viable backtest

A futures backtest must include:
1. **OHLCV data** — Open/High/Low/Close/Volume per bar (1m, 5m, 1h, etc.)
2. **Strategy logic** — entry and exit rules
3. **Transaction costs** — taker fees (default 0.05%), maker fees (default 0.02%)
4. **Slippage model** — at minimum, a fixed slippage assumption (e.g., 1 tick per order)
5. **Funding payments** — for trades held across funding intervals
6. **Execution model** — when does the order fill? At next bar open is conservative; at bar close is optimistic (often invalid).

### The bundled backtest engine

The skill ships `scripts/backtest_engine.py` — a minimal but rigorous backtesting framework that models all of the above. It is intentionally minimal (no exotic dependencies) so you can extend it for your specific needs.

### Performance metrics — what to report

A complete backtest reports:

- **CAGR** (Compound Annual Growth Rate) — annualized return
- **Sharpe ratio** — return / volatility (annualized). Sharpe > 1 is decent, > 2 is good, > 3 is suspicious (overfit)
- **Sortino ratio** — return / downside volatility. More meaningful than Sharpe for fat-tailed strategies
- **Maximum drawdown** — peak-to-trough equity decline
- **Calmar ratio** — CAGR / max drawdown. > 1 is decent
- **Profit factor** — gross profits / gross losses. > 1.5 is decent
- **Expectancy** — average R-multiple per trade (see `references/04-risk-and-position-sizing.md` §5)
- **Win rate** — fraction of trades that were profitable
- **Average win / average loss** — payoff ratio
- **Number of trades** — for statistical significance
- **Longest losing streak** — for psychological preparation

A backtest that reports only CAGR is hiding the risk. A backtest that reports all of the above gives you the picture.

### The minimum sample size

A backtest with 30 trades tells you almost nothing. The variance is too high. Aim for:
- 100+ trades minimum for a single setup
- 300+ trades for confidence in the metrics
- Multiple years of data including at least one bear market, one bull market, one chop market

If your backtest spans only a bull market, your strategy is bull-market-fitted and will likely fail in a bear market.

---

## 4. Backtest Biases — Lookahead, Survivorship, Slippage

Backtests lie when biases inflate performance. The three big biases:

### Lookahead bias

**Definition:** The strategy uses information that would not have been available at the time of the trade.

**Common sources:**
- Using "today's close" to compute an indicator that should be computed on "yesterday's close"
- Using data from a future bar to inform the current bar's decision (e.g., bar's high/low for the bar you are trading on)
- Using "current" fundamentals (e.g., today's funding rate) to inform a decision in a past bar
- Survivorship bias in tickers (using Coinbase's listed coins today as the universe for 2020 — coins that delisted in 2022 are missing)

**Detection:** Audit the strategy code. For each input to the entry signal, ask: "Was this data available before the entry bar's open?" If not, it is lookahead bias.

**Fix:** Use only lagged data. If you compute indicator X on bar N, you can only use it for entries on bar N+1 or later.

### Survivorship bias

**Definition:** The backtest universe includes only assets that survived to the present. Failed / delisted assets are excluded.

**Impact in crypto:** Many altcoin backtests show great returns because they exclude the dozens of altcoins that crashed 90%+ and were delisted. A "buy the top 10 altcoins" strategy backtested on today's top 10 looks great — but at the time, those 10 were not the top 10.

**Fix:** Use historical universe snapshots. At each point in time, include only the assets that were listed and in the top 10 *at that time*.

### Slippage underestimation

**Definition:** The backtest assumes you can fill at the bar's close (or open). In reality, your order pushes the market against you, especially for larger sizes.

**Impact:** Backtests typically overstate returns by 30-100% due to slippage. A "5R" strategy backtested without slippage often becomes a 2-3R strategy in live trading.

**Fix:** Model slippage explicitly. At minimum, assume 1-2 ticks of slippage per order. Better: model slippage as a function of order size relative to bar volume (large orders relative to bar volume get worse slippage).

### Funding underestimation

**Definition:** The backtest does not model funding payments, or models them inaccurately.

**Impact:** For overnight positions, funding can be 5-20% of gross PnL. Strategies that hold overnight and ignore funding look profitable but lose money live.

**Fix:** Apply historical funding rates at each funding interval. The bundled backtest engine includes this.

### Overfitting

**Definition:** The strategy is tuned to historical noise rather than signal. It performs great in the backtest and fails in live trading.

**Symptoms:**
- Sharpe ratio > 3 (real-world strategies rarely exceed 2)
- Strategy with 10+ parameters (more parameters = more overfit)
- Specific entry times (e.g., "enter at 14:32 UTC") that have no economic rationale
- Performance drops dramatically when you slightly perturb the parameters

**Fix:**
- Limit parameters (3-5 is a reasonable max for a single strategy)
- Use walk-forward analysis (see §5)
- Test on out-of-sample data
- Be skeptical of any backtest result

---

## 5. Walk-Forward Analysis

Walk-forward analysis (WFA) is the gold standard for evaluating strategy robustness. It splits historical data into "in-sample" (training) and "out-of-sample" (test) windows.

### The WFA process

1. **Choose a training window and test window** — e.g., 6 months training, 1 month testing
2. **Optimize parameters on the training window** — find the best parameters
3. **Apply those parameters to the test window** — measure performance
4. **Roll forward** — train on the next 6 months (overlapping the previous test), test on the next month
5. **Concatenate all test window results** — this is your out-of-sample performance

If out-of-sample performance is materially worse than in-sample, the strategy is overfit. If they are similar, the strategy is robust.

### What "similar" means

- **Out-of-sample Sharpe within 30% of in-sample Sharpe** — robust
- **Out-of-sample Sharpe 30-60% lower** — moderately overfit
- **Out-of-sample Sharpe more than 60% lower** — significantly overfit; do not trade live
- **Out-of-sample negative expectancy** — strategy is not robust; do not trade live

### Common WFA errors

- **Too few windows** — WFA with only 2-3 windows has low statistical power. Aim for 5-10+ test windows.
- **Overlapping test windows** — If test windows overlap, your out-of-sample performance is correlated and overstated.
- **Optimizing on all data, then WFA** — You must WFA *before* any final parameter choice. Optimizing on all data and then "validating" with WFA is circular.

### The honest WFA

A truly honest WFA:
1. Lock the strategy logic and parameter ranges
2. Run WFA without peeking at results
3. Accept the out-of-sample metrics as your expected live performance
4. Subtract 20-30% as a margin for live frictions (slippage, latency, regime change)

If after all this, the strategy is still profitable, it is ready to trade live at small size. **Start at quarter size.** Confirm live performance matches WFA over 50+ trades before scaling up.

---

## 6. Pine Script Patterns for Alerts

Pine Script is TradingView's domain-specific language for indicators and strategies. Most crypto traders use Pine Script to generate alerts that trigger manual or automated execution.

### The alert-to-execution flow

```
Pine Script indicator
    ↓ (alert triggers when condition met)
TradingView webhook (HTTP POST to your server)
    ↓ (server receives webhook, parses JSON)
Your execution script (Python)
    ↓ (places order via exchange API)
Exchange
```

### A minimal Pine Script alert

```pinescript
//@version=5
indicator("Simple OB Reversal", overlay=true)

// Define an OB as a strong move from the last opposite-color candle
move_strength = math.abs(close - close[1]) / close[1]
is_ob = move_strength > 0.01 and close > open and close[1] < open[1]
plotshape(is_ob, title="Bullish OB", style=shape.triangleup, location=location.belowbar)

// Alert condition
alertcondition(is_ob, title="Bullish OB Detected", 
    message='{"action":"ob_detected","direction":"bullish","price":{{close}},"time":{{timenow}}}')
```

### Pine Script limitations

- **No real-time data on lower timeframes** — Pine Script updates on bar close, not tick-by-tick
- **No order execution** — Pine Script generates alerts; another system executes
- **No historical data on multiple timeframes simultaneously** — must use `request.security` which is limited
- **Backtest engine is simplified** — TradingView's strategy tester does not model funding or detailed slippage

For complex strategies, write the backtest in Python (use `scripts/backtest_engine.py`) and use Pine Script only for live alerts.

### Common Pine Script anti-patterns

- **Using `close` for the current bar in entry signals** — `close` is not known until the bar closes. Using it for entry signals intrabar is lookahead bias. Use `close[1]` for "previous bar's close."
- **Repainting indicators** — Indicators that change past values when new bars arrive. Always check by viewing the indicator on historical bars and seeing if the signals stay fixed.
- **Alert spam** — Alert conditions that fire on every bar. Filter to only fire on actual signal changes.

---

## 7. Regime Detection — Volatility, Trend, Funding

A strategy that works in one market regime often fails in another. Regime detection is the practice of classifying the current market state and applying the appropriate strategy.

### Volatility regime

- **ATR (Average True Range)** — measures price volatility. ATR percentile rank over 90 days tells you if volatility is high or low.
- **High volatility regime** — wider stops, smaller position sizes, longer hold times
- **Low volatility regime** — tighter stops, larger position sizes (within risk limits), shorter hold times

### Trend regime

- **ADX (Average Directional Index)** — measures trend strength (not direction). ADX > 25 indicates trending market; ADX < 20 indicates range-bound.
- **Trending regime** — trend-following strategies (buy breakouts, sell breakdowns)
- **Range-bound regime** — mean-reversion strategies (fade extremes, buy support, sell resistance)
- **Transition regime** — strategy ambiguous; stand aside

### Funding regime

- **Balanced funding** (within ±10% annualized) — positioning is not extreme, focus on technicals
- **Extreme funding** (> ±33% annualized) — positioning is overcrowded; consider contrarian setups (see `references/03-fundamentals-and-onchain.md` §8)

### Combining regimes into a strategy filter

```python
def classify_regime(atr_percentile, adx_value, funding_annualized):
    volatility = "high" if atr_percentile > 80 else "low" if atr_percentile < 20 else "normal"
    trend = "trending" if adx_value > 25 else "ranging" if adx_value < 20 else "transition"
    positioning = "extreme_long" if funding_annualized > 33 else \
                  "extreme_short" if funding_annualized < -33 else "balanced"
    
    if trend == "transition" or positioning == "extreme":
        return "stand_aside"
    elif trend == "trending":
        return "trend_following"
    else:  # ranging
        return "mean_reversion"
```

### Why most strategies fail without regime filtering

A trend-following strategy deployed in a range-bound market bleeds slowly via false breakouts. A mean-reversion strategy deployed in a trending market gets run over by the trend. **Most "broken" strategies are not broken — they are deployed in the wrong regime.**

The fix: add a regime filter to your strategy. Only deploy trend-following in trending regimes; only deploy mean-reversion in range-bound regimes. Stand aside in transition regimes. This single addition often transforms a marginal strategy into a profitable one.

---

## 8. Execution Algorithms — TWAP, Iceberg, Post-Only

For orders above 1% of order book depth, naive market orders produce excessive slippage. Execution algorithms split large orders into smaller pieces.

### TWAP (Time-Weighted Average Price)

Splits an order into N equal pieces, executes one piece every T seconds. Target: average fill price over the time window.

**Use case:** Large market orders where you want average execution over a period, not instantaneous fill.

**Implementation:**
```python
def twap_order(exchange, symbol, side, total_size, num_slices, interval_seconds):
    slice_size = total_size / num_slices
    for i in range(num_slices):
        exchange.create_order(symbol, 'market', side, slice_size)
        time.sleep(interval_seconds)
```

### Iceberg (post-only limit with refresh)

Places a small limit order at the best bid/ask. When filled, places another. When the order book moves away, cancels and re-posts at new best.

**Use case:** Large orders where you want maker fees (rebate on some exchanges) and minimal market impact.

**Implementation pattern:**
```python
def iceberg_order(exchange, symbol, side, total_size, visible_size):
    remaining = total_size
    while remaining > 0:
        order = exchange.create_order(symbol, 'limit', side, 
            min(visible_size, remaining), 
            get_best_price(exchange, symbol, side))
        # Wait for fill or cancel after timeout
        ...
        remaining -= filled_amount
```

### Post-Only orders

A post-only limit order is rejected if it would cross the spread (i.e., execute immediately as a taker order). It only rests on the book as a maker.

**Use case:** When you want maker fees specifically and are willing to wait for fills.

**Exchanges:** Binance, Bybit, OKX all support post-only flags. Hyperliquid supports it via the "GTX" order type.

### When to use execution algorithms

- Orders > 1% of order book depth: use TWAP or iceberg
- Orders during high volatility: use TWAP to average over time
- Orders in illiquid tickers: always use iceberg or TWAP
- Maker fee capture: use post-only

For small orders (< 0.5% of book depth), market orders are fine. The slippage is minimal.

---

## 9. The Automation Anti-Patterns Catalog

Common mistakes in automated trading systems:

### Anti-pattern 1: No dry-run mode

A bot that goes straight to live trading without a dry-run mode (paper trading) is a bot that will eventually place a real-money order it did not intend to. Always implement a dry-run mode that simulates orders without sending them. Trade the dry-run for at least 2 weeks before going live.

### Anti-pattern 2: Hardcoded parameters

Parameters (tickers, risk %, leverage) hardcoded in the bot. When you want to change them, you modify the code, restart the bot, and risk a config error. Use a config file (YAML, JSON) loaded at startup. Validate the config before trading.

### Anti-pattern 3: No position reconciliation

The bot thinks it has position X. The exchange says it has position Y. This happens after restarts, network failures, or manual interventions. The bot must reconcile its internal state with the exchange's state on startup and periodically.

```python
def reconcile_positions(exchange, internal_state):
    exchange_positions = exchange.fetch_positions()
    for pos in exchange_positions:
        if pos['symbol'] not in internal_state:
            log_warning(f"Exchange has position {pos['symbol']} not in internal state")
            # Decide: close, hold, alert human
```

### Anti-pattern 4: Logging to nowhere

Bots that print to stdout but do not save logs to a file. When something goes wrong at 3 AM, you have no record. Log to a file with rotation (e.g., `logging.handlers.RotatingFileHandler`). Log every order, every fill, every error.

### Anti-pattern 5: No kill switch

A bot without a kill switch (a way to stop all trading immediately) is a bot that can run away. Implement a kill switch:
- File-based (presence of `/tmp/KILL_SWITCH` file stops the bot)
- HTTP-based (an endpoint that stops the bot)
- API-based (cancel all orders button)

### Anti-pattern 6: Retry loops without backoff

When the exchange API returns an error, the naive bot retries immediately. The exchange, already under load, returns another error. The bot retries again. Eventually the IP is banned. Implement exponential backoff on retries.

### Anti-pattern 7: No alerting

Bots that fail silently. You wake up to find the bot stopped 6 hours ago and you missed the trades. Send alerts (Telegram, Discord, email) on:
- Bot startup / shutdown
- Errors
- Significant events (large loss, position open/close, daily summary)

### Anti-pattern 8: Trading during known volatility

A bot that does not check the economic calendar before trading. Trading during CPI or FOMC releases often produces slippage that breaks the strategy. Pause the bot during known high-impact events.

---

## 10. When to Automate and When to Trade Discretionarily

Automation is not always the right choice. Some strategies benefit from human judgment; others require automation.

### Automate when

- **The strategy is rule-based** — clear entry/exit conditions that can be coded
- **The strategy is high-frequency** — too fast for human execution
- **The strategy requires discipline** — automated stops and position sizing prevent psychological lapses
- **The strategy trades overnight** — humans need sleep
- **The strategy has been backtested thoroughly** — you have confidence in the rules

### Trade discretionarily when

- **The strategy requires multi-source judgment** — combining technical, fundamental, and news
- **The strategy is low-frequency** — 1-5 trades per week
- **The strategy requires reading market context** — e.g., "is this market in a regime where breakouts work?"
- **The strategy is being developed** — you do not yet know the rules well enough to code them

### The hybrid approach

Most professional traders use a hybrid: automated execution of discretionary signals. The trader identifies the setup; the bot handles order placement, sizing, and stop management. This captures the best of both worlds: human judgment for setup identification, machine discipline for execution.

### The danger of premature automation

Automating a strategy before you understand it manually is dangerous. You will optimize the parameters to historical noise without understanding why they work. The strategy will fail in live trading and you will not know why.

**Recommended progression:**
1. Trade the strategy manually for 50+ trades
2. Journal every trade
3. Identify the rules that produce profitable trades
4. Code the strategy as a backtest
5. Walk-forward analyze
6. Trade it manually alongside the backtest for 20+ trades — confirm the rules match
7. Automate execution (not setup identification)
8. Run automated at quarter size for 50+ trades
9. Scale up if live performance matches expectations

This takes 6-12 months. There is no shortcut. The traders who skip steps blow up their accounts on the first live automation.

---

## Final notes

Algo trading is a powerful tool, but it is not a substitute for the work in `references/04-risk-and-position-sizing.md` and `references/05-trading-psychology.md`. A bot with bad risk math is a fast way to lose money. A bot with bad psychology is a slow way to lose money (because the bot does not have feelings — but you do, watching it lose).

The traders who succeed with automation treat the bot as a tool that executes their well-tested rules. The traders who fail with automation treat the bot as a substitute for thinking. The bot is not a substitute for thinking. The bot is a discipline enforcer.

The next file (`references/07-catastrophic-mistakes.md`) is the skill's signature file — the catalog of every fatal error a futures trader can make. After you finish reading it, you will have the complete vocabulary of futures trading failure. Then `references/08-decision-frameworks.md` gives you the tools to act on that vocabulary in live markets.
