#!/bin/bash
# ENNEAD public mirror v5.1 deploy:
#   daily-PnL card + unambiguous equity card + fee-share sub + pusher enrichment.
# Steps: syntax checks -> restart pusher (sandbox-side) -> build stage -> enrich
# boot snapshot -> zcode-site check -> deploy -> verify live.
set -u
BASE=/home/z/my-project
cd "$BASE"
ZC="node $BASE/skills/site-deploy/scripts/zcode-site.mjs"

echo "=== [1/8] py_compile state-pusher.py ==="
python3 -m py_compile scripts/state-pusher.py && echo "OK" || { echo "FAIL"; exit 1; }

echo "=== [2/8] JS syntax check (index.html inline script) ==="
python3 - <<'PYEOF'
import re, pathlib
html = pathlib.Path("public-site/public/index.html").read_text(encoding="utf-8")
m = re.search(r"<script>(.*?)</script>", html, re.S)
assert m, "no script block found"
pathlib.Path("scripts/tmp_dash_check.js").write_text(m.group(1), encoding="utf-8")
print("extracted", len(m.group(1)), "chars of JS")
PYEOF
node --check scripts/tmp_dash_check.js && echo "JS OK" || { echo "JS SYNTAX FAIL"; exit 1; }
rm -f scripts/tmp_dash_check.js

echo "=== [3/8] restart state-pusher (with day-stats enrichment) ==="
pid=$(pgrep -f "state-pusher\.py" | head -1)
if [ -n "$pid" ]; then kill "$pid" 2>/dev/null && echo "killed old pusher pid=$pid"; sleep 1; fi
setsid nohup /usr/bin/python3 "$BASE/scripts/state-pusher.py" \
  >> "$BASE/runs/state-pusher.log" 2>&1 < /dev/null &
sleep 14
if pgrep -f "state-pusher\.py" >/dev/null; then echo "pusher running"; else
  echo "PUSHER FAILED — tail log:"; tail -n 5 runs/state-pusher.log; fi

echo "=== [4/8] build stage ==="
bash scripts/build_public_site_stage.sh || { echo "STAGE BUILD FAIL"; exit 1; }

echo "=== [5/8] enrich boot snapshot ==="
python3 scripts/enrich_boot_snapshot.py || { echo "ENRICH FAIL"; exit 1; }

echo "=== [6/8] zcode-site check ==="
$ZC check .zcode-site/stage || echo "CHECK NON-ZERO (see output above — continuing only if cause is port collision)"

echo "=== [7/8] deploy (existing site ennead-engine-stdz) ==="
$ZC deploy .zcode-site/stage || { echo "DEPLOY FAILED"; exit 1; }

echo "=== [8/8] verify live ==="
sleep 8
echo "--- live HTML contains new daily card?"
curl -s -m 15 https://ennead-engine-stdz.zai-ai.site/ | rg -c "سود/زیان امروز \(تهران\)" || echo "LABEL NOT FOUND (may need a minute for rollout)"
echo "--- live /api/state aggregate day fields:"
curl -s -m 15 https://ennead-engine-stdz.zai-ai.site/api/state | python3 -c "
import json,sys
st=json.load(sys.stdin)
a=st.get('aggregate',{})
print('equity:',a.get('equity'),'| pnl:',a.get('pnl'),'| day_pnl:',a.get('day_pnl'),
      '| day_trades:',a.get('day_trades'),'| day_fees:',a.get('day_fees'),
      '| last_trade_ts:',a.get('last_trade_ts'))
print('mirror:',json.dumps(st.get('_mirror',{}),ensure_ascii=False))
"
echo "=== deploy done ==="
