#!/usr/bin/env bash
# Build the ZCode Sites stage for the ENNEAD public mirror dashboard (v3).
# TEMPLATE (sanitized) — the real ingest token lives ONLY in the local,
# git-ignored scripts/build_public_site_stage.sh . Provide it via the
# ENNEAD_INGEST_TOKEN environment variable before running this template.
# Stage layout: server.py + public/index.html + boot-state.json + start.sh
set -euo pipefail
BASE=/home/z/my-project
STAGE="$BASE/.zcode-site/stage"

rm -rf "$STAGE"
mkdir -p "$STAGE/public"

cp "$BASE/public-site/server.py" "$STAGE/server.py"
cp "$BASE/public-site/public/index.html" "$STAGE/public/index.html"

# cold-start snapshot: current live engine state (stale-marked by its own ts)
cp "$BASE/ennead/live/state.json" "$STAGE/boot-state.json"

cat > "$STAGE/start.sh" <<'EOF'
#!/usr/bin/env bash
# ENNEAD public mirror (v3) — stdlib-only Python server, no deps to install.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export PORT="${PORT:-3000}"
# $DATA_DIR is ephemeral per instance; server.py seeds it from boot-state.json.
export DATA_DIR="${DATA_DIR:-/data}"
mkdir -p "$DATA_DIR" 2>/dev/null || { export DATA_DIR="$PWD/data"; mkdir -p "$DATA_DIR"; }
# ingest auth token (paper-trading mirror only — not an exchange secret)
# TEMPLATE: token comes from the environment; never hardcode the real value.
export ENNEAD_INGEST_TOKEN="${ENNEAD_INGEST_TOKEN:?set ENNEAD_INGEST_TOKEN locally}"
exec python3 server.py
EOF
chmod +x "$STAGE/start.sh"

python3 -m py_compile "$STAGE/server.py" && echo "py_compile OK"
echo "stage files:"
find "$STAGE" -type f -printf "  %s  %p\n"
