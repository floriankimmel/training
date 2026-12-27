"""Saison · Rennen screen: target race, archive, season timeline, next 8 weeks, repo status.

Reads living docs (STATUS.md, STATUS-log.md, races/, calendar.md, build plan, injuries.md,
benchmarks.md) and reuses training.context / injuries / plan / lint for the domain rules.
Everything degrades: a missing file or DB yields empty lists / null, never an exception.

Annual Training Plan (timeline): window = global ?range= back, but at least MIN_BACK_DAYS, plus AHEAD_WEEKS
ahead, in whole ISO weeks. Per week: planned minutes (trainings/week-*.md) vs. recorded minutes (DB), actual
TRIMP (training/load.py) and planned TRIMP = planned run/bike minutes × that sport's TRIMP per minute over
the last TRIMP_RATE_DAYS (same projection as training/plangate.py, rate window = CTL window). PMC over the window.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from .. import benchmarks, context, injuries, lint, load, pace, plan, prediction, rules, zones
from ..view import range_days
from .dashboard import resting_hr
from .plan import ACTIVITY_KIND, LOCAL_DAY, NOT_FRAGMENT

STALE_DAYS = 30
MIN_BACK_DAYS = 182     # Saison shows at least ~6 months back …
AHEAD_WEEKS = 17        # … and ~4 months ahead
TRIMP_RATE_DAYS = 42    # TRIMP/min per sport for the planned-TRIMP projection
PMC_WARMUP_DAYS = 120
# zones.md only changes on a new test, not on a schedule (scripts/lint.sh excludes it from staleness).
LIVING_DOCS = [
    ("STATUS.md", True), ("STATUS-log.md", True), ("injuries.md", True), ("benchmarks.md", True),
    ("athlete.md", True), ("calendar.md", True), ("strength-plan.md", True), ("zones.md", False),
    ("fueling.md", False), ("races/candidates-2027.md", False),
]
_ISO = re.compile(r"(\d{4}-\d{2}-\d{2})")
_MONTHS_EN = ["january", "february", "march", "april", "may", "june", "july", "august",
              "september", "october", "november", "december"]
_EN_DATE = re.compile(r"(" + "|".join(_MONTHS_EN) + r")\s+(\d{1,2}),?\s+(\d{4})", re.I)
_LOG = re.compile(r"^- (\d{4}-\d{2}-\d{2})(?:\s+(\d{1,2}:\d{2}))?\s*\((.*)\)\s*$")
_WEEK_TOKEN = re.compile(r"\b(?:K?W)\s?(\d{1,2})\b")


# ------------------------------------------------------------------ small helpers

def _iso(s: str) -> date | None:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def parse_date(text: str) -> date | None:
    """First ISO or English 'March 22, 2026' date in text."""
    m = _ISO.search(text or "")
    if m:
        return _iso(m.group(1))
    m = _EN_DATE.search(text or "")
    if m:
        try:
            return date(int(m.group(3)), _MONTHS_EN.index(m.group(1).lower()) + 1, int(m.group(2)))
        except ValueError:
            return None
    return None


def _plain(md: str) -> str:
    """Strip bold/code/link markup for one-line labels."""
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md)
    return re.sub(r"[*`]", "", s).strip()


def _clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def last_updated(md: str) -> tuple[date | None, str]:
    """(date, rest-of-line note) from the first 'Last updated' line."""
    for line in md.splitlines():
        if "last updated" in line.lower():
            m = _ISO.search(line)
            if not m:
                return None, ""
            note = _plain(line[m.end():]).strip(" ()—-:")
            return _iso(m.group(1)), _clip(note, 140)
    return None, ""


def _field(md: str, name: str) -> str | None:
    m = re.search(rf"\*\*{name}[^*]*\*\*:\s*(.+)", md)
    return m.group(1).strip() if m else None


def _first_num(text: str | None) -> float | None:
    if not text or text.strip().upper().startswith("TBD"):
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)", text or "")
    return float(m.group(1).replace(",", ".")) if m else None


# ------------------------------------------------------------------ races

def parse_race_file(md: str, fname: str, today: date) -> dict:
    title = md.splitlines()[0].lstrip("# ").strip() if md.strip() else fname
    title = re.sub(r"\s*-\s*(CURRENT RACE|COMPLETED)\s*$", "", title, flags=re.I)
    raw_date = _field(md, "Date") or ""
    d = parse_date(raw_date)
    dist = _first_num(_field(md, "Distance"))
    vert = _first_num(_field(md, "Elevation Gain"))
    sm = re.search(r"^>\s*\*\*Status\*\*:\s*(.+)$", md, re.M)
    status = _clip(_plain(sm.group(1)), 220) if sm else ""
    result = _field(md, "Result")
    low = (status + " " + (result or "") + " " + md[:300]).lower()
    if "dns" in low or "did not start" in low:
        outcome = "dns"
    elif "kein start" in low:
        outcome = "kein Start"
    elif "completed" in low:
        outcome = "finished"
    elif d and d >= today:
        outcome = "geplant"
    elif d is None:
        outcome = "offen"
    else:
        outcome = "vorbei"
    return {
        "file": fname, "name": title, "date": d.isoformat() if d else None, "rawDate": _plain(raw_date),
        "distanceKm": dist, "vertHm": int(vert) if vert is not None else None,
        "status": status, "result": _clip(_plain(result), 160) if result else None, "outcome": outcome,
        "daysToGo": (d - today).days if d else None,
    }


def current_race(root: Path, today: date) -> dict | None:
    """races/current-race-*.md (symlink) first; else the STATUS.md '**Race**:' line; else None."""
    hits = sorted((root / "races").glob("current-race-*.md")) if (root / "races").is_dir() else []
    for p in hits:
        try:
            md = p.read_text(encoding="utf-8")
        except OSError:
            continue
        r = parse_race_file(md, p.resolve().name, today)
        goal = _field(md, "Goal time") or _field(md, "Goal")
        r["goal"] = _plain(goal) if goal else None
        r["source"] = p.name
        return r
    status = (root / "STATUS.md")
    r = context.parse_race(status.read_text(encoding="utf-8"), today) if status.is_file() else None
    if r:
        return {"file": "STATUS.md", "name": r.name, "date": r.day, "rawDate": r.day, "distanceKm": r.distance_km,
                "vertHm": r.vert_hm, "status": "", "result": None, "outcome": "geplant",
                "daysToGo": r.days_to_go, "goal": r.goal, "source": "STATUS.md"}
    return None


def archive(root: Path, today: date) -> list[dict]:
    d = root / "races"
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.md")):
        if p.name.startswith("current-race-") or p.name.startswith("candidates"):
            continue
        out.append(parse_race_file(p.read_text(encoding="utf-8"), p.name, today))
    return sorted(out, key=lambda r: r["date"] or r["file"][:4] + "-12-31", reverse=True)


def md_table(md: str, after: str | None = None) -> list[list[str]]:
    """Rows (cells) of the first markdown table (after a heading containing `after`), header row first."""
    lines = md.splitlines()
    if after:
        idx = next((i for i, ln in enumerate(lines) if ln.startswith("#") and after.lower() in ln.lower()), None)
        if idx is None:
            return []
        lines = lines[idx + 1:]
    rows, started = [], False
    for ln in lines:
        s = ln.strip()
        if s.startswith("|"):
            started = True
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            rows.append(cells)
        elif started:
            break
    return rows


def race_results(bench_md: str) -> list[dict]:
    rows = md_table(bench_md, "Race Results")
    out = []
    for r in rows[1:]:
        if len(r) >= 4 and _ISO.search(r[0]):
            out.append({"date": r[0], "race": _plain(r[1]), "distance": _plain(r[2]), "time": _plain(r[3]),
                        "notes": _plain(r[4]) if len(r) > 4 else ""})
    return out


def candidates(md: str) -> dict:
    rows = md_table(md)
    dl = re.search(r"Entscheidungsfrist\*?\*?:\s*\**\s*(\d{4}-\d{2}-\d{2})", md)
    items = [{"name": _plain(r[0]), "date": _plain(r[1]), "demand": _plain(r[2]),
              "weeks": _plain(r[3]) if len(r) > 3 else "", "note": _plain(r[4]) if len(r) > 4 else ""}
             for r in rows[1:] if len(r) >= 3]
    return {"deadline": dl.group(1) if dl else None, "items": items}


def status_target(status_md: str) -> list[str]:
    """Bullets under '## Current Target' (mode text when no race is active)."""
    m = re.search(r"^## Current Target\s*\n(.*?)(?=^## |\Z)", status_md, re.M | re.S)
    if not m:
        return []
    return [_plain(ln[2:]) for ln in m.group(1).splitlines() if ln.startswith("- ")]


def status_next(status_md: str) -> list[str]:
    m = re.search(r"\*\*Next\*\*:\s*(.+?)(?=\n- \*\*|\n\n|\Z)", status_md, re.S)
    if not m:
        return []
    text = " ".join(m.group(1).split())
    parts = re.split(r"\s*\(\d\)\s*", text)
    return [_plain(p).rstrip(",") for p in parts if p.strip()]


# ------------------------------------------------------------------ calendar / build plan / injuries

def calendar_events(md: str) -> list[dict]:
    """Rows of the 'Upcoming Events' table that carry at least one ISO date."""
    out = []
    for r in md_table(md, "Upcoming Events")[1:]:
        ds = _ISO.findall(r[0]) if r else []
        if not ds:
            continue
        out.append({"start": ds[0], "end": ds[-1], "type": _plain(r[1]) if len(r) > 1 else "",
                    "location": _plain(r[2]) if len(r) > 2 else "", "running": _plain(r[3]) if len(r) > 3 else "",
                    "strength": _plain(r[4]) if len(r) > 4 else "", "notes": _plain(r[5]) if len(r) > 5 else ""})
    return out


def calendar_note(md: str) -> str:
    """The notes cell of a placeholder row ('— | — | …') — e.g. 'no known events until year end'."""
    for r in md_table(md, "Upcoming Events")[1:]:
        if r and not _ISO.search(r[0]) and len(r) > 5 and r[5].strip("— "):
            return _plain(r[5])
    return ""


def build_blocks(root: Path) -> list[dict]:
    """Macro-table rows as dated week blocks (year from the build-plan file name)."""
    d = root / "plans"
    out = []
    for p in sorted(d.glob("build-plan-*.md")) if d.is_dir() else []:
        ym = re.search(r"(\d{4})", p.name)
        if not ym:
            continue
        md = p.read_text(encoding="utf-8")
        rows = [(int(wk.group(1)), r) for r in md_table(md, "Macro Table")[1:]
                if r and len(r) >= 6 and (wk := re.match(r"W(\d+)", r[0]))]
        for (week, r), year in zip(rows, context.week_years([w for w, _ in rows], int(ym.group(1)))):
            mon = plan.week_monday(year, week)
            out.append({"week": week, "year": year, "start": mon.isoformat(),
                        "end": (mon + timedelta(days=6)).isoformat(), "phase": _plain(r[2]),
                        "longRun": _plain(r[3]), "vert": _plain(r[4]), "focus": _plain(r[6]) if len(r) > 6 else "",
                        "plan": p.name})
    return out


def injury_list(md: str, today: date) -> list[dict]:
    parsed = {i.title: i for i in injuries.parse(md)}
    out = []
    for sec in re.split(r"^## ", md, flags=re.M)[1:]:
        title = sec.splitlines()[0].strip()
        if not re.match(r"\d{4}", title):
            continue
        body = sec.split("\n", 1)[1].split("\n---")[0].strip() if "\n" in sec else ""
        inj = parsed.get(title)
        st = re.search(r"^- \*\*Status\*\*:(.*)$", body, re.M)
        ret = [ln for ln in body.splitlines() if re.match(r"- \*\*Return", ln)]
        around = re.search(r"^- \*\*Around\*\*:\s*(.*)$", body, re.M)
        out.append({
            "title": title,
            "onset": inj.onset.isoformat() if inj else None,
            "end": inj.end.isoformat() if inj and inj.end else None,
            "active": bool(inj and inj.end is None),
            "around": _plain(around.group(1)) if around else None,
            "status": _clip(_plain(st.group(1)), 200) if st else "",
            "returnMd": "\n".join(ret),
            "md": body,
            "days": ((inj.end or today) - inj.onset).days if inj else None,
        })
    return out


def patterns_md(md: str) -> str:
    m = re.search(r"^## Recurring Patterns[^\n]*\n(.*)", md, re.M | re.S)
    return m.group(1).strip() if m else ""


# ------------------------------------------------------------------ plans

def _week_summary(w: plan.Week) -> dict:
    runs = [e for d in w.days for e in d.einheiten if e.kind == "run"]
    kinds: dict[str, int] = {}
    mins: dict[str, int] = {}
    for d in w.days:
        for e in d.einheiten:
            if e.kind and e.kind != "rest":
                kinds[e.kind] = kinds.get(e.kind, 0) + 1
                mins[e.kind] = mins.get(e.kind, 0) + (e.minutes or 0)
    mon = plan.week_monday(w.year, w.week)
    title = re.sub(r"^Week \d+,\s*\d{4}\s*[—-]\s*", "", w.title).strip()
    return {
        "year": w.year, "week": w.week, "start": mon.isoformat(), "end": (mon + timedelta(days=6)).isoformat(),
        "title": title, "legacy": w.legacy, "runMin": mins.get("run", 0), "runs": len(runs),
        "longRunMin": max((e.minutes or 0 for e in runs), default=0) or None,
        "counts": kinds, "minutes": mins, "problems": w.problems,
    }


def plan_weeks(root: Path) -> list[dict]:
    out = []
    for y, k in plan.list_weeks(root):
        w = plan.load_week(y, k, root)
        if w:
            out.append(_week_summary(w))
    return out


def week_mentions(texts: dict[str, str], weeks: set[int]) -> dict[int, list[dict]]:
    """Lines in living docs that name an upcoming 'W50' / 'KW50' → short snippets per week."""
    out: dict[int, list[dict]] = {}
    for src, md in texts.items():
        for ln in md.splitlines():
            s = ln.strip()
            if not s or s.startswith("|---") or s.startswith("<!--"):
                continue
            for m in _WEEK_TOKEN.finditer(s):
                wk = int(m.group(1))
                if wk not in weeks or (wk < 10 and not m.group(0).startswith("KW") and len(m.group(1)) < 2):
                    continue
                plain = _plain(s.lstrip("-> "))
                i = plain.find(m.group(0))
                lo = max(0, i - 60)
                snip = ("…" if lo else "") + _clip(plain[lo:], 150)
                lst = out.setdefault(wk, [])
                if not any(x["text"] == snip for x in lst):
                    lst.append({"source": src, "text": snip})
    return out


def upcoming_weeks(today: date, n: int, blocks: list[dict], events: list[dict], weeks: list[dict],
                   mentions: dict[int, list[dict]]) -> list[dict]:
    mon0 = plan.monday_of(today)
    by_week = {(w["year"], w["week"]): w for w in weeks}
    out = []
    for i in range(n):
        mon = mon0 + timedelta(weeks=i)
        sun = mon + timedelta(days=6)
        y, k, _ = mon.isocalendar()
        blk = next((b for b in blocks if b["year"] == y and b["week"] == k), None)
        ev = [e for e in events if e["start"] <= sun.isoformat() and e["end"] >= mon.isoformat()]
        out.append({
            "year": y, "week": k, "start": mon.isoformat(), "end": sun.isoformat(), "current": i == 0,
            "block": blk, "events": ev, "plan": by_week.get((y, k)), "mentions": mentions.get(k, [])[:4],
        })
    return out


# ------------------------------------------------------------------ status / docs / lint

def status_log(md: str, n: int = 12) -> list[dict]:
    out = []
    for ln in md.splitlines():
        m = _LOG.match(ln.strip())
        if m:
            out.append({"date": m.group(1), "time": m.group(2), "text": m.group(3).strip()})
            if len(out) >= n:
                break
    return out


def status_body(md: str) -> str:
    """STATUS.md without its H1, the intro blockquote, the Last-updated line and the footer."""
    lines = []
    for ln in md.splitlines():
        if ln.startswith("# ") or ln.startswith(">") or "last updated" in ln.lower():
            continue
        if ln.strip() == "---":
            break
        lines.append(ln)
    return "\n".join(lines).strip()


def doc_freshness(root: Path, today: date) -> list[dict]:
    out = []
    for rel, scheduled in LIVING_DOCS:
        p = root / rel
        if not p.is_file():
            out.append({"file": rel, "date": None, "ageDays": None, "stale": None, "note": "fehlt",
                        "scheduled": scheduled})
            continue
        md = p.read_text(encoding="utf-8")
        if rel == "STATUS-log.md":
            log = status_log(md, 1)
            d, note = (_iso(log[0]["date"]), "neuester Eintrag") if log else (None, "")
        else:
            d, note = last_updated(md)
        age = (today - d).days if d else None
        out.append({"file": rel, "date": d.isoformat() if d else None, "ageDays": age,
                    "stale": (age > STALE_DAYS) if (age is not None and scheduled) else (None if age is None else False),
                    "note": note, "scheduled": scheduled})
    return out


def _check(group: str, name: str, status: str, msgs: list[str]) -> dict:
    return {"group": group, "name": name, "status": status, "messages": msgs}


def _rules_check(group: str, name: str, hits: list[rules.Hit], cfg: dict) -> dict:
    status = "err" if any(h.level == "error" for h in hits) else "warn" if hits else "ok"
    return _check(group, name, status, [rules.line(h, cfg) for h in hits] or ["alle Regeln eingehalten"])


def lint_checks(root: Path, today: date, con, docs: list[dict]) -> list[dict]:
    """scripts/lint.sh checks, in-process. Schedule check skipped (needs the schedule backend, up to 60 s)."""
    out = []
    # 1. current-race symlink
    rd = root / "races"
    cr = sorted(rd.glob("current-race-*.md")) if rd.is_dir() else []
    if not cr:
        out.append(_check("Repo", "current-race Symlink", "ok", ["kein aktives Zielrennen"]))
    elif len(cr) > 1:
        out.append(_check("Repo", "current-race Symlink", "err", [f"{len(cr)} current-race-Dateien"]))
    elif cr[0].is_symlink():
        ok = cr[0].exists()
        out.append(_check("Repo", "current-race Symlink", "ok" if ok else "err",
                          [f"{cr[0].name} → {cr[0].resolve().name}" + ("" if ok else " (kaputt)")]))
    else:
        out.append(_check("Repo", "current-race Symlink", "warn", [f"{cr[0].name} ist keine Symlink"]))
    # 2. living-doc rules from rules.toml (staleness: section 4 covers more docs)
    try:
        cfg = rules.load(root)
        hits = [h for h in rules.check_text(cfg, root, today) if h.rule != "docs-fresh"]
        out.append(_rules_check("Doku", "Regeln Doku", hits, cfg))
    except rules.RuleError as e:
        cfg = None
        out.append(_check("Doku", "Regeln Doku", "err", [str(e)]))
    # 4. staleness
    stale = [f"{d['file']} {d['ageDays']} Tage alt" for d in docs if d["stale"]]
    missing = [f"{d['file']} ohne Datum" for d in docs if d["scheduled"] and d["date"] is None]
    out.append(_check("Doku", f"Frische (≤{STALE_DAYS} Tage)", "warn" if stale or missing else "ok",
                      stale + missing or ["alle gepflegten Docs frisch"]))
    # 5. STATUS-log vs STATUS
    sd = next((d["date"] for d in docs if d["file"] == "STATUS.md"), None)
    ld = next((d["date"] for d in docs if d["file"] == "STATUS-log.md"), None)
    if sd and ld and ld < sd:
        out.append(_check("Doku", "STATUS-log aktuell", "err", [f"neuester Log-Eintrag {ld} älter als STATUS {sd}"]))
    else:
        out.append(_check("Doku", "STATUS-log aktuell", "ok", [f"neuester Eintrag {ld or '–'}"]))
    # 6. training.lint
    weeks = [w for w in (plan.load_week(y, k, root) for y, k in plan.list_weeks(root)) if w]
    if not weeks:
        out.append(_check("Plan", "Wochenplan-Format", "warn", ["keine trainings/week-*.md"]))
        return out
    week = weeks[-1]
    read = lambda rel: (root / rel).read_text(encoding="utf-8") if (root / rel).is_file() else ""  # noqa: E731
    if week.legacy:
        out.append(_check("Plan", "Wochenplan-Format", "warn", [f"W{week.week:02d} ist Legacy-Plan"]))
    else:
        hits = lint.check_plan_problems(week)
        out.append(_check("Plan", "Wochenplan-Format", "err" if hits else "ok", hits or [f"W{week.week:02d} sauber"]))
        if cfg:
            out.append(_rules_check("Plan", "Regeln Wochenplan", rules.check_plan(weeks, cfg), cfg))
        hits = lint.check_kraft_travel(weeks, read("calendar.md"))
        out.append(_check("Plan", "Kraft vs. Reisetage", "err" if hits else "ok", hits or ["keine Kraft an Reisetagen"]))
        hits = lint.check_calendar(read("calendar.md"))
        out.append(_check("Plan", "Kalender-Tabelle", "err" if hits else "ok", hits or ["vollständig und sortiert"]))
        sp_md = read("strength-plan.md")
        prog_file = lint.strength_program_file(sp_md)
        hits = lint.check_strength_pointer(week, sp_md, read(prog_file)) if prog_file else []
        out.append(_check("Plan", "Kraft-Pointer vs. Wochenplan", "err" if hits else "ok",
                          hits or ["Pointer, Plan und Programm stimmen"]))
    if con is None:
        out.append(_check("DB", "Schwellen-Trend vs. DuckDB", "skip", ["DB nicht verfügbar"]))
    else:
        try:
            trend = benchmarks.load_trend(root)
            since = (date.fromisoformat(trend.rows[-1]["month"] + "-01")
                     if trend and trend.rows and trend.rows[-1]["month"] else None)
            hits = benchmarks.check_trend(trend, pace.pace_in_zone(con, benchmarks.ZONE, since=since))
            out.append(_check("DB", "Schwellen-Trend vs. DuckDB", "warn" if hits else "ok",
                              hits or ["benchmarks.md-Trend aktuell"]))
        except Exception as e:  # noqa: BLE001
            out.append(_check("DB", "Schwellen-Trend vs. DuckDB", "skip", [f"{type(e).__name__}: {e}"]))
    out.append(_check("Plan", "Schedule vs. Plan", "skip", ["nur in scripts/lint.sh (Schedule-Backend)"]))
    return out


def counts(root: Path, ctx) -> dict:
    def n(rel: str, pat: str) -> int:
        d = root / rel
        return len(list(d.glob(pat))) if d.is_dir() else 0

    db = {}
    r = ctx.rows("""SELECT count(*) AS activities,
                           count(*) FILTER (WHERE sport = 'running') AS runs,
                           count(*) FILTER (WHERE sport = 'cycling') AS rides,
                           min(start_time)::date AS first, max(start_time) AS last FROM activities""")
    if r:
        db = r[0]
    m = ctx.rows("SELECT count(*) AS days, max(day) AS last FROM daily_metrics")
    rec = ctx.rows("SELECT count(*) AS n FROM records")
    return {
        "plans": n("trainings", "week-*.md"), "feedback": n("feedback", "feedback-*.md"),
        "metrics": n("metrics", "metrics-*.md"), "racePredictions": n("race-predictions", "*.md"),
        "races": n("races", "*.md"), "adr": n("docs/adr", "*.md"),
        "activities": db.get("activities"), "runs": db.get("runs"), "rides": db.get("rides"),
        "firstActivity": db.get("first"), "lastActivity": db.get("last"),
        "metricDays": m[0]["days"] if m else None, "lastMetricDay": m[0]["last"] if m else None,
        "records": rec[0]["n"] if rec else None,
    }


def race_predictions(root: Path) -> list[dict]:
    d = root / "race-predictions"
    out = []
    for p in sorted(d.glob("*.md"), reverse=True) if d.is_dir() else []:
        m = prediction.parse_name(p.name)
        md = p.read_text(encoding="utf-8")
        h1 = next((ln.lstrip("# ").strip() for ln in md.splitlines() if ln.startswith("# ")), p.stem)
        pred = (re.search(r"Predicted time:\s*\**\s*(\d+:\d\d(?:\s*[-–]\s*\d+:\d\d)?)", md)
                or re.search(r"Target\**:?\s*\**\s*(\d+:\d\d(?::\d\d)?)", md))
        out.append({"file": p.name, "title": _plain(h1),
                    "race": m[0].replace("-", " ") if m else p.stem,
                    "week": m[1] if m else None, "year": m[2] if m else None,
                    "prediction": pred.group(1).strip(" *") if pred else None})
    return out


# ------------------------------------------------------------------ view

def timeline_window(today: date, rng: str | None) -> tuple[date, date, bool]:
    """(Monday start, Sunday end, widened) — widened = range was shorter than MIN_BACK_DAYS."""
    days = range_days(rng)
    start = today - timedelta(days=max(days, MIN_BACK_DAYS))
    start = plan.monday_of(start)
    mon = plan.monday_of(today)
    return start, mon + timedelta(weeks=AHEAD_WEEKS, days=6), days < MIN_BACK_DAYS


def trimp_rates(rows: list[tuple[date, str, float, float]], start: date, end: date) -> dict[str, float]:
    """TRIMP per recorded minute for run/bike over [start, end]; sports with < 30 min are left out."""
    t: dict[str, float] = {}
    m: dict[str, float] = {}
    for d, sp, tr, mins in rows:
        if start <= d <= end and sp in ("run", "bike"):
            t[sp] = t.get(sp, 0.0) + tr
            m[sp] = m.get(sp, 0.0) + mins
    return {sp: t[sp] / m[sp] for sp in t if m[sp] >= 30}


def planned_trimp(run_min: float, bike_min: float, rates: dict[str, float]) -> float | None:
    """Projected TRIMP of planned minutes; None when a planned sport has no rate."""
    if (run_min and "run" not in rates) or (bike_min and "bike" not in rates) or not (run_min or bike_min):
        return None
    return round(run_min * rates.get("run", 0.0) + bike_min * rates.get("bike", 0.0))


def _actual_minutes(ctx, start: date, end: date) -> dict[str, dict[str, float]]:
    """{iso day: {kind: minutes}} of recorded activities (GPS fragments dropped)."""
    out: dict[str, dict[str, float]] = {}
    for r in ctx.rows(f"""SELECT {LOCAL_DAY}::varchar AS day, {ACTIVITY_KIND} AS kind, sum(timer_s) / 60.0 AS min
                          FROM activities WHERE {LOCAL_DAY} BETWEEN ? AND ? AND {NOT_FRAGMENT} GROUP BY 1, 2""",
                      [start, end]):
        out.setdefault(r["day"], {})[r["kind"]] = float(r["min"] or 0)
    return out


def week_bars(start: date, end: date, today: date, weeks: list[dict], actual: dict[str, dict[str, float]],
              trimp: dict[date, float], rates: dict[str, float]) -> list[dict]:
    """One row per ISO week in [start, end]: plan vs. recorded minutes, actual and planned TRIMP."""
    by_week = {(w["year"], w["week"]): w for w in weeks}
    out = []
    mon = start
    while mon <= end:
        sun = mon + timedelta(days=6)
        y, k, _ = mon.isocalendar()
        w = by_week.get((y, k))
        mins = w["minutes"] if w else {}
        act: dict[str, float] = {}
        for i in range(7):
            for kind, v in actual.get((mon + timedelta(days=i)).isoformat(), {}).items():
                act[kind] = act.get(kind, 0.0) + v
        future = mon > today
        out.append({
            "year": y, "week": k, "start": mon.isoformat(), "end": sun.isoformat(),
            "current": mon <= today <= sun, "future": future,
            "hasPlan": w is not None, "title": w["title"] if w else "", "counts": w["counts"] if w else {},
            "plannedRunMin": mins.get("run", 0), "plannedBikeMin": mins.get("bike", 0),
            "plannedMin": sum(mins.get(x, 0) for x in ("run", "bike", "strength")),
            "actualRunMin": round(act.get("run", 0)), "actualBikeMin": round(act.get("bike", 0)),
            "actualStrengthMin": round(act.get("strength", 0)),
            "actualMin": round(sum(act.get(x, 0) for x in ("run", "bike", "strength"))),
            "trimp": None if future else round(sum(trimp.get(mon + timedelta(days=i), 0.0) for i in range(7))),
            "plannedTrimp": planned_trimp(mins.get("run", 0), mins.get("bike", 0), rates) if w else None,
        })
        mon += timedelta(weeks=1)
    return out


def load_window(ctx, start: date, end: date) -> tuple[list[dict], dict[date, float], dict[str, float]]:
    """(PMC rows start..min(today, end), daily TRIMP, TRIMP/min rates) — one records scan."""
    if ctx.con is None:
        return [], {}, {}
    last = min(ctx.today, end)
    warm = start - timedelta(days=PMC_WARMUP_DAYS)
    try:
        rows = load.daily_trimp(ctx.con, warm, last, resting_hr(ctx, last), float(zones.hr_max(ctx.root)))
    except Exception:  # noqa: BLE001 — board renders without load
        return [], {}, {}
    daily = load.per_day(rows)
    rates = trimp_rates(rows, last - timedelta(days=TRIMP_RATE_DAYS - 1), last)
    return load.pmc(daily, start, last, warmup_from=warm), daily, rates


def view(ctx, **params) -> dict:
    root, today = ctx.root, ctx.today
    rng = params.get("range") or ""
    status_md = ctx.read("STATUS.md")
    cal_md = ctx.read("calendar.md")
    inj_md = ctx.read("injuries.md")
    bench_md = ctx.read("benchmarks.md")
    cand_md = ctx.read("races/candidates-2027.md")

    race = current_race(root, today)
    races = archive(root, today)
    upcoming_races = sorted([r for r in races if r["date"] and r["date"] >= today.isoformat()], key=lambda r: r["date"])
    blocks = build_blocks(root)
    events = calendar_events(cal_md)
    inj = injury_list(inj_md, today)
    weeks = plan_weeks(root)
    y, k, _ = today.isocalendar()
    cur_block = next((b for b in blocks if b["year"] == y and b["week"] == k), None)

    nxt = {((today - timedelta(days=today.weekday())) + timedelta(weeks=i)).isocalendar()[1] for i in range(8)}
    mentions = week_mentions({"STATUS.md": status_md, "zones.md": ctx.read("zones.md"),
                              "candidates-2027.md": cand_md, "calendar.md": cal_md}, nxt)

    t0, t1, widened = timeline_window(today, rng)
    pmc, daily_trimp, rates = load_window(ctx, t0, t1)
    within = lambda a, b: a and b and a <= t1.isoformat() and b >= t0.isoformat()  # noqa: E731
    tl_races = [{"date": r["date"], "name": r["name"], "outcome": r["outcome"]} for r in races if within(r["date"], r["date"])]
    docs = doc_freshness(root, today)

    st_date, st_note = last_updated(status_md)
    return {
        "today": today.isoformat(),
        "isoWeek": k,
        "race": race,
        "nextRace": upcoming_races[0] if upcoming_races else None,
        "mode": status_target(status_md),
        "next": status_next(status_md),
        "phase": cur_block,
        "candidates": candidates(cand_md),
        "races": races,
        "raceResults": race_results(bench_md),
        "racePredictions": race_predictions(root),
        "timeline": {
            "start": t0.isoformat(), "end": t1.isoformat(),
            "range": {"key": rng or "90d", "days": range_days(rng), "widened": widened,
                      "backDays": max(range_days(rng), MIN_BACK_DAYS), "aheadWeeks": AHEAD_WEEKS},
            "bars": week_bars(t0, t1, today, weeks, _actual_minutes(ctx, t0, t1), daily_trimp, rates),
            "trimpRates": {k: round(v, 2) for k, v in rates.items()},
            "pmc": pmc,
            "blocks": [b for b in blocks if within(b["start"], b["end"])],
            "weeks": [{"start": w["start"], "end": w["end"], "week": w["week"], "title": w["title"], "runMin": w["runMin"],
                       "counts": w["counts"]} for w in weeks if within(w["start"], w["end"])],
            "races": tl_races,
            "events": [e for e in events if within(e["start"], e["end"])],
            "injuries": [{"title": i["title"], "start": i["onset"], "end": i["end"] or today.isoformat(), "active": i["active"]}
                         for i in inj if i["onset"] and within(i["onset"], i["end"] or today.isoformat())],
        },
        "upcoming": upcoming_weeks(today, 8, blocks, events, weeks, mentions),
        "calendarNote": calendar_note(cal_md),
        "status": {
            "md": status_body(status_md), "lastUpdated": st_date.isoformat() if st_date else None,
            "note": st_note, "ageDays": (today - st_date).days if st_date else None,
            "stale": ((today - st_date).days > STALE_DAYS) if st_date else None,
            "log": status_log(ctx.read("STATUS-log.md"), 12),
        },
        "docs": docs,
        "lint": lint_checks(root, today, ctx.con, docs),
        "counts": counts(root, ctx),
        "planProblems": [{"week": w["week"], "year": w["year"], "problems": w["problems"]} for w in weeks if w["problems"]],
        "injuries": inj,
        "injuryPatterns": patterns_md(inj_md),
    }
