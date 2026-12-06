from datetime import date, timedelta
from pathlib import Path

from training.view import ViewCtx
from training.views import season, strength

from training.repo import ROOT as REPO  # noqa: E402
TODAY = date(2026, 11, 29)


def _ctx(root: Path, con=None) -> ViewCtx:
    return ViewCtx(root=root, con=con, today=TODAY)


# ------------------------------------------------------------------ season

def test_season_runs_without_db_and_files(tmp_path):
    out = season.view(_ctx(tmp_path))
    assert out["race"] is None and out["races"] == [] and out["injuries"] == []
    assert len(out["upcoming"]) == 8 and out["upcoming"][0]["current"]
    assert out["counts"]["activities"] is None
    assert any(c["name"] == "Wochenplan-Format" and c["status"] == "warn" for c in out["lint"])


def test_season_real_repo_smoke():
    out = season.view(_ctx(REPO))
    assert out["status"]["lastUpdated"] and out["status"]["log"]
    assert {d["file"] for d in out["docs"]} >= {"STATUS.md", "injuries.md", "zones.md", "calendar.md"}
    assert out["counts"]["plans"] > 0
    assert out["timeline"]["start"] < TODAY.isoformat() < out["timeline"]["end"]


def test_timeline_window_widens_short_ranges():
    s, e, widened = season.timeline_window(TODAY, "30d")
    assert widened and s.weekday() == 0 and e.weekday() == 6
    assert (TODAY - s).days >= season.MIN_BACK_DAYS and (e - TODAY).days >= 7 * season.AHEAD_WEEKS
    s2, _, w2 = season.timeline_window(TODAY, "1y")
    assert not w2 and (TODAY - s2).days >= 365


def test_planned_trimp_and_week_bars():
    d = date(2026, 11, 23)
    rows = [(d, "run", 90.0, 60.0), (d, "bike", 10.0, 20.0)]
    rates = season.trimp_rates(rows, d, d)
    assert rates == {"run": 1.5}                      # bike < 30 min → no rate
    assert season.planned_trimp(100, 0, rates) == 150
    assert season.planned_trimp(100, 60, rates) is None and season.planned_trimp(0, 0, rates) is None
    weeks = [{"year": 2026, "week": 48, "title": "T", "counts": {"run": 2}, "minutes": {"run": 100, "strength": 30}}]
    bars = season.week_bars(d, d + timedelta(days=13), TODAY, weeks, {"2026-11-24": {"run": 50.0, "other": 9.0}},
                            {d: 90.0}, rates)
    assert len(bars) == 2 and bars[0]["current"] and bars[1]["future"]
    b = bars[0]
    assert (b["plannedRunMin"], b["plannedMin"], b["actualRunMin"], b["actualMin"]) == (100, 130, 50, 50)
    assert b["trimp"] == 90 and b["plannedTrimp"] == 150 and bars[1]["trimp"] is None


def test_parse_race_file_english_date_and_dns():
    md = """# Vienna Trail Run 2026 - 23.8km - CURRENT RACE

> **Status**: ⛔ **DNS (Did Not Start) — 2026-10-18.** Zeh.

**Date**: October 18, 2026 (Sunday)
**Distance**: 23.8 km
**Elevation Gain**: ~1000 m
"""
    r = season.parse_race_file(md, "x.md", TODAY)
    assert r["name"] == "Vienna Trail Run 2026 - 23.8km"
    assert r["date"] == "2026-10-18" and r["distanceKm"] == 23.8 and r["vertHm"] == 1000
    assert r["outcome"] == "dns"


def test_parse_race_file_tbd_and_future():
    md = "# X\n\n**Date**: May 2027 (TBD)\n**Distance**: TBD (typically 5-10km)\n"
    r = season.parse_race_file(md, "x.md", TODAY)
    assert r["date"] is None and r["distanceKm"] is None and r["outcome"] == "offen"
    md2 = "# Y\n\n**Date**: 2027-03-21\n**Distance**: 34 km\n"
    r2 = season.parse_race_file(md2, "y.md", TODAY)
    assert r2["outcome"] == "geplant" and r2["daysToGo"] == 112


