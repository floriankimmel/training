#!/usr/bin/env bash
# Full test suite, split by file over parallel pytest processes (used by .githooks/pre-commit).
# Every tests/**/test_*.py runs exactly once. Prints one line per shard, the full output of failed ones.
# Usage: scripts/test.sh      TEST_SHARDS=n overrides the process count (default 8)
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
PY="$PWD/db/.venv/bin/python"
N=${TEST_SHARDS:-8}
OUT=$(mktemp -d) || exit 2
trap 'rm -rf "$OUT"' EXIT

# biggest files first, dealt round-robin: file size is a good enough stand-in for run time
i=0
while IFS= read -r f; do echo "$f" >> "$OUT/files.$((i % N))"; i=$((i + 1)); done \
  < <(find tests -name 'test_*.py' -exec ls -S {} +)
[ "$i" -gt 0 ] || { echo "no test files found"; exit 2; }

pids=()
for list in "$OUT"/files.*; do
  s=${list##*.}
  # shellcheck disable=SC2046  # test file names have no spaces
  "$PY" -m pytest -q -p no:cacheprovider $(cat "$list") > "$OUT/log.$s" 2>&1 &
  pids[$s]=$!
done

rc=0
for s in "${!pids[@]}"; do
  if wait "${pids[$s]}"; then tail -1 "$OUT/log.$s"; else rc=1; cat "$OUT/log.$s"; fi
done
exit $rc
