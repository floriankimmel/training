#!/usr/bin/env python3
"""Recovery baselines for the feedback skill.

Compares a session day's HRV / RHR / sleep against rolling 30-day baselines so
the feedback ratings (Energy / Legs / Feel) rest on objective recovery data
instead of being inferred from workout metrics alone.

Usage:
    python3 recovery_baseline.py [YYYY-MM-DD]   # defaults to latest metrics day

Reads db/training.duckdb -> daily_metrics (populated by db/import_metrics.py).
Prints HRV z-score, RHR delta vs baseline, and sleep debt (7d vs 30d).
"""
import sys
from pathlib import Path

import duckdb

# Skill lives in <repo>/.claude/skills/feedback/ -> repo root is parents[3]
DB = Path(__file__).resolve().parents[3] / "db/training.duckdb"


def main() -> None:
    day = sys.argv[1] if len(sys.argv) > 1 else None
    con = duckdb.connect(str(DB))
    if not day:
        day = con.execute("SELECT max(day) FROM daily_metrics").fetchone()[0].isoformat()
    q = f"""
    WITH d AS (SELECT day, hrv_night_avg h, resting_hr r, sleep_min s, deep_min dp
               FROM daily_metrics WHERE day <= DATE '{day}'),
    base AS (SELECT avg(h) hb, stddev(h) hsd, avg(r) rb, avg(s) sb
             FROM d WHERE day BETWEEN DATE '{day}' - INTERVAL 30 DAY AND DATE '{day}' - INTERVAL 1 DAY),
    wk AS (SELECT avg(s) s7 FROM d WHERE day BETWEEN DATE '{day}' - INTERVAL 6 DAY AND DATE '{day}')
    SELECT (SELECT h FROM d WHERE day=DATE '{day}') hrv_today, round(hb,1) hrv_base, round(hsd,1) hrv_sd,
           (SELECT r FROM d WHERE day=DATE '{day}') rhr_today, round(rb,1) rhr_base,
           (SELECT s FROM d WHERE day=DATE '{day}') sleep_today,
           (SELECT dp FROM d WHERE day=DATE '{day}') deep_today,
           round((SELECT s7 FROM wk),0) sleep_7d, round(sb,0) sleep_30d
    FROM base
    """
    hrv_t, hrv_b, hrv_sd, rhr_t, rhr_b, sl_t, dp_t, sl7, sl30 = con.execute(q).fetchone()

    def z(v, b, sd):
        return round((v - b) / sd, 1) if v and b and sd else None

    zscore = z(hrv_t, hrv_b, hrv_sd)
    rhr_delta = round(rhr_t - rhr_b, 1) if rhr_t and rhr_b else None
    debt = round(sl7 - sl30) if sl7 and sl30 else None

    print(f"Recovery baselines for {day}:")
    print(f"  HRV:   today={hrv_t}  30d-base={hrv_b} (SD {hrv_sd})  z={zscore}")
    print(f"  RHR:   today={rhr_t}  30d-base={rhr_b}  delta={rhr_delta}")
    print(f"  Sleep: prev-night={sl_t}min  deep={dp_t}min  7d-avg={sl7}  30d-avg={sl30}  debt/night={debt}")

    # Recovery verdict (see inference-guidelines.md thresholds)
    flags = []
    if zscore is not None:
        if zscore <= -1.0:
            flags.append("HRV suppressed (>1 SD low)")
        elif zscore >= 1.0:
            flags.append("HRV elevated (well recovered)")
    if rhr_delta is not None and rhr_delta >= 5:
        flags.append(f"RHR +{rhr_delta} over baseline")
    if debt is not None and debt <= -30:
        flags.append(f"sleep debt {debt}min/night")
    verdict = "; ".join(flags) if flags else "recovery within normal range"
    print(f"  Verdict: {verdict}")


if __name__ == "__main__":
    main()
