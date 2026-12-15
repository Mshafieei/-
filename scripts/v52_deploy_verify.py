#!/usr/bin/env python3
"""v5.2 deploy verification — proves the NEW code + config are actually live.

Checks (all read-only):
  1. live.json parses and breath.honesty_veto == 1
  2. engine state is fresh, running, and the per-symbol breath metrics
     contain 'breath_vetoes' (seeded only by the v5.2 breath.py — its
     absence would mean the old code is still running)
  3. the release snapshot + zip exist and the snapshot's breath.py carries
     the veto
  4. dashboard /api/state and watchdog :3011 answer
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

BASE = Path("/home/z/my-project")
ok = True


def check(name, cond, detail=""):
    global ok
    tag = "PASS" if cond else "FAIL"
    if not cond:
        ok = False
    print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))


# 1. live.json
cfg = json.loads((BASE / "ennead/configs/live.json").read_text())
veto = cfg.get("breath", {}).get("honesty_veto")
check("live.json breath.honesty_veto == 1", veto == 1, f"got {veto!r}")

# 2. engine state
st = json.loads((BASE / "ennead/live/state.json").read_text())
age = (time.time() * 1000 - float(st.get("ts", 0))) / 1000.0
check("engine running", st.get("engine_status") == "running",
      f"pid={st.get('pid')} uptime={st.get('uptime_secs')}s")
check("state fresh (<30s)", 0 <= age < 30, f"age={age:.0f}s")
ps = st.get("per_symbol", {})
seeded = [s for s in ("BTCUSDT", "SOLUSDT")
          if "breath_vetoes" in (ps.get(s, {}).get("bot_metrics", {})
                                 .get("breath", {}))]
check("v5.2 breath.py active (breath_vetoes seeded)",
      len(seeded) >= 2, f"seeded in {seeded}")

# 3. release snapshot + zip
rel = BASE / "ennead/RELEASES/ennead-v5.2"
check("release snapshot exists", (rel / "bots/breath.py").is_file())
check("snapshot breath.py has the veto",
      "honesty_veto" in (rel / "bots/breath.py").read_text())
check("snapshot live.json has the flag",
      json.loads((rel / "configs/live.json").read_text())
      .get("breath", {}).get("honesty_veto") == 1)
zipv = BASE / "download/ennead-v5.2-honesty-veto.zip"
check("zip exists and non-trivial",
      zipv.is_file() and zipv.stat().st_size > 10000,
      f"{zipv.stat().st_size/1024:.0f}KB" if zipv.is_file() else "missing")

# 4. dashboard + watchdog
try:
    with urllib.request.urlopen("http://localhost:3000/api/state", timeout=6) as r:
        check("dashboard :3000 /api/state", r.status == 200)
except Exception as e:
    check("dashboard :3000 /api/state", False, str(e))
try:
    with urllib.request.urlopen("http://127.0.0.1:3011/healthz", timeout=6) as r:
        body = r.read(64).decode(errors="replace")
        check("watchdog :3011 /healthz", r.status == 200 and "ok" in body, body.strip())
except Exception as e:
    check("watchdog :3011 /healthz", False, str(e))

agg = st.get("aggregate", {})
print(f"\naggregate: equity={agg.get('equity')} pnl={agg.get('pnl')} "
      f"trades_total={agg.get('trades')} session={agg.get('trades_session')} "
      f"open={agg.get('open_positions')}")
print("VERDICT:", "ALL PASS — v5.2 live" if ok else "ATTENTION — see FAILs above")
raise SystemExit(0 if ok else 1)
