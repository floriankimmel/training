-- Training database schema (DuckDB)
-- 3 tiers: activities (session summary) -> laps -> records (per-second samples)
--
-- Design for multi-source import (HealthFit + TrainingPeaks):
--   * All timestamps stored TIMESTAMPTZ in UTC (no local-time drift).
--   * activity id = surrogate BIGINT from seq_activities. Dedup is by start_time
--     (+/- tolerance) + sport, so the same activity from HealthFit and
--     TrainingPeaks still collapses to one row regardless of the numeric id.
--   * source column tracks provenance; on collision the higher-fidelity file
--     (more record rows) wins.

CREATE SEQUENCE IF NOT EXISTS seq_activities START 1;

CREATE TABLE IF NOT EXISTS activities (
  id              BIGINT PRIMARY KEY DEFAULT nextval('seq_activities'),
  start_time      TIMESTAMPTZ,
  timestamp       TIMESTAMPTZ,           -- session end time
  sport           VARCHAR,
  sub_sport       VARCHAR,
  distance_m      DOUBLE,
  elapsed_s       DOUBLE,
  timer_s         DOUBLE,
  avg_hr          INTEGER,
  max_hr          INTEGER,
  avg_power       INTEGER,
  max_power       INTEGER,
  avg_speed       DOUBLE,                -- m/s
  max_speed       DOUBLE,
  avg_cadence     INTEGER,
  total_ascent    INTEGER,
  total_descent   INTEGER,
  calories        INTEGER,
  num_laps        INTEGER,
  manufacturer    VARCHAR,
  source          VARCHAR,               -- 'healthfit' | 'trainingpeaks' | other
  record_count    INTEGER,               -- fidelity marker for dedup
  source_file     VARCHAR,
  imported_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS laps (
  activity_id     BIGINT,
  lap_index       INTEGER,
  start_time      TIMESTAMPTZ,
  timestamp       TIMESTAMPTZ,
  distance_m      DOUBLE,
  timer_s         DOUBLE,
  elapsed_s       DOUBLE,
  avg_hr          INTEGER,
  max_hr          INTEGER,
  avg_speed       DOUBLE,
  max_speed       DOUBLE,
  avg_cadence     INTEGER,
  avg_power       INTEGER,
  max_power       INTEGER,
  calories        INTEGER,
  PRIMARY KEY (activity_id, lap_index)
);

CREATE TABLE IF NOT EXISTS records (
  activity_id     BIGINT,
  ts              TIMESTAMPTZ,
  distance_m      DOUBLE,
  hr              INTEGER,
  cadence         INTEGER,
  power           INTEGER,
  speed           DOUBLE,
  altitude        DOUBLE
);

-- Daily wellness/recovery metrics from Apple HealthKit (metrics/metrics-WW-YYYY.md).
-- One row per calendar day, keyed by the local date. Idempotent upsert on day.
CREATE SEQUENCE IF NOT EXISTS seq_daily_metrics START 1;

CREATE TABLE IF NOT EXISTS daily_metrics (
  id              BIGINT PRIMARY KEY DEFAULT nextval('seq_daily_metrics'),
  day             DATE UNIQUE,
  weekday         VARCHAR,
  -- sleep
  bedtime_start   VARCHAR,               -- 'HH:MM' local
  bedtime_end     VARCHAR,               -- 'HH:MM' local
  time_in_bed_min INTEGER,
  sleep_min       INTEGER,
  efficiency_pct  INTEGER,
  deep_min        INTEGER,
  deep_pct        INTEGER,
  rem_min         INTEGER,
  rem_pct         INTEGER,
  core_min        INTEGER,
  core_pct        INTEGER,
  awake_min       INTEGER,
  -- HRV (SDNN)
  hrv_night_avg   DOUBLE,                -- ms
  hrv_day_avg     DOUBLE,                -- ms
  hrv_min         DOUBLE,                -- ms
  hrv_max         DOUBLE,                -- ms
  hrv_samples     INTEGER,
  -- resting HR
  resting_hr      INTEGER,               -- bpm
  source_file     VARCHAR,
  imported_at     TIMESTAMPTZ,
  -- body (HealthKit body mass, morning value of the day)
  body_mass_kg    DOUBLE
);
-- added 2026-11: existing databases get the column without a rebuild
ALTER TABLE daily_metrics ADD COLUMN IF NOT EXISTS body_mass_kg DOUBLE;

-- Daily nutrition intake (Vita Fit -> Apple Health -> daily-metrics section
-- "🍽️ Ernährung (Vortag YYYY-MM-DD)"). Keyed by the eating day from that heading,
-- NOT the metrics entry day. Upsert per date (db/import_metrics.py).
CREATE TABLE IF NOT EXISTS nutrition_daily (
  date        DATE PRIMARY KEY,
  kcal        DOUBLE,
  protein_g   DOUBLE,
  carbs_g     DOUBLE,
  fat_g       DOUBLE,
  fiber_g     DOUBLE,
  sugar_g     DOUBLE,
  water_ml    DOUBLE,                    -- optional row, NULL if not logged
  source      VARCHAR DEFAULT 'vitafit',
  source_file VARCHAR,
  imported_at TIMESTAMPTZ
);

-- Frozen daily Readiness (training/readiness.py, ADR 0002): GREEN/AMBER/RED from
-- Recovery-Flags, judged per past day with data up to that day. Re-judged only when
-- the day's own inputs change. A v1 (tercile) table is replaced by training.readiness.
CREATE TABLE IF NOT EXISTS daily_readiness (
  day           DATE PRIMARY KEY,
  verdict       VARCHAR,          -- GREEN | AMBER | RED | NULL (no data)
  hrv_flag      BOOLEAN,          -- NULL = not enough data for this signal
  rhr_flag      BOOLEAN,
  sleep_flag    BOOLEAN,
  hrv_3d        DOUBLE, hrv_base DOUBLE, hrv_z DOUBLE,
  rhr_7d        DOUBLE, rhr_base DOUBLE,
  sleep_7d      DOUBLE, sleep_30d DOUBLE,
  sleep_min     INTEGER,          -- the day's own inputs, to detect late corrections
  hrv_night_avg DOUBLE,
  resting_hr    INTEGER,
  algo_version  INTEGER,
  judged_at     TIMESTAMPTZ
);

-- Critical Speed / D′ fits (training/cs.py, `training race cs`): one row per fit day, re-run replaces.
CREATE TABLE IF NOT EXISTS critical_speed (
  fit_date      DATE PRIMARY KEY,
  cs_ms         DOUBLE,           -- Critical Speed, m/s
  dprime_m      DOUBLE,           -- D′, metres
  r2            DOUBLE,
  n_points      INTEGER,          -- best efforts in the fit
  lookback_days INTEGER,
  efforts       VARCHAR,          -- "secs:metres" list, e.g. "180:683 240:849"
  fitted_at     TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_records_act ON records(activity_id);
CREATE INDEX IF NOT EXISTS idx_records_ts  ON records(ts);
CREATE INDEX IF NOT EXISTS idx_laps_act    ON laps(activity_id);
CREATE INDEX IF NOT EXISTS idx_act_start   ON activities(start_time);
