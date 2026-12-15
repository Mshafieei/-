#!/usr/bin/env bash
# stack_watchdog.sh — v1 (2026-12-14, anti-recycle task 2-c)
#
# In-sandbox watchdog for the ENNEAD dry-live stack. Checks every 60s:
#   1. ennead/live/state.json age < 90s            (engine alive & writing)
#   2. engine.pid -> /proc/<pid>/cmdline is run_live --state .../live/state.json
#   3. http://127.0.0.1:3000/api/state answers     (dashboard)
#   4. http://127.0.0.1:3011/healthz == "ok"       (VRC watchdog)
#   5. scripts/state-pusher.py process present     (public mirror feed)
# On ANY failure: fires `bash revive_stack.sh all` DETACHED (nohup — never
# waited, NEVER killed) and logs the reason. At most one fire per
# REFIRE_SECS (default 300s) — revive is idempotent (pgrep anchors + the
# engine's own flock on ennead/live/state.lock dedupe any overlap).
#
# SAFETY RULES (non-negotiable — same contract as scripts/stack_keeper.sh):
#   * NEVER kills anything (no kill/pkill anywhere in this file).
#   * NEVER touches ennead/live/state.lock, configs, ledgers, state.json.
#   * Pending `revive_stack.sh` / `ensure_engines.sh` processes are the
#     PARENTS of the running engine/pusher/dashboard (they linger in
#     wait4() forever by design). This script never waits on them and
#     never kills them.
#   * A sandbox recycle kills this watchdog too — it cannot resurrect the
#     box. It is re-armed by every revive (wd_ensure in revive_stack.sh)
#     and by the external 5-min keeper (`stack_watchdog.sh --ensure`).
#
# Modes: (no args) daemon loop | --ensure start-if-absent (exit 0) |
#        --check one-shot status print (exit 0 healthy / 1 unhealthy)
#
# Logs:  runs/watchdog.log (512KB cap, one .1 kept)
#        runs/watchdog-revive.log (revive stdout, same cap)
#        runs/watchdog.pid, runs/watchdog.last-fire
set -u
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:$PATH"

BASE="/home/z/my-project"
STATE="$BASE/ennead/live/state.json"
PIDF="$BASE/ennead/live/engine.pid"
LOG="$BASE/runs/watchdog.log"
RLOG="$BASE/runs/watchdog-revive.log"
PIDFILE="$BASE/runs/watchdog.pid"
FIREFILE="$BASE/runs/watchdog.last-fire"
ENLOG="$BASE/ennead/live/engine.log"

CHECK_EVERY="${WD_CHECK_EVERY:-60}"          # seconds between checks
STATE_FRESH="${WD_STATE_FRESH:-90}"          # state.json must be younger
BOOT_GRACE="${WD_BOOT_GRACE:-180}"           # silence after start (covers
                                             # engine ~40s + npm ci + next start)
REFIRE_SECS="${WD_REFIRE_SECS:-300}"         # min seconds between revive fires
ENGINE_LOG_CAP="${WD_ENGINE_LOG_CAP:-26214400}"  # 25MB; 0 = disable cap
HEARTBEAT_EVERY=10                           # heartbeat line every N checks

mkdir -p "$BASE/runs" 2>/dev/null || true

ts()   { date -u +%Y-%m-%dT%H:%M:%SZ; }

rotate_file() {  # $1=file $2=cap_bytes — keep exactly one .1
  [ -f "$1" ] || return 0
  local sz; sz="$(stat -c %s "$1" 2>/dev/null || echo 0)"
  [ "$sz" -gt "$2" ] || return 0
  mv -f "$1" "$1.1" 2>/dev/null || : > "$1"
}

wlog() {
  rotate_file "$LOG" 524288
  printf '[%s] [watchdog] %s\n' "$(ts)" "$*" >> "$LOG" 2>/dev/null || true
}

age_of() {  # $1=file -> seconds since mtime; -1 if missing
  [ -f "$1" ] || { echo -1; return 0; }
  local m; m="$(stat -c %Y "$1" 2>/dev/null || echo 0)"
  echo $(( $(date +%s 2>/dev/null || echo 0) - m ))
}

engine_pid_alive() {  # the LIVE engine only (never the live-exp instance:
  local pid            # "live/state.json" does not match "live-exp/state.json")
  pid="$(cat "$PIDF" 2>/dev/null || true)"
  [ -n "$pid" ] || return 1
  [ -r "/proc/$pid/cmdline" ] || return 1
  local cmd; cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" || return 1
  printf '%s' "$cmd" | grep -q "run_live" || return 1
  printf '%s' "$cmd" | grep -q "live/state\.json" || return 1
  return 0
}

