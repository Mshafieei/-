#!/usr/bin/env bash
# ENNEAD dry-live — status of engine + dashboard + data freshness.
set -u
cd "$(dirname "$0")/.."
python3 - <<'EOF'
import json, time, urllib.request, subprocess, os

# engine
pid = None
try:
    pid = int(open("ennead/live/engine.pid").read().strip())
except Exception:
    pass
alive = pid and os.path.exists(f"/proc/{pid}")
print(f"engine  : {'RUNNING' if alive else 'STOPPED'}" + (f" (pid {pid})" if pid else ""))

# state freshness
try:
    d = json.load(open("ennead/live/state.json"))
    age = (time.time() * 1000 - d["ts"]) / 1000
    agg = d["aggregate"]
    print(f"state   : {age:.1f}s old | {agg['symbols_alive']}/{agg['symbols_total']} symbols | "
          f"equity {agg['equity']:.2f} | pnl {agg['pnl']:+.2f} ({agg['pnl_pct']:+.2f}%) | "
          f"trades {agg['trades']} | last bar {agg['last_bar_age_secs']}s ago")
    for s, b in d["per_symbol"].items():
        f = b["feed"]
        pos = "OPEN " if b.get("position") else "flat "
        print(f"  {s:9s} {pos} bars={b['bars']:4d} src={f['source'] or '-':15s} "
              f"errs={f['fetch_errors']} gaps={f['gaps']}")
except Exception as exc:
    print(f"state   : unreadable ({exc})")

# dashboard
try:
    with urllib.request.urlopen("http://localhost:3000", timeout=3) as r:
        print(f"dash    : UP (http {r.status}) on :3000")
except Exception:
    print("dash    : DOWN (start with scripts/ennead-live-start.sh)")
EOF
