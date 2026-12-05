#!/usr/bin/env bash
# Auto-import: git pull of the athlete repo (metrics/*.md), new HealthFit .fit files, Garmin Personal API .fit
# (opt-in garmin.pull, ADR 0005), metrics → db/training.duckdb.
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

# Garmin Personal API (opt-in): a second .fit folder; a failed pull (expired key …) never blocks HealthFit
TARGETS=("$HF")
if [ "$("$PY" -m training config garmin.pull)" = "true" ]; then
  GD="$("$PY" -m training config data.garmin_dir)"
  if out=$("$PY" -m training garmin pull 2>&1); then
    log "garmin pull: $(printf '%s' "$out" | head -1)"
  else
    log "garmin pull FAILED: $(printf '%s' "$out" | tail -1)"
  fi
  [ -d "$GD" ] && TARGETS+=("$GD")
fi

for attempt in 1 2 3; do
  if out=$("$PY" "$ROOT/db/import_fit.py" "${TARGETS[@]}" 2>&1); then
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

# Fresh data → read-only dashboard mirror on the Pi (rsync sends only what changed).
# Full output of every attempt goes to db/deploy-last.log (overwritten per run) — the last
# line alone (e.g. rsync "unexpected end of file") hides the real cause. One retry after 30s.
if [ "${AUTO_DEPLOY:-1}" = "1" ]; then
  DEPLOY_LOG="$ROOT/db/deploy-last.log"
  : > "$DEPLOY_LOG"
  for attempt in 1 2; do
    printf '=== %s attempt %s\n' "$(date '+%F %T')" "$attempt" >> "$DEPLOY_LOG"
    out=$("$ROOT/scripts/deploy-dashboard.sh" 2>&1); rc=$?
    if [ "$rc" = 0 ]; then
      printf '%s\n' "$out" >> "$DEPLOY_LOG"
      retry=""; [ "$attempt" = 2 ] && retry=" (retry)"
      log "deploy ok$retry: $(printf '%s' "$out" | grep '^status:' | tail -1)"
      break
    fi
    printf '%s\nexit %s\n' "$out" "$rc" >> "$DEPLOY_LOG"
    # first error line (not just the last) so the Paperclip report shows the cause
    first_err=$(printf '%s' "$out" | grep -iE 'error|failed|denied|refused|timed out' | head -1)
    log "deploy FAILED (attempt $attempt, exit $rc): ${first_err:-$(printf '%s' "$out" | tail -1)} | last: $(printf '%s' "$out" | tail -1) | see db/deploy-last.log"
    [ "$attempt" = 1 ] && sleep "${DEPLOY_RETRY_DELAY:-30}"
  done
fi
