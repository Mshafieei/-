#!/usr/bin/env python3
"""Fovea-VRC calibration probe — distributions on REAL 1m candles.

Feeds ONLY the Fovea bot (no engine) over fresh real klines and reports:
  - focus / coherence / clarity distributions (P50/P75/P90/P95)
  - VRC score / z / beta_eff / cal_ratio distributions
  - per-gate block counts (edge / z_warmup / z / cost)
  - detection counts per side at several focus_threshold candidates
  - detection markout quality (net of round-trip) per threshold

Purpose: set fovea.focus_threshold (and sanity-check min_z / cost gate)
BEFORE the full A/B replay. Pure stdlib, paper only, no lookahead.
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterator, List

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.core.config import Config  # noqa: E402
from ennead.core.types import Candle  # noqa: E402
from ennead.bots.fovea import FoveaBot  # noqa: E402
from ennead.core.events import Bus  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BARS = 2000
DATA_DIR = BASE / "scripts" / "v43-validation-data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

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
                                         headers={"User-Agent": "ennead-vrc-probe/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
            return [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]),
                     "low": float(r[3]), "close": float(r[4]), "volume": float(r[5]),
                     "trades": int(r[8]), "taker_buy": float(r[9])} for r in doc]
        except Exception as exc:
            print(f"  [fetch] {url} failed: {exc!r}", file=sys.stderr)
    return []


def fetch_klines(symbol: str, total: int = BARS) -> List[Candle]:
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    now = int(time.time() * 1000)
    if cache.exists() and now - int(cache.stat().st_mtime * 1000) < 30 * 60 * 1000:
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
        print(f"  [{symbol}] using STALE cache ({len(rows)} bars)", file=sys.stderr)
    else:
        raise RuntimeError(f"no data for {symbol}")
    return _rows_to_candles(rows[-total:])


def _rows_to_candles(rows: List[Dict[str, Any]]) -> List[Candle]:
    return [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                   low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                   taker_buy=float(r.get("taker_buy", 0.0)), trades=int(r.get("trades", 0)))
            for i, r in enumerate(rows)]


def pct(vals: List[float], p: float) -> float:
    if not vals:
        return float("nan")
    s = sorted(vals)
    k = min(len(s) - 1, max(0, int(round(p / 100.0 * (len(s) - 1)))))
    return s[k]


def probe(symbol: str, candles: List[Candle]) -> Dict[str, Any]:
    cfg = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())
    cfg["engine"]["warmup_bars"] = 0  # fovea-only: no gatekeeper
    cfg["fovea"]["focus_threshold"] = 99.0  # never fire — we only want distributions
    cfg["fovea"]["cooldown_bars"] = 0
    cfg["fovea"]["conflict_gap_bars"] = 0
    tf = BASE / "scripts" / "_probe_cfg.json"
    tf.write_text(json.dumps(cfg))
    config = Config.load(tf)
    bus = Bus()
    bot = FoveaBot(bus, config)
    bot.start()

    focus_hist: List[float] = []
    score_hist: List[float] = []
    z_hist: List[float] = []
    beta_eff_hist: List[float] = []
    cal_hist: List[float] = []
    emove_hist: List[float] = []
    blocks: Dict[str, int] = {}
    # threshold candidates -> (count_long, count_short) of crossing events
    THRESHES = [0.30, 0.35, 0.40, 0.45, 0.50]
    cross_counts: Dict[float, Dict[str, int]] = {t: {"long": 0, "short": 0} for t in THRESHES}
    prev_focus: Dict[float, float] = {t: 0.0 for t in THRESHES}
    # detection markouts at the live threshold-crossing + gate logic
    markouts: List[float] = []  # net of round-trip, per fired-ish event
    closes = [c.close for c in candles]
    fired_idx_side: List[Any] = []

    for c in candles:
        bot.on_candle(c)
        snap = bot.snapshot()
        v = snap.get("vrc") or {}
        f = snap["focus"]
        focus_hist.append(f)
        for t in THRESHES:
            if snap["side"] != 0 and prev_focus[t] < t <= f:
                cross_counts[t]["long" if snap["side"] > 0 else "short"] += 1
            prev_focus[t] = f
        s = v.get("score")
        if s is not None:
            score_hist.append(float(s))
            z_hist.append(float(v.get("z", 0.0)))
            beta_eff_hist.append(float(v.get("beta_eff", 0.0)))
            cal_hist.append(float(v.get("cal_ratio", 1.0)))
            emove_hist.append(float(v.get("e_move_bps", 0.0)))
        # gate check for fires (mimic _gates order without cooldown)
        ok, reason = bot._vrc_gates_ok()
        if not ok:
            blocks[reason] = blocks.get(reason, 0) + 1
        else:
            blocks["pass"] = blocks.get("pass", 0) + 1
            if snap["side"] != 0 and snap["focus_prev"] < 0.40 <= snap["focus"]:
                fired_idx_side.append((c.idx, snap["side"]))
    # markout of crossing+gate events: fwd 8-bar ret net of 13bps
    for idx, side in fired_idx_side:
        j = idx + 8
        if j < len(closes) and closes[idx] > 0:
            mk = side * (closes[j] / closes[idx] - 1.0) * 1e4 - 13.0
            markouts.append(mk)
    tf.unlink()
    return {
        "focus": {p: round(pct(focus_hist, p), 3) for p in (50, 75, 90, 95)},
        "score_abs": {p: round(pct([abs(x) for x in score_hist], p), 3) for p in (50, 75, 90, 95)},
        "z_abs": {p: round(pct([abs(x) for x in z_hist], p), 3) for p in (50, 75, 90, 95)},
        "beta_eff": {p: round(pct(beta_eff_hist, p), 3) for p in (50, 90)},
        "cal_ratio": {p: round(pct(cal_hist, p), 3) for p in (50, 90)},
        "e_move_bps": {p: round(pct(emove_hist, p), 1) for p in (50, 75, 90)},
        "gate_blocks": blocks,
        "crossings": {str(t): v for t, v in cross_counts.items()},
        "events_at_040": len(fired_idx_side),
        "event_markout_net_bps": {
            "n": len(markouts),
            "mean": round(sum(markouts) / len(markouts), 2) if markouts else None,
            "win": round(100 * sum(1 for m in markouts if m > 0) / len(markouts), 1) if markouts else None,
        },
    }


def main() -> int:
    print(f"Fovea-VRC probe — {BARS} real 1m bars/symbol\n")
    all_out: Dict[str, Any] = {}
    for sym in SYMBOLS:
        candles = fetch_klines(sym)
        r = probe(sym, candles)
        all_out[sym] = r
        print(f"[{sym}] focus P50/75/90/95: {r['focus']}  |score| P50/90: "
              f"{r['score_abs'][50]}/{r['score_abs'][90]}  |z| P90: {r['z_abs'][90]}")
        print(f"       beta_eff P50/90: {r['beta_eff']}  cal P50/90: {r['cal_ratio']}  "
              f"e_move P50/90: {r['e_move_bps'][50]}/{r['e_move_bps'][90]}")
        print(f"       gates: {r['gate_blocks']}")
        print(f"       crossings(threshold->L/S): "
              + " ".join(f"{t}:{v['long']}/{v['short']}" for t, v in r['crossings'].items()))
        print(f"       events@0.40 with VRC gates: {r['events_at_040']}  "
              f"markout net of 13bps: {r['event_markout_net_bps']}")
    out = BASE / "runs" / "vrc" / "probe_results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(all_out, ensure_ascii=False, indent=1))
    print(f"\nsaved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
