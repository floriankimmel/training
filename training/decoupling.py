"""Aerobe Entkopplung (GLOSSARY.md, Pa:HR drift) for runs >= MIN_MINUTES.

Per run, from 1 Hz `records`:
  drop the first WARMUP_S seconds and samples below MIN_SPEED (standing/walking) or without HR,
  split the rest into two halves by sample count,
  EF per half = mean speed / mean HR,
  Entkopplung % = (EF first half - EF second half) / EF first half × 100.
< GOOD_PCT = aerobic base holds the pace · GOOD_PCT..HIGH_PCT = borderline · >= HIGH_PCT = drift
(base too short for this duration, heat, dehydration or under-fuelling).
Hilly runs distort it (speed follows terrain) → `flat` marks runs under pace.FLAT_HM_PER_KM.

Usage:  db/.venv/bin/python -m training decoupling [--date YYYY-MM-DD | --days N]
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, timedelta

import duckdb

from .pace import FLAT_HM_PER_KM, MIN_SPEED, TZ
from .repo import DB

MIN_MINUTES = 60
WARMUP_S = 600
GOOD_PCT = 5.0
HIGH_PCT = 8.0


@dataclass(frozen=True)
class Decoupling:
    activity_id: int
    day: str
    minutes: float
    flat: bool
    ef1: float
    ef2: float
    pct: float

    @property
    def verdict(self) -> str:
        if self.pct < GOOD_PCT:
            return "gekoppelt"
        return "grenzwertig" if self.pct < HIGH_PCT else "Drift"


def pa_hr(samples: list[tuple[float, float]], warmup_s: int = WARMUP_S) -> tuple[float, float, float] | None:
    """(EF first half, EF second half, Entkopplung %) from 1 Hz (hr, speed) samples; None if too few."""
    s = [(h, v) for h, v in samples[warmup_s:] if h and v and h > 0 and v > MIN_SPEED]
    if len(s) < 600:
        return None
    half = len(s) // 2

    def ef(part: list[tuple[float, float]]) -> float:
        return (sum(v for _, v in part) / len(part)) / (sum(h for h, _ in part) / len(part))

    ef1, ef2 = ef(s[:half]), ef(s[half:])
    return ef1, ef2, (ef1 - ef2) / ef1 * 100


def runs(con: duckdb.DuckDBPyConnection, since: date, until: date,
         min_minutes: int = MIN_MINUTES) -> list[Decoupling]:
    """Entkopplung for every run of at least `min_minutes` timer time between the local days, oldest first."""
    acts = con.execute(f"""
        SELECT id, (start_time AT TIME ZONE '{TZ}')::date, timer_s / 60.0,
               coalesce(total_ascent, 0) / nullif(distance_m / 1000, 0) < ?
        FROM activities
        WHERE sport = 'running' AND timer_s >= ? * 60
          AND (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?
        ORDER BY start_time""", [FLAT_HM_PER_KM, min_minutes, since, until]).fetchall()
    if not acts:
        return []
    # One batched read instead of one query per run; raw-ts window lets DuckDB prune `records` by zone maps.
    by_act: dict[int, list[tuple[float, float]]] = {}
    # int-cast inline id list: a Python-list parameter makes DuckDB retry a failing numpy import per element.
    id_list = ",".join(str(int(a[0])) for a in acts)
    for aid, hr, speed in con.execute(f"""
            SELECT activity_id, hr, speed FROM records
            WHERE activity_id IN ({id_list})
              AND ts >= CAST(? AS TIMESTAMPTZ) - INTERVAL 2 DAY AND ts < CAST(? AS TIMESTAMPTZ) + INTERVAL 3 DAY
            ORDER BY activity_id, ts""", [since, until]).fetchall():
        by_act.setdefault(aid, []).append((hr, speed))
    out = []
    for aid, d, mins, flat in acts:
        r = pa_hr(by_act.get(aid, []))
        if r:
            out.append(Decoupling(int(aid), d.isoformat(), float(mins), flat is not False, *r))
    return out


def describe(d: Decoupling) -> str:
    terrain = "flach" if d.flat else "hügelig → nur grob"
    return (f"{d.day} {d.minutes:.0f}min ({terrain}): Entkopplung {d.pct:+.1f}% — {d.verdict} "
            f"(EF {d.ef1 * 60:.2f} → {d.ef2 * 60:.2f} m/min per bpm)")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training decoupling")
    ap.add_argument("--date", help="only runs on this local day (YYYY-MM-DD)")
    ap.add_argument("--days", type=int, default=28, help="look back N days (default 28)")
    a = ap.parse_args(argv)
    con = duckdb.connect(str(DB), read_only=True)
    if a.date:
        since = until = date.fromisoformat(a.date)
    else:
        until = date.today()
        since = until - timedelta(days=a.days)
    out = runs(con, since, until)
    if not out:
        print(f"no runs >= {MIN_MINUTES}min between {since} and {until}")
    for d in out:
        print(describe(d))
    print(f"Pa:HR < {GOOD_PCT:.0f}% gekoppelt · {GOOD_PCT:.0f}–{HIGH_PCT:.0f}% grenzwertig · "
          f">= {HIGH_PCT:.0f}% Drift (Basis/Hitze/Flüssigkeit/Fueling). First {WARMUP_S // 60}min excluded.")
    return 0
