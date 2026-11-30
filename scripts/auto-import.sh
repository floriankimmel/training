#!/usr/bin/env bash
# Auto-import: git pull of the athlete repo (metrics/*.md), new HealthFit .fit files, metrics → db/training.duckdb.
# Run daily by Paperclip — see scripts/PAPERCLIP-SYNC.md (launchd is blocked by TCC).
# Idempotent. Backup (db/backup.sh) at most once per day. Then refreshes the dashboard mirror
# on withalm (scripts/deploy-dashboard.sh = `make deploy`); AUTO_DEPLOY=0 skips it.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/db/.venv/bin/python"
HF="$("$PY" -m training config data.fit_dir)"   # athlete/config.toml → data.fit_dir
LOG="$ROOT/db/auto-import.log"
STAMP="$ROOT/db/.last-backup"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

log() { printf '%s %s\n' "$(date '+%F %T')" "$*" >> "$LOG"; }

# debounce: iCloud writes bursts of files
sleep "${AUTO_IMPORT_DEBOUNCE:-20}"

[ -d "$HF" ] || { log "HealthFit folder missing: $HF"; exit 1; }

# New iCloud files arrive as "dataless" placeholders. Processes spawned by Claude Code /
# Paperclip may not materialize them on read (EDEADLK, "[Errno 11] Resource deadlock
# avoided"), so ask the iCloud daemon to download them first, then wait (max ~2 min).
dataless() { for f in "$HF"/*.fit; do [[ "$(stat -f '%Sf' "$f")" == *dataless* ]] && printf '%s\n' "$f"; done; }
pending=$(dataless)
if [ -n "$pending" ]; then
  log "iCloud: downloading $(printf '%s\n' "$pending" | wc -l | tr -d ' ') dataless file(s)"
  while IFS= read -r f; do brctl download "$f" 2>/dev/null; done <<< "$pending"
  for _ in $(seq 1 24); do [ -z "$(dataless)" ] && break; sleep 5; done
  [ -n "$(dataless)" ] && log "iCloud: still dataless: $(dataless | xargs -I{} basename {} | paste -sd, -)"
fi

for attempt in 1 2 3; do
  if out=$("$PY" "$ROOT/db/import_fit.py" "$HF" 2>&1); then
    log "import_fit: $(printf '%s' "$out" | tail -1)"
    break
  fi
  log "import_fit attempt $attempt failed: $(printf '%s' "$out" | tail -1)"
  sleep 30
done

# metrics/*.md are committed to the athlete repo from another machine/skill → pull before importing them
ATHLETE="${TRAINING_ATHLETE:-$ROOT/athlete}"
if out=$(git -C "$ATHLETE" pull --rebase --autostash 2>&1); then
  log "git pull: $(printf '%s' "$out" | tail -1)"
else
  log "git pull FAILED (continuing with local metrics): $(printf '%s' "$out" | tail -1)"
fi

"$PY" "$ROOT/db/import_metrics.py" >/dev/null 2>&1 && log "import_metrics ok"

# Abgehakt ≠ trainiert: ticked-off reminders without a recorded activity (training/verify.py)
"$PY" -m training verify --days 7 2>&1 | while IFS= read -r l; do log "verify $l"; done

today=$(date +%F)
if [ "$(cat "$STAMP" 2>/dev/null)" != "$today" ]; then
  if "$ROOT/db/backup.sh" >/dev/null 2>&1; then echo "$today" > "$STAMP"; log "backup ok"; else log "backup FAILED"; fi
fi

# Fresh data → read-only dashboard mirror on the Pi (rsync sends only what changed)
if [ "${AUTO_DEPLOY:-1}" = "1" ]; then
  if out=$("$ROOT/scripts/deploy-dashboard.sh" 2>&1); then
    log "deploy ok: $(printf '%s' "$out" | grep '^status:' | tail -1)"
  else
    log "deploy FAILED: $(printf '%s' "$out" | tail -1)"
  fi
fi
