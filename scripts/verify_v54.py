#!/usr/bin/env python3
"""Verify v54 (BR2) is live and effective: config sections, patch-replay check,
new-era journal events (trigger/gate/maestro), stack + mirror health."""
import json, glob, os, subprocess, time
from collections import Counter

MY = "/home/z/my-project"
cfg = json.load(open(f"{MY}/ennead/configs/live.json"))
print("=== live.json (v54) key sections ===")
print("fovea.focus_threshold:", cfg["fovea"].get("focus_threshold"))
print("fovea.scale_persist:", cfg["fovea"].get("scale_persist"))
v = cfg["fovea"].get("vrc", {})
print("fovea.vrc:", {k: v.get(k) for k in ("min_z", "min_edge", "cost_gate_mult", "ic_block_ratio", "score_scale_bps")})
print("trigger:", {k: cfg.get("trigger", {}).get(k) for k in ("theta_hi", "theta_lo", "refractory")})
print("breath:", {k: cfg.get("breath", {}).get(k) for k in ("min_sl_pct", "max_sl_pct", "min_tp_pct", "max_tp_pct", "honesty_veto")})
print("maestro.cadence.enabled:", cfg.get("maestro", {}).get("cadence", {}).get("enabled"))
print("assayer.probe:", {k: cfg.get("assayer", {}).get("probe", {}).get(k) for k in ("enabled", "after_bars")})
print("account:", {k: cfg.get("account", {}).get(k) for k in ("fee_bps", "slippage_bps")})

print("\n=== engine.log: patch/theta/replay lines (last 15) ===")
os.system(f"grep -aE 'patch|theta|replay' {MY}/ennead/live/engine.log 2>/dev/null | tail -15 | cut -c1-200")

print("\n=== newest session journals per symbol (post-restart era) ===")
for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"):
    fs = sorted(glob.glob(f"{MY}/runs/live/{sym}/session-*/journal.jsonl"), key=os.path.getmtime)
    if not fs:
        continue
    f = fs[-1]
    age = int(time.time() - os.path.getmtime(f))
    cnt = Counter()
    last_events = []
    for line in open(f, errors="replace"):
        low = line[:120]
        if ('"topic": "trig' in low) or ('"topic":"trig' in low) or ('"topic": "gate' in low) or ('"topic":"gate' in low) or ('"topic": "maestro' in low) or ('"topic":"maestro' in low) or ('fovea.detection' in low):
            try:
                e = json.loads(line)
            except Exception:
                continue
            t = e.get("topic")
            cnt[t] += 1
            if t in ("trigger.proposal", "gate.opened", "maestro.patch", "fovea.detection"):
                last_events.append((t, e.get("ts"), e.get("payload", {})))
    print(f"{sym} {f.split('/')[-2]} age={age}s events={dict(cnt)}")
    for t, ts, p in last_events[-3:]:
        print(f"   {t}: {json.dumps(p, default=str)[:280]}")

print("\n=== health ===")
try:
    st = json.load(open(f"{MY}/ennead/live/state.json"))
    print("state pid:", st.get("pid"), "age:", int(time.time() - os.path.getmtime(f"{MY}/ennead/live/state.json")), "s")
    agg = st.get("aggregate", {})
    print("aggregate: trades", agg.get("trades"), "pnl", agg.get("pnl"), "open", agg.get("open_positions"), "equity", agg.get("equity"))
except Exception as ex:
    print("state fail:", ex)
print("ports:", subprocess.run(["bash", "-c", "ss -ltn | grep -E ':(3000|3011)' || echo down"],
                               capture_output=True, text=True).stdout.strip())
print("pusher tail:")
print(subprocess.run(["bash", "-c", f"tail -3 {MY}/runs/state-pusher.log | cut -c1-160"],
                     capture_output=True, text=True).stdout)
try:
    raw = subprocess.run(["curl", "-s", "-m", "12", "https://ennead-engine-stdz.zai-ai.site/api/state"],
                         capture_output=True, text=True).stdout
    m = json.loads(raw)
    mir = m.get("_mirror", {})
    print("mirror: age_secs=", mir.get("age_secs"), "pid=", m.get("pid"),
          "equity=", (m.get("aggregate") or {}).get("equity"))
except Exception as e:
    print("mirror fail:", e)
print("DONE verify_v54")
