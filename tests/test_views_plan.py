from datetime import date
from pathlib import Path

from training import zones
from training.feedback import load_feedback, parse_feedback
from training.repo import ROOT
from training.view import ViewCtx, run
from training.views import plan as pv

FEEDBACK = """# Week 48 2026 - Personal Training Feedback

## Session Feedback

## 2026-11-23 - Tempo Z2 3×8min - Monday Analyse

**Geplant**: 48min

### 🎯 **Bewertung: B+**

Volumenziel voll erfüllt,
aber Deckel **152** gerissen.

### 💡 **Empfehlungen**
- ruhiger anlaufen

## 2026-11-24 - Recovery Run Z1

### 🎯 Bewertung: A−
Kurz und locker.

---

## Wochenfazit
nicht Teil einer Session
"""

PLAN = """# Week 48, 2026 — Aufbau

> **Status:** Zeh überwunden.
> Normaler Aufbau.

---

## Monday, 2026-11-23

### Tempo Z2 3×8min — 45min 🏃

- 12min Warmup @ Z1 (119–129 bpm)
- 3x 8min @ Z2 (143–152 bpm) mit 2min Z1 Trabpause
- 5min Cooldown @ Z1 (119–129 bpm)

## Tuesday, 2026-11-24

### Recovery Run Z1 — 25min 🏃

- **Intensity:** strikt Z1 (125–142 bpm)

### Kraft Tag 1 — Drücken — 30min 🏋️

- Liegestütz (S.109)

## Wednesday, 2026-11-25

Ruhetag.

## Thursday, 2026-11-26

### ~~Lauf Z1 — 30min~~ 🏃

## Friday, 2026-11-27

### Lauf Z1 — 30min 🏃

---

## Weekly Targets

- **Lauf:** 130min
"""


def test_parse_feedback_sessions_rating_fazit():
    s = parse_feedback(FEEDBACK)
    assert [x.date for x in s] == ["2026-11-23", "2026-11-24"]
    assert s[0].title == "Tempo Z2 3×8min"
    assert s[0].rating == "B+"
    assert s[0].summary == "Volumenziel voll erfüllt, aber Deckel 152 gerissen."
    assert s[1].rating == "A−" and s[1].summary == "Kurz und locker."
    assert "Wochenfazit" not in s[1].content and not s[1].content.endswith("---")


def test_load_feedback_missing_file():
    assert load_feedback(1999, 1, lambda _p: "") == []


def test_day_status_rules():
    t = "2026-11-25"
    assert pv.day_status("2026-11-24", t, ["rest"], False, False) == "rest"
    assert pv.day_status("2026-11-24", t, [], True, False) == "rest"
    assert pv.day_status("2026-11-24", t, ["run"], True, False) == "done"
    assert pv.day_status("2026-11-24", t, ["run"], False, True) == "done"
    assert pv.day_status("2026-11-24", t, ["run"], False, False) == "missed"
    assert pv.day_status(t, t, ["run"], False, False) == "today"
    assert pv.day_status("2026-11-26", t, ["strength"], False, False) == "planned"
    assert pv.einheit_state("footwork", "2026-11-24", t, False, False) == "untracked"
    assert pv.einheit_state("run", "2026-11-24", t, False, True) == "cancelled"


def test_match_activities_flags_extras():
    ein = [{"kind": "run", "cancelled": False}, {"kind": "strength", "cancelled": False},
           {"kind": "run", "cancelled": True}]
    acts = [{"id": 1, "kind": "run"}, {"id": 2, "kind": "run"}, {"id": 3, "kind": "strength"}, {"id": 4, "kind": "other"}]
    pv.match_activities(ein, acts)
    assert ein[0]["activityIds"] == [1] and ein[1]["activityIds"] == [3] and ein[2]["activityIds"] == []
    assert [a["extra"] for a in acts] == [False, True, False, True]


def test_parse_segments_repeats_and_bpm_zone():
    zs = zones.zones("run")
    segs = pv.parse_segments(
        "- 12min Warmup @ Z1 (119–129 bpm)\n"
        "- 3x 8min @ Z2 (143–152 bpm) mit 2min Z1 Trabpause\n"
        "- 6x 20s Bergsprint @ zügig (150–170 bpm) mit 100s Gehen\n"
        "- **Intensity:** Z2 Tempoblock\n", zs)
    assert [s["zone"] for s in segs] == ["Z1", "Z2", "Z3"]
    assert segs[1]["repeats"] == 3 and segs[1]["minutes"] == 30 and segs[1]["restZone"] == "Z1"
    assert segs[2]["workMin"] == 0.33 and segs[2]["restMin"] == 1.67
    assert segs[0]["bpm"] == "119–129" and segs[0]["label"] == "12min Warmup @ Z1"
    assert pv.intensity_zone("- **Intensity:** strikt Z1 (125–142 bpm)") == "Z1"


