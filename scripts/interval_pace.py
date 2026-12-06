"""Interval pace audit: planned pace targets vs actual pace of interval work reps.

Reads every week plan (training.plan), finds run Einheiten with an interval line
("5x 3min @ Z4 (161-174 bpm) ...") or a single tempo block ("20min @ Z3 (153-160 bpm)"),
takes the plan's pace target from the "**Pace...:**" line, and matches the run of that day.

Work reps come from the .fit laps (Apple Watch workout steps = laps):
WU, (work, rec) x N, CD  ->  laps 1, 3, 5 ... ; lap duration must be within +-20 % of planned.
Sessions without that lap structure are listed as "no laps" and left out of the stats.

Per rep (records, 2nd half of the rep = HR steady state): pace, HR, grade.
Output: one row per session + summary per interval type, with the pace observed while HR
sat inside the planned band (the basis for new targets; HR zones stay as they are).

    db/.venv/bin/python scripts/interval_pace.py [--since 2026-06-01] [--csv out.csv]
"""
from __future__ import annotations

import argparse
import re
import statistics as st
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from training import plan
from training.config import TZ
from training.pace import fmt
from training.repo import DB, ROOT

LAP_TOL = 0.20
HILL = re.compile(r"bergauf|hügel|hill|anstieg|steigung|bergsprint|bergstride", re.IGNORECASE)
REP = re.compile(r"(\d+)\s*[x×]\s*\(?\s*(\d+(?::\d\d)?)\s*(min|s|sec)\b(.*)", re.IGNORECASE)
BLOCK = re.compile(r"^\s*-\s*\**\s*(\d+)\s*min\s*@\s*(Z[2-4].*)", re.IGNORECASE)
BAND = re.compile(r"(\d{3})\s*[-–]\s*(\d{3})\s*bpm")
PACE_RANGE = re.compile(r"(\d:\d\d)\s*[-–]\s*(\d:\d\d)")
PACE_MAX = re.compile(r"≤\s*(\d:\d\d)")
NOT_WORK = re.compile(r"easy|grundlage|z1|wu\b|cd\b|pause|warm|cool|locker", re.IGNORECASE)


def secs(pace: str) -> int:
    m, s = pace.split(":")
    return int(m) * 60 + int(s)


def rep_seconds(num: str, unit: str) -> int:
    if ":" in num:
        return secs(num)
    return int(num) * (60 if unit.lower() == "min" else 1)


def pace_target(body: str) -> tuple[int | None, int | None]:
    """(fast, slow) sec/km for the work reps, from the first **Pace line; None if 'nach Gefühl'."""
    for line in body.splitlines():
        if "**Pace" not in line:
            continue
        for seg in re.split(r"[;,]", line):
            if NOT_WORK.search(seg) and not re.search(r"intervall|tempo|block|stride|steiger", seg, re.IGNORECASE):
                continue
            if m := PACE_RANGE.search(seg):
                return secs(m.group(1)), secs(m.group(2))
            if m := PACE_MAX.search(seg):
                return None, secs(m.group(1))
        return None, None
    return None, None


def kind(reps: int, dur: int, zone: str, text: str) -> str:
    if dur <= 30:
        return "strides/sprints"
    if HILL.search(text):
        return f"hill {zone}"
    if reps == 1:
        return f"tempo block {zone}"
    return f"intervals {zone}"


def planned_sessions(since: str):
    for year, week in plan.list_weeks(ROOT):
        w = plan.load_week(year, week, ROOT)
        for day in w.days if w else []:
            if day.date < since:
                continue
            for e in day.einheiten:
                if e.kind != "run" or e.title.startswith("~~"):
                    continue
                cands = [ln for ln in e.body.splitlines() if REP.search(ln) and "@" in ln]
                # the main set: a line with a zone/bpm band wins, then the longest rep (WU strides lose)
                line = max(cands, key=lambda ln: (bool(BAND.search(ln) or re.search(r"Z\d", ln)),
                                                  rep_seconds(*REP.search(ln).group(2, 3))), default=None)
                if line:
                    m = REP.search(line)
                    reps, dur = int(m.group(1)), rep_seconds(m.group(2), m.group(3))
                else:
                    line = next((ln for ln in e.body.splitlines() if BLOCK.search(ln)), None)
                    if not line:
                        continue
                    reps, dur = 1, int(BLOCK.search(line).group(1)) * 60
                zone = (re.search(r"Z\d(?:\s*[-–]\s*Z\d)?", line) or re.search(r"Z\d", e.title) or [""])[0]
                band = BAND.search(line)
                fast, slow = pace_target(e.body)
                yield {"date": day.date, "title": e.title, "reps": reps, "dur": dur, "zone": zone.replace(" ", "").replace("–", "-"),
                           "hr_lo": int(band.group(1)) if band else None, "hr_hi": int(band.group(2)) if band else None,
                           "t_fast": fast, "t_slow": slow, "kind": kind(reps, dur, zone.replace(" ", "").replace("–", "-"), e.title + line)}


