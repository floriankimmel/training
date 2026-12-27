---
name: training-db
description: Query the local DuckDB training database (db/training.duckdb) for objective trends, pace/HR/vertical analysis, race efforts, and fitness progression. Use when user says "trend", "bin ich schneller geworden", "schau in der db", "check the db", "am I faster", "progression", "wie hat sich X entwickelt", "vergleich", or asks any objective question about training data over time.
argument-hint: Optional focus (e.g. "letzte 6 Monate", "nur laufen", "Schwelle", "Rad")
context: current
agent: general-purpose
---

## Context

The user has a local **DuckDB** database at `db/training.duckdb` built from HealthFit `.fit`
exports (1469+ runs, 6M+ per-second records, 2020→now). Whenever the user asks about a
**trend**, **progression**, **comparison over time**, or says "schau in der db" / "check the db",
they mean **this DuckDB** — not Tredict, Strava, or the markdown files. Query it directly.

Offline, single-file, no daemon. Read-only for analysis.

## Golden rule: terrain-robust metrics

Raw `avg_speed` per session is **confounded by terrain** (trail/vert vs flat). Never conclude
"slower/faster" from session-average pace alone. The reliable signal is:

> **Median per-second pace within a fixed HR band** (`records` table).
> Same HR → compare pace. This isolates fitness from terrain.

Aerobic base improvement also shows as **lower avg HR at the same pace** over time.

## Schema (3 tiers)

- `activities` — session summary: `start_time, sport, distance_m, avg_hr, max_hr, avg_speed (m/s), avg_power, total_ascent, timer_s, num_laps`
- `laps` — per-lap: `activity_id, lap_index, avg_hr, avg_speed, avg_power, timer_s`
- `records` — **per-second**: `activity_id, ts, hr, cadence, power, speed (m/s), altitude, distance_m`
- `daily_metrics` — **daily recovery** (Apple HealthKit, keyed by `day`): `sleep_min, deep_min, rem_min, core_min, efficiency_pct, hrv_night_avg, hrv_day_avg, hrv_min, hrv_max, resting_hr` (fed from `athlete/metrics/*.md` via `db/import_metrics.py`)

Pace conversion: `1000.0/60.0/speed` = min/km. Speed km/h = `speed*3.6`.
Join: `records r JOIN activities a ON a.id = r.activity_id`.

## How to run

```bash
cd "$(git rev-parse --show-toplevel)"
duckdb db/training.duckdb -c "SQL_HERE"
```

Filter noise: `avg_speed BETWEEN 1.5 AND 6.5`, `hr > 90`, `distance_m > 1500`, drop GPS spikes.

## Query patterns

**1. Pace per zone (THE trend metric) and time per zone, no SQL:**
```bash
training pace --monthly --days 365   # trend, flat runs only
training pace --days 90              # one value per zone, e.g. for the reference paces in athlete/benchmarks.md
```
The bpm ranges come from `athlete/zones.md`. Never write zone limits into a query. Clearest fitness signal: Z3 and Z4.

**2. Aerobic drift — avg HR per month at easy effort:**
```sql
SELECT date_trunc('month',start_time)::date mon, round(avg(avg_hr),0) hr,
  round(avg(1000.0/60.0/avg_speed),2) pace
FROM activities WHERE sport='running' AND avg_speed BETWEEN 1.5 AND 4
  AND start_time >= DATE '2025-08-01' GROUP BY 1 ORDER BY 1;
```

**3. Find a race / hard effort (high avg HR, sustained):**
```sql
SELECT start_time::date d, round(distance_m/1000,1) km, avg_hr, max_hr,
  round(1000.0/60.0/avg_speed,2) pace, total_ascent hm
FROM activities WHERE sport='running' AND avg_hr >= <Z4 lo, from `training zones`> AND distance_m > 5000
ORDER BY start_time DESC LIMIT 20;
```

**4. Vertical / trail load per month (Vienna prep):**
```sql
SELECT date_trunc('month',start_time)::date mon, round(sum(total_ascent),0) hm,
  round(sum(distance_m)/1000,1) km
FROM activities WHERE sport='running' AND start_time>=DATE '2025-08-01'
GROUP BY 1 ORDER BY 1;
```

Swap `sport='running'` for `'cycling'` etc. for other sports.

**5. Recovery trend (sleep / HRV / resting HR, last 14 days):**
```sql
SELECT day, weekday, sleep_min, deep_min, rem_min, efficiency_pct,
  hrv_night_avg, hrv_day_avg, resting_hr
FROM daily_metrics ORDER BY day DESC LIMIT 14;
```
Correlate with load: a rising resting HR or falling night HRV after hard weeks =
accumulating fatigue. Refresh first with `db/.venv/bin/python db/import_metrics.py`.

## Output

1. Run the query/queries, show the result table.
2. **Interpret honestly** (tone per `athlete/athlete.md` coaching style — direct, critical). State the metric used and confounds controlled.
3. Distinguish real fitness change from terrain/illness/volume artifacts. Note known events (toe fracture W31–32, GI illness W34).
4. If the finding is a durable benchmark, offer to write it to `athlete/benchmarks.md` (method note + `Last updated`), then `scripts/lint.sh`.

## Data freshness

DB is git-ignored, regenerated from `.fit`. Stale data → `db/.venv/bin/python -m training import`
(today · `--date YYYY-MM-DD` · `--all`). It downloads iCloud placeholders, quotes paths, dedups,
and prints the day's activities. No file for the day → HealthFit on the iPhone has not exported yet.
