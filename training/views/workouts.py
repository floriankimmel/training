"""Einheiten (workout history) screen: stat row (+ usual), daily TRIMP heatmap, weekly volume by sport, table.

Params: global sport = all|run|bike|strength|other · global range = 7d|30d|90d|6m|1y|2y (training.view.range_days;
legacy 6w|3m|all still accepted).
Sessions are DB activities minus GPS/import fragments (same rule as webview/src/lib/db.ts REAL_RUN).
TRIMP per session = training.load definition (Banister, HR reserve, 1 Hz records); rest HR = 30d median
like training.report. Planned Einheit titles via training.plan, ratings from feedback/feedback-WW-YYYY.md.
"""
from __future__ import annotations

from datetime import date, timedelta

from .. import feedback, plan, zones
from ..view import DEFAULT_RANGE, RANGE_DAYS, range_days

from ..config import TZ  # noqa: E402  (athlete/config.toml → timezone)
LEGACY_RANGES = {"6w": 42, "3m": 91, "all": None}   # pre-v2 screen-local keys
USUAL_PERIODS = 4   # "usual" = mean of the previous N equal-length periods
SPORTS = ("run", "bike", "strength", "other")
TABLE_CAP = 400
TREND_N = 8

# Activity → screen sport. HealthFit stores Apple Watch strength as generic/generic, Garmin as training/strength_training.
SPORT_SQL = """CASE WHEN sport = 'running' THEN 'run'
  WHEN sport = 'cycling' THEN 'bike'
  WHEN (sport = 'generic' AND coalesce(sub_sport, 'generic') = 'generic')
    OR (sport = 'training' AND sub_sport = 'strength_training') THEN 'strength'
  ELSE 'other' END"""
# Fragments: real runs >= 500 m and >= 180 s (db.ts REAL_RUN), strength >= 5 min, rest >= 3 min.
REAL_SQL = """CASE WHEN sport = 'running' THEN distance_m >= 500 AND timer_s >= 180
  WHEN (sport = 'generic' AND coalesce(sub_sport, 'generic') = 'generic')
    OR (sport = 'training' AND sub_sport = 'strength_training') THEN timer_s >= 300
  ELSE timer_s >= 180 END"""
PLAN_KIND = {"run": "run", "bike": "bike", "strength": "strength"}
OTHER_LABEL = {"walking": "Gehen", "hiking": "Wandern", "training": "Training", "generic": "Training",
               "swimming": "Schwimmen", "rock_climbing": "Klettern", "alpine_skiing": "Ski alpin",
               "cross_country_skiing": "Langlauf", "diving": "Tauchen", "fitness_equipment": "Fitness"}
SUB_LABEL = {"yoga": "Yoga", "pilates": "Pilates", "trail": "Trail", "treadmill": "Laufband",
             "indoor_cycling": "Indoor", "indoor_running": "Indoor", "open_water": "Freiwasser"}


# ------------------------------------------------------------------ shared helpers (also used by workout.py)

def rest_hr(ctx, asof: date) -> float:
    """Resting HR = 30d median from daily_metrics (training.report), 55 when unknown."""
    r = ctx.rows("SELECT median(resting_hr) AS v FROM daily_metrics WHERE day BETWEEN ? AND ? AND resting_hr IS NOT NULL",
                 [asof - timedelta(days=30), asof])
    return float(r[0]["v"]) if r and r[0]["v"] is not None else 55.0


def trimp_by_activity(ctx, ids: list[int], rest: float, hmax: float) -> dict[int, float]:
    """TRIMP per activity — same per-second Banister expression as training.load.daily_trimp."""
    if not ids or ctx.con is None:
        return {}
    # int-cast inline list: a Python-list parameter costs DuckDB a failed numpy/pandas import per element (~1 s / 5k ids)
    id_list = ",".join(str(int(i)) for i in ids)
    rows = ctx.rows(f"""
        WITH r AS (
          SELECT activity_id, greatest(0, least(1, (hr - {rest}) / ({hmax} - {rest}))) x
          FROM records WHERE hr > 60 AND activity_id IN ({id_list}))
        SELECT activity_id AS id, sum(x * 0.64 * exp(1.92 * x)) / 60.0 AS t FROM r GROUP BY 1""")
    return {int(r["id"]): float(r["t"]) for r in rows}


def label(sport: str, raw: str | None, sub: str | None) -> str:
    if sport == "run":
        return "Lauf" + (f" · {SUB_LABEL[sub]}" if sub in SUB_LABEL else "")
    if sport == "bike":
        return "Rad" + (f" · {SUB_LABEL[sub]}" if sub in SUB_LABEL else "")
    if sport == "strength":
        return "Kraft"
    if sub in SUB_LABEL and sub in ("yoga", "pilates"):
        return SUB_LABEL[sub]
    return OTHER_LABEL.get(raw or "", (raw or "Sonstiges").replace("_", " ").title())


