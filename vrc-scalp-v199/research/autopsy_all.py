#!/usr/bin/env python3
"""VRC-SCALP full autopsy: parse every trades CSV (current + versioned) per engine."""
import csv, glob, json, os, sys
from collections import defaultdict

STATE = "/home/z/my-project/realdata/state"

def load(fp):
    rows = []
    try:
        with open(fp) as f:
            for r in csv.DictReader(f):
                if not r.get("exit_ts"):
                    continue
                rows.append(r)
    except Exception:
        pass
    return rows

def fnum(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d

engines = defaultdict(list)
files = sorted(glob.glob(os.path.join(STATE, "*_trades*.csv")))
for fp in files:
    base = os.path.basename(fp)
    eng = base.replace("_trades.csv", "").replace("_trades.", "_trades@")
    eng = eng.split("_trades")[0]
    ver = "current" if base.endswith("_trades.csv") else base.split("_trades.")[1].replace(".csv", "")
    rows = load(fp)
    if rows:
        engines[eng].append((ver, rows))

summary = {}
for eng, parts in sorted(engines.items()):
    all_rows = []
    for ver, rows in parts:
        for r in rows:
            r["_ver"] = ver
        all_rows.extend(rows)
    all_rows.sort(key=lambda r: r["exit_ts"])
    n = len(all_rows)
    pnl = [fnum(r.get("pnl_usd","0")) for r in all_rows]
    net = sum(pnl)
    wins = [p for p in pnl if p > 0]
    losses = [p for p in pnl if p <= 0]
    # streak
    worst = cur = 0
    for p in pnl:
        cur = cur + 1 if p <= 0 else 0
        worst = max(worst, cur)
    by_reason = defaultdict(lambda: [0, 0.0, []])
    for r in all_rows:
        e = by_reason[r.get("reason", "?")]
        e[0] += 1; e[1] += fnum(r.get("pnl_usd","0")); e[2].append(fnum(r.get("gross_bps","0")))
    hold_win, hold_lose = [], []
    for r in all_rows:
        hs = fnum(r.get("hold_s","0"))
        (hold_win if fnum(r.get("pnl_usd","0")) > 0 else hold_lose).append(hs)
    med = lambda a: sorted(a)[len(a)//2] if a else 0
    mfe_win = [fnum(r.get("mfe_bps","0")) for r in all_rows if fnum(r.get("pnl_usd","0")) > 0]
    mfe_lose = [fnum(r.get("mfe_bps","0")) for r in all_rows if fnum(r.get("pnl_usd","0")) <= 0]
    modes = defaultdict(lambda: [0, 0.0])
    for r in all_rows:
        m = f"{r.get('entry_mode','?')}->{r.get('exit_mode','?')}"
        modes[m][0] += 1; modes[m][1] += fnum(r.get("pnl_usd","0"))
    print(f"\n=== {eng} ===  files: {[(v, len(rs)) for v, rs in parts]}")
    print(f"  trades={n}  net=${net:.2f}  wins={len(wins)}({len(wins)/n*100:.0f}%)  "
          f"avg_win=${sum(wins)/max(1,len(wins)):.2f}  avg_loss=${sum(losses)/max(1,len(losses)):.2f}  worst_streak={worst}")
    print(f"  hold_s med: win={med(hold_win):.1f}  lose={med(hold_lose):.1f}   "
          f"mfe_bps med: win={med(mfe_win):.1f}  lose={med(mfe_lose):.1f}")
    print(f"  by_reason: " + "  ".join(f"{k}:{v[0]} (${v[1]:.2f}, {med(v[2]):.1f}bps)" for k, v in sorted(by_reason.items(), key=lambda kv: kv[1][1])))
    print(f"  by_mode:  " + "  ".join(f"{k}:{v[0]} (${v[1]:.2f})" for k, v in sorted(modes.items(), key=lambda kv: kv[1][1])))
    # last 5 trades
    print(f"  last5: " + " | ".join(f"{r['exit_ts'][5:16]} {r['reason'][:9]} {r.get('exit_mode','?')[:5]} {fnum(r['net_bps']):.1f}bps ${fnum(r['pnl_usd']):.2f}" for r in all_rows[-5:]))
    summary[eng] = {"n": n, "net": round(net, 2), "wins": len(wins)}

print("\n=== SUMMARY (all versions, lifetime) ===")
print(json.dumps(summary, indent=1))