wd_running() {  # another daemon-loop instance (ignore one-shots and self)
  local p cmd
  for p in $(pgrep -f "stack_watchdog\.sh" 2>/dev/null); do
    [ "$p" = "$$" ] && continue
    [ -r "/proc/$p/cmdline" ] || continue
    cmd="$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null)" || continue
    case "$cmd" in *"--ensure"*|*"--check"*) continue ;; esac
    return 0
  done
  return 1
}

check_all() {  # sets REASONS="|r1|r2|.."; returns 0 when healthy
  REASONS=""
  local a
  a="$(age_of "$STATE")"
  if [ "$a" -lt 0 ] || [ "$a" -gt "$STATE_FRESH" ]; then
    REASONS="${REASONS}|state_stale(${a}s)"
  fi
  engine_pid_alive || REASONS="${REASONS}|engine_dead"
  curl -sf -m 5 -o /dev/null http://127.0.0.1:3000/api/state \
    || REASONS="${REASONS}|dash_3000_down"
  [ "$(curl -sf -m 5 http://127.0.0.1:3011/healthz 2>/dev/null)" = "ok" ] \
    || REASONS="${REASONS}|watchdog_3011_down"
  pgrep -f "scripts/state-pusher\.py" >/dev/null 2>&1 \
    || REASONS="${REASONS}|pusher_dead"
  [ -z "$REASONS" ]
}

fire_revive() {  # detached, never waited, never killed
  rotate_file "$RLOG" 524288
  wlog "FIRE: bash revive_stack.sh all (detached; cooldown ${REFIRE_SECS}s)"
  ( cd "$BASE" && setsid nohup bash "$BASE/revive_stack.sh" all \
      >> "$RLOG" 2>&1 < /dev/null & )
  LAST_FIRE="$(date +%s)"
  printf '%s\n' "$LAST_FIRE" > "$FIREFILE" 2>/dev/null || true
}

# ------------------------------------------------------------------ main ----
case "${1:-}" in
  --ensure)
    # Used by revive_stack.sh (wd_ensure) and the external keeper.
    # Always exit 0 — a broken watchdog must never break its caller.
    if wd_running; then exit 0; fi
    ( cd "$BASE" && setsid nohup bash "$0" >> "$LOG" 2>&1 < /dev/null & )
    exit 0
    ;;
  --check)
    if check_all; then echo "healthy"; exit 0
    else echo "unhealthy: ${REASONS#|}"; exit 1; fi
    ;;
esac

# daemon mode — single instance
if wd_running; then
  echo "[$(ts)] another watchdog loop is already running — exiting" >&2
  exit 0
fi
printf '%s\n' "$$" > "$PIDFILE"
wlog "=== watchdog start (pid $$ every=${CHECK_EVERY}s fresh=${STATE_FRESH}s refire=${REFIRE_SECS}s grace=${BOOT_GRACE}s) ==="

sleep "$BOOT_GRACE"   # let a concurrently-running revive finish spawning
LAST_FIRE=0
[ -f "$FIREFILE" ] && LAST_FIRE="$(cat "$FIREFILE" 2>/dev/null || echo 0)"
case "$LAST_FIRE" in ''|*[!0-9]*) LAST_FIRE=0 ;; esac

n=0; LAST_STATUS="boot"
while :; do
  if check_all; then
    [ "$LAST_STATUS" = "healthy" ] || wlog "healthy — all checks pass"
    LAST_STATUS="healthy"
  else
    [ "$LAST_STATUS" = "unhealthy" ] || wlog "UNHEALTHY: ${REASONS#|}"
    LAST_STATUS="unhealthy"
    now="$(date +%s)"
    if [ $(( now - LAST_FIRE )) -ge "$REFIRE_SECS" ]; then
      fire_revive
    else
      wlog "still unhealthy (${REASONS#|}) — revive cooldown $(( REFIRE_SECS - (now - LAST_FIRE) ))s left"
    fi
  fi
  # gentle maintenance: cap engine.log (O_APPEND-safe in-place truncate;
  # the engine keeps writing to the same inode at the new EOF)
  if [ "$ENGINE_LOG_CAP" -gt 0 ] && [ -f "$ENLOG" ]; then
    sz="$(stat -c %s "$ENLOG" 2>/dev/null || echo 0)"
    if [ "$sz" -gt "$ENGINE_LOG_CAP" ]; then
      cp -f "$ENLOG" "$ENLOG.1" 2>/dev/null || true
      : > "$ENLOG"
      wlog "engine.log capped: ${sz}B -> 0 (previous copy: engine.log.1)"
    fi
  fi
  n=$(( n + 1 ))
  [ $(( n % HEARTBEAT_EVERY )) -eq 0 ] && \
    wlog "heartbeat: status=$LAST_STATUS state_age=$(age_of "$STATE")s"
  sleep "$CHECK_EVERY"
done
