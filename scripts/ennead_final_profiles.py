#!/usr/bin/env python3
"""Final candidate profiles for the high-cadence scalping lab."""
from __future__ import annotations

import copy
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[0]))

from ennead.core.config import Config
from ennead.engine import EnneadEngine
from ennead_cadence_calib import SYMBOLS, ListFeed, deep_set, fetch, run_profile

BASE = Path(__file__).resolve().parents[1]

PROFILES: List[Dict[str, Any]] = [
    {
        "name": "P7-flow-scalper",
        "overrides": {
            # entry: threshold at ~P55 of the real focus distribution
            "fovea.focus_threshold": 0.32,
            "fovea.cooldown_bars": 1,
            "fovea.conflict_gap_bars": 2,
            "fovea.ttl_bars": 8,
            # desire: a single P55+ detection can fire
            "trigger.theta_hi": 0.36,
            "trigger.theta_lo": 0.10,
            "trigger.refractory_bars": 1,
            # exits: room for the thesis, fast silence recycle
            "echo.max_hold_bars": 10,
            "echo.eval_period": 2,
            "echo.exit_support": 0.45,
            "echo.freshness_bars": 4,
            "echo.stale_decay": 0.85,
            # bracket geometry: SL tighter than TP (fix the inverted RR)
            "breath.adverse_p": 95,
            "breath.favorable_p": 85,
            "breath.min_sl_pct": 0.15,
            "breath.max_sl_pct": 1.0,
            "breath.min_tp_pct": 0.25,
            "breath.max_tp_pct": 3.0,
            "breath.migrate_every": 6,
            # economics
            "gatekeeper.risk_per_trade_pct": 0.15,
            "gatekeeper.max_notional_x": 1.5,
            # halt budgets for a high-count lab
            "maestro.daily_loss_halt_pct": 12.0,
            "maestro.tilt_halt_losses": 6,
            "maestro.tilt_cooldown_bars": 15,
            "maestro.cadence.target_trades_per_hour": 8.0,
            "maestro.cadence.review_every_bars": 4,
            "maestro.cadence.theta_floor": 0.28,
            "immune.max_open_bars": 30,
        },
    },
    {
        "name": "P8-flow-scalper-tpbias",
        "overrides": {
            "fovea.focus_threshold": 0.32,
            "fovea.cooldown_bars": 1,
            "fovea.conflict_gap_bars": 2,
            "fovea.ttl_bars": 8,
            "trigger.theta_hi": 0.36,
            "trigger.theta_lo": 0.10,
            "trigger.refractory_bars": 1,
            "echo.max_hold_bars": 12,
            "echo.eval_period": 2,
            "echo.exit_support": 0.42,
            "echo.freshness_bars": 5,
            "echo.stale_decay": 0.88,
            # stronger TP bias: SL at P93, TP at P88 favorable
            "breath.adverse_p": 93,
            "breath.favorable_p": 88,
            "breath.min_sl_pct": 0.15,
            "breath.max_sl_pct": 1.0,
            "breath.min_tp_pct": 0.28,
            "breath.max_tp_pct": 3.0,
            "breath.migrate_every": 6,
            "gatekeeper.risk_per_trade_pct": 0.15,
            "gatekeeper.max_notional_x": 1.5,
            "maestro.daily_loss_halt_pct": 12.0,
            "maestro.tilt_halt_losses": 6,
            "maestro.tilt_cooldown_bars": 15,
            "maestro.cadence.target_trades_per_hour": 8.0,
            "maestro.cadence.review_every_bars": 4,
            "maestro.cadence.theta_floor": 0.28,
            "immune.max_open_bars": 30,
        },
    },
    {
        "name": "P9-flow-max",
        "overrides": {
            "fovea.focus_threshold": 0.30,
            "fovea.cooldown_bars": 1,
            "fovea.conflict_gap_bars": 1,
            "fovea.ttl_bars": 6,
            "trigger.theta_hi": 0.33,
            "trigger.theta_lo": 0.09,
            "trigger.refractory_bars": 1,
            "echo.max_hold_bars": 8,
            "echo.eval_period": 2,
            "echo.exit_support": 0.45,
            "echo.freshness_bars": 3,
            "echo.stale_decay": 0.85,
            "breath.adverse_p": 95,
            "breath.favorable_p": 85,
            "breath.min_sl_pct": 0.15,
            "breath.max_sl_pct": 1.0,
            "breath.min_tp_pct": 0.25,
            "breath.max_tp_pct": 3.0,
            "breath.migrate_every": 5,
            "gatekeeper.risk_per_trade_pct": 0.12,
            "gatekeeper.max_notional_x": 1.2,
            "maestro.daily_loss_halt_pct": 14.0,
            "maestro.tilt_halt_losses": 8,
            "maestro.tilt_cooldown_bars": 12,
            "maestro.cadence.target_trades_per_hour": 12.0,
            "maestro.cadence.review_every_bars": 4,
            "maestro.cadence.theta_floor": 0.26,
            "immune.max_open_bars": 25,
        },
    },
]


def main() -> int:
    base_cfg = json.loads((BASE / "ennead/configs/live.json").read_text())

    print("fetching real 1m klines ...")
    data = {sym: fetch(sym, 1000) for sym in SYMBOLS}
    for sym in SYMBOLS:
        print(f"  {sym}: {len(data[sym])} bars")

    results = []
    for p in PROFILES:
        res = run_profile(p["name"], base_cfg, p["overrides"], data)
        # exit-reason anatomy for the finalists
        cfg = copy.deepcopy(base_cfg)
        for path, value in p["overrides"].items():
            deep_set(cfg, path, value)
        deep_set(cfg, "scribe.journal_dir", f"/tmp/ennead-cal/{p['name']}-x")
        config = Config(cfg)
        reasons: Counter = Counter()
        pnl_by: Dict[str, List[float]] = {}
        for sym in SYMBOLS:
            engine = EnneadEngine(config, ListFeed(data[sym]))
            report = engine.run()
            for t in report["trades"]:
                r = t.get("exit_reason", "?")
                reasons[r] += 1
                pnl_by.setdefault(r, []).append(t.get("pnl", 0.0))
        print("  anatomy:")
        for r, n in reasons.most_common():
            pnls = pnl_by[r]
            print(f"    {r:16s} n={n:4d} avg={sum(pnls)/len(pnls):8.2f} "
                  f"total={sum(pnls):9.2f}")
        results.append(res)

    print("\n=== FINAL RANKING ===")
    for r in sorted(results, key=lambda x: -x["per_hour_per_symbol"]):
        print(f"{r['profile']:24s} trades={r['total_trades']:4d} "
              f"per_h_per_sym={r['per_hour_per_symbol']:5.1f} "
              f"win={r['win_rate']:5.1%} pnl={r['agg_pnl_per_10k']:8.2f} "
              f"halts={len(r['halts'])}")
    out = BASE / "scripts/cadence_final_results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
