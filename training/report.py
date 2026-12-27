#!/usr/bin/env python3
"""Load + readiness + outcome report from db/training.duckdb (read-only).

Usage:  db/.venv/bin/python -m training report [--weeks N] [--asof YYYY-MM-DD]

Sections:
  1. Weekly load  — HR-based TRIMP (Banister) per week/sport, ramp vs. 4-wk avg, ACWR,
                    Foster Monotonie/Strain per week (7 days to Sun or asof) + rolling 7d (training.load)
     weeks without runs name the injuries.md episode that explains them
  2. Readiness    — training.readiness gate (GLOSSARY: Readiness, Recovery-Flag) + training.weight trend
                    + nutrition verdicts when logged (training.body)
                    + Feldtest-Gate (training.feldtest) in the 2 weeks before the planned test
  3. Outcome      — run pace at fixed HR on flat runs (fitness signal, terrain-robust)
  4. Entkopplung  — Pa:HR drift per run >= 60 min in the last DECOUPLING_DAYS (training.decoupling)
  5. Gate-Pfad    — last long run, gap to each upcoming gate, LR + vert Soll vs. Ist per week (training.gatepath)

TRIMP assumes 1 Hz records (HealthFit). hrMax + zones from zones.md (training.zones);\noutcome uses training.pace (GLOSSARY: Pace in Zone). resting HR = 30d median from daily_metrics.
"""
import argparse
from datetime import date, timedelta

import duckdb

from . import body, decoupling, feldtest, gatepath, injuries, load, pace, plan, plangate, readiness, rules, weight, zones
from .repo import DB

ACWR_SWEET = (0.8, 1.3)   # sweet spot (GLOSSARY: ACWR)
ACWR_SPIKE = 1.5          # above = load spike
RAMP_HIGH = 40            # % over the average of the 4 weeks before
DECOUPLING_DAYS = 28      # look-back for section 4


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training report")
    ap.add_argument("--weeks", type=int, default=8)
    ap.add_argument("--asof", default=date.today().isoformat())
    a = ap.parse_args(argv)
    asof = date.fromisoformat(a.asof)
    con = duckdb.connect(str(DB), read_only=True)
    hmax = float(zones.hr_max())

    rest = con.execute(
        "SELECT median(resting_hr) FROM daily_metrics WHERE day BETWEEN ? AND ? AND resting_hr IS NOT NULL",
        [asof - timedelta(days=30), asof],
    ).fetchone()[0] or 55.0

    # ---- 1. weekly load -------------------------------------------------
    start = plan.monday_of(asof) - timedelta(weeks=a.weeks - 1)
    rows = load.daily_trimp(con, start - timedelta(days=28), asof, rest, hmax)
    daily = load.per_day(rows)
    weekly: dict[date, dict[str, list[float]]] = {}
    for d, s, trimp, mins in rows:
        wk = plan.monday_of(d)
        w = weekly.setdefault(wk, {}).setdefault(s, [0.0, 0.0])
        w[0] += trimp
        w[1] += mins

    print(f"== 1. Load (TRIMP, hrMax {hmax:.0f}, rest {rest:.0f}) — week of Mon ==")
    print(f"{'week':<11}{'TRIMP':>7}{'run':>7}{'bike':>7}{'other':>7}{'min':>6}{'mono':>6}{'strain':>8}")
    totals = []
    episodes = injuries.load()
    wk = start
    while wk <= asof:
        ws = weekly.get(wk, {})
        t = sum(v[0] for v in ws.values())
        totals.append(t)
        mins = sum(v[1] for v in ws.values())
        g = lambda k: ws.get(k, [0, 0])[0]  # noqa: E731
        note = ""
        if g("run") < 1:
            why = injuries.explaining(episodes, wk, wk + timedelta(days=6))
            note = "  ← kein Lauf: " + ("; ".join(i.title for i in why) if why else "kein Grund in injuries.md")
        mono, strain = load.monotony(daily, min(wk + timedelta(days=6), asof))
        ms = f"{mono:6.1f}{strain:8.0f}" if mono is not None else f"{'–':>6}{'–':>8}"
        print(f"{wk.isoformat():<11}{t:7.0f}{g('run'):7.0f}{g('bike'):7.0f}{g('other'):7.0f}{mins:6.0f}{ms}{note}")
        wk += timedelta(weeks=1)

    acute = sum(v for d, v in daily.items() if asof - timedelta(days=6) <= d <= asof)
    chronic = sum(v for d, v in daily.items() if asof - timedelta(days=27) <= d <= asof) / 4.0
    acwr = load.acwr(daily, asof)
    prev4 = totals[-5:-1]
    ramp = (totals[-1] / (sum(prev4) / len(prev4)) - 1) * 100 if prev4 and sum(prev4) > 5 else None
    print(f"\nAcute 7d {acute:.0f} | chronic 28d/wk {chronic:.0f} | ACWR "
          f"{'n/a' if acwr is None else f'{acwr:.2f}'} | this wk vs prev-4 avg "
          f"{'n/a' if ramp is None else f'{ramp:+.0f}%'}  (sweet spot ACWR {ACWR_SWEET[0]}–{ACWR_SWEET[1]}; >{ACWR_SPIKE} = spike)")
    if chronic >= plangate.CHRONIC_LOW:     # below, both are inflated: see the rebuild line
        if ramp is not None and ramp > RAMP_HIGH:
            print(f"⚠ Wochenlast {ramp:+.0f}% über dem 4-Wochen-Schnitt (Grenze +{RAMP_HIGH}%) → nächste Woche dämpfen.")
        if acwr is not None and acwr > ACWR_SPIKE:
            print(f"⚠ ACWR {acwr:.2f} > {ACWR_SPIKE} → nächste Woche dämpfen.")
    mono, strain = load.monotony(daily, asof)
    if mono is not None:
        print(f"Monotonie 7d {mono:.2f} | Strain {strain:.0f}  (Foster: mean/SD daily TRIMP, rest = 0; "
              f">{load.MONOTONY_HIGH:.1f} = all days alike → easy days too hard or no rest day)")
        if mono > load.MONOTONY_HIGH:
            print("⚠ Monotonie high → make easy days easier (strict Z1) or add a real rest day.")
    if chronic < plangate.CHRONIC_LOW:
        print("⚠ chronic load low (rebuild after break) → ACWR inflated; judge ramp by absolute weekly TRIMP, cap +30%/wk.")

    # ---- 2. readiness ---------------------------------------------------
    print("\n== 2. Readiness gate ==")
    day = con.execute("SELECT max(day) FROM daily_metrics WHERE day <= ?", [asof]).fetchone()[0]
    if day is None:
        print("no daily_metrics -> ask athlete / use subjective feedback")
    else:
        g = readiness.judge(con, day)
        r = lambda v: None if v is None else round(v)  # noqa: E731
        print(f"latest metrics day {day} | HRV 3d {r(g.hrv_3d)} (base {r(g.hrv_base)}, "
              f"z={None if g.hrv_z is None else round(g.hrv_z, 1)}) | RHR 7d {r(g.rhr_7d)} (base {r(g.rhr_base)}) | "
              f"sleep 7d {r(g.sleep_7d)} vs 30d {r(g.sleep_30d)}")
        print(f"VERDICT: {g.verdict}" + (f" — {'; '.join(g.reasons)}" if g.reasons else "")
              + "   (AMBER: no new hard session, cap at aerobic · RED: easy/rest, no quality)")
        for n in g.notes:
            print(f"⚠ {n}")
        print(weight.describe(weight.trend(con, day)))
        for line in body.lines(con, asof, rules.load()["body"]):
            print(line)
        if (asof - day).days > 2:
            print(f"⚠ metrics stale ({(asof - day).days}d old) — run db/import_metrics.py")
    if ft := feldtest.gate(con, asof):
        print(ft.describe())

    # ---- 3. outcome -----------------------------------------------------
    z = pace.AEROBIC_ZONE
    lo, hi = zones.band(z)
    print(f"\n== 3. Outcome: Aerobe Effizienz = Pace in Zone {z} ({lo}–{hi}), flat runs, 4-wk blocks ==")
    out = pace.pace_in_zone(con, z, bucket="block28", asof=asof,
                            since=asof - timedelta(days=28 * 6), min_secs=300)
    if not out:
        print("no qualifying flat run data in last 6 blocks")
    for p in reversed(out):
        print(f"  {p.period.replace('..', ' → ')}: {pace.fmt(p.pace)} /km  ({p.secs} s, {p.runs} runs)"
              + ("  ⚠ <3 runs, noisy" if p.runs < 3 else ""))
    print(gate_line(con, asof))
    print("Faster pace at same HR = fitness up; slower = fatigue/detraining/illness. Compare blocks, not single runs.")

    # ---- 4. aerobic decoupling ------------------------------------------
    print(f"\n== 4. Aerobe Entkopplung (Pa:HR), runs >= {decoupling.MIN_MINUTES} min, last {DECOUPLING_DAYS}d ==")
    for line in decoupling_lines(con, asof):
        print(line)

    # ---- 5. gate path ---------------------------------------------------
    if path := gatepath.lines(con, asof):
        print("\n== 5. Gate-Pfad (Build-Plan: Soll vs. Ist, hm = Untergrenze) ==")
        for line in path:
            print(line)
    return 0


