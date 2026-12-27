#!/usr/bin/env bash
# Consistency lint for the training engine + athlete data.
# Checks here: current-race symlink, .mcp.json, STATUS-log upkeep. Everything else runs in `training lint`;
# simple rules (spacing, counts, doc length, staleness, forbidden words) are data: training/rules.toml,
# overridden by athlete/rules.toml. Add new rules there, not here. Run manually or as a pre-commit hook.
# Athlete data dir = training.repo.ROOT ($TRAINING_ATHLETE, else ./athlete, else templates/athlete).
#
# Usage: scripts/lint.sh
set -uo pipefail

cd "$(dirname "$0")/.." || exit 2
ENGINE="$(pwd)"
PY_BIN="$ENGINE/db/.venv/bin/python"
if [ -x "$PY_BIN" ] && ATHLETE="$("$PY_BIN" -c 'from training.repo import ROOT; print(ROOT)' 2>/dev/null)"; then :
else ATHLETE="${TRAINING_ATHLETE:-$ENGINE/athlete}"; fi
[ -d "$ATHLETE" ] || { echo "athlete data dir missing: $ATHLETE (clone your athlete repo to ./athlete or run the onboarding skill)"; exit 2; }
echo "athlete data: $ATHLETE"
cd "$ATHLETE" || exit 2

ERRORS=0
WARNINGS=0
err()  { printf '  \033[31mFAIL\033[0m %s\n' "$1"; ERRORS=$((ERRORS+1)); }
warn() { printf '  \033[33mWARN\033[0m %s\n' "$1"; WARNINGS=$((WARNINGS+1)); }
ok()   { printf '  \033[32mOK\033[0m   %s\n' "$1"; }

echo "== 1. current-race symlink =="
# while-read, not mapfile: macOS /bin/bash is 3.2 (no mapfile)
CR=()
while IFS= read -r f; do CR+=("$f"); done < <(find races -maxdepth 1 -name 'current-race-*.md' 2>/dev/null)
if [ "${#CR[@]}" -eq 0 ]; then
  ok "no current race (none active)"
elif [ "${#CR[@]}" -gt 1 ]; then
  err "multiple current-race files: ${CR[*]} (expect exactly one)"
else
  f="${CR[0]}"
  if [ -L "$f" ]; then
    tgt="$(readlink "$f")"
    if [ -e "races/$tgt" ]; then ok "$f -> $tgt (resolves)"; else err "$f -> $tgt (BROKEN symlink)"; fi
  elif [ -f "$f" ]; then
    warn "$f is a regular file, not a symlink (convention: symlink to archive race file)"
  fi
fi

echo "== 2. engine repo =="
[ -e "$ENGINE/.mcp.json" ] && err ".mcp.json present (should be removed)" || ok ".mcp.json absent"

echo "== 3. STATUS-log (history lives there) =="
if [ ! -f STATUS-log.md ]; then
  err "STATUS-log.md missing (history lives there)"
else
  sd=$(grep -iE 'Last updated' STATUS.md | head -1 | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}' | head -1)
  ld=$(grep -oE '^- [0-9]{4}-[0-9]{2}-[0-9]{2}' STATUS-log.md | head -1 | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}')
  if [ -n "$sd" ] && [ -n "$ld" ] && [[ "$ld" < "$sd" ]]; then
    err "STATUS-log.md newest entry ($ld) older than STATUS.md Last updated ($sd) — add a log entry"
  else
    ok "STATUS-log.md up to date (newest entry ${ld:-none})"
  fi
  # entries older than MAX_LOG_AGE days belong in STATUS-log-archive.md (skills read only the newest ~10);
  # `training statuslog archive` moves them, the check below only fires when that could not run
  MAX_LOG_AGE=60
  if [ -x "$PY_BIN" ] && moved=$("$PY_BIN" -m training statuslog archive 2>/dev/null); then
    case "$moved" in *verschoben*) ok "$moved (bitte mit committen)" ;; esac
  fi
  cutoff=$(python3 -c "import datetime;print(datetime.date.today()-datetime.timedelta(days=$MAX_LOG_AGE))")
  oldest=$(grep -oE '^- [0-9]{4}-[0-9]{2}-[0-9]{2}' STATUS-log.md | grep -oE '[0-9-]{10}' | sort | head -1)
  if [ -n "$oldest" ] && [[ "$oldest" < "$cutoff" ]]; then
    warn "STATUS-log.md has entries older than ${MAX_LOG_AGE}d (oldest $oldest) — move them to STATUS-log-archive.md"
  else
    ok "STATUS-log.md entries within ${MAX_LOG_AGE}d (oldest ${oldest:-none})"
  fi
fi

echo
echo "== 4. training.lint (rules.toml, plan format, Kraft vs. travel, strength pointer, race predictions, threshold trend, schedule) =="
# Plan parsing lives in training/plan.py (ADR 0001); checks in training/lint.py.
# Override for a deliberate Kraft-on-travel day: put `<!-- lint-allow: kraft-travel — reason -->`
# inside that day's section in trainings/week-*.md.
cd "$ENGINE" || exit 2
if [ -x "$PY_BIN" ] && "$PY_BIN" -c 'import training.lint' 2>/dev/null; then
  while IFS= read -r l; do
    case "$l" in
      SECTION:*) echo " -- ${l#SECTION:}" ;;
      OK:*) ok "${l#OK:}" ;;
      WARN:*) warn "${l#WARN:}" ;;
      ERR:*) err "${l#ERR:}" ;;
      *) [ -n "$l" ] && err "$l" ;;
    esac
  done < <("$PY_BIN" -m training lint 2>&1)
else
  warn "plan checks skipped — training package not installed (db/.venv/bin/python -m pip install -e '.[dev]')"
fi


if [ "$ERRORS" -gt 0 ]; then
  printf '\033[31m%d error(s), %d warning(s)\033[0m\n' "$ERRORS" "$WARNINGS"; exit 1
elif [ "$WARNINGS" -gt 0 ]; then
  printf '\033[33m0 errors, %d warning(s)\033[0m\n' "$WARNINGS"; exit 0
else
  printf '\033[32mAll checks passed\033[0m\n'; exit 0
fi
