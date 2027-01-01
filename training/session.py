"""`training session`: planned vs. recorded for one day, computed (feedback skill, coach).

    training session [--date YYYY-MM-DD] [--json]

Target = the Einheit's `@workout` line, actual = laps + records in DuckDB (run `training import` first).
The watch writes one lap per @workout step, so lap N is step N. When the laps do not fit the steps, nothing is
guessed: the interval part is reported as not comparable.

  work step   inside a repeat, or HR target above Z1 → share of seconds inside the target
  steady step every other step with an HR target     → share of seconds above the cap of its zone (zones.md)

Vert = the activity's total_ascent as imported from the .fit (db/import_fit.py: session summary checked against the
barometer track, athlete/overrides.toml wins), next to the Einheit's `**Vert:**` line. Never from flights climbed.
hm per step = rises of the smoothed barometer track inside the step (training.ascent, same algorithm as the importer).
The steps need not add up to Vert: Vert may be the .fit summary or an override.

The grade is a proposal from [session] in rules.toml. Feeling, terrain and weather are not in it.
"""
from __future__ import annotations

import argparse
import json
import statistics as st
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import duckdb

from . import ascent, decoupling, intensity, plan, readiness, rules, workout, zones
from .config import TZ
from .pace import fmt
from .repo import DB, ROOT
from .schedule import sync

SPORT = {"running": "run", "cycling": "bike"}
GRADES = ("A", "B+", "B", "C")
LAP_TOL = 0.2


@dataclass
class Segment:
    n: int
    role: str                    # work | steady | other
    label: str                   # warmup | active | recovery | cooldown
    seconds: int
    pace: float | None           # min/km (run)
    hr_avg: int | None
    hr_max: int | None
    target: list[int] | None     # [lo, hi] of the alert; steady: hi = cap of the zone
    in_target: float | None      # % of HR seconds inside target
    over: float | None           # % of HR seconds above target
    steady: list[int] | None = None   # HR range after ramp_s
    ramp: int | None = None      # seconds until HR first reached the lower target
    ascent: int | None = None    # hm climbed inside the step (training.ascent), None = no altitude data


@dataclass
class Session:
    day: str
    start: str
    sport: str
    minutes: float
    km: float
    pace: float | None
    hr_avg: int | None
    hr_max: int | None
    hr_coverage: float
    zones: dict[str, float]      # zone -> % of HR seconds
    planned: str | None = None
    planned_min: int | None = None
    kind: str = "unplanned"      # quality | long | easy | unplanned
    segments: list[Segment] = field(default_factory=list)
    in_target: float | None = None
    over_cap: float | None = None
    decoupling: str | None = None
    vert: int | None = None      # hm from the .fit (activities.total_ascent), None = no altitude data
    vert_planned: int | None = None   # hm of the Einheit's **Vert:** line
    flags: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    grade: str | None = None
    why: list[str] = field(default_factory=list)
    felt: dict[str, str] = field(default_factory=dict)   # estimates, only for what the athlete did not say


# ------------------------------------------------------------------ pure parts

def roles(w: workout.Workout, zs: list[zones.Zone]) -> list[str]:
    """One role per performed step."""
    z1 = next(z.hi for z in zs if z.name == "Z1")
    out = []
    for seg in w.segments:
        steps = list(seg.steps) * seg.count if isinstance(seg, workout.Repeat) else [seg]
        for s in steps:
            if s.intensity == "active" and (isinstance(seg, workout.Repeat) or (s.alert == "hr" and s.high > z1)):
                out.append("work")
            else:
                out.append("steady" if s.alert == "hr" and s.intensity == "active" else "other")
    return out


def match_laps(steps: list[workout.Step], laps: list[tuple[float, float]]) -> int:
    """How many leading steps the laps (seconds, meters) cover; 0 = different structure. The last lap may be cut short."""
    if len(steps) == 1:
        return 1
    n = min(len(steps), len(laps))
    for i in range(n):
        goal = {"time": laps[i][0], "dist": laps[i][1]}.get(steps[i].goal)
        if goal is None:
            continue
        short_end = i == len(laps) - 1 and goal < steps[i].amount
        if abs(goal - steps[i].amount) > LAP_TOL * steps[i].amount and not short_end:
            return 0
    return n if n > 1 else 0