def key_metric(sport: str, km: float | None, minutes: float | None) -> float | None:
    """Trend/key value per sport: run/bike → km, strength/other → minutes."""
    return km if sport in ("run", "bike") else minutes


class PlanLookup:
    """Planned Einheit for a local date (training.plan), weeks cached."""

    def __init__(self, root):
        self.root = root
        self._weeks: dict[tuple[int, int], object] = {}

    def day(self, d: date):
        y, w, _ = d.isocalendar()
        if (y, w) not in self._weeks:
            try:
                self._weeks[(y, w)] = plan.load_week(y, w, self.root)
            except Exception:  # noqa: BLE001 — a broken plan file must not break the screen
                self._weeks[(y, w)] = None
        wk = self._weeks[(y, w)]
        return wk.day(d.isoformat()) if wk else None

    def einheit(self, d: date, sport: str):
        day = self.day(d)
        if not day:
            return None
        kind = PLAN_KIND.get(sport)
        return next((e for e in day.einheiten if kind and e.kind == kind), None)


class FeedbackLookup:
    """Feedback entries (training.feedback) per local date, files cached per ISO week."""

    def __init__(self, ctx):
        self.ctx = ctx
        self._files: dict[tuple[int, int], list[dict]] = {}

    def entries(self, d: date) -> list[dict]:
        y, w, _ = d.isocalendar()
        if (y, w) not in self._files:
            self._files[(y, w)] = [f.to_dict() for f in feedback.load_feedback(y, w, self.ctx.read)]
        return [e for e in self._files[(y, w)] if e["date"] == d.isoformat()]

    def best(self, d: date, sport: str, title: str | None = None) -> dict | None:
        """Entry for that day matching the sport (feedback is run/bike unless the title names Kraft)."""
        def owner(e: dict) -> str:
            t = e["title"].lower()
            if any(w in t for w in ("kraft", "strength", "core")):
                return "strength"
            if any(w in t for w in ("rad", "bike", "ride", "cycling")):
                return "bike"
            return "run"
        es = [e for e in self.entries(d) if owner(e) == sport]
        if title and len(es) > 1:
            es = [e for e in es if title.lower()[:12] in e["title"].lower()] or es
        return es[0] if es else None


def rating_tone(r: str | None) -> str:
    if not r:
        return "n"
    c = r.strip()[:1].upper()
    return {"A": "g", "B": "b", "C": "y"}.get(c, "r" if c in "DEF" else "n")


# ------------------------------------------------------------------ list view

def _sessions(ctx) -> list[dict]:
    rows = ctx.rows(f"""
        SELECT id, strftime(start_time AT TIME ZONE '{TZ}', '%Y-%m-%d %H:%M') AS start,
               sport AS raw, sub_sport AS sub, {SPORT_SQL} AS s,
               distance_m / 1000.0 AS km, timer_s / 60.0 AS min, avg_hr, max_hr, total_ascent AS hm, avg_speed
        FROM activities WHERE {REAL_SQL} ORDER BY start_time""")
    for r in rows:
        r["day"] = date.fromisoformat(r["start"][:10])
    return rows


def _f(v, digits: int = 1):
    return None if v is None else round(float(v), digits)


def _stats(rows: list[dict], trimp: dict[int, float]) -> dict:
    runs = [r for r in rows if r["s"] == "run"]
    return {
        "sessions": len(rows),
        "runKm": _f(sum(r["km"] or 0 for r in runs)),
        "runHm": int(sum(r["hm"] or 0 for r in runs)),
        "minutes": round(sum(r["min"] or 0 for r in rows)),
        "trimp": round(sum(trimp.get(r["id"], 0.0) for r in rows)),
    }


def heatmap(rows: list[dict], trimp: dict[int, float], since: date, today: date) -> list[dict]:
    """One cell per day since..today (oldest first): TRIMP sum, minutes and the sessions of that day."""
    by_day: dict[date, list[dict]] = {}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)
    out = []
    d = since
    while d <= today:
        rs = by_day.get(d, [])
        out.append({"date": d, "trimp": round(sum(trimp.get(r["id"], 0.0) for r in rs)),
                    "minutes": round(sum(r["min"] or 0 for r in rs)),
                    "items": [{"id": r["id"], "sport": r["s"], "min": _f(r["min"], 0)} for r in rs]})
        d += timedelta(days=1)
    return out


