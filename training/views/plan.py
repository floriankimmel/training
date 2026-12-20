"""Plan & Kalender screen (`/plan?year=&week=`): one week of plan vs. what happened.

Per day: planned Einheiten (+ interval segments for the zone bar), recorded activities of every sport,
feedback (rating, Fazit, full text), readiness + recovery/nutrition values, and a day status:
  rest     no planned Einheit other than rest/cancelled (recorded activities are then "extra")
  done     a planned run/bike/Kraft Einheit has a matching activity, or the day has feedback
  today    today, nothing recorded yet
  missed   past day, planned Einheit, nothing recorded and no feedback
  planned  future day
Activities that back no planned Einheit are flagged `extra` (unplanned).
Footwork is never recorded, so it never drives the day status (state "untracked").

Compliance (calendar colours, training/compliance.py) per Einheit and per day: recorded minutes of the
matched activities vs. planned minutes of run/bike/Kraft Einheiten. An Einheit done only by feedback
(no .fit yet, import lag) counts as "green" without a percentage.

Week level: planned vs. actual run minutes / km / hm, Plan-Gate (training/plangate.py),
weekly run trend over the global ?range= (at least 8 weeks), Körpergewicht-Trend over the same window.
Verify (training/verify.py) is not called: it reads the schedule backend
(training.schedule, e.g. todo/Vikunja), too slow/online for a page load.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .. import compliance, plan, plangate, readiness, weight, zones
from ..feedback import load_feedback
from ..pace import TZ
from ..view import range_days

SHORT_DAY = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
RECORDED = ("run", "bike", "strength")
LOCAL_DAY = f"(start_time AT TIME ZONE '{TZ}')::date"

# Activity -> Einheit-Art. Fragments (<500 m or <180 s runs) are import noise and dropped (db.ts REAL_RUN).
ACTIVITY_KIND = f"""
  CASE
    WHEN sport IN ('running', 'trail_running') THEN 'run'
    WHEN sport = 'cycling' THEN 'bike'
    WHEN (sport = 'generic' OR (sport = 'training' AND sub_sport = 'strength_training'))
         AND coalesce(sub_sport, 'generic') IN ('generic', 'strength_training') AND timer_s >= 300 THEN 'strength'
    ELSE 'other'
  END"""
NOT_FRAGMENT = "NOT (sport IN ('running', 'trail_running') AND (coalesce(distance_m, 0) < 500 OR timer_s < 180))"


# ---------------------------------------------------------------- pure logic

def is_cancelled(e: plan.Einheit) -> bool:
    return e.title.startswith("~~")


def day_status(iso: str, today: str, planned_kinds: list[str], matched: bool, has_feedback: bool) -> str:
    """Status of one day. `planned_kinds` = kinds of the non-cancelled Einheiten."""
    if not any(k and k != "rest" for k in planned_kinds):
        return "rest"
    if matched or has_feedback:
        return "done"
    if iso == today:
        return "today"
    return "missed" if iso < today else "planned"


def einheit_state(kind: str | None, iso: str, today: str, matched: bool, cancelled: bool) -> str:
    if cancelled:
        return "cancelled"
    if kind == "rest":
        return "rest"
    if kind not in RECORDED:
        return "untracked"
    if matched:
        return "done"
    if iso == today:
        return "today"
    return "missed" if iso < today else "planned"


def match_activities(einheiten: list[dict], acts: list[dict]) -> None:
    """Assign each recorded activity to at most one planned Einheit of the same kind (in order).

    Sets einheit["activityIds"] and act["extra"] (True = no planned Einheit backs it).
    """
    pool = {k: [a for a in acts if a["kind"] == k] for k in RECORDED}
    for e in einheiten:
        e["activityIds"] = []
        if e["cancelled"] or e["kind"] not in RECORDED:
            continue
        if pool[e["kind"]]:
            e["activityIds"].append(pool[e["kind"]].pop(0)["id"])
    used = {i for e in einheiten for i in e["activityIds"]}
    for a in acts:
        a["extra"] = a["id"] not in used


def einheit_compliance(e: dict, acts_by_id: dict[int, dict], iso: str, today: str) -> tuple[str, int | None]:
    """(compliance, percent) of one Einheit; only run/bike/Kraft Einheiten are judged."""
    if e["cancelled"] or e["kind"] not in RECORDED:
        return "rest", None
    done = sum(acts_by_id[i]["min"] or 0 for i in e["activityIds"] if i in acts_by_id)
    if e.get("byFeedback") and not done:
        return "green", None
    past = iso < today or (iso == today and done > 0)
    return compliance.compliance(e["minutes"], done, planned=True, past=past), compliance.percent(e["minutes"], done)


def day_compliance(einheiten: list[dict], acts: list[dict], iso: str, today: str) -> tuple[str, int | None, float | None, float]:
    """(compliance, percent, planned min, done min) of one day over run/bike/Kraft.

    Recorded minutes count every run/bike/Kraft activity of the day (also unplanned ones);
    a day whose planned Einheiten are all done by feedback only is "green".
    """
    tracked = [e for e in einheiten if not e["cancelled"] and e["kind"] in RECORDED]
    planned_min = sum(e["minutes"] or 0 for e in tracked) or None
    done_min = float(sum(a["min"] or 0 for a in acts if a["kind"] in RECORDED))
    if tracked and not done_min and all(e.get("byFeedback") for e in tracked):
        return "green", None, planned_min, done_min
    past = iso < today or (iso == today and done_min > 0)
    return (compliance.compliance(planned_min, done_min, planned=bool(tracked), past=past),
            compliance.percent(planned_min, done_min), planned_min, done_min)


# Interval segments for the zone bar ("Struktur"), parsed from the Einheit body bullets.
_BPM = r"\((\d+)\s*[-–]\s*(\d+)\s*bpm\)"
_REPEAT = re.compile(
    rf"(\d+)\s*[x×]\s*(\d+)\s*(min|s)\b\s*(.*?)(?:@\s*(Z\d|[^()]+?))?\s*(?:{_BPM})?\s*(?:mit|with)\s*(\d+)\s*(min|s)\b\s*(.*)$",
    re.I)
_ZONED = re.compile(rf"^(\d+)\s*min\s+(?:(.*?)\s*)?@\s*(Z\d)(?:\s*[-–]\s*Z\d)?\s*(?:{_BPM})?", re.I)
_SIMPLE = re.compile(rf"^(\d+)\s*min\s+(.+?)\s*(?:{_BPM})?\s*$", re.I)
_INTENSITY = re.compile(r"\*\*Intensity:\*\*\s*(.+)")


def _zone_for_bpm(lo: int, hi: int, zs: list[zones.Zone]) -> str:
    mid = (lo + hi) / 2
    return next((z.name for z in zs if z.lo <= mid <= z.hi), "Z1")


def _mins(n: str, unit: str) -> float:
    return int(n) / 60 if unit.lower() == "s" else float(n)


def parse_segments(body: str, zs: list[zones.Zone]) -> list[dict]:
    """Bullets like '12min Warmup @ Z1 (119–129 bpm)' / '3x 8min @ Z2 (143–152 bpm) mit 2min Z1 Trabpause'.

    Each segment: label, zone, minutes (total incl. rests), bpm "lo–hi" | None, key (main effort),
    repeats / workMin / restMin / restZone for repeat blocks.
    """
    out: list[dict] = []
    for raw in body.splitlines():
        line = re.sub(r"^\s*[-*]\s*", "", raw).strip()
        bold = "**" in line
        line = line.replace("**", "")
        if not line or line.lower().startswith(("intensity", "pace", "fokus", "focus", "dauer", "wichtig")):
            continue
        if m := _REPEAT.search(line):
            reps, wn, wu, _lbl, ztxt, blo, bhi, rn, ru, rest_txt = m.groups()
            work, rest = _mins(wn, wu), _mins(rn, ru)
            zone = ztxt.strip() if ztxt and re.fullmatch(r"Z\d", ztxt.strip()) else None
            if zone is None:
                zone = _zone_for_bpm(int(blo), int(bhi), zs) if blo else "Z3"
            rz = re.search(r"\b(Z\d)\b", rest_txt or "")
            out.append({
                "label": _short(line),
                "zone": zone, "minutes": round(int(reps) * (work + rest), 1),
                "bpm": f"{blo}–{bhi}" if blo else None, "key": True,
                "repeats": int(reps), "workMin": round(work, 2), "restMin": round(rest, 2),
                "restZone": rz.group(1) if rz else "Z0",
            })
            continue
        if m := _ZONED.search(line):
            dur, _lbl, zone, blo, bhi = m.groups()
            out.append({"label": _short(line), "zone": zone.upper(), "minutes": float(dur),
                        "bpm": f"{blo}–{bhi}" if blo else None, "key": bold})
            continue
        if (m := _SIMPLE.search(line)) and re.search(r"warm|cool|einlaufen|auslaufen|recovery|locker", line, re.I):
            dur, _lbl, blo, bhi = m.groups()
            zone = _zone_for_bpm(int(blo), int(bhi), zs) if blo else "Z1"
            out.append({"label": _short(line), "zone": zone, "minutes": float(dur),
                        "bpm": f"{blo}–{bhi}" if blo else None, "key": False})
    return out


def _short(line: str) -> str:
    return re.sub(r"\s*\(\d+\s*[-–]\s*\d+\s*bpm\)", "", line).strip()


def intensity_zone(body: str) -> str | None:
    """Single zone for a steady Einheit without structure, from its '**Intensity:**' line."""
    m = _INTENSITY.search(body)
    z = re.search(r"\b(Z\d)\b", m.group(1)) if m else None
    return z.group(1) if z else None


_DAY_H = re.compile(rf"^#{{2,3}} (?:{'|'.join(plan.WEEKDAYS)})\b|^## Weekend", re.M)


def intro(text: str) -> str:
    """Blockquote notes between the title and the first day (status, last week's Ist, readiness)."""
    first = _DAY_H.search(text)
    head = text[: first.start() if first else len(text)]
    head = re.sub(r"^# .*$", "", head, count=1, flags=re.M)
    return re.sub(r"\n-{3,}\s*$", "", head.strip()).strip()


def sections(text: str) -> list[dict]:
    """H2 sections after the days (Weekly Targets, Weekly Summary, Coach's Notes) as markdown."""
    out = []
    heads = list(re.finditer(r"^## (.+)$", text, re.M))
    for i, m in enumerate(heads):
        title = m.group(1).strip()
        if _DAY_H.match(m.group(0)):
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = re.sub(r"\n-{3,}\s*$", "", text[m.end():end].strip()).strip()
        if body:
            out.append({"title": title, "md": body})
    return out


def philosophy(w: plan.Week, intro_md: str) -> str:
    """One-line week idea: the plan's bold blockquote lead, or the first blockquote paragraph when that
    lead is only a label like '**Status:**'."""
    if w.philosophy and not w.philosophy.rstrip().endswith(":"):
        return w.philosophy
    para = []
    for ln in intro_md.splitlines():
        if not ln.startswith(">"):
            if para:
                break
            continue
        t = ln.lstrip("> ").strip()
        if not t:
            if para:
                break
            continue
        para.append(t)
    return re.sub(r"\*\*|`", "", " ".join(para)).strip()


# ---------------------------------------------------------------- data

def _resolve_week(ctx, year: str | None, week: str | None) -> tuple[int, int] | None:
    weeks = plan.list_weeks(ctx.root)
    if year and week:
        try:
            return int(year), int(week)
        except ValueError:
            pass
    iso = ctx.today.isocalendar()
    if (iso[0], iso[1]) in weeks:
        return iso[0], iso[1]
    return weeks[-1] if weeks else None


def _activities(ctx, mon: date, sun: date) -> list[dict]:
    rows = ctx.rows(f"""
        SELECT id, sport, sub_sport, {LOCAL_DAY}::varchar AS day,
               strftime(start_time AT TIME ZONE '{TZ}', '%H:%M') AS start,
               {ACTIVITY_KIND} AS kind,
               round(distance_m / 1000, 2) AS km, round(timer_s / 60) AS min,
               avg_hr, max_hr, total_ascent AS hm, calories AS kcal,
               CASE WHEN distance_m > 0 THEN round((timer_s / 60) / (distance_m / 1000), 2) END AS pace
        FROM activities
        WHERE {LOCAL_DAY} BETWEEN ? AND ? AND {NOT_FRAGMENT}
        ORDER BY start_time""", [mon, sun])
    return [{
        "id": r["id"], "day": r["day"], "start": r["start"], "kind": r["kind"],
        "sport": r["sport"], "subSport": r["sub_sport"],
        "km": r["km"] if r["km"] else None, "min": r["min"], "avgHr": r["avg_hr"], "maxHr": r["max_hr"],
        "hm": r["hm"], "kcal": r["kcal"], "pace": r["pace"] if r["kind"] == "run" else None,
    } for r in rows]


def _metrics(ctx, mon: date, sun: date) -> dict[str, dict]:
    rows = ctx.rows("""
        SELECT coalesce(m.day, n.date)::varchar AS day, m.sleep_min, m.hrv_night_avg, m.resting_hr,
               m.body_mass_kg, n.kcal, n.protein_g, n.carbs_g,
               (SELECT body_mass_kg FROM daily_metrics w WHERE w.body_mass_kg IS NOT NULL
                  AND w.day <= coalesce(m.day, n.date) ORDER BY w.day DESC LIMIT 1) AS kg_ref
        FROM (SELECT * FROM daily_metrics WHERE day BETWEEN ? AND ?) m
        FULL OUTER JOIN (SELECT * FROM nutrition_daily WHERE date BETWEEN ? AND ?) n ON m.day = n.date""",
        [mon, sun, mon, sun])
    out = {}
    for r in rows:
        kg = r["kg_ref"]
        out[r["day"]] = {
            "sleepMin": r["sleep_min"] if (r["sleep_min"] or 0) > 60 else None,
            "hrv": r["hrv_night_avg"], "rhr": r["resting_hr"], "bodyKg": r["body_mass_kg"],
            "kcal": r["kcal"], "proteinG": r["protein_g"], "carbsG": r["carbs_g"],
            "proteinGkg": round(r["protein_g"] / kg, 2) if r["protein_g"] and kg else None,
        }
    return out


def _readiness(ctx, days: list[date]) -> dict[str, dict]:
    if ctx.con is None:
        return {}
    try:
        res = readiness.for_days(ctx.con, days, ctx.root)
    except Exception:  # noqa: BLE001 — screen renders without readiness
        return {}
    out = {}
    for r in res:
        d = r.to_dict()
        out[r.day] = {
            "verdict": d["verdict"], "reasons": d["reasons"], "notes": d["notes"], "frozen": d["frozen"],
            "hrvFlag": d["hrv_flag"], "rhrFlag": d["rhr_flag"], "sleepFlag": d["sleep_flag"],
            "hrvBase": d["hrv_base"], "rhrBase": d["rhr_base"], "sleepBase": d["sleep_30d"], "hrvZ": d["hrv_z"],
        }
    return out


def _plangate(ctx, week: plan.Week, mon: date) -> dict | None:
    if ctx.con is None:
        return None
    try:
        g = plangate.from_db(ctx.con, mon, plangate.planned_minutes(week))
    except Exception:  # noqa: BLE001
        return None
    return {"verdict": g.verdict, "checks": [{"level": lvl, "text": t} for lvl, t in g.checks],
            "plannedRun": g.planned_run, "plannedBike": g.planned_bike, "baselineRun": g.baseline_run,
            "acwr": g.acwr, "projectedTrimp": g.projected_trimp}


def _trend(ctx, sun: date, weeks: int = 8) -> list[dict]:
    rows = ctx.rows(f"""
        SELECT isoyear({LOCAL_DAY}) AS y, week({LOCAL_DAY}) AS w,
               round(sum(distance_m) / 1000, 1) AS km, round(sum(timer_s) / 60) AS min,
               coalesce(sum(total_ascent), 0) AS hm
        FROM activities
        WHERE sport = 'running' AND distance_m >= 500 AND timer_s >= 180
          AND {LOCAL_DAY} BETWEEN ? AND ?
        GROUP BY 1, 2""", [sun - timedelta(days=weeks * 7 - 1), sun])
    by = {(r["y"], r["w"]): r for r in rows}
    out = []
    for i in range(weeks - 1, -1, -1):
        wk_sun = sun - timedelta(days=7 * i)
        y, w, _ = wk_sun.isocalendar()
        r = by.get((y, w), {})
        out.append({"year": y, "week": w, "start": (wk_sun - timedelta(days=6)).isoformat(), "km": r.get("km") or 0, "min": r.get("min") or 0, "hm": r.get("hm") or 0})
    return out


def trend_weeks(rng: str) -> int:
    """Weeks of run trend / weight shown for the global ?range= (at least 8, at most 104)."""
    return max(8, min(104, -(-range_days(rng) // 7)))


def _weight(ctx, sun: date, weeks: int = 8) -> dict | None:
    if ctx.con is None:
        return None
    try:
        asof = min(sun, ctx.today)
        series = weight.series(ctx.con, asof - timedelta(weeks=weeks), asof)
        return {**weight.trend(ctx.con, asof).to_dict(), "series": series} if series else None
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- view

def _empty(ctx) -> dict:
    return {"year": None, "week": None, "monday": None, "sunday": None, "today": ctx.today.isoformat(),
            "hasPlan": False, "days": [], "prev": None, "next": None,
            "title": "", "philosophy": "", "intro": "", "sections": [], "summaryTable": "", "legacy": False, "problems": [],
            "totals": None, "plangate": None, "trend": [], "weight": None, "range": None, "zones": [], "isCurrentWeek": False,
            "currentWeek": None, "verifyNote": None}


def view(ctx, year: str | None = None, week: str | None = None, **params) -> dict:
    rng = params.get("range") or ""
    cur = _resolve_week(ctx, year, week)
    if cur is None:
        return _empty(ctx)
    yr, wk = cur
    try:
        mon = plan.week_monday(yr, wk)
    except ValueError:
        return _empty(ctx)
    sun = mon + timedelta(days=6)
    today = ctx.today.isoformat()
    w = plan.load_week(yr, wk, ctx.root)

    zs = zones.zones("run", ctx.root)
    acts = _activities(ctx, mon, sun)
    metrics = _metrics(ctx, mon, sun)
    ready = _readiness(ctx, [mon + timedelta(days=i) for i in range(7)])
    fb = {}
    for s in load_feedback(yr, wk, ctx.read):
        fb.setdefault(s.date, []).append(s.to_dict())

    days = []
    for i in range(7):
        d = mon + timedelta(days=i)
        iso = d.isoformat()
        pd = w.day(iso) if w else None
        einheiten = []
        for e in (pd.einheiten if pd else []):
            segs = parse_segments(e.body, zs) if e.kind in ("run", "bike") else []
            einheiten.append({
                "kind": e.kind, "title": e.title.strip("~").strip(), "duration": e.duration, "minutes": e.minutes,
                "body": e.body, "pageRefs": e.page_refs, "strengthTag": e.strength_tag,
                "cancelled": is_cancelled(e), "segments": segs,
                "zone": None if segs else intensity_zone(e.body),
            })
        day_acts = [a for a in acts if a["day"] == iso]
        match_activities(einheiten, day_acts)
        feedback = fb.get(iso, [])
        for e in einheiten:
            e["state"] = einheit_state(e["kind"], iso, today, bool(e["activityIds"]), e["cancelled"])
        # Feedback without a .fit (import lag) still counts: mark the first open run/bike Einheit done.
        if feedback:
            for e in einheiten:
                if e["state"] in ("missed", "today", "planned") and e["kind"] in ("run", "bike"):
                    e["state"], e["byFeedback"] = "done", True
                    break
        by_id = {a["id"]: a for a in day_acts}
        for e in einheiten:
            e["compliance"], e["compliancePct"] = einheit_compliance(e, by_id, iso, today)
        comp, comp_pct, planned_min, done_min = day_compliance(einheiten, day_acts, iso, today)
        kinds = [e["kind"] for e in einheiten if not e["cancelled"]]
        matched = any(e["activityIds"] for e in einheiten)
        first_line = next((ln for ln in (pd.body.splitlines() if pd else []) if ln.strip()), "")
        days.append({
            "date": iso, "weekday": SHORT_DAY[i], "isToday": iso == today, "isPast": iso < today,
            "status": day_status(iso, today, kinds, matched, bool(feedback)),
            "einheiten": einheiten,
            "note": re.sub(r"^[-*#>\s]+", "", first_line).strip() if not einheiten else "",
            "activities": day_acts,
            "extras": sum(1 for a in day_acts if a["extra"] and a["kind"] != "other"),
            "feedback": feedback,
            "compliance": comp, "compliancePct": comp_pct, "plannedMin": planned_min, "doneMin": done_min,
            "readiness": ready.get(iso),
            "metrics": metrics.get(iso),
        })

    def planned(kind: str) -> float:
        return sum(e["minutes"] or 0 for dd in days for e in dd["einheiten"] if e["kind"] == kind and not e["cancelled"])

    def actual(kind: str, key: str) -> float:
        return sum(a[key] or 0 for a in acts if a["kind"] == kind)

    runs = [a for a in acts if a["kind"] == "run"]
    run_min = actual("run", "min")
    totals = {
        "planned": {"runMin": planned("run"), "bikeMin": planned("bike"),
                    "strength": sum(1 for dd in days for e in dd["einheiten"] if e["kind"] == "strength" and not e["cancelled"]),
                    "sessions": sum(1 for dd in days for e in dd["einheiten"] if e["kind"] in RECORDED and not e["cancelled"])},
        "actual": {"runMin": run_min, "runKm": round(actual("run", "km"), 1), "runHm": actual("run", "hm"),
                   "runN": len(runs),
                   "runAvgHr": round(sum((a["avgHr"] or 0) * (a["min"] or 0) for a in runs) / run_min) if run_min else None,
                   "bikeMin": actual("bike", "min"), "bikeKm": round(actual("bike", "km"), 1),
                   "strength": sum(1 for a in acts if a["kind"] == "strength"), "strengthMin": actual("strength", "min")},
        "runCompliance": compliance.compliance(planned("run"), run_min, planned=planned("run") > 0,
                                               past=sun.isoformat() < today),
        "runCompliancePct": compliance.percent(planned("run"), run_min),
        "done": sum(1 for dd in days for e in dd["einheiten"] if e["state"] == "done"),
        "missed": sum(1 for dd in days for e in dd["einheiten"] if e["state"] == "missed"),
    }

    weeks = plan.list_weeks(ctx.root)
    prev = max((x for x in weeks if x < cur), default=None)
    nxt = min((x for x in weeks if x > cur), default=None)
    iso_now = ctx.today.isocalendar()
    text = ctx.read(f"trainings/week-{wk:02d}-{yr}.md") if w else ""
    intro_md = intro(text)
    return {
        "year": yr, "week": wk, "monday": mon.isoformat(), "sunday": sun.isoformat(), "today": today,
        "hasPlan": w is not None,
        "title": w.title if w else "", "philosophy": philosophy(w, intro_md) if w else "",
        "intro": intro_md, "sections": sections(text),
        "summaryTable": w.summary_table if w else "", "legacy": w.legacy if w else False,
        "problems": w.problems if w else [],
        "days": days, "totals": totals,
        "plangate": _plangate(ctx, w, mon) if w else None,
        "trend": _trend(ctx, sun, trend_weeks(rng)),
        "weight": _weight(ctx, sun, trend_weeks(rng)),
        "range": {"key": rng or "90d", "days": range_days(rng), "weeks": trend_weeks(rng)},
        "zones": [{"name": z.name, "label": z.label, "lo": z.lo, "hi": z.hi} for z in zs],
        "prev": {"year": prev[0], "week": prev[1]} if prev else None,
        "next": {"year": nxt[0], "week": nxt[1]} if nxt else None,
        "isCurrentWeek": (iso_now[0], iso_now[1]) == cur,
        "currentWeek": {"year": iso_now[0], "week": iso_now[1]},
        "verifyNote": "Abgehakt ≠ trainiert (verify) nicht geprüft — braucht das Schedule-Backend; läuft täglich im Import.",
    }
