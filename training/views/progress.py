"""Form & Fortschritt screen (/progress): is the athlete getting fitter?

Rules come from training.insights (Aerobe Effizienz verdict, EF, RHR, HRV), training.pace (Pace in Zone),
training.benchmarks (Schwelle trend), training.decoupling (Aerobe Entkopplung), training.feldtest (gate).
New here (pure, tested): markdown table reader for benchmarks.md sections, race-prediction file ordering,
recent-vs-6-months comparison per zone (28-day blocks, same rules as report.py section 3).
"""
from __future__ import annotations

import math
import re
from datetime import date, timedelta
from pathlib import Path

from .. import benchmarks, decoupling, feldtest, insights, pace, zones
from ..view import RANGE_DAYS, range_days

BLOCKS = 7                        # 28-day blocks for the Aerobe-Effizienz table (block 6 = ~6 months ago)
COMPARE_ZONES = ("Z1", "Z2", "Z3")
DECOUPLING_FALLBACK_DAYS = 365
INSIGHT_MIN_MONTHS = 3            # the efficiency verdict compares against prior months; short ranges still need them
_PRED = re.compile(r"week-(\d+)-(\d{4})\.md$")


def md_tables(md: str, heading: str) -> list[dict]:
    """Every pipe table below `## heading` (until the next ## heading): [{"headers": [...], "rows": [[...]]}]."""
    m = re.search(rf"^## {re.escape(heading)}.*$", md, re.M)
    if not m:
        return []
    nxt = re.search(r"^## ", md[m.end():], re.M)
    block = md[m.end(): m.end() + nxt.start() if nxt else None]
    out, cur = [], None
    for line in block.splitlines() + [""]:
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s[1:-1].split("|")]
            if cur is None:
                cur = {"headers": cells, "rows": []}
            elif not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                cur["rows"].append(cells)
        elif cur is not None:
            out.append(cur)
            cur = None
    return out


def predictions(root: Path) -> list[dict]:
    """race-predictions/*.md newest first by (year, week) in the file name."""
    d = root / "race-predictions"
    if not d.is_dir():
        return []
    items = []
    for p in d.glob("*.md"):
        m = _PRED.search(p.name)
        text = p.read_text(encoding="utf-8")
        race = re.search(r"^\*Race:\s*(.+?)\*\s*$", text, re.M)
        rdate = re.search(r"^\*Race Date:\s*(.+?)\*\s*$", text, re.M)
        title = re.search(r"^# (.+)$", text, re.M)
        items.append({"file": f"race-predictions/{p.name}", "year": int(m.group(2)) if m else 0,
                      "week": int(m.group(1)) if m else 0, "race": race.group(1) if race else None,
                      "raceDate": rdate.group(1) if rdate else None, "title": title.group(1) if title else p.stem,
                      "text": text})
    return sorted(items, key=lambda i: (i["year"], i["week"]), reverse=True)


def compare(points: list[pace.PacePoint], asof: date, back_blocks: int = BLOCKS - 1) -> dict:
    """Latest block vs the block `back_blocks` before it (block28 points, oldest first)."""
    def block_of(p: pace.PacePoint) -> int:
        end = date.fromisoformat(p.period.split("..")[1])
        return (asof - end).days // 28

    by = {block_of(p): p for p in points}
    now, then = by.get(0), by.get(back_blocks)

    def d(p):
        return None if p is None else {"period": p.period, "pace": p.pace, "secs": p.secs, "runs": p.runs}

    delta = (now.pace - then.pace) * 60 if now and then else None   # s/km, negative = faster
    return {"recent": d(now), "past": d(then), "deltaSec": delta}


def months_for(days: int) -> int:
    """Calendar months for the global range (monthly series): ceil(days / 30.44), at least 1."""
    return max(1, math.ceil(days / 30.44))


def _months_back(today: date, months: int) -> date:
    y, m = divmod(today.year * 12 + today.month - 1 - months, 12)
    return date(y, m + 1, 1)