def weekly(rows: list[dict], trimp: dict[int, float], since: date, today: date) -> list[dict]:
    """ISO weeks touching since..today (oldest first): moving minutes per sport, run km, TRIMP."""
    mon = since - timedelta(days=since.weekday())
    out = []
    while mon <= today:
        nxt = mon + timedelta(days=7)
        rs = [r for r in rows if mon <= r["day"] < nxt]
        out.append({"monday": mon, "week": mon.isocalendar()[1],
                    "minutes": {s: round(sum(r["min"] or 0 for r in rs if r["s"] == s)) for s in SPORTS},
                    "runKm": _f(sum(r["km"] or 0 for r in rs if r["s"] == "run")),
                    "trimp": round(sum(trimp.get(r["id"], 0.0) for r in rs))})
        mon = nxt
    return out


def _usual(rows: list[dict], trimp: dict[int, float], since: date, days: int) -> dict | None:
    """Mean stats over the USUAL_PERIODS equal-length periods before `since` (only periods with data counted)."""
    periods = []
    for k in range(1, USUAL_PERIODS + 1):
        lo, hi = since - timedelta(days=days * k), since - timedelta(days=days * (k - 1))
        periods.append([r for r in rows if lo <= r["day"] < hi])
    periods = [p for p in periods if p]
    if not periods:
        return None
    st = [_stats(p, trimp) for p in periods]
    return {k: round(sum(x[k] for x in st) / len(st), 1) for k in st[0]}


def _range(value: str | None) -> tuple[str, int | None]:
    if value in LEGACY_RANGES:
        return value, LEGACY_RANGES[value]
    key = value if value in RANGE_DAYS else DEFAULT_RANGE
    return key, range_days(key)


def view(ctx, sport: str = "all", range: str = DEFAULT_RANGE, **_params) -> dict:  # noqa: A002 — param name from URL
    sport = sport if sport in SPORTS else "all"
    range, days = _range(range)  # noqa: A001
    today = ctx.today
    all_rows = _sessions(ctx)
    if days is None:  # legacy "all": from the first session
        days = (today - all_rows[0]["day"]).days + 1 if all_rows else 365
    since = today - timedelta(days=days - 1)

    # trend: key metric of the last TREND_N same-sport sessions up to each one (whole history)
    hist: dict[str, list[float | None]] = {}
    for r in all_rows:
        h = hist.setdefault(r["s"], [])
        h.append(key_metric(r["s"], r["km"], r["min"]))
        r["trend"] = [None if v is None else round(v, 1) for v in h[-TREND_N:]]

    in_range = [r for r in all_rows if r["day"] >= since]
    filtered = [r for r in in_range if sport == "all" or r["s"] == sport]
    older = [r for r in all_rows if since - timedelta(days=days * USUAL_PERIODS) <= r["day"] < since
             and (sport == "all" or r["s"] == sport)]
    prev = [r for r in older if r["day"] >= since - timedelta(days=days)]
    shown = list(reversed(filtered))[:TABLE_CAP]

    hmax = float(zones.hr_max(ctx.root))
    rest = rest_hr(ctx, today)
    trimp = trimp_by_activity(ctx, [r["id"] for r in filtered + older], rest, hmax)

    plans, fbs = PlanLookup(ctx.root), FeedbackLookup(ctx)
    table = []
    for r in shown:
        e = plans.einheit(r["day"], r["s"])
        fb = fbs.best(r["day"], r["s"], e.title if e else None)
        km, mins = r["km"], r["min"]
        if r["s"] == "run":
            second = (mins / km) if km else None
        elif r["s"] == "bike":
            second = (km / (mins / 60)) if km and mins else None
        else:
            second = r["avg_hr"]
        table.append({
            "id": r["id"], "start": r["start"], "sport": r["s"], "sportLabel": label(r["s"], r["raw"], r["sub"]),
            "title": e.title if e else label(r["s"], r["raw"], r["sub"]), "planned": e is not None,
            "minutes": _f(mins), "km": _f(km, 2) if km else None,
            "key": _f(key_metric(r["s"], km, mins)), "second": _f(second, 2),
            "avgHr": r["avg_hr"], "hm": r["hm"], "trimp": _f(trimp.get(r["id"]), 0) if r["id"] in trimp else None,
            "rating": fb["rating"] if fb else None, "ratingTone": rating_tone(fb["rating"] if fb else None),
            "trend": r["trend"],
        })

    counts = {s: sum(1 for r in in_range if r["s"] == s) for s in SPORTS}
    return {
        "sport": sport, "range": range, "days": days, "today": today, "from": since, "to": today,
        "stats": _stats(filtered, trimp),
        "prevStats": _stats(prev, trimp) if prev else None,
        "usual": _usual(older, trimp, since, days),
        "counts": {"all": len(in_range), **counts},
        "heatmap": heatmap(filtered, trimp, since, today),
        "weekly": weekly(filtered, trimp, since, today),
        "rows": table, "total": len(filtered), "capped": len(filtered) > TABLE_CAP,
        "restHr": rest, "hrMax": hmax, "dbOk": ctx.con is not None,
    }
