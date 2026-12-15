#!/bin/bash
# fix_stale_stack.sh — v1 2026-12-14
# Trigger: user reports public dashboard stale ("last sync 12 min ago"), engine probably restarted.
# Flow: SNAPSHOT -> DECIDE -> REVIVE (idempotent, NEVER kills anything; pending revives are engine parents)
#       -> VERIFY local stack + PUBLIC MIRROR freshness -> VERDICT.

MY=/home/z/my-project
STATE=$MY/ennead/live/state.json
LOGP=$MY/runs/state-pusher.log
ENLOG=$MY/ennead/live/engine.log
MIRROR="https://ennead-engine-stdz.zai-ai.site"
ts(){ date -u +"%Y-%m-%dT%H:%M:%SZ"; }
sec(){ echo; echo "===================== $* ====================="; }

PUSHUP(){
  pgrep -f "state[-_]pusher" >/dev/null 2>&1 && return 0
  L=$(stat -c %Y "$LOGP" 2>/dev/null || echo 0)
  [ $(( $(date +%s) - L )) -lt 60 ]
}
PORTUP(){ ss -ltn 2>/dev/null | grep -q ":$1 "; }

sec "0 CONTEXT $(ts)"
date; echo "sandbox uptime: $(awk '{print int($1)}' /proc/uptime)s"

sec "1 SNAPSHOT"
NOW=$(date +%s)
if [ -f "$STATE" ]; then
  M=$(stat -c %Y "$STATE"); AGE=$((NOW-M)); echo "engine state.json age=${AGE}s (mtime $(date -d @$M +%FT%T))"
else
  AGE=99999; echo "engine state.json MISSING"
fi
echo "-- key procs --"
for pat in "fovea" "ennead" "state[-_]pusher" "next" "revive_stack"; do
  echo "[$pat]"; pgrep -af "$pat" 2>/dev/null | head -5
done
echo "-- ports 3000/3011 --"; ss -ltnp 2>/dev/null | grep -E ':(3000|3011)' || echo "(both down)"
echo "-- local endpoints --"
: > /tmp/ep.out
for u in "http://127.0.0.1:3000/" "http://127.0.0.1:3000/api/state" "http://127.0.0.1:3011/"; do
  c=$(curl -s -m 6 -o /tmp/ep.out -w "%{http_code}" "$u" 2>/dev/null)
  echo "$u -> HTTP $c, $(wc -c </tmp/ep.out 2>/dev/null)B"
done
curl -s -m 6 "http://127.0.0.1:3000/api/state" -o /tmp/st1.json 2>/dev/null
echo "-- /api/state head --"; head -c 400 /tmp/st1.json 2>/dev/null; echo
echo "-- pusher log tail (5) --"; tail -5 "$LOGP" 2>/dev/null | cut -c1-220
echo "-- engine.log tail (6) --"; tail -6 "$ENLOG" 2>/dev/null | cut -c1-220
NEWJ=$(ls -t $MY/runs/live/*/session-*/journal.jsonl 2>/dev/null | head -1)
if [ -n "$NEWJ" ]; then
  JM=$(stat -c %Y "$NEWJ"); echo "newest journal (age $(( $(date +%s)-JM ))s): $NEWJ"
  tail -2 "$NEWJ" 2>/dev/null | cut -c1-300
else
  echo "(no journal files)"
fi

sec "2 DECIDE & FIX"
NEED=0; R=""
[ "$AGE" -gt 30 ] && { NEED=1; R="$R|state_stale(${AGE}s)"; }
PUSHUP || { NEED=1; R="$R|pusher_dead"; }
PORTUP 3000 || { NEED=1; R="$R|dash3000_down"; }
PORTUP 3011 || { NEED=1; R="$R|watchdog3011_down"; }
if [ "$NEED" -eq 0 ]; then
  echo "stack alive -> no revive needed (reasons: none)"
else
  echo "REVIVE required. reasons: $R"
  nohup bash "$MY/revive_stack.sh" all >>/tmp/revive_fix.log 2>&1 &
  echo "revive_stack.sh all launched in background (pid $!) at $(ts)"
  OK=0
  for i in $(seq 1 66); do
    sleep 3
    N2=$(date +%s); M2=$(stat -c %Y "$STATE" 2>/dev/null || echo 0)
    if [ $((N2-M2)) -lt 15 ] && PUSHUP && PORTUP 3000 && PORTUP 3011; then OK=1; break; fi
  done
  echo "revive wait finished: ~$((i*3))s, all_up=$OK"
fi

sec "3 VERIFY LOCAL $(ts)"
sleep 10
N3=$(date +%s); M3=$(stat -c %Y "$STATE" 2>/dev/null || echo 0); A3=$((N3-M3))
echo "engine state.json age=${A3}s"
ss -ltnp 2>/dev/null | grep -E ':(3000|3011)' || echo "(ports still down)"
c=$(curl -s -m 6 -o /tmp/st.out -w "%{http_code}" "http://127.0.0.1:3000/api/state" 2>/dev/null)
echo "/api/state -> HTTP $c"
head -c 400 /tmp/st.out 2>/dev/null; echo
PUSHUP && echo "pusher: UP" || echo "pusher: DOWN"
echo "pusher log (last 4):"; tail -4 "$LOGP" 2>/dev/null | cut -c1-220
echo "engine.log (last 4):"; tail -4 "$ENLOG" 2>/dev/null | cut -c1-220

sec "3.5 PUBLIC MIRROR"
curl -s -m 15 "$MIRROR/api/state" -o /tmp/mirror.json 2>/dev/null
echo "mirror /api/state bytes: $(wc -c </tmp/mirror.json 2>/dev/null)"
python3 - <<'PYEOF'
import json, os
p='/tmp/mirror.json'
raw=open(p,'rb').read() if os.path.exists(p) else b''
print('mirror bytes:', len(raw))
d=None
if raw:
    try:
        d=json.loads(raw)
    except Exception as e:
        print('parse error:', e)
if d is not None:
    print('top keys:', list(d.keys())[:14])
    def dig(o,pre='',depth=0):
        if depth>2 or not isinstance(o,dict): return
        for k,v in o.items():
            kk=pre+k
            if any(t in k.lower() for t in ('ts','time','age','sync','pid','beat','updated','date')) and not isinstance(v,(dict,list)):
                print('  ', kk, '=', v)
            dig(v, kk+'.', depth+1)
    dig(d)
print('raw head:', raw[:280].decode('utf-8','replace'))
PYEOF

sec "4 SUMMARY $(ts)"
V="REVIVING_IN_BACKGROUND"
if [ "${A3:-999}" -lt 15 ] && PORTUP 3000 && PUSHUP; then V="STACK_OK"; fi
echo "VERDICT: $V"
echo "state_age=${A3}s | pusher=$(PUSHUP && echo UP || echo DOWN) | dash3000=$(PORTUP 3000 && echo UP || echo DOWN) | watchdog3011=$(PORTUP 3011 && echo UP || echo DOWN)"
echo "mirror_bytes=$(wc -c </tmp/mirror.json 2>/dev/null)"

sec "5 REVIVE LOG (tail 15)"
tail -15 /tmp/revive_fix.log 2>/dev/null | cut -c1-220
echo "DONE $(ts)"
