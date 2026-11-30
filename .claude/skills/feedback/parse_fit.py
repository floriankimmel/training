#!/usr/bin/env python3
"""Parse HealthFit .fit files into JSON for the feedback skill.

Usage:
  python3 parse_fit.py --date 2026-02-05          # newest FIT that day
  python3 parse_fit.py --date 2026-02-05 --sport Laufen
  python3 parse_fit.py --file "/abs/path/to.fit"
  python3 parse_fit.py --list --date 2026-02-05   # list matching files only
  python3 parse_fit.py --from 2026-01-26 --to 2026-02-01 --sport Laufen --no-series
                                                  # all runs in range, summaries only

Output: JSON on stdout with session summary, laps, time-in-zone, and a
downsampled time series (HR, pace, cadence, power, altitude).

HealthFit export dir (iCloud):
  ~/Library/Mobile Documents/iCloud~com~altifondo~HealthFit/Documents
Filenames: YYYY-MM-DD-HHMMSS-<Sport> outdoor-<Device>.fit
"""
import argparse
import glob
import json
import os
import sys

def _fit_dir() -> str:
    """athlete/config.toml → data.fit_dir via the engine; fallback: HealthFit iCloud default."""
    try:
        sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
        from training.config import fit_dir
        return str(fit_dir())
    except Exception:  # noqa: BLE001 — skill also runs without the engine installed
        return os.path.expanduser("~/Library/Mobile Documents/iCloud~com~altifondo~HealthFit/Documents")


HEALTHFIT_DIR = _fit_dir()

def _hr_zones():
    """Run zones Z1..Z5 from athlete/zones.md (single source) as half-open (name, lo, hi+1)."""
    try:
        from training.zones import zones
        return [(z.name, z.lo, z.hi + 1) for z in zones("run") if z.name != "Z0"]
    except Exception:  # noqa: BLE001 — no engine: fail loudly instead of using stale numbers
        sys.exit("parse_fit: cannot read athlete/zones.md (install the engine: db/.venv/bin/pip install -e .)")


HR_ZONES = _hr_zones()


def find_files(date=None, sport=None, date_from=None, date_to=None):
    pattern = os.path.join(HEALTHFIT_DIR, "*.fit")
    files = sorted(glob.glob(pattern))
    if date:
        files = [f for f in files if os.path.basename(f).startswith(date)]
    if date_from:
        files = [f for f in files if os.path.basename(f)[:10] >= date_from]
    if date_to:
        files = [f for f in files if os.path.basename(f)[:10] <= date_to]
    if sport:
        files = [f for f in files if sport.lower() in os.path.basename(f).lower()]
    # Ignore Komoot exports (duplicate lower-quality data) — HealthFit only
    files = [f for f in files if "komoot" not in os.path.basename(f).lower()]
    return files