def view(ctx, months: str = "", **params) -> dict:
    rkey = params.get("range") or ""           # ?range= (not a named arg: would shadow builtin range)
    if rkey in RANGE_DAYS or not str(months).isdigit():
        days = range_days(rkey)
    else:                                      # legacy ?months=N
        days = math.floor(max(1, min(int(months), 36)) * 30.44)
    n = months_for(days)
    today, root, con = ctx.today, ctx.root, ctx.con
    since = _months_back(today, n)
    try:
        zl = zones.zones("run", root)
    except (OSError, ValueError):   # zones.md missing/broken: render what does not need zones
        zl = []

    trend = benchmarks.load_trend(root)
    bmd = ctx.read("benchmarks.md")
    out: dict = {
        "today": today, "months": n, "since": since,
        "range": {"key": rkey if rkey in RANGE_DAYS else None, "days": days},
        "zones": [{"name": z.name, "label": z.label, "lo": z.lo, "hi": z.hi} for z in zl],
        "aerobicZone": pace.AEROBIC_ZONE,
        "insights": None, "blocks": [], "zoneTrend": {}, "zoneCompare": [],
        "schwelle": trend.to_dict() if trend else None,
        "benchmarks": {h: md_tables(bmd, h) for h in ("Race Results", "Test / Benchmark Runs", "Reference Paces")},
        "decoupling": {"runs": [], "goodPct": decoupling.GOOD_PCT, "highPct": decoupling.HIGH_PCT,
                       "minMinutes": decoupling.MIN_MINUTES, "days": days},
        "feldtest": None,
        "predictions": [{k: v for k, v in p.items() if k != "text"} | {"text": p["text"] if i == 0 else None}
                        for i, p in enumerate(predictions(root))],
    }
    pw = feldtest.planned_week(ctx.read("zones.md"))
    if pw:
        out["feldtest"] = {"year": pw[0], "week": pw[1], "inWindow": False, "met": None, "checks": []}
    if con is None or not zl:
        return out

    try:
        ins = insights.insights(con, max(n, INSIGHT_MIN_MONTHS), today)
        out["insights"] = {k: ins[k] for k in ("efficiency", "ef", "rhr", "hrv", "verdict")}
    except Exception as e:  # noqa: BLE001
        out["insightsError"] = str(e)

    blocks_since = today - timedelta(days=28 * BLOCKS)
    z1_blocks = pace.pace_in_zone(con, pace.AEROBIC_ZONE, bucket="block28", asof=today, since=blocks_since, min_secs=300)
    out["blocks"] = [{"period": p.period, "pace": p.pace, "secs": p.secs, "runs": p.runs, "noisy": p.runs < 3}
                     for p in z1_blocks]
    for z in COMPARE_ZONES:
        monthly = pace.pace_in_zone(con, z, since=since, min_secs=300)
        out["zoneTrend"][z] = [{"month": p.period, "pace": p.pace, "secs": p.secs, "runs": p.runs} for p in monthly]
        blocks = z1_blocks if z == pace.AEROBIC_ZONE else pace.pace_in_zone(
            con, z, bucket="block28", asof=today, since=blocks_since, min_secs=300)
        lo, hi = zones.band(z, root=root)
        out["zoneCompare"].append({"zone": z, "lo": lo, "hi": hi, **compare(blocks, today)})

    try:
        dec_days = days
        runs = decoupling.runs(con, today - timedelta(days=dec_days), today)
        if len(runs) < 3 and dec_days < DECOUPLING_FALLBACK_DAYS:   # injury/break: widen so the chart has a trend
            dec_days = DECOUPLING_FALLBACK_DAYS
            runs = decoupling.runs(con, today - timedelta(days=dec_days), today)
        out["decoupling"]["days"] = dec_days
        out["decoupling"]["runs"] = [{"activityId": r.activity_id, "day": r.day, "minutes": r.minutes, "flat": r.flat,
                                      "ef1": r.ef1 * 60, "ef2": r.ef2 * 60, "pct": r.pct, "verdict": r.verdict}
                                     for r in runs]
    except Exception as e:  # noqa: BLE001
        out["decoupling"]["error"] = str(e)

    try:
        g = feldtest.gate(con, today, root)
        if g is not None:
            out["feldtest"] = {"year": g.year, "week": g.week, "inWindow": True, "met": g.met,
                               "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail} for c in g.checks]}
    except Exception as e:  # noqa: BLE001
        if out["feldtest"]:
            out["feldtest"]["error"] = str(e)
    return out
