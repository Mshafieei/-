"""Data loading + a deterministic adversarial synthetic feed for research/CI.

Real data contract (one row per event, UTC, monotonic timestamps):

    trades:  ts, price, size, side   (side: +1 buyer-initiated, -1 seller-initiated)
    quotes:  ts, bid, ask, bid_size, ask_size
    l2:      ts, side ('bid'/'ask'), price, size   (multiple rows per ts)

If your exchange gives aggressor flags differently, normalise them to side=+/-1
*before* they reach the engine; the whole edge model depends on that sign.

The synthetic generator is deliberately adversarial and now (v2) contains the
mechanisms the MRC half of the engine needs, so the merged model is actually
exercised end-to-end:

  * regime-switching fair value (chop / trend / absorption / vacuum),
  * an L2 book with 5 levels per side, regime-dependent depth profiles,
    *consumption* of touch depth by aggressive trades and *replenishment*
    with regime-dependent speed (fast in absorption, slow in vacuum),
  * informed imbalance coupled to next-second drift (sign-flipped in
    absorption — the aggressor is wrong there),
  * spread blow-outs, stale-quote seconds, dry trade windows (tape goes
    quiet — the validity gate must refuse to trade),
  * crossed-book protection.

This is a regression harness, NOT a profit claim: the generator contains the
regimes the model trades, so strong results here are expected and say nothing
about live edge.  Replay recorded venue data through the same code path before
any capital decision.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

REQUIRED = {
    "trades": ["ts", "price", "size", "side"],
    "quotes": ["ts", "bid", "ask", "bid_size", "ask_size"],
    "l2": ["ts", "side", "price", "size"],
    "bars": ["ts", "open", "high", "low", "close", "volume"],
}


def _validate(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    missing = [c for c in REQUIRED[kind] if c not in df.columns]
    if missing:
        raise ValueError(f"{kind} is missing columns: {missing}")
    out = df.copy()
    out["ts"] = pd.to_datetime(out["ts"], utc=True)
    out = out.sort_values("ts")
    # Several trades can share a timestamp; only snapshot-style feeds (quotes,
    # l2, bars) are de-duplicated.  Dropping duplicate trade rows biases flow.
    if kind != "trades":
        out = out.drop_duplicates("ts", keep="last")
    if not out["ts"].is_monotonic_increasing:
        raise ValueError(f"{kind} timestamps are not monotonic after sort")
    return out.reset_index(drop=True)


def load_trades(path: str) -> pd.DataFrame:
    return _validate(pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path), "trades")


def load_quotes(path: str) -> pd.DataFrame:
    return _validate(pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path), "quotes")


def load_l2(path: str) -> pd.DataFrame:
    return _validate(pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path), "l2")


def load_bars(path: str) -> pd.DataFrame:
    return _validate(pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path), "bars")


# --------------------------------------------------------------------------- --
# synthetic feed
# --------------------------------------------------------------------------- --
def synthetic_feed(
    n_seconds: int = 3_600,
    start_price: float = 100.0,
    seed: int = 7,
    tick: float = 0.01,
    regime_shifts: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate quotes + trades + l2 with *known* microstructure regimes."""
    rng = np.random.default_rng(seed)
    t = np.arange(n_seconds, dtype=float)

    # --- latent fair value: regime-switching drift + stochastic vol (bps) ---
    drift_bps = np.zeros(n_seconds)
    vol_bps = np.full(n_seconds, 1.5)
    regime = np.zeros(n_seconds, dtype=int)
    seg = 0
    while seg < n_seconds:
        length = int(rng.integers(120, 600))
        kind = int(rng.integers(0, 4)) if regime_shifts else 0
        regime[seg:seg + length] = kind
        if kind == 0:      # chop
            drift_bps[seg:seg + length] = rng.normal(0, 0.10)
            vol_bps[seg:seg + length] = rng.uniform(0.8, 1.3)
        elif kind == 1:    # trend
            drift_bps[seg:seg + length] = rng.choice([-1, 1]) * rng.uniform(0.8, 1.6)
            vol_bps[seg:seg + length] = rng.uniform(1.0, 1.6)
        elif kind == 2:    # absorption
            eps = rng.normal(0.0, 1.0, length)
            push = np.zeros(length)
            for j in range(1, length):
                push[j] = -0.6 * push[j - 1] + eps[j]
            take = min(length, n_seconds - seg)
            drift_bps[seg:seg + take] = push[:take]
            vol_bps[seg:seg + take] = rng.uniform(1.4, 2.2)
        else:              # vacuum
            drift_bps[seg:seg + length] = rng.choice([-1, 1]) * rng.uniform(2.0, 4.0)
            vol_bps[seg:seg + length] = rng.uniform(2.0, 3.5)
        seg += length

    shocks_bps = rng.normal(0.0, 1.0, n_seconds) * vol_bps
    ret_bps = drift_bps + shocks_bps
    fair = start_price * np.exp(np.cumsum(ret_bps) / 1e4)

    # Absorption episodes mean-revert around the level where they began.
    seg = 0
    while seg < n_seconds:
        end = seg + 1
        while end < n_seconds and regime[end] == regime[seg]:
            end += 1
        if regime[seg] == 2:
            anchor = fair[seg]
            k = 0.06
            for i in range(seg + 1, end):
                fair[i] = fair[i] + k * (anchor - fair[i])
        seg = end
    fair = np.maximum(fair, tick * 10)

    # --- regime-dependent book parameters -----------------------------------
    base_spread = np.full(n_seconds, 1.0)      # in ticks
    base_depth = np.full(n_seconds, 40.0)      # size units at the touch
    replenish_k = np.full(n_seconds, 0.20)     # per-second depth recovery rate
    base_spread[regime == 2] = 1.4
    base_depth[regime == 2] = 80.0              # thick book, absorption
    replenish_k[regime == 2] = 0.50             # refills fast -> high resilience
    base_spread[regime == 3] = 2.2
    base_depth[regime == 3] = 8.0               # thin book, vacuum
    replenish_k[regime == 3] = 0.08             # refills slowly -> low resilience
    base_spread[regime == 1] = 0.9

    spread_ticks = np.maximum(1, np.round(base_spread + rng.normal(0, 0.2, n_seconds)))
    mid = np.round(fair / tick) * tick
    bid = mid - spread_ticks * tick / 2
    ask = mid + spread_ticks * tick / 2

    # informed imbalance: couples to next-second drift; sign-flipped in
    # absorption (the aggressor is wrong there and gets faded).
    nxt = np.roll(drift_bps, -1)
    coupling = np.where(regime == 2, -1.0, 1.0)
    imb = np.tanh(coupling * nxt * 1.5 + rng.normal(0, 0.45, n_seconds))

    # trade arrivals (before dry-window masking): Poisson, side tied to imb
    lam = 2.0 + 6.0 * np.abs(imb)
    counts = rng.poisson(lam)

    # dry trade windows: the tape goes quiet long enough that the rolling
    # dry-window check (>= min trades over 30 bars) actually fires
    dry_mask = np.zeros(n_seconds, dtype=bool)
    for _ in range(int(rng.integers(2, 4))):
        s = int(rng.integers(150, max(151, n_seconds - 80)))
        w = int(rng.integers(35, 61))
        dry_mask[s:s + w] = True
    counts = np.where(dry_mask, 0, counts)

    # --- aggressive consumption of touch depth -------------------------------
    # buy aggressors eat the ask touch, sellers eat the bid touch; the book
    # then refills at the regime-dependent rate.  The resilience module has
    # something real to measure.
    depth_scale = base_depth * np.exp(rng.normal(0, 0.10, n_seconds))
    d_bid_pre = depth_scale * (1.0 + imb)
    d_ask_pre = depth_scale * (1.0 - imb)

    buy_units = np.zeros(n_seconds)
    sell_units = np.zeros(n_seconds)
    sizes_all = []
    for i in range(n_seconds):
        if counts[i] == 0:
            sizes_all.append(np.array([]))
            continue
        p_buy = 0.5 + 0.35 * imb[i]
        sides = np.where(rng.random(counts[i]) < p_buy, 1, -1)
        size = rng.exponential(1.0, counts[i]) * (2.0 if regime[i] == 2 else 1.0)
        buy_units[i] = size[sides > 0].sum()
        sell_units[i] = -size[sides < 0].sum()
        sizes_all.append(np.stack([sides, size], axis=1))

    c_ask = np.clip(buy_units / (d_ask_pre + 1e-9), 0.0, 0.85)
    c_bid = np.clip(-sell_units / (d_bid_pre + 1e-9), 0.0, 0.85)

    deficit_ask = np.zeros(n_seconds)
    deficit_bid = np.zeros(n_seconds)
    for i in range(n_seconds):
        if i > 0:
            deficit_ask[i] = deficit_ask[i - 1] * (1.0 - replenish_k[i])
            deficit_bid[i] = deficit_bid[i - 1] * (1.0 - replenish_k[i])
        deficit_ask[i] += c_ask[i] * d_ask_pre[i]
        deficit_bid[i] += c_bid[i] * d_bid_pre[i]
        deficit_ask[i] = min(deficit_ask[i], 0.9 * d_ask_pre[i])
        deficit_bid[i] = min(deficit_bid[i], 0.9 * d_bid_pre[i])
    d_ask = np.maximum(d_ask_pre - deficit_ask, 0.5)
    d_bid = np.maximum(d_bid_pre - deficit_bid, 0.5)

    quotes = pd.DataFrame({
        "ts": pd.to_datetime(t, unit="s", utc=True),
        "bid": bid, "ask": ask,
        "bid_size": d_bid, "ask_size": d_ask,
    })

    # --- L2 snapshots: 5 levels per side -------------------------------------
    # In a vacuum the book ahead of the move is thin and the book behind is
    # thick; elsewhere roughly geometric.
    ahead_thin = 0.18
    behind_thick = 1.45
    lvl_decay = 0.75
    drift_sign = np.sign(drift_bps)
    lv = 5
    rows_ts = np.repeat(t, 2 * lv)
    rows_side = np.tile(np.array(["bid"] * lv + ["ask"] * lv), n_seconds)
    level_pattern = np.tile(np.arange(lv), 2)      # [0..4, 0..4] per second

    px = np.empty(2 * lv * n_seconds)
    sz = np.empty(2 * lv * n_seconds)
    for i in range(n_seconds):
        b0 = bid[i]
        a0 = ask[i]
        # vacuum: thin ahead (ask if moving up), thick behind
        if regime[i] == 3 and drift_sign[i] > 0:
            bid_mult = np.array([behind_thick] + [behind_thick * lvl_decay ** j for j in range(1, lv)])
            ask_mult = np.array([ahead_thin] + [ahead_thin * lvl_decay ** j for j in range(1, lv)])
        elif regime[i] == 3 and drift_sign[i] < 0:
            ask_mult = np.array([behind_thick] + [behind_thick * lvl_decay ** j for j in range(1, lv)])
            bid_mult = np.array([ahead_thin] + [ahead_thin * lvl_decay ** j for j in range(1, lv)])
        else:
            bid_mult = np.array([1.0] + [lvl_decay ** j for j in range(1, lv)])
            ask_mult = np.array([1.0] + [lvl_decay ** j for j in range(1, lv)])
        s = i * 2 * lv
        px[s:s + lv] = b0 - level_pattern[:lv] * tick
        px[s + lv:s + 2 * lv] = a0 + level_pattern[lv:] * tick
        sz[s:s + lv] = np.maximum(d_bid[i] * bid_mult, 0.3)
        sz[s + lv:s + 2 * lv] = np.maximum(d_ask[i] * ask_mult, 0.3)
    l2 = pd.DataFrame({
        "ts": pd.to_datetime(rows_ts, unit="s", utc=True),
        "side": rows_side,
        "price": px,
        "size": sz,
    })

    # --- trades (Poisson arrivals, sub-second jitter) -------------------------
    rows = []
    for i in range(n_seconds):
        if counts[i] == 0:
            continue
        for sides, size in sizes_all[i]:
            side = int(sides)
            px_t = ask[i] if side == 1 else bid[i]
            rows.append((quotes["ts"].iloc[i], px_t, float(size), side))
    trades = pd.DataFrame(rows, columns=["ts", "price", "size", "side"])
    if len(trades):
        trades["ts"] = trades["ts"] + pd.to_timedelta(
            rng.uniform(0, 0.999, len(trades)), unit="s")
        trades = trades.sort_values("ts").reset_index(drop=True)

    # --- spread blow-outs + stale-quote seconds ------------------------------
    blow = rng.choice(n_seconds, size=max(1, n_seconds // 900), replace=False)
    quotes.loc[blow, "ask"] = quotes.loc[blow, "ask"] + 6 * tick
    # stale = a real *gap* in quote arrivals: those seconds emit no quote at
    # all (price carried forward only for marking; validity gate blocks).
    stale = rng.choice(n_seconds, size=max(1, n_seconds // 1200), replace=False)
    quotes = quotes.drop(quotes.index[stale]).reset_index(drop=True)
    # never cross the book after injections
    quotes["ask"] = np.maximum(quotes["ask"], quotes["bid"] + tick)
    quotes["bid"] = np.minimum(quotes["bid"], quotes["ask"] - tick)

    return quotes, trades, l2
