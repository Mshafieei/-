#!/usr/bin/env python3
"""gen_experiment_config.py — derive configs/live-experiment.json (the
bug-hound diagnostic arm) from configs/live.json. NEVER touches live.json.

Overrides (2026-12-13 no-trade/sync audit, agent-A ranking):
  fovea.focus_threshold     0.20 -> 0.12  (diagnostic-only quality gate)
  fovea.vrc.cost_gate_mult  1.3  -> 1.0  (honest 13 bps; no 30% stacking)
  fovea.vrc.min_z           1.5  -> 1.2  (~P90 of the measured |z| dist)
  assayer.probe.after_bars  50   -> 20   (probe reachable in short sessions)

The LIVE engine keeps configs/live.json untouched; this arm runs fully
isolated: ENNEAD_RUNS_ROOT=runs/exp journals/ledger, ennead/live-exp/ state.
"""
import json
import time

SRC = "/home/z/my-project/ennead/configs/live.json"
DST = "/home/z/my-project/ennead/configs/live-experiment.json"

OVERRIDES = {
    "fovea.focus_threshold": 0.12,
    "fovea.vrc.cost_gate_mult": 1.0,
    "fovea.vrc.min_z": 1.2,
    "assayer.probe.after_bars": 20,
}


def setp(d, dot, val):
    """Set a dotted path; honours a verbatim flat key if one exists."""
    if dot in d:
        d[dot] = val
        return
    cur = d
    for p in dot.split(".")[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[dot.split(".")[-1]] = val


def getp(d, dot):
    cur = d
    for p in dot.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def main():
    d = json.load(open(SRC, encoding="utf-8"))
    before = {k: getp(d, k) for k in OVERRIDES}
    for k, v in OVERRIDES.items():
        setp(d, k, v)
    d["_experiment"] = {
        "note": "bug-hound diagnostic arm ONLY — never the live config",
        "base": "configs/live.json",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overrides": OVERRIDES,
    }
    with open(DST, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
    print("WROTE", DST)
    for k in OVERRIDES:
        print("  %s: %r -> %r" % (k, before[k], getp(d, k)))
    f = d.get("fovea", {})
    print("  fovea has vrc dict:", isinstance(f.get("vrc"), dict))
    print("  assayer.probe:", json.dumps(d.get("assayer", {}).get("probe", {})))


if __name__ == "__main__":
    main()
