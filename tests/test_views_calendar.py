from datetime import date

from training.view import ViewCtx, run
from training.views import calendar as cal

PLAN = """# Week 48, 2026

## Monday, 2026-11-23
### Tempo Z2 — 45min 🏃
- 10min Warmup

## Tuesday, 2026-11-24
### Footwork — 10min 🦶

## Wednesday, 2026-11-25
### Rad — 60min 🚴

## Thursday, 2026-11-26
### ~~Kraft Tag 1 — 30min 🏋️~~

## Sunday, 2026-11-29
### Long Run — 90min 🏃
"""

FEEDBACK = """# Feedback W48

## 2026-11-25 - Rad - Wednesday Analyse
### 🎯 **Bewertung: B+**
Gut gemacht.
"""


def _root(tmp_path):
    (tmp_path / "trainings").mkdir()
    (tmp_path / "trainings" / "week-48-2026.md").write_text(PLAN, encoding="utf-8")
    (tmp_path / "feedback").mkdir()
    (tmp_path / "feedback" / "feedback-48-2026.md").write_text(FEEDBACK, encoding="utf-8")
    (tmp_path / "zones.md").write_text("", encoding="utf-8")
    (tmp_path / "calendar.md").write_text(
        "## Upcoming Events\n\n| Dates | Type | Location | Running | Strength | Notes |\n|---|---|---|---|---|---|\n"
        "| 2026-11-24 – 2026-11-26 | Work trip | Göteborg | AM | none | x |\n", encoding="utf-8")
    (tmp_path / "injuries.md").write_text(
        "# Injuries\n\n## 2026 — Toe\n- **Onset**: 2026-10-20\n- **Status**: resolved (as of 2026-11-03)\n",
        encoding="utf-8")
    return tmp_path


def test_month_helpers():
    t = date(2026, 11, 29)
    assert cal.parse_month("2026-02", t) == date(2026, 2, 1)
    assert cal.parse_month("junk", t) == date(2026, 11, 1)
    assert cal.parse_month(None, t) == date(2026, 11, 1)
    assert cal.shift_month(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert cal.shift_month(date(2026, 12, 1), 1) == date(2027, 1, 1)
    # Nov 2026: Sun 1st … Mon 30th → Mon Oct 26 … Sun Dec 6
    assert cal.grid_bounds(date(2026, 11, 1)) == (date(2026, 10, 26), date(2026, 12, 6))


def test_sport_filter_keys():
    assert cal.keep("footwork", "other") and not cal.keep("footwork", "run")
    assert cal.keep("bike", "all") and cal.keep("bike", "bike")


def test_einheit_compliance():
    e = {"kind": "run", "cancelled": False, "minutes": 45, "activityIds": [1]}
    assert cal.einheit_compliance(e, 46, "2026-11-23", "2026-11-29") == "green"
    assert cal.einheit_compliance({**e, "activityIds": []}, None, "2026-11-23", "2026-11-29") == "red"
    assert cal.einheit_compliance({**e, "activityIds": []}, None, "2026-11-30", "2026-11-29") == "planned"
    assert cal.einheit_compliance({**e, "activityIds": []}, None, "2026-11-29", "2026-11-29") == "planned"
    assert cal.einheit_compliance({**e, "activityIds": [], "byFeedback": True}, None, "2026-11-23", "2026-11-29") == "green"
    assert cal.einheit_compliance({**e, "kind": "footwork"}, None, "2026-11-23", "2026-11-29") is None
    assert cal.einheit_compliance({**e, "cancelled": True}, None, "2026-11-23", "2026-11-29") is None


def test_bars_clip_and_open_end():
    out = cal.bars([{"start": "2026-10-01", "end": None}, {"start": "2026-12-20", "end": "2026-12-21"}],
                   date(2026, 10, 26), date(2026, 12, 6))
    assert out == [{"start": "2026-10-26", "end": "2026-12-06"}]


def test_readiness_mix():
    assert cal.readiness_mix(["GREEN", None, "RED", "GREEN"]) == {"GREEN": 2, "AMBER": 0, "RED": 1, "none": 1}


def test_view_without_db(tmp_path):
    out = cal.view(ViewCtx(root=_root(tmp_path), con=None, today=date(2026, 11, 29)), month="2026-11")
    assert out["label"] == "November 2026" and out["prev"] == "2026-10" and out["next"] == "2026-12"
    assert len(out["weeks"]) == 6 and all(len(w["days"]) == 7 for w in out["weeks"])
    w48 = next(w for w in out["weeks"] if w["week"] == 48)
    assert w48["hasPlan"]
    mon, tue, wed, thu, _, _, sun = w48["days"]
    assert mon["einheiten"][0]["compliance"] == "red"          # past, nothing recorded
    assert tue["einheiten"][0]["compliance"] is None           # footwork not judged
    assert wed["einheiten"][0]["compliance"] == "green"        # feedback, no .fit
    assert wed["einheiten"][0]["rating"] == "B+"
    assert thu["einheiten"][0]["cancelled"] and thu["einheiten"][0]["compliance"] is None
    assert sun["isToday"] and sun["einheiten"][0]["compliance"] == "planned"
    assert w48["summary"]["sessionsPlanned"] == 3 and w48["summary"]["plannedMin"] == 195
    assert {o["kind"] for o in out["overlays"]} == {"event", "injury"}
    inj = next(o for o in out["overlays"] if o["kind"] == "injury")
    assert inj["start"] == "2026-10-26" and inj["end"] == "2026-11-03"


def test_view_sport_filter(tmp_path):
    out = cal.view(ViewCtx(root=_root(tmp_path), con=None, today=date(2026, 11, 29)), month="2026-11", sport="bike")
    w48 = next(w for w in out["weeks"] if w["week"] == 48)
    assert [e["kind"] for d in w48["days"] for e in d["einheiten"]] == ["bike"]
    assert out["sport"] == "bike"


def test_real_repo_smoke():
    out = run("calendar", {})
    assert {"weeks", "totals", "overlays", "races", "prev", "next"} <= out.keys()
