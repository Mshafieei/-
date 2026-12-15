#!/usr/bin/env python3
"""Frontier arms: EXP gates + regime-honest breath bands.

  BR1  EXP gates + breath [0.12,0.35]/[0.10,0.30] + TAKER 13bps
  BR2  same + MAKER 4bps
Isolates: with geometry that fits the current low-vol regime, does anything
survive the gatekeeper cost-veto at 13bps? at 4bps?"""
from __future__ import annotations
import json, os, sys
from pathlib import Path
sys.path.insert(0, "/tmp/ab")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import ab_gates as H
import ab_extra as E

BR = {
    "fovea": {"focus_threshold": 0.08,
              "vrc": {"min_edge": 0.06, "min_z": 0.8, "cost_gate_mult": 1.0,
                      "ic_block_ratio": 0.0},
              "scale_persist": 0},
    "trigger": {"theta_hi": 0.10},
    "maestro": {"cadence": {"enabled": False}},
    "assayer": {"probe": {"after_bars": 20}},
    "breath": {"min_sl_pct": 0.12, "max_sl_pct": 0.35,
               "min_tp_pct": 0.10, "max_tp_pct": 0.30},
}
H.ARMS = {
    "BR1": {"label": "EXP gates + regime breath + TAKER 13bps", "ovr": BR},
    "BR2": {"label": "EXP gates + regime breath + MAKER 4bps",
            "ovr": {**BR, "account": {"fee_bps": 2, "slippage_bps": 0.0}}},
}

def main():
    print("FRONTIER ARMS on the same tape:", flush=True)
    all_res = {}
    for arm in H.ARMS:
        print(f"ARM {arm}: {H.ARMS[arm]['label']}", flush=True)
        all_res[arm] = {}
        for sym in H.SYMBOLS:
            candles = H.load_candles(sym)
            all_res[arm][sym] = H.replay(arm, sym, candles)
    Path("/tmp/ab/results/frontier_results.json").write_text(
        json.dumps(all_res, indent=1, default=str))
    print("\nsaved: /tmp/ab/results/frontier_results.json")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
