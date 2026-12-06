#!/usr/bin/env bash
# `make deploy`: read-only dashboard mirror on a host (athlete/config.toml → dashboard.deploy_host, e.g. a Raspberry Pi on the tailnet).
#
# Builds dashboard/ here, rsyncs repo files + DuckDB + dist to the Pi (no .git), installs runtime
# deps there (bun, Python venv with the same duckdb), runs it as systemd user service
# `training-dashboard` and serves it at https://<host>.<tailnet>.ts.net:1600.
# DASHBOARD_MIRROR=1 on the Pi: no git sync/push, no coach chat (src/lib/repo.ts).
# Data is a snapshot: refreshed daily by scripts/auto-import.sh, or re-run `make deploy`.
set -euo pipefail

ROOT_=$(cd "$(dirname "$0")/.." && pwd)
HOST=${DEPLOY_HOST:-$("$ROOT_/db/.venv/bin/python" -m training config dashboard.deploy_host)}   # athlete/config.toml
[ -n "$HOST" ] || { echo "no deploy host: set dashboard.deploy_host in athlete/config.toml or DEPLOY_HOST"; exit 2; }
DEST=${DEPLOY_DIR:-training}   # relative to the remote home
PORT=${PORT:-1600}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BUN=$(command -v bun || echo "$HOME/.bun/bin/bun")
# No prompts (daily import runs unattended): fail instead of waiting for a passphrase.
SSH="ssh -o BatchMode=yes -o ConnectTimeout=15"
DUCKDB=$("$ROOT/db/.venv/bin/python" -c 'import duckdb; print(duckdb.__version__)')

echo "== build"
(cd "$ROOT/dashboard" && "$BUN" run build)

echo "== sync files -> $HOST:~/$DEST"
rsync -az --delete -e "$SSH" \
  --exclude .git --exclude node_modules --exclude .astro \
  --exclude db/.venv --exclude db/backups --exclude db/dump \
  --exclude __pycache__ --exclude .pytest_cache --exclude .DS_Store \
  "$ROOT/" "$HOST:$DEST/"

echo "== remote setup + restart"
$SSH "$HOST" DEST="$DEST" PORT="$PORT" DUCKDB="$DUCKDB" bash -s <<'EOF'
set -euo pipefail
cd ~/"$DEST"
[ -x ~/.bun/bin/bun ] || curl -fsSL https://bun.sh/install | bash >/dev/null
(cd dashboard && ~/.bun/bin/bun install --production --frozen-lockfile --silent)
[ -x db/.venv/bin/python ] || python3 -m venv db/.venv
db/.venv/bin/python -c "import duckdb, sys; sys.exit(duckdb.__version__ != '$DUCKDB')" 2>/dev/null \
  || db/.venv/bin/pip install -q "duckdb==$DUCKDB"
# duckdb needs pytz to hand TIMESTAMPTZ values to Python (workout detail view fails without it)
db/.venv/bin/python -c "import pytz" 2>/dev/null || db/.venv/bin/pip install -q pytz

mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/training-dashboard.service <<UNIT
[Unit]
Description=Training dashboard (read-only mirror, make deploy)
After=network-online.target

[Service]
WorkingDirectory=%h/$DEST/dashboard
Environment=HOST=127.0.0.1 PORT=$PORT DASHBOARD_MIRROR=1
ExecStart=%h/.bun/bin/bun dist/server/entry.mjs
Restart=on-failure

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now training-dashboard >/dev/null 2>&1
systemctl --user restart training-dashboard
sudo -n tailscale serve --bg --https="$PORT" "http://127.0.0.1:$PORT" >/dev/null

for _ in $(seq 60); do curl -fs -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 1; done
echo "status: $(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/")"
echo "url:    https://$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))'):$PORT"
EOF
