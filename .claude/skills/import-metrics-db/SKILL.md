---
name: import-metrics-db
description: Import the newest daily health metrics (sleep/HRV/resting HR) from athlete/metrics/*.md into the DuckDB training database (db/training.duckdb → daily_metrics table). Idempotent upsert, one row per day. Use when user says "import the newest metrics to the DB", "import metrics to db", "metrics in die db", "neueste metriken importieren", "sync metrics db", "update daily_metrics", or after new metrics were committed by the daily-metrics skill.
argument-hint: "Optional metrics file or folder (default: athlete/metrics/)"
---

## Context

Daily health metrics (Apple HealthKit → sleep, HRV/SDNN, resting HR) are written
to `athlete/metrics/metrics-{WW}-{YYYY}.md` by the **daily-metrics** skill. This skill
loads those markdown tables into the **DuckDB** database (`db/training.duckdb`,
table `daily_metrics`) so they are queryable via the **training-db** skill for
recovery/fatigue trends.

The parser (`db/import_metrics.py`) is **idempotent**: it upserts one row per
calendar day, so re-running always refreshes existing days (no duplicates).

## Execution

Always run from the repo root:

```bash
cd "$(git rev-parse --show-toplevel)"
```

**1. Default — import every metrics file (safe, idempotent):**

```bash
db/.venv/bin/python db/import_metrics.py
```

**2. Just the newest week's file (fast):**

```bash
LATEST=$(ls -t athlete/metrics/metrics-*.md | head -1)
db/.venv/bin/python db/import_metrics.py "$LATEST"
```

**3. A specific file (if user names one):**

```bash
db/.venv/bin/python db/import_metrics.py athlete/metrics/metrics-36-2026.md
```

The script prints one line per upserted day, e.g.:

```
[day] 2026-09-02 Mittwoch  sleep=415min hrv_night=46.8 rhr=59

Summary: 3 day(s) upserted
```

## Verify

Confirm the newest day landed:

```bash
duckdb db/training.duckdb -c \
  "SELECT day, weekday, sleep_min, hrv_night_avg, resting_hr \
   FROM daily_metrics ORDER BY day DESC LIMIT 5;"
```

## Backup to Dropbox (always run after import)

The `.duckdb` file is git-ignored, so after every import export a fresh
compressed Parquet snapshot and rsync it to Dropbox:

```bash
db/backup.sh
```

This writes a ~65MB zstd-19 dump to
`~/Dropbox/02 Areas/training-db-backup`. Restore with `db/backup.sh --restore`.

## Notes

- `db/training.duckdb` is **git-ignored** (regenerated locally) — no commit needed
  after import; nothing to push.
- Schema: `daily_metrics` keyed by `day` — columns `sleep_min, deep_min, rem_min,
  core_min, efficiency_pct, hrv_night_avg, hrv_day_avg, hrv_min, hrv_max,
  resting_hr` (+ bedtime, awake, samples, source_file, imported_at).
- `nutrition_daily` (same DB): daily nutrition from the 🍽️ section of the
  metrics files (Vita Fit data), imported by the same script. A missing row
  means "not tracked" that day, not zero intake.
- If `db/.venv` is missing, see `db/README.md` to recreate the python env
  (`duckdb` + `garmin-fit-sdk`).
- Source of new metrics = the **daily-metrics** skill. If the newest day isn't in
  a markdown file yet, run daily-metrics first, then this skill.

## Chat Summary

After running, output:

```
✅ Metrics → DuckDB (daily_metrics)

📥 {N} day(s) upserted · newest: {DATE} ({Weekday})
   sleep {sleep_min}min · HRV Nacht-Ø {hrv_night_avg}ms · RHF {resting_hr}bpm
☁️ Backup synced to Dropbox ({size})
🔎 Query trends via the training-db skill.
```
