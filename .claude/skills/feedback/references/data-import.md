# Data import + Readiness (feedback steps 1b/1c)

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

**Then run the Readiness gate** (don't eyeball the trend). It is the same gate the
coach plans from (`training/readiness.py`, ADR 0002, GLOSSARY "Readiness") — the
single source of truth for baselines and thresholds:

```bash
"$DB/.venv/bin/python" -m training readiness --day $(date +%Y-%m-%d)
# pass the session day / next day explicitly; omit --day for today
```

Output: verdict (GREEN / AMBER / RED) + one line per signal — HRV 3-day median as
robust z vs. the 30-day median (±MAD), RHR 7-day mean vs. 30-day mean, sleep 7d vs.
30d — each with its flag threshold and state (`ok` / `FLAG` / `keine Daten`), plus
`⚠` notes (HRV unusually high, resting-HR days missing). Deep sleep is not part of
the gate: read it from the `daily_metrics` query above.

Use next-day readiness as the recovery signal for the analyzed session
(next-day metrics indicate recovery from that day's load). Feed verdict + flags
into the Energy / Legs / Feel ratings ([inference-guidelines.md](../inference-guidelines.md))
instead of inferring recovery from workout metrics alone. Never apply own
thresholds on top. If `daily_metrics` is empty or the signal says `keine Daten`,
fall back to subjective feedback + workout HR/pace trends. Missing days (e.g.
today's RHR not synced yet) are listed in the `⚠ Ruhepuls fehlt …` note: the gate
already averages only over present days — mention it, never invent a value.
