#!/usr/bin/env python3
"""Extra diagnostic arms on the SAME tape: map the relaxation frontier.

  EXP  live-experiment overrides verbatim (aggressive end; 4bps maker)
  B1   mid-relaxed TAKER (13bps): halfway between A1 and EXP on the
       binding axes (z 1.0, edge .07, cost_gate 1.0, focus .12,
       theta .14/.05, cadence floor .12 cap .14 target 2/h, probe 30,
       ic_block .25) - toll unchanged.
"""
from __future__ import annotations
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, "/tmp/ab")
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
import ab_gates as H

EXP_OVR = {
    "fovea": {"focus_threshold": 0.08,
              "vrc": {"min_edge": 0.06, "min_z": 0.8, "cost_gate_mult": 1.0,
                      "ic_block_ratio": 0.0},
              "scale_persist": 0},
    "trigger": {"theta_hi": 0.10},
    "maestro": {"cadence": {"enabled": False}},
    "account": {"fee_bps": 2, "slippage_bps": 0.0},
    "assayer": {"probe": {"after_bars": 20}},
}
B1_OVR = {
    "fovea": {"focus_threshold": 0.12,
              "vrc": {"min_edge": 0.07, "min_z": 1.0, "cost_gate_mult": 1.0,
                      "ic_block_ratio": 0.25}},
    "trigger": {"theta_hi": 0.14, "theta_lo": 0.05},
    "maestro": {"cadence": {"theta_floor": 0.12, "theta_cap": 0.14,
                            "target_trades_per_hour": 2.0}},
    "assayer": {"probe": {"after_bars": 30}},
}
H.ARMS = {
    "EXP": {"label": "experiment overrides verbatim (4bps maker)", "ovr": EXP_OVR},
    "B1": {"label": "mid-relaxed taker (13bps toll)", "ovr": B1_OVR},
}

def main():
    H.OUT.mkdir(parents=True, exist_ok=True)
    print("EXTRA ARMS on the same tape:", flush=True)
    all_res = {}
    for arm in H.ARMS:
        print(f"ARM {arm}: {H.ARMS[arm]['label']}", flush=True)
        all_res[arm] = {}
        for sym in H.SYMBOLS:
            candles = H.load_candles(sym)
            all_res[arm][sym] = H.replay(arm, sym, candles)
    out = Path("/tmp/ab/results/extra_results.json")
    out.write_text(json.dumps(all_res, indent=1, default=str))
    print("\nsaved:", out)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
