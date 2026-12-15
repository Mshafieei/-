#!/usr/bin/env python3
"""v5.3.1 R1 arm — fovea.scale_reset_on_recovery=1 on both frozen windows.

Runs the patched worktree with the FUTURE-LIVE config (live.json as-is +
the single new key) through the SAME child machinery as
ennead_v53_validation.py (do_run), then diffs R1 vs the harness's E1 arm
per (window, symbol) on the decision-path counters. Expected verdict:
IDENTICAL on both tapes — the re-arm only fires after a CoD-192
certificate, and on these windows the W1 budget never exhausts before one
— which proves the key-on config is decision-identical to shipped v5.3
here while arming the death->recovery->re-death escape hatch for the live
run. Any DIFF is a hard stop (do not deploy the key).

Usage (AFTER the full harness ran, so E1 baselines exist):
  python3 scripts/v531_r1_validation.py
"""
import importlib.util
import json
import sys
from pathlib import Path

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

spec = importlib.util.spec_from_file_location(
    "v53h", BASE / "scripts" / "ennead_v53_validation.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

# R1 config = live.json (as-is, v5.3 keys on) + the single new key
cfg = json.loads(h.LIVE_JSON.read_text())
cfg["engine"]["warmup_bars"] = h.WARMUP
cfg.setdefault("fovea", {})["scale_reset_on_recovery"] = 1
h.WORK.mkdir(parents=True, exist_ok=True)
cfg_path = h.WORK / "cfg" / "R1.json"
cfg_path.write_text(json.dumps(cfg, indent=1))

SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
KEYS = ("trades", "net_pnl", "fees_total", "detections",
        "scale_eff_bps", "scale_rescales", "blocked_ic_dishonest",
        "cod_191", "cod_192")

diffs = []
same = 0
for wname, win in h.WINDOWS.items():
    print(f"[R1 window {wname}] {win['data']}")
    for sym in SYMS:
        outdir = win["out"] / "R1" / sym
        h.do_run("R1", sym, str(cfg_path), outdir, win["jroot"], win["data"])
        r1 = json.loads((outdir / "run.json").read_text())
        e1p = win["out"] / "E1" / sym / "run.json"
        if not e1p.exists():
            print(f"  {sym}: NO E1 BASELINE — run the full harness first")
            diffs.append({"where": f"{wname}/{sym}", "fields": ["no_e1_baseline"]})
            continue
        e1 = json.loads(e1p.read_text())
        bad = [k for k in KEYS if r1.get(k) != e1.get(k)]
        jdiff = (r1["journal"]["proposals"], r1["journal"]["opened"]) != \
            (e1["journal"]["proposals"], e1["journal"]["opened"])
        if bad or jdiff:
            diffs.append({
                "where": f"{wname}/{sym}", "fields": bad, "journal_diff": jdiff,
                "r1": {k: r1.get(k) for k in KEYS},
                "e1": {k: e1.get(k) for k in KEYS}})
            print(f"  {sym}: DIFF fields={bad} journal_diff={jdiff}")
        else:
            same += 1
            print(f"  {sym}: identical to E1 "
                  f"(trades={r1['trades']} net={r1['net_pnl']:+.2f} "
                  f"scale={r1['scale_eff_bps']} "
                  f"rescales={r1['scale_rescales']} "
                  f"icBlk={r1['blocked_ic_dishonest']})")

out = {"verdict": "IDENTICAL" if not diffs else "DIFFERS",
       "identical_runs": same, "diff_count": len(diffs), "diffs": diffs,
       "keys_compared": list(KEYS)}
dest = h.WORK / "r1-vs-e1.json"
dest.write_text(json.dumps(out, indent=1, default=str))
print(f"\nR1 vs E1 verdict: {out['verdict']} ({same} identical, "
      f"{len(diffs)} diffs)")
print(f"saved: {dest}")
sys.exit(0 if not diffs else 1)
