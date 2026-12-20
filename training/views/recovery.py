"""Erholung & Schlaf screen: Readiness gate (ADR 0002) for one day + daily_metrics time series.

Verdict, flags and baselines come from training.readiness (no new score). Around it the view adds
display series: 7-day rolling means and the trailing 30-day baseline per metric (same windows the gate
uses), the previous day's TRIMP (training.load) as cause next to each night, simple correlations and
weekday patterns. Sleep entries <= 60 min are missing data (readiness rule).
"""
from __future__ import annotations

import math
import statistics
from datetime import date, timedelta

from .. import injuries as injuries_mod
from .. import load, readiness, zones
from ..view import DEFAULT_RANGE as DEFAULT_RANGE_KEY
from ..view import RANGE_DAYS, range_days

DEFAULT_RANGE = range_days(DEFAULT_RANGE_KEY)
LEGACY_RANGES = (30, 90, 182, 365)   # old screen-local ?range=<days> links
STRIP_DAYS = 14
MIN_SLEEP = 60          # readiness.gate: sleep_min <= 60 = missing
HARD_DAY_PCTL = 0.75    # "harter Tag" = TRIMP at or above the 75th percentile of training days in range

HEADLINE = {"GREEN": "Bereit", "AMBER": "Vorsicht", "RED": "Erholen"}
# Training consequence, wording from training/report.py (readiness line).
MEANING = {
    "GREEN": "Keine Recovery-Flags. Plan wie vorgesehen.",
    "AMBER": "Keine neue harte Einheit, auf aerob deckeln.",
    "RED": "Locker oder Ruhetag, keine Qualität.",
}

# Columns shown as series when present + populated. key -> (column, label, unit)
METRIC_COLS = [
    "sleep_min", "time_in_bed_min", "efficiency_pct", "deep_min", "rem_min", "core_min", "awake_min",
    "hrv_night_avg", "hrv_day_avg", "hrv_min", "hrv_max", "resting_hr", "bedtime_start", "bedtime_end",
]


# ---------- pure helpers ----------

def rolling(by_day: dict[date, float], d: date, days: int) -> float | None:
    """Mean of values in (d-days, d], skipping missing days."""
    vals = [by_day[d - timedelta(days=i)] for i in range(days) if (d - timedelta(days=i)) in by_day]
    return statistics.fmean(vals) if vals else None


def baseline(by_day: dict[date, float], d: date, days: int = readiness.BASE_DAYS) -> tuple[float | None, float | None]:
    """(mean, sd) over the `days` before d (d excluded) — the gate's baseline window."""
    vals = [by_day[d - timedelta(days=i)] for i in range(1, days + 1) if (d - timedelta(days=i)) in by_day]
    if not vals:
        return None, None
    return statistics.fmean(vals), (statistics.stdev(vals) if len(vals) > 1 else None)


def hrv_baseline(by_day: dict[date, float], d: date) -> tuple[float | None, float | None]:
    """(median, scaled MAD) over the BASE_DAYS before d — the gate's HRV baseline (v3)."""
    return readiness.median_mad([by_day[d - timedelta(days=i)] for i in range(1, readiness.BASE_DAYS + 1)
                                 if (d - timedelta(days=i)) in by_day])


def hrv_3d(by_day: dict[date, float], d: date) -> float | None:
    """Median of the HRV nights in (d-3, d] — the gate's HRV value (v3)."""
    return readiness.median_mad([by_day[d - timedelta(days=i)] for i in range(3)
                                 if (d - timedelta(days=i)) in by_day])[0]


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 5:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def describe_r(r: float | None) -> str:
    if r is None:
        return "zu wenig Daten"
    a = abs(r)
    s = "kein" if a < 0.1 else "schwacher" if a < 0.3 else "mittlerer" if a < 0.5 else "starker"
    if s == "kein":
        return "kein Zusammenhang"
    return f"{s} {'positiver' if r > 0 else 'negativer'} Zusammenhang"


def clock_min(hhmm: str | None) -> float | None:
    """'23:40' -> minutes after 18:00 (so bedtimes around midnight average correctly)."""
    if not hhmm or ":" not in hhmm:
        return None
    try:
        h, m = (int(p) for p in hhmm.split(":")[:2])
    except ValueError:
        return None
    return ((h * 60 + m) - 18 * 60) % (24 * 60)


