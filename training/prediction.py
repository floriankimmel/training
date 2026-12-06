"""Race prediction files (`athlete/race-predictions/`): fixed template v1 + format lint.

Template: `.claude/skills/race-prediction/template.md`. Every file of the template starts with
MARKER; files without it are legacy (pre-template) and skipped. The lint checks structure *and*
arithmetic (pace = time / distance, splits add up to the predicted time, Trend row = Prognose),
so the coach's weekly predictions stay comparable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import course

MARKER = "<!-- race-prediction v1 -->"
DIR = "race-predictions"
FILENAME_RE = re.compile(r"race-prediction-([a-z0-9]+(?:-[a-z0-9]+)*)-week-(\d{2})-(\d{4})\.md")
# Lenient (legacy names, any case/digits in slug, 1-2 digit week): for readers listing files, not for the lint.
NAME_RE = re.compile(r"race-prediction-(.+?)-week-(\d+)-(\d{4})\.md")
H1_RE = re.compile(r"# Race Prediction — (.+) — W(\d{2}) (\d{4})")
SECTIONS = ["Eckdaten", "Prognose", "Fitness-Basis", "Streckenprofil", "Pacing-Plan",
            "Verpflegung", "Trend", "Trainingslücken"]
FIELDS = ["Erstellt", "Rennen", "Renndatum", "Tage bis Rennen", "Distanz", "Höhenmeter",
          "Höhenquelle", "Modus", "Readiness"]
SOURCES = ("GPX + Gelände", "GPX", "Gelände", "Race-Datei (geschätzt)")
MODES = ("Zielrennen", "Referenz")
SCENARIOS = ("Konservativ", "Ambitioniert")
HEADERS = {
    "Eckdaten": "| Feld | Wert |",
    "Prognose": "| Szenario | Zielzeit | Ø Pace | HF-Deckel |",
    "Streckenprofil": "| Abschnitt | km | +hm | −hm | Ø Steigung |",
    "Pacing-Plan": "| Abschnitt | km | Konservativ | Ambitioniert | Zone | Taktik |",
    "Trend": "| Woche | Konservativ | Ambitioniert | Δ Ambitioniert |",
}
# Optional table in ## Verpflegung (races > 90 min): g KH per section, timed on the conservative splits.
CARBS_HEADER = "| Abschnitt | km | Ankunft (Konservativ) | g KH | Σ g KH |"
TIME_RE = re.compile(r"\d+:[0-5]\d:[0-5]\d")
PACE_RE = re.compile(r"\d+:[0-5]\d/km")
KM_RE = re.compile(r"(\d+(?:\.\d+)?)–(\d+(?:\.\d+)?)")
SPLIT_RE = re.compile(r"(\d+:[0-5]\d/km) · (\d+:[0-5]\d:[0-5]\d)")
PACE_TOL_S = 2            # Ø Pace vs. Zielzeit / Distanz
SPLIT_TOL_S = 60          # last split vs. Zielzeit
KM_TOL = 0.1


def secs(t: str) -> int:
    h, m, s = (int(x) for x in t.split(":"))
    return h * 3600 + m * 60 + s


def parse_name(name: str) -> tuple[str, int, int] | None:
    """`race-prediction-<slug>-week-WW-YYYY.md` -> (slug, week, year); None if the name does not fit."""
    m = NAME_RE.fullmatch(name)
    return (m.group(1), int(m.group(2)), int(m.group(3))) if m else None


@dataclass
class Doc:
    title: re.Match | None
    sections: dict[str, str]      # H2 title -> body
    order: list[str]


def parse(md: str) -> Doc:
    body = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    title = next((H1_RE.fullmatch(ln.strip()) for ln in body.splitlines() if ln.startswith("# ")), None)
    parts = re.split(r"(?m)^## (.+?)\s*$", body)
    sections = {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}
    return Doc(title, sections, [parts[i] for i in range(1, len(parts) - 1, 2)])


def table(body: str) -> tuple[str | None, list[list[str]]]:
    """First markdown table in `body`: (header line normalised, rows as cell lists)."""
    lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    if len(lines) < 2:
        return None, []
    header = "| " + " | ".join(c.strip() for c in lines[0].strip("|").split("|")) + " |"
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in lines[2:]]
    return header, rows


def _hm(s: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"\+(\d+) / [−-](\d+) hm", s)
    return (int(m.group(1)), int(m.group(2))) if m else None


def check(md: str, name: str | None = None) -> list[str]:
    """Format findings for one prediction file (empty = valid)."""
    if not md.startswith(MARKER):
        return [f"first line must be '{MARKER}'"]
    out: list[str] = []
    doc = parse(md)
    if not doc.title:
        out.append("H1 must be '# Race Prediction — <Rennen> — WNN YYYY'")
    if name:
        fm = FILENAME_RE.fullmatch(name)
        if not fm:
            out.append("filename must be race-prediction-<slug>-week-WW-YYYY.md")
        elif doc.title and (fm.group(2), fm.group(3)) != (doc.title.group(2), doc.title.group(3)):
            out.append(f"filename week {fm.group(2)}-{fm.group(3)} ≠ H1 W{doc.title.group(2)} {doc.title.group(3)}")
    if doc.order != SECTIONS:
        out.append(f"H2 sections must be exactly {SECTIONS} (found {doc.order})")
    if re.search(r"\bTODO\b|<[A-Za-zÄÖÜäöü…][^<>\n]*>",re.sub(r"<!--.*?-->", "", md, flags=re.S)):
        out.append("unfilled placeholder (TODO or <…>) left in the file")
    for sec in SECTIONS:
        if sec in doc.sections and sec not in HEADERS and not re.search(r"(?m)^\s*[-*] \S", doc.sections[sec]):
            out.append(f"## {sec}: needs at least one bullet")

    tables = {}
    for sec, want in HEADERS.items():
        if sec not in doc.sections:
            continue
        head, rows = table(doc.sections[sec])
        if head != want:
            out.append(f"## {sec}: table header must be '{want}' (found {head!r})")
        elif not rows:
            out.append(f"## {sec}: table has no rows")
        else:
            tables[sec] = rows

    # ---- Eckdaten
    meta = {r[0]: r[1] for r in tables.get("Eckdaten", []) if len(r) >= 2}
    if "Eckdaten" in tables:
        missing = [f for f in FIELDS if f not in meta]
        if missing:
            out.append(f"## Eckdaten: missing fields {missing}")
    created = race_day = None
    try:
        created = date.fromisoformat(meta.get("Erstellt", ""))
    except ValueError:
        if "Erstellt" in meta:
            out.append("Erstellt must be YYYY-MM-DD")
    mode = meta.get("Modus", "")
    if "Modus" in meta and mode not in MODES:
        out.append(f"Modus must be one of {MODES}")
    if "Renndatum" in meta:
        if meta["Renndatum"] == "—" and mode == "Referenz":
            if meta.get("Tage bis Rennen") != "—":
                out.append("Referenz without Renndatum: Tage bis Rennen must be '—'")
        else:
            try:
                race_day = date.fromisoformat(meta["Renndatum"])
            except ValueError:
                out.append("Renndatum must be YYYY-MM-DD ('—' only in Modus Referenz)")
    if created and race_day and meta.get("Tage bis Rennen") != str((race_day - created).days):
        out.append(f"Tage bis Rennen must be {(race_day - created).days} (Renndatum − Erstellt)")
    if created and doc.title:
        iso = created.isocalendar()
        if (iso.week, iso.year) != (int(doc.title.group(2)), int(doc.title.group(3))):
            out.append(f"H1 week W{doc.title.group(2)} {doc.title.group(3)} ≠ ISO week of Erstellt (W{iso.week:02d} {iso.year})")
    dist = None
    if "Distanz" in meta:
        m = re.fullmatch(r"(\d+(?:\.\d+)?) km", meta["Distanz"])
        dist = float(m.group(1)) if m else None
        if dist is None:
            out.append("Distanz must be '<n> km' (e.g. 34.0 km)")
    hm = _hm(meta.get("Höhenmeter", ""))
    if "Höhenmeter" in meta and not hm:
        out.append("Höhenmeter must be '+<n> / −<n> hm'")
    if "Höhenquelle" in meta and not meta["Höhenquelle"].startswith(SOURCES):
        out.append(f"Höhenquelle must start with one of {SOURCES}")
    if "Readiness" in meta and not re.match(r"(GREEN|AMBER|RED|—)\b", meta["Readiness"]):
        out.append("Readiness must start with GREEN | AMBER | RED | —")

    # ---- Prognose
    goal: dict[str, int] = {}
    rows = tables.get("Prognose", [])
    if rows and [r[0] for r in rows] != list(SCENARIOS):
        out.append(f"## Prognose: rows must be exactly {list(SCENARIOS)}")
    for r in rows:
        if len(r) != 4 or r[0] not in SCENARIOS:
            continue
        if not TIME_RE.fullmatch(r[1]) or not PACE_RE.fullmatch(r[2]):
            out.append(f"## Prognose {r[0]}: Zielzeit H:MM:SS and Ø Pace M:SS/km required")
            continue
        goal[r[0]] = secs(r[1])
        if dist and abs(course.parse_pace(r[2]) - goal[r[0]] / dist) > PACE_TOL_S:
            out.append(f"## Prognose {r[0]}: Ø Pace {r[2]} ≠ {r[1]} / {dist} km ({course.fmt_pace(goal[r[0]] / dist)})")
        if not re.search(r"\bZ[1-5]\b", r[3]):
            out.append(f"## Prognose {r[0]}: HF-Deckel must name a zone (Z1..Z5)")
    if len(goal) == 2 and goal["Konservativ"] <= goal["Ambitioniert"]:
        out.append("## Prognose: Konservativ must be slower than Ambitioniert")
    if "Prognose" in doc.sections and not re.search(r"\*\*Empfehlung:\*\* *\S", doc.sections["Prognose"]):
        out.append("## Prognose: '**Empfehlung:** …' line missing")

    # ---- Streckenprofil + Pacing-Plan
    prof = tables.get("Streckenprofil", [])
    kms: list[tuple[float, float]] = []
    for r in prof:
        m = KM_RE.fullmatch(r[1]) if len(r) == 5 else None
        if not m or not re.fullmatch(r"\d+", r[2]) or not re.fullmatch(r"\d+", r[3]) \
                or not re.fullmatch(r"[−-]?\d+(?:\.\d)? %", r[4]):
            out.append(f"## Streckenprofil row {r[0] if r else '?'}: expected 'a–b' km, +hm, −hm ints, 'x.x %'")
            continue
        kms.append((float(m.group(1)), float(m.group(2))))
    if kms and len(kms) == len(prof):
        if kms[0][0] != 0 or any(abs(a[1] - b[0]) > 1e-9 for a, b in zip(kms, kms[1:])):
            out.append("## Streckenprofil: km ranges must start at 0 and be contiguous")
        if dist and abs(kms[-1][1] - dist) > KM_TOL:
            out.append(f"## Streckenprofil: ends at {kms[-1][1]} km, Distanz is {dist} km")
        if hm:
            up = sum(int(r[2]) for r in prof)
            if abs(up - hm[0]) > max(5, 0.05 * hm[0]):
                out.append(f"## Streckenprofil: Σ +hm {up} ≠ Höhenmeter +{hm[0]}")
    plan = tables.get("Pacing-Plan", [])
    if plan and prof:
        if [(r[0], r[1]) for r in plan] != [(r[0], r[1]) for r in prof]:
            out.append("## Pacing-Plan: Abschnitt/km columns must match ## Streckenprofil")
        for i, sc in enumerate(SCENARIOS, start=2):
            last = -1
            for r in plan:
                m = SPLIT_RE.fullmatch(r[i]) if len(r) == 6 else None
                if not m:
                    out.append(f"## Pacing-Plan {r[0]} {sc}: expected 'M:SS/km · H:MM:SS'")
                    break
                t = secs(m.group(2))
                if t <= last:
                    out.append(f"## Pacing-Plan {sc}: arrival times must increase ({r[0]})")
                    break
                last = t
            else:
                if sc in goal and abs(last - goal[sc]) > SPLIT_TOL_S:
                    out.append(f"## Pacing-Plan {sc}: finish {course.fmt_time(last)} ≠ Prognose {course.fmt_time(goal[sc])}")
        for r in plan:
            if len(r) == 6 and (not re.search(r"\bZ[1-5]\b", r[4]) or not r[5]):
                out.append(f"## Pacing-Plan {r[0]}: Zone (Z1..Z5) and Taktik required")

    # ---- Verpflegung (optional table)
    head, carbs = table(doc.sections.get("Verpflegung", ""))
    if head:
        out += _check_carbs(head, carbs, prof, plan)

    # ---- Trend
    trend = tables.get("Trend", [])
    for r in trend:
        if len(r) != 4 or not re.fullmatch(r"W\d{2} \d{4}", r[0]) or not TIME_RE.fullmatch(r[1]) \
                or not TIME_RE.fullmatch(r[2]) or not re.fullmatch(r"—|[+−-]\d+:[0-5]\d", r[3]):
            out.append(f"## Trend row {r[0] if r else '?'}: expected 'WNN YYYY | H:MM:SS | H:MM:SS | ±M:SS or —'")
    if trend and doc.title and len(goal) == 2:
        me = f"W{doc.title.group(2)} {doc.title.group(3)}"
        row = next((r for r in trend if r[0] == me), None)
        if not row:
            out.append(f"## Trend: row for {me} missing")
        elif len(row) == 4 and (row[1], row[2]) != (course.fmt_time(goal["Konservativ"]), course.fmt_time(goal["Ambitioniert"])):
            out.append(f"## Trend {me}: times must equal ## Prognose")
    return out


def _check_carbs(head: str, rows: list[list[str]], prof: list[list[str]], plan: list[list[str]]) -> list[str]:
    if head != CARBS_HEADER:
        return [f"## Verpflegung: table header must be '{CARBS_HEADER}' (found {head!r})"]
    if not rows:
        return ["## Verpflegung: table has no rows"]
    out: list[str] = []
    if prof and [(r[0], r[1]) for r in rows] != [(r[0], r[1]) for r in prof]:
        out.append("## Verpflegung: Abschnitt/km columns must match ## Streckenprofil")
    arrivals = [m.group(2) for r in plan if len(r) == 6 and (m := SPLIT_RE.fullmatch(r[2]))]
    total = 0
    for i, r in enumerate(rows):
        if len(r) != 5 or not TIME_RE.fullmatch(r[2]) or not r[3].isdigit() or not r[4].isdigit():
            out.append(f"## Verpflegung row {r[0] if r else '?'}: expected 'H:MM:SS | <g> | <Σ g>'")
            break
        if i < len(arrivals) and r[2] != arrivals[i]:
            out.append(f"## Verpflegung {r[0]}: Ankunft {r[2]} ≠ Pacing-Plan Konservativ {arrivals[i]}")
        total += int(r[3])
        if int(r[4]) != total:
            out.append(f"## Verpflegung {r[0]}: Σ g KH must be {total}")
            break
    return out


def files(root: Path) -> tuple[list[Path], list[Path]]:
    """(template files, legacy files) in <athlete>/race-predictions/."""
    all_ = sorted((root / DIR).glob("*.md")) if (root / DIR).is_dir() else []
    v1 = [p for p in all_ if p.read_text(encoding="utf-8").startswith(MARKER)]
    return v1, [p for p in all_ if p not in v1]


def check_dir(root: Path) -> tuple[list[str], int, int]:
    """Findings over all template files: (findings 'file: msg', n template files, n legacy files)."""
    v1, legacy = files(root)
    hits = [f"{p.name}: {h}" for p in v1 for h in check(p.read_text(encoding="utf-8"), p.name)]
    return hits, len(v1), len(legacy)


def trend_rows(root: Path, race: str) -> list[str]:
    """Trend table rows from earlier template files of the same race (H1 race name), oldest first."""
    pts = []
    for p in files(root)[0]:
        doc = parse(p.read_text(encoding="utf-8"))
        if not doc.title or doc.title.group(1) != race:
            continue
        _, rows = table(doc.sections.get("Prognose", ""))
        t = {r[0]: r[1] for r in rows if len(r) >= 2}
        if all(TIME_RE.fullmatch(t.get(s, "")) for s in SCENARIOS):
            pts.append((int(doc.title.group(3)), int(doc.title.group(2)), t["Konservativ"], t["Ambitioniert"]))
    out, prev = [], None
    for y, w, k, a in sorted(pts):
        delta = "—" if prev is None else _delta(secs(a) - prev)
        out.append(f"| W{w:02d} {y} | {k} | {a} | {delta} |")
        prev = secs(a)
    return out


def _delta(d: int) -> str:
    sign = "+" if d > 0 else ("−" if d < 0 else "+")
    return f"{sign}{abs(d) // 60}:{abs(d) % 60:02d}"
