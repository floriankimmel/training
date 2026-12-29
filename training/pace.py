"""Pace in Zone (GLOSSARY.md): median flat-run pace while HR sits in one named zone.

One rule set for every caller (lint, report, dashboard insights):
  flat run      = total_ascent / km < FLAT_HM_PER_KM (missing ascent counts as flat; the importer fills it from
                  altitude, so only runs without altitude data lack it. Old rows: import_fit.py --backfill-ascent)
  counted run   = at least MIN_SECS_PER_RUN seconds inside the zone (filters HR spikes)
  gate value    = only runs >= GATE_MIN_MINUTES (min_minutes=…), so floored recovery runs do not count
  bucket        = local (config timezone) month, 28-day block back from `asof`, or everything since `since`

    training pace [--days 90] [--monthly]     pace per zone + share of time per zone, bpm from zones.md
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, timedelta

import duckdb

from . import zones
from .repo import DB

FLAT_HM_PER_KM = 15
MIN_SECS_PER_RUN = 300
MIN_SPEED = 1.5          # m/s; below = walking/standing
AEROBIC_ZONE = "Z1"      # Aerobe Effizienz (GLOSSARY.md): easy runs reach it every week, Z2 only 1–2×/block
GATE_MIN_MINUTES = 45    # goal gates: longer Z1 runs only, short recovery runs have a deliberate pace floor
from .config import TZ  # noqa: E402  (athlete/config.toml → timezone)


@dataclass(frozen=True)
class PacePoint:
    period: str     # "2026-07" (month), "gesamt" (all) or "2026-10-27..2026-11-23" (block)
    secs: int
    runs: int
    pace: float     # min/km


def fmt(pace: float) -> str:
    m, s = int(pace), round((pace % 1) * 60)
    return f"{m + s // 60}:{s % 60:02d}"


def pace_in_zone(con: duckdb.DuckDBPyConnection, zone: str, *, since: date | None = None,
                 bucket: str = "month", asof: date | None = None, min_secs: int = 180,
                 sport: str = "run", min_minutes: float = 0) -> list[PacePoint]:
    """Pace in `zone` per bucket ('month' | 'block28' | 'all'), oldest first. Buckets under `min_secs` are dropped.
    `min_minutes` keeps only runs of at least that timer time, rounded to full minutes."""
    lo, hi = zones.band(zone, sport)
    local = f"(r.ts AT TIME ZONE '{TZ}')"
    if bucket == "month":
        key = f"strftime(date_trunc('month', {local}), '%Y-%m')"
    elif bucket == "all":
        key = "'gesamt'"
    elif bucket == "block28":
        if asof is None:
            raise ValueError("bucket='block28' needs asof")
        key = f"CAST(floor(datediff('day', {local}::date, DATE '{asof.isoformat()}') / 28) AS INTEGER)"
    else:
        raise ValueError(f"unknown bucket {bucket}")
    lo_day, hi_day = since or date(2000, 1, 1), asof or date(2100, 1, 1)
    # Raw-ts window (±1 day around the local-date bounds) + flat-run semi-join let DuckDB skip most
    # of `records` via zone maps before the per-row timezone conversion; the exact local-date filter stays.
    rows = con.execute(f"""
        WITH runs AS (
          SELECT id FROM activities
          WHERE sport = 'running' AND coalesce(total_ascent, 0) / nullif(distance_m / 1000, 0) < ?
            AND round(coalesce(timer_s, 0) / 60) >= ?
            AND start_time >= CAST(? AS TIMESTAMPTZ) - INTERVAL 2 DAY
            AND start_time < CAST(? AS TIMESTAMPTZ) + INTERVAL 2 DAY),
        z AS (
          SELECT r.activity_id, {key} AS k, r.speed
          FROM records r
          WHERE r.activity_id IN (SELECT id FROM runs) AND r.hr BETWEEN ? AND ? AND r.speed > ?
            AND r.ts >= CAST(? AS TIMESTAMPTZ) - INTERVAL 1 DAY AND r.ts < CAST(? AS TIMESTAMPTZ) + INTERVAL 2 DAY
            AND ({local})::date >= ? AND ({local})::date <= ?)
        SELECT k, count(*) AS secs, count(DISTINCT activity_id) AS runs, median(1000 / speed) / 60 AS pace
        FROM z WHERE activity_id IN (SELECT activity_id FROM z GROUP BY 1 HAVING count(*) >= ?)
        GROUP BY k HAVING count(*) >= ? ORDER BY k""",
        [FLAT_HM_PER_KM, min_minutes, lo_day, hi_day, lo, hi, MIN_SPEED, lo_day, hi_day, lo_day, hi_day,
         MIN_SECS_PER_RUN, min_secs]).fetchall()
    out = []
    for k, secs, runs, pace in rows:
        if bucket == "block28":
            end = asof - timedelta(days=int(k) * 28)
            k = f"{(end - timedelta(days=27)).isoformat()}..{end.isoformat()}"
        out.append(PacePoint(str(k), int(secs), int(runs), float(pace)))
    if bucket == "block28":
        out.reverse()  # block 0 = most recent; return oldest first
    return out


def zone_share(con: duckdb.DuckDBPyConnection, since: date, asof: date) -> dict[str, float]:
    """Zone -> % of all run seconds with HR, hills included."""
    zs = zones.zones("run")
    cols = ", ".join(f"count(*) FILTER (r.hr BETWEEN {z.lo} AND {z.hi})" for z in zs)
    got = con.execute(f"""SELECT {cols} FROM records r JOIN activities a ON a.id = r.activity_id
        WHERE a.sport = 'running' AND r.hr IS NOT NULL
          AND (a.start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?""", [since, asof]).fetchone()
    total = sum(got)
    return {z.name: 100 * n / total for z, n in zip(zs, got, strict=True)} if total else {}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="training pace", description="Pace in Zone on flat runs, bpm from zones.md")
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--monthly", action="store_true", help="one row per month (trend)")
    a = ap.parse_args(argv)
    if not DB.is_file():
        print(f"no database {DB} (training import --all)")
        return 1
    con, today = duckdb.connect(str(DB), read_only=True), date.today()
    since = today - timedelta(days=a.days - 1)
    print(f"Pace in Zone, flache Läufe {since} bis {today}")
    print("| Zone | bpm | Zeitraum | Pace | min | Läufe |\n|---|---|---|---|---|---|")
    for z in zones.zones("run"):
        if z.name == "Z0":
            continue
        rng = f"{z.lo}+" if z.hi >= 250 else f"{z.lo}–{z.hi}"
        pts = pace_in_zone(con, z.name, since=since, asof=today, bucket="month" if a.monthly else "all", min_secs=MIN_SECS_PER_RUN)
        for p in pts:
            print(f"| {z.name} | {rng} | {p.period} | {fmt(p.pace)} /km | {p.secs / 60:.0f} | {p.runs}{' ⚠ <3' if p.runs < 3 else ''} |")
        if not pts:
            print(f"| {z.name} | {rng} | – | zu wenig Daten | – | – |")
    print("Zeit in Zone (alle Läufe): " + (" · ".join(f"{k} {v:.0f} %" for k, v in zone_share(con, since, today).items()) or "keine Daten"))
    return 0