def segment(n: int, role: str, step: workout.Step, hrs: list[int | None], secs: float, meters: float,
            zs: list[zones.Zone], ramp_s: int, sport: str) -> Segment:
    got = [h for h in hrs if h]
    target = None
    if step.alert == "hr":
        lo, hi = int(step.low), int(step.high)
        if role == "steady":     # the alert carries a buffer, the cap is the zone's own limit
            hi = next((z.hi for z in zs if z.lo <= hi <= z.hi), hi)
        target = [lo, hi]
    pct = lambda k: round(100 * k / len(got), 1) if got and target else None  # noqa: E731
    late = [h for h in hrs[ramp_s:] if h]
    return Segment(
        n, role, step.intensity, round(secs),
        secs / 60 / (meters / 1000) if sport == "run" and meters and meters > 20 else None,
        round(st.mean(got)) if got else None, max(got, default=None), target,
        pct(sum(target[0] <= h <= target[1] for h in got)) if target else None,
        pct(sum(h > target[1] for h in got)) if target else None,
        [min(late), max(late)] if late and role == "work" else None,
        next((i for i, h in enumerate(hrs) if h and h >= target[0]), None) if target and role == "work" else None)


def by_limit(value: float, table: dict[str, float], at_least: bool) -> str:
    return next((g for g in GRADES[:-1] if (value >= table[g] if at_least else value <= table[g])), "C")


def judge(s: Session, cfg: dict) -> None:
    """Fill flags, grade and why from the segments."""
    work = [x for x in s.segments if x.role == "work" and x.target]
    graded = [x for x in work if x.seconds >= cfg["min_rep_s"] and x.in_target is not None]
    steady = [x for x in s.segments if x.role == "steady" and x.over is not None]
    share = lambda xs, k: round(sum(getattr(x, k) * x.seconds for x in xs) / sum(x.seconds for x in xs), 1)  # noqa: E731

    if s.hr_coverage < cfg["hr_coverage"]:
        s.flags.append(f"HF fehlt in {100 - s.hr_coverage * 100:.0f} % der Zeit: nur saubere Abschnitte bewerten")
    if steady:
        s.over_cap = share(steady, "over")
    if graded:
        s.in_target = share(graded, "in_target")
        s.grade = by_limit(s.in_target, cfg["in_target"], True)
        s.why.append(f"{s.in_target:.0f} % der Arbeitszeit im HF-Ziel")
        if len(graded) > 1:
            if (drop := graded[0].in_target - graded[-1].in_target) > cfg["decline_points"]:
                s.flags.append(f"Zeit im Ziel fällt von Intervall 1 bis {len(graded)} um {drop:.0f} Punkte")
            paces = [x.pace for x in graded if x.pace]
            if paces and (d := (max(paces) - min(paces)) * 60) > cfg["pace_spread_s"]:
                s.flags.append(f"Pace der Intervalle streut {d:.0f} s/km")
    elif steady:
        s.grade = by_limit(s.over_cap, cfg["over_cap"], False)
        s.why.append(f"{s.over_cap:.0f} % der Zeit über dem Deckel {steady[0].target[1]}")
    if work and not graded:
        s.notes.append(f"Intervalle unter {cfg['min_rep_s']} s: HF hinkt nach, nicht in der Note")

    if s.grade is None:
        return
    lower: list[str] = []
    lo, hi = cfg["completion"]
    if s.planned_min and not lo <= (ratio := s.minutes / s.planned_min) <= hi:
        lower.append(f"{s.minutes:.0f} statt {s.planned_min} min ({ratio * 100:.0f} %)")
    if cfg["late_start"] and s.kind in ("quality", "long") and s.start >= cfg["late_start"]:
        lower.append(f"Start {s.start}, Grenze {cfg['late_start']}")
    for reason in lower:
        s.grade = GRADES[min(GRADES.index(s.grade) + 1, len(GRADES) - 1)]
        s.why.append(f"eine Stufe tiefer: {reason}")


EFFORT = {"Z3": "Moderate", "Z4": "Hard", "Z5": "Very Hard"}


def estimate(s: Session, r: readiness.Readiness | None, fading: bool, cfg: dict) -> dict[str, str]:
    """Feel, Energy, Legs, Effort from grade, zones and Readiness. No basis for one = it is left out, never guessed."""
    out = {}
    if s.grade:
        out["Feel"] = str(cfg["feel"][s.grade])
    if r and r.verdict:
        out["Energy"] = ("Low" if r.verdict == "RED" or r.sleep_flag else "Moderate" if r.verdict == "AMBER" or fading
                         else "High" if s.grade == "A" else "Good")
        if r.rhr_flag is not None:
            fresh = r.verdict == "GREEN" and r.rhr_7d <= r.rhr_base and not fading
            out["Legs"] = "Dead" if r.rhr_flag and r.hrv_flag else "Heavy" if r.rhr_flag else "Fresh" if fresh else "Good"
    if s.zones:
        top = max((z for z, p in s.zones.items() if p >= cfg["effort_share"]), default="Z0")
        out["Effort"] = EFFORT.get(top, "Easy")
    return out


