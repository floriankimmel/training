"""Today screen: the day's call (from Readiness + plan), what's waiting, and the context around it.

The call is a thin mapping of existing rules — Readiness (ADR 0002) decides how hard today may be,
the week plan says what was intended:
  planned rest            → RUHETAG
  already trained today   → ERLEDIGT
  RED                     → ERHOLEN   (easy/rest, no quality)
  AMBER                   → ANPASSEN  (no new hard session, cap at aerobic)
  GREEN / no data         → TRAINIEREN
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .. import compliance, context, load, plan, readiness, weight, zones

from ..config import TZ  # noqa: E402  (athlete/config.toml → timezone)
REAL_RUN = "(sport <> 'running' OR (distance_m >= 500 AND timer_s >= 180))"
ENDURANCE = ("running", "cycling", "trail_running")
METRICS_STALE_DAYS = 2
DOC_STALE_DAYS = 30
TRACKED = ("run", "bike", "strength")   # kinds with a .fit counterpart (footwork is not recorded)

CALL_TEXT = {
    "RUHETAG": "Geplanter Ruhetag — Erholung ist Training.",
    "ERLEDIGT": "Heute schon trainiert.",
    "ERHOLEN": "Readiness RED: locker oder Ruhetag, keine Qualität.",
    "ANPASSEN": "Readiness AMBER: keine neue harte Einheit, Deckel aerob.",
    "TRAINIEREN": "Bereit — trainiere wie geplant.",
}


def decide(verdict: str | None, planned_kinds: list[str], trained_today: bool) -> str:
    if trained_today:
        return "ERLEDIGT"
    if not planned_kinds or all(k == "rest" for k in planned_kinds):
        return "RUHETAG"
    if verdict == "RED":
        return "ERHOLEN"
    if verdict == "AMBER":
        return "ANPASSEN"
    return "TRAINIEREN"


def feedback_dates(root, year: int, week: int) -> set[str]:
    p = root / "feedback" / f"feedback-{week:02d}-{year}.md"
    if not p.is_file():
        return set()
    return set(re.findall(r"^## (\d{4}-\d{2}-\d{2})", p.read_text(encoding="utf-8"), re.M))


def _feedback_rating(root, iso: str) -> str | None:
    d = date.fromisoformat(iso)
    y, w, _ = d.isocalendar()
    p = root / "feedback" / f"feedback-{w:02d}-{y}.md"
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8")
    m = re.search(rf"^## {iso}.*?$(.*?)(?=^## \d{{4}}-|\Z)", text, re.M | re.S)
    if not m:
        return None
    r = re.search(r"### 🎯\s*\*{0,2}Bewertung:\s*(.+?)\*{0,2}\s*$", m.group(1), re.M)
    return r.group(1).strip() if r else "vorhanden"


def last_updated(md: str) -> str | None:
    m = re.search(r"Last updated\**:?\**\s*:?\s*(\d{4}-\d{2}-\d{2})", md)
    return m.group(1) if m else None


def watch_items(status_md: str) -> list[str]:
    m = re.search(r"^## Open Watch-Items\s*$(.*?)(?=^## |\Z)", status_md, re.M | re.S)
    if not m:
        return []
    items = []
    for line in m.group(1).splitlines():
        if line.startswith("- "):
            items.append(line[2:].strip())
        elif line.startswith("  ") and items:
            items[-1] += " " + line.strip()
    return items


def _activities(ctx, start: date, end: date) -> list[dict]:
    return ctx.rows(f"""
        SELECT id, sport, sub_sport AS "subSport",
               (start_time AT TIME ZONE '{TZ}')::date AS day,
               strftime(start_time AT TIME ZONE '{TZ}', '%H:%M') AS time,
               round(distance_m / 1000, 2) AS km, round(timer_s / 60) AS min,
               avg_hr AS "avgHr", total_ascent AS vert,
               round((timer_s / 60) / nullif(distance_m / 1000, 0), 2) AS pace
        FROM activities
        WHERE {REAL_RUN} AND timer_s >= 300
          AND (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?
        ORDER BY start_time""", [start, end])


def _kind(sport: str, sub: str | None) -> str:
    if sport in ("running", "trail_running"):
        return "run"
    if sport == "cycling":
        return "bike"
    if sport == "generic" or (sport == "training" and sub == "strength_training"):
        return "strength"
    return "other"


def _load(ctx, today: date) -> dict | None:
    if ctx.con is None:
        return None
    try:
        rest = ctx.con.execute(
            "SELECT median(resting_hr) FROM daily_metrics WHERE day BETWEEN ? AND ? AND resting_hr IS NOT NULL",
            [today - timedelta(days=30), today]).fetchone()[0] or 55.0
        rows = load.daily_trimp(ctx.con, today - timedelta(days=34), today, rest, float(zones.hr_max(ctx.root)))
        daily = load.per_day(rows)
        mono, strain = load.monotony(daily, today)
        acute = sum(v for d, v in daily.items() if today - timedelta(days=6) <= d <= today)
        chronic = sum(v for d, v in daily.items() if today - timedelta(days=27) <= d <= today) / 4.0
        return {"acwr": load.acwr(daily, today), "acute": acute, "chronic": chronic,
                "monotony": mono, "strain": strain, "monotonyHigh": load.MONOTONY_HIGH,
                "last7": [{"day": (today - timedelta(days=i)).isoformat(),
                           "trimp": round(daily.get(today - timedelta(days=i), 0.0))} for i in range(6, -1, -1)]}
    except Exception:  # noqa: BLE001
        return None


def view(ctx, **_params) -> dict:
    today = ctx.today
    iso = today.isoformat()
    y, w, _ = today.isocalendar()
    mon = plan.week_monday(y, w)
    week = plan.load_week(y, w, ctx.root)
    next_week_exists = plan.week_path(*(today + timedelta(days=7)).isocalendar()[:2], ctx.root).is_file()

    # readiness: today's live gate on the latest metrics day <= today
    rd = None
    metrics_day = None
    if ctx.con is not None:
        r = ctx.rows("SELECT max(day) AS d FROM daily_metrics WHERE day <= ?", [today])
        metrics_day = r[0]["d"] if r else None
        if metrics_day:
            rd = readiness.judge(ctx.con, metrics_day, ctx.root).to_dict()
    last_night = ctx.rows("""SELECT day, sleep_min AS "sleepMin", hrv_night_avg AS hrv, resting_hr AS rhr
                             FROM daily_metrics WHERE day = ?""", [metrics_day]) if metrics_day else []

    # plan + actuals this week
    acts = _activities(ctx, mon, mon + timedelta(days=6))
    for a in acts:
        a["kind"] = _kind(a["sport"], a.get("subSport"))
        a["day"] = a["day"].isoformat() if hasattr(a["day"], "isoformat") else a["day"]
    fb = feedback_dates(ctx.root, y, w)
    days = []
    for i in range(7):
        d = (mon + timedelta(days=i)).isoformat()
        pd = week.day(d) if week else None
        ein = [{"kind": e.kind or "run", "title": e.title, "duration": e.duration, "minutes": e.minutes}
               for e in (pd.einheiten if pd else [])]
        done = [a for a in acts if a["day"] == d]
        planned = [e for e in ein if e["kind"] != "rest"]
        if d > iso:
            status = "rest" if not planned else "planned"
        elif d == iso:
            status = "done" if done else ("rest" if not planned else "today")
        else:
            status = "done" if done else ("rest" if not planned else "missed")
        tracked = [e for e in planned if e["kind"] in TRACKED]
        planned_min = sum(e["minutes"] or 0 for e in tracked) or None
        done_min = sum(a["min"] or 0 for a in done)
        days.append({"date": d, "einheiten": ein, "actual": done, "status": status, "feedback": d in fb,
                     "plannedMin": planned_min, "doneMin": done_min,
                     "compliance": compliance.compliance(planned_min, done_min, planned=bool(tracked),
                                                         past=d < iso or (d == iso and bool(done))),
                     "compliancePct": compliance.percent(planned_min, done_min)})

    today_day = days[today.weekday()]
    planned_kinds = [e["kind"] for e in today_day["einheiten"]]
    trained = any(a["kind"] in [k for k in planned_kinds if k != "rest"] for a in today_day["actual"]) if planned_kinds else bool(today_day["actual"])
    call = decide(rd["verdict"] if rd else None, planned_kinds, trained)
    today_body = (week.day(iso).body if week and week.day(iso) else "")

    nxt = None
    for dd in days[today.weekday() + 1:]:
        real = [e for e in dd["einheiten"] if e["kind"] != "rest"]
        if real:
            nxt = {"date": dd["date"], **real[0]}
            break

    planned_run = sum(e["minutes"] or 0 for dd in days for e in dd["einheiten"] if e["kind"] == "run")
    done_run = sum(a["min"] or 0 for a in acts if a["kind"] == "run")
    done_km = sum(a["km"] or 0 for a in acts if a["kind"] == "run")
    done_vert = sum(a["vert"] or 0 for a in acts if a["kind"] == "run")
    n_planned = sum(1 for dd in days for e in dd["einheiten"] if e["kind"] != "rest")
    n_done = sum(1 for dd in days if dd["status"] == "done")

    # last session (any sport) + feedback
    last = ctx.rows(f"""
        SELECT id, sport, sub_sport AS "subSport", (start_time AT TIME ZONE '{TZ}')::date AS day,
               round(distance_m / 1000, 2) AS km, round(timer_s / 60) AS min, avg_hr AS "avgHr",
               total_ascent AS vert, round((timer_s / 60) / nullif(distance_m / 1000, 0), 2) AS pace
        FROM activities WHERE {REAL_RUN} AND timer_s >= 300 ORDER BY start_time DESC LIMIT 1""")
    last_session = None
    if last:
        ls = last[0]
        ls["day"] = ls["day"].isoformat()
        ls["kind"] = _kind(ls["sport"], ls.get("subSport"))
        ls["rating"] = _feedback_rating(ctx.root, ls["day"])
        last_session = ls

    # waiting for you
    waiting: list[dict] = []
    recent = _activities(ctx, today - timedelta(days=6), today)
    for a in recent:
        a_day = a["day"].isoformat() if hasattr(a["day"], "isoformat") else a["day"]
        ay, aw, _ = date.fromisoformat(a_day).isocalendar()
        if a["sport"] in ENDURANCE and a_day not in feedback_dates(ctx.root, ay, aw):
            waiting.append({"kind": "feedback", "tone": "b", "title": f"Feedback fehlt · {a_day}",
                            "text": f"{_kind(a['sport'], a.get('subSport'))} {a['min']:.0f} min" + (f" · {a['km']:.1f} km" if a["km"] else ""),
                            "action": f"/feedback {a_day}", "actionLabel": "Feedback holen"})
    missing = None
    if week is None:
        missing = w
    elif today.weekday() == 6 and not next_week_exists:
        missing = (today + timedelta(days=1)).isocalendar()[1]
    if missing:
        waiting.append({"kind": "plan", "tone": "y", "title": f"Plan KW {missing} fehlt",
                        "text": "Planung Montag früh (nach .fit-Import).", "action": "/coach Plane meine Trainingswoche.",
                        "actionLabel": "Woche planen"})
    if metrics_day and (today - metrics_day).days > METRICS_STALE_DAYS:
        waiting.append({"kind": "metrics", "tone": "y", "title": "Metriken veraltet",
                        "text": f"Letzter Tag {metrics_day.isoformat()} — daily-metrics/Import laufen lassen."})
    for n in (rd or {}).get("notes", []):
        waiting.append({"kind": "note", "tone": "y", "title": "Readiness prüfen", "text": n})
    wt = None
    if ctx.con is not None and metrics_day:
        t = weight.trend(ctx.con, today)
        wt = {**t.to_dict(), "series": weight.series(ctx.con, today - timedelta(days=28), today)}
        if t.warning:
            waiting.append({"kind": "weight", "tone": "y", "title": f"Gewicht {t.delta_7d:+.1f} kg/Wo",
                            "text": "Energieverfügbarkeit prüfen (fueling.md)." if t.warning == "loss" else "Aufnahme / Wasser / Krankheit prüfen."})
    status_md = ctx.read("STATUS.md")
    su = last_updated(status_md)
    if su and (today - date.fromisoformat(su)).days > DOC_STALE_DAYS:
        waiting.append({"kind": "doc", "tone": "y", "title": "STATUS.md veraltet", "text": f"Zuletzt {su}."})
    if week and week.problems:
        waiting.append({"kind": "plan", "tone": "r", "title": "Plan-Parser meldet Probleme", "text": "; ".join(week.problems[:3])})

    nutrition = ctx.rows("""SELECT date, kcal, protein_g AS protein, carbs_g AS carbs, fat_g AS fat
                            FROM nutrition_daily WHERE date BETWEEN ? AND ? ORDER BY date""",
                         [today - timedelta(days=6), today])

    ctxd = context.context(w, ctx.root, today)
    return {
        "today": iso, "year": y, "week": w,
        "call": call, "callText": CALL_TEXT[call],
        "readiness": rd, "metricsDay": metrics_day, "lastNight": last_night[0] if last_night else None,
        "todayEinheiten": today_day["einheiten"], "todayActual": today_day["actual"], "todayBody": today_body,
        "next": nxt, "days": days, "philosophy": week.philosophy if week else "", "hasPlan": week is not None,
        "weekTotals": {"plannedRunMin": planned_run, "doneRunMin": done_run, "doneKm": round(done_km, 1),
                       "doneVert": done_vert, "sessionsPlanned": n_planned, "sessionsDone": n_done},
        "lastSession": last_session,
        "waiting": waiting,
        "watch": watch_items(status_md), "statusUpdated": su,
        "load": _load(ctx, today),
        "weight": wt,
        "nutrition": nutrition,
        "race": ctxd["race"], "phase": ctxd["phase"], "injuries": ctxd["injuries"],
    }
