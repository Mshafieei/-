#!/usr/bin/env bash
# apply_v56.sh — one-shot applier for release v56:
#   verify (compile/JSON/FLAT) -> graceful stop -> archive+reset epoch ->
#   restart (arms watchdog) -> verify fresh epoch + v56 config + W6 fix ->
#   build the RELEASES/v56 bundle -> final health snapshot.
# The reset is stamp-guarded (runs/.v56-applied) so a re-run never
# double-archives. NEVER kills anything except the live engine via
# ennead-live-stop.sh (TERM, FLAT-verified first).
set -u
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:$PATH"
BASE="/home/z/my-project"
cd "$BASE"
STAMP="$BASE/runs/.v56-applied"
log() { printf '[%s] [v56] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

log "=== apply_v56 start ==="

# 1) compile + JSON + shell syntax checks
python3 -m py_compile ennead/bots/coroner.py ennead/bots/fovea.py ennead/bots/gatekeeper.py \
  || { log "FATAL: py_compile failed"; exit 1; }
log "py_compile OK"
python3 -c "import json;json.load(open('ennead/configs/live.json'));print('live.json JSON OK')" \
  || { log "FATAL: live.json invalid"; exit 1; }
bash -n revive_stack.sh || { log "FATAL: revive_stack.sh syntax"; exit 1; }
bash -n scripts/stack_watchdog.sh || { log "FATAL: stack_watchdog.sh syntax"; exit 1; }
log "syntax checks OK"
chmod +x scripts/stack_watchdog.sh

# 2) FLAT guard
FLAT=$(python3 - <<'PY'
import json
try:
    d = json.load(open('/home/z/my-project/ennead/live/state.json'))
    a = d.get('aggregate') or {}
    n = a.get('open_positions', 0)
    print(n if isinstance(n, int) and n >= 0 else 1)
except Exception:
    print(1)
PY
)
if [ "$FLAT" != "0" ]; then
  log "FATAL: engine NOT FLAT (open_positions=$FLAT) — reset refused; reviving only"
  bash revive_stack.sh all
  exit 2
fi
log "FLAT confirmed"

# 3) graceful stop (live engine only; exp engine + dashboard + pusher untouched)
bash scripts/ennead-live-stop.sh
log "engine stopped"

# 4) archive + reset (once — stamp-guarded)
if [ -f "$STAMP" ]; then
  log "reset stamp exists — skipping archive/reset (already applied)"
else
  TS=$(date -u +%Y%m%dT%H%M%SZ); ARC="$BASE/runs/archive-resets/reset-$TS"
  mkdir -p "$ARC"
  cp -a ennead/live/state.json "$ARC/state.json" && log "archived state.json -> $ARC"
  for S in BTCUSDT ETHUSDT SOLUSDT XRPUSDT DOGEUSDT; do
    if [ -f "runs/live/$S/trades.jsonl" ]; then
      cp -a "runs/live/$S/trades.jsonl" "$ARC/$S-trades.jsonl"
      mv "runs/live/$S/trades.jsonl" "runs/live/$S/trades.jsonl.arch-v56"
      log "archived $S/trades.jsonl ($(wc -l < "$ARC/$S-trades.jsonl") rows)"
    fi
  done
  rm -f ennead/live/state.json
  printf '%s\n' "$TS" > "$STAMP"
  log "epoch reset done (archive: $ARC)"
fi

# 5) restart (revive also arms the watchdog via wd_ensure)
bash revive_stack.sh all

# 6) wait for fresh engine state
AGE=999
for i in $(seq 1 40); do
  sleep 3
  AGE=$(( $(date +%s) - $(stat -c %Y ennead/live/state.json 2>/dev/null || echo 0) ))
  PID=$(cat ennead/live/engine.pid 2>/dev/null || echo 0)
  if [ "$AGE" -lt 25 ] && [ "$PID" -gt 0 ]; then break; fi
done
log "engine pid=$(cat ennead/live/engine.pid 2>/dev/null) state_age=${AGE}s"

# 7) verify the fresh epoch + v56 config actually loaded
python3 - <<'PY'
import json
d = json.load(open('/home/z/my-project/ennead/live/state.json'))
a = d.get('aggregate') or {}
print('AGG:', {k: a.get(k) for k in (
    'trades', 'wins', 'losses', 'equity', 'pnl', 'fees',
    'open_positions', 'engine_status')})
PY
NEWEST=$(ls -1dt runs/live/*/session-* 2>/dev/null | head -1)
log "newest session: $NEWEST"
for KEY in after_bars min_sl_pct max_value_mult quality_floor_ratio; do
  V=$(grep -o "\"$KEY\": [0-9.]*" "$NEWEST/config.json" 2>/dev/null | head -1)
  log "config[$KEY] -> ${V:-NOT FOUND}"
done
# W6 validation: the old bug minted ~15 'zero_cadence' certs within 2 boot
# seconds; with the fix the fresh journal must contain none.
ZC=$(grep -c 'zero_cadence' "$NEWEST/journal.jsonl" 2>/dev/null || echo 0)
log "coroner W6 check: zero_cadence certs in fresh journal = $ZC (expect 0)"

# 8) arm watchdog explicitly (belt + suspenders; wd_ensure already did)
bash scripts/stack_watchdog.sh --ensure
sleep 2
pgrep -af 'stack_watchdog' | head -3 || true

# 9) RELEASES/v56 durable bundle
REL="$BASE/RELEASES/v56"
mkdir -p "$REL/config" "$REL/engine" "$REL/bots" "$REL/scripts" \
         "$REL/dashboard/app/api/state" "$REL/dashboard/app/api/engine/ensure" \
         "$REL/dashboard/lib" "$REL/dashboard/components" "$REL/public-site"
cp -a ennead/configs/live.json "$REL/config/ennead-live.json"
[ -f ennead/configs/live.json.v54-backup ] && \
  cp -a ennead/configs/live.json.v54-backup "$REL/config/live.json.v54-backup"
cp -a ennead/tools/run_live.py "$REL/engine/run_live.py"
LS_PATH=$(find ennead -name live_state.py -type f | head -1)
[ -n "$LS_PATH" ] && cp -a "$LS_PATH" "$REL/engine/live_state.py"
cp -a ennead/bots/fovea.py ennead/bots/coroner.py ennead/bots/gatekeeper.py "$REL/bots/"
cp -a revive_stack.sh "$REL/scripts/revive_stack.sh"
cp -a scripts/stack_keeper.sh scripts/stack_watchdog.sh scripts/state-pusher.py \
      scripts/ennead-live-stop.sh "$REL/scripts/"
cp -a dashboard/instrumentation.ts "$REL/dashboard/" 2>/dev/null || true
cp -a dashboard/app/api/state/route.ts "$REL/dashboard/app/api/state/" 2>/dev/null || true
cp -a dashboard/app/api/engine/ensure/route.ts "$REL/dashboard/app/api/engine/ensure/" 2>/dev/null || true
cp -a dashboard/lib/useEnnead.ts "$REL/dashboard/lib/" 2>/dev/null || true
cp -a dashboard/components/Header.tsx "$REL/dashboard/components/" 2>/dev/null || true
cp -a public-site/server.py "$REL/public-site/" 2>/dev/null || true
cp -a STACK_STATE.md "$REL/STACK_STATE.md" 2>/dev/null || true
log "bundle: $REL ($(find "$REL" -type f | wc -l) files)"

# 10) final health snapshot
log "state_age=$(( $(date +%s) - $(stat -c %Y ennead/live/state.json 2>/dev/null || echo 0) ))s"
curl -s -m 5 localhost:3000/api/state 2>/dev/null | head -c 260; echo
log "healthz(3011): $(curl -s -m 5 127.0.0.1:3011/healthz 2>/dev/null)"
log "pusher: $(tail -n 1 runs/state-pusher.log 2>/dev/null)"
log "watchdog procs: $(pgrep -fc 'stack_watchdog.sh' || echo 0)"
log "pending revive parents (do NOT kill): $(pgrep -fc 'revive_stack.sh' || echo 0)"
log "=== apply_v56 done ==="
