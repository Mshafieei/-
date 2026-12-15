#!/usr/bin/env python3
"""Deep-dive: exit reasons + focus distribution on real candles."""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ennead.core.config import Config
from ennead.core.events import TOPICS
from ennead.core.types import Candle
from ennead.engine import EnneadEngine

sys.path.insert(0, str(Path(__file__).resolve().parents[0]))
from ennead_cadence_calib import SYMBOLS, ListFeed, deep_set, fetch  # noqa: E402

BASE = Path(__file__).resolve().parents[1]

CFG = {
    "fovea.focus_threshold": 0.40,
    "fovea.cooldown_bars": 1,
    "fovea.conflict_gap_bars": 2,
    "fovea.ttl_bars": 8,
    "trigger.theta_hi": 0.42,
    "trigger.theta_lo": 0.10,
    "trigger.refractory_bars": 1,
    "echo.max_hold_bars": 8,
    "echo.eval_period": 2,
    "echo.exit_support": 0.48,
    "echo.freshness_bars": 3,
    "echo.stale_decay": 0.82,
    "breath.min_sl_pct": 0.15,
    "breath.min_tp_pct": 0.22,
    "gatekeeper.risk_per_trade_pct": 0.15,
    "gatekeeper.max_notional_x": 1.5,
    "maestro.daily_loss_halt_pct": 12.0,
    "maestro.tilt_halt_losses": 6,
    "maestro.tilt_cooldown_bars": 15,
    "maestro.cadence.target_trades_per_hour": 15.0,
    "maestro.cadence.review_every_bars": 4,
    "immune.max_open_bars": 30,
}


def main() -> int:
    data = {sym: fetch(sym, 1000) for sym in SYMBOLS}

    # ---- 1. focus distribution through a bare Fovea --------------------
    from ennead.bots.fovea import FoveaBot
    from ennead.core.events import Bus

    print("=== FOCUS DISTRIBUTION (real candles, last 1000 bars) ===")
    all_focus = []
    for sym in SYMBOLS:
        bus = Bus()
        cfg = copy.deepcopy(json.loads((BASE / "ennead/configs/live.json").read_text()))
        for p, v in CFG.items():
            deep_set(cfg, p, v)
        fovea = FoveaBot(bus, Config(cfg))
        focus_series = []
        for c in data[sym]:
            fovea.on_candle(c)
            focus_series.append(fovea._focus)
        all_focus.extend(focus_series[60:])  # skip warmup
        q = sorted(focus_series[60:])
        def pct(p):
            return q[min(len(q) - 1, int(len(q) * p))]
        print(f"  {sym}: P25={pct(0.25):.3f} P40={pct(0.40):.3f} P50={pct(0.50):.3f} "
              f"P60={pct(0.60):.3f} P75={pct(0.75):.3f} P90={pct(0.90):.3f} "
              f"max={q[-1]:.3f}")
    q = sorted(all_focus)
    def pct(p):
        return q[min(len(q) - 1, int(len(q) * p))]
    print(f"  ALL : P25={pct(0.25):.3f} P40={pct(0.40):.3f} P50={pct(0.50):.3f} "
          f"P60={pct(0.60):.3f} P75={pct(0.75):.3f} P90={pct(0.90):.3f}")

    # ---- 2. exit reason + pnl anatomy of the P6 profile -----------------
    print("\n=== P6 ANATOMY (exit reasons / pnl) ===")
    cfg = json.loads((BASE / "ennead/configs/live.json").read_text())
    for p, v in CFG.items():
        deep_set(cfg, p, v)
    deep_set(cfg, "scribe.journal_dir", "/tmp/ennead-anatomy")
    config = Config(cfg)
    reasons: Counter = Counter()
    pnl_by_reason: dict = {}
    for sym in SYMBOLS:
        engine = EnneadEngine(config, ListFeed(data[sym]))
        report = engine.run()
        for t in report["trades"]:
            r = t.get("exit_reason", "?")
            reasons[r] += 1
            pnl_by_reason.setdefault(r, []).append(t.get("pnl", 0.0))
    for r, n in reasons.most_common():
        pnls = pnl_by_reason[r]
        print(f"  {r:16s} n={n:4d} avg_pnl={sum(pnls)/len(pnls):8.2f} "
              f"total={sum(pnls):9.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
