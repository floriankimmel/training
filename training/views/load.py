"""Belastung screen (/load): PMC (Fitness/Ermüdung/Form) over the global ?range=, ACWR state, this week vs usual, weekly load history, plan gate, long-run progression.

Rules come from training.load (TRIMP, ACWR, Monotonie/Strain), training.report (ACWR thresholds),
training.plangate (caps), training.injuries (why a week has no run) and training.context (build-plan table).
New here, all pure and tested:
  weeks            = ceil(range days / 7) of weekly history; ?sport= filters the PMC (Kraft = TRIMP "other")
  usual            = mean of the 4 full weeks before this one
  usual by today   = mean of those weeks' cumulative value through today's weekday (pace, not linear)
  Polarisation     = run seconds per intensity band: locker <= Z1 · mittel Z2–Z3 · hart >= Z4 (zones.md)
"""
from __future__ import annotations

import math
import re
from datetime import date, timedelta

from .. import context, injuries, load, plan, plangate, report, zones
from ..pace import TZ
from ..view import RANGE_DAYS, range_days
from .dashboard import PMC_WARMUP_DAYS

USUAL_WEEKS = 4
POLAR_TARGET_EASY = 80        # % locker (80/20 rule of thumb)
BANDS = {"easy": ("Z0", "Z1"), "mid": ("Z2", "Z3"), "hard": ("Z4", "Z5")}
STRENGTH = ("training", "generic", "strength_training")


def kind(sport: str | None) -> str:
    s = (sport or "").lower()
    if s == "running":
        return "run"
    if s == "cycling":
        return "bike"
    if s in STRENGTH:
        return "strength"
    return "other"


# ?sport= (lib/range.ts) → TRIMP kind (load.daily_trimp knows run|bike|other; Kraft counts as other)
SPORT_TRIMP = {"run": "run", "bike": "bike", "strength": "other", "other": "other"}


def weeks_for(days: int) -> int:
    """Weekly history length for the global range: ceil(days / 7)."""
    return max(1, math.ceil(days / 7))


def trimp_for_sport(rows: list[tuple[date, str, float, float]], sport: str | None) -> list[tuple[date, str, float, float]]:
    """daily_trimp rows filtered to the ?sport= filter; all/unknown = every row."""
    k = SPORT_TRIMP.get(sport or "")
    return rows if k is None else [r for r in rows if r[1] == k]


def monday(d: date) -> date:
    return plan.monday_of(d)


def acwr_state(acwr: float | None, chronic: float | None) -> dict:
    """Headline state from the report.py thresholds."""
    lo, hi = report.ACWR_SWEET
    low_base = chronic is not None and chronic < plangate.CHRONIC_LOW
    if acwr is None:
        s = {"key": "none", "label": "Keine Basis", "tone": "n", "text": "Zu wenig Last in 28 Tagen für ein ACWR."}
    elif acwr > report.ACWR_SPIKE:
        s = {"key": "spike", "label": "Spike", "tone": "r",
             "text": f"ACWR über {report.ACWR_SPIKE} — akute Last deutlich über der Gewohnheit, Verletzungsrisiko."}
    elif acwr > hi:
        s = {"key": "high", "label": "Erhöht", "tone": "y",
             "text": f"ACWR über {hi} — Steigerung bremsen, nächste Woche nicht weiter erhöhen."}
    elif acwr >= lo:
        s = {"key": "sweet", "label": "Sweet Spot", "tone": "g",
             "text": f"ACWR {lo}–{hi}: Last passt zur Gewohnheit."}
    else:
        s = {"key": "low", "label": "Unterlast", "tone": "b",
             "text": f"ACWR unter {lo} — weniger als gewohnt (Erholung, Pause oder Deload)."}
    if low_base:
        s["text"] += f" Chronisch niedrig (<{plangate.CHRONIC_LOW:.0f}/Wo) → ACWR überhöht, absolute TRIMP beachten."
    return s


def usual(daily: dict[date, float], this_monday: date, weekday: int, weeks: int = USUAL_WEEKS) -> tuple[float, float]:
    """(full-week usual, usual through `weekday`) = means over the `weeks` full weeks before `this_monday`."""
    full, by = [], []
    for k in range(1, weeks + 1):
        m = this_monday - timedelta(weeks=k)
        vals = [daily.get(m + timedelta(days=i), 0.0) for i in range(7)]
        full.append(sum(vals))
        by.append(sum(vals[: weekday + 1]))
    return sum(full) / weeks, sum(by) / weeks


