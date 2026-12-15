#!/usr/bin/env bash
# finish_v56.sh — idempotent completion/verification of apply_v56 (which was
# killed by an external timeout mid-run). Covers every possible kill point:
#   no stamp -> (FLAT-check -> stop -> archive+reset) ; ensure engine up ;
#   verify fresh epoch + v56 config + coroner W6 ; arm watchdog ; rebuild
#   the RELEASES/v56 bundle ; final health snapshot. Never kills anything
#   except the live engine via ennead-live-stop.sh (TERM, FLAT-verified).
set -u
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:$PATH"
BASE="/home/z/my-project"
cd "$BASE"
STAMP="runs/.v56-applied"
say() { printf '[%s] [finish] %s\n' "$(date -u +%H:%M:%S)" "$*"; }

# bundle dirs first (so later file writes always have a home)
REL="RELEASES/v56"
mkdir -p "$REL/config" "$REL/engine" "$REL/bots" "$REL/scripts" \
         "$REL/dashboard/app/api/state" "$REL/dashboard/app/api/engine/ensure" \
         "$REL/dashboard/lib" "$REL/dashboard/components" "$REL/public-site" \
         runs/archive-resets

say "--- previous apply log (tail 15) ---"
tail -n 15 runs/v56-apply.log 2>/dev/null || echo "(no log)"
say "stamp: $(cat "$STAMP" 2>/dev/null || echo NONE)"

state_age() { echo $(( $(date +%s) - $(stat -c %Y ennead/live/state.json 2>/dev/null || echo 0) )); }
eng_ok() {
  local pid; pid="$(cat ennead/live/engine.pid 2>/dev/null || echo 0)"
  [ "$pid" -gt 0 ] 2>/dev/null || return 1
  [ -r "/proc/$pid/cmdline" ] || return 1
  tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null | grep -q run_live
}

# 1) complete the epoch reset if it never finished
if [ ! -f "$STAMP" ]; then
  say "reset NOT stamped -> completing stop+archive+reset"
  FLAT=$(python3 -c "
import json
try:
    d = json.load(open('ennead/live/state.json')); a = d.get('aggregate') or {}
    n = a.get('open_positions', 0)
    print(n if isinstance(n, int) and n >= 0 else 1)
except Exception:
    print(1)")
  if [ "$FLAT" != "0" ]; then
    say "NOT FLAT (open_positions=$FLAT) — reset REFUSED (engine left as-is)"
  else
    bash scripts/ennead-live-stop.sh
    TS=$(date -u +%Y%m%dT%H%M%SZ); ARC="runs/archive-resets/reset-$TS"
    mkdir -p "$ARC"
    cp -a ennead/live/state.json "$ARC/state.json"
    for S in BTCUSDT ETHUSDT SOLUSDT XRPUSDT DOGEUSDT; do
      if [ -f "runs/live/$S/trades.jsonl" ]; then
        cp -a "runs/live/$S/trades.jsonl" "$ARC/$S-trades.jsonl"
        mv "runs/live/$S/trades.jsonl" "runs/live/$S/trades.jsonl.arch-v56"
        say "archived $S ($(wc -l < "$ARC/$S-trades.jsonl") rows)"
      fi
    done
    rm -f ennead/live/state.json
    printf '%s\n' "$TS" > "$STAMP"
    say "epoch reset DONE (archive: $ARC)"
  fi
else
  say "reset already stamped ($(cat "$STAMP"))"
fi

# 2) ensure the engine is up (revive is idempotent, arms watchdog too)
if ! eng_ok || [ "$(state_age)" -gt 30 ]; then
  say "engine down/stale -> bash revive_stack.sh all"
  bash revive_stack.sh all
fi
for i in $(seq 1 30); do
  sleep 3
  eng_ok && [ "$(state_age)" -lt 25 ] && break
done
say "engine pid=$(cat ennead/live/engine.pid 2>/dev/null) state_age=$(state_age)s"

# 3) verify fresh epoch + v56 config + coroner W6 fix
python3 -c "
import json
d = json.load(open('ennead/live/state.json')); a = d.get('aggregate') or {}
print('AGG:', {k: a.get(k) for k in (
    'trades', 'wins', 'losses', 'equity', 'pnl', 'fees',
    'open_positions', 'engine_status')})" 2>/dev/null || say "state unreadable"
NEWEST=$(ls -1dt runs/live/*/session-* 2>/dev/null | head -1)
say "newest session: $NEWEST"
for KEY in after_bars min_sl_pct max_value_mult quality_floor_ratio; do
  say "config[$KEY] -> $(grep -o "\"$KEY\": [0-9.]*" "$NEWEST/config.json" 2>/dev/null | head -1)"
done
ZC=$(grep -c 'zero_cadence' "$NEWEST/journal.jsonl" 2>/dev/null || echo 0)
say "coroner W6 check: zero_cadence certs in fresh journal = $ZC (expect 0)"

# 4) arm the in-sandbox watchdog
bash scripts/stack_watchdog.sh --ensure
sleep 2
say "watchdog procs: $(pgrep -fc 'stack_watchdog.sh' || echo 0)"
tail -n 3 runs/watchdog.log 2>/dev/null || true

# 5) rebuild the durable bundle (idempotent)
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
say "bundle: $REL ($(find "$REL" -type f | wc -l) files)"

# 6) final health snapshot
say "dash :3000 -> $(curl -s -o /dev/null -w '%{http_code}' -m 4 http://127.0.0.1:3000/api/state)"
say "vrc  :3011 -> $(curl -s -m 4 http://127.0.0.1:3011/healthz)"
say "pusher -> $(tail -n 1 runs/state-pusher.log 2>/dev/null)"
say "engine.log tail:"; tail -n 3 ennead/live/engine.log 2>/dev/null
say "pending revive parents (do NOT kill): $(pgrep -fc 'revive_stack.sh' || echo 0)"
say "FINISH DONE"
