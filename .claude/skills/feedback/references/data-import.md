# Data import + recovery baselines (feedback steps 1b/1c)

## 1b. Import the Session into the Training DB (MANDATORY)

After parsing, load today's HealthFit file(s) into the local DuckDB training
database (`db/training.duckdb`) so the history stays complete for the coach
skill's long-term insights. The importer is **idempotent** (dedups by start_time
±90s, keeps the richest file), so re-running is always safe.

```bash
DB=db
HF="$(db/.venv/bin/python -m training config data.fit_dir)"   # athlete/config.toml

# import every HealthFit file for today (all sports), tagged source=healthfit
"$DB/.venv/bin/python" "$DB/import_fit.py" "$HF"/$(date +%Y-%m-%d)*.fit --source healthfit
```

- Report the importer's summary line (`ok` / `replace` / `skip`) in the chat output.
- Statuses: `ok` = new activity added, `replace` = richer file replaced an older
  import, `skip` = already present at equal/better fidelity (normal on re-run).
- Komoot files are automatically skipped/deduped — no action needed.
- If `db/training.duckdb` is missing, run a full rebuild instead (see `db/README.md`)
  or skip this step and note it; never block the feedback on the import.

## 1c. Import Recovery Metrics into the DB (recommended)

The `athlete/metrics/metrics-WW-YYYY.md` files (daily Apple HealthKit sleep/HRV/RHR,
generated ~10:00) feed a `daily_metrics` table in the same DuckDB. Idempotent
upsert by day, so re-running is safe.

```bash
DB=db
"$DB/.venv/bin/python" "$DB/import_metrics.py"   # imports athlete/metrics/*.md
```

Then read the recovery numbers for the session day and the days around it:

```bash
"$DB/.venv/bin/python" -c "import duckdb; con=duckdb.connect('$DB/training.duckdb'); \
print(con.execute(\"SELECT day, weekday, sleep_min, deep_min, rem_min, efficiency_pct, hrv_night_avg, resting_hr FROM daily_metrics ORDER BY day DESC LIMIT 7\").fetchall())"
```

**Then compute rolling baselines** (don't eyeball the trend) with the skill's
helper — it prints HRV z-score vs the 30-day baseline, RHR delta vs baseline,
sleep debt (7d vs 30d), deep-sleep minutes, and a recovery verdict:

```bash
SKILL=.claude/skills/feedback
"$DB/.venv/bin/python" "$SKILL/recovery_baseline.py" $(date +%Y-%m-%d)
# or pass the session day explicitly; omit arg for the latest metrics day
```

Use next-day sleep/HRV/RHR as the recovery signal for the analyzed session
(next-day metrics indicate recovery from that day's load). Feed the z-score /
RHR-delta / sleep-debt into the Energy / Legs / Feel ratings via the recovery
thresholds in [inference-guidelines.md](../inference-guidelines.md) instead of
inferring recovery from workout metrics alone. If `daily_metrics` is empty or
missing (or today's row is partial, e.g. `hrv=None`), fall back to subjective
feedback + workout HR/pace trends.
