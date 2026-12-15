#!/usr/bin/env bash
# revive_stack.sh — idempotent one-shot revival of the whole paper-trading stack.
#
# Usage:  bash /home/z/my-project/revive_stack.sh [engines|all]   (default: all)
#
#   engines : ENNEAD dry-live engine + VRC watchdog/engines ONLY.
#             Used by dashboard/instrumentation.ts at server boot — the app
#             is already starting there, so starting it again would race.
#   all     : engines + the dashboard PRODUCTION server on :3000
#             (build-if-source-changed, then `next start`). Used by the
#             scheduled keeper (cron) and by hand.
#
# v4.3 note: `next dev`'s turbopack client runtime never hydrates in this
# sandbox (SSR shell only — the eternal «در حال اتصال به موتور…» card), so
# the user-facing app is served PRODUCTION. Hot dev stays available by hand
# during active coding sessions (on another port).
#
# Design rules:
#   - ALWAYS exit 0 (a failed component must never abort the others);
#   - every action is guarded, so re-running is a no-op when healthy;
#   - one '[revive]' status line per component for easy grepping.
set -u
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:$PATH"
BASE="/home/z/my-project"
MODE="${1:-all}"

line() { printf '[%s] [revive] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

run_locked() { # $1=lockfile, rest=command — v56: serialize concurrent revives'
  # npm ci / npm run build (command-scoped flock ONLY — a script-wide lock
  # would be held forever by the lingering do_wait revive parents).
  if command -v flock >/dev/null 2>&1; then
    flock -w 900 "$1" "${@:2}"
  else
    "${@:2}"
  fi
}

state_age_s() { # file age in seconds; returns 1 (no output) if missing
  [ -f "$1" ] || return 1
  printf '%s' "$(( $(date +%s 2>/dev/null || echo 0) - $(stat -c %Y "$1" 2>/dev/null || echo 0) ))"
}

# ---------------------------------------------------------------- 1) ENNEAD --
ennead_pid_ok() {
  local pid
  pid="$(cat "$BASE/ennead/live/engine.pid" 2>/dev/null || true)"
  [ -n "$pid" ] || return 1
  [ -r "/proc/$pid/cmdline" ] || return 1
  tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null | grep -q run_live
}

ennead_ensure() {
  local STATE="$BASE/ennead/live/state.json" age
  if ennead_pid_ok && age="$(state_age_s "$STATE")" && [ "$age" -lt 25 ]; then
    line "ENNEAD: running (pid $(cat "$BASE/ennead/live/engine.pid" 2>/dev/null), state ${age}s fresh)"
    return 0
  fi
  line "ENNEAD: dead or state stale -> spawning supervisor"
  # v4.7 (resilience 3-c): FLAT awareness — log-only (revive never kills and
  # must never deadlock behind open positions; boot restart-settles them as
  # tagged-synthetic by design — the v6.0 settlement books dedupe the costs).
  local OPEN_POS
  OPEN_POS="$(STATE_FILE="$STATE" python3 -c 'import json,os
try:
 d=json.load(open(os.environ["STATE_FILE"],"rb")); a=d.get("aggregate") or {}
 n=a.get("open_positions"); print(n if isinstance(n,int) and n>=0 else 0)
except Exception: print(0)' 2>/dev/null)" || OPEN_POS=0
  case "$OPEN_POS" in ''|*[!0-9]*) OPEN_POS=0 ;; esac
  if [ "$OPEN_POS" -gt 0 ]; then
    line "ENNEAD: WARNING — open_positions=$OPEN_POS at boot; restart-settles them as tagged-synthetic (by design)"
  fi
  # same invocation as scripts/ennead-live-start.sh / /api/engine/ensure;
  # the engine-side flock on ennead/live/state.lock makes dupes harmless.
  (cd "$BASE" && setsid nohup /usr/bin/python3 -X faulthandler \
      -m ennead.tools.run_live \
      --symbols BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,DOGEUSDT \
      --config "$BASE/ennead/configs/live.json" \
      --interval 1m --warmup 350 --poll 12 --write-every 2 \
      --state "$STATE" \
      >> "$BASE/ennead/live/engine.log" 2>&1 < /dev/null &)
  # warm-up burst writes state within ~10s; allow 40s before warning
  local _i
  for _i in $(seq 1 20); do
    sleep 2
    if ennead_pid_ok && age="$(state_age_s "$STATE")" && [ "$age" -lt 25 ]; then
      line "ENNEAD: up (pid $(cat "$BASE/ennead/live/engine.pid" 2>/dev/null))"
      return 0
    fi
  done
  line "ENNEAD: WARNING — still no fresh state after 40s; see ennead/live/engine.log"
  return 0
}

