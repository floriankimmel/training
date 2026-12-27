#!/usr/bin/env bash
# Hazel trigger: new HealthFit .fit in iCloud -> scripts/auto-import.sh (import, git pull, dashboard mirror).
# Returns at once and works in the background, because Hazel waits for its scripts.
# Setup: scripts/HAZEL-SYNC.md. Log: db/auto-import.log. A failed step shows a macOS notification.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG="$ROOT/db/auto-import.log"

if [ "${1:-}" != "--worker" ]; then
  nohup /bin/bash "$ROOT/scripts/hazel-import.sh" --worker "${1:-}" >/dev/null 2>&1 </dev/null &
  exit 0
fi

# Collect a burst of files into one run: whoever holds the queue lock during the debounce runs for all.
/usr/bin/lockf -k -s -t 0 "$ROOT/db/.hazel-queue.lock" sleep "${AUTO_IMPORT_DEBOUNCE:-20}" || exit 0

# The PID tags this run's log lines, so lines of a parallel daily sync are not mistaken for ours.
printf '%s hazel[%s]: %s\n' "$(date '+%F %T')" "$$" "$(basename "${2:-manual}")" >> "$LOG"
out=$(AUTO_IMPORT_DEBOUNCE=0 AUTO_IMPORT_ECHO=1 /bin/bash "$ROOT/scripts/auto-import.sh" 2>&1); rc=$?
# "attempt N failed" is retried: only a final failure counts
if [ "$rc" -ne 0 ] || printf '%s\n' "$out" | grep -qE 'FAILED|error=[1-9]|attempt 3 failed'; then
  printf '%s hazel[%s]: problem, exit %s\n' "$(date '+%F %T')" "$$" "$rc" >> "$LOG"
  osascript -e 'display notification "See db/auto-import.log" with title "Training import failed"' >/dev/null 2>&1
fi