def work_laps(con, day: str, reps: int, dur: int, used: set[int]):
    """Run with the planned lap structure on the plan day, else up to 3 days off (moved Einheit).

    Work laps = every 2nd lap from the first one matching the rep duration (WU, (work, rec) x N, CD).
    Returns (activity_id | None, lap indexes | None).
    """
    ok = lambda t: t and abs(t - dur) <= LAP_TOL * dur
    first = None
    for off in (0, -1, 1, -2, 2, -3, 3):
        acts = con.execute(f"""
            SELECT id FROM activities WHERE sport='running'
              AND (start_time AT TIME ZONE '{TZ}')::date = ?::date + {off} ORDER BY timer_s DESC""", [day]).fetchall()
        for (aid,) in acts:
            if aid in used:
                continue
            first = first or (aid if off == 0 else None)
            laps = con.execute("SELECT lap_index, timer_s FROM laps WHERE activity_id=? ORDER BY lap_index",
                               [aid]).fetchall()
            step = 1 if reps == 1 else 2
            for k0 in range(1 if len(laps) > 1 else 0, len(laps)):
                idx = []
                for k in range(k0, len(laps), step):
                    if not ok(laps[k][1]) or len(idx) == reps:
                        break
                    idx.append(laps[k][0])
                if len(idx) >= max(1, round(reps * 0.6)):
                    used.add(aid)
                    return aid, idx
    return first, None


def rep_stats(con, aid: int, idx: list[int], lo: int | None, hi: int | None):
    rows = con.execute(f"""
        WITH l AS (SELECT lap_index, start_time s, start_time + to_seconds(timer_s) e, timer_s
                   FROM laps WHERE activity_id=? AND lap_index IN ({",".join(map(str, idx))})),
        r AS (SELECT l.lap_index, r.hr, r.speed, r.altitude, r.distance_m,
                     epoch(r.ts - l.s) / l.timer_s AS frac
              FROM records r JOIN l ON r.ts >= l.s AND r.ts < l.e WHERE r.activity_id=?)
        SELECT lap_index,
          sum(CASE WHEN frac>=0.5 THEN 1 END) n2,
          avg(CASE WHEN frac>=0.5 THEN hr END) hr2,
          median(CASE WHEN frac>=0.5 AND speed>1.5 THEN speed END) v2,
          (max(distance_m)-min(distance_m)) dist,
          arg_max(altitude, distance_m) - arg_min(altitude, distance_m) dalt,
          median(CASE WHEN hr BETWEEN ? AND ? AND speed>1.5 AND frac>=0.25 THEN speed END) v_band,
          count(CASE WHEN hr BETWEEN ? AND ? AND frac>=0.25 THEN 1 END) n_band
        FROM r GROUP BY 1 ORDER BY 1""", [aid, aid, lo or 0, hi or 999, lo or 0, hi or 999]).fetchall()
    lap = dict(con.execute(f"""SELECT lap_index, distance_m/timer_s FROM laps WHERE activity_id=?
                              AND lap_index IN ({",".join(map(str, idx))})""", [aid]).fetchall())
    out = []
    for li, n2, hr2, v2, dist, dalt, vb, nb in rows:
        out.append({"v": lap[li], "hr2": hr2, "v2": v2, "grade": (100 * dalt / dist) if dist and dalt is not None else None,
                        "v_band": vb, "n_band": nb})
    return out


