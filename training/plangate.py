"""Plan-Gate (GLOSSARY.md): hard caps a drafted weekly plan must pass before the coach outputs it.

  Umfang   planned run minutes <= last week's recorded run minutes × (1 + MAX_VOLUME_INCREASE)
  ACWR     projected ACWR at the plan's Sunday <= ACWR_CAP
           projected week TRIMP = planned run/bike minutes × TRIMP per minute of that sport (last 28 days)
           chronic = (TRIMP of the 21 days before the plan's Monday + projected week) / 4
After a layoff (chronic < CHRONIC_LOW / wk) ACWR is inflated → WARN instead of FAIL.
No recorded runs last week (break/injury) → no volume baseline → WARN; pass --baseline MIN to judge
against a known week (e.g. the last normal week before a deload).
Struck-through Einheiten (~~title~~) are cancelled and do not count.

Usage:  db/.venv/bin/python -m training plangate [--week WW-YYYY] [--baseline MIN]   (exit 1 = FAIL)
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, timedelta

import duckdb

from . import load, plan, zones
from .pace import TZ
from .repo import ROOT

MAX_VOLUME_INCREASE = 0.10
ACWR_CAP = 1.3
CHRONIC_LOW = 100.0
DB = ROOT / "db" / "training.duckdb"


@dataclass
class Gate:
    planned_run: float
    planned_bike: float
    baseline_run: float | None
    projected_trimp: float | None
    acwr: float | None
    chronic: float | None
    checks: list[tuple[str, str]] = field(default_factory=list)   # (PASS|WARN|FAIL, text)

    @property
    def verdict(self) -> str:
        levels = [c[0] for c in self.checks]
        return "FAIL" if "FAIL" in levels else "WARN" if "WARN" in levels else "PASS"


def planned_minutes(week: plan.Week) -> dict[str, float]:
    out = {"run": 0.0, "bike": 0.0}
    for d in week.days:
        for e in d.einheiten:
            if e.kind in out and e.minutes and not e.title.startswith("~~"):
                out[e.kind] += e.minutes
    return out


def check(planned_run: float, planned_bike: float, baseline_run: float | None,
          trimp_per_min: dict[str, float], past21: float) -> Gate:
    """Pure gate: planned minutes vs. baseline and projected ACWR from TRIMP/min + the 21 days before."""
    g = Gate(planned_run, planned_bike, baseline_run, None, None, None)
    if not baseline_run:
        g.checks.append(("WARN", "Umfang: keine Läufe letzte Woche → keine Basis (--baseline MIN setzen)"))
    else:
        cap = baseline_run * (1 + MAX_VOLUME_INCREASE)
        inc = (planned_run / baseline_run - 1) * 100
        lvl = "PASS" if planned_run <= cap + 0.5 else "FAIL"
        g.checks.append((lvl, f"Umfang Lauf {planned_run:.0f}min vs. Basis {baseline_run:.0f}min = {inc:+.0f}% "
                              f"(max +{MAX_VOLUME_INCREASE * 100:.0f}% → ≤ {cap:.0f}min)"))
    if "run" not in trimp_per_min and planned_run:
        g.checks.append(("WARN", "ACWR: keine Lauf-TRIMP der letzten 28 Tage → keine Projektion"))
        return g
    proj = planned_run * trimp_per_min.get("run", 0.0) + planned_bike * trimp_per_min.get("bike", 0.0)
    chronic = (past21 + proj) / 4.0
    g.projected_trimp, g.chronic = proj, chronic
    if chronic <= 5:
        g.checks.append(("WARN", "ACWR: chronische Last ~0 → keine Projektion"))
        return g
    g.acwr = proj / chronic
    text = (f"ACWR projiziert {g.acwr:.2f} (Woche ~{proj:.0f} TRIMP, chronisch {chronic:.0f}/Wo; "
            f"Cap {ACWR_CAP})")
    if g.acwr <= ACWR_CAP:
        g.checks.append(("PASS", text))
    elif chronic < CHRONIC_LOW:
        g.checks.append(("WARN", text + " — chronisch niedrig (Aufbau nach Pause), ACWR überhöht: absolute TRIMP prüfen"))
    else:
        g.checks.append(("FAIL", text))
    return g


def from_db(con: duckdb.DuckDBPyConnection, monday: date, planned: dict[str, float],
            baseline: float | None = None) -> Gate:
    if baseline is None:
        baseline = con.execute(f"""
            SELECT sum(timer_s) / 60.0 FROM activities
            WHERE sport = 'running' AND (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?""",
            [monday - timedelta(days=7), monday - timedelta(days=1)]).fetchone()[0]
    rest = con.execute(
        "SELECT median(resting_hr) FROM daily_metrics WHERE day BETWEEN ? AND ? AND resting_hr IS NOT NULL",
        [monday - timedelta(days=31), monday - timedelta(days=1)]).fetchone()[0] or 55.0
    rows = load.daily_trimp(con, monday - timedelta(days=28), monday - timedelta(days=1),
                            float(rest), float(zones.hr_max()))
    per: dict[str, list[float]] = {}
    for _, s, t, m in rows:
        acc = per.setdefault(s, [0.0, 0.0])
        acc[0] += t
        acc[1] += m
    tpm = {s: t / m for s, (t, m) in per.items() if m > 0}
    past21 = sum(t for d, _, t, _ in rows if d >= monday - timedelta(days=21))
    return check(planned["run"], planned["bike"], float(baseline) if baseline else None, tpm, past21)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training plangate")
    ap.add_argument("--week", help="WW-YYYY (default: latest trainings/week-*.md)")
    ap.add_argument("--baseline", type=float, help="run minutes to compare against instead of last week's")
    a = ap.parse_args(argv)
    if a.week:
        wk, yr = (int(x) for x in a.week.split("-"))
    else:
        yr, wk = plan.latest_week()
    week = plan.load_week(yr, wk)
    if week is None:
        print(f"no plan file for W{wk:02d} {yr}")
        return 2
    monday = plan.week_monday(yr, wk)
    con = duckdb.connect(str(DB), read_only=True)
    g = from_db(con, monday, planned_minutes(week), a.baseline)
    print(f"== Plan-Gate W{wk:02d} {yr} (Lauf {g.planned_run:.0f}min, Rad {g.planned_bike:.0f}min) ==")
    for lvl, text in g.checks:
        print(f"{lvl:<5} {text}")
    print(f"PLAN GATE: {g.verdict}" + ("  → Plan dämpfen, nicht ausgeben" if g.verdict == "FAIL" else ""))
    return 1 if g.verdict == "FAIL" else 0
