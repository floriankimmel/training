"""Gate-Pfad: long-run and vert progress towards the build plan's distance gates (`training report`, section 5).

Gates come from the build plan's `## Gates` section: every top-level bullet with an ISO date and a
"≥ N min" long-run target. Soll per week comes from its macro table, Ist from db/training.duckdb.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import duckdb

from . import context
from .pace import TZ
from .repo import ROOT

LR_MIN_MINUTES = 60      # shorter runs never count as a long run
WEEKS_BACK = 3           # finished weeks shown before the current one


@dataclass(frozen=True)
class Gate:
    day: date
    lr_min: int


def parse_gates(md: str) -> list[Gate]:
    """Gates of the build plan, by date. Per bullet: first ISO date + first "≥ N min"."""
    sec = re.search(r"^## Gates\s*$(.*?)(?=^## |\Z)", md, re.M | re.S)
    out = []
    for bullet in re.split(r"^- ", sec.group(1), flags=re.M)[1:] if sec else []:
        day, lr = re.search(r"\d{4}-\d{2}-\d{2}", bullet), re.search(r"≥ (\d+) min", bullet)
        if day and lr:
            out.append(Gate(date.fromisoformat(day.group()), int(lr.group(1))))
    return sorted(out, key=lambda g: g.day)


def points(md: str, year: int) -> list[tuple[date, context.LongRunPoint]]:
    """(Monday, macro-table row) per build-plan week. `year` = race year from the file name."""
    seen: set[int] = set()   # the Actual Log repeats the week rows after the macro table: first one wins
    pts = [p for p in context.parse_progression(md) if not (p.week in seen or seen.add(p.week))]
    years = context.week_years([p.week for p in pts], year)
    return [(date.fromisocalendar(y, p.week, 1), p) for p, y in zip(pts, years, strict=True)]


def load_points(root: Path = ROOT) -> dict[date, context.LongRunPoint]:
    """Macro rows by Monday; empty without a build plan."""
    path = root / context.build_plan(root)
    year = re.search(r"(\d{4})", path.name)
    return dict(points(path.read_text(encoding="utf-8"), int(year.group(1)))) if path.is_file() and year else {}


def lines(con: duckdb.DuckDBPyConnection, asof: date, root: Path = ROOT) -> list[str]:
    """Report lines; empty without an upcoming gate."""
    path = root / context.build_plan(root)
    md = path.read_text(encoding="utf-8") if path.is_file() else ""
    gates = [g for g in parse_gates(md) if g.day >= asof]
    if not gates:
        return []
    day = f"(start_time AT TIME ZONE '{TZ}')::date"
    runs = con.execute(f"""SELECT {day}, timer_s / 60, coalesce(total_ascent, 0) FROM activities
                           WHERE sport = 'running' AND {day} <= ? ORDER BY start_time""", [asof]).fetchall()
    long_runs = [(d, m) for d, m, _ in runs if m and round(m) >= LR_MIN_MINUTES]
    out = [f"  letzter LR: {long_runs[-1][1]:.0f} min am {long_runs[-1][0]} (vor {(asof - long_runs[-1][0]).days} T)"
           if long_runs else f"  letzter LR: keiner >= {LR_MIN_MINUTES} min in der DB"]
    for g in gates:
        since = asof - timedelta(days=41)
        best = max((m for d, m in long_runs if d >= since), default=0)
        gap = "erreicht" if round(best) >= g.lr_min else f"fehlen {g.lr_min - round(best)} min"
        out.append(f"  Gate {g.day} (in {(g.day - asof).days} T): LR >= {g.lr_min} min, längster LR 6 Wo {best:.0f} min -> {gap}")

    year = re.search(r"(\d{4})", path.name)
    out.append(f"  {'Woche':<7}{'LR Soll':>8}{'Ist':>5}{'hm Soll':>9}{'Ist':>5}")
    for mon, p in points(md, int(year.group(1)) if year else asof.year):
        if mon < asof - timedelta(days=asof.weekday(), weeks=WEEKS_BACK) or mon > gates[-1].day:
            continue
        week = [(m or 0, hm) for d, m, hm in runs if mon <= d <= mon + timedelta(days=6)]
        started = mon <= asof
        longest = max((m for m, _ in week if round(m) >= LR_MIN_MINUTES), default=0)
        lr_ist = (f"{longest:.0f}" if longest else "–") if started else ""
        hm_ist = f"{sum(hm for _, hm in week):.0f}" if started else ""
        now = "  <- läuft" if mon <= asof <= mon + timedelta(days=6) else ""
        out.append(f"  W{p.week:02d}    {p.lr_min or '–':>8}{lr_ist:>5}{p.vert or '–':>9}{hm_ist:>5}{now}".rstrip())
    return out
