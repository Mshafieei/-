#!/usr/bin/env python3
"""ENNEAD v4.5 SCALP-HONEST validation — honest A/B on REAL 1m candles.

Arms (same engine code; the ONLY difference is the config profile, so the
comparison isolates the v4.5 fix package):

  A) v44_baseline — the exact v4.4 live profile: breath 0.55/1.15%,
     shock direction-blind, no profit-lock trail, no IC gate, optimistic SL
     fills, cadence thresholds 0.6/1.5, echo 0.92/4/8/30.
  B) v45_scalp   — live.json v4.5 verbatim: breath 0.38/0.50% + tp_lock
     trail + direction-aware shock + pessimistic SL fills + honest-IC gate
     (0.40) + cost gate 1.3x + cadence 0.4/3.0 cap 0.26 + echo 0.80/2/4/12.

Fix package (AUTOPSY-V45), each traceable to forensic evidence:
  FIX-1 TP reachable        (0.50% floor vs 1.15% that never filled)
  FIX-2 shock direction     (7/7 favorable-bar shock exits donated wins)
  FIX-3 breakeven trail     (half-won trades must never become full losses)
  FIX-4 pessimistic SL fill (gap-through bars filled at the open)
  FIX-5 honest-IC block     (cal_ratio floored at 0.25 = model insolvent)
  FIX-6 fast thesis decay   (~6 bars instead of 15)
  FIX-7 cadence spiral      (never tighten above the calibrated base)

Per symbol: 2000 real 1m bars, 350 warm-up, ~27.5h live. PAPER ONLY.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.core.config import Config  # noqa: E402
from ennead.core.types import Candle  # noqa: E402
from ennead.engine import EnneadEngine  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BARS = 2000
WARMUP = 350
DATA_DIR = BASE / "scripts" / "v43-validation-data"
OUT = BASE / "runs" / "autopsy" / "v45_validation.json"

# v4.4 baseline overrides (the profile that ran live Dec 10-11)
V44 = {
    "breath": {
        "min_sl_pct": 0.55, "max_sl_pct": 1.2, "min_tp_pct": 1.15,
        "max_tp_pct": 2.0, "adverse_p": 90, "favorable_p": 78,
        "migrate_every": 5, "shock_mult": 2.5,
        "tp_lock_frac": 0.0, "shock_direction_aware": 0, "pessimistic_sl_fill": 0,
    },
    "echo": {
        "exit_support": 0.38, "eval_period": 4, "max_hold_bars": 30,
        "freshness_bars": 8, "stale_decay": 0.92,
    },
    "maestro": {"cadence": {
        "target_trades_per_hour": 0.5, "theta_floor": 0.22, "theta_cap": 0.45,
        "tighten_ratio": 1.5, "loosen_ratio": 0.6,
    }},
    "fovea": {"vrc": {"cost_gate_mult": 1.0, "ic_block_ratio": 0.0}},
    "immune": {"catalog": {}},  # neutralize auto-patches for a clean A/B
}


def load_candles(symbol: str) -> List[Candle]:
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
    rows = rows[-BARS:]
    return [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                   low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                   taker_buy=float(r.get("taker_buy", 0.0)), trades=int(r.get("trades", 0)))
            for i, r in enumerate(rows)]


def deep_patch(cfg: dict, overrides: dict) -> None:
    for k, v in overrides.items():
        if isinstance(v, dict):
            deep_patch(cfg.setdefault(k, {}), v)
        else:
            cfg[k] = v


def replay(symbol: str, candles: List[Candle], arm: str) -> Dict[str, Any]:
    cfg = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())
    cfg["engine"]["warmup_bars"] = WARMUP
    if arm == "A_v44_baseline":
        deep_patch(cfg, V44)
        cfg["immune"]["catalog"] = {}  # no auto-patches in the baseline arm
    # arm B: live.json verbatim (v4.5) — also neutralize immune patches for A/B purity
    else:
        cfg["immune"]["catalog"] = {}
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(cfg, tf)
    tf.close()
    config = Config.load(Path(tf.name))
    config.set("scribe.journal_dir", f"runs/autopsy/v45-arms/{symbol}-{arm}")

    def feed() -> Iterator[Candle]:
        yield from candles

    eng = EnneadEngine(config, feed(), log_tag=f"v45:{symbol}:{arm}")
    report = eng.run()
    trades = report["trades"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    live_bars = max(1, len(candles) - WARMUP)
    acc = report["account"]
    fov_m = report["bots"].get("fovea", {}).get("metrics", {})
    br_m = report["bots"].get("breath", {}).get("metrics", {})
    Path(tf.name).unlink()
    pnls = [(t.get("pnl") or 0.0) for t in trades]
    from collections import Counter
    reasons = Counter((t.get("exit_reason") or "?") for t in trades)
    return {
        "symbol": symbol,
        "trades": len(trades),
        "wins": wins,
        "wr": (wins / len(trades)) if trades else None,
        "net": acc["session_pnl"],
        "fees": acc["fees_total"],
        "worst": min(pnls) if pnls else 0.0,
        "best": max(pnls) if pnls else 0.0,
        "avg_r": (sum((t.get("pnl_r") or 0) for t in trades) / len(trades)) if trades else None,
        "tph": len(trades) / (live_bars / 60.0),
        "exit_reasons": dict(reasons),
        "fovea": {
            "vrc_candidates": int(fov_m.get("vrc_candidates", 0)),
            "blocked_cost": int(fov_m.get("vrc_blocked_cost", 0)),
            "blocked_z": int(fov_m.get("vrc_blocked_z", 0)),
            "blocked_edge": int(fov_m.get("vrc_blocked_edge", 0)),
            "blocked_ic": int(fov_m.get("vrc_blocked_ic_dishonest", 0)),
        },
        "breath": {
            "tp_hits": int(br_m.get("tp_hits", 0)),
            "sl_hits": int(br_m.get("sl_hits", 0)),
            "shocks": int(br_m.get("shocks", 0)),
            "favorable_shocks": int(br_m.get("favorable_shocks", 0)),
            "profit_locks": int(br_m.get("profit_locks", 0)),
            "migrations": int(br_m.get("migrations", 0)),
        },
    }


def main() -> int:
    print(f"ENNEAD v4.5 SCALP-HONEST validation — {BARS} real 1m bars/symbol, warmup {WARMUP}\n")
    arms = ["A_v44_baseline", "B_v45_scalp"]
    results: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for sym in SYMBOLS:
        candles = load_candles(sym)
        print(f"[{sym}] {len(candles)} bars "
              f"({time.strftime('%m-%d %H:%M', time.gmtime(candles[0].ts/1000))} -> "
              f"{time.strftime('%m-%d %H:%M', time.gmtime(candles[-1].ts/1000))} UTC)")
        results[sym] = {arm: replay(sym, candles, arm) for arm in arms}

    print()
    hdr = f"{'':24s} {'tr':>4} {'WR':>6} {'net$':>10} {'fees$':>8} {'avgR':>7} {'worst$':>8} {'best$':>8} {'t/h':>5}"
    print(hdr)
    totals = {arm: {"tr": 0, "wins": 0, "net": 0.0, "fees": 0.0, "worst": 0.0, "best": 0.0,
                    "tp": 0, "sl": 0, "locks": 0, "fav_shock": 0, "ic": 0}
              for arm in arms}
    for sym in SYMBOLS:
        for arm in arms:
            r = results[sym][arm]
            wr = f"{r['wr']*100:.0f}%" if r["wr"] is not None else "—"
            ar = f"{r['avg_r']:+.2f}" if r["avg_r"] is not None else "—"
            print(f"{sym+' '+arm:24s} {r['trades']:>4} {wr:>6} {r['net']:>+10.2f} "
                  f"{r['fees']:>8.2f} {ar:>7} {r['worst']:>8.2f} {r['best']:>8.2f} {r['tph']:>5.2f}"
                  f"  exits={r['exit_reasons']}")
            t = totals[arm]
            t["tr"] += r["trades"]; t["wins"] += r["wins"]; t["net"] += r["net"]
            t["fees"] += r["fees"]
            t["worst"] = min(t["worst"], r["worst"]); t["best"] = max(t["best"], r["best"])
            t["tp"] += r["breath"]["tp_hits"]; t["sl"] += r["breath"]["sl_hits"]
            t["locks"] += r["breath"]["profit_locks"]
            t["fav_shock"] += r["breath"]["favorable_shocks"]
            t["ic"] += r["fovea"]["blocked_ic"]
    print()
    for arm in arms:
        t = totals[arm]
        wr = (t["wins"] / t["tr"] * 100) if t["tr"] else 0.0
        print(f"TOTAL {arm:18s} trades={t['tr']:>4}  WR={wr:5.1f}%  net=${t['net']:+,.2f}  "
              f"fees=${t['fees']:,.2f}  worst=${t['worst']:,.2f}  best=${t['best']:,.2f}  "
              f"TP={t['tp']} SL={t['sl']} locks={t['locks']} favShock={t['fav_shock']} icBlock={t['ic']}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"\nsaved: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
