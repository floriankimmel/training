"""Header/sidebar data shared by every screen: data freshness, nav badges."""
from __future__ import annotations


def view(ctx, **_params) -> dict:
    last = ctx.rows("SELECT max(start_time) AS t FROM activities")
    metrics = ctx.rows("SELECT max(day) AS d FROM daily_metrics")
    return {
        "lastActivity": last[0]["t"] if last else None,
        "lastMetricsDay": metrics[0]["d"] if metrics else None,
        "dbOk": ctx.con is not None,
        "today": ctx.today,
    }
