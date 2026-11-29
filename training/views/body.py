"""Körper & Ernährung screen: Körpergewicht-Trend (training.weight) + nutrition_daily + fueling.md.

nutrition_daily is keyed by the day eaten; a day without a row is NOT logged (never 0). Activity kcal
come from activities.calories per local day. "Intake − activity" ignores the basal rate, so it is a
relative signal, not an energy balance. Protein/carb references per kg are general sports-nutrition
guidelines (no repo source), marked as such in the payload.
"""
from __future__ import annotations

import re
import statistics
from datetime import date, timedelta

from .. import decoupling, weight
from .recovery import parse_range

NUTRITION_DAYS = 28
LONG_RUN_MIN = decoupling.MIN_MINUTES   # runs >= 60 min count as long for fueling
# General guidelines (ISSN / ACSM position stands), not from the repo — shown as "Richtwert".
PROTEIN_REF = (1.4, 2.0)     # g/kg/day, endurance athletes
CARBS_REF = (5.0, 7.0)       # g/kg/day, moderate training ~1 h/day
PARTIAL_FRAC = 0.5           # logged kcal < 50 % of the median logged day = probably incomplete


# ---------- pure helpers ----------

def linear_slope(points: list[tuple[float, float]]) -> float | None:
    """Least-squares slope dy/dx; None for < 3 points or no x spread."""
    if len(points) < 3:
        return None
    mx = statistics.fmean(p[0] for p in points)
    my = statistics.fmean(p[1] for p in points)
    den = sum((x - mx) ** 2 for x, _ in points)
    if den == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in points) / den


def md_table(md: str, heading: str) -> list[list[str]]:
    """Body rows of the first markdown table under `## heading` (header + separator skipped)."""
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", md, re.M | re.S)
    if not m:
        return []
    rows = [ln.strip() for ln in m.group(1).splitlines() if ln.strip().startswith("|")]
    out = []
    for ln in rows[2:]:
        cells = [c.strip().replace("**", "") for c in ln.strip("|").split("|")]
        out.append(cells)
    return out


def fueling(md: str) -> dict:
    """Targets (g/h per session type) + dosing from fueling.md; empty lists when the format changes."""
    targets = []
    for cells in md_table(md, "Targets (carbs per hour)"):
        if len(cells) >= 2:
            g = re.search(r"(\d+)\s*g/h", cells[1])
            targets.append({"session": cells[0], "target": cells[1], "gph": int(g.group(1)) if g else None,
                            "note": cells[2] if len(cells) > 2 else ""})
    dosing = [{"target": c[0], "powder": c[1], "note": c[2] if len(c) > 2 else ""}
              for c in md_table(md, "Dosing (powder to hit carb target)") if len(c) >= 2]
    product = re.search(r"^- \*\*(.+?)\*\*", md, re.M)
    updated = re.search(r"\*\*Last updated\*\*:\s*(\S+)", md)
    return {"targets": targets, "dosing": dosing, "product": product.group(1) if product else None,
            "updated": updated.group(1) if updated else None}


def long_run_gph(targets: list[dict]) -> int | None:
    for t in targets:
        if "long" in t["session"].lower() and t["gph"]:
            return t["gph"]
    return None


def athlete_profile(md: str) -> dict:
    """Basics bullets from athlete.md (`- **Key**: value`, first sentence only) + primary goal."""
    def section(name: str) -> str:
        m = re.search(rf"^##\s+{name}\s*$(.*?)(?=^##\s|\Z)", md, re.M | re.S)
        return m.group(1) if m else ""
    items = []
    for key, val in re.findall(r"^- \*\*(.+?)\*\*:\s*(.+)$", section("Basics"), re.M):
        if key.lower() == "name":
            continue
        first = re.split(r"(?<=[.!])\s", val.replace("**", ""))[0].rstrip(".")
        items.append({"key": key, "value": first})
    goal = re.search(r"^- \*\*Primary[^*]*\*\*:\s*(.+)$", section("Goals"), re.M)
    updated = re.search(r"\*\*Last updated\*\*:\s*(\S+)", md)
    return {"items": items, "goal": re.split(r"(?<=\.)\s", goal.group(1).replace("**", ""))[0] if goal else None,
            "updated": updated.group(1) if updated else None}


# ---------- view ----------

def _weight(ctx, d: date, start: date) -> dict | None:
    if ctx.con is None:
        return None
    try:
        t = weight.trend(ctx.con, d)
        pts = weight.series(ctx.con, start, d)
    except Exception:  # noqa: BLE001
        return None
    series = []
    for p in pts:
        day = date.fromisoformat(p["day"])
        series.append({**p, "avg7": weight.trend(ctx.con, day).avg_7d})
    xy = [((date.fromisoformat(p["day"]) - start).days, p["kg"]) for p in pts]
    slope = linear_slope(xy)
    trend_line = None
    if slope is not None:
        mx, my = statistics.fmean(x for x, _ in xy), statistics.fmean(y for _, y in xy)
        x0, x1 = xy[0][0], xy[-1][0]
        trend_line = [{"day": pts[0]["day"], "kg": my + slope * (x0 - mx)},
                      {"day": pts[-1]["day"], "kg": my + slope * (x1 - mx)}]
    return {**t.to_dict(), "series": series, "trendLine": trend_line,
            "slopePerWeek": None if slope is None else slope * 7,
            "first": pts[0] if pts else None, "n": len(pts)}