def polarisation(zone_secs: dict[str, float]) -> dict:
    """Seconds per zone name → % per band (locker/mittel/hart); None when no seconds."""
    tot = sum(zone_secs.values())
    out = {b: (round(sum(zone_secs.get(z, 0) for z in zs) / tot * 100, 1) if tot else None) for b, zs in BANDS.items()}
    out["secs"] = round(tot)
    return out


def _daily_activity(ctx, start: date, end: date) -> dict[str, dict[date, float]]:
    rows = ctx.rows(f"""
        SELECT (start_time AT TIME ZONE '{TZ}')::date AS d, sport, count(*) AS n,
               sum(timer_s) / 60.0 AS mins, sum(CASE WHEN sport = 'running' THEN distance_m ELSE 0 END) / 1000.0 AS km,
               sum(CASE WHEN sport = 'running' THEN coalesce(total_ascent, 0) ELSE 0 END) AS hm
        FROM activities WHERE (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?
        GROUP BY 1, 2""", [start, end])
    out: dict[str, dict] = {"time": {}, "km": {}, "hm": {}, "rows": rows}
    for r in rows:
        d = r["d"]
        for key, col in (("time", "mins"), ("km", "km"), ("hm", "hm")):
            out[key][d] = out[key].get(d, 0.0) + float(r[col] or 0)
    return out


def _zone_weeks(ctx, zs: list, start: date, end: date) -> dict[date, dict[str, float]]:
    if not zs:
        return {}
    case = " ".join(f"WHEN r.hr BETWEEN {z.lo} AND {z.hi} THEN '{z.name}'" for z in zs)
    rows = ctx.rows(f"""
        SELECT date_trunc('week', (r.ts AT TIME ZONE '{TZ}'))::date AS wk, CASE {case} END AS z, count(*) AS secs
        FROM records r
        WHERE r.activity_id IN (SELECT id FROM activities WHERE sport = 'running') AND r.hr > 60
          AND r.ts >= CAST(? AS TIMESTAMPTZ) - INTERVAL 1 DAY AND r.ts < CAST(? AS TIMESTAMPTZ) + INTERVAL 2 DAY
          AND (r.ts AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?
        GROUP BY 1, 2""", [start, end, start, end])   # raw-ts window: zone-map pruning before the tz cast
    out: dict[date, dict[str, float]] = {}
    for r in rows:
        if r["z"]:
            out.setdefault(r["wk"], {})[r["z"]] = float(r["secs"])
    return out


def _plangate(ctx, this_monday: date) -> list[dict]:
    out = []
    for m in (this_monday, this_monday + timedelta(weeks=1)):
        y, w, _ = m.isocalendar()
        week = plan.load_week(y, w, ctx.root)
        if week is None:
            continue
        planned = plangate.planned_minutes(week)
        item = {"year": y, "week": w, "plannedRun": planned["run"], "plannedBike": planned["bike"],
                "verdict": None, "checks": [], "baselineRun": None, "capRun": None, "acwr": None,
                "projectedTrimp": None, "chronic": None, "acwrCap": plangate.ACWR_CAP, "current": m == this_monday}
        if ctx.con is not None:
            try:
                g = plangate.evaluate(ctx.con, week, ctx.root)
                item.update(verdict=g.verdict, checks=[{"level": lv, "text": t} for lv, t in g.checks],
                            baselineRun=g.baseline_run, acwr=g.acwr, projectedTrimp=g.projected_trimp, chronic=g.chronic,
                            capRun=g.baseline_run * (1 + plangate.MAX_VOLUME_INCREASE) if g.baseline_run else None)
            except Exception as e:  # noqa: BLE001
                item["checks"] = [{"level": "WARN", "text": f"Plan-Gate nicht berechenbar: {e}"}]
        out.append(item)
    return out


def _progression(ctx, weekly_long: dict[tuple[int, int], dict]) -> dict | None:
    source = context.build_plan(ctx.root)
    md = ctx.read(source)
    seen: set[int] = set()   # the build plan also has a log table with the same W-rows: keep the macro (first) row
    pts = [p for p in context.parse_progression(md) if not (p.week in seen or seen.add(p.week))]
    if not pts:
        return None
    m = re.search(r"(\d{4})", source)
    years = context.week_years([p.week for p in pts], int(m.group(1)) if m else ctx.today.year)
    rows = []
    for p, year in zip(pts, years):
        act = weekly_long.get((year, p.week), {})
        rows.append({"week": p.week, "year": year, "phase": p.phase, "targetMin": p.lr_min, "targetVert": p.vert,
                     "actualMin": act.get("min"), "actualKm": act.get("km"), "actualHm": act.get("hm"),
                     "actualVert": act.get("weekHm"), "past": plan.week_monday(year, p.week) <= ctx.today})
    return {"source": source, "rows": rows}


