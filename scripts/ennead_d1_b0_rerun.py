#!/usr/bin/env python3
"""D1 re-validation — re-run the B0 arm (v5.1 worktree, live.json params
untouched) on the PRIMARY v43 tapes after the ceiling-recovery symmetry fix.

Fresh journal/out roots (runs/v51-validation-d1) so the Step-C artifacts stay
pristine. Captures each child's full stdout+stderr so any
'fovea: scale rescaled ... (cal pinned at ceiling|floor)' line can be quoted.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

BASE = Path("/home/z/my-project")
SCRIPT = BASE / "scripts" / "ennead_v51_validation.py"
sys.path.insert(0, str(BASE))

import ennead_v51_validation as V   # noqa: E402  (from scripts/)

OUT_ROOT = BASE / "runs" / "v51-validation-d1"
JOURNAL_ROOT = "runs/v51-validation-d1"

cfgs = V.prepare()                  # regenerates /tmp/v51val configs from live.json
assert "B0" in cfgs

rows = []
for sym in V.SYMBOLS:
    outdir = OUT_ROOT / "B0" / sym
    outdir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(BASE)   # B0 arm == the v5.1 working tree
    env.pop("MYPYPATH", None)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--run", "B0", sym, cfgs["B0"],
         str(outdir), JOURNAL_ROOT, str(V.DATA_DIR)],
        cwd=str(BASE), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    (outdir / "child-output.txt").write_text(proc.stdout)
    if proc.returncode != 0:
        print(f"!! child FAILED {sym} rc={proc.returncode}")
        print(proc.stdout[-4000:])
        raise SystemExit(1)
    lines = [l for l in proc.stdout.splitlines() if l.strip()]
    print(lines[-1])
    rows.append(json.loads((outdir / "run.json").read_text()))

tot = V.agg(rows)
print("\nB0 re-run totals (primary window, post-D1):")
for k in ["trades", "wins", "losses", "net_pnl", "fees_total", "detections",
          "vrc_candidates", "blocked_z", "blocked_ic_dishonest", "blocked_cost",
          "blocked_edge", "quality_floor_blocks", "engine_silent_alerts",
          "cod_190", "cod_191", "scale_rescales", "halts", "patches"]:
    print(f"  {k:26s} {tot[k]}")

prev = json.load(open(BASE / "scripts" / "v51-validation-results.json"))["totals"]["B0"]
print("\nDELTA vs previous B0 (pre-D1):")
for k in ["trades", "net_pnl", "fees_total", "detections", "vrc_candidates",
          "blocked_ic_dishonest", "blocked_cost", "blocked_z", "blocked_edge",
          "engine_silent_alerts", "cod_190", "cod_191", "scale_rescales",
          "halts", "patches"]:
    d = (tot[k] or 0) - (prev[k] or 0)
    print(f"  {k:26s} prev={prev[k]!s:>8}  now={tot[k]!s:>8}  delta={d:+d}")

print("\nRescale lines on the real tapes (per symbol):")
for sym in V.SYMBOLS:
    txt = (OUT_ROOT / "B0" / sym / "child-output.txt").read_text()
    hits = [l for l in txt.splitlines() if "scale rescaled" in l]
    print(f"  {sym}: {len(hits)} rescale line(s)")
    for h in hits:
        print(f"    {h.strip()}")

# exceptions / tracebacks anywhere?
bad = []
for sym in V.SYMBOLS:
    txt = (OUT_ROOT / "B0" / sym / "child-output.txt").read_text()
    if "Traceback" in txt or "SyntaxError" in txt or "[ennead:bus] error" in txt:
        bad.append(sym)
print(f"\nexceptions/tracebacks: {bad if bad else 'NONE'}")
(OUT_ROOT / "b0-rerun-summary.json").write_text(
    json.dumps({"totals": tot, "per_run": rows}, indent=1, default=str))
print("saved:", OUT_ROOT / "b0-rerun-summary.json")
