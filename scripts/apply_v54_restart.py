#!/usr/bin/env python3
"""Apply the A/B-validated BR2 recipe to ennead/configs/live.json as v54,
then restart the engine FLAT-only (backup kept; supervisors/revive parents never touched).
Evidence: ab-gates-20261214 — gates-only arms (A1/BR1) = 0 trades;
BR2 (gates + regime breath + maker toll) = 3 trades/83h, net -3.45, fees 4.42."""
import json, os, shutil, subprocess, sys, time

MY = "/home/z/my-project"
CFG = f"{MY}/ennead/configs/live.json"
BAK = f"{MY}/ennead/configs/live.json.pre-v54.bak"
STATE = f"{MY}/ennead/live/state.json"
ENLOG = f"{MY}/ennead/live/engine.log"

# ---------- 0) FLAT check ----------
st = json.load(open(STATE))
op = st.get("aggregate", {}).get("open_positions", 0)
print(f"open_positions={op}")
if op != 0:
    print("ABORT: not FLAT — restart would orphan open positions")
    sys.exit(1)

# ---------- 1) backup ----------
if not os.path.exists(BAK):
    shutil.copy2(CFG, BAK)
    print("backup created:", BAK)
else:
    print("backup already exists:", BAK)

# ---------- 2) apply v54 (BR2) ----------
BR2 = {
    "fovea": {"focus_threshold": 0.08,
              "vrc": {"min_edge": 0.06, "min_z": 0.8, "cost_gate_mult": 1.0,
                      "ic_block_ratio": 0.0},
              "scale_persist": 0},
    "trigger": {"theta_hi": 0.10},
    "maestro": {"cadence": {"enabled": False}},
    "assayer": {"probe": {"after_bars": 20}},
    "breath": {"min_sl_pct": 0.12, "max_sl_pct": 0.35,
               "min_tp_pct": 0.10, "max_tp_pct": 0.30},
    "account": {"fee_bps": 2, "slippage_bps": 0.0},
}
cfg = json.load(open(CFG))

def deep_merge(base, ovr):
    for k, v in ovr.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            deep_merge(base[k], v)
        else:
            base[k] = v

deep_merge(cfg, BR2)
json.dump(cfg, open(CFG, "w"), indent=1, ensure_ascii=False)
print("v54 (BR2) applied to live.json")

# ---------- 3) restart engine (kill ONLY the engine process) ----------
eng = subprocess.run(["pgrep", "-af", "tools.run_live"], capture_output=True, text=True).stdout.strip()
print("engine procs before kill:")
print(eng or "  (none found)")
old_pid = st.get("pid")
if eng:
    r = subprocess.run(["pkill", "-f", "tools.run_live"], capture_output=True, text=True)
    print("pkill rc:", r.returncode)
else:
    print("no engine proc matched — will start via revive")

# ---------- 4) wait for respawn ----------
def fresh(ok_pid=None):
    try:
        if time.time() - os.path.getmtime(STATE) > 15:
            return None
        st2 = json.load(open(STATE))
        if ok_pid and st2.get("pid") == ok_pid:
            return None
        return st2
    except Exception:
        return None

ok = False
deadline = time.time() + 90
while time.time() < deadline:
    time.sleep(4)
    st2 = fresh(old_pid)
    if st2:
        print(f"engine respawned: pid {old_pid} -> {st2.get('pid')}")
        ok = True
        break
if not ok:
    print("supervisor did not respawn engine -> launching revive_stack.sh (detached)")
    with open("/tmp/revive_v54.log", "a") as lf:
        subprocess.Popen(["bash", f"{MY}/revive_stack.sh", "all"],
                         stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
    deadline = time.time() + 150
    while time.time() < deadline:
        time.sleep(5)
        st2 = fresh(None)
        if st2:
            print("engine up after revive; pid:", st2.get("pid"))
            ok = True
            break
print("RESTART:", "OK" if ok else "FAILED")

# ---------- 5) verify ----------
cfg2 = json.load(open(CFG))
fv = cfg2.get("fovea", {})
print("v54 keys now: focus=", fv.get("focus_threshold"),
      "min_z=", fv.get("vrc", {}).get("min_z"),
      "cost_mult=", fv.get("vrc", {}).get("cost_gate_mult"),
      "breath=[", fv.get("breath", {}).get("min_sl_pct"), ",", fv.get("breath", {}).get("max_sl_pct"), "]",
      "account=", cfg2.get("account", {}).get("fee_bps"), "+", cfg2.get("account", {}).get("slippage_bps"))
try:
    st3 = json.load(open(STATE))
    print("state pid:", st3.get("pid"), "mode:", st3.get("mode"), "engine:", st3.get("engine_status"))
    agg = st3.get("aggregate", {})
    print("aggregate: trades=", agg.get("trades"), "pnl=", agg.get("pnl"), "open_positions=", agg.get("open_positions"))
    trig = st3.get("trigger") or {}
    mae = st3.get("maestro") or {}
    if trig:
        print("trigger state:", json.dumps(trig, default=str)[:300])
    if mae:
        print("maestro state:", json.dumps(mae, default=str)[:300])
except Exception as ex:
    print("state read fail:", ex)
try:
    with open(ENLOG) as f:
        lines = f.read().strip().splitlines()
    print("engine.log tail:")
    for l in lines[-12:]:
        print("  ", l[:200])
except Exception as ex:
    print("engine.log fail:", ex)
alive = subprocess.run(["pgrep", "-af", "run_live|revive_stack"], capture_output=True, text=True).stdout
print("procs after restart:")
print(alive or "  (none)")
print("DONE apply_v54")