def p(v: float | None) -> str:
    return fmt(1000 / 60 / v) if v else "–"


def ps(s: int | None) -> str:
    return f"{s // 60}:{s % 60:02d}" if s else "–"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--since", default="2025-01-01")
    ap.add_argument("--csv")
    a = ap.parse_args(argv)
    con = duckdb.connect(str(DB), read_only=True)
    rows, by_kind, used = [], {}, set()
    print(f"{'date':10} {'kind':16} {'plan':12} {'target':11} {'actual':7} {'@band':7} {'HR2':>4} "
          f"{'band':8} {'grade%':>6} {'verdict'}")
    for s in planned_sessions(a.since):
        aid, idx = work_laps(con, s["date"], s["reps"], s["dur"], used)
        plan_txt = f"{s['reps']}x{s['dur'] // 60 if s['dur'] >= 60 else s['dur']}{'min' if s['dur'] >= 60 else 's'}"
        target = f"{ps(s['t_fast'])}-{ps(s['t_slow'])}" if s["t_slow"] else "HR only"
        band = f"{s['hr_lo']}-{s['hr_hi']}" if s["hr_lo"] else "–"
        if not aid or not idx:
            print(f"{s['date']:10} {s['kind']:16} {plan_txt:12} {target:11} {'no run' if not aid else 'no laps'}")
            continue
        reps = rep_stats(con, aid, idx, s["hr_lo"], s["hr_hi"])
        v = st.mean(r["v"] for r in reps)
        hr2 = st.mean(r["hr2"] for r in reps if r["hr2"]) if any(r["hr2"] for r in reps) else None
        vb = [r["v_band"] for r in reps if r["v_band"] and r["n_band"] >= 15]
        v_band = st.median(vb) if vb else None
        grade = st.mean(r["grade"] for r in reps if r["grade"] is not None) if reps else None
        pace_s = 1000 / v
        verdict = []
        if s["t_slow"]:
            if pace_s < (s["t_fast"] or 0):
                verdict.append(f"faster {round(s['t_fast'] - pace_s)}s")
            elif pace_s > s["t_slow"]:
                verdict.append(f"slower {round(pace_s - s['t_slow'])}s")
            else:
                verdict.append("pace ok")
        if hr2 and s["hr_lo"]:
            verdict.append("HR low" if hr2 < s["hr_lo"] else "HR high" if hr2 > s["hr_hi"] else "HR ok")
        row = dict(s, aid=aid, n_reps=len(idx), pace=round(pace_s), hr2=round(hr2) if hr2 else None,
                   pace_band=round(1000 / v_band) if v_band else None,
                   grade=round(grade, 1) if grade is not None else None, verdict=" ".join(verdict))
        rows.append(row)
        by_kind.setdefault(s["kind"], []).append(row)
        print(f"{s['date']:10} {s['kind']:16} {plan_txt:12} {target:11} {p(v):7} {p(v_band):7} "
              f"{row['hr2'] or '–':>4} {band:8} {row['grade'] if row['grade'] is not None else '–':>6} {row['verdict']}")

    print("\nSummary per type (median over sessions; @band = pace while HR inside planned band, from 25 % into each rep)")
    print(f"{'kind':16} {'n':>2} {'target(last)':12} {'actual':7} {'@band':7} {'HR2':>4} {'faster/in/slower'}")
    for k, rs in sorted(by_kind.items()):
        tg = [r for r in rs if r["t_slow"]]
        last = tg[-1] if tg else None
        f = sum(1 for r in tg if r["t_fast"] and r["pace"] < r["t_fast"])
        sl = sum(1 for r in tg if r["pace"] > r["t_slow"])
        bands = [r["pace_band"] for r in rs if r["pace_band"]]
        hrs = [r["hr2"] for r in rs if r["hr2"]]
        print(f"{k:16} {len(rs):>2} {(ps(last['t_fast']) + '-' + ps(last['t_slow'])) if last else 'HR only':12} "
              f"{ps(round(st.median(r['pace'] for r in rs))):7} {ps(round(st.median(bands))) if bands else '–':7} "
              f"{round(st.median(hrs)) if hrs else '–':>4} {f}/{len(tg) - f - sl}/{sl}")
    if a.csv:
        import csv
        with open(a.csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
