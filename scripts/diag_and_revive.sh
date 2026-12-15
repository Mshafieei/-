#!/bin/bash
# ENNEAD stack: full diagnostic + idempotent revive + verify
# RULE: never kill pending revive_stack processes (they parent the engine)
set +e
cd /home/z/my-project

sec(){ echo; echo "##### $1 #####"; }

sec "1. TIME / BOX"
date -u '+%Y-%m-%d %H:%M:%S UTC'
uptime
free -m | head -2
df -h / | tail -1

sec "2. PROCESSES"
echo "-- engine:";   pgrep -af run_live     | head -2
echo "-- pusher:";   pgrep -af state-pusher | head -2
echo "-- paper:";    pgrep -af paper        | head -6
echo "-- node/next:"; pgrep -af "node|next" | head -4
echo "-- revive (NEVER kill):"; pgrep -af revive_stack | head -3

sec "3. STATE FILE"
SAGE=999999
if [ -f ennead/live/state.json ]; then
  SAGE=$(( $(date +%s) - $(stat -c %Y ennead/live/state.json) ))
  echo "state.json age=${SAGE}s"
  python3 -c 'import json
try:
    d=json.load(open("ennead/live/state.json"))
    a=d.get("aggregate",d)
    print("agg:",{k:a[k] for k in list(a)[:14] if not isinstance(a[k],(dict,list))})
except Exception as e: print("agg parse fail:",e)'
else
  echo "state.json MISSING"
fi

sec "4. PORTS"
ss -tln 2>/dev/null | awk '/:3000|:3011/ {print $4}' || echo "(ss unavailable)"

sec "5. LOG TAILS"
echo "-- runs/state-pusher.log:"; tail -n 6 runs/state-pusher.log 2>/dev/null || echo "(none)"
echo "-- ennead/live/engine.log:"; tail -n 6 ennead/live/engine.log 2>/dev/null || echo "(none)"

sec "6. LOCAL ENDPOINTS"
curl -s -m 6 -o /dev/null -w 'dash3000  /api/state  -> %{http_code}\n' http://localhost:3000/api/state
curl -s -m 6 -o /dev/null -w 'watchdog  /api/health -> %{http_code}\n' http://localhost:3011/api/health

sec "7. PUBLIC MIRROR (ennead-engine-stdz.zai-ai.site)"
for EP in /api/state /api/latest /api/heartbeat /api/status; do
  C=$(curl -s -m 10 -o /tmp/mirror.json -w '%{http_code}' "https://ennead-engine-stdz.zai-ai.site$EP" 2>/dev/null)
  echo "mirror $EP -> HTTP ${C:-err}"
  [ "$C" = "200" ] && break
done
python3 -c 'import json,time
try:
    d=json.load(open("/tmp/mirror.json"))
    ts=float(d.get("ts") or d.get("updated_at") or 0)
    if ts>1e12: ts/=1000.0
    agg=d.get("aggregate") or {}
    print("mirror age_s:", int(time.time()-ts), "| uptime_s:", d.get("uptime_secs"),
          "| mirror agg trades:", agg.get("trades"), "pnl:", agg.get("pnl"), "eq:", agg.get("equity"))
except Exception as e: print("(mirror parse fail:", e, ")")'

sec "8. NEWEST JOURNAL TAILS"
for S in BTC ETH SOL XRP DOGE; do
  L=$(ls -t runs/live/$S/session-*/journal.jsonl 2>/dev/null | head -1)
  if [ -n "$L" ]; then echo "--- $S  ($L)"; tail -n 2 "$L" | cut -c1-190;
       echo "    probe-mention lines: $(grep -c probe "$L" 2>/dev/null)"; fi
done

sec "8b. EXP ENGINE (bug-hound, runs/exp)"
pgrep -af "live-experiment.json" | head -2 || echo "(exp engine NOT running)"
if [ -f ennead/live-exp/state.json ]; then
  echo "exp state age: $(( $(date +%s) - $(stat -c %Y ennead/live-exp/state.json) ))s"
  python3 -c 'import json
try:
    d=json.load(open("ennead/live-exp/state.json")); a=d.get("aggregate",d)
    keep=("equity","pnl","trades","trades_session","wins","losses","fees_total","open_positions","win_rate")
    print("exp agg:",{k:a[k] for k in keep if k in a})
except Exception as e: print("exp parse fail:",e)'
fi
for S in BTC ETH SOL XRP DOGE; do
  L=$(ls -t runs/exp/$S/session-*/journal.jsonl 2>/dev/null | head -1)
  [ -n "$L" ] && { echo "--- exp $S"; tail -n 2 "$L" | cut -c1-190; }
done

