"""`training race …` — race-prediction skill helpers (course profile, pacing, template lint).

  training race profile <gpx> [--conservative M:SS --ambitious M:SS]
  training race profile --distance KM --gain HM [--conservative M:SS --ambitious M:SS]
  training race profile … --auto   flat paces from Pace in Zone (DuckDB) by the fixed rule below
      Course profile (missing GPX elevation filled from terrain data) as template-ready
      markdown: Eckdaten rows, ## Streckenprofil, and with flat paces ## Prognose + ## Pacing-Plan
      (HF-Deckel left as TODO — the skill fills it, the lint rejects TODO). Terrain-aware per
      section: Taktik pre-filled with the effort from the steepest 200 m (power-hike, hold effort,
      brake downhill); Zone from the scenario zones by section type with --auto (TODO otherwise).
      Races > 90 min also get the ## Verpflegung table: g KH per section at --carbs g/h
      (default 60, athlete/fueling.md), timed on the conservative splits.
      With a stored CS/D′ fit (`training race cs`): ## D′-Bilanz (Auszug) per section and both
      scenarios, climbs where holding flat pace burns >= 50 % of D′ get the flag in Taktik.
  training race cs [--days N]      Critical Speed + D′ from 3–20 min best efforts (flat runs,
      last N days, default 180), Theil–Sen fit, stored per day in DuckDB `critical_speed`
  training race trend "<Rennen>"   Trend rows from earlier template predictions of that race
  training race lint [FILE ...]    Format check (default: all template files in race-predictions/)
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from . import course, cs, pace, prediction
from .repo import DB, ROOT

# Fixed rule (same every week, so the Trend shows fitness, not method changes):
# race-effort zone by predicted duration, flat pace = latest 28-day Pace in Zone of that zone.
BANDS = [(75 * 60, "Z3", "Z4"), (150 * 60, "Z2", "Z3"), (float("inf"), "Z1", "Z2")]
ZONES = ("Z1", "Z2", "Z3", "Z4")
MIN_ZONE_SECS = 1200     # < 20 min in zone in the block = too thin, estimate instead
ZONE_STEP_S = 15         # estimate: each zone above the last measured one = 15 s/km faster
LOOKBACK_DAYS = 84       # 3 blocks of 28 days
MIN_SPREAD_S = 10        # ambitious flat pace at least 10 s/km faster than conservative
CARBS_GH = 60            # default g KH/h (athlete/fueling.md: long-run/race rehearsal rate)
CARBS_FROM_S = 90 * 60   # fueling.md rule: g/h plan only for races > 90 min
CARBS_ROUND_G = 5
ZONE_SHIFT = {"Anstieg": 1, "Abstieg": -1}   # skill rule: climb one zone up, descent one down


def zone_paces(con, asof: date) -> dict[str, tuple[float, str]]:
    """Flat pace (s/km) per zone Z1..Z4: latest 28-day block with enough data, else estimated."""
    out: dict[str, tuple[float, str]] = {}
    for z in ZONES:
        pts = [p for p in pace.pace_in_zone(con, z, since=asof - timedelta(days=LOOKBACK_DAYS),
                                            bucket="block28", asof=asof) if p.secs >= MIN_ZONE_SECS]
        if pts:
            p = pts[-1]
            out[z] = (p.pace * 60, f"Pace in Zone {z} {p.period} ({p.secs // 60} min, {p.runs} Läufe)")
    measured = [z for z in ZONES if z in out]
    if not measured:
        raise LookupError(f"no Pace in Zone data (Z1..Z4) in the last {LOOKBACK_DAYS} days")
    for i, z in enumerate(ZONES):
        if z in out:
            continue
        ref = max((m for m in measured if ZONES.index(m) < i), key=ZONES.index, default=measured[0])
        steps = i - ZONES.index(ref)
        out[z] = (out[ref][0] - ZONE_STEP_S * steps, f"geschätzt: {ref} {'−' if steps > 0 else '+'}{abs(steps) * ZONE_STEP_S} s/km")
    return out


def auto_paces(p: course.Profile, zp: dict[str, tuple[float, str]]) -> tuple[float, float, list[str], tuple[str, str]]:
    """(conservative, ambitious) flat pace by BANDS, notes, (conservative, ambitious) zone.

    Duration judged with the conservative zone.
    """
    for limit, cz, az in BANDS:
        t = course.seconds(p, 0, len(p.dists) - 1, zp[cz][0])
        if t <= limit:
            break
    cons, amb = zp[cz][0], min(zp[az][0], zp[cz][0] - MIN_SPREAD_S)
    notes = [f"Renndauer ~{course.fmt_time(t)} → Regel: Konservativ = {cz}, Ambitioniert = {az}",
             f"{cz}: {course.fmt_pace(zp[cz][0])} — {zp[cz][1]}",
             f"{az}: {course.fmt_pace(zp[az][0])} — {zp[az][1]}"
             + (f" → auf {course.fmt_pace(amb)} gesetzt (Mindestabstand {MIN_SPREAD_S} s/km)" if amb != zp[az][0] else "")]
    return cons, amb, notes, (cz, az)


def section_zone(kind: str, zones: tuple[str, str]) -> str:
    """Zone cell for a section: scenario zones, one up on climbs, one down on descents (Z1..Z5)."""
    lo, hi = (min(5, max(1, int(z[1]) + ZONE_SHIFT.get(kind, 0))) for z in zones)
    return f"Z{lo}" if lo == hi else f"Z{lo}–Z{hi}"


def carb_rows(rows: list[tuple[str, str, float]], carbs_gh: float) -> list[str]:
    """Verpflegung table rows: (label, km, arrival s) -> g KH per section at `carbs_gh` + running sum."""
    out, prev = [], 0
    for label, rng, t in rows:
        total = round(t / 3600 * carbs_gh / CARBS_ROUND_G) * CARBS_ROUND_G   # round the sum, not each part
        out.append(f"| {label} | {rng} | {course.fmt_time(t)} | {total - prev} | {total} |")
        prev = total
    return out


def dprime_rows(p: course.Profile, rows: list[tuple[str, str, course.Segment]], cons: float, amb: float,
                f: cs.Fit) -> tuple[list[str], list[str]]:
    """(Taktik flag per section, ## D′-Bilanz (Auszug) lines). Hold-pace cost judged at the conservative pace."""
    segs = [s for _, _, s in rows]
    bal = [cs.balance(p, segs, flat, f.cs, f.dprime) for flat in (cons, amb)]
    holds = [cs.hold_flag(s.kind, cs.hold_pace_cost(p, s, cons, f.cs), f.dprime) for s in segs]
    out = ["", "## D′-Bilanz (Auszug)", "",
           f"- CS {f.cs_pace} ({f.cs:.2f} m/s), D′ {f.dprime:.0f} m (R² {f.r2:.2f}, {f.n} Bestleistungen 3–20 min)", "",
           "| Abschnitt | km | D′ Konservativ (min · Ende) | D′ Ambitioniert (min · Ende) | Bewertung |",
           "|---|---|---|---|---|"]
    for i, (label, rng, _) in enumerate(rows):
        cells = [f"{b[i][0] / f.dprime * 100:.0f} % · {b[i][1] / f.dprime * 100:.0f} %" for b in bal]
        flags = [f"{n}: {t}" for n, b in zip(("Konservativ", "Ambitioniert"), bal) if (t := cs.balance_flag(b[i][0], f.dprime))]
        flags += [holds[i]] if holds[i] else []
        out.append(f"| {label} | {rng} | {cells[0]} | {cells[1]} | {' · '.join(flags) or '—'} |")
    return holds, out


def render(p: course.Profile, cons: float | None = None, amb: float | None = None,
           notes: list[str] | None = None, zones: tuple[str, str] | None = None,
           carbs_gh: float = CARBS_GH, dfit: cs.Fit | None = None) -> str:
    segs = course.segments(p)
    km = round(p.km, 1)
    up, down = p.gain_loss()
    out = [f"## Fitness-Basis (Auszug)\n\n" + "\n".join(f"- {n}" for n in notes) + "\n"] if notes else []
    out += ["## Eckdaten (Auszug)", "",
           f"| Distanz | {km:.1f} km |",
           f"| Höhenmeter | +{round(up)} / −{round(down)} hm |",
           f"| Höhenquelle | {p.source} |", "",
           "## Streckenprofil", "", prediction.HEADERS["Streckenprofil"], "|---|---|---|---|---|"]
    rows = []
    for n, s in enumerate(segs, start=1):
        a, b = p.dists[s.a] / 1000, p.dists[s.b] / 1000
        g, lo = p.gain_loss(s.a, s.b)
        grade = (p.eles[s.b] - p.eles[s.a]) / (p.dists[s.b] - p.dists[s.a]) * 100
        label, rng = f"{n} {s.kind}", f"{a:.1f}–{b:.1f}"
        rows.append((label, rng, s))
        out.append(f"| {label} | {rng} | {round(g)} | {round(lo)} | {grade:.1f} % |")
    if cons is None or amb is None:
        return "\n".join(out)

    def splits(flat: float) -> list[tuple[str, str, float]]:
        t, res = 0.0, []
        for _, _, s in rows:
            dt = course.seconds(p, s.a, s.b, flat)
            t += dt
            res.append((course.fmt_pace(dt / ((p.dists[s.b] - p.dists[s.a]) / 1000)), course.fmt_time(t), t))
        return res

    k, a = splits(cons), splits(amb)
    holds, dprime = dprime_rows(p, rows, cons, amb, dfit) if dfit else ([""] * len(rows), [])
    out += ["", "## Prognose", "", prediction.HEADERS["Prognose"], "|---|---|---|---|"]
    for name, sp in (("Konservativ", k), ("Ambitioniert", a)):
        total = prediction.secs(sp[-1][1])
        out.append(f"| {name} | {sp[-1][1]} | {course.fmt_pace(total / km)} | TODO |")
    out += ["", "## Pacing-Plan", "", prediction.HEADERS["Pacing-Plan"], "|---|---|---|---|---|---|"]
    for (label, rng, s), (kp, kt, _), (ap, at, _), hold in zip(rows, k, a, holds):
        zone = section_zone(s.kind, zones) if zones else "TODO"
        taktik = " · ".join(x for x in (course.effort(*course.steepest(p, s.a, s.b)), hold) if x)
        out.append(f"| {label} | {rng} | {kp} · {kt} | {ap} · {at} | {zone} | {taktik} |")
    if k[-1][2] > CARBS_FROM_S:
        out += ["", "## Verpflegung", "", f"- {carbs_gh:g} g KH/h, Zeiten = Konservativ", "",
                prediction.CARBS_HEADER, "|---|---|---|---|---|",
                *carb_rows([(lb, rng, t) for (lb, rng, _), (_, _, t) in zip(rows, k)], carbs_gh)]
    out += dprime
    return "\n".join(out)


def main(argv: list[str], root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(prog="training race", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("profile", help="course profile + grade-adjusted pacing")
    pr.add_argument("gpx", nargs="?", type=Path)
    pr.add_argument("--distance", type=float, help="km (no GPX)")
    pr.add_argument("--gain", type=float, help="hm (no GPX)")
    pr.add_argument("--conservative", help="flat pace M:SS for the conservative scenario")
    pr.add_argument("--ambitious", help="flat pace M:SS for the ambitious scenario")
    pr.add_argument("--auto", action="store_true", help="flat paces from Pace in Zone (DuckDB), fixed rule")
    pr.add_argument("--carbs", type=float, default=CARBS_GH, help=f"g KH/h for the Verpflegung table (default {CARBS_GH})")
    cp = sub.add_parser("cs", help="fit Critical Speed + D′ from best efforts, store in DuckDB")
    cp.add_argument("--days", type=int, default=cs.LOOKBACK_DAYS, help=f"lookback days (default {cs.LOOKBACK_DAYS})")
    tr = sub.add_parser("trend", help="Trend rows from earlier predictions")
    tr.add_argument("race")
    li = sub.add_parser("lint", help="format check of prediction files")
    li.add_argument("files", nargs="*", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "profile":
        if args.gpx:
            prof = course.from_gpx(args.gpx.read_text(encoding="utf-8"))
        elif args.distance and args.gain is not None:
            prof = course.synthetic(args.distance, args.gain)
        else:
            ap.error("profile needs <gpx> or --distance KM --gain HM")
        if bool(args.conservative) != bool(args.ambitious):
            ap.error("give both --conservative and --ambitious (or neither)")
        if args.auto and args.conservative:
            ap.error("--auto and explicit paces are exclusive")
        cons = course.parse_pace(args.conservative) if args.conservative else None
        amb = course.parse_pace(args.ambitious) if args.ambitious else None
        notes = zones = None
        if args.auto:
            import duckdb
            con = duckdb.connect(str(DB), read_only=True)
            try:
                cons, amb, notes, zones = auto_paces(prof, zone_paces(con, date.today()))
            except LookupError as e:
                print(f"training race: {e} — give --conservative/--ambitious", file=sys.stderr)
                return 1
        if cons is not None and cons <= amb:
            ap.error("--conservative must be slower than --ambitious")
        dfit = None
        if cons is not None and DB.exists():
            import duckdb
            con = duckdb.connect(str(DB), read_only=True)
            dfit = (cs.latest(con) or (None,))[0]
            con.close()
        print(render(prof, cons, amb, notes, zones, args.carbs, dfit))
        return 0
    if args.cmd == "cs":
        import duckdb
        con = duckdb.connect(str(DB))
        efforts = cs.best_efforts(con, date.today(), args.days)
        f = cs.fit(efforts)
        print("Bestleistungen: " + (", ".join(f"{s // 60}:{s % 60:02d} {m:.0f} m" for s, m in efforts) or "keine"))
        if f is None:
            print(f"training race cs: < {cs.MIN_POINTS} best efforts in {args.days} days, no fit", file=sys.stderr)
            return 1
        cs.store(con, f, efforts, date.today(), args.days)
        print(f"CS {f.cs_pace} ({f.cs:.2f} m/s) · D′ {f.dprime:.0f} m · R² {f.r2:.3f} · n {f.n} → critical_speed")
        return 0
    if args.cmd == "trend":
        print(prediction.HEADERS["Trend"])
        print("|---|---|---|---|")
        print("\n".join(prediction.trend_rows(root, args.race)))
        return 0

    if args.files:
        hits = [f"{f.name}: {h}" for f in args.files for h in prediction.check(f.read_text(encoding="utf-8"), f.name)]
        n = len(args.files)
    else:
        hits, n, legacy = prediction.check_dir(root)
        if legacy:
            print(f"{legacy} legacy file(s) without '{prediction.MARKER}' skipped")
    for h in hits:
        print(h)
    print(f"{n} prediction file(s), {len(hits)} finding(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
