#!/bin/bash
# ENNEAD v5.3 deploy — promote A/B-passed keys, freeze release, restart, verify
cd /home/z/my-project
echo "=== [1/7] Backup live.json + promote keys ==="
cp ennead/configs/live.json ennead/configs/live.json.v52-backup
python3 - <<'PYEOF'
import json
p = "/home/z/my-project/ennead/configs/live.json"
cfg = json.load(open(p))
def ns(name):
    if name not in cfg or not isinstance(cfg[name], dict):
        cfg[name] = {}
    return cfg[name]
# --- all gates passed: promote ---
ns("gatekeeper")["reject_forced_brackets"] = 1     # G1 loss lock
ns("gatekeeper")["sl_overshoot_buffer"] = 0.25     # G2 sizing honesty
ns("engine")["seal_orphan_on_stop"] = 1            # RS restart seal
ns("fovea")["scale_persist"] = 1                   # F1 scale chain
ns("fovea")["shadow_detections"] = 1               # F2 assayer labels
ns("immune")["persist_tallies"] = 1                # I2 tally chain
ns("coroner")["toll_donation"] = 1                 # C1 CoD-109
ns("coroner")["toll_donation_fee_mult"] = 2.0
ns("coroner")["learn_syndrome_baselines"] = 0      # C2 stop teaching pathology
json.dump(cfg, open(p, "w"), indent=2, ensure_ascii=False)
print("promoted 9 keys; honesty_veto =", ns("breath").get("honesty_veto"))
PYEOF

echo "=== [2/7] Sanity compile ==="
python3 -m py_compile ennead/engine.py ennead/bots/*.py ennead/ai/*.py ennead/tools/run_live.py ennead/tools/live_state.py && echo "py_compile OK"

echo "=== [3/7] Freeze RELEASES/ennead-v5.3 ==="
rm -rf RELEASES/ennead-v5.3
mkdir -p RELEASES/ennead-v5.3
for item in __init__.py engine.py core data bots tools ai examples configs agents README.md; do
  [ -e "ennead/$item" ] && cp -r "ennead/$item" RELEASES/ennead-v5.3/ 2>/dev/null
done
find RELEASES/ennead-v5.3 -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null
rm -rf RELEASES/ennead-v5.3/runs 2>/dev/null
echo "frozen: $(find RELEASES/ennead-v5.3 -type f | wc -l) files"

echo "=== [4/7] Zip release to download/ ==="
cd RELEASES && zip -rq /home/z/my-project/download/ENNEAD-v5.3-honest-fills.zip ennead-v5.3 && cd /home/z/my-project
cp scripts/v53-validation-results.json download/ENNEAD-v5.3-validation-results.json
ls -la download/ENNEAD-v5.3-honest-fills.zip

echo "=== [5/7] Stop engine + dashboard (graceful) ==="
[ -x scripts/ennead-live-stop.sh ] && bash scripts/ennead-live-stop.sh || (kill $(cat ennead/live/engine.pid 2>/dev/null) 2>/dev/null; echo "engine killed")
pkill -f "next start" 2>/dev/null; pkill -f "next-server" 2>/dev/null
sleep 4
echo "remaining ennead/next procs: $(ps aux | grep -E 'run_live|next-server' | grep -v grep | wc -l)"

echo "=== [6/7] Revive full stack (v5.3 code + promoted keys + new dashboard build) ==="
timeout 500 bash revive_stack.sh all > /tmp/revive_v53.out 2>&1
echo "revive exit: $? (tail below)"; tail -6 /tmp/revive_v53.out

echo "=== [7/7] Verify ==="
sleep 30
python3 - <<'PYEOF'
import json, time, socket, os, subprocess
ok = True
p = "/home/z/my-project/ennead/live/state.json"
s = json.load(open(p))
age = (time.time()*1000 - s.get("ts", 0))/1000
print(f"state age: {age:.1f}s | pid: {s.get('pid')} | status: {s.get('engine_status')}")
ok &= age < 60 and s.get("engine_status") == "running"
a = s.get("aggregate", {})
print(f"trades(cum): {a.get('trades')} | pnl: {a.get('pnl')} | equity: {a.get('equity')}")
# v5.3 telemetry present?
btc = (s.get("per_symbol") or {}).get("BTCUSDT", {})
bm = btc.get("bot_metrics") or {}
fov = bm.get("fovea") or {}
bre = bm.get("breath") or {}
has_scale = "scale_learner" in fov or "vrc_cal_ratio" in fov
has_veto = "breath_vetoes" in bre
print(f"bot_metrics.fovea keys: {sorted(fov.keys())[:8]}")
print(f"vrc_cal_ratio: {fov.get('vrc_cal_ratio')} | breath_vetoes: {bre.get('breath_vetoes')}")
for port in (3000, 3011):
    try:
        c = socket.create_connection(("127.0.0.1", port), timeout=3); c.close()
        print(f"port {port}: OPEN"); ok &= True
    except Exception:
        print(f"port {port}: CLOSED"); ok &= False
r = subprocess.run(["ps", "aux"], capture_output=True, text=True).stdout
n1 = len([l for l in r.splitlines() if "run_live" in l and "grep" not in l])
n2 = len([l for l in r.splitlines() if "paper_live" in l and "grep" not in l])
print(f"run_live: {n1} | paper_live(VRC): {n2}")
ok &= n1 >= 1 and n2 >= 4
# dashboard serves v5.3 build?
import urllib.request
try:
    html = urllib.request.urlopen("http://127.0.0.1:3000/", timeout=5).read().decode("utf-8", "replace")
    print("dashboard v5.3 marker:", "v5.3" in html or "5.3" in html)
except Exception as e:
    print("dashboard fetch:", e); ok = False
print("VERIFY:", "PASS" if ok else "CHECK-NEEDED")
PYEOF
echo "=== deploy done ==="