def parse_range(v: str | None) -> int:
    """Global ?range= key (7d…2y, training.view) → days; old numeric day links still accepted."""
    if v in RANGE_DAYS:
        return range_days(v)
    if v and v.isdigit() and int(v) in LEGACY_RANGES:
        return int(v)
    return DEFAULT_RANGE


# ---------- data ----------

def _columns(ctx, table: str) -> set[str]:
    return {r["column_name"] for r in ctx.rows(
        "SELECT column_name FROM information_schema.columns WHERE table_name = ?", [table])}


def _metrics(ctx, start: date, end: date) -> list[dict]:
    have = _columns(ctx, "daily_metrics")
    cols = [c for c in METRIC_COLS if c in have]
    if not cols:
        return []
    return ctx.rows(f"SELECT day, {', '.join(cols)} FROM daily_metrics WHERE day BETWEEN ? AND ? ORDER BY day",
                    [start, end])


def _trimp(ctx, start: date, end: date) -> dict[date, float]:
    if ctx.con is None:
        return {}
    try:
        rest = ctx.rows("SELECT median(resting_hr) AS r FROM daily_metrics WHERE day BETWEEN ? AND ? "
                        "AND resting_hr IS NOT NULL", [end - timedelta(days=30), end])
        rest_hr = float(rest[0]["r"]) if rest and rest[0]["r"] is not None else 55.0
        return load.per_day(load.daily_trimp(ctx.con, start, end, rest_hr, float(zones.hr_max(ctx.root))))
    except Exception:  # noqa: BLE001 — missing records table etc.
        return {}


def _gate(ctx, day: date) -> dict | None:
    try:
        g = readiness.judge(ctx.con, day, ctx.root)
    except Exception:  # noqa: BLE001
        return None
    v = g.verdict
    return {
        "verdict": v,
        "headline": HEADLINE.get(v, "Keine Daten"),
        "meaning": MEANING.get(v, "Zu wenig Daten für ein Urteil."),
        "flags": {"hrv": g.hrv_flag, "rhr": g.rhr_flag, "sleep": g.sleep_flag},
        "nFlags": sum(1 for f in (g.hrv_flag, g.rhr_flag, g.sleep_flag) if f),
        "reasons": g.reasons,
        "notes": g.notes,
        "hrv3d": g.hrv_3d, "hrvBase": g.hrv_base, "hrvZ": g.hrv_z,
        "rhr7d": g.rhr_7d, "rhrBase": g.rhr_base,
        "rhrDelta": None if None in (g.rhr_7d, g.rhr_base) else g.rhr_7d - g.rhr_base,
        "rhrMissing": g.rhr_missing,
        "sleep7d": g.sleep_7d, "sleep30d": g.sleep_30d,
        "sleepDelta": None if None in (g.sleep_7d, g.sleep_30d) else g.sleep_7d - g.sleep_30d,
        "thresholds": {"hrvZ": readiness.HRV_Z, "hrvZHigh": readiness.HRV_Z_HIGH,
                       "rhrDelta": readiness.RHR_DELTA, "sleepDebt": readiness.SLEEP_DEBT,
                       "baseDays": readiness.BASE_DAYS},
    }


def _injuries(ctx, day: date) -> list[dict]:
    out = []
    for i in injuries_mod.parse(ctx.read("injuries.md")):
        active = i.end is None or i.end >= day
        recent = i.end is not None and day - timedelta(days=30) <= i.end < day
        if active or recent:
            out.append({"title": i.title, "onset": i.onset.isoformat(),
                        "end": i.end.isoformat() if i.end else None, "active": active})
    return out


def _correlation(key: str, title: str, x_label: str, y_label: str, pts: list[tuple[str, float, float]]) -> dict:
    r = pearson([p[1] for p in pts], [p[2] for p in pts])
    return {"key": key, "title": title, "xLabel": x_label, "yLabel": y_label,
            "r": r, "n": len(pts), "text": describe_r(r),
            "points": [{"day": d, "x": x, "y": y} for d, x, y in pts]}


