#!/usr/bin/env bash
# stack_keeper.sh — v1 (2026-12-14, resilience task 3-c)
#
# Single idempotent entrypoint for the external cron keeper and agents:
#   CHECK ALL -> (only if unhealthy) REVIVE via revive_stack.sh -> VERIFY
#   -> retry up to KEEPER_TRIES (3) revives with short sleeps.
#
# Safety rules (non-negotiable):
#   * NEVER kills anything (no kill/pkill). Long-running 'revive' parents ARE
#     the engine's parents — killing them kills the engines.
#   * NEVER touches ennead/live/state.lock; never edits configs/ledgers/state.
#   * Revival only through revive_stack.sh (spawn-only, flock-deduped).
#   * FLAT guard: aggregate.open_positions read every round. Engine WEDGED
#     (pid alive, state stale) + NOT FLAT -> alert only (spawn is futile:
#     state.lock is held; killing is forbidden). Engine DEAD -> revive, with a
#     loud warning when open>0 (boot restart-settles them as tagged-synthetic,
#     by design). FLAT_STRICT=1 makes not-FLAT a hard block on engine revival
#     (operator opt-in; NOT recommended: positions can never close while the
#     engine is dead — it trades a bounded settlement for an unbounded outage).
#
# Exit codes: 0=healthy  1=revived (verified)  2=failed / guard refused
# Log: runs/keeper.log (durable across recycles) + same lines on stdout.
# Usage: bash /home/z/my-project/scripts/stack_keeper.sh [all|engines]

set -u
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:$PATH"

BASE="/home/z/my-project"
MODE="${1:-all}"
case "$MODE" in all|engines) ;; *) MODE="all" ;; esac

STATE="$BASE/ennead/live/state.json"
PIDF="$BASE/ennead/live/engine.pid"
PUSHLOG="$BASE/runs/state-pusher.log"
KEEPLOG="$BASE/runs/keeper.log"
LOCKF="$BASE/runs/keeper.lock"

TRIES="${KEEPER_TRIES:-3}"
SLEEP_RETRY="${KEEPER_SLEEP:-25}"
STATE_FRESH_S="${KEEPER_STATE_FRESH:-30}"
PUSHLOG_FRESH_S="${KEEPER_PUSHLOG_FRESH:-120}"
JOURNAL_FRESH_S="${KEEPER_JOURNAL_FRESH:-900}"   # soft: journals are event-driven
FLAT_STRICT="${FLAT_STRICT:-0}"

mkdir -p "$BASE/runs" 2>/dev/null || true

ts()   { date -u +%Y-%m-%dT%H:%M:%SZ; }
klog() {  # stdout for the calling agent + durable append
  local line; line="[$(ts)] [keeper] $*"
  printf '%s\n' "$line"
  printf '%s\n' "$line" >> "$KEEPLOG" 2>/dev/null || true
}

# --- one keeper at a time (overlaps are skipped, not queued) ---------------
exec 9>>"$LOCKF" 2>/dev/null || true
if command -v flock >/dev/null 2>&1; then
  flock -n 9 || { klog "SKIP — another keeper is still running (exit 0)"; exit 0; }
fi

# --- helpers -----------------------------------------------------------------
age_of() {  # $1=file -> seconds since mtime; -1 if missing
  [ -f "$1" ] || { echo -1; return 0; }
  local m; m="$(stat -c %Y "$1" 2>/dev/null || echo 0)"
  echo $(( $(date +%s 2>/dev/null || echo 0) - m ))
}

if command -v ss >/dev/null 2>&1; then
  port_up() { ss -ltn 2>/dev/null | grep -q ":$1 "; }
else
  port_up() { curl -sf -m 3 -o /dev/null "http://127.0.0.1:$1/" 2>/dev/null; }
fi

engine_pid_alive() {  # the LIVE engine (never the experiment instance)
  local pid cmd
  pid="$(cat "$PIDF" 2>/dev/null || true)"
  [ -n "$pid" ] || return 1
  [ -r "/proc/$pid/cmdline" ] || return 1
  cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" || return 1
  printf '%s' "$cmd" | grep -q "run_live" || return 1
  printf '%s' "$cmd" | grep -q "live/state\.json" || return 1
  return 0
}

pusher_alive() { pgrep -f "scripts/state-pusher\.py" >/dev/null 2>&1; }

flat_positions() {  # open-position count; safe default 0 if state missing/corrupt
  local n
  n="$(STATE_FILE="$STATE" python3 - 2>/dev/null <<'PY'
import json, os
try:
    d = json.load(open(os.environ["STATE_FILE"], "rb"))
    a = d.get("aggregate") if isinstance(d, dict) else None
    n = a.get("open_positions") if isinstance(a, dict) else None
    if isinstance(n, bool) or not isinstance(n, int):
        ps = d.get("per_symbol") if isinstance(d, dict) else None
        n = sum(1 for s in ps.values()
                if isinstance(s, dict) and s.get("position")) \
            if isinstance(ps, dict) else 0
    print(max(int(n), 0))
except Exception:
    print(0)
PY
)" || n=""
  case "$n" in ''|*[!0-9]*) n=0 ;; esac
  echo "$n"
}

