"""Einheit-Detail screen (`/workouts/[id]`): summary, HR zones, laps (+synthetic tail, pauses, position on the
chart), aerobe Entkopplung (runs >= 60 min), downsampled HR/pace/altitude/power records, planned Einheit +
compliance (training.compliance: planned vs moving minutes), feedback, prev/next.

Lap logic is the Python port of getActivityDetail in webview/src/lib/db.ts.
"""
from __future__ import annotations

from datetime import date

from .. import compliance as comp, decoupling, zones
from ..pace import MIN_SPEED
from .workouts import (REAL_SQL, SPORT_SQL, TZ, FeedbackLookup, PlanLookup, label, rating_tone, rest_hr,
                       trimp_by_activity)

CHART_POINTS = 300
PAUSE_GAP_S = 3
# `activity_id BETWEEN x AND x`, not `= x`: the ART index on records/laps(activity_id) misses some freshly
# imported rows (seen 2026-11 for ids 2921/2922: `=` → 0 rows, range scan → all rows).


def _n(v, digits: int | None = None):
    if v is None:
        return None
    return round(float(v), digits) if digits is not None else float(v)


def laps(ctx, aid: int, km: float | None, moving_s: float | None) -> tuple[list[dict], bool]:
    """.fit laps; when they cover < 97 % of distance or time, a synthetic tail lap from records.
    Returns (laps, lapsCoverFull = laps cover >= 95 % of distance and time)."""
    out = [{
        "index": int(r["idx"]), "km": _n(r["km"], 2), "secs": _n(r["secs"], 0), "avgHr": r["avg_hr"],
        "maxHr": r["max_hr"], "pace": _n(r["pace"], 2), "power": r["power"], "synthetic": False,
    } for r in ctx.rows("""
        SELECT lap_index AS idx, distance_m / 1000 AS km, timer_s AS secs, avg_hr, max_hr,
               (timer_s / 60) / nullif(distance_m / 1000, 0) AS pace, avg_power AS power
        FROM laps WHERE activity_id BETWEEN ? AND ? ORDER BY lap_index""", [aid, aid])]
    lap_km = sum(l["km"] or 0 for l in out)
    lap_s = sum(l["secs"] or 0 for l in out)
    dist_gap = bool(km) and lap_km < km * 0.97
    time_gap = bool(moving_s) and lap_s < moving_s * 0.97
    if out and (dist_gap or time_gap):
        r = ctx.rows(f"""
            WITH t AS (
              SELECT ts, distance_m, hr, power, date_diff('second', lag(ts) OVER (ORDER BY ts), ts) AS gap
              FROM records WHERE activity_id BETWEEN ? AND ? AND distance_m > ?)
            SELECT (max(distance_m) - min(distance_m)) / 1000 AS km,
                   date_diff('second', min(ts), max(ts)) - coalesce(sum(gap) FILTER (WHERE gap > {PAUSE_GAP_S}), 0) AS secs,
                   avg(hr) AS avg_hr, max(hr) AS max_hr, avg(power) AS power
            FROM t""", [aid, aid, round(lap_km * 1000)])
        if r and r[0]["km"] is not None and r[0]["km"] > 0.05:
            t = r[0]
            tkm, secs = round(t["km"], 2), _n(t["secs"], 0)
            out.append({"index": len(out), "km": tkm, "secs": secs, "avgHr": _n(t["avg_hr"], 0), "maxHr": t["max_hr"],
                        "pace": round(secs / 60 / tkm, 2) if secs and tkm else None,
                        "power": _n(t["power"], 0), "synthetic": True})
    tot_km = sum(l["km"] or 0 for l in out)
    tot_s = sum(l["secs"] or 0 for l in out)
    km_ok = bool(km) and tot_km >= km * 0.95
    s_ok = bool(moving_s) and tot_s >= moving_s * 0.95
    return out, km_ok and (not moving_s or s_ok)


def pauses(ctx, aid: int) -> list[dict]:
    """Stops = record gaps > PAUSE_GAP_S seconds (sum ≈ elapsed − timer)."""
    return [{"atKm": _n(r["at_km"], 2), "startLocal": r["start_local"], "durSec": int(r["dur"])} for r in ctx.rows(f"""
        WITH r AS (SELECT ts, distance_m, lag(ts) OVER (ORDER BY ts) prev FROM records WHERE activity_id BETWEEN ? AND ?)
        SELECT distance_m / 1000 AS at_km, strftime(prev AT TIME ZONE '{TZ}', '%H:%M') AS start_local,
               date_diff('second', prev, ts) AS dur
        FROM r WHERE date_diff('second', prev, ts) > {PAUSE_GAP_S} ORDER BY prev""", [aid, aid])]


