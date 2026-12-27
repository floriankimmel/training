"""Plan-Gate (GLOSSARY.md): hard caps a drafted weekly plan must pass before the coach outputs it.

  Umfang   planned run minutes <= last week's recorded run minutes × (1 + MAX_VOLUME_INCREASE)
  ACWR     projected ACWR at the plan's Sunday <= ACWR_CAP
           projected week TRIMP = planned run/bike minutes × TRIMP per minute of that sport (last 28 days)
           chronic = (TRIMP of the 21 days before the plan's Monday + projected week) / 4
After a layoff (chronic < CHRONIC_LOW / wk) ACWR is inflated → WARN instead of FAIL.
No recorded runs last week (break/injury) → no volume baseline → WARN; name a baseline week to judge
against a known week.
Struck-through Einheiten (~~title~~) are cancelled and do not count.

Baseline: last week. Was it an injury/illness week (injuries.md) or a Deload/Comeback phase of the build plan, the latest
normal week up to `baseline_weeks` back counts instead. Nobody types a number: for a week the data cannot explain, the
plan carries `<!-- plangate-baseline: WW-YYYY — reason -->`, the minutes still come from the DB.

  Readiness   RED + a quality Einheit = FAIL · AMBER + a hard one (Z3+) = [plangate] amber · Feldtest needs GREEN.
              Only days still ahead. One day on purpose: `<!-- lint-allow: readiness — reason -->` in its section.
  Build-Plan  long run and hm (sum of the `**Vert:**` lines) vs. the macro table, weekly minimums → WARN:
              change the draft, or keep it, say why in the plan header and move the macro table.
Settings: [plangate] in rules.toml.

Usage:  db/.venv/bin/python -m training plangate [--week WW-YYYY]   (exit 1 = FAIL)
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import duckdb

from . import context, gatepath, injuries, intensity, load, plan, readiness, rules, zones
from .pace import TZ
from .repo import DB, ROOT

MAX_VOLUME_INCREASE = 0.10
ACWR_CAP = 1.3
CHRONIC_LOW = 100.0
_MARKER = re.compile(r"<!--\s*plangate-baseline:\s*(\d{1,2})-(\d{4})\s*(?:—\s*(.*?))?\s*-->")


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
        g.checks.append(("WARN", "Umfang: keine Läufe letzte Woche → keine Basis (Marker plangate-baseline setzen)"))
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
        baseline = run_minutes(con, monday - timedelta(weeks=1))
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


# ------------------------------------------------------------------ baseline week

def normal_week(monday: date, episodes: list[injuries.Injury], phases: dict[date, str], cfg: dict) -> date:
    """Monday of the latest week that was neither an injury/illness week nor a reduced phase; else last week."""
    for n in range(1, cfg["baseline_weeks"] + 1):
        m = monday - timedelta(weeks=n)
        if not injuries.explaining(episodes, m, m + timedelta(days=6)) and not re.search(cfg["baseline_skip"], phases.get(m, "")):
            return m
    return monday - timedelta(weeks=1)


def marked_week(md: str, monday: date, cfg: dict) -> tuple[date | None, str | None]:
    """(Monday, None) from the plan's baseline marker, (None, error) when it is unusable, (None, None) without one."""
    m = _MARKER.search(md)
    if not m:
        return (None, "Marker plangate-baseline unlesbar, Form: WW-YYYY — Grund") if "plangate-baseline:" in md else (None, None)
    try:
        ref = plan.week_monday(int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None, f"Marker plangate-baseline: Woche {m.group(1)}-{m.group(2)} gibt es nicht"
    if not m.group(3):
        return None, "Marker plangate-baseline ohne Grund"
    if not 1 <= (monday - ref).days // 7 <= cfg["baseline_weeks"]:
        return None, f"Marker plangate-baseline: W{m.group(1)} liegt nicht in den {cfg['baseline_weeks']} Wochen davor"
    return ref, None


def run_minutes(con: duckdb.DuckDBPyConnection, monday: date) -> float:
    return float(con.execute(f"""
        SELECT coalesce(sum(timer_s), 0) / 60.0 FROM activities
        WHERE sport = 'running' AND (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?""",
        [monday, monday + timedelta(days=6)]).fetchone()[0])


# ------------------------------------------------------------------ readiness + build plan

def readiness_checks(r: readiness.Readiness | None, its: list[rules.Item], cfg: dict) -> list[tuple[str, str]]:
    """`its` = Einheiten still ahead; r = None when the metrics are missing or too old."""
    if r is None or r.verdict is None:
        return [("WARN", "Readiness: keine aktuellen Metriken → nicht geprüft")]
    head = f"Readiness {r.verdict}" + (f" ({'; '.join(r.reasons)})" if r.reasons else "")
    if r.verdict == "GREEN":
        return [("PASS", head)]
    bad = [(i, "FAIL" if r.verdict == "RED" else cfg["plangate"]["amber"])
           for i in rules.pick(cfg, "quality" if r.verdict == "RED" else "hard", its)]
    tests = {id(i) for i in rules.pick(cfg, "feldtest", its)}
    out = []
    for i, level in bad:
        why = "keine Quality" if r.verdict == "RED" else "kein neuer harter Reiz"
        if id(i) in tests:
            level, why = "FAIL", "Feldtest braucht GREEN"
        if rules.allowed("readiness", i):
            level, why = "WARN", "Ausnahme per Marker"
        out.append((level, f'{head}: {i.day:%a %d.%m.} "{i.e.title}" — {why}'))
    return out or [("PASS", f"{head}: keine Einheit dagegen")]


def build_checks(its: list[rules.Item], point: context.LongRunPoint | None, verdict: str | None,
                 cfg: dict) -> list[tuple[str, str]]:
    """Draft vs. the build plan's row of the week."""
    if point is None:
        return []
    c, out = cfg["plangate"], []
    cardio = rules.pick(cfg, "cardio", its)
    lvl = lambda ok: "PASS" if ok else "WARN"  # noqa: E731
    if point.lr_min:
        lr = max((i.e.minutes or 0 for i in rules.pick(cfg, "long", its)), default=0)
        out.append((lvl(lr >= point.lr_min), f"Langer Lauf {lr}min, Build-Plan {point.lr_min}min"))
    if point.vert:
        hm = sum(intensity.vert(i.e) for i in cardio)
        out.append((lvl(hm >= point.vert), f"Vert {hm}hm (Summe der Vert-Zeilen), Build-Plan ≥ {point.vert}hm"))
    if re.search(c["minimums_skip"], point.phase):
        return out
    if c["min_z3_min"] and verdict not in ("AMBER", "RED"):
        z3 = sum(intensity.minutes_from(i.e, "Z3") for i in cardio)
        test = bool(rules.pick(cfg, "feldtest", its))
        out.append((lvl(test or z3 >= c["min_z3_min"]),
                    "Z3-Mindestwert: Feldtest" if test else f"Z3-Mindestwert: {z3:.0f} von {c['min_z3_min']}min (Zeit-Schritte)"))
    if c["min_hill_hm"]:
        top = max((intensity.vert(i.e) for i in cardio), default=0)
        out.append((lvl(top >= c["min_hill_hm"]), f"Hügel-Mindestwert: {top} von {c['min_hill_hm']}hm in einem Lauf"))
    return out


def evaluate(con: duckdb.DuckDBPyConnection, week: plan.Week, root: Path = ROOT, today: date | None = None) -> Gate:
    """The whole gate for one drafted week: caps, readiness, build plan."""
    cfg, today = rules.load(root), today or date.today()
    c = cfg["plangate"]
    monday = plan.week_monday(week.year, week.week)
    episodes, pts = injuries.load(root), gatepath.load_points(root)
    path = plan.week_path(week.year, week.week, root)
    ref, err = marked_week(path.read_text(encoding="utf-8") if path.is_file() else "", monday, c)
    marked = ref is not None
    last = monday - timedelta(weeks=1)
    ref = ref or normal_week(monday, episodes, {m: p.phase for m, p in pts.items()}, c)
    base = run_minutes(con, ref)
    if ref != last and not marked and base <= run_minutes(con, last):
        ref, base = last, run_minutes(con, last)
    g = from_db(con, monday, planned_minutes(week), base)
    if err:
        g.checks.insert(0, ("FAIL", err))
    elif ref != last:
        why = "per Marker" if marked else "letzte normale Woche: seither Verletzung, Krankheit oder Entlastung"
        g.checks.insert(0, ("WARN" if marked else "PASS", f"Basis W{ref.isocalendar()[1]:02d} statt Vorwoche ({why})"))

    # a finished week is judged as on its Monday, the running one from today on
    asof = monday if today > monday + timedelta(days=6) else today
    its = [i for i in rules.items([week]) if i.day >= monday]
    day = con.execute("SELECT max(day) FROM daily_metrics WHERE day <= ?", [asof]).fetchone()[0]
    r = None
    if day and (asof - day).days <= c["max_metrics_age"]:
        r = readiness.gate(con, day)
        r.day = asof.isoformat()       # an episode that started after the last metrics day counts too
        r = readiness.with_injuries(r, episodes)
    g.checks += readiness_checks(r, [i for i in its if i.day >= asof], cfg)
    g.checks += build_checks(its, pts.get(monday), r and r.verdict, cfg)
    return g


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training plangate")
    ap.add_argument("--week", help="WW-YYYY (default: latest trainings/week-*.md)")
    a = ap.parse_args(argv)
    if a.week:
        wk, yr = (int(x) for x in a.week.split("-"))
    else:
        yr, wk = plan.latest_week()
    week = plan.load_week(yr, wk)
    if week is None:
        print(f"no plan file for W{wk:02d} {yr}")
        return 2
    try:
        g = evaluate(duckdb.connect(str(DB), read_only=True), week)
    except rules.RuleError as err:
        print(f"rules: {err}")
        return 2
    print(f"== Plan-Gate W{wk:02d} {yr} (Lauf {g.planned_run:.0f}min, Rad {g.planned_bike:.0f}min) ==")
    for lvl, text in g.checks:
        print(f"{lvl:<5} {text}")
    print(f"PLAN GATE: {g.verdict}" + ("  → Plan dämpfen, nicht ausgeben" if g.verdict == "FAIL" else ""))
    return 1 if g.verdict == "FAIL" else 0
