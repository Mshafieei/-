#!/usr/bin/env bash
# ENNEAD dry-live — start both the engine and the dashboard (idempotent).
# Usage:  bash scripts/ennead-live-start.sh
set -u
cd "$(dirname "$0")/.."

# ---- 1. engine (dry-live supervisor, 5 symbols, real 1m candles) ----------
# v4.0 (DEBUG-W2 F): verify the pid is REALLY a run_live process — a
# recycled PID after a sandbox restore used to false-positive "already
# running" while the engine was dead. run_live also holds an exclusive
# flock (ennead/live/state.lock) as the final guard.
ENGINE_PID="$(cat ennead/live/engine.pid 2>/dev/null || true)"
ENGINE_ALIVE=0
if [ -n "${ENGINE_PID}" ] && [ -r "/proc/${ENGINE_PID}/cmdline" ] \
   && tr '\0' ' ' < "/proc/${ENGINE_PID}/cmdline" 2>/dev/null | grep -q "run_live"; then
    ENGINE_ALIVE=1
fi
if [ "$ENGINE_ALIVE" = "1" ]; then
    echo "engine already running (pid ${ENGINE_PID})"
else
    setsid nohup python3 -X faulthandler -m ennead.tools.run_live \
        --symbols BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,DOGEUSDT \
        --config ennead/configs/live.json \
        --warmup 350 --poll 12 --write-every 2 \
        --state ennead/live/state.json \
        > ennead/live/engine.log 2>&1 < /dev/null &
    echo $! > ennead/live/engine.pid
    echo "engine started (pid $(cat ennead/live/engine.pid))"
fi

# ---- 2. dashboard (Next.js on 0.0.0.0:3000) -------------------------------
# v4.0 (DEBUG-W2 E): probe the ENNEAD-specific API, not just any listener —
# the VRC dashboard also binds :3000, so a bare curl used to report
# "already running" while the ENNEAD dashboard never started. The VRC
# dashboard now lives on :3100.
if curl -s -m 3 -o /dev/null http://localhost:3000/api/state; then
    echo "dashboard already running on :3000"
else
    cd dashboard && setsid nohup npm run dev > dev.log 2>&1 < /dev/null &
    echo "dashboard started on :3000 (log: dashboard/dev.log)"
fi

echo
echo "state:   ennead/live/state.json   (refreshes every ~2s)"
echo "journal: runs/live/<SYMBOL>/session-*/journal.jsonl"
echo "ensure:  curl localhost:3000/api/engine/ensure   (auto-restart)"
echo "stop:    bash scripts/ennead-live-stop.sh"