def zone_split(ctx, aid: int, zs: list) -> list[dict]:
    """Seconds per HR zone from 1 Hz records."""
    if not zs:
        return []
    case = " ".join(f"WHEN hr <= {z.hi} THEN '{z.name}'" for z in zs)
    secs = {r["z"]: int(r["n"]) for r in ctx.rows(
        f"SELECT CASE {case} ELSE '{zs[-1].name}' END AS z, count(*) AS n FROM records "
        f"WHERE activity_id BETWEEN ? AND ? AND hr > 0 GROUP BY 1", [aid, aid])}
    total = sum(secs.values()) or 1
    return [{"zone": z.name, "label": z.label, "lo": z.lo, "hi": z.hi, "secs": secs.get(z.name, 0),
             "pct": round(secs.get(z.name, 0) / total * 100, 1)} for z in zs]


def series(ctx, aid: int, points: int = CHART_POINTS) -> dict:
    """Records bucketed to ~`points`: minute offset (elapsed), avg HR, pace (min/km, only when moving), altitude,
    power, and km at bucket end (used to place laps; empty lists when a channel has no data)."""
    rows = ctx.rows(f"""
        WITH r AS (
          SELECT ts, hr, speed, altitude, power, distance_m, row_number() OVER (ORDER BY ts) - 1 AS i,
                 count(*) OVER () AS n, date_diff('second', first_value(ts) OVER (ORDER BY ts), ts) AS sec
          FROM records WHERE activity_id BETWEEN ? AND ?)
        SELECT floor(i * {points} / n) AS b, min(sec) / 60.0 AS t, avg(hr) AS hr,
               avg(speed) FILTER (WHERE speed > {MIN_SPEED}) AS v, avg(altitude) AS alt,
               avg(power) FILTER (WHERE power > 0) AS pw, max(distance_m) / 1000.0 AS km
        FROM r GROUP BY 1 ORDER BY 1""", [aid, aid])

    def chan(key: str, conv):
        return [conv(r[key]) for r in rows] if any(r[key] is not None for r in rows) else []
    return {
        "t": [round(r["t"], 1) for r in rows],
        "hr": [_n(r["hr"], 0) for r in rows],
        "pace": [round(1000 / 60 / r["v"], 2) if r["v"] else None for r in rows],
        "alt": chan("alt", lambda v: _n(v, 0)),
        "power": chan("pw", lambda v: _n(v, 0)),
        "km": chan("km", lambda v: _n(v, 3)),
    }


def place_laps(lap_rows: list[dict], s: dict) -> None:
    """Set tStart/tEnd (chart minutes) on each lap: by cumulative distance when the series has km,
    else by cumulative lap time (strength etc.)."""
    t, kms = s["t"], s["km"]
    if not t:
        return
    end_t = t[-1]

    def at_km(k: float) -> float:
        return next((t[i] for i, v in enumerate(kms) if v is not None and v >= k - 1e-6), end_t)
    acc_km = acc_s = 0.0
    use_km = bool(kms) and any(v for v in kms) and all(l["km"] for l in lap_rows)
    for l in lap_rows:
        start = at_km(acc_km) if use_km and acc_km > 0 else (0.0 if not acc_s else min(end_t, acc_s / 60))
        acc_km += l["km"] or 0
        acc_s += l["secs"] or 0
        end = at_km(acc_km) if use_km else min(end_t, acc_s / 60)
        l["tStart"], l["tEnd"] = round(start, 1), round(max(start, end), 1)


def _decoupling(ctx, aid: int, day: date, sport: str, minutes: float | None) -> dict | None:
    if sport != "run" or not minutes or minutes < decoupling.MIN_MINUTES or ctx.con is None:
        return None
    try:
        d = next((x for x in decoupling.runs(ctx.con, day, day) if x.activity_id == aid), None)
    except Exception:  # noqa: BLE001
        return None
    if not d:
        return None
    return {"pct": round(d.pct, 1), "verdict": d.verdict, "flat": d.flat, "ef1": round(d.ef1 * 60, 2),
            "ef2": round(d.ef2 * 60, 2), "goodPct": decoupling.GOOD_PCT, "highPct": decoupling.HIGH_PCT}


