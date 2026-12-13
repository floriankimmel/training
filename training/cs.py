"""Critical Speed (CS) and D′ (GLOSSARY.md) from best efforts, and the D′ balance of a race plan.

Fit (`training race cs`):
  best effort   = max distance covered in DURATIONS_S (3–20 min) over the last LOOKBACK_DAYS,
                  one envelope over all outdoor flat runs (activity < 15 hm/km, GLOSSARY "Flacher Lauf")
                  and the window itself flat (|net Δaltitude| <= WINDOW_GRADE of its distance),
                  no pause in the window (end sample within 2 s), GPS spikes (> MAX_SPEED) dropped
  model         = distance = CS * t + D′ (2-parameter), Theil–Sen fit (median of pairwise slopes):
                  one submaximal or glitched effort cannot tilt the line
  stored        = one row per fit day in `critical_speed` (re-running the same day replaces it)

D′ balance (Skiba 2015 differential model, distance units): above CS D′ drains by (v − CS)·dt,
below CS it refills by (CS − v)·dt · (D′ − bal) / D′. v = grade-adjusted (Minetti) speed of the
planned pacing, so a climb costs what its slope costs, descents run below CS refill.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date

import duckdb

from . import course

DURATIONS_S = (180, 240, 300, 360, 480, 600, 720, 900, 1200)
LOOKBACK_DAYS = 180
FLAT_HM_PER_KM = 15        # GLOSSARY "Flacher Lauf"
WINDOW_GRADE = 0.02        # net grade of the effort window itself
MAX_SPEED = 7.0            # m/s; faster = GPS glitch
MIN_POINTS = 4             # fewer best efforts = no fit
INDOOR = ("treadmill", "indoor_running", "virtual_activity")
LOW_BALANCE = 0.25         # plan leaves < 25 % of D′ = "knapp"
HOLD_PACE_COST = 0.5       # holding flat pace on a climb burns >= 50 % of D′ = "zu teuer"

SCHEMA = """
CREATE TABLE IF NOT EXISTS critical_speed (
  fit_date      DATE PRIMARY KEY,
  cs_ms         DOUBLE,           -- Critical Speed, m/s
  dprime_m      DOUBLE,           -- D′, metres
  r2            DOUBLE,
  n_points      INTEGER,          -- best efforts in the fit
  lookback_days INTEGER,
  efforts       VARCHAR,          -- "secs:metres" list, e.g. "180:683 240:849"
  fitted_at     TIMESTAMPTZ
)"""


@dataclass(frozen=True)
class Fit:
    cs: float          # m/s
    dprime: float      # m
    r2: float
    n: int

    @property
    def cs_pace(self) -> str:
        return course.fmt_pace(1000 / self.cs)


def best_efforts(con: duckdb.DuckDBPyConnection, asof: date, days: int = LOOKBACK_DAYS) -> list[tuple[int, float]]:
    """[(secs, metres)] per duration in DURATIONS_S with an effort, shortest first."""
    rows = con.execute(f"""
        WITH runs AS (
          SELECT id FROM activities
          WHERE sport = 'running' AND coalesce(sub_sport, '') NOT IN {INDOOR}
            AND coalesce(total_ascent, 0) / nullif(distance_m / 1000, 0) < ?
            AND start_time >= CAST(? AS TIMESTAMPTZ) - to_days(?) AND start_time < CAST(? AS TIMESTAMPTZ) + INTERVAL 1 DAY),
        r AS (SELECT activity_id, epoch(ts) AS t, distance_m AS d, altitude AS alt FROM records
              WHERE activity_id IN (SELECT id FROM runs) AND distance_m IS NOT NULL),
        q AS (SELECT r.*, s FROM r, (SELECT unnest(?::INTEGER[]) AS s))
        SELECT q.s, max(b.d - q.d)
        FROM q ASOF JOIN r b ON b.activity_id = q.activity_id AND b.t >= q.t + q.s
        WHERE b.t - q.t <= q.s + 2 AND (b.d - q.d) / q.s < ?
          AND abs(coalesce(b.alt - q.alt, 0)) <= ? * (b.d - q.d)
        GROUP BY 1 HAVING max(b.d - q.d) > 0 ORDER BY 1""",
        [FLAT_HM_PER_KM, asof, days, asof, list(DURATIONS_S), MAX_SPEED, WINDOW_GRADE]).fetchall()
    return [(int(s), float(m)) for s, m in rows]


def fit(efforts: list[tuple[int, float]]) -> Fit | None:
    """Theil–Sen fit of distance = CS * t + D′; None with fewer than MIN_POINTS efforts."""
    if len(efforts) < MIN_POINTS:
        return None
    slopes = [(d2 - d1) / (t2 - t1) for i, (t1, d1) in enumerate(efforts) for t2, d2 in efforts[i + 1:] if t2 != t1]
    cs = statistics.median(slopes)
    dprime = statistics.median(d - cs * t for t, d in efforts)
    mean = statistics.fmean(d for _, d in efforts)
    ss_tot = sum((d - mean) ** 2 for _, d in efforts)
    ss_res = sum((d - cs * t - dprime) ** 2 for t, d in efforts)
    return Fit(cs, dprime, 1 - ss_res / ss_tot if ss_tot else 1.0, len(efforts))


def store(con: duckdb.DuckDBPyConnection, f: Fit, efforts: list[tuple[int, float]], day: date,
          days: int = LOOKBACK_DAYS) -> None:
    con.execute(SCHEMA)
    con.execute("DELETE FROM critical_speed WHERE fit_date = ?", [day])
    con.execute("INSERT INTO critical_speed VALUES (?, ?, ?, ?, ?, ?, ?, now())",
                [day, f.cs, f.dprime, f.r2, f.n, days, " ".join(f"{s}:{m:.0f}" for s, m in efforts)])


def latest(con: duckdb.DuckDBPyConnection) -> tuple[Fit, date] | None:
    """Newest stored fit, None without table/rows."""
    try:
        row = con.execute("SELECT cs_ms, dprime_m, r2, n_points, fit_date FROM critical_speed "
                          "ORDER BY fit_date DESC LIMIT 1").fetchone()
    except duckdb.CatalogException:
        return None
    return (Fit(row[0], row[1], row[2], row[3]), row[4]) if row else None


# ------------------------------------------------------------------ D′ balance

def _step(bal: float, v: float, dt: float, cs: float, dprime: float) -> float:
    if v > cs:
        return bal - (v - cs) * dt
    return bal + (cs - v) * dt * (dprime - bal) / dprime


def balance(p: course.Profile, segs: list[course.Segment], flat_pace_s: float,
            cs: float, dprime: float) -> list[tuple[float, float]]:
    """Per segment (lowest, end) D′ balance in metres for the planned pacing (course.seconds)."""
    bal, out = dprime, []
    for s in segs:
        low = bal
        for k in range(s.a, s.b):
            dx = p.dists[k + 1] - p.dists[k]
            if not dx:
                continue
            grade = (p.eles[k + 1] - p.eles[k]) / dx
            dt = course.seconds(p, k, k + 1, flat_pace_s)
            bal = _step(bal, dx / dt * course.minetti(grade), dt, cs, dprime)
            low = min(low, bal)
        out.append((low, bal))
    return out


def hold_pace_cost(p: course.Profile, s: course.Segment, flat_pace_s: float, cs: float) -> float:
    """D′ (m) burnt by running segment `s` at the flat pace instead of by effort (no refill)."""
    v, cost = 1000 / flat_pace_s, 0.0
    for k in range(s.a, s.b):
        dx = p.dists[k + 1] - p.dists[k]
        if dx:
            cost += max(0.0, v * course.minetti((p.eles[k + 1] - p.eles[k]) / dx) - cs) * dx / v
    return cost


def balance_flag(low: float, dprime: float) -> str:
    """Flag for a segment's lowest planned D′ balance ('' = enough left)."""
    if low <= 0:
        return "D′ leer: Plan zu schnell"
    return "D′ knapp" if low < LOW_BALANCE * dprime else ""


def hold_flag(kind: str, hold: float, dprime: float) -> str:
    """Flag for a climb where holding flat pace burns >= HOLD_PACE_COST of D′ ('' = affordable)."""
    if kind == "Anstieg" and hold >= HOLD_PACE_COST * dprime:
        return f"Pace halten zu teuer ({hold / dprime * 100:.0f} % D′)"
    return ""