def test_view_without_db_on_fixture_repo(tmp_path: Path):
    (tmp_path / "trainings").mkdir()
    (tmp_path / "feedback").mkdir()
    (tmp_path / "trainings" / "week-48-2026.md").write_text(PLAN, encoding="utf-8")
    (tmp_path / "feedback" / "feedback-48-2026.md").write_text(FEEDBACK, encoding="utf-8")
    (tmp_path / "zones.md").write_text((ROOT / "zones.md").read_text(encoding="utf-8"), encoding="utf-8")
    zones._md.cache_clear()
    ctx = ViewCtx(root=tmp_path, con=None, today=date(2026, 11, 26))
    d = pv.view(ctx)
    zones._md.cache_clear()
    assert (d["year"], d["week"]) == (2026, 48) and d["isCurrentWeek"]
    st = {x["date"]: x["status"] for x in d["days"]}
    assert st == {"2026-11-23": "done", "2026-11-24": "done", "2026-11-25": "rest", "2026-11-26": "rest",
                  "2026-11-27": "planned", "2026-11-28": "rest", "2026-11-29": "rest"}
    tue = d["days"][1]
    assert tue["einheiten"][0]["state"] == "done" and tue["einheiten"][0]["byFeedback"]
    assert tue["einheiten"][1]["state"] == "missed" and tue["einheiten"][1]["pageRefs"] == ["109"]
    assert d["days"][3]["einheiten"][0]["cancelled"]
    assert d["days"][0]["einheiten"][0]["segments"][1]["repeats"] == 3
    assert d["totals"]["planned"]["runMin"] == 100   # cancelled Thursday run excluded
    assert d["philosophy"].startswith("Status: Zeh überwunden")
    assert [s["title"] for s in d["sections"]] == ["Weekly Targets"]
    assert d["plangate"] is None and d["prev"] is None and d["next"] is None
    comp = {x["date"]: x["compliance"] for x in d["days"]}
    # Mon/Tue run done by feedback only (no .fit) → green; Tue Kraft missed → day red; Fri ahead → planned
    assert comp["2026-11-23"] == "green" and comp["2026-11-24"] == "red"
    assert comp["2026-11-25"] == "rest" and comp["2026-11-27"] == "planned"
    assert [e["compliance"] for e in tue["einheiten"]] == ["green", "red"]
    assert d["days"][3]["einheiten"][0]["compliance"] == "rest"   # cancelled
    assert d["range"] == {"key": "90d", "days": 90, "weeks": 13}


def test_einheit_and_day_compliance():
    run = {"kind": "run", "minutes": 50, "cancelled": False, "activityIds": [1]}
    acts = [{"id": 1, "kind": "run", "min": 45}, {"id": 2, "kind": "other", "min": 30}]
    assert pv.einheit_compliance(run, {1: acts[0]}, "2026-11-23", "2026-11-26") == ("green", 90)
    assert pv.einheit_compliance({**run, "activityIds": []}, {}, "2026-11-27", "2026-11-26") == ("planned", 0)
    assert pv.day_compliance([run], acts, "2026-11-23", "2026-11-26") == ("green", 90, 50, 45.0)
    assert pv.day_compliance([], acts[:1], "2026-11-23", "2026-11-26")[0] == "unplanned"
    assert pv.trend_weeks("7d") == 8 and pv.trend_weeks("1y") == 53


def test_view_no_plans(tmp_path: Path):
    (tmp_path / "zones.md").write_text((ROOT / "zones.md").read_text(encoding="utf-8"), encoding="utf-8")
    d = pv.view(ViewCtx(root=tmp_path, con=None, today=date(2026, 11, 26)))
    assert d["days"] == [] and d["week"] is None


def test_real_repo_smoke():
    d = run("plan", {})
    assert len(d["days"]) == 7 and d["week"]
    d2 = run("plan", {"year": "2026", "week": "99"})
    assert d2["days"] == []