def view(ctx, **params) -> dict:
    rng = parse_range(params.get("range"))
    latest = ctx.rows("SELECT max(day) AS d FROM daily_metrics")
    d = (latest[0]["d"] if latest and latest[0]["d"] else None) or ctx.today
    start = d - timedelta(days=rng - 1)
    fuel = fueling(ctx.read("fueling.md"))
    out = {"day": d.isoformat(), "range": rng, "dbOk": ctx.con is not None,
           "weight": _weight(ctx, d, start), "fueling": fuel, "profile": athlete_profile(ctx.read("athlete.md")),
           "refs": {"proteinGkg": list(PROTEIN_REF), "carbsGkg": list(CARBS_REF), "longRunMin": LONG_RUN_MIN},
           "nutrition": None}
    if ctx.con is None:
        return out

    n_start = min(start, ctx.today - timedelta(days=NUTRITION_DAYS - 1))
    end = max(d, ctx.today)
    nut = {r["date"]: r for r in ctx.rows(
        "SELECT * FROM nutrition_daily WHERE date BETWEEN ? AND ? ORDER BY date", [n_start, end])}
    act = {r["d"]: r for r in ctx.rows("""
        SELECT start_time::date d, sum(calories) kcal,
               sum(CASE WHEN sport = 'running' THEN timer_s END) / 60.0 run_min,
               max(CASE WHEN sport = 'running' THEN timer_s END) / 60.0 longest_run
        FROM activities WHERE start_time::date BETWEEN ? AND ? GROUP BY 1""", [n_start, end])}
    weigh = ctx.rows("SELECT day, body_mass_kg kg FROM daily_metrics WHERE body_mass_kg IS NOT NULL "
                     "AND day <= ? ORDER BY day", [end])

    def kg_on(x: date) -> float | None:
        best = None
        for w in weigh:
            if w["day"] <= x:
                best = w["kg"]
        return best

    days = []
    x = n_start
    while x <= end:
        r, a = nut.get(x), act.get(x)
        kg = kg_on(x)
        f = (lambda k: None if r is None or r.get(k) is None else float(r[k]))  # noqa: E731
        longest = float(a["longest_run"]) if a and a["longest_run"] else None
        days.append({
            "day": x.isoformat(), "logged": r is not None,
            "kcal": f("kcal"), "protein": f("protein_g"), "carbs": f("carbs_g"), "fat": f("fat_g"),
            "fiber": f("fiber_g"), "sugar": f("sugar_g"), "water": f("water_ml"),
            "kg": kg,
            "proteinPerKg": None if f("protein_g") is None or not kg else f("protein_g") / kg,
            "carbsPerKg": None if f("carbs_g") is None or not kg else f("carbs_g") / kg,
            "activityKcal": float(a["kcal"]) if a and a["kcal"] is not None else 0.0,
            "runMin": float(a["run_min"]) if a and a["run_min"] else 0.0,
            "longRun": bool(longest and longest >= LONG_RUN_MIN), "longestRun": longest,
        })
        x += timedelta(days=1)

    kcals = [p["kcal"] for p in days if p["kcal"] is not None]
    med = statistics.median(kcals) if len(kcals) >= 3 else None
    for p in days:  # a logged day far below the usual intake was most likely logged incompletely
        p["partial"] = bool(med and p["kcal"] is not None and p["kcal"] < PARTIAL_FRAC * med)
    window = [p for p in days if p["day"] > (ctx.today - timedelta(days=NUTRITION_DAYS)).isoformat()
              and p["day"] <= ctx.today.isoformat()]
    logged = [p for p in window if p["logged"]]
    complete = [p for p in logged if not p["partial"]]   # averages skip incomplete days
    avg = lambda k, rows=complete: (statistics.fmean(v) if (v := [p[k] for p in rows if p[k] is not None]) else None)  # noqa: E731
    first_logged = next((p["day"] for p in days if p["logged"]), None)
    gph = long_run_gph(fuel["targets"])
    long_runs = [{"day": p["day"], "minutes": p["longestRun"], "logged": p["logged"], "carbs": p["carbs"],
                  "carbsPerKg": p["carbsPerKg"],
                  "sessionTargetG": None if gph is None else round(gph * p["longestRun"] / 60)}
                 for p in days if p["longRun"] and p["day"] >= start.isoformat()][-12:]
    columns = [k for k in ("kcal", "protein", "carbs", "fat", "fiber", "sugar", "water")
               if any(p[k] is not None for p in days)]
    out["nutrition"] = {
        "days": days, "firstLogged": first_logged, "columns": columns,
        "windowDays": len(window), "loggedDays": len(logged),
        "partialDays": sum(1 for p in logged if p["partial"]),
        "avg": {k: avg(k) for k in ("kcal", "protein", "carbs", "fat", "fiber", "sugar", "water",
                                    "proteinPerKg", "carbsPerKg", "activityKcal")},
        "macroPct": _macro_pct(avg("protein"), avg("carbs"), avg("fat")),
        "longRuns": long_runs, "longRunGph": gph,
    }
    return out


def _macro_pct(p: float | None, c: float | None, f: float | None) -> dict | None:
    """Energy share per macro (4/4/9 kcal per g)."""
    if None in (p, c, f):
        return None
    tot = p * 4 + c * 4 + f * 9
    return None if not tot else {"protein": p * 4 / tot, "carbs": c * 4 / tot, "fat": f * 9 / tot}