def test_current_race_from_symlink(tmp_path):
    (tmp_path / "races").mkdir()
    (tmp_path / "races" / "2027-lindkogel.md").write_text(
        "# Lindkogel\n\n**Date**: 2027-03-21\n**Distance**: 34 km\n**Elevation Gain**: 1400 m\n**Goal time**: sub 4:00\n")
    (tmp_path / "races" / "current-race-lindkogel.md").symlink_to("2027-lindkogel.md")
    r = season.current_race(tmp_path, TODAY)
    assert r["name"] == "Lindkogel" and r["goal"] == "sub 4:00" and r["vertHm"] == 1400
    assert season.archive(tmp_path, TODAY)[0]["file"] == "2027-lindkogel.md"
    lint = {c["name"]: c for c in season.lint_checks(tmp_path, TODAY, None, [])}
    assert lint["current-race Symlink"]["status"] == "ok"


def test_calendar_events_and_placeholder_note():
    md = """## Upcoming Events

| Dates | Type | Location | Running | Strength | Notes |
|-------|------|----------|---------|----------|-------|
| 2026-12-07 → 2026-12-10 | work | Göteborg | AM | not possible | back Thu |
| — | — | — | — | — | nothing else |
"""
    ev = season.calendar_events(md)
    assert ev == [{"start": "2026-12-07", "end": "2026-12-10", "type": "work", "location": "Göteborg",
                   "running": "AM", "strength": "not possible", "notes": "back Thu"}]
    assert season.calendar_note(md) == "nothing else"


def test_status_log_and_last_updated():
    log = "# Log\n\n- 2026-11-26 (🏃 Run A.)\n- 2026-11-15 22:40 (Fix.)\n\n**2026-11-18** prose\n"
    assert season.status_log(log) == [{"date": "2026-11-26", "time": None, "text": "🏃 Run A."},
                                      {"date": "2026-11-15", "time": "22:40", "text": "Fix."}]
    d, note = season.last_updated("**Last updated: 2026-11-26 (W48 4/5)**")
    assert d == date(2026, 11, 26) and note == "W48 4/5"


def test_doc_freshness_flags_stale_only_for_scheduled(tmp_path):
    (tmp_path / "STATUS.md").write_text("**Last updated**: 2026-09-01\n")
    (tmp_path / "zones.md").write_text("**Last updated**: 2026-01-01\n")
    docs = {d["file"]: d for d in season.doc_freshness(tmp_path, TODAY)}
    assert docs["STATUS.md"]["stale"] is True and docs["STATUS.md"]["ageDays"] == 89
    assert docs["zones.md"]["stale"] is False
    assert docs["injuries.md"]["date"] is None


def test_week_mentions_ignore_single_digit_noise():
    texts = {"S": "- Feldtest W50 (30min-TT)\n| W46 | Comeback W2 | x |\n"}
    m = season.week_mentions(texts, {50, 2})
    assert list(m) == [50] and "Feldtest W50" in m[50][0]["text"]


def test_injury_list_uses_injuries_parser():
    md = """## 2026 — Toe

- **Onset**: 2026-09-30
- **Return protocol**: flat Z1 first.
- **Status**: resolved (as of 2026-11-22)

## 2026 — Knee

- **Onset**: 2026-11-20
- **Status**: active
"""
    inj = season.injury_list(md, TODAY)
    assert inj[0]["end"] == "2026-11-22" and not inj[0]["active"] and "flat Z1" in inj[0]["returnMd"]
    assert inj[1]["active"] and inj[1]["days"] == 9


# ------------------------------------------------------------------ strength

