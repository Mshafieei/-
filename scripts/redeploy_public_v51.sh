#!/bin/bash
# Slim redeploy of the ENNEAD public mirror (run when Sites credentials are
# available again): rebuild stage -> enrich boot snapshot -> check -> deploy ->
# verify. The state-pusher enrichment (already running) is independent of this.
set -u
BASE=/home/z/my-project
cd "$BASE"
ZC="node $BASE/skills/site-deploy/scripts/zcode-site.mjs"

if [ -z "$ZCODE_OFFICIAL_ENDPOINT" ] || [ -z "$ZCODE_OFFICIAL_ENDPOINT_TOKEN" ]; then
  echo "ERROR: Sites credentials still missing (sign in again / new session), aborting."
  exit 2
fi

echo "=== [1/5] build stage ==="
bash scripts/build_public_site_stage.sh || { echo "STAGE BUILD FAIL"; exit 1; }

echo "=== [2/5] enrich boot snapshot ==="
python3 scripts/enrich_boot_snapshot.py || { echo "ENRICH FAIL"; exit 1; }

echo "=== [3/5] zcode-site check ==="
$ZC check .zcode-site/stage || { echo "CHECK FAIL"; exit 1; }

echo "=== [4/5] deploy ==="
$ZC deploy .zcode-site/stage || { echo "DEPLOY FAILED"; exit 1; }

echo "=== [5/5] verify live ==="
sleep 8
n=$(curl -s -m 15 https://ennead-engine-stdz.zai-ai.site/ | rg -c "سود/زیان امروز \(تهران\)" || true)
echo "daily-card label found on live site: ${n:-0} occurrence(s)"
curl -s -m 15 https://ennead-engine-stdz.zai-ai.site/api/state | python3 -c "
import json,sys
st=json.load(sys.stdin)
a=st.get('aggregate',{})
print('day_pnl:',a.get('day_pnl'),'| day_trades:',a.get('day_trades'),'| mirror fresh:',(st.get('_mirror') or {}).get('fresh'))
"
echo "=== redeploy done ==="
