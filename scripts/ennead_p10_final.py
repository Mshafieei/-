#!/usr/bin/env python3
"""P10 final: maximize sustained trade count with softened paper guards."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[0]))

from ennead_cadence_calib import SYMBOLS, fetch, run_profile

BASE = Path(__file__).resolve().parents[1]

P10 = {
    # entry: P50-ish threshold, machine-gun re-arm
    "fovea.focus_threshold": 0.30,
    "fovea.cooldown_bars": 1,
    "fovea.conflict_gap_bars": 1,
    "fovea.ttl_bars": 6,
    # desire: single detection fires
    "trigger.theta_hi": 0.33,
    "trigger.theta_lo": 0.09,
    "trigger.refractory_bars": 1,
    # exits: fast recycle, some room for the thesis
    "echo.max_hold_bars": 8,
    "echo.eval_period": 2,
    "echo.exit_support": 0.45,
    "echo.freshness_bars": 3,
    "echo.stale_decay": 0.85,
    # tight SL (small losses), TP floor above round-trip cost
    "breath.adverse_p": 90,
    "breath.favorable_p": 80,
    "breath.min_sl_pct": 0.12,
    "breath.max_sl_pct": 0.8,
    "breath.min_tp_pct": 0.22,
    "breath.max_tp_pct": 3.0,
    "breath.migrate_every": 5,
    "breath.shock_mult": 2.5,
    # economics: tiny risk, small notional
    "gatekeeper.risk_per_trade_pct": 0.10,
    "gatekeeper.max_notional_x": 1.2,
    # paper-lab guards: present but not crippling
    "maestro.daily_loss_halt_pct": 15.0,
    "maestro.tilt_halt_losses": 10,
    "maestro.tilt_cooldown_bars": 8,
    "maestro.cadence.target_trades_per_hour": 10.0,
    "maestro.cadence.review_every_bars": 4,
    "maestro.cadence.theta_floor": 0.26,
    "immune.max_open_bars": 25,
}


def main() -> int:
    base_cfg = json.loads((BASE / "ennead/configs/live.json").read_text())
    print("fetching real 1m klines ...")
    data = {sym: fetch(sym, 1000) for sym in SYMBOLS}
    res = run_profile("P10-final", base_cfg, P10, data)

    # cadence curve: trades in each 60-bar hour bucket (all symbols pooled)
    import copy
    from ennead.core.config import Config
    from ennead.engine import EnneadEngine
    from ennead_cadence_calib import ListFeed, deep_set

    cfg = copy.deepcopy(base_cfg)
    for p, v in P10.items():
        deep_set(cfg, p, v)
    deep_set(cfg, "scribe.journal_dir", "/tmp/ennead-cal/P10-curve")
    config = Config(cfg)
    hourly = {}
    for sym in SYMBOLS:
        engine = EnneadEngine(config, ListFeed(data[sym]))
        report = engine.run()
        for t in report["trades"]:
            hour = t.get("entry_idx", 0) // 60
            hourly[hour] = hourly.get(hour, 0) + 1
    print("hourly trade count (5 symbols pooled):")
    for h in sorted(hourly):
        print(f"  hour {h:2d}: {hourly[h]:3d} trades")
    total = sum(hourly.values())
    print(f"  TOTAL: {total} over {max(hourly)+1 if hourly else 0} hours "
          f"({total/max(1,(max(hourly)+1) if hourly else 1):.1f}/hour pooled)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