# ------------------------------------------------------------------ database

def check_vert(s: Session, cfg: dict) -> None:
    """Flag a planned climb that was missed or cannot be measured. Not part of the grade."""
    if not s.vert_planned:
        return
    if s.vert is None:
        s.flags.append(f"Vert nicht messbar: keine Höhendaten in der .fit (Soll {s.vert_planned} hm)")
    elif s.vert < cfg["vert_min"] * s.vert_planned:
        s.flags.append(f"Vert {s.vert} von {s.vert_planned} hm ({100 * s.vert / s.vert_planned:.0f} %)")


def _kind(e: plan.Einheit, day: str, hard: bool, cfg: dict) -> str:
    item = [rules.Item(date.fromisoformat(day), "", e)]
    if rules.pick(cfg, "long", item):
        return "long"
    return "quality" if rules.pick(cfg, "quality", item) or hard else "easy"


def analyse(con: duckdb.DuckDBPyConnection, day: str, root: Path = ROOT) -> list[Session]:
    out = _sessions(con, day, root)
    try:
        r = next(iter(readiness.for_days(con, [date.fromisoformat(day)], root)), None)
    except duckdb.Error:      # no daily_metrics table: nothing to estimate from
        r = None
    for s in out:
        s.felt = estimate(s, r, any(f.startswith(("Zeit im Ziel fällt", "Entkopplung")) for f in s.flags), rules.load(root)["felt"])
    return out


def _sessions(con: duckdb.DuckDBPyConnection, day: str, root: Path) -> list[Session]:
    cfg = rules.load(root)
    acts = con.execute(f"""
        SELECT id, strftime(start_time AT TIME ZONE '{TZ}', '%H:%M'), sport, timer_s, distance_m, total_ascent FROM activities
        WHERE sport IN ('running', 'cycling') AND (start_time AT TIME ZONE '{TZ}')::date = ?::date
        ORDER BY start_time""", [day]).fetchall()
    y, k, _ = date.fromisoformat(day).isocalendar()
    week = plan.load_week(y, k, root)
    d = week.day(day) if week and not week.legacy else None
    todo = [e for e in (d.einheiten if d else []) if e.kind in ("run", "bike") and not sync.is_cancelled(e)]
    out = []
    for aid, start, sport, timer, dist, total_hm in acts:
        sport = SPORT[sport]
        zs = zones.zones(sport, root)
        recs = con.execute("SELECT epoch(ts), hr, altitude FROM records WHERE activity_id = ? ORDER BY ts", [aid]).fetchall()
        alts = [(t, a) for t, _, a in recs if a is not None]
        track = list(zip((t for t, _ in alts), ascent.smooth([a for _, a in alts]))) if ascent.enough(alts) else []
        recs = [(t, h) for t, h, _ in recs]
        hrs = [h for _, h in recs if h]
        pace = timer / 60 / (dist / 1000) if sport == "run" and dist else None
        s = Session(day, start, sport, round(timer / 60, 1), round((dist or 0) / 1000, 2), pace,
                    round(st.mean(hrs)) if hrs else None, max(hrs, default=None),
                    round(len(hrs) / len(recs), 3) if recs else 0.0,
                    {z.name: round(100 * n / len(hrs), 1) for z in zs if (n := sum(z.lo <= h <= z.hi for h in hrs))})
        s.vert = None if total_hm is None else round(total_hm)
        out.append(s)
        e = min((e for e in todo if e.kind == sport), default=None,
                key=lambda e: abs((e.minutes or 0) - s.minutes))
        if e is None:
            s.notes.append("keine geplante Einheit an diesem Tag: keine Note")
            continue
        todo.remove(e)
        s.planned, s.planned_min = e.title, e.minutes
        s.vert_planned = intensity.vert(e) or None
        check_vert(s, cfg["session"])
        spec = sync.workout_spec(e.body)
        try:
            w = workout.parse(spec or "")
        except workout.WorkoutError:
            s.kind = _kind(e, day, False, cfg)
            s.notes.append("keine lesbare @workout-Zeile: Struktur nicht prüfbar, keine Note")
            continue
        steps, rs = w.flat(), roles(w, zs)
        # work steps without an HR target are strides: the day stays easy
        s.kind = _kind(e, day, any(r == "work" and x.alert == "hr" for r, x in zip(rs, steps)), cfg)
        laps = con.execute("SELECT epoch(start_time), timer_s, distance_m FROM laps WHERE activity_id = ? ORDER BY lap_index",
                           [aid]).fetchall()
        n = match_laps(steps, [(t or 0, m or 0) for _, t, m in laps])
        if not n:
            s.notes.append(f"{len(laps)} Runden passen nicht zu {len(steps)} @workout-Schritten: Intervalle nicht vergleichbar, keine Note")
            continue
        if len(steps) == 1:
            laps = [(recs[0][0] if recs else 0, timer, dist)]
        elif n < len(steps):
            missing = rs[n:].count("work")
            s.flags.append(f"{len(steps) - n} geplante Schritte fehlen" + (f", davon {missing} Intervalle" if missing else ""))
        for i in range(n):
            t0, secs, meters = laps[i]
            end = laps[i + 1][0] if i + 1 < len(laps) else float("inf")
            part = [h for t, h in recs if t0 <= t < end]
            if len(steps) > 1:
                part = part[:round(secs)]
            s.segments.append(segment(i + 1, rs[i], steps[i], part, secs, meters or 0, zs, cfg["session"]["ramp_s"], sport))
            if track:
                stop = end if len(steps) == 1 else min(end, t0 + round(secs))
                s.segments[-1].ascent = round(ascent.climb([a for t, a in track if t0 <= t < stop]))
        judge(s, cfg["session"])
        if sport == "run":
            day_d = date.fromisoformat(day)
            for dec in decoupling.runs(con, day_d, day_d):
                if dec.activity_id == aid:
                    s.decoupling = decoupling.describe(dec)
                    if dec.flat and dec.pct >= decoupling.HIGH_PCT:
                        s.flags.append(f"Entkopplung {dec.pct:.1f} %: Ursache nennen (Dauer, Hitze, Trinken, Fueling)")
    return out


