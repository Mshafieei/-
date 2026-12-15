#!/usr/bin/env bash
# ENNEAD dry-live — graceful stop (engine writes per-session reports).
set -u
cd "$(dirname "$0")/.."

if [ -f ennead/live/engine.pid ]; then
    PID="$(cat ennead/live/engine.pid)"
    if kill -0 "$PID" 2>/dev/null; then
        kill -TERM "$PID"
        echo "engine stopping (pid $PID) — waiting for clean session reports…"
        for _ in $(seq 1 45); do kill -0 "$PID" 2>/dev/null || break; sleep 1; done
        kill -0 "$PID" 2>/dev/null && kill -KILL "$PID"
        echo "engine stopped"
    else
        echo "engine not running"
    fi
    rm -f ennead/live/engine.pid
else
    echo "no pid file (engine not started via this script?)"
fi
echo "dashboard left running on :3000 (stop it manually if needed)"