# ------------------------------------------------------- 2) VRC + watchdog --
vrc_ensure() {
  # NON-BLOCKING (v4.3): a blocking `curl -m 180 :3011/ensure` once hung a
  # whole keeper run. The bun watchdog TICKs every 60s by itself and is the
  # real engine keeper — we only have to make sure it is UP; the /ensure
  # call is a fire-and-forget nudge, never something we wait for.
  if curl -s -m 3 http://127.0.0.1:3011/healthz 2>/dev/null | grep -q '^ok$'; then
    line "VRC: watchdog healthy on :3011 (its 60s tick keeps the 4 engines alive)"
    # detached nudge — an /ensure pass asks it to re-check all engines now
    (setsid nohup curl -s -m 240 http://127.0.0.1:3011/ensure >/dev/null 2>&1 &)
    return 0
  fi
  line "VRC: watchdog down -> starting it (ensure_engines.sh, detached)"
  (setsid nohup bash "$BASE/ensure_engines.sh" \
      >> "$BASE/mini-services/engine-watchdog/watchdog.out" 2>&1 &)
}

# ---------------------------------------------------------- 3) dashboard ----
newest_src() { # newest mtime (float string) across the app's source graph
  find "$BASE/dashboard/app" "$BASE/dashboard/lib" "$BASE/dashboard/components" \
       "$BASE/dashboard/instrumentation.ts" "$BASE/dashboard/next.config.mjs" \
       "$BASE/dashboard/package.json" -type f -printf '%T@\n' 2>/dev/null \
    | sort -rn | head -1
}

app_ensure() {
  local LOG="$BASE/dashboard/prod.log"
  # log cap: append across revives but never let it grow unbounded.
  if [ -f "$LOG" ] && [ "$(stat -c %s "$LOG" 2>/dev/null || echo 0)" -gt 5242880 ]; then
    mv -f "$LOG" "$LOG.1" 2>/dev/null || : > "$LOG"
  fi
  # v4.6 (OPS E6 — 2026-12-11 22:28Z recycle incident): /tmp does NOT
  # reliably survive restores (that recycle wiped /tmp/dash-mirror made at
  # 17:30). Two-tier restore now:
  #   node_modules: /tmp mirror when warm (same-boot), else npm ci (network —
  #                 proven; 435 MB is too heavy to keep inside the snapshot).
  #   .next:        /tmp mirror, else the DURABLE in-project mirror
  #                 engine-build-mirror/dash/dash-next/ (PFS-tracked: not
  #                 gitignored, and named dash-next so no gitignore pattern
  #                 of the risky names ever matches it).
  local TM="/tmp/dash-mirror"
  local DM="$BASE/engine-build-mirror/dash"
  if [ ! -d "$BASE/dashboard/node_modules/next" ]; then
    if [ -d "$TM/node_modules/next" ]; then
      line "dashboard: node_modules missing -> restoring from /tmp mirror (fast)"
      rm -rf "$BASE/dashboard/node_modules"
      cp -a "$TM/node_modules" "$BASE/dashboard/node_modules" || true
    fi
    if [ ! -d "$BASE/dashboard/node_modules/next" ]; then
      line "dashboard: node_modules missing -> npm ci (this can take a minute)"
      rm -rf "$BASE/dashboard/node_modules"
      (cd "$BASE/dashboard" && run_locked "$BASE/dashboard/.npmci.lock" \
          npm ci --no-audit --no-fund >> "$LOG" 2>&1)
    fi
  fi
  if [ ! -f "$BASE/dashboard/.next/BUILD_ID" ]; then
    if [ -d "$TM/.next" ]; then
      line "dashboard: .next missing -> restoring from /tmp mirror"
      rm -rf "$BASE/dashboard/.next"
      cp -a "$TM/.next" "$BASE/dashboard/.next" || true
    elif [ -d "$DM/dash-next" ]; then
      line "dashboard: .next missing -> restoring from durable in-project mirror"
      rm -rf "$BASE/dashboard/.next"
      cp -a "$DM/dash-next" "$BASE/dashboard/.next" || true
    fi
  fi
  # rebuild only when the source graph changed since the last good build
  local CUR STAMP
  CUR="$(newest_src)"
  [ -n "$CUR" ] || CUR="none"
  STAMP="$(cat "$BASE/dashboard/.build-stamp" 2>/dev/null || echo none)"
  if [ ! -f "$BASE/dashboard/.next/BUILD_ID" ] || [ "$CUR" != "$STAMP" ]; then
    line "dashboard: source changed / no build -> npm run build (~20s)"
    if (cd "$BASE/dashboard" && run_locked "$BASE/dashboard/.build.lock" \
        npm run build >> "$LOG" 2>&1); then
      printf '%s' "$CUR" > "$BASE/dashboard/.build-stamp"
    else
      line "dashboard: WARNING — build failed; serving the previous build (see prod.log)"
    fi
  fi
  if curl -sf -m 3 -o /dev/null http://localhost:3000/api/state; then
    line "dashboard: running on :3000"
    mirror_dash
    return 0
  fi
  line "dashboard: starting prod server on :3000 (log: dashboard/prod.log)"
  (cd "$BASE/dashboard" && setsid nohup npm start >> "$LOG" 2>&1 < /dev/null &)
}

mirror_dash() {
  # v4.6 (OPS E6): refresh mirrors in the background, but only when content
  # actually changed (BUILD_ID + node_modules mtime) — the old design
  # re-copied ~465 MB on EVERY keeper tick (every 5 min) for nothing.
  # /tmp tier: warm for same-boot restarts (node_modules + .next).
  # Durable tier: engine-build-mirror/ (PFS-tracked, survives snapshot
  # recycles) holds .next only — 435 MB of node_modules is too heavy for
  # the snapshot, so node_modules falls back to npm ci after a recycle.
  local TM="/tmp/dash-mirror"
  local DM="$BASE/engine-build-mirror/dash"
  local STAMPF="$BASE/engine-build-mirror/.mirror-stamp"
  local BID NMV
  BID="$(cat "$BASE/dashboard/.next/BUILD_ID" 2>/dev/null || true)"
  NMV="$(stat -c %Y "$BASE/dashboard/node_modules" 2>/dev/null || echo 0)"
  if [ -n "$BID" ] && [ -f "$STAMPF" ] \
     && [ "$(cat "$STAMPF" 2>/dev/null)" = "${BID} ${NMV}" ] \
     && [ -d "$TM/.next" ] && [ -d "$DM/dash-next" ]; then
    return 0  # mirrors already up to date — skip the heavy copy
  fi
  (
    rm -rf /tmp/dash-mirror.old "$BASE/engine-build-mirror/dash.old"
    [ -d "$TM" ] && mv "$TM" /tmp/dash-mirror.old
    [ -d "$DM" ] && mv "$DM" "$BASE/engine-build-mirror/dash.old"
    mkdir -p "$TM" "$DM"
    [ -d "$BASE/dashboard/node_modules" ] && cp -a "$BASE/dashboard/node_modules" "$TM/node_modules"
    if [ -d "$BASE/dashboard/.next" ]; then
      cp -a "$BASE/dashboard/.next" "$TM/.next"
      cp -a "$BASE/dashboard/.next" "$DM/dash-next"
    fi
    rm -rf /tmp/dash-mirror.old "$BASE/engine-build-mirror/dash.old"
    printf '%s %s' "$BID" "$NMV" > "$STAMPF"
  ) >/dev/null 2>&1 &
}

# ------------------------------------------------- 4) state pusher ----------
pusher_ensure() {
  # streams ennead/live/state.json to the public site's /api/ingest so the
  # «آینه‌ی زنده» shows the REAL engine — never a duplicate cloud engine.
  if pgrep -f "scripts/state-pusher\.py" >/dev/null 2>&1; then
    return 0
  fi
  if [ ! -f "$BASE/scripts/state-pusher.json" ]; then
    line "pusher: no scripts/state-pusher.json — skipped"
    return 0
  fi
  mkdir -p "$BASE/runs"
  line "pusher: starting (engine state -> public site mirror)"
  (cd "$BASE" && setsid nohup /usr/bin/python3 "$BASE/scripts/state-pusher.py" \
      >> "$BASE/runs/state-pusher.log" 2>&1 < /dev/null &)
}

# ------------------------------------------ 5) bug-hound experiment engine --
exp_ensure() {
  # v5.3.2-exp (2026-12-13 audit): isolated second ENNEAD instance that
  # trades MORE on paper (relaxed DIAGNOSTIC gates) so trade-lifecycle bugs
  # surface fast. Fully isolated from the LIVE engine: separate config
  # (live-experiment.json), state dir (ennead/live-exp/), log, and
  # ENNEAD_RUNS_ROOT journals/ledger (runs/exp) — never touches live.json,
  # the live state, or the live ledgers.
  if pgrep -f "configs/live-experiment.json" >/dev/null 2>&1; then
    return 0
  fi
  if [ ! -f "$BASE/ennead/configs/live-experiment.json" ]; then
    line "exp: no live-experiment.json — skipped"
    return 0
  fi
  mkdir -p "$BASE/ennead/live-exp" "$BASE/runs/exp"
  line "exp: starting bug-hound (isolated runs/exp, config live-experiment.json)"
  (cd "$BASE" && ENNEAD_RUNS_ROOT=runs/exp setsid nohup /usr/bin/python3 -X faulthandler \
      -m ennead.tools.run_live \
      --symbols BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,DOGEUSDT \
      --config "$BASE/ennead/configs/live-experiment.json" \
      --interval 1m --warmup 350 --poll 12 --write-every 2 \
      --state "$BASE/ennead/live-exp/state.json" \
      >> "$BASE/ennead/live-exp/engine.log" 2>&1 < /dev/null &)
}

# ------------------------------------------- 6) in-sandbox stack watchdog --
wd_ensure() {
  # v56 (anti-recycle, task 2-c): a 60s in-sandbox watchdog that self-heals
  # component deaths BETWEEN sandbox recycles. A recycle still kills it with
  # the box — every revive (agent first-action, keeper tick, this script)
  # re-arms it here, so the box only stays down until the next external
  # keeper turn boots it.
  # GUARDED: a missing/broken watchdog must NEVER break revival — every
  # failure is swallowed; the external keeper stays the backstop.
  if pgrep -f "scripts/stack_watchdog\.sh" >/dev/null 2>&1; then
    return 0
  fi
  if [ ! -f "$BASE/scripts/stack_watchdog.sh" ]; then
    line "watchdog: scripts/stack_watchdog.sh missing — skipped (keeper is the backstop)"
    return 0
  fi
  mkdir -p "$BASE/runs"
  line "watchdog: arming in-sandbox 60s watchdog (log: runs/watchdog.log)"
  (setsid nohup bash "$BASE/scripts/stack_watchdog.sh" \
      >> "$BASE/runs/watchdog.log" 2>&1 < /dev/null &)
}


# ------------------------------------------- 7) python disk stack guardian ---
guardian_ensure() {
  # v56 (anti-recycle, task 2-b): disk-level python guardian — every 60s it
  # probes state.json freshness + :3000 + :3011 and (rate-limited, 1/300s,
  # detached) spawns `revive_stack.sh all` when something is dead. It is
  # deliberately INDEPENDENT of the bash watchdog (wd_ensure, task 2-c):
  # different runtime + looser thresholds, so one broken keeper never leaves
  # the stack unguarded. Same contract: fully guarded (a broken guardian must
  # NEVER break revival — every failure is swallowed), re-armed by every
  # revive pass, single instance via /tmp/guardian.lock, NEVER kills anything.
  if pgrep -f "scripts/stack_guardian\.py" >/dev/null 2>&1; then
    return 0
  fi
  if [ ! -f "$BASE/scripts/stack_guardian.py" ]; then
    line "guardian: scripts/stack_guardian.py missing — skipped"
    return 0
  fi
  mkdir -p "$BASE/runs"
  line "guardian: arming python stack guardian (log: runs/guardian.log)"
  (setsid nohup /usr/bin/python3 "$BASE/scripts/stack_guardian.py" \
      >> "$BASE/runs/guardian.log" 2>&1 < /dev/null &)
}

# ------------------------------------------------------------------ main ----
ennead_ensure
vrc_ensure
pusher_ensure
exp_ensure
wd_ensure
guardian_ensure
if [ "$MODE" = "all" ]; then
  app_ensure
else
  line "dashboard: skipped (mode=engines — started elsewhere)"
fi
line "done (mode=$MODE)"
exit 0