def _neighbours(ctx, start) -> dict:
    def one(op: str, order: str):
        r = ctx.rows(f"""SELECT id, strftime(start_time AT TIME ZONE '{TZ}', '%Y-%m-%d %H:%M') AS start, {SPORT_SQL} AS s
                         FROM activities WHERE {REAL_SQL} AND start_time {op} ? ORDER BY start_time {order} LIMIT 1""", [start])
        return {"id": r[0]["id"], "start": r[0]["start"], "sport": r[0]["s"]} if r else None
    return {"prev": one("<", "DESC"), "next": one(">", "ASC")}


def view(ctx, id: str = "", **_params) -> dict:  # noqa: A002 — route param
    empty = {"found": False, "id": id, "dbOk": ctx.con is not None}
    try:
        aid = int(id)
    except (TypeError, ValueError):
        return empty
    a = ctx.rows(f"""
        SELECT id, start_time, strftime(start_time AT TIME ZONE '{TZ}', '%Y-%m-%d %H:%M') AS start,
               sport AS raw, sub_sport AS sub, {SPORT_SQL} AS s,
               distance_m / 1000 AS km, timer_s, elapsed_s, avg_hr, max_hr, avg_power, max_power, avg_cadence,
               total_ascent, total_descent, calories, avg_speed
        FROM activities WHERE id = ?""", [aid])
    if not a:
        return empty
    a = a[0]
    sport, km, moving = a["s"], _n(a["km"], 2), a["timer_s"]
    day = date.fromisoformat(a["start"][:10])
    zs = zones.zones("bike" if sport == "bike" else "run", ctx.root)
    hmax = float(zones.hr_max(ctx.root))
    trimp = trimp_by_activity(ctx, [aid], rest_hr(ctx, day), hmax).get(aid)
    lap_rows, cover = laps(ctx, aid, km if km and km > 0 else None, moving)
    minutes = moving / 60 if moving else None

    plans, fbs = PlanLookup(ctx.root), FeedbackLookup(ctx)
    pday = plans.day(day)
    e = plans.einheit(day, sport)
    fb = fbs.best(day, sport, e.title if e else None)
    lbl = label(sport, a["raw"], a["sub"])
    ser = series(ctx, aid)
    place_laps(lap_rows, ser)
    planned_min = e.minutes if e else None
    return {
        "found": True, "dbOk": True, "id": aid, "start": a["start"], "date": day, "sport": sport, "sportLabel": lbl,
        "title": e.title if e else lbl,
        "summary": {
            "km": km if km else None, "movingMin": _n(minutes, 1), "elapsedMin": _n(a["elapsed_s"] / 60 if a["elapsed_s"] else None, 1),
            "pausedSec": round(a["elapsed_s"] - moving) if a["elapsed_s"] and moving else None,
            "pace": round(minutes / km, 2) if km and minutes and sport == "run" else None,
            "speedKmh": round(km / (minutes / 60), 1) if km and minutes and sport != "run" else None,
            "avgHr": a["avg_hr"], "maxHr": a["max_hr"], "avgPower": a["avg_power"], "maxPower": a["max_power"],
            "avgCadence": a["avg_cadence"], "hmUp": a["total_ascent"], "hmDown": a["total_descent"],
            "kcal": a["calories"], "trimp": _n(trimp, 0),
        },
        "hrMax": hmax,
        "zones": zone_split(ctx, aid, zs),
        "zoneSport": "bike" if sport == "bike" else "run",
        "laps": lap_rows, "lapsCoverFull": cover,
        "pauses": pauses(ctx, aid),
        "decoupling": _decoupling(ctx, aid, day, sport, minutes),
        "series": ser,
        "plan": ({"title": e.title, "duration": e.duration, "body": e.body} if e else None),
        "compliance": {"plannedMin": planned_min, "doneMin": _n(minutes, 1), "planned": e is not None,
                       "status": comp.compliance(planned_min, minutes, planned=e is not None, past=True),
                       "pct": comp.percent(planned_min, minutes)},
        "planDay": pday.body if pday and not e else None,
        "feedback": ({"title": fb["title"], "rating": fb["rating"], "ratingTone": rating_tone(fb["rating"]),
                      "summary": fb["summary"], "body": fb["content"]} if fb else None),
        **_neighbours(ctx, a["start_time"]),
    }