def view(ctx, day: str | None = None, **params) -> dict:
    rng = parse_range(params.get("range"))
    latest_rows = ctx.rows("SELECT max(day) AS d FROM daily_metrics")
    latest = latest_rows[0]["d"] if latest_rows and latest_rows[0]["d"] else None
    try:
        d = date.fromisoformat(day) if day else (latest or ctx.today)
    except ValueError:
        d = latest or ctx.today
    empty = {"day": d.isoformat(), "latestDay": latest, "range": rng,
             "gate": None, "strip": [], "series": [], "tiles": [], "correlations": [], "weekday": [],
             "hardDayTrimp": None, "injuries": _injuries(ctx, d), "dbOk": ctx.con is not None}
    if ctx.con is None:
        return empty

    span = max(rng, STRIP_DAYS)          # the verdict strip always shows 14 days, even for ?range=7d
    start = d - timedelta(days=span - 1)
    fetch_start = start - timedelta(days=readiness.BASE_DAYS + 7)
    rows = _metrics(ctx, fetch_start, d)
    trimp = _trimp(ctx, fetch_start - timedelta(days=1), d)

    def col(name: str, ok=lambda v: v is not None) -> dict[date, float]:
        return {r["day"]: float(r[name]) for r in rows if name in r and ok(r[name])}

    hrv, rhr = col("hrv_night_avg"), col("resting_hr")
    sleep = col("sleep_min", lambda v: v is not None and v > MIN_SLEEP)
    extra = {c: col(c) for c in ("time_in_bed_min", "efficiency_pct", "deep_min", "rem_min", "core_min",
                                 "awake_min", "hrv_day_avg", "hrv_min", "hrv_max")}
    bed = {r["day"]: clock_min(r.get("bedtime_start")) for r in rows}
    bed = {k: v for k, v in bed.items() if v is not None}
    by_day = {r["day"]: r for r in rows}

    # verdicts for the range (frozen rows or judged live)
    days = [start + timedelta(days=i) for i in range(span)]
    try:
        verdicts = {date.fromisoformat(g.day): g for g in readiness.for_days(ctx.con, days, ctx.root)}
    except Exception:  # noqa: BLE001
        verdicts = {}

    series = []
    for x in days:
        r = by_day.get(x)
        hb, hsd = hrv_baseline(hrv, x)
        g = verdicts.get(x)
        series.append({
            "day": x.isoformat(),
            "hrv": hrv.get(x), "hrv3": hrv_3d(hrv, x), "hrv7": rolling(hrv, x, 7), "hrvBase": hb, "hrvSd": hsd,
            "rhr": rhr.get(x), "rhr7": rolling(rhr, x, 7), "rhrBase": baseline(rhr, x)[0],
            "sleep": sleep.get(x), "sleep7": rolling(sleep, x, 7), "sleepBase": baseline(sleep, x)[0],
            "inBed": extra["time_in_bed_min"].get(x), "eff": extra["efficiency_pct"].get(x),
            "deep": extra["deep_min"].get(x), "rem": extra["rem_min"].get(x), "core": extra["core_min"].get(x),
            "awake": extra["awake_min"].get(x),
            "hrvDay": extra["hrv_day_avg"].get(x), "hrvMin": extra["hrv_min"].get(x), "hrvMax": extra["hrv_max"].get(x),
            "bedStart": r.get("bedtime_start") if r else None, "bedEnd": r.get("bedtime_end") if r else None,
            "bed": bed.get(x), "bed7": rolling(bed, x, 7), "bedBase": baseline(bed, x)[0],
            "trimp": round(trimp.get(x, 0.0), 1),
            "trimpPrev": round(trimp.get(x - timedelta(days=1), 0.0), 1),
            "verdict": g.verdict if g else None,
            "flags": {"hrv": g.hrv_flag, "rhr": g.rhr_flag, "sleep": g.sleep_flag} if g else None,
            "hasMetrics": r is not None,
        })

    strip = []
    for s in series[-STRIP_DAYS:]:
        strip.append({k: s[k] for k in ("day", "verdict", "trimp", "trimpPrev", "sleep", "hrv", "rhr", "hasMetrics")})
    series = series[-rng:]
    days = days[-rng:]
    start = days[0]

    def tile(key, label, unit, src: dict[date, float], usual_days=readiness.BASE_DAYS, flag=None,
             status=None, decimals=0, avg_days=7, higher_good=True, fmt="num"):
        val = src.get(d)
        usual = baseline(src, d, usual_days)[0]
        avg = rolling(src, d, avg_days)
        delta = None if None in (avg, usual) else avg - usual
        return {"key": key, "label": label, "unit": unit, "value": val, "usual": usual, "avg7": avg,
                "delta": delta, "avgDays": avg_days, "flag": flag, "status": status, "decimals": decimals,
                "higherGood": higher_good, "fmt": fmt, "populated": bool(src)}

    gate = _gate(ctx, d)
    f = gate["flags"] if gate else {}
    z = gate["hrvZ"] if gate else None
    hrv_status = ("Unter Normal" if f.get("hrv") else "Ungewöhnlich hoch" if z is not None and z >= readiness.HRV_Z_HIGH
                  else "Normal" if f.get("hrv") is False else None)
    tiles = [
        tile("hrv", "HRV Nacht", "ms", hrv, flag=f.get("hrv"), status=hrv_status, avg_days=3),
        tile("rhr", "Ruhepuls", "bpm", rhr, flag=f.get("rhr"),
             status="Erhöht" if f.get("rhr") else "Normal" if f.get("rhr") is False else None, higher_good=False),
        tile("sleep", "Schlaf", "min", sleep, flag=f.get("sleep"),
             status="Schlafdefizit" if f.get("sleep") else "Normal" if f.get("sleep") is False else None, fmt="dur"),
        tile("deep", "Tiefschlaf", "min", extra["deep_min"], fmt="dur"),
        tile("rem", "REM", "min", extra["rem_min"], fmt="dur"),
        tile("eff", "Effizienz", "%", extra["efficiency_pct"]),
        tile("awake", "Wach", "min", extra["awake_min"], higher_good=False, fmt="dur"),
        tile("bed", "Zubettgehen", "", bed, higher_good=False, fmt="clock"),
        tile("hrvDay", "HRV Tag", "ms", extra["hrv_day_avg"]),
    ]
    tiles = [t for t in tiles if t["populated"]]

    # correlations over the range
    in_rng = days
    sleep_hrv = [(x.isoformat(), sleep[x], hrv[x]) for x in in_rng if x in sleep and x in hrv]
    loads = [(x.isoformat(), trimp.get(x - timedelta(days=1), 0.0), hrv[x]) for x in in_rng if x in hrv]
    loads_rhr = [(x.isoformat(), trimp.get(x - timedelta(days=1), 0.0), rhr[x]) for x in in_rng if x in rhr]
    bed_sleep = [(x.isoformat(), bed[x], sleep[x]) for x in in_rng if x in bed and x in sleep]
    corr = [
        _correlation("sleepHrv", "Schlaf → HRV", "Schlaf (min)", "HRV (ms)", sleep_hrv),
        _correlation("loadHrv", "Belastung Vortag → HRV", "TRIMP Vortag", "HRV (ms)", loads),
        _correlation("loadRhr", "Belastung Vortag → Ruhepuls", "TRIMP Vortag", "Ruhepuls (bpm)", loads_rhr),
        _correlation("bedSleep", "Zubettgehen → Schlafdauer", "Zubettgehen (min nach 18:00)", "Schlaf (min)", bed_sleep),
    ]
    # hard vs easy previous day split → mean next-morning HRV / RHR
    train_days = sorted(v for k, v in trimp.items() if start <= k <= d and v > 1)
    hard = train_days[int(len(train_days) * HARD_DAY_PCTL)] if len(train_days) >= 4 else None
    if hard is not None:
        for c, src in ((corr[1], hrv), (corr[2], rhr)):
            after_hard = [src[x] for x in in_rng if x in src and trimp.get(x - timedelta(days=1), 0) >= hard]
            after_easy = [src[x] for x in in_rng if x in src and trimp.get(x - timedelta(days=1), 0) < hard]
            c["split"] = {"threshold": hard,
                          "hard": statistics.fmean(after_hard) if after_hard else None, "nHard": len(after_hard),
                          "easy": statistics.fmean(after_easy) if after_easy else None, "nEasy": len(after_easy)}

    wd_names = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    weekday = []
    for i, name in enumerate(wd_names):
        ds = [x for x in in_rng if x.weekday() == i]
        m = lambda src: (statistics.fmean(v) if (v := [src[x] for x in ds if x in src]) else None)  # noqa: E731
        weekday.append({"wd": name, "sleep": m(sleep), "hrv": m(hrv), "rhr": m(rhr), "bed": m(bed),
                        "trimp": statistics.fmean([trimp.get(x, 0.0) for x in ds]) if ds else None, "n": len(ds)})

    return {**empty, "gate": gate, "strip": strip, "series": series, "tiles": tiles,
            "correlations": corr, "weekday": weekday, "hardDayTrimp": hard,
            "prevDay": (d - timedelta(days=1)).isoformat(),
            "nextDay": (d + timedelta(days=1)).isoformat() if latest and d < latest else None}

