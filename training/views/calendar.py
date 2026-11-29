"""Kalender screen (`/calendar?month=YYYY-MM&sport=`): TrainingPeaks-style month grid.

Full Mon–Sun weeks covering the month. Per day: planned Einheiten (training/plan.py) merged with
recorded activities of every sport (GPS fragments dropped, views/plan.py NOT_FRAGMENT), readiness
verdict, feedback, recovery/nutrition metrics and the day's plan text for the drawer.

Per card a compliance colour (training/compliance.py):
  planned Einheit (run/bike/Kraft) + matched activity  → compliance(planned min, recorded min)
  planned Einheit, nothing recorded                     → red (past) / planned (ahead, or today open)
  run/bike Einheit without .fit but with day feedback   → green (import lag; minutes unknown, like
                                                           "planned minutes unknown but done")
  footwork / rest / cancelled                           → None (not recorded, not judged)
  activity that backs no Einheit                        → unplanned
Matching = views/plan.py match_activities (same kind, in order).

Week summary (right column): planned vs recorded minutes, run km/hm, TRIMP (training/load.py),
sessions recorded/planned, compliance % = recorded/planned minutes of the run/bike/Kraft Einheiten on
days up to today (future days would deflate it) + its colour (same compliance() rule), readiness distribution.
Month totals: same sums over the days inside the month.

`sport` (all|run|bike|strength|other) filters Einheiten and activities (footwork counts as other).
TRIMP is only split run/bike/rest by load.daily_trimp, so strength and other share the rest bucket.
Overlays: calendar.md events (views/season.py calendar_events), injuries.md episodes
(views/season.py injury_list), race dates (races/*.md, views/season.py archive + current_race).
"""
from __future__ import annotations

from datetime import date, timedelta

from .. import compliance, load, plan, zones
from ..feedback import load_feedback
from . import plan as plan_view
from . import season
from .dashboard import resting_hr

SPORTS = ("all", "run", "bike", "strength", "other")
SHORT_DAY = plan_view.SHORT_DAY
MONTHS_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
             "Oktober", "November", "Dezember"]
RECORDED = plan_view.RECORDED
ENDURANCE = ("run", "bike")


# ---------------------------------------------------------------- pure logic

def parse_month(value: str | None, today: date) -> date:
    """'2026-11' → date(2026, 11, 1); bad/empty → first of today's month."""
    try:
        y, m = (int(x) for x in (value or "").split("-"))
        return date(y, m, 1)
    except (ValueError, TypeError):
        return today.replace(day=1)


