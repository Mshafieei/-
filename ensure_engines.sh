#!/usr/bin/env bash
# ensure_engines.sh — one-shot engine keeper (cron/manual friendly).
#
# Guarantees the engine-watchdog bun service is up (starting it if needed),
# then asks it to ensure all 4 realdata/paper_live.py engines are alive.
# IDEMPOTENT and ALWAYS exits 0 — this runs from cron and must report, not fail.
#
# Absolute paths everywhere; no assumptions about the caller's cwd.

# cron often has a minimal PATH — normalize it first
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:$PATH"

# ---------------------------------------------------------------------------
# 0) SELF-HEALING REDEPLOY (added 2026-12-08 after the realdata-wipe incident,
#    v2 after the SECOND wipe at 21:13Z): the sandbox snapshot/restore can
#    WIPE the whole realdata/ tree (engine host, state, trades, logs —
#    happened 2026-12-08 ~07:00Z AND 21:13Z).  Only git-tracked files and
#    /tmp survive restores.  Redeploy order (newest code first):
#      1. engine-host/paper_live.py   (git-tracked durable copy — v1.9.9)
#      2. /tmp/vrc-state-mirror/paper_live.py  (watchdog's 60 s mirror)
#      3. newest vrc_scalp_v*.zip    (last resort — may be older)
# ---------------------------------------------------------------------------
REDATA="/home/z/my-project/realdata"
HOST="$REDATA/paper_live.py"
HOST_DURABLE="/home/z/my-project/engine-host/paper_live.py"
MIRROR_HOST="/tmp/vrc-state-mirror/paper_live.py"
VENVPY="/home/z/.venv/bin/python3"
[ -x "$VENVPY" ] || VENVPY="/usr/bin/python3"
if [ ! -f "$HOST" ]; then
  echo "[ensure_engines] engine host MISSING (realdata wiped by restore?) — auto-redeploying"
  if [ -f "$HOST_DURABLE" ]; then
    mkdir -p "$REDATA/state"
    /bin/cp "$HOST_DURABLE" "$HOST"
    echo "[ensure_engines] redeployed engine from engine-host/paper_live.py (git-tracked, v1.9.9)"
  elif [ -f "$MIRROR_HOST" ]; then
    mkdir -p "$REDATA/state"
    /bin/cp "$MIRROR_HOST" "$HOST"
    echo "[ensure_engines] redeployed engine from /tmp/vrc-state-mirror/paper_live.py"
  else
    LATEST_ZIP="$(ls -1 /home/z/my-project/vrc_scalp_v*.zip 2>/dev/null | sort -V | tail -1)"
    if [ -z "$LATEST_ZIP" ]; then
      echo "[ensure_engines] FATAL: no engine-host copy, no /tmp mirror, no vrc_scalp_v*.zip — cannot redeploy"
    else
      rm -rf /tmp/vrc_redeploy && mkdir -p /tmp/vrc_redeploy
      /usr/bin/unzip -q -o "$LATEST_ZIP" -d /tmp/vrc_redeploy
      REL_DIR="$(ls -1d /tmp/vrc_redeploy/*/ 2>/dev/null | head -1)"
      if [ -n "$REL_DIR" ] && [ -f "$REL_DIR/paper_live/paper_live.py" ]; then
        mkdir -p "$REDATA/state"
        /bin/cp "$REL_DIR/paper_live/paper_live.py" "$HOST"
        [ -f "$REL_DIR/paper_live/replay.py" ] && /bin/cp "$REL_DIR/paper_live/replay.py" "$REDATA/replay.py"
        /bin/cp "$REL_DIR"/vrc_scalp/*.py /home/z/my-project/vrc_scalp/vrc_scalp/ 2>/dev/null
        /usr/bin/find /home/z/my-project/vrc_scalp /home/z/my-project/realdata -name __pycache__ -type d -exec /bin/rm -rf {} + 2>/dev/null
        echo "[ensure_engines] redeployed engine from $(basename "$LATEST_ZIP") (zip fallback)"
      else
        echo "[ensure_engines] FATAL: unexpected zip layout in $(basename "$LATEST_ZIP") — manual recovery needed"
      fi
    fi
  fi
fi
# state self-heal: a wiped state dir recovers from the watchdog mirrors
# (newest first) — equity/counters/calibrator ring survive restores.
# v2.0.0 (AUDIT-4b F7): per-engine sentinel (partial wipes that spared the
# old single sentinel never restored) + cp -n so a live engine's fresher
# state is never overwritten by the mirror.
for BASE in honest_BTCUSDT honest_SOLUSDT honest_DOGEUSDT exectest_BTCUSDT; do
  if [ ! -f "$REDATA/state/$BASE.json" ]; then
    for SRC in /tmp/vrc-state-mirror/state /home/z/my-project/engine-state-mirror; do
      if [ -d "$SRC" ]; then
        mkdir -p "$REDATA/state"
        /bin/cp -n "$SRC"/*.json "$REDATA/state/" 2>/dev/null
        /bin/cp -n "$SRC"/*.csv "$REDATA/state/" 2>/dev/null
        echo "[ensure_engines] state restored from $SRC (missing $BASE)"
        break
      fi
    done
    break
  fi
done

WD_DIR="/home/z/my-project/mini-services/engine-watchdog"
BUN="/usr/local/bin/bun"
CURL="/usr/bin/curl"
PY3="/usr/bin/python3"
HEALTH_URL="http://127.0.0.1:3011/healthz"
ENSURE_URL="http://127.0.0.1:3011/ensure"

# ---------------------------------------------------------------------------
# 1) Is the watchdog up? If not, start it, then poll healthz up to 15s.
# ---------------------------------------------------------------------------
healthz_ok() {
  # body must be exactly "ok"
  "$CURL" -s -m 2 "$HEALTH_URL" 2>/dev/null | /usr/bin/grep -q '^ok$'
}

if healthz_ok; then
  echo "[ensure_engines] watchdog healthy on 127.0.0.1:3011"
else
  echo "[ensure_engines] watchdog NOT responding — starting it now"
  # v1.9.7 (R1 finding 7): run WITHOUT --hot — a hot reload mid-pass resets
  # module state and can orphan a post-SIGKILL respawn for a full tick.
  ( cd "$WD_DIR" && nohup "$BUN" run start >> watchdog.out 2>&1 & )

  waited=0
  while [ "$waited" -lt 15 ]; do
    sleep 1
    waited=$((waited + 1))
    if healthz_ok; then
      echo "[ensure_engines] watchdog came up after ${waited}s"
      break
    fi
  done
  if ! healthz_ok; then
    echo "[ensure_engines] WARNING: watchdog still unhealthy after ${waited}s — see $WD_DIR/watchdog.out"
  fi
fi

# ---------------------------------------------------------------------------
# 2) Run one ensure pass through the watchdog (waives the 90s cold-start grace
#    for engines with no process; crash-loop cooldown still applies).
# ---------------------------------------------------------------------------
echo "[ensure_engines] running ensure pass (this may take a few minutes if engines must be spawned)..."
RESULT=$("$CURL" -s -m 180 "$ENSURE_URL" 2>/dev/null)

if [ -z "$RESULT" ]; then
  echo "[ensure_engines] ERROR: empty response from $ENSURE_URL (watchdog down or timed out)"
else
  echo "$RESULT"

  # human-readable one-line-per-engine summary (jq primary, python fallback)
  SUMMARY=$(printf '%s' "$RESULT" | /usr/bin/jq -r \
    '.results[] | "[ensure] \(.id): \(.action)\(if .pid then " (pid \(.pid))" else "" end)"' 2>/dev/null)
  if [ -z "$SUMMARY" ]; then
    SUMMARY=$(printf '%s' "$RESULT" | "$PY3" -c '
import json, sys
try:
    d = json.load(sys.stdin)
    for r in d.get("results", []):
        pid = r.get("pid")
        print("[ensure] %-18s %-12s %s" % (r.get("id", "?"), r.get("action", "?"), ("(pid %s)" % pid) if pid else ""))
except Exception as e:
    print("[ensure] could not parse ensure response:", e)
' 2>/dev/null)
  fi
  [ -n "$SUMMARY" ] && printf '%s\n' "$SUMMARY"
fi

# ---------------------------------------------------------------------------
# 3) How many engines are running right now?
#    (precise pattern: the engine cmdline is "…/paper_live.py --symbol X …";
#    a bare "paper_live.py" would also match editors/greps holding the name)
# ---------------------------------------------------------------------------
RUNNING=$(/usr/local/bin/pgrep -fc 'paper_live\.py .*--symbol' 2>/dev/null)
[ -z "$RUNNING" ] && RUNNING=0
echo "engines running: ${RUNNING}"

exit 0