def ms_to_pace(speed_mps):
    """m/s -> min/km string."""
    if isinstance(speed_mps, (list, tuple)):
        speed_mps = speed_mps[0] if speed_mps else None
    if not speed_mps or speed_mps <= 0:
        return None
    sec_per_km = 1000.0 / speed_mps
    m = int(sec_per_km // 60)
    s = int(round(sec_per_km % 60))
    if s == 60:
        m += 1
        s = 0
    return f"{m}:{s:02d}"


def zone_for_hr(hr):
    for name, lo, hi in HR_ZONES:
        if lo <= hr < hi:
            return name
    if hr < HR_ZONES[0][1]:
        return "Z0"  # below Z1
    return "Z5"


def parse(path, step=8, with_series=True):
    from garmin_fit_sdk import Decoder, Stream

    msgs, _ = Decoder(Stream.from_file(path)).read()
    session = (msgs.get("session_mesgs") or [{}])[0]
    recs = msgs.get("record_mesgs", [])
    laps = msgs.get("lap_mesgs", [])

    def g(d, *keys):
        for k in keys:
            if d.get(k) is not None:
                return d[k]
        return None

    avg_speed = g(session, "enhanced_avg_speed", "avg_speed")
    max_speed = g(session, "enhanced_max_speed", "max_speed")
    summary = {
        "sport": session.get("sport"),
        "sub_sport": session.get("sub_sport"),
        "start_time": str(session.get("start_time")),
        "moving_time_s": session.get("total_timer_time"),
        "elapsed_time_s": session.get("total_elapsed_time"),
        "distance_m": session.get("total_distance"),
        "avg_hr": session.get("avg_heart_rate"),
        "max_hr": session.get("max_heart_rate"),
        "avg_pace": ms_to_pace(avg_speed),
        "max_pace": ms_to_pace(max_speed),
        "avg_cadence": session.get("avg_cadence"),
        "avg_power": session.get("avg_power"),
        "total_calories": session.get("total_calories"),
        "total_ascent": session.get("total_ascent"),
        "total_descent": session.get("total_descent"),
    }

    # Time-in-zone computed from raw HR records (independent of watch zones)
    tiz = {name: 0 for name, _, _ in HR_ZONES}
    tiz["Z0"] = 0
    hr_series = []
    for r in recs:
        hr = r.get("heart_rate")
        if hr:
            tiz[zone_for_hr(hr)] = tiz.get(zone_for_hr(hr), 0) + 1
            hr_series.append(hr)
    total_hr = sum(tiz.values()) or 1
    time_in_zone = {
        z: {"seconds": n, "pct": round(100.0 * n / total_hr, 1)}
        for z, n in tiz.items()
        if n
    }

    lap_out = []
    for i, lp in enumerate(laps, 1):
        sp = g(lp, "enhanced_avg_speed", "avg_speed")
        lap_out.append(
            {
                "lap": i,
                "time_s": lp.get("total_timer_time"),
                "distance_m": lp.get("total_distance"),
                "avg_hr": lp.get("avg_heart_rate"),
                "max_hr": lp.get("max_heart_rate"),
                "avg_pace": ms_to_pace(sp),
                "avg_cadence": lp.get("avg_cadence"),
                "avg_power": lp.get("avg_power"),
                "ascent": lp.get("total_ascent"),
            }
        )

    # Downsampled time series (every `step`-th record)
    series = []
    t0 = recs[0].get("timestamp") if recs else None
    if with_series:
        for idx, r in enumerate(recs):
            if idx % step:
                continue
            sp = r.get("enhanced_speed", r.get("speed"))
            ts = r.get("timestamp")
            elapsed = int((ts - t0).total_seconds()) if (ts and t0) else None
            series.append(
                {
                    "t": elapsed,
                    "hr": r.get("heart_rate"),
                    "pace": ms_to_pace(sp),
                    "cad": r.get("cadence"),
                    "pwr": r.get("power"),
                    "alt": r.get("enhanced_altitude", r.get("altitude")),
                    "dist": r.get("distance"),
                }
            )

    return {
        "file": os.path.basename(path),
        "summary": summary,
        "time_in_zone": time_in_zone,
        "laps": lap_out,
        "record_count": len(recs),
        "series_step_s": step,
        "series": series,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD")
    ap.add_argument("--from", dest="date_from", help="range start YYYY-MM-DD")
    ap.add_argument("--to", dest="date_to", help="range end YYYY-MM-DD (inclusive)")
    ap.add_argument("--sport", help="filter substring e.g. Laufen, Gehen, Krafttraining")
    ap.add_argument("--file", help="explicit .fit path")
    ap.add_argument("--step", type=int, default=8, help="downsample every Nth record")
    ap.add_argument("--no-series", action="store_true", help="omit time series (light)")
    ap.add_argument("--list", action="store_true", help="only list matching files")
    args = ap.parse_args()

    if args.file:
        files = [args.file]
    else:
        files = find_files(args.date, args.sport, args.date_from, args.date_to)

    if args.list or not files:
        print(json.dumps({"files": [os.path.basename(f) for f in files]}, indent=2))
        if not files:
            sys.exit(1)
        return

    with_series = not args.no_series

    # Date range -> parse ALL matching files, return a list
    if args.date_from or args.date_to:
        out = [parse(f, step=args.step, with_series=with_series) for f in files]
        print(json.dumps(out, indent=2, default=str))
        return

    # newest matching file
    path = files[-1]
    print(json.dumps(parse(path, step=args.step, with_series=with_series), indent=2, default=str))


if __name__ == "__main__":
    main()
