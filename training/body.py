"""Nutrition verdicts for `training report`, from nutrition_daily (Vita Fit). Thresholds: [body] in rules.toml.

A day without a row was not logged, it never counts as 0. No row in the last 7 days = no output at all.
Weight itself: training.weight.
"""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean

import duckdb

from .config import TZ


def lines(con: duckdb.DuckDBPyConnection, asof: date, cfg: dict) -> list[str]:
    since = asof - timedelta(days=6)
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'nutrition_daily'").fetchone()[0]:
        return []
    rows = con.execute("SELECT date, kcal, protein_g, carbs_g FROM nutrition_daily WHERE date BETWEEN ? AND ? ORDER BY date",
                       [since, asof]).fetchall()
    if not rows:
        return []
    head = f"Ernährung 7d ({len(rows)}/7 Tage geloggt): "
    kg = con.execute("SELECT arg_max(body_mass_kg, day) FROM daily_metrics WHERE body_mass_kg IS NOT NULL AND day <= ?",
                     [asof]).fetchone()[0]
    if not kg:
        return [head + "kein Gewicht, kein Urteil"]
    if len(rows) < cfg["min_logged_days"]:
        out = [head + f"zu wenig für ein Urteil (ab {cfg['min_logged_days']})"]
    else:
        burned = dict(con.execute(f"""SELECT (start_time AT TIME ZONE '{TZ}')::date, sum(calories) FROM activities
            WHERE (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ? GROUP BY 1""", [since, asof]).fetchall())
        kcal = [k - (burned.get(d) or 0) - cfg["basal_kcal_per_kg"] * kg for d, k, _, _ in rows if k is not None]
        protein = [p / kg for _, _, p, _ in rows if p is not None]
        parts, warn = [], []
        if kcal:
            parts.append(f"Bilanz {mean(kcal):+.0f} kcal/Tag (Grundumsatz geschätzt)")
            if mean(kcal) < -cfg["deficit_kcal"]:
                warn.append(f"⚠ Defizit über {cfg['deficit_kcal']} kcal/Tag: Under-fueling-Risiko, kein Umfangssprung")
        if protein:
            parts.append(f"Protein {mean(protein):.1f} g/kg")
            if mean(protein) < cfg["protein_g_per_kg"]:
                warn.append(f"⚠ Protein unter {cfg['protein_g_per_kg']} g/kg")
        out = [head + " | ".join(parts), *warn]
    by_day = {d: c for d, _, _, c in rows}
    for (d,) in con.execute(f"""SELECT DISTINCT (start_time AT TIME ZONE '{TZ}')::date FROM activities
            WHERE sport = 'running' AND timer_s >= ? * 60 AND (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?
            ORDER BY 1""", [cfg["long_run_min"], since, asof]).fetchall():
        c = by_day.get(d - timedelta(days=1))
        if c is not None:
            low = c / kg < cfg["carbs_g_per_kg"]
            out.append(f"{'⚠ ' if low else ''}Carbs am Tag vor dem langen Lauf {d}: {c / kg:.1f} g/kg (Ziel ab {cfg['carbs_g_per_kg']})")
    return out
