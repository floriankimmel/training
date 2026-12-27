"""Plan lint checks on top of training.plan (called by scripts/lint.sh).

`python -m training lint` prints one line per finding, prefixed for scripts/lint.sh:
    SECTION:<title>   OK:<msg>   ERR:<msg>   WARN:<msg>
Checks are pure functions over parsed data so tests can feed fixtures.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from . import benchmarks, config, pace, plan, plangate, prediction, rules, schedule, workout, zones
from .repo import DB, ROOT
from .schedule import sync
ALLOW_KRAFT_TRAVEL = "lint-allow: kraft-travel"
RETURN_KW = ("departure", "back ", "return", "rückflug", "rückkehr", "heimflug")


# ------------------------------------------------------------------ check: plan problems

def check_plan_problems(week: plan.Week) -> list[str]:
    return [f"W{week.week:02d} {p}" for p in week.problems]


# ------------------------------------------------------------------ check: Kraft on travel days

def travel_ranges(calendar_md: str) -> list[tuple[str, str]]:
    """Full away days from calendar.md rows whose strength column says 'not possible'.

    Fly-out day (range start) allows Kraft; return day (range end) too when Notes mention it.
    """
    ranges = []
    for line in calendar_md.splitlines():
        if not line.strip().startswith("|"):
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) < 5 or "not possible" not in cols[4].lower():
            continue
        ds = re.findall(r"\d{4}-\d{2}-\d{2}", cols[0])
        if not ds:
            continue
        start, end = ds[0], ds[-1]
        notes = cols[5].lower() if len(cols) > 5 else ""
        if start != end:
            start = (date.fromisoformat(start) + timedelta(days=1)).isoformat()
            if any(k in notes for k in RETURN_KW):
                end = (date.fromisoformat(end) - timedelta(days=1)).isoformat()
        if start <= end:
            ranges.append((start, end))
    return ranges


def check_kraft_travel(weeks: list[plan.Week], calendar_md: str) -> list[str]:
    ranges = travel_ranges(calendar_md)
    out = []
    for w in weeks:
        if w.legacy:
            continue
        for d in w.days:
            if ALLOW_KRAFT_TRAVEL in d.body or not any(e.kind == "strength" for e in d.einheiten):
                continue
            hit = next(((a, b) for a, b in ranges if a <= d.date <= b), None)
            if hit:
                out.append(f"week-{w.week:02d}-{w.year}.md: Kraft on {d.date} (travel {hit[0]}..{hit[1]})")
    return sorted(set(out))


# ------------------------------------------------------------------ check: calendar.md events table

def check_calendar(calendar_md: str) -> list[str]:
    """Rows under "## Upcoming Events": 6 columns, ISO dates, end >= start, sorted by start."""
    section = calendar_md.partition("## Upcoming Events")[2].partition("\n## ")[0]
    rows = [ln.strip() for ln in section.splitlines() if ln.strip().startswith("|")][2:]
    out, last = [], ""
    for ln in rows:
        cols = [c.strip() for c in ln.strip("|").split("|")]
        if cols[0].startswith("_("):    # "_(none scheduled yet)_"
            continue
        ds = re.findall(r"\d{4}-\d{2}-\d{2}", cols[0])
        try:
            for d in ds:
                date.fromisoformat(d)
        except ValueError:
            ds = []
        if not ds or len(ds) > 2:
            out.append(f'calendar.md: "{cols[0]}" is not "YYYY-MM-DD" or "YYYY-MM-DD – YYYY-MM-DD"')
            continue
        if len(cols) != 6:
            out.append(f"calendar.md: {ds[0]} has {len(cols)} columns, expected 6")
        if ds[-1] < ds[0]:
            out.append(f"calendar.md: {cols[0]} ends before it starts")
        if ds[0] < last:
            out.append(f"calendar.md: {ds[0]} stands after {last}, sort by start date")
        last = ds[0]
    return out


# ------------------------------------------------------------------ check: strength pointer

def _strength_bullet(body: str) -> str:
    """The '- 💪 ...' bullet with its indented continuation lines (program, week, page refs)."""
    lines, out, on = body.split("\n"), [], False
    for ln in lines:
        if ln.startswith("- 💪"):
            on = True
            out.append(ln)
        elif on and ln.startswith("  "):
            out.append(ln)
        elif on:
            break
    return "\n".join(out)


# Optional: the athlete decides how they train strength. Only an athlete who follows a digitized
# program sets this marker in strength-plan.md; without it the pointer checks are skipped.
POINTER_RE = re.compile(
    r"<!--\s*strength-pointer:\s*program=(\S+)\s+week=(\d+)\s+calendar=(\d+)(?:\s+file=(\S+))?\s*-->")
DEFAULT_PROGRAM_FILE = "plans/strength-program.md"


def strength_program_file(strength_plan_md: str) -> str | None:
    """Program file named by the strength-pointer marker, None = no digitized program."""
    m = POINTER_RE.search(strength_plan_md)
    return (m.group(4) or DEFAULT_PROGRAM_FILE) if m else None


def check_strength_pointer(week: plan.Week, strength_plan_md: str, program_md: str) -> list[str]:
    m = POINTER_RE.search(strength_plan_md)
    if not m:
        return []
    prog, wk, cal = m.group(1), int(m.group(2)), int(m.group(3))
    if prog not in ("first-class", "master-class"):
        return [f'strength-plan.md: unknown program "{prog}" (first-class|master-class)']
    pname = "First Class" if prog == "first-class" else "Master Class"
    other = "Master Class" if prog == "first-class" else "First Class"
    fname = f"trainings/week-{week.week:02d}-{week.year}.md"
    out = []
    if cal != week.week:
        out.append(f'strength-plan.md pointer is for calendar W{cal}, latest plan is W{week.week} ({fname}) '
                   f'— update "Current program week" + marker')

    body = next((p for p in re.split(r"(?m)^# (?=First Class|Master Class)", program_md) if p.startswith(pname)), "")
    refs, lo_hi = None, None
    for sec in re.split(r"(?m)^## ", body)[1:]:
        hm = re.match(r"Woche (\d+)(?:\s*(?:und|/)\s*(\d+))?", sec.split("\n", 1)[0])
        if hm and int(hm.group(1)) <= wk <= int(hm.group(2) or hm.group(1)):
            refs = set(re.findall(r"S\.(\d+)", sec.split("\n", 1)[1]))
            lo_hi = (int(hm.group(1)), int(hm.group(2) or hm.group(1)))
            break
    if refs is None:
        return out + [f'{m.group(4) or DEFAULT_PROGRAM_FILE}: no "{pname}" section for Woche {wk}']

    for d in week.days:
        for e in d.einheiten:
            if e.kind != "strength":
                continue
            block = _strength_bullet(e.body)
            if not block:
                continue
            tag = f"Kraft Tag {e.strength_tag}" if e.strength_tag else d.date
            if other in block:
                out.append(f'{fname}: {tag} mentions "{other}" but pointer says {pname}')
            for a, b in re.findall(r"(?:Woche|\bW)\s*\**\s*(\d+)(?:/(\d+))?", block):
                a, b = int(a), int(b or a)
                if (a, b) != lo_hi and not (lo_hi[0] <= a <= lo_hi[1]):
                    out.append(f"{fname}: {tag} says week {a}, pointer says {pname} Woche {lo_hi[0]}..{lo_hi[1]}")
            bad = sorted(set(re.findall(r"S\.(\d+)", block)) - refs, key=int)
            if bad:
                out.append(f"{fname}: {tag} page refs not in {pname} Woche {wk} table: S." + ", S.".join(bad))
    return out


# ------------------------------------------------------------------ check: strength body format

# Satzformen as the todo-apps parser (StrengthWorkout) spells them. Templates and rules:
# .claude/skills/coach/strength-templates.md.
SATZFORMEN = ("Stufenintervalle", "Intervallsätze", "Supersätze", "Hochintensitätssätze", "Zirkelintervalle")
_EXERCISE_RE = re.compile(r"^  (\d+)([ab]?)\. (?:\d+ Wdh\. )?[^·+]+ \(S\.\d+\)(?: — .+)?$")


def check_strength_format(week: plan.Week) -> list[str]:
    """Every strength Einheit names its Satzform and lists one exercise per line as in the template,
    so the app finds every exercise and superset pair."""
    out = []
    for d in week.days:
        for e in d.einheiten:
            if e.kind != "strength" or sync.is_cancelled(e):
                continue
            block = _strength_bullet(e.body)
            if not block:
                continue
            tag = f"{d.date} Kraft Tag {e.strength_tag}" if e.strength_tag else f"{d.date} {e.title}"
            head, *rest = block.split("\n")
            form = next((f for f in SATZFORMEN if f in head or f in e.title), None)
            if not form:
                out.append(f"{tag}: Satzform missing in the 💪 line ({', '.join(SATZFORMEN)})")
            for ln in rest:
                if "(S." not in ln:
                    continue
                m = _EXERCISE_RE.match(ln)
                if not m or len(re.findall(r"\(S\.\d+\)", ln)) > 1:
                    out.append(f'{tag}: one exercise per line, "  N. Name (S.123)": {ln.strip()}')
                elif form == "Supersätze" and not m.group(2):
                    out.append(f'{tag}: Supersätze need "Na."/"Nb." per pair: {ln.strip()}')
                elif form and form != "Supersätze" and m.group(2):
                    out.append(f'{tag}: "Na."/"Nb." only in Supersätze: {ln.strip()}')
    return out


# ------------------------------------------------------------------ check: @workout specs in the plan

def check_workout_hr(title: str, spec: str, sport: str, root: Path = ROOT) -> list[str]:
    """HR targets in an @workout spec must fit the highest zone named in the title (zones.md).

    Upper bound of every hr:a-b <= ceiling of that zone; a pure Z1 session needs an hr alert.
    Titles without a zone (e.g. "Rad-Pendeln") are skipped.
    """
    named = re.findall(r"\bZ([1-5])\b", title)
    if not named:
        return []
    top = f"Z{max(int(n) for n in named)}"
    try:
        _, ceiling = zones.band(top, sport, root)
        steps = workout.parse(spec).flat()
    except (KeyError, ValueError, OSError):   # WorkoutError is a ValueError; check_workout_specs reports it
        return []
    # steps < 60s (strides, Bergsprints) may go above the ceiling
    ranges = [r for r in dict.fromkeys((int(s.low), int(s.high)) for s in steps if s.alert == "hr"
                                       and not (s.goal == "time" and s.amount < 60))]
    out = []
    if top == "Z1" and not ranges:
        out.append(f'"{title}": Z1 @workout has no hr alert (Recovery alert: zones.md)')
    for a, b in ranges:
        if b > ceiling:
            out.append(f'"{title}": @workout hr:{a}-{b} exceeds {top} ceiling {ceiling} (zones.md)')
        if a > b:
            out.append(f'"{title}": @workout hr:{a}-{b} inverted')
    return out


def check_workout_specs(week: plan.Week) -> list[str]:
    """Run/bike Einheiten carry an `@workout run|bike …` line (the watch reads it from the schedule task);
    its length fits the planned minutes and its HR targets the zone in the title. Kraft/footwork carry none."""
    out = []
    for d in week.days:
        for e in d.einheiten:
            if not e.kind or e.kind == "rest" or sync.is_cancelled(e):
                continue
            spec = sync.workout_spec(e.body)
            if e.kind in ("strength", "footwork"):
                if spec:
                    out.append(f'{d.date}: {e.kind} "{e.title}" must not have @workout')
                continue
            if not spec:
                out.append(f'{d.date}: {e.kind} "{e.title}" has no "@workout {e.kind} ..." line')
                continue
            if not spec.startswith(f"@workout {e.kind} "):
                out.append(f'{d.date}: {e.kind} "{e.title}" @workout sport is not "{e.kind}"')
                continue
            try:
                sm = workout.parse(spec).minutes()
            except workout.WorkoutError as err:
                out.append(f'{d.date}: {e.kind} "{e.title}" @workout unparseable: {err}')
                continue
            if e.minutes and abs(sm - e.minutes) > max(3, 0.1 * e.minutes):
                out.append(f"{d.date}: {e.kind} @workout spec ~{sm:.0f}min vs plan {e.minutes}min")
            out.extend(f"{d.date}: {e.kind} {h}" for h in check_workout_hr(e.title, spec, e.kind))
    return out


# ------------------------------------------------------------------ CLI

def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def print_rules(weeks: list[plan.Week], root: Path) -> None:
    """rules.toml findings, errors and warnings in one section."""
    print("SECTION:rules (training/rules.toml + athlete/rules.toml)")
    try:
        cfg = rules.load(root)
    except rules.RuleError as e:
        print(f"ERR:{e}")
        return
    hits = rules.check_plan(weeks, cfg) + rules.check_text(cfg, root)
    for h in hits:
        print(f"{'ERR' if h.level == 'error' else 'WARN'}:{rules.line(h, cfg)}")
    if not hits:
        print(f"OK:{sum(r['level'] != 'off' for r in cfg['rule'].values())} rules hold")


def main(argv: list[str], root: Path = ROOT) -> int:
    latest = plan.latest_week(root)
    if latest is None:
        print_rules([], root)
        print("WARN:no trainings/week-*.md found")
        return 0
    weeks = [w for w in (plan.load_week(y, k, root) for y, k in plan.list_weeks(root)) if w]
    week = weeks[-1]
    print_rules(weeks, root)

    def section(title: str, hits: list[str], ok: str, prefix: str = "ERR") -> None:
        print(f"SECTION:{title}")
        if hits:
            for h in hits:
                print(f"{prefix}:{h}")
        else:
            print(f"OK:{ok}")

    if week.legacy:
        print("SECTION:latest week plan format")
        print(f"WARN:week-{week.week:02d}-{week.year}.md is a Legacy-Plan — plan checks skipped")
        return 0
    section("latest week plan format", check_plan_problems(week), f"W{week.week:02d} parses cleanly")
    section("strength vs. calendar travel days", check_kraft_travel(weeks, _read(root / "calendar.md")),
            "no Kraft scheduled on calendar travel days")
    section("calendar.md events table", check_calendar(_read(root / "calendar.md")), "rows are complete and sorted")
    sp_md = _read(root / "strength-plan.md")
    prog_file = strength_program_file(sp_md)
    section("strength pointer vs. latest week plan",
            check_strength_pointer(week, sp_md, _read(root / prog_file)) if prog_file else [],
            "strength pointer, latest plan and digitized program agree" if prog_file
            else "no digitized strength program (strength-plan.md has no strength-pointer marker)")
    section("strength body format (coach/strength-templates.md)", check_strength_format(week),
            "every Kraft Einheit matches its Satzform template")
    hits, n_v1, n_legacy = prediction.check_dir(root)
    section("race predictions (template v1)", hits,
            f"{n_v1} prediction file(s) match the template" + (f", {n_legacy} legacy skipped" if n_legacy else ""))
    db = DB
    print("SECTION:Plan-Gate of the latest week plan (training plangate)")
    try:
        import duckdb
        g = plangate.evaluate(duckdb.connect(str(db), read_only=True), week, root)
        for lvl, text in g.checks:      # WARN, not ERR: readiness changes daily and must not block a commit
            if lvl != "PASS":
                print(f"WARN:{lvl} {text}")
        if g.verdict == "PASS":
            print(f"OK:{len(g.checks)} checks pass")
    except Exception as e:  # noqa: BLE001 — missing/locked DB means skip, not fail
        print(f"WARN:Plan-Gate skipped — {type(e).__name__}: {e}")
    print("SECTION:threshold trend (benchmarks.md) vs. DuckDB")
    try:
        import duckdb
        con = duckdb.connect(str(db), read_only=True)
        trend = benchmarks.load_trend(root)
        since = date.fromisoformat(trend.rows[-1]["month"] + "-01") if trend and trend.rows[-1]["month"] else None
        hits = benchmarks.check_trend(trend, pace.pace_in_zone(con, benchmarks.ZONE, since=since))
        for h in hits:
            print(f"WARN:{h}")
        if not hits:
            print("OK:threshold trend table up to date with DB")
    except Exception as e:  # noqa: BLE001 — missing/locked DB means skip, not fail
        print(f"WARN:trend check skipped — {type(e).__name__}: {e}")

    if config.get("schedule.backend", root) != "markdown":
        section("@workout specs in latest week plan", check_workout_specs(week), "every run/bike Einheit has a fitting @workout line")
    print("SECTION:schedule vs. latest week plan")
    try:
        be = schedule.backend(root)
        if be.name == "markdown":
            print("OK:schedule.backend = markdown — the week plan is the schedule")
            return 0
        mon = plan.week_monday(week.year, week.week)
        d = sync.diff(week, be.list(done=True, since=mon, until=mon + timedelta(days=6)), schedule.tag(root))
        for ln in d.lines():
            print(f"ERR:{ln} — run `training schedule sync`")
        if not d:
            print(f"OK:{be.name} schedule matches latest week plan")
    except schedule.BackendError as e:
        print(f"WARN:schedule check skipped — {e}")
    return 0