def view(ctx, sport: str = "all", weeks: str = "", **params) -> dict:
    rkey = params.get("range") or ""           # ?range= (not a named arg: would shadow builtin range)
    if rkey in RANGE_DAYS or not str(weeks).isdigit():
        span = range_days(rkey)
    else:                                      # legacy ?weeks=N
        span = max(1, min(int(weeks), 104)) * 7
    n = weeks_for(span)
    today = ctx.today
    this_monday = monday(today)
    start = this_monday - timedelta(weeks=n - 1)
    pmc_start = today - timedelta(days=span - 1)
    hist_start = min(start - timedelta(days=28), pmc_start - timedelta(days=PMC_WARMUP_DAYS))
    try:
        zl = zones.zones("run", ctx.root)
        hmax = float(zones.hr_max(ctx.root))
    except (OSError, ValueError):   # zones.md missing/broken: no TRIMP, no zone split
        zl, hmax = [], None
    con_ok = ctx.con is not None and hmax is not None

    r = ctx.rows("SELECT median(resting_hr) AS m FROM daily_metrics WHERE day BETWEEN ? AND ? AND resting_hr IS NOT NULL",
                 [today - timedelta(days=30), today])
    rest = float(r[0]["m"]) if r and r[0]["m"] is not None else 55.0

    trimp_rows = load.daily_trimp(ctx.con, hist_start, today, rest, hmax) if con_ok else []
    daily = load.per_day(trimp_rows)
    pmc = load.pmc(load.per_day(trimp_for_sport(trimp_rows, sport)), pmc_start, today, warmup_from=hist_start) \
        if trimp_rows else []
    last = pmc[-1] if pmc else None
    week_ago = pmc[-8] if len(pmc) >= 8 else None
    act = _daily_activity(ctx, hist_start, today)
    zone_wk = _zone_weeks(ctx, zl, start, today)
    episodes = injuries.load(ctx.root)

    # ---- headline
    acute = sum(v for d, v in daily.items() if today - timedelta(days=6) <= d <= today)
    chronic = sum(v for d, v in daily.items() if today - timedelta(days=27) <= d <= today) / 4.0
    acwr = load.acwr(daily, today)
    mono, strain = load.monotony(daily, today)
    headline = {"acwr": acwr, "acute": acute, "chronic": chronic, "monotony": mono, "strain": strain,
                "monotonyHigh": load.MONOTONY_HIGH, "sweet": list(report.ACWR_SWEET), "spike": report.ACWR_SPIKE,
                "restHr": rest, "hrMax": hmax, "state": acwr_state(acwr if trimp_rows else None, chronic)}

    # ---- this week vs usual
    wd = today.weekday()
    week_vs = []
    for key, label, unit, series in (("time", "Trainingszeit · alle Sportarten", "min", act["time"]),
                                     ("trimp", "TRIMP · Last", "", daily),
                                     ("km", "Lauf-Distanz", "km", act["km"]),
                                     ("hm", "Lauf-Höhenmeter", "hm", act["hm"])):
        val = sum(series.get(this_monday + timedelta(days=i), 0.0) for i in range(wd + 1))
        u_full, u_by = usual(series, this_monday, wd)
        week_vs.append({"key": key, "label": label, "unit": unit, "value": val, "usual": u_full, "usualByToday": u_by,
                        "pct": (val / u_by - 1) * 100 if u_by > 0.5 else None})
    sport_now: dict[str, dict] = {}
    for row in act["rows"]:
        k = kind(row["sport"])
        d = row["d"]
        s = sport_now.setdefault(k, {"kind": k, "n": 0, "min": 0.0, "km": 0.0, "usualN": 0.0, "usualMin": 0.0})
        if this_monday <= d <= today:
            s["n"] += int(row["n"])
            s["min"] += float(row["mins"] or 0)
            s["km"] += float(row["km"] or 0)
        elif this_monday - timedelta(weeks=USUAL_WEEKS) <= d < this_monday:
            s["usualN"] += int(row["n"]) / USUAL_WEEKS
            s["usualMin"] += float(row["mins"] or 0) / USUAL_WEEKS
    order = ["run", "bike", "strength", "other"]
    per_sport = sorted(sport_now.values(), key=lambda s: order.index(s["kind"]))

    # ---- weekly history
    weekly: dict[date, dict] = {}
    for d, s, t, _m in trimp_rows:
        w = weekly.setdefault(monday(d), {})
        w[s] = w.get(s, 0.0) + t
    by_kind_min: dict[date, dict[str, float]] = {}
    long_by_week: dict[tuple[int, int], dict] = {}
    for row in act["rows"]:
        k = kind(row["sport"])
        w = by_kind_min.setdefault(monday(row["d"]), {})
        w[k] = w.get(k, 0.0) + float(row["mins"] or 0)
    for row in ctx.rows(f"""
        SELECT (start_time AT TIME ZONE '{TZ}')::date AS d, timer_s / 60.0 AS mins, distance_m / 1000.0 AS km,
               coalesce(total_ascent, 0) AS hm
        FROM activities WHERE sport = 'running' AND (start_time AT TIME ZONE '{TZ}')::date >= ?""",
                        [min(hist_start, date(today.year - 1, 1, 1))]):
        y, wk, _ = row["d"].isocalendar()
        cur = long_by_week.setdefault((y, wk), {"min": 0.0, "km": 0.0, "hm": 0.0, "weekHm": 0.0})
        cur["weekHm"] += float(row["hm"])
        if float(row["mins"] or 0) > cur["min"]:
            cur.update(min=round(float(row["mins"])), km=round(float(row["km"] or 0), 1), hm=float(row["hm"]))

    hist = []
    wk = start
    while wk <= today:
        t = weekly.get(wk, {})
        end = min(wk + timedelta(days=6), today)
        m_, st = load.monotony(daily, end)
        days = [wk + timedelta(days=i) for i in range(7)]
        km = sum(act["km"].get(d, 0.0) for d in days)
        why = []
        if t.get("run", 0) < 1:
            why = [i.title for i in injuries.explaining(episodes, wk, wk + timedelta(days=6))]
        y, w, _ = wk.isocalendar()
        lw = long_by_week.get((y, w), {})
        zs = zone_wk.get(wk, {})
        hist.append({"monday": wk, "week": w, "year": y, "current": wk == this_monday,
                     "trimp": {k: round(t.get(k, 0.0), 1) for k in ("run", "bike", "other")},
                     "minutes": {k: round(by_kind_min.get(wk, {}).get(k, 0.0), 1) for k in order},
                     "km": round(km, 1), "hm": round(sum(act["hm"].get(d, 0.0) for d in days)),
                     "longRunMin": lw.get("min"), "monotony": m_, "strain": st,
                     "acwr": load.acwr(daily, end) if trimp_rows else None,
                     "zones": {z: round(s) for z, s in zs.items()}, "polar": polarisation(zs),
                     "noRun": t.get("run", 0) < 1, "injuries": why})
        wk += timedelta(weeks=1)

    # polarisation over the whole range + last 4 weeks
    def _sum_zones(ws: list[dict]) -> dict[str, float]:
        acc: dict[str, float] = {}
        for h in ws:
            for z, s in h["zones"].items():
                acc[z] = acc.get(z, 0) + s
        return acc

    zone_names = [z.name for z in zl]
    return {
        "today": today, "weeks": n,
        "range": {"key": rkey if rkey in RANGE_DAYS else None, "days": span, "start": pmc_start, "end": today},
        "sport": sport if sport in SPORT_TRIMP else "all",
        "pmc": pmc,
        "fitness": {"ctl": last["ctl"] if last else None, "atl": last["atl"] if last else None,
                    "form": round(last["ctl"] - last["atl"], 1) if last else None,
                    "ctlDelta7": round(last["ctl"] - week_ago["ctl"], 1) if last and week_ago else None},
        "headline": headline,
        "weekVsUsual": {"days": wd + 1, "usualWeeks": USUAL_WEEKS, "metrics": week_vs, "perSport": per_sport},
        "history": hist,
        "zones": [{"name": z.name, "label": z.label, "lo": z.lo, "hi": z.hi} for z in zl],
        "zoneNames": zone_names,
        "polarisation": {"range": polarisation(_sum_zones(hist)), "last4": polarisation(_sum_zones(hist[-4:])),
                         "targetEasy": POLAR_TARGET_EASY,
                         "bands": {b: list(zs) for b, zs in BANDS.items()}},
        "plangate": _plangate(ctx, this_monday),
        "progression": _progression(ctx, long_by_week),
        "activeInjuries": [i.title for i in injuries.explaining(episodes, today, today)],
    }
