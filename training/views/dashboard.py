"""Dashboard (home board): today's call + PMC + recovery/body series over the global ?range=.

Composes existing views/modules; adds no new rules except the PMC wiring (training/load.py pmc).
"""
from __future__ import annotations

from datetime import date, timedelta

from .. import load, zones
from ..view import range_days
from . import today as today_view

PMC_WARMUP_DAYS = 120   # history fed into the EWMA before the shown window so CTL is settled


def resting_hr(ctx, day: date) -> float:
    r = ctx.rows("SELECT median(resting_hr) AS m FROM daily_metrics WHERE day BETWEEN ? AND ? AND resting_hr IS NOT NULL",
                 [day - timedelta(days=30), day])
    return float(r[0]["m"]) if r and r[0]["m"] is not None else 55.0


def pmc_series(ctx, start: date, end: date) -> list[dict]:
    """PMC rows for [start, end]; [] without DB."""
    if ctx.con is None:
        return []
    warm = start - timedelta(days=PMC_WARMUP_DAYS)
    rows = load.daily_trimp(ctx.con, warm, end, resting_hr(ctx, end), float(zones.hr_max(ctx.root)))
    return load.pmc(load.per_day(rows), start, end, warmup_from=warm)


def daily_series(ctx, start: date, end: date) -> list[dict]:
    """One row per day: recovery metrics, weight, nutrition kcal (None = not logged)."""
    rows = ctx.rows("""
        WITH d AS (SELECT range::date AS day FROM range(?::DATE, ?::DATE + 1, INTERVAL 1 DAY))
        SELECT d.day, m.hrv_night_avg AS hrv, m.resting_hr AS rhr,
               CASE WHEN m.sleep_min > 60 THEN m.sleep_min END AS sleep, m.body_mass_kg AS kg,
               n.kcal, n.protein_g AS protein
        FROM d LEFT JOIN daily_metrics m ON m.day = d.day LEFT JOIN nutrition_daily n ON n.date = d.day
        ORDER BY d.day""", [start, end])
    for r in rows:
        r["day"] = r["day"].isoformat()
    return rows


def readiness_days(ctx, start: date, end: date) -> dict[str, str | None]:
    """Frozen verdict per day (daily_readiness) — cheap; today is judged live in today.view."""
    return {r["day"].isoformat(): r["verdict"] for r in
            ctx.rows("SELECT day, verdict FROM daily_readiness WHERE day BETWEEN ? AND ?", [start, end])}


def view(ctx, range: str = "", **_params) -> dict:  # noqa: A002 — URL param name
    end = ctx.today
    days = range_days(range)
    start = end - timedelta(days=days - 1)
    t = today_view.view(ctx)
    pmc = pmc_series(ctx, start, end)
    last = pmc[-1] if pmc else None
    week_ago = pmc[-8] if len(pmc) >= 8 else None
    return {
        **t,
        "range": {"key": range or "90d", "days": days, "start": start.isoformat(), "end": end.isoformat()},
        "pmc": pmc,
        "fitness": {
            "ctl": last["ctl"] if last else None, "atl": last["atl"] if last else None,
            "form": round(last["ctl"] - last["atl"], 1) if last else None,
            "ctlDelta7": round(last["ctl"] - week_ago["ctl"], 1) if last and week_ago else None,
        },
        "series": daily_series(ctx, start, end),
        "verdicts": readiness_days(ctx, start, end),
    }
