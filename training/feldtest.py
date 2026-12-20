"""Feldtest-Gate: the preconditions zones.md sets for the planned field test.

zones.md heading `## Nächster Feldtest (geplant: WNN, ... YYYY)` names the test week. Preconditions:
  1. Readiness GREEN (latest metrics day; an active injuries.md episode makes it AMBER)
  2. Vorwoche with a first Z3-Reiz: >= Z3_MIN_SECS run seconds in the Z3 band. A week that an
     injuries.md episode overlaps is a prescribed comeback, not a missed Reiz: the check then judges
     the latest week without one, at most Z3_LOOKBACK_WEEKS before the test week.
  3. Tag nach Ruhetag: the plan day before the Feldtest Einheit has no run/bike Einheit
  4. Comeback-Läufe, only when an injuries.md episode touches the COMEBACK_DAYS before the test
     week: >= COMEBACK_RUNS runs in the DB since its onset, before the test week starts. The DB
     counts runs, not symptoms: "symptomfrei" stays the athlete's report.
Each check is True / False / None (cannot judge yet: no plan, week not over).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import duckdb

from . import injuries, plan, readiness, zones
from .repo import ROOT

Z3_MIN_SECS = 300
Z3_LOOKBACK_WEEKS = 4
COMEBACK_RUNS = 3
COMEBACK_DAYS = 14
WINDOW_DAYS = 14  # report shows the gate from 2 weeks before the test week until its end
_PLANNED = re.compile(r"^## Nächster Feldtest \(geplant: W(\d+),.*?(\d{4})\)", re.M)


@dataclass
class Check:
    name: str
    ok: bool | None
    detail: str


@dataclass
class Gate:
    year: int
    week: int
    checks: list[Check] = field(default_factory=list)

    @property
    def met(self) -> int:
        return sum(1 for c in self.checks if c.ok)

    def describe(self) -> str:
        icon = {True: "✅", False: "❌", None: "⏳"}
        parts = [f"{icon[c.ok]} {c.name} ({c.detail})" for c in self.checks]
        return f"Feldtest-Gate W{self.week}: {self.met}/{len(self.checks)} erfüllt — " + " · ".join(parts)


def planned_week(md: str) -> tuple[int, int] | None:
    m = _PLANNED.search(md)
    return (int(m.group(2)), int(m.group(1))) if m else None


def _readiness(con: duckdb.DuckDBPyConnection, asof: date, root: Path) -> Check:
    day = con.execute("SELECT max(day) FROM daily_metrics WHERE day <= ?", [asof]).fetchone()[0]
    if day is None:
        return Check("Readiness GREEN", None, "keine Metriken")
    v = readiness.judge(con, day, root).verdict
    return Check("Readiness GREEN", None if v is None else v == "GREEN", f"{v}, {day}")


def _z3_monday(test_monday: date, root: Path) -> tuple[date, list[int]]:
    """Monday of the week the Z3-Reiz is judged on, plus the skipped injury/illness week numbers."""
    episodes = injuries.load(root)
    skipped: list[int] = []
    for back in range(1, Z3_LOOKBACK_WEEKS + 1):
        monday = test_monday - timedelta(weeks=back)
        if not injuries.explaining(episodes, monday, monday + timedelta(days=6)):
            return monday, skipped
        skipped.append(monday.isocalendar()[1])
    return test_monday - timedelta(weeks=1), []  # every week in reach is affected: judge the Vorwoche


def _z3_week(con: duckdb.DuckDBPyConnection, test_monday: date, asof: date, root: Path) -> Check:
    lo, hi = zones.band("Z3", root=root)
    monday, skipped = _z3_monday(test_monday, root)
    end = monday + timedelta(days=6)
    secs = con.execute("""
        SELECT count(*) FROM records r JOIN activities a ON a.id = r.activity_id
        WHERE a.sport = 'running' AND a.start_time::date BETWEEN ? AND ? AND r.hr BETWEEN ? AND ?""",
        [monday, min(end, asof), lo, hi]).fetchone()[0]
    wk = monday.isocalendar()[1]
    detail = f"W{wk}: {secs}s in Z3 {lo}–{hi}, Ziel ≥{Z3_MIN_SECS}s"
    if skipped:
        detail += ", " + "/".join(f"W{w}" for w in skipped) + " Verletzung/Krankheit übersprungen"
    if secs >= Z3_MIN_SECS:
        return Check(f"Z3-Reiz W{wk}", True, detail)
    return Check(f"Z3-Reiz W{wk}", None if asof < end else False, detail)


def _comeback(con: duckdb.DuckDBPyConnection, test_monday: date, asof: date, root: Path) -> Check | None:
    """None when no injury/illness episode touches the COMEBACK_DAYS before the test week."""
    last = test_monday - timedelta(days=1)
    recent = injuries.explaining(injuries.load(root), test_monday - timedelta(days=COMEBACK_DAYS), last)
    if not recent:
        return None
    ep = max(recent, key=lambda i: i.onset)
    runs = con.execute("""SELECT count(*) FROM activities
                          WHERE sport = 'running' AND start_time::date BETWEEN ? AND ?""",
                       [ep.onset, min(asof, last)]).fetchone()[0]
    detail = f"{runs}/{COMEBACK_RUNS} Läufe seit {ep.onset} ({ep.title})"
    if runs >= COMEBACK_RUNS:
        return Check("Comeback-Läufe", True, detail)
    return Check("Comeback-Läufe", None if asof <= last else False, detail)


def _rest_before(year: int, week: int, root: Path) -> Check:
    name = "Ruhetag davor"
    w = plan.load_week(year, week, root)
    if w is None:
        return Check(name, None, f"kein Plan W{week}")
    test_day = next((d for d in w.days if any("feldtest" in e.title.lower() for e in d.einheiten)), None)
    if test_day is None:
        return Check(name, None, f"keine Feldtest-Einheit in W{week}")
    prev = date.fromisoformat(test_day.date) - timedelta(days=1)
    pw = w if prev.isocalendar()[1] == week else plan.load_week(*prev.isocalendar()[:2], root)
    pd = pw.day(prev.isoformat()) if pw else None
    if pd is None:
        return Check(name, None, f"Tag {prev} nicht im Plan")
    load = [e.title for e in pd.einheiten if e.kind in ("run", "bike")]
    return Check(name, not load, f"{pd.weekday[:2]} {prev}: " + (", ".join(load) if load else "frei"))


def gate(con: duckdb.DuckDBPyConnection, asof: date, root: Path = ROOT) -> Gate | None:
    """None when no test is planned or asof is outside the window around the test week."""
    pw = planned_week((root / "zones.md").read_text())
    if pw is None:
        return None
    year, week = pw
    monday = plan.week_monday(year, week)
    if not (monday - timedelta(days=WINDOW_DAYS) <= asof <= monday + timedelta(days=6)):
        return None
    checks = [_readiness(con, asof, root), _z3_week(con, monday, asof, root), _rest_before(year, week, root)]
    if comeback := _comeback(con, monday, asof, root):
        checks.append(comeback)
    return Gate(year, week, checks)