sec "9. FOVEA / ASSAYER CONFIG"
python3 -c 'import json
c=json.load(open("ennead/configs/live.json"))
f=c.get("fovea",{})
print("fovea:",json.dumps(f,indent=1)[:1200])
def walk(d,p=""):
    for k,v in (d.items() if isinstance(d,dict) else []):
        if isinstance(v,dict): walk(v,p+k+".")
        elif any(t in k.lower() for t in ("probe","lens","assay")): print(p+k,"=",v)
walk(c)'
echo "-- scripts/state-pusher.json:"; head -c 200 scripts/state-pusher.json 2>/dev/null; echo

sec "9b. LIVE PER-SYMBOL SNAPSHOT"
python3 -c 'import json
try:
    d=json.load(open("ennead/live/state.json"))
    ps=d.get("per_symbol") or {}
    for sym,v in sorted(ps.items()):
        if not isinstance(v,dict): continue
        a=v.get("assayer") or {}
        m=v.get("maestro") or {}
        cad=m.get("cadence") if isinstance(m.get("cadence"),dict) else {}
        print(sym,"| vm:",a.get("value_multiplier"),
              "| lens:",(a.get("lens") or {}).get("verdict") if isinstance(a.get("lens"),dict) else a.get("lens"),
              "| probes:",a.get("probes_used"),
              "| theta:",cad.get("theta") or m.get("theta"))
except Exception as e: print("per-symbol parse fail:",e)'

sec "10. REVIVE IF NEEDED"
NEED=0
pgrep -f run_live     >/dev/null 2>&1 || NEED=1
pgrep -f state-pusher >/dev/null 2>&1 || NEED=1
[ "$SAGE" -gt 60 ] && NEED=1
RVR=0
pgrep -f revive_stack >/dev/null 2>&1 && RVR=1
if [ "$NEED" = "1" ] && [ "$RVR" = "0" ]; then
  echo "STACK INCOMPLETE (engine/pusher/state) -> nohup revive_stack.sh all"
  nohup bash /home/z/my-project/revive_stack.sh all >/tmp/revive_latest.log 2>&1 &
  disown
elif [ "$RVR" = "1" ]; then
  echo "revive_stack already in flight (engine parent — NEVER kill); polling it"
else
  echo "ENGINE+PUSHER ALIVE (state_age=${SAGE}s) - no new revive (dash handled below)"
fi
if [ "$NEED" = "1" ] || [ "$RVR" = "1" ]; then
  for i in $(seq 1 15); do
    sleep 10
    P1=0; P2=0
    pgrep -f run_live     >/dev/null 2>&1 && P1=1
    pgrep -f state-pusher >/dev/null 2>&1 && P2=1
    A=999999
    [ -f ennead/live/state.json ] && A=$(( $(date +%s) - $(stat -c %Y ennead/live/state.json) ))
    echo "poll $i: engine=$P1 pusher=$P2 state_age=${A}s"
    if [ "$P1" = "1" ] && [ "$A" -gt 0 ] && [ "$A" -lt 30 ]; then echo "engine back + fresh state"; break; fi
  done
fi

sec "11. FINAL VERIFY"
[ -f ennead/live/state.json ] && echo "state age now: $(( $(date +%s) - $(stat -c %Y ennead/live/state.json) ))s"
DC=$(curl -s -m 6 -o /dev/null -w '%{http_code}' http://localhost:3000/api/state)
echo "dash3000 -> $DC"
if [ "$DC" != "200" ]; then
  echo "(dash warming: npm ci/build after recycle; polling up to 240s)"
  for j in $(seq 1 24); do
    sleep 10
    DC=$(curl -s -m 6 -o /dev/null -w '%{http_code}' http://localhost:3000/api/state)
    echo "  dash poll $j: $DC"
    [ "$DC" = "200" ] && break
  done
fi
echo "-- dashboard/prod.log tail:"; tail -n 4 dashboard/prod.log 2>/dev/null
echo "-- pusher tail:"; tail -n 3 runs/state-pusher.log 2>/dev/null
echo "-- revive tail:"; tail -n 8 /tmp/revive_latest.log 2>/dev/null
echo "waiting 14s for a push, then mirror re-check..."
sleep 14
C=$(curl -s -m 10 -o /tmp/mirror2.json -w '%{http_code}' "https://ennead-engine-stdz.zai-ai.site/api/state" 2>/dev/null)
echo "mirror -> HTTP ${C:-err}"
python3 -c 'import json,time
try:
    d=json.load(open("/tmp/mirror2.json"))
    ts=float(d.get("ts") or 0)
    if ts>1e12: ts/=1000.0
    agg=d.get("aggregate") or {}
    print("mirror age_s after revive:", int(time.time()-ts),
          "| mirror agg trades:", agg.get("trades"), "pnl:", agg.get("pnl"))
except Exception as e: print("(parse fail:", e, ")")'
date -u '+done at %H:%M:%S UTC'
echo "##### DIAG DONE #####"
