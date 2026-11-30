"""`training race …` — race-prediction skill helpers (course profile, pacing, template lint).

  training race profile <gpx> [--conservative M:SS --ambitious M:SS]
  training race profile --distance KM --gain HM [--conservative M:SS --ambitious M:SS]
  training race profile … --auto   flat paces from Pace in Zone (DuckDB) by the fixed rule below
      Course profile (missing GPX elevation filled from terrain data) as template-ready
      markdown: Eckdaten rows, ## Streckenprofil, and with flat paces ## Prognose + ## Pacing-Plan
      (HF-Deckel/Zone/Taktik left as TODO — the skill fills them, the lint rejects TODO).
  training race trend "<Rennen>"   Trend rows from earlier template predictions of that race
  training race lint [FILE ...]    Format check (default: all template files in race-predictions/)
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from . import course, pace, prediction
from .repo import DB, ROOT

# Fixed rule (same every week, so the Trend shows fitness, not method changes):
# race-effort zone by predicted duration, flat pace = latest 28-day Pace in Zone of that zone.
BANDS = [(75 * 60, "Z3", "Z4"), (150 * 60, "Z2", "Z3"), (float("inf"), "Z1", "Z2")]
ZONES = ("Z1", "Z2", "Z3", "Z4")
MIN_ZONE_SECS = 1200     # < 20 min in zone in the block = too thin, estimate instead
ZONE_STEP_S = 15         # estimate: each zone above the last measured one = 15 s/km faster
LOOKBACK_DAYS = 84       # 3 blocks of 28 days
MIN_SPREAD_S = 10        # ambitious flat pace at least 10 s/km faster than conservative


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


def auto_paces(p: course.Profile, zp: dict[str, tuple[float, str]]) -> tuple[float, float, list[str]]:
    """(conservative, ambitious) flat pace by BANDS; duration judged with the conservative zone."""
    for limit, cz, az in BANDS:
        t = course.seconds(p, 0, len(p.dists) - 1, zp[cz][0])
        if t <= limit:
            break
    cons, amb = zp[cz][0], min(zp[az][0], zp[cz][0] - MIN_SPREAD_S)
    notes = [f"Renndauer ~{course.fmt_time(t)} → Regel: Konservativ = {cz}, Ambitioniert = {az}",
             f"{cz}: {course.fmt_pace(zp[cz][0])} — {zp[cz][1]}",
             f"{az}: {course.fmt_pace(zp[az][0])} — {zp[az][1]}"
             + (f" → auf {course.fmt_pace(amb)} gesetzt (Mindestabstand {MIN_SPREAD_S} s/km)" if amb != zp[az][0] else "")]
    return cons, amb, notes


def render(p: course.Profile, cons: float | None = None, amb: float | None = None,
           notes: list[str] | None = None) -> str:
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

    def splits(flat: float) -> list[tuple[str, str]]:
        t, res = 0.0, []
        for _, _, s in rows:
            dt = course.seconds(p, s.a, s.b, flat)
            t += dt
            res.append((course.fmt_pace(dt / ((p.dists[s.b] - p.dists[s.a]) / 1000)), course.fmt_time(t)))
        return res

    k, a = splits(cons), splits(amb)
    out += ["", "## Prognose", "", prediction.HEADERS["Prognose"], "|---|---|---|---|"]
    for name, sp in (("Konservativ", k), ("Ambitioniert", a)):
        total = prediction.secs(sp[-1][1])
        out.append(f"| {name} | {sp[-1][1]} | {course.fmt_pace(total / km)} | TODO |")
    out += ["", "## Pacing-Plan", "", prediction.HEADERS["Pacing-Plan"], "|---|---|---|---|---|---|"]
    for (label, rng, _), (kp, kt), (ap, at) in zip(rows, k, a):
        out.append(f"| {label} | {rng} | {kp} · {kt} | {ap} · {at} | TODO | TODO |")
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
        notes = None
        if args.auto:
            import duckdb
            con = duckdb.connect(str(DB), read_only=True)
            try:
                cons, amb, notes = auto_paces(prof, zone_paces(con, date.today()))
            except LookupError as e:
                print(f"training race: {e} — give --conservative/--ambitious", file=sys.stderr)
                return 1
        if cons is not None and cons <= amb:
            ap.error("--conservative must be slower than --ambitious")
        print(render(prof, cons, amb, notes))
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
