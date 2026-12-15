#!/usr/bin/env python3
"""Clear stale maestro patch queue (state.json per_symbol.<SYM>.persist.maestro.patches),
restart the main engine FLAT-only, verify the new era boots WITHOUT the theta-pin replay."""
import json, os, subprocess, sys, time

MY = "/home/z/my-project"
STATE = f"{MY}/ennead/live/state.json"
ENLOG = f"{MY}/ennead/live/engine.log"

st = json.load(open(STATE))
if st.get("aggregate", {}).get("open_positions", 0) != 0:
    print("ABORT: not FLAT")
    sys.exit(1)
old_pid = st.get("pid")
print("old engine pid:", old_pid)

print("-- queued patches now --")
for sym, snap in (st.get("per_symbol") or {}).items():
    mp = ((snap.get("persist") or {}).get("maestro") or {}).get("patches") or []
    if mp:
        print(f"  {sym}: {len(mp)} ->", [e.get("path") for e in mp if isinstance(e, dict)])

main = subprocess.run(["pgrep", "-af", "configs/live\\.json"], capture_output=True, text=True).stdout.strip()
print("main engine procs:", main or "(none)")
log_before = os.path.getsize(ENLOG) if os.path.exists(ENLOG) else 0
if main:
    subprocess.run(["pkill", "-f", "configs/live\\.json"])
    print("main engine killed")
time.sleep(3)

st = json.load(open(STATE))
cleared = 0
for sym, snap in (st.get("per_symbol") or {}).items():
    per = snap.get("persist")
    if isinstance(per, dict):
        mz = per.get("maestro")
        if isinstance(mz, dict) and mz.get("patches"):
            mz["patches"] = []
            cleared += 1
        for k, v in list(per.items()):
            if isinstance(v, dict) and v.get("patches") and k != "maestro":
                v["patches"] = []
                cleared += 1
json.dump(st, open(STATE, "w"), indent=1, ensure_ascii=False)
print(f"patch queues cleared: {cleared} sections")

with open("/tmp/revive_v54b.log", "a") as lf:
    subprocess.Popen(["bash", f"{MY}/revive_stack.sh", "all"],
                     stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)

ok = False
deadline = time.time() + 150
while time.time() < deadline:
    time.sleep(5)
    try:
        if time.time() - os.path.getmtime(STATE) > 15:
            continue
        st2 = json.load(open(STATE))
        if st2.get("pid") and st2.get("pid") != old_pid:
            print("new engine pid:", st2.get("pid"))
            ok = True
            break
    except Exception:
        pass
print("RESTART:", "OK" if ok else "FAILED")

print("-- NEW-era engine.log lines (patch/theta/replay/restore) --")
try:
    with open(ENLOG) as f:
        f.seek(log_before)
        new_txt = f.read()
    for l in new_txt.splitlines():
        if any(t in l for t in ("patch", "theta", "replay", "restored:", "warmup")):
            print("  ", l[:200])
except Exception as ex:
    print("log read fail:", ex)

cfg = json.load(open(f"{MY}/ennead/configs/live.json"))
print("live.json: theta_hi=", cfg.get("trigger", {}).get("theta_hi"),
      "focus=", cfg["fovea"].get("focus_threshold"),
      "min_z=", cfg["fovea"].get("vrc", {}).get("min_z"),
      "breath=", cfg.get("breath", {}).get("min_sl_pct"), cfg.get("breath", {}).get("max_sl_pct"))
try:
    st3 = json.load(open(STATE))
    agg = st3.get("aggregate", {})
    print("state: pid=", st3.get("pid"), "open=", agg.get("open_positions"),
          "trades=", agg.get("trades"), "equity=", agg.get("equity"))
except Exception as e:
    print("state fail:", e)
alive = subprocess.run(["pgrep", "-af", "run_live|revive_stack"], capture_output=True, text=True).stdout
print("procs:")
print(alive or "  (none)")
print("DONE clear_patches_restart")
