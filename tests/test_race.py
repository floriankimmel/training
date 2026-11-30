from datetime import date
from pathlib import Path

import pytest

from training import course, prediction, race

FIX = Path(__file__).parent / "fixtures" / "athlete"
NAME = "race-prediction-referenz-10k-flach-week-49-2026.md"
GOOD = (FIX / prediction.DIR / NAME).read_text(encoding="utf-8")
TEMPLATE = (Path(__file__).parents[1] / ".claude" / "skills" / "race-prediction" / "template.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ template lint

def test_example_prediction_is_valid():
    assert prediction.check(GOOD, NAME) == []


def test_unfilled_template_fails():
    hits = prediction.check(TEMPLATE, "template.md")
    assert any("placeholder" in h for h in hits)
    assert any("H1" in h for h in hits)


def test_legacy_files_skipped_and_dir_clean():
    hits, n_v1, _ = prediction.check_dir(FIX)
    assert (hits, n_v1) == ([], 1)


@pytest.mark.parametrize("old,new,msg", [
    ("<!-- race-prediction v1 -->\n", "", "first line"),
    ("| Konservativ | 0:58:25 | 5:50/km |", "| Konservativ | 0:58:25 | 5:40/km |", "Ø Pace 5:40/km"),
    ("| 2 Flach | 5.0–10.0 | 5:50/km · 0:58:25", "| 2 Flach | 5.0–10.0 | 5:50/km · 0:52:25", "finish 0:52:25"),
    ("| W49 2026 | 0:58:25 | 0:55:04 |", "| W49 2026 | 0:59:25 | 0:55:04 |", "times must equal"),
    ("## Verpflegung\n", "## Fueling\n", "H2 sections"),
    ("Z4 (≤170)", "TODO", "placeholder"),
    ("| Konservativ | 0:58:25 | 5:50/km | Z3 (≤160) |", "| Konservativ | 0:55:00 | 5:30/km | Z3 (≤160) |",
     "Konservativ must be slower"),
    ("| Erstellt | 2026-11-30 |", "| Erstellt | 2026-12-07 |", "ISO week of Erstellt"),
    ("| Modus | Referenz |", "| Modus | Zielrennen |", "Renndatum must be"),
    ("| Höhenquelle | Race-Datei (geschätzt) |", "| Höhenquelle | Strava |", "Höhenquelle"),
    ("| 2 Flach | 5.0–10.0 | 25 |", "| 2 Flach | 5.5–10.0 | 25 |", "contiguous"),
    ("| 1 Flach | 0.0–5.0 | 25 | 25 |", "| 1 Flach | 0.0–5.0 | 125 | 25 |", "Σ +hm"),
    ("- Unter 60 min: nur Wasser, kein Gel\n", "Nur Wasser.\n", "## Verpflegung: needs at least one bullet"),
    ("**Empfehlung:** Konservativ", "Konservativ", "Empfehlung"),
])
def test_lint_catches(old, new, msg):
    assert old in GOOD
    hits = prediction.check(GOOD.replace(old, new), NAME)
    assert any(msg in h for h in hits), hits


def test_filename_week_must_match_h1():
    hits = prediction.check(GOOD, NAME.replace("week-49", "week-48"))
    assert any("filename week 48-2026" in h for h in hits)


def test_race_day_countdown():
    md = GOOD.replace("| Renndatum | — |", "| Renndatum | 2027-03-21 |").replace("| Modus | Referenz |", "| Modus | Zielrennen |")
    assert any("Tage bis Rennen must be 111" in h for h in prediction.check(md, NAME))
    assert prediction.check(md.replace("| Tage bis Rennen | — |", "| Tage bis Rennen | 111 |"), NAME) == []


def test_trend_rows_from_existing_predictions():
    assert prediction.trend_rows(FIX, "Referenz 10 km flach") == ["| W49 2026 | 0:58:25 | 0:55:04 | — |"]
    assert prediction.trend_rows(FIX, "other race") == []


# ------------------------------------------------------------------ course + elevation

def _gpx(points, ele=None) -> str:
    body = "".join(
        f'<trkpt lat="{a}" lon="{b}">' + (f"<ele>{ele[i]}</ele>" if ele and ele[i] is not None else "") + "</trkpt>"
        for i, (a, b) in enumerate(points))
    return f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{body}</trkseg></trk></gpx>'


LINE = [(48.0 + k * 0.001, 16.0) for k in range(41)]           # ~111 m per step, ~4.45 km


def test_parse_gpx_distance():
    pts = course.parse_gpx(_gpx(LINE))
    assert pts[-1].dist == pytest.approx(4447, rel=0.01)
    assert all(p.ele is None for p in pts)


def test_fill_elevation_from_terrain_only_where_missing():
    asked = []

    def dem(coords):
        asked.extend(coords)
        return [100 + (lat - 48.0) * 1e4 for lat, _ in coords]  # 10 m per 0.0001° step (~90 %, synthetic)

    dense = [(48.0 + k * 0.0001, 16.0) for k in range(401)]       # ~11 m per step
    pts = course.parse_gpx(_gpx(dense, [100.0] + [None] * 399 + [500.0]))
    n = course.fill_elevation(pts, dem)
    assert 0 < n < 120 and len(asked) == n         # one lookup per ~50 m, rest interpolated
    assert (48.0, 16.0) not in asked               # known points never re-queried
    assert pts[200].ele == pytest.approx(300, abs=0.5)


def test_profile_source_labels():
    flat = lambda coords: [200.0] * len(coords)  # noqa: E731
    assert course.from_gpx(_gpx(LINE, [200.0] * 41), flat).source == "GPX"
    assert course.from_gpx(_gpx(LINE, [200.0] + [None] * 40), flat).source == "GPX + Gelände"
    assert course.from_gpx(_gpx(LINE), flat).source == "Gelände"


def test_segments_split_at_summit():
    up_down = [100 + 10 * min(k, 40 - k) for k in range(41)]    # 200 hm up, 200 down
    p = course.from_gpx(_gpx(LINE, up_down), lambda c: [])
    segs = course.segments(p)
    assert [s.kind for s in segs] == ["Anstieg", "Abstieg"]
    up, down = p.gain_loss()
    assert up == pytest.approx(200, abs=15) and down == pytest.approx(200, abs=15)


def test_synthetic_profile_even_splits_and_gain():
    p = course.synthetic(10, 50)
    assert p.gain_loss()[0] == pytest.approx(50, abs=1)
    assert [round(p.dists[s.b] / 1000, 1) for s in course.segments(p)] == [5.0, 10.0]


def test_gap_factor():
    assert course.gap_factor(0) == pytest.approx(1.0)
    assert course.gap_factor(0.10) > 1.5
    assert course.gap_factor(-0.10) == course.DOWNHILL_FLOOR


# ------------------------------------------------------------------ render -> lint round trip

def test_rendered_tables_pass_lint_once_filled():
    p = course.synthetic(21.1, 400)
    out = race.render(p, 6 * 60, 5 * 60 + 40)
    blocks = {b.split("\n", 1)[0]: b.split("\n", 1)[1] for b in out.split("## ")[1:]}
    prog_rows = [r for r in blocks["Prognose"].splitlines() if r.startswith("| Ko") or r.startswith("| Am")]
    k, a = (r.split(" | ")[1] for r in prog_rows)
    md = "\n".join([
        prediction.MARKER, "# Race Prediction — Test HM — W49 2026", "",
        "## Eckdaten", "", "| Feld | Wert |", "|---|---|",
        "| Erstellt | 2026-11-30 |", "| Rennen | Test HM |", "| Renndatum | 2026-12-31 |", "| Tage bis Rennen | 31 |",
        *[ln for ln in blocks["Eckdaten (Auszug)"].splitlines() if ln.startswith("|")],
        "| Modus | Zielrennen |", "| Readiness | GREEN |", "",
        "## Prognose", blocks["Prognose"].replace("TODO", "Z3 (≤160)"), "**Empfehlung:** Konservativ.", "",
        "## Fitness-Basis", "", "- x", "",
        "## Streckenprofil", blocks["Streckenprofil"],
        "## Pacing-Plan", blocks["Pacing-Plan"].replace("TODO | TODO", "Z2 | locker"), "",
        "## Verpflegung", "", "- 60 g/h", "",
        "## Trend", "", prediction.HEADERS["Trend"], "|---|---|---|---|", f"| W49 2026 | {k} | {a} | — |", "",
        "## Trainingslücken", "", "- y", ""])
    assert prediction.check(md, "race-prediction-test-hm-week-49-2026.md") == []


# ------------------------------------------------------------------ auto paces from Pace in Zone

def test_zone_paces_measured_and_estimated(seed_db):
    seed_db.add_run(1, "2026-11-20T08:00:00", 1800, 135, 1000 / 390)   # Z1, 6:30/km, 30 min
    zp = race.zone_paces(seed_db.con, date(2026, 11, 30))
    assert zp["Z1"][0] == pytest.approx(390, abs=1)
    assert zp["Z2"][0] == pytest.approx(375, abs=1) and "geschätzt" in zp["Z2"][1]
    assert zp["Z4"][0] == pytest.approx(345, abs=1)


def test_zone_paces_without_data(seed_db):
    with pytest.raises(LookupError):
        race.zone_paces(seed_db.con, date(2026, 11, 30))


def test_auto_paces_band_by_duration():
    zp = {"Z1": (390.0, ""), "Z2": (375.0, ""), "Z3": (360.0, ""), "Z4": (345.0, "")}
    cons, amb, notes = race.auto_paces(course.synthetic(10, 0), zp)        # ~1 h -> Z3/Z4
    assert (cons, amb) == (360.0, 345.0) and "Z3" in notes[0]
    cons, amb, _ = race.auto_paces(course.synthetic(42.2, 0), zp)         # > 2:30 -> Z1/Z2
    assert (cons, amb) == (390.0, 375.0)
    zp["Z2"] = (386.0, "")
    assert race.auto_paces(course.synthetic(42.2, 0), zp)[1] == 380.0     # min spread 10 s/km
