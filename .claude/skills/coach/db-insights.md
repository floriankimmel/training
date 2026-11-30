# Training DB Insights (coach)

Long-term historical context from the local DuckDB training database
(`db/training.duckdb`, all-time, all sources: HealthFit + TrainingPeaks + Suunto
+ Tredict, deduplicated). This complements `parse_fit.py` (which only sees the
last ~week of HealthFit files) with **multi-year trends**.

Run from the training repo root. DuckDB CLI is installed (`duckdb`).

> All timestamps are UTC (`TIMESTAMPTZ`); DuckDB prints them in local tz. Zone
> thresholds live in `athlete/zones.md` — keep zone buckets below in sync with it.

## Weekly running volume (last 12 weeks)

Where is load trending — km, hours, vertical. Compare to the build-plan targets.

```bash
duckdb db/training.duckdb "
SELECT strftime(date_trunc('week', start_time),'%Y-%m-%d') AS week,
       count(*) runs, round(sum(distance_m)/1000,1) km,
       round(sum(timer_s)/3600,1) hrs, round(sum(total_ascent)) vert_m
FROM activities WHERE sport='running' AND start_time > now() - INTERVAL 12 WEEK
GROUP BY week ORDER BY week;"
```

## Aerobic efficiency trend (pace at easy HR, monthly)

Falling pace at the same easy HR (130–150) = improving aerobic fitness. Rising
pace = fatigue/detraining. The single best fitness signal in the DB.

```bash
duckdb db/training.duckdb "
SELECT strftime(date_trunc('month', start_time),'%Y-%m') AS month, count(*) runs,
       printf('%d:%02d', (1000/avg(avg_speed))::INT//60, (1000/avg(avg_speed))::INT%60) AS pace_per_km,
       round(avg(avg_hr)) hr
FROM activities
WHERE sport='running' AND avg_speed>0 AND avg_hr BETWEEN 130 AND 150
  AND start_time > now() - INTERVAL 6 MONTH
GROUP BY month ORDER BY month;"
```

## Long-run progression (runs ≥ 60 min)

Are long runs actually getting longer / hillier toward the race?

```bash
duckdb db/training.duckdb "
SELECT start_time::DATE d, round(distance_m/1000,1) km, round(timer_s/60) min,
       avg_hr, round(total_ascent) vert
FROM activities WHERE sport='running' AND timer_s>=3600
ORDER BY d DESC LIMIT 10;"
```

## HR zone distribution (last 8 weeks, running)

Polarization check — is easy volume actually easy? Uses per-second `records`.
Only ~1/4 of records carry HR (interleaved stream), so this is a *proportion*,
not absolute hours.

```bash
duckdb db/training.duckdb "
SELECT CASE
    -- example buckets: take the bpm bounds from athlete/zones.md
    WHEN hr<=124 THEN 'Recovery <=124' WHEN hr<=142 THEN 'Z1 125-142'
    WHEN hr<=152 THEN 'Z2 143-152'     WHEN hr<=160 THEN 'Z3 153-160'
    WHEN hr<=179 THEN 'Z4 161-179'     ELSE 'Z5 180+' END AS zone,
    printf('%.1f%%', 100.0*count(*)/sum(count(*)) OVER ()) AS pct
FROM records r JOIN activities a ON a.id=r.activity_id
WHERE a.sport='running' AND hr IS NOT NULL AND a.start_time > now() - INTERVAL 8 WEEK
GROUP BY zone ORDER BY zone;"
```

## Compare a session to similar past efforts

After analyzing a key workout, place it in history. Example: recent runs of a
similar distance (7–9 km) with their pace + HR, to judge if today was strong.

```bash
duckdb db/training.duckdb "
SELECT start_time::DATE d, round(distance_m/1000,1) km,
       printf('%d:%02d',(1000/avg_speed)::INT//60,(1000/avg_speed)::INT%60) pace,
       avg_hr, max_hr, round(total_ascent) vert
FROM activities
WHERE sport='running' AND distance_m BETWEEN 7000 AND 9000 AND avg_speed>0
ORDER BY d DESC LIMIT 12;"
```

## Year-over-year running totals

Big-picture consistency across seasons.

```bash
duckdb db/training.duckdb "
SELECT strftime(start_time,'%Y') yr, count(*) runs,
       round(sum(distance_m)/1000) km, round(sum(total_ascent)) vert_m
FROM activities WHERE sport='running' GROUP BY yr ORDER BY yr;"
```

## Notes

- The DB is **read-only** for coaching — never write plans/metrics into it.
- Refresh with new activities via the feedback skill (auto-imports each analyzed
  run) or `db/import_tredict.py` / `db/import_fit.py`.
- If `db/training.duckdb` is missing, skip DB insights and fall back to
  `parse_fit.py` only; note the gap in the plan.