journal_age() {  # newest live journal mtime age; -1 = none
  local a
  a="$(python3 - 2>/dev/null <<'PY'
import glob, os, time
fs = glob.glob('/home/z/my-project/runs/live/*/session-*/journal.jsonl')
print(int(time.time() - max(os.path.getmtime(f) for f in fs)) if fs else -1)
PY
)" || a=""
  case "$a" in ''|*[!0-9-]*) a=-1 ;; esac
  echo "$a"
}

has_reason() { printf '%s' "$REASONS" | grep -q "$1"; }

# --- check-all: REASONS=hard (revive trigger); WARNS=soft (log only) --------
check_all() {
  REASONS=""; WARNS=""
  local sa pla ja
  sa="$(age_of "$STATE")"

  if engine_pid_alive; then
    if [ "$sa" -lt 0 ] || [ "$sa" -gt "$STATE_FRESH_S" ]; then
      REASONS="$REASONS|engine_wedged(state ${sa}s)"
    fi
  else
    REASONS="$REASONS|engine_dead"
  fi
  if [ "$sa" -lt 0 ] || [ "$sa" -gt "$STATE_FRESH_S" ]; then
    REASONS="$REASONS|state_stale(${sa}s)"
  fi

  if port_up 3000; then
    curl -sf -m 8 -o /dev/null http://127.0.0.1:3000/api/state \
      || REASONS="$REASONS|dash_api_state_bad"
  else
    REASONS="$REASONS|dash_3000_down"
  fi

  if port_up 3011; then
    [ "$(curl -sf -m 5 http://127.0.0.1:3011/healthz 2>/dev/null)" = "ok" ] \
      || REASONS="$REASONS|watchdog_healthz_bad"
  else
    REASONS="$REASONS|watchdog_3011_down"
  fi

  if pusher_alive; then
    pla="$(age_of "$PUSHLOG")"
    if [ "$pla" -lt 0 ] || [ "$pla" -gt "$PUSHLOG_FRESH_S" ]; then
      WARNS="$WARNS|pusher_wedged(log ${pla}s)"  # alive-but-silent: revive can't fix (no killing)
    fi
  else
    REASONS="$REASONS|pusher_dead"
  fi

  ja="$(journal_age)"
  if [ "$ja" -lt 0 ] || [ "$ja" -gt "$JOURNAL_FRESH_S" ]; then
    WARNS="$WARNS|journal_stale(${ja}s)"
  fi

  [ -z "$REASONS" ]
}

# --- main loop ----------------------------------------------------------------
klog "=== keeper start (mode=$MODE tries=$TRIES flat_strict=$FLAT_STRICT) ==="
revives=0; rc=2
OPEN_POS="$(flat_positions)"
while :; do
  if check_all; then
    if [ "$revives" -eq 0 ]; then rc=0; klog "RESULT healthy — no revive needed"
    else rc=1; klog "RESULT revived — verified healthy after $revives revive(s)"; fi
    break
  fi
  klog "UNHEALTHY revives=$revives flat=$OPEN_POS hard=[${REASONS#|}] soft=[${WARNS#|}]"

  # --- FLAT guard -----------------------------------------------------------
  if has_reason "engine_wedged"; then
    if [ "$OPEN_POS" -gt 0 ]; then
      klog "GUARD engine wedged and NOT FLAT (open=$OPEN_POS): no spawn (state.lock held; killing forbidden) — alert only"
      rc=2; break
    fi
    klog "GUARD engine wedged but FLAT — revive_stack.sh may try a spawn (flock dedupes; it never kills)"
  fi
  if [ "$FLAT_STRICT" = "1" ] && [ "$OPEN_POS" -gt 0 ] \
     && { has_reason "engine_dead" || has_reason "engine_wedged"; }; then
    klog "GUARD FLAT_STRICT=1 with open=$OPEN_POS — engine revive refused (operator opt-in)"
    rc=2; break
  fi
  if [ "$OPEN_POS" -gt 0 ]; then
    klog "WARN open_positions=$OPEN_POS at revive time — engine boot will restart-settle them as tagged-synthetic (by design)"
  fi

  if [ "$revives" -ge "$TRIES" ]; then
    klog "RESULT failed — still unhealthy after $revives revive(s): [${REASONS#|}] soft=[${WARNS#|}]"
    rc=2; break
  fi

  revives=$((revives+1))
  klog "ACTION revive #$revives: bash revive_stack.sh $MODE (spawn-only, never kills)"
  bash "$BASE/revive_stack.sh" "$MODE" >>"$KEEPLOG" 2>&1 \
    || klog "NOTE revive_stack.sh exited nonzero (designed to exit 0; verifying anyway)"
  klog "ACTION revive #$revives dispatched — sleeping ${SLEEP_RETRY}s before verify"
  sleep "$SLEEP_RETRY"
  OPEN_POS="$(flat_positions)"
done

klog "SNAPSHOT state_age=$(age_of "$STATE")s ports=$(port_up 3000 && echo up || echo DOWN)/$(port_up 3011 && echo up || echo DOWN) pusher_log_age=$(age_of "$PUSHLOG")s journal_age=$(journal_age)s flat=$OPEN_POS"
klog "=== keeper end (exit $rc) ==="
exit "$rc"
