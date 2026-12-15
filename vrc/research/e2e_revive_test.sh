#!/usr/bin/env bash
# e2e_revive_test.sh — controlled kill/revive test of the persistence stack.
# Kills ONE flat engine (no open position) and verifies the engine-watchdog
# revives it within its 60s tick, then verifies stability >2 min after spawn.
set -u
ENG="DOGEUSDT"
ST=/home/z/my-project/realdata/state
echo "== baseline =="
curl -s -m 5 http://127.0.0.1:3011/ | python3 -c "import json,sys; d=json.load(sys.stdin); e=[x for x in d['engines'] if x['id']=='honest_${ENG}'][0]; print('watchdog sees engine:', e['alive'], 'pid', e['pid'])"
EQUITY_BEFORE=$(python3 -c "import json; print(json.load(open('${ST}/honest_${ENG}.json'))['paper']['equity'])")
echo "equity before: ${EQUITY_BEFORE}"
echo "== killing honest_${ENG} at $(date -u +%H:%M:%S) =="
pkill -f "paper_live.py --symbol ${ENG} " && echo "kill signal sent"
sleep 3
pgrep -f "paper_live.py --symbol ${ENG} " >/dev/null && echo "STILL ALIVE (kill failed)" || echo "engine dead (confirmed)"
echo "== waiting for watchdog revival (polling every 10s, up to 120s) =="
for i in $(seq 1 12); do
  sleep 10
  if pgrep -f "paper_live.py --symbol ${ENG} " >/dev/null; then
    echo "REVIVED after ~$((i*10))s at $(date -u +%H:%M:%S)"
    break
  fi
  echo "... not yet ($((i*10))s)"
done
pgrep -f "paper_live.py --symbol ${ENG} " >/dev/null || { echo "FAIL: not revived in 120s"; tail -5 /home/z/my-project/mini-services/engine-watchdog/watchdog.log; exit 1; }
echo "== stability check: waiting 130s post-revival =="
sleep 130
NEWPID=$(pgrep -f "paper_live.py --symbol ${ENG} " | head -1)
ps -p "${NEWPID}" -o pid,etime,cmd --no-headers || { echo "FAIL: engine died again"; exit 1; }
FRESH=$(( $(date +%s) - $(stat -c %Y ${ST}/honest_${ENG}.json) ))
echo "state file age: ${FRESH}s (fresh if < 90)"
ERRS=$(grep -c '"ev": "error"' ${ST}/honest_${ENG}_log.jsonl)
LASTERR=$(grep '"ev": "error"' ${ST}/honest_${ENG}_log.jsonl | tail -1 | python3 -c "import json,sys; print(json.loads(sys.stdin.read())['ts'])" 2>/dev/null)
EQUITY_AFTER=$(python3 -c "import json; print(json.load(open('${ST}/honest_${ENG}.json'))['paper']['equity'])")
echo "errors total: ${ERRS} (last at: ${LASTERR} — must predate this test)"
echo "equity after: ${EQUITY_AFTER} (before: ${EQUITY_BEFORE})"
grep '"ev": "error"' ${ST}/honest_${ENG}_log.jsonl | python3 -c "
import json,sys
ts=[json.loads(l)['ts'] for l in sys.stdin]
import datetime
cut=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(minutes=6)
recent=[t for t in ts if datetime.datetime.fromisoformat(t)>cut]
print('errors in last 6 min (since test started):', len(recent), recent[:3] if recent else '')
"
echo "== watchdog log revival evidence =="
grep -E "SPAWNED.*${ENG}|TICK" /home/z/my-project/mini-services/engine-watchdog/watchdog.log | tail -4
echo "E2E TEST COMPLETE"
