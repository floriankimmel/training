"""Kraft screen: digitized strength program position (athlete-chosen, optional), the current week's exercise grid, planned vs. done.

Program pointer = strength-plan.md marker `strength-pointer` (same regex as training.lint).
Done = DB Kraft sessions (sport generic or training/strength_training, >= 300 s — same filter as
webview getWeekStrength). Planned = Kraft/footwork Einheiten from trainings/week-*.md (training.plan).
Weekly planned-vs-done covers the global ?range= in whole weeks (weeks_for; at least MIN_WEEKS).
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .. import lint, plan
from ..view import range_days
from .season import _plain, last_updated

from ..config import TZ  # noqa: E402  (athlete/config.toml → timezone)
MIN_WEEKS = 4
MAX_WEEKS = 104
MIN_SECS = 300
from ..lint import DEFAULT_PROGRAM_FILE, POINTER_RE as _POINTER, strength_program_file  # noqa: E402
_PROGRAMS = {"first-class": "First Class", "master-class": "Master Class"}
_PAGE = re.compile(r"\(S\.(\d+)\)")
STRENGTH_WHERE = f"""(sport = 'generic' OR (sport = 'training' AND sub_sport = 'strength_training'))
      AND coalesce(sub_sport, 'generic') IN ('generic', 'strength_training') AND timer_s >= {MIN_SECS}"""
MOBILITY_WHERE = "sub_sport IN ('yoga', 'pilates') AND timer_s >= 300"


def parse_pointer(md: str) -> dict | None:
    m = _POINTER.search(md)
    if not m:
        return None
    return {"program": m.group(1), "programName": _PROGRAMS.get(m.group(1), m.group(1)),
            "week": int(m.group(2)), "calendarWeek": int(m.group(3)),
            "file": m.group(4) or DEFAULT_PROGRAM_FILE}


def program_sections(program_md: str, name: str) -> list[dict]:
    """'## Woche …' sections of one program (`# First Class…` / `# Master Class…`)."""
    body = next((p for p in re.split(r"(?m)^# (?=First Class|Master Class)", program_md) if p.startswith(name)), "")
    out = []
    for sec in re.split(r"(?m)^## ", body)[1:]:
        head, _, rest = sec.partition("\n")
        hm = re.match(r"Woche (\d+)(?:\s*(?:und|/)\s*(\d+))?", head)
        if not hm:
            continue
        lo, hi = int(hm.group(1)), int(hm.group(2) or hm.group(1))
        page = re.search(r"\(S\.(\d+)\)", head)
        title = re.sub(r"^Woche [\d\s/und]+[—-]\s*", "", head).strip()
        out.append({"lo": lo, "hi": hi, "heading": head.strip(), "title": _plain(re.sub(r"\s*\(.*?\)", "", title)),
                    "page": page.group(1) if page else None, "md": rest.split("\n---")[0].strip()})
    return out


def parse_grid(md: str) -> dict:
    """Exercise table → days (columns) with slots; methods line ('Day methods: …') if present."""
    rows = []
    for ln in md.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(cells)
    methods: dict[str, str] = {}
    mm = re.search(r"Day methods:\s*(.+)", md)
    if mm:
        for part in mm.group(1).split("·"):
            k, _, v = part.partition("=")
            t = re.match(r"\s*Tag\s*(\d)", k)
            if t:
                methods[t.group(1)] = v.strip()
    if len(rows) < 2:
        return {"days": [], "methods": methods}
    header, body = rows[0], rows[1:]
    days = []
    for ci in range(1, len(header)):
        hm = re.match(r"Tag\s*(\d)\s*(.*)", header[ci])
        tag = hm.group(1) if hm else str(ci)
        slots = []
        for r in body:
            cell = r[ci] if ci < len(r) else ""
            if not cell or cell in ("—", "-"):
                continue
            items = [x.strip() for x in re.split(r"\s+·\s+", cell) if x.strip()]
            slots.append({"slot": r[0], "items": [
                {"name": _plain(re.sub(r"^\d\.\s*", "", _PAGE.sub("", it))).strip(), "page": (_PAGE.search(it) or [None, None])[1]}
                for it in items]})
        days.append({"tag": tag, "label": (hm.group(2).strip() if hm else header[ci]), "method": methods.get(tag),
                     "slots": slots})
    return {"days": days, "methods": methods}


def current_program_text(md: str) -> str:
    m = re.search(r"^- \*\*Current program week[^\n]*", md, re.M)
    return m.group(0)[2:] if m else ""


def advance_rule(md: str) -> str:
    m = re.search(r"^- \*\*Advance rule\*\*:\s*(.+)$", md, re.M)
    return m.group(1).strip() if m else ""


def weeks_for(rng: str | None) -> int:
    """Whole weeks shown for a ?range= key (90d → 13, 7d → MIN_WEEKS)."""
    return max(MIN_WEEKS, min(MAX_WEEKS, -(-range_days(rng) // 7)))


def _iso_week_key(d: date) -> tuple[int, int]:
    y, k, _ = d.isocalendar()
    return y, k


def view(ctx, **params) -> dict:
    today = ctx.today
    rng = params.get("range") or ""
    n_weeks = weeks_for(rng)
    sp_md = ctx.read("strength-plan.md")
    prog_file = strength_program_file(sp_md)
    prog_md = ctx.read(prog_file) if prog_file else ""
    pointer = parse_pointer(sp_md)
    sections = program_sections(prog_md, pointer["programName"]) if pointer else []
    cur = next((s for s in sections if pointer and s["lo"] <= pointer["week"] <= s["hi"]), None)
    nxt_week = pointer["week"] + 1 if pointer else None
    nxt = next((s for s in sections if nxt_week and s["lo"] <= nxt_week <= s["hi"]), None)
    upd, upd_note = last_updated(sp_md)

    # --- DB sessions
    mon0 = today - timedelta(days=today.weekday())
    first = mon0 - timedelta(weeks=n_weeks - 1)
    sessions = ctx.rows(f"""
        SELECT (start_time AT TIME ZONE '{TZ}')::date AS day, strftime(start_time AT TIME ZONE '{TZ}', '%H:%M') AS time,
               round(timer_s / 60, 1) AS min, avg_hr AS "avgHr", max_hr AS "maxHr", calories AS kcal,
               sport, sub_sport AS "subSport"
        FROM activities WHERE {STRENGTH_WHERE}
          AND (start_time AT TIME ZONE '{TZ}')::date >= ?
        ORDER BY start_time DESC""", [first - timedelta(weeks=4)])
    mobility = ctx.rows(f"""
        SELECT (start_time AT TIME ZONE '{TZ}')::date AS day, round(timer_s / 60, 1) AS min, sub_sport AS "subSport"
        FROM activities WHERE {MOBILITY_WHERE} AND (start_time AT TIME ZONE '{TZ}')::date >= ?""", [first])
    allyear = ctx.rows(f"""
        SELECT count(*) AS n, round(sum(timer_s) / 60) AS min FROM activities
        WHERE {STRENGTH_WHERE} AND (start_time AT TIME ZONE '{TZ}')::date >= ?""", [date(today.year, 1, 1)])

    # --- planned Einheiten per day
    planned: list[dict] = []
    for y, k in plan.list_weeks(ctx.root):
        if plan.week_monday(y, k) < first - timedelta(weeks=4):
            continue
        w = plan.load_week(y, k, ctx.root)
        if not w:
            continue
        for d in w.days:
            for e in d.einheiten:
                if e.kind in ("strength", "footwork"):
                    planned.append({"date": d.date, "kind": e.kind, "title": e.title, "minutes": e.minutes,
                                    "tag": e.strength_tag, "pageRefs": e.page_refs, "body": e.body})

    done_days = {}
    for s in sessions:
        done_days.setdefault(s["day"].isoformat() if hasattr(s["day"], "isoformat") else str(s["day"]), []).append(s)

    weekly = []
    for i in range(n_weeks):
        mon = first + timedelta(weeks=i)
        sun = mon + timedelta(days=6)
        lo, hi = mon.isoformat(), sun.isoformat()
        ss = [s for d, lst in done_days.items() if lo <= d <= hi for s in lst]
        pl = [p for p in planned if lo <= p["date"] <= hi]
        mob = [m for m in mobility if lo <= str(m["day"]) <= hi]
        y, k = _iso_week_key(mon)
        weekly.append({
            "year": y, "week": k, "start": lo, "current": mon == mon0,
            "done": len(ss), "doneMin": round(sum(float(s["min"] or 0) for s in ss)),
            "planned": sum(1 for p in pl if p["kind"] == "strength"),
            "plannedMin": sum(p["minutes"] or 0 for p in pl if p["kind"] == "strength"),
            "footworkPlanned": sum(1 for p in pl if p["kind"] == "footwork"),
            "mobility": len(mob), "mobilityMin": round(sum(float(m["min"] or 0) for m in mob)),
        })

    # --- planned Kraft days with done flag (current + last plan weeks)
    for p in planned:
        hit = done_days.get(p["date"], [])
        p["done"] = bool(hit) if p["kind"] == "strength" else None
        p["doneMin"] = round(sum(float(h["min"] or 0) for h in hit)) if hit and p["kind"] == "strength" else None
        p["past"] = p["date"] < today.isoformat()

    this_week = [p for p in planned if mon0.isoformat() <= p["date"] <= (mon0 + timedelta(days=6)).isoformat()]
    if not any(p["kind"] == "strength" for p in this_week):
        # Monday before planning: show the latest week that has Kraft
        dates = sorted({p["date"] for p in planned if p["kind"] == "strength"})
        if dates:
            last_mon = date.fromisoformat(dates[-1]) - timedelta(days=date.fromisoformat(dates[-1]).weekday())
            this_week = [p for p in planned if last_mon.isoformat() <= p["date"] <= (last_mon + timedelta(days=6)).isoformat()]

    # --- per Tag: last time done (the "number to beat": duration + days since)
    by_tag: dict[str, dict] = {}
    for p in sorted(planned, key=lambda x: x["date"], reverse=True):
        if p["kind"] != "strength" or not p["tag"] or not p["done"] or p["tag"] in by_tag:
            continue
        hit = done_days.get(p["date"], [])
        by_tag[p["tag"]] = {"tag": p["tag"], "title": p["title"], "date": p["date"],
                            "daysAgo": (today - date.fromisoformat(p["date"])).days,
                            "min": round(sum(float(h["min"] or 0) for h in hit)),
                            "avgHr": hit[0]["avgHr"] if hit else None}

    done_total = sum(w["done"] for w in weekly)
    plan_total = sum(w["planned"] for w in weekly)
    recent = [dict(s, day=str(s["day"])) for s in sessions[:20]]
    latest = plan.latest_week(ctx.root)
    pointer_check = []
    if latest:
        w = plan.load_week(*latest, ctx.root)
        if w and not w.legacy:
            pointer_check = lint.check_strength_pointer(w, sp_md, prog_md)

    return {
        "today": today.isoformat(),
        "pointer": pointer,
        "pointerCheck": pointer_check,
        "lastUpdated": upd.isoformat() if upd else None, "lastUpdatedNote": upd_note,
        "currentText": current_program_text(sp_md),
        "advanceRule": advance_rule(sp_md),
        "blocks": [{k: s[k] for k in ("lo", "hi", "title", "page")} for s in sections],
        "current": dict(cur, grid=parse_grid(cur["md"])) if cur else None,
        "next": ({k: nxt[k] for k in ("lo", "hi", "title", "page", "heading")} | {"week": nxt_week} if nxt else None),
        "weekly": weekly,
        "sessions": recent,
        "thisWeek": [{k: v for k, v in p.items() if k != "body"} | {"md": p["body"]} for p in this_week],
        "lastByTag": sorted(by_tag.values(), key=lambda x: x["tag"]),
        "totals": {
            "weeks": n_weeks, "done": done_total, "planned": plan_total,
            "min": sum(w["doneMin"] for w in weekly),
            "avgPerWeek": round(done_total / n_weeks, 1),
            "yearN": allyear[0]["n"] if allyear else None, "yearMin": allyear[0]["min"] if allyear else None,
            "lastSession": recent[0]["day"] if recent else None,
            "daysSinceLast": (today - date.fromisoformat(recent[0]["day"])).days if recent else None,
        },
        "range": {"key": rng or "90d", "days": range_days(rng), "weeks": n_weeks},
        "dbOk": ctx.con is not None,
    }