def shift_month(first: date, delta: int) -> date:
    n = first.year * 12 + first.month - 1 + delta
    return date(n // 12, n % 12 + 1, 1)


def grid_bounds(first: date) -> tuple[date, date]:
    """Monday on/before the 1st … Sunday on/after the month's last day."""
    last = shift_month(first, 1) - timedelta(days=1)
    return first - timedelta(days=first.weekday()), last + timedelta(days=6 - last.weekday())


def sport_of(kind: str | None) -> str:
    """Plan/activity kind → sport filter key."""
    return kind if kind in ("run", "bike", "strength") else "other"


def keep(kind: str | None, sport: str) -> bool:
    return sport == "all" or sport_of(kind) == sport


def einheit_compliance(e: dict, done_min: float | None, iso: str, today: str) -> str | None:
    if e["cancelled"] or e["kind"] not in RECORDED:
        return None
    if e.get("byFeedback"):
        return "green"
    done = bool(e["activityIds"])
    return compliance.compliance(e["minutes"], done_min, planned=True, past=iso < today or (iso == today and done))


def readiness_mix(verdicts: list[str | None]) -> dict[str, int]:
    out = {"GREEN": 0, "AMBER": 0, "RED": 0, "none": 0}
    for v in verdicts:
        out[v if v in out else "none"] += 1
    return out


def summarize(days: list[dict], today: str) -> dict:
    """Sums over day dicts (as built by `view`)."""
    planned = [e for d in days for e in d["einheiten"] if e["compliance"] is not None]
    acts = [a for d in days for a in d["activities"]]
    runs = [a for a in acts if a["kind"] == "run"]
    planned_min = sum(e["minutes"] or 0 for e in planned)
    done_min = sum(a["min"] or 0 for a in acts)
    # compliance only over elapsed days, and only minutes that back a planned Einheit
    past = [d for d in days if d["date"] <= today]
    past_planned = [e for d in past for e in d["einheiten"] if e["compliance"] is not None]
    p_min = sum(e["minutes"] or 0 for e in past_planned)
    m_min = sum(e["doneMin"] or 0 for e in past_planned)
    trimp = [d["trimp"] for d in days if d["trimp"] is not None]
    return {
        "plannedMin": planned_min, "doneMin": done_min,
        "runKm": round(sum(a["km"] or 0 for a in runs), 1), "runHm": round(sum(a["hm"] or 0 for a in runs)),
        "trimp": round(sum(trimp)) if trimp else None,
        "sessions": len(acts), "sessionsPlanned": len(planned),
        "sessionsDone": sum(1 for e in planned if e["compliance"] in ("green", "yellow", "orange")),
        "compliancePct": compliance.percent(p_min, m_min),
        "complianceKey": compliance.compliance(p_min, m_min, planned=bool(past_planned), past=True),
        "readiness": readiness_mix([d["readiness"]["verdict"] if d["readiness"] else None for d in days]),
    }


def bars(items: list[dict], start: date, end: date) -> list[dict]:
    """Clip {start, end} overlays (ISO; end None = open) to the grid."""
    out = []
    for it in items:
        s = date.fromisoformat(it["start"])
        e = date.fromisoformat(it["end"]) if it.get("end") else end
        if s > end or e < start:
            continue
        out.append({**it, "start": max(s, start).isoformat(), "end": min(e, end).isoformat()})
    return out


# ---------------------------------------------------------------- data

def _trimp(ctx, start: date, end: date, sport: str) -> dict[str, float]:
    if ctx.con is None:
        return {}
    try:
        rows = load.daily_trimp(ctx.con, start, end, resting_hr(ctx, end), float(zones.hr_max(ctx.root)))
    except Exception:  # noqa: BLE001 — screen renders without TRIMP
        return {}
    want = None if sport == "all" else ("other" if sport in ("strength", "other") else sport)
    out: dict[str, float] = {}
    for d, s, t, _ in rows:
        if want is None or s == want:
            out[d.isoformat()] = out.get(d.isoformat(), 0.0) + t
    return out


def _races(ctx) -> list[dict]:
    out = {r["date"]: r for r in season.archive(ctx.root, ctx.today) if r["date"]}
    cur = season.current_race(ctx.root, ctx.today)
    if cur and cur.get("date"):
        out[cur["date"]] = {**out.get(cur["date"], {}), **cur, "current": True}
    return [{"date": r["date"], "name": r["name"], "outcome": r["outcome"], "distanceKm": r.get("distanceKm"),
             "vertHm": r.get("vertHm"), "current": bool(r.get("current"))} for r in out.values()]


def view(ctx, month: str | None = None, sport: str | None = None, **_params) -> dict:
    sport = sport if sport in SPORTS else "all"
    today = ctx.today.isoformat()
    first = parse_month(month, ctx.today)
    start, end = grid_bounds(first)
    n_days = (end - start).days + 1
    grid = [start + timedelta(days=i) for i in range(n_days)]

    acts = plan_view._activities(ctx, start, end)
    metrics = plan_view._metrics(ctx, start, end)
    ready = plan_view._readiness(ctx, grid)
    trimp = _trimp(ctx, start, end, sport)

    weeks_cache: dict[tuple[int, int], plan.Week | None] = {}
    fb: dict[str, list[dict]] = {}
    for d in grid[::7]:
        y, w, _ = d.isocalendar()
        weeks_cache[(y, w)] = plan.load_week(y, w, ctx.root)
        for s in load_feedback(y, w, ctx.read):
            fb.setdefault(s.date, []).append({"title": s.title, "rating": s.rating, "summary": s.summary})

    days = []
    for d in grid:
        iso = d.isoformat()
        y, w, _ = d.isocalendar()
        wk = weeks_cache.get((y, w))
        pd = wk.day(iso) if wk else None
        einheiten = [{
            "kind": e.kind, "title": e.title.strip("~").strip(), "duration": e.duration, "minutes": e.minutes,
            "cancelled": plan_view.is_cancelled(e),
        } for e in (pd.einheiten if pd else [])]
        day_acts = [a for a in acts if a["day"] == iso]
        plan_view.match_activities(einheiten, day_acts)
        feedback = fb.get(iso, [])
        by_id = {a["id"]: a for a in day_acts}
        if feedback:  # feedback without .fit (import lag): first open run/bike Einheit counts as done
            for e in einheiten:
                if not e["activityIds"] and not e["cancelled"] and e["kind"] in ENDURANCE and iso <= today:
                    e["byFeedback"] = True
                    break
        for e in einheiten:
            done = sum(by_id[i]["min"] or 0 for i in e["activityIds"]) if e["activityIds"] else None
            e["doneMin"] = done
            e["compliance"] = einheit_compliance(e, done, iso, today)
            e["compliancePct"] = compliance.percent(e["minutes"], done) if e["activityIds"] else None
        for a in day_acts:
            a["compliance"] = "unplanned" if a["extra"] else None
        # feedback ratings → done endurance cards in order (Einheiten first, then unplanned activities)
        targets = [e for e in einheiten if e["kind"] in ENDURANCE and (e["activityIds"] or e.get("byFeedback"))]
        targets += [a for a in day_acts if a["extra"] and a["kind"] in ENDURANCE]
        for t, f in zip(targets, feedback):
            t["rating"] = f["rating"]
        einheiten = [e for e in einheiten if keep(e["kind"], sport)]
        day_acts = [a for a in day_acts if keep(a["kind"], sport)]
        r = ready.get(iso)
        days.append({
            "date": iso, "weekday": SHORT_DAY[d.weekday()], "inMonth": d.month == first.month,
            "isToday": iso == today, "isPast": iso < today,
            "einheiten": einheiten, "activities": day_acts,
            "planMd": pd.body if pd else "",
            "feedback": feedback,
            "readiness": {"verdict": r["verdict"], "reasons": r["reasons"]} if r else None,
            "metrics": metrics.get(iso),
            "trimp": round(trimp[iso]) if iso in trimp else None,
        })

    week_rows = []
    for i in range(0, n_days, 7):
        wd = days[i:i + 7]
        y, w, _ = grid[i].isocalendar()
        week_rows.append({"year": y, "week": w, "monday": wd[0]["date"], "hasPlan": weeks_cache.get((y, w)) is not None,
                          "days": wd, "summary": summarize(wd, today)})

    in_month = [dd for dd in days if dd["inMonth"]]
    events = [{"start": e["start"], "end": e["end"], "label": e["type"] + (f" · {e['location']}" if e["location"] else ""),
               "kind": "event", "notes": " · ".join(x for x in (e["running"], e["strength"], e["notes"]) if x)}
              for e in season.calendar_events(ctx.read("calendar.md"))]
    inj = [{"start": i["onset"], "end": i["end"], "label": i["title"], "kind": "injury", "notes": i["status"]}
           for i in season.injury_list(ctx.read("injuries.md"), ctx.today) if i["onset"]]
    races = [r for r in _races(ctx) if start.isoformat() <= r["date"] <= end.isoformat()]

    prev, nxt = shift_month(first, -1), shift_month(first, 1)
    cur_month = ctx.today.replace(day=1)
    return {
        "month": first.strftime("%Y-%m"), "label": f"{MONTHS_DE[first.month - 1]} {first.year}",
        "today": today, "sport": sport, "start": start.isoformat(), "end": end.isoformat(),
        "prev": prev.strftime("%Y-%m"), "next": nxt.strftime("%Y-%m"), "current": cur_month.strftime("%Y-%m"),
        "isCurrentMonth": first == cur_month,
        "weeks": week_rows,
        "totals": summarize(in_month, today),
        "overlays": bars(events + inj, start, end),
        "races": races,
    }
