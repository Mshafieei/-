#!/usr/bin/env python3
"""Fovea-VRC probe v2 — threshold/horizon sweep + per-term predictive power.

Questions this answers on REAL 1m candles (2000/symbol):
 1. Per-term IC: correlation of each VRC term (xfer/absorb/mom/imb) and the
    composite score with FORWARD returns at 8/15/30 bars — which terms pay?
 2. cal_ratio at horizons 8/15/30 — where does the markout live?
 3. focus-threshold sweep on the ACTUAL VRC focus distribution (0.20-0.28)
    x gate combos: how many events fire, and what is their NET markout
    (8/15/30-bar fwd ret minus 13bps toll)?

Pure stdlib. Paper only. No lookahead (forward returns are only REPORTED,
never fed back into the decisions).
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Tuple

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.core.config import Config  # noqa: E402
from ennead.core.types import Candle  # noqa: E402
from ennead.bots.fovea import FoveaBot  # noqa: E402
from ennead.core.events import Bus  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BARS = 2000
DATA_DIR = BASE / "scripts" / "v43-validation-data"

_SOURCES = [
    "https://fapi.binance.com/fapi/v1/klines",
    "https://api.binance.com/api/v3/klines",
    "https://data-api.binance.vision/api/v3/klines",
]


def _fetch_page(symbol: str, interval: str, limit: int, end_ms: int | None) -> List[dict]:
    for url in _SOURCES:
        try:
            q = f"symbol={symbol}&interval={interval}&limit={limit}"
            if end_ms:
                q += f"&endTime={end_ms}"
            req = urllib.request.Request(f"{url}?{q}",
                                         headers={"User-Agent": "ennead-vrc-probe2/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            return [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
                     "low": float(r[3]), "close": float(r[4]), "volume": float(r[5]),
                     "trades": int(r[8]), "taker_buy": float(r[9])} for r in doc]
        except Exception:
            continue
    return []


def fetch_klines(symbol: str, total: int = BARS) -> List[Candle]:
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    now = int(time.time() * 1000)
    if cache.exists() and now - int(cache.stat().st_mtime * 1000) < 20 * 60 * 1000:
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
        if len(rows) >= total:
            return _rows_to_candles(rows[-total:])
    rows: List[dict] = []
    end_ms: int | None = None
    while len(rows) < total:
        page = _fetch_page(symbol, "1m", 1000, end_ms)
        if not page:
            break
        page = [r for r in page if int(r["ts"]) + 60_000 <= now]
        if not page:
            break
        rows = page + rows
        end_ms = int(page[0]["ts"]) - 60_000
    if len(rows) >= total:
        rows = rows[-total:]
        cache.write_text("\n".join(json.dumps(r) for r in rows))
    elif cache.exists():
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
    else:
        raise RuntimeError(f"no data for {symbol}")
    return _rows_to_candles(rows[-total:])


def _rows_to_candles(rows: List[Dict[str, Any]]) -> List[Candle]:
    return [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                   low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                   taker_buy=float(r.get("taker_buy", 0.0)), trades=int(r.get("trades", 0)))
            for i, r in enumerate(rows)]


def corr(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 30:
        return float("nan")
    mx = sum(xs) / n
    my = sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 1e-12 or syy <= 1e-12:
        return float("nan")
    return sxy / math.sqrt(sxx * syy)


def run_symbol(symbol: str, candles: List[Candle], cal_horizon: int) -> Dict[str, Any]:
    cfg = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())
    cfg["fovea"]["focus_threshold"] = 99.0  # never fire inside the bot
    cfg["fovea"]["cooldown_bars"] = 0
    cfg["fovea"]["conflict_gap_bars"] = 0
    cfg["fovea"]["vrc"]["cal_horizon_bars"] = cal_horizon
    tf = BASE / "scripts" / "_probe2_cfg.json"
    tf.write_text(json.dumps(cfg))
    config = Config.load(tf)
    bus = Bus()
    bot = FoveaBot(bus, config)
    bot.start()

    n = len(candles)
    closes = [c.close for c in candles]
    per_bar: List[Dict[str, Any]] = [dict() for _ in range(n)]
    for c in candles:
        bot.on_candle(c)
        snap = bot.snapshot()
        v = snap.get("vrc") or {}
        terms = v.get("terms") or {}
        per_bar[c.idx] = {
            "focus": snap["focus"],
            "side": snap["side"],
            "score": v.get("score"),
            "z": v.get("z"),
            "z_valid": v.get("z_valid"),
            "cal_ratio": v.get("cal_ratio"),
            "e_move": v.get("e_move_bps"),
            "xfer": terms.get("xfer"),
            "absorb": terms.get("absorb"),
            "mom": terms.get("mom"),
            "imb": terms.get("imb"),
            "beta_eff": v.get("beta_eff"),
        }
    tf.unlink()

    # ---- per-term IC vs forward returns ----
    out: Dict[str, Any] = {"cal_horizon": cal_horizon}
    for H in (8, 15, 30):
        fwd = []
        for i in range(n):
            j = i + H
            fwd.append((closes[j] / closes[i] - 1.0) * 1e4 if j < n and closes[i] > 0 else None)
        ics: Dict[str, float] = {}
        for key in ("score", "xfer", "absorb", "mom", "imb"):
            xs, ys = [], []
            for i in range(n - H):
                v = per_bar[i].get(key)
                if v is None or fwd[i] is None:
                    continue
                xs.append(float(v))
                ys.append(float(fwd[i]))
            ics[key] = round(corr(xs, ys), 4)
        # markout by |z| bucket: does the z-gated score pay?
        for zmin in (1.0, 1.5):
            mk = []
            for i in range(n - H):
                v = per_bar[i]
                s = v.get("score")
                if s is None or not v.get("z_valid") or abs(v.get("z", 0)) < zmin:
                    continue
                if fwd[i] is None:
                    continue
                mk.append((1 if s > 0 else -1) * fwd[i])
            out[f"ic_H{H}"] = ics
            out[f"zmark_H{H}_z{zmin}"] = {
                "n": len(mk),
                "mean_bps": round(sum(mk) / len(mk), 2) if mk else None,
                "win_pct": round(100 * sum(1 for m in mk if m > 0) / len(mk), 1) if mk else None,
            }

    # ---- event sweep: focus threshold x min_z, net markout of EVENTS ----
    THRESHES = (0.18, 0.20, 0.22, 0.24, 0.26)
    events: Dict[str, Any] = {}
    for thr in THRESHES:
        for zmin in (1.0, 1.5):
            for H in (8, 15, 30):
                fired: List[Tuple[int, int]] = []
                prev = 0.0
                last_fire = -999
                for i in range(n):
                    v = per_bar[i]
                    f = v["focus"]
                    side = v["side"]
                    ok = (v.get("score") is not None and v.get("z_valid")
                          and abs(v.get("z", 0.0)) >= zmin
                          and abs(v.get("score", 0.0)) >= 0.1)
                    if ok and side != 0 and prev < thr <= f and (i - last_fire) >= 2:
                        fired.append((i, side))
                        last_fire = i
                    prev = f
                mks = []
                for i, side in fired:
                    j = i + H
                    if j < n and closes[i] > 0:
                        mks.append(side * (closes[j] / closes[i] - 1.0) * 1e4 - 13.0)
                key = f"thr{thr}_z{zmin}_H{H}"
                events[key] = {
                    "n": len(fired),
                    "net_mean": round(sum(mks) / len(mks), 2) if mks else None,
                    "win_pct": round(100 * sum(1 for m in mks if m > 0) / len(mks), 1) if mks else None,
                }
    out["events"] = events
    return out


def main() -> int:
    print(f"Fovea-VRC probe v2 — per-term IC + event sweep on real 1m bars\n")
    all_out: Dict[str, Any] = {}
    for sym in SYMBOLS:
        candles = fetch_klines(sym)
        all_out[sym] = {}
        for cal_h in (8, 15, 30):
            all_out[sym][f"cal{cal_h}"] = run_symbol(sym, candles, cal_h)
        r8 = all_out[sym]["cal8"]
        print(f"[{sym}] IC@H15: {r8['ic_H15']}  z-markout@H15 z1.0: {r8['zmark_H15_z1.0']}")
        print(f"       z-markout@H30 z1.0: {r8['zmark_H30_z1.0']}  z1.5: {r8['zmark_H30_z1.5']}")
        best = {k: v for k, v in r8["events"].items()
                if v["n"] and v["n"] >= 3 and (v["net_mean"] or -99) > 0}
        print(f"       positive event combos (cal8): {json.dumps(best, ensure_ascii=False)}")
    out = BASE / "runs" / "vrc" / "probe2_results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(all_out, ensure_ascii=False, indent=1))
    print(f"\nsaved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
