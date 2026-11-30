"""Load (GLOSSARY.md: TRIMP, ACWR, Monotonie, Strain) — one source for report and plan gate.

TRIMP (Banister, HR reserve) per second from `records` (1 Hz HealthFit), summed per local day + sport.
Monotonie (Foster) = mean daily TRIMP / SD of daily TRIMP over 7 days, rest days count as 0.
Strain (Foster)    = weekly TRIMP × Monotonie.
Monotonie > MONOTONY_HIGH = every day equally hard (easy days too fast) → illness/overreach risk.
"""
from __future__ import annotations

import statistics
from datetime import date, timedelta

import duckdb

MONOTONY_HIGH = 2.0
CTL_DAYS = 42   # Fitness (chronic training load), Banister/Coggan PMC time constant
ATL_DAYS = 7    # Ermüdung (acute training load)
SPORTS = {"running": "run", "cycling": "bike"}


def daily_trimp(con: duckdb.DuckDBPyConnection, start: date, end: date, rest: float,
                hmax: float) -> list[tuple[date, str, float, float]]:
    """(day, sport 'run'|'bike'|'other', TRIMP, minutes) for every day/sport with HR records."""
    rows = con.execute(f"""
        WITH r AS (
          SELECT a.start_time::date d, a.sport,
                 greatest(0, least(1, (r.hr - {rest}) / ({hmax} - {rest}))) x
          FROM records r JOIN activities a ON a.id = r.activity_id
          WHERE r.hr > 60 AND a.start_time::date BETWEEN ? AND ?
            -- raw-ts window (records of an activity start at its start_time): zone-map pruning on `records`
            AND r.ts >= CAST(? AS TIMESTAMPTZ) - INTERVAL 2 DAY AND r.ts < CAST(? AS TIMESTAMPTZ) + INTERVAL 3 DAY)
        SELECT d, sport, sum(x * 0.64 * exp(1.92 * x)) / 60.0, count(*) / 60.0
        FROM r GROUP BY 1, 2""", [start, end, start, end]).fetchall()
    return [(d, SPORTS.get(s, "other"), float(t), float(m)) for d, s, t, m in rows]


def per_day(rows: list[tuple[date, str, float, float]]) -> dict[date, float]:
    out: dict[date, float] = {}
    for d, _, t, _ in rows:
        out[d] = out.get(d, 0.0) + t
    return out


def monotony(daily: dict[date, float], end: date) -> tuple[float | None, float | None]:
    """Foster (Monotonie, Strain) over the 7 days ending `end`. None when SD is 0 (no or uniform load)."""
    loads = [daily.get(end - timedelta(days=i), 0.0) for i in range(7)]
    sd = statistics.pstdev(loads)
    if sd < 1e-9:
        return None, None
    mono = statistics.fmean(loads) / sd
    return mono, sum(loads) * mono


def acwr(daily: dict[date, float], end: date) -> float | None:
    """Acute 7d / (28d / 4). None when chronic is too small to divide by."""
    acute = sum(v for d, v in daily.items() if end - timedelta(days=6) <= d <= end)
    chronic = sum(v for d, v in daily.items() if end - timedelta(days=27) <= d <= end) / 4.0
    return acute / chronic if chronic > 5 else None


def pmc(daily: dict[date, float], start: date, end: date, warmup_from: date | None = None) -> list[dict]:
    """Performance Management Chart from daily TRIMP (GLOSSARY: Fitness/Ermüdung/Form).

    CTL/ATL = exponentially weighted daily load, time constants CTL_DAYS / ATL_DAYS:
    x_today = x_yesterday + (load - x_yesterday) / days.  Form (TSB) = CTL - ATL of the day before,
    i.e. how fresh you start the day. Rest days count as 0. Seeded from `warmup_from` (default: first
    load day) so the first shown values are already settled. Returns one row per day in [start, end].
    """
    first = warmup_from or (min(daily) if daily else start)
    ctl = atl = 0.0
    out = []
    d = min(first, start)
    while d <= end:
        form = ctl - atl
        load_d = daily.get(d, 0.0)
        ctl += (load_d - ctl) / CTL_DAYS
        atl += (load_d - atl) / ATL_DAYS
        if d >= start:
            out.append({"day": d.isoformat(), "trimp": round(load_d, 1), "ctl": round(ctl, 1),
                        "atl": round(atl, 1), "form": round(form, 1)})
        d += timedelta(days=1)
    return out