# ------------------------------------------------------------------ output

def _mmss(sec: float) -> str:
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def describe(s: Session) -> list[str]:
    out = [f"== {s.day} {s.start} {s.sport} | {s.planned or 'ungeplant'} ({s.kind}) ==",
           f"Ist: {s.minutes:.1f} min" + (f" (Soll {s.planned_min})" if s.planned_min else "") + f" · {s.km:.2f} km"
           + (f" · {fmt(s.pace)}/km" if s.pace else "") + f" · HF Ø {s.hr_avg or '–'} max {s.hr_max or '–'}",
           "Zeit in Zone: " + " · ".join(f"{z} {p:.0f} %" for z, p in s.zones.items())]
    if s.vert is not None or s.vert_planned:
        out.append(f"Vert: {'keine Höhendaten' if s.vert is None else f'{s.vert} hm'}"
                   + (f" (Soll {s.vert_planned})" if s.vert_planned else ""))
    shown = [x for x in s.segments if len(s.segments) == 1 or x.role != "other"]
    if len(s.segments) > 1 and shown:
        out += ["", "| Schritt | Dauer | Pace | hm | HF Ø/max | Ziel | im Ziel | darüber | Steady | Ramp-up |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for x in shown:
            rng = f"{x.steady[0]}–{x.steady[1]}" if x.steady else "–"
            p = lambda v: "–" if v is None else f"{v:.0f} %"  # noqa: E731
            out.append(f"| {x.n} {x.role} | {_mmss(x.seconds)} | {fmt(x.pace) if x.pace else '–'} | {'–' if x.ascent is None else x.ascent} | {x.hr_avg or '–'}/{x.hr_max or '–'} | "
                       f"{f'{x.target[0]}–{x.target[1]}' if x.target else '–'} | {p(x.in_target)} | {p(x.over)} | {rng} | "
                       f"{f'{x.ramp} s' if x.ramp is not None else '–'} |")
        out.append("")
    if s.decoupling:
        out.append(s.decoupling)
    out += [f"FLAG: {f}" for f in s.flags] + [f"Hinweis: {n}" for n in s.notes]
    out.append(f"Notenvorschlag: {s.grade} ({'; '.join(s.why)})" if s.grade else "Notenvorschlag: keiner")
    if s.felt:
        out.append("Geschätzt (nur ohne Angabe des Athleten): " + " · ".join(f"{k} {v}" for k, v in s.felt.items()))
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="training session", description="Planned vs. recorded for one day")
    ap.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD (default: today)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    out = analyse(duckdb.connect(str(DB), read_only=True), a.date)
    if a.json:
        print(json.dumps([asdict(s) for s in out], ensure_ascii=False, indent=1))
    elif not out:
        print(f"no run or ride on {a.date} in the DB (training import --date {a.date})")
    else:
        print("\n\n".join("\n".join(describe(s)) for s in out))
    return 0 if out else 1