def gate_line(con: duckdb.DuckDBPyConnection, asof: date) -> str:
    """Section 3: Aerobe Effizienz of the current block from runs >= pace.GATE_MIN_MINUTES, the value for goal gates."""
    head = f"  Gate-Wert (nur Läufe >= {pace.GATE_MIN_MINUTES} min, aktueller Block): "
    pts = pace.pace_in_zone(con, pace.AEROBIC_ZONE, bucket="block28", asof=asof, since=asof - timedelta(days=27),
                            min_secs=300, min_minutes=pace.GATE_MIN_MINUTES)
    if not pts:
        return head + "keine passenden Läufe"
    p = pts[-1]
    return head + f"{pace.fmt(p.pace)} /km  ({p.secs} s, {p.runs} runs)" + ("  ⚠ <3 runs, noisy" if p.runs < 3 else "")


def decoupling_lines(con: duckdb.DuckDBPyConnection, asof: date, days: int = DECOUPLING_DAYS) -> list[str]:
    """Section 4: one training.decoupling.describe line per long run up to `asof`, plus the legend."""
    out = [f"  {decoupling.describe(d)}" for d in decoupling.runs(con, asof - timedelta(days=days), asof)]
    if not out:
        out = [f"  no runs >= {decoupling.MIN_MINUTES} min in last {days}d"]
    out.append(f"Pa:HR < {decoupling.GOOD_PCT:.0f}% gekoppelt · {decoupling.GOOD_PCT:.0f}–{decoupling.HIGH_PCT:.0f}% "
               f"grenzwertig · >= {decoupling.HIGH_PCT:.0f}% Drift. Hilly runs only rough; trend over weeks, not one run.")
    return out