PROGRAM = """# First Class für Trainingserfahrene

## Woche 5/6 — Powerblock / Supersätze — 4 Tage

| Runde | Tag 1 Drücken | Tag 2 Beine |
|-------|---------------|-------------|
| 1 | 1. Liegestütz (S.109) · 2. Sturzflug (S.116) | Kniebeuge (S.183) |
| 2 | Military Press (S.131) | — |

## Woche 7 — Wechselblock (S.245)

Day methods: Tag1 Drücken=Stufenintervalle · Tag2 Beine=Supersätze

| # | Tag 1 Drücken | Tag 2 Beine |
|---|---------------|-------------|
| 1 | Military Press (S.130) | Kniebeuge (S.183) |
"""


def test_strength_runs_without_db_and_files(tmp_path):
    out = strength.view(_ctx(tmp_path))
    assert out["pointer"] is None and out["current"] is None
    assert len(out["weekly"]) == strength.weeks_for("") == 13 and out["sessions"] == []
    assert len(strength.view(_ctx(tmp_path), range="1y")["weekly"]) == 53
    assert strength.weeks_for("7d") == strength.MIN_WEEKS


def test_strength_real_repo_smoke():
    out = strength.view(_ctx(REPO))
    assert out["pointer"]["program"] in ("first-class", "master-class")
    assert out["current"] and out["current"]["grid"]["days"]


def test_program_sections_and_grid():
    secs = strength.program_sections(PROGRAM, "First Class")
    assert [(s["lo"], s["hi"]) for s in secs] == [(5, 6), (7, 7)]
    assert secs[1]["page"] == "245" and secs[1]["title"] == "Wechselblock"
    g = strength.parse_grid(secs[0]["md"])
    d1 = g["days"][0]
    assert d1["tag"] == "1" and d1["label"] == "Drücken"
    assert d1["slots"][0]["items"] == [{"name": "Liegestütz", "page": "109"}, {"name": "Sturzflug", "page": "116"}]
    assert len(g["days"][1]["slots"]) == 1  # "—" cell skipped
    g7 = strength.parse_grid(secs[1]["md"])
    assert g7["days"][1]["method"] == "Supersätze"


def test_strength_planned_vs_done(tmp_path, seed_db):
    (tmp_path / "strength-plan.md").write_text("<!-- strength-pointer: program=first-class week=6 calendar=48 -->\n")
    (tmp_path / "plans").mkdir()
    (tmp_path / "plans" / "strength-program.md").write_text(PROGRAM)
    (tmp_path / "trainings").mkdir()
    (tmp_path / "trainings" / "week-48-2026.md").write_text("""# Week 48, 2026 — Test

## Monday, 2026-11-23

### 💪 Kraft Tag 1 — Drücken — 30min

- 💪 First Class Woche 6 (S.109)

## Tuesday, 2026-11-24

### 💪 Kraft Tag 2 — Beine — 30min

- x
""")
    seed_db.con.execute("ALTER TABLE activities ADD COLUMN sub_sport VARCHAR")
    seed_db.con.execute("ALTER TABLE activities ADD COLUMN max_hr INTEGER")
    seed_db.con.execute("ALTER TABLE activities ADD COLUMN calories INTEGER")
    seed_db.con.execute("""INSERT INTO activities (id, sport, sub_sport, start_time, timer_s, avg_hr)
                           VALUES (1, 'generic', NULL, '2026-11-23 19:00:00+01', 1500, 80),
                                  (2, 'generic', NULL, '2026-11-25 19:00:00+01', 200, 80)""")
    out = strength.view(_ctx(tmp_path, seed_db.con))
    cur = out["weekly"][-1]
    assert cur["current"] and cur["planned"] == 2 and cur["done"] == 1 and cur["doneMin"] == 25
    tw = {p["date"]: p for p in out["thisWeek"]}
    assert tw["2026-11-23"]["done"] is True and tw["2026-11-24"]["done"] is False
    assert out["lastByTag"][0]["tag"] == "1" and out["lastByTag"][0]["daysAgo"] == 6
    assert out["current"]["lo"] == 5 and out["next"]["week"] == 7


def test_prediction_parse_name():
    from training import prediction
    assert prediction.parse_name("race-prediction-lindkogel-trail-week-47-2025.md") == ("lindkogel-trail", 47, 2025)
    assert prediction.parse_name("notes.md") is None